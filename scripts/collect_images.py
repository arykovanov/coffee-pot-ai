"""Capture unmodified RGB565 frames from the ESP32 camera."""

import argparse
import json
import sys
import time
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException, HTTPResponse
from pathlib import Path

MAX_LED_CONFIG_BYTES = 512


def utc_timestamp(*, microseconds: bool = False) -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ" if microseconds else "%Y%m%dT%H%M%SZ")


def read_led_state(camera: HTTPConnection) -> bool | None:
    try:
        camera.request("GET", "/led/config")
        with camera.getresponse() as response:
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}")
            payload = response.read(MAX_LED_CONFIG_BYTES + 1)
            if len(payload) > MAX_LED_CONFIG_BYTES:
                raise ValueError(f"LED configuration exceeds {MAX_LED_CONFIG_BYTES} bytes")
            config = json.loads(payload)
            if not isinstance(config, dict) or not isinstance(config.get("on"), bool):
                raise ValueError("Expected a boolean 'on' field")
            return config["on"]
    except (HTTPException, OSError, ValueError) as error:
        # Discard any unread response before requesting the first frame.
        camera.close()
        print(f"Warning: LED state unknown ({error})", file=sys.stderr)
        return None


def read_frame(response: HTTPResponse) -> tuple[str, bytes]:
    if response.status != 200:
        raise ValueError(f"Camera returned HTTP {response.status} {response.reason}")

    headers = response.headers
    if headers.get_content_type() not in {"image/x.rgb565", "image/rgb565"}:
        raise ValueError(f"Expected RGB565, received {headers.get('Content-Type')!r}")

    fields: dict[str, str] = {}
    for name, value in headers.get_params()[1:]:
        if name in fields or not isinstance(value, str):
            raise ValueError(f"Invalid or duplicate RGB565 parameter: {name}")
        fields[name] = value

    width, height = fields.get("width", ""), fields.get("height", "")
    if not all(value.isdecimal() and len(value) <= 4 and 1 <= int(value) <= 4096 for value in (width, height)):
        raise ValueError("RGB565 width and height must be integers between 1 and 4096")
    order = fields.get("byte-order", "").lower()
    if order not in {"big-endian", "little-endian"}:
        raise ValueError("Invalid or missing RGB565 byte order")

    expected = int(width) * int(height) * 2
    if response.length is not None and response.length != expected:
        raise ValueError(f"Expected {expected} bytes, Content-Length is {response.length}")
    data = response.read(expected + 1)
    if len(data) != expected:
        raise ValueError(f"Expected {expected} bytes, received {len(data)}")
    return f"{width}x{height}_rgb565_{order}", data


def capture_frame(camera: HTTPConnection, folder: Path) -> Path:
    camera.request("GET", "/camera/frame")
    with camera.getresponse() as response:
        layout, data = read_frame(response)

    path = folder / f"{utc_timestamp(microseconds=True)}_{layout}.raw"
    output = path.open("xb")
    try:
        with output:
            output.write(data)
    except (OSError, KeyboardInterrupt):
        path.unlink(missing_ok=True)
        raise
    return path


def write_metadata(folder: Path, metadata: dict[str, object]) -> None:
    pending = folder / "session.json.tmp"
    pending.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    pending.replace(folder / "session.json")


def capture_session(address: str, root: Path, lighting: str | None, count: int | None) -> None:
    folder = root / utc_timestamp()
    try:
        folder.mkdir(parents=True)
    except FileExistsError:
        # Two runs may start in the same second. Retry once without reusing a session.
        time.sleep(1)
        folder = root / utc_timestamp()
        folder.mkdir(parents=True)
    print(f"Session: {folder}", flush=True)
    metadata: dict[str, object] = {
        "session_id": folder.name,
        "lighting": lighting,
        "led_on_at_start": None,
        "status": "recording",
    }
    saved = 0
    try:
        with closing(HTTPConnection(address, timeout=10)) as camera:
            metadata["led_on_at_start"] = read_led_state(camera)
            write_metadata(folder, metadata)
            while count is None or saved < count:
                path = capture_frame(camera, folder)
                saved += 1
                print(f"{saved}: {path}", flush=True)
        metadata["status"] = "completed"
    except KeyboardInterrupt:
        metadata["status"] = "stopped"
        print()
    except (HTTPException, OSError, ValueError, OverflowError) as error:
        metadata["status"] = "failed"
        metadata["error"] = str(error)
        raise
    finally:
        metadata["frames_saved"] = saved
        metadata["ended_at_utc"] = utc_timestamp()
        write_metadata(folder, metadata)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "address",
        nargs="?",
        default="coffee-pot.local",
        help="ESP32 hostname or IP address, optionally including a port (default: %(default)s)",
    )
    parser.add_argument("folder", type=Path, help="Parent directory for timestamped session folders")
    parser.add_argument("--lighting", type=str.strip, help="Ambient lighting, e.g. day or night")
    parser.add_argument("--count", type=int, help="Stop after this many images (default: run until Ctrl+C)")
    args = parser.parse_args(argv)
    if args.count is not None and args.count < 1:
        parser.error("--count must be positive")
    if args.lighting == "":
        parser.error("--lighting must not be empty")

    try:
        capture_session(args.address, args.folder, args.lighting, args.count)
    except (HTTPException, OSError, ValueError, OverflowError) as error:
        parser.exit(1, f"Capture failed: {error}\n")


if __name__ == "__main__":
    main()
