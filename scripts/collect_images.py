"""Capture unmodified RGB565 frames from the ESP32 camera."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException, HTTPResponse
from pathlib import Path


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

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    path = folder / f"{timestamp}_{layout}.raw"
    output = path.open("xb")
    try:
        with output:
            output.write(data)
    except (OSError, KeyboardInterrupt):
        path.unlink(missing_ok=True)
        raise
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "address",
        nargs="?",
        default="coffee-pot.local",
        help="ESP32 hostname or IP address, optionally including a port (default: %(default)s)",
    )
    parser.add_argument("folder", type=Path, help="Directory for raw RGB565 images")
    parser.add_argument("--count", type=int, help="Stop after this many images (default: run until Ctrl+C)")
    args = parser.parse_args()
    if args.count is not None and args.count < 1:
        parser.error("--count must be positive")

    try:
        args.folder.mkdir(parents=True, exist_ok=True)
        with closing(HTTPConnection(args.address, timeout=10)) as camera:
            saved = 0
            while args.count is None or saved < args.count:
                path = capture_frame(camera, args.folder)
                saved += 1
                print(f"{saved}: {path}", flush=True)
    except KeyboardInterrupt:
        print()
    except (HTTPException, OSError, ValueError, OverflowError) as error:
        parser.exit(1, f"Capture failed: {error}\n")


if __name__ == "__main__":
    main()
