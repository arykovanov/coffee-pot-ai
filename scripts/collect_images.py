"""Capture unmodified RGB565 frames from the ESP32 camera."""

import argparse
import hashlib
import json
import sys
import time
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException, HTTPResponse
from pathlib import Path
from typing import TypedDict

MAX_CONFIG_BYTES = 512
CHECKPOINT_FRAMES = 32


class FrameRecord(TypedDict):
    filename: str
    sha256: str
    captured_at_utc: str | None


def utc_timestamp(*, microseconds: bool = False) -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ" if microseconds else "%Y%m%dT%H%M%SZ")


def read_config(camera: HTTPConnection, path: str) -> dict[str, object]:
    camera.request("GET", path)
    with camera.getresponse() as response:
        if response.status != 200:
            raise ValueError(f"{path} returned HTTP {response.status}")
        if response.headers.get_content_type() != "application/json":
            raise ValueError(f"Expected JSON from {path}")
        payload = response.read(MAX_CONFIG_BYTES + 1)
        if len(payload) > MAX_CONFIG_BYTES:
            raise ValueError(f"{path} exceeds {MAX_CONFIG_BYTES} bytes")
        config = json.loads(payload)
        if not isinstance(config, dict):
            raise ValueError(f"Expected a JSON object from {path}")
        return config


def read_device_id(camera: HTTPConnection) -> str | None:
    try:
        device_id = read_config(camera, "/device/info").get("device_id")
        if not isinstance(device_id, str) or not device_id.strip():
            raise ValueError("Expected a nonempty device_id")
        return device_id
    except (HTTPException, OSError, ValueError) as error:
        camera.close()
        print(f"Warning: Device ID unknown ({error})", file=sys.stderr)
        return None


def read_led_state(camera: HTTPConnection) -> bool | None:
    try:
        on = read_config(camera, "/led/config").get("on")
        if not isinstance(on, bool):
            raise ValueError("Expected a boolean 'on' field")
        return on
    except (HTTPException, OSError, ValueError) as error:
        # Discard any unread response before requesting the first frame.
        camera.close()
        print(f"Warning: LED state unknown ({error})", file=sys.stderr)
        return None


def camera_layout(config: dict[str, object]) -> str:
    sensor = config.get("sensor")
    if not isinstance(sensor, str) or not sensor.strip():
        raise ValueError("Missing camera sensor")
    width, height = config.get("width"), config.get("height")
    if not all(type(value) is int and 1 <= value <= 4096 for value in (width, height)):
        raise ValueError("Camera width and height must be integers between 1 and 4096")
    order = config.get("byte_order")
    if config.get("pixel_format") != "RGB565" or order not in ("big-endian", "little-endian"):
        raise ValueError("Invalid camera pixel format or byte order")
    return f"{width}x{height}_rgb565_{order}"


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


def read_capture_time(response: HTTPResponse) -> str | None:
    values = response.headers.get_all("X-Captured-At-Ms")
    if not values:
        return None
    value = values[0]
    if len(values) != 1 or len(value) != 13 or not value.isascii() or not value.isdecimal():
        raise ValueError("Invalid X-Captured-At-Ms header")
    seconds, milliseconds = divmod(int(value), 1000)
    captured = datetime.fromtimestamp(seconds, timezone.utc)
    return f"{captured:%Y-%m-%dT%H:%M:%S}.{milliseconds:03d}Z"


def capture_frame(
    camera: HTTPConnection,
    folder: Path,
    *,
    expected_layout: str | None = None,
    files: list[FrameRecord] | None = None,
) -> Path:
    camera.request("GET", "/camera/frame")
    with camera.getresponse() as response:
        layout, data = read_frame(response)
        captured_at = read_capture_time(response)
    if expected_layout is not None and layout != expected_layout:
        raise ValueError(f"Frame layout {layout} disagrees with /camera/config ({expected_layout})")

    path = folder / f"{utc_timestamp(microseconds=True)}_{layout}.raw"
    output = path.open("xb")
    try:
        with output:
            output.write(data)
        if files is not None:
            files.append(
                {"filename": path.name, "sha256": hashlib.sha256(data).hexdigest(), "captured_at_utc": captured_at}
            )
    except (OSError, KeyboardInterrupt):
        path.unlink(missing_ok=True)
        raise
    return path


def write_metadata(folder: Path, metadata: dict[str, object], files: list[FrameRecord]) -> None:
    pending = folder / "session.json.tmp"
    with pending.open("w", encoding="utf-8") as output:
        json.dump({**metadata, "frames_saved": len(files), "files": files}, output, indent=2)
        output.write("\n")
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
    files: list[FrameRecord] = []
    metadata: dict[str, object] = {
        "session_id": folder.name,
        "lighting": lighting,
        "led_on_at_start": None,
        "status": "recording",
    }
    try:
        with closing(HTTPConnection(address, timeout=10)) as camera:
            metadata["device_id"] = read_device_id(camera)
            config = read_config(camera, "/camera/config")
            layout = camera_layout(config)
            metadata["camera"] = config
            metadata["led_on_at_start"] = read_led_state(camera)
            write_metadata(folder, metadata, files)
            while count is None or len(files) < count:
                path = capture_frame(camera, folder, expected_layout=layout, files=files)
                # Limit rewrites of the growing file list during long recordings.
                if len(files) % CHECKPOINT_FRAMES == 0:
                    write_metadata(folder, metadata, files)
                print(f"{len(files)}: {path}", flush=True)
        metadata["status"] = "completed"
    except KeyboardInterrupt:
        metadata["status"] = "stopped"
        print()
    except (HTTPException, OSError, ValueError, OverflowError) as error:
        metadata["status"] = "failed"
        metadata["error"] = str(error)
        raise
    finally:
        metadata["ended_at_utc"] = utc_timestamp()
        write_metadata(folder, metadata, files)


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
