from http.client import HTTPConnection, HTTPResponse
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts.collect_images import capture_frame

RGB565 = "image/x.rgb565; width=2; height=1; byte-order=big-endian"
PIXELS = b"\xf8\x00\x00\x1f"


def response(content_type: str, data: bytes, status: int = 200) -> HTTPResponse:
    headers = f"HTTP/1.1 {status} Test\r\nContent-Type: {content_type}\r\nContent-Length: 4\r\n\r\n"
    sock = Mock()
    sock.makefile.return_value = BytesIO(headers.encode("ascii") + data)
    result = HTTPResponse(sock)
    result.begin()
    return result


def test_capture_preserves_raw_bytes_and_layout(tmp_path: Path) -> None:
    camera = Mock(spec=HTTPConnection)
    camera.getresponse.side_effect = [
        response(RGB565, PIXELS),
        response('image/x.rgb565; height=1; width="2"; byte-order=little-endian', PIXELS[::-1]),
    ]
    first = capture_frame(camera, tmp_path)
    camera.request.assert_called_once_with("GET", "/camera/frame")
    second = capture_frame(camera, tmp_path)
    assert first.name.endswith("_2x1_rgb565_big-endian.raw")
    assert second.name.endswith("_2x1_rgb565_little-endian.raw")
    assert first.read_bytes() == PIXELS
    assert second.read_bytes() == PIXELS[::-1]


@pytest.mark.parametrize(
    ("content_type", "data", "status"),
    [
        (RGB565, PIXELS, 500),
        ("text/html", PIXELS, 200),
        ("image/x.rgb565; width=2; height=1", PIXELS, 200),
        (RGB565 + "; width=2", PIXELS, 200),
        (RGB565.replace("width=2", "width=0"), PIXELS, 200),
        (RGB565.replace("width=2", "width=1"), PIXELS, 200),
        (RGB565, PIXELS[:-1], 200),
    ],
)
def test_bad_response_writes_nothing(tmp_path: Path, content_type: str, data: bytes, status: int) -> None:
    camera = Mock(spec=HTTPConnection)
    camera.getresponse.return_value = response(content_type, data, status)
    with pytest.raises(ValueError):
        capture_frame(camera, tmp_path)
    assert not list(tmp_path.iterdir())
