import json
from datetime import datetime
from http.client import HTTPConnection, HTTPResponse
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, call, patch

import pytest

from scripts.collect_images import capture_frame, main

RGB565 = "image/x.rgb565; width=2; height=1; byte-order=big-endian"
PIXELS = b"\xf8\x00\x00\x1f"


def response(content_type: str, data: bytes, status: int = 200, *, length: int | None = None) -> HTTPResponse:
    if length is None:
        length = len(data)
    headers = f"HTTP/1.1 {status} Test\r\nContent-Type: {content_type}\r\nContent-Length: {length}\r\n\r\n"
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
    datetime.strptime(first.name.split("_")[0], "%Y%m%dT%H%M%S.%fZ")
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
    camera.getresponse.return_value = response(content_type, data, status, length=len(PIXELS))
    with pytest.raises(ValueError):
        capture_frame(camera, tmp_path)
    assert not list(tmp_path.iterdir())


def test_each_run_creates_a_session(tmp_path: Path) -> None:
    root = tmp_path / "captures"
    with patch("scripts.collect_images.HTTPConnection", autospec=True) as connection:
        camera = connection.return_value
        for lighting, on in [("night", True), ("day", False)]:
            camera.getresponse.side_effect = [
                response("application/json", json.dumps({"on": on, "pin": 1}).encode()),
                response(RGB565, PIXELS),
                response(RGB565, PIXELS),
            ]
            main([str(root), "--lighting", lighting, "--count", "2"])
            connection.assert_called_with("coffee-pot.local", timeout=10)
            assert camera.request.call_args_list == [
                call("GET", "/led/config"),
                call("GET", "/camera/frame"),
                call("GET", "/camera/frame"),
            ]
            camera.reset_mock()

    sessions = list(root.iterdir())
    assert len(sessions) == 2
    states = {}
    for folder in sessions:
        datetime.strptime(folder.name, "%Y%m%dT%H%M%SZ")
        metadata = json.loads((folder / "session.json").read_text())
        assert metadata["session_id"] == folder.name
        datetime.strptime(metadata["ended_at_utc"], "%Y%m%dT%H%M%SZ")
        assert metadata["status"] == "completed"
        assert metadata["frames_saved"] == 2
        states[metadata["lighting"]] = metadata["led_on_at_start"]
        assert [path.read_bytes() for path in folder.glob("*.raw")] == [PIXELS, PIXELS]
    assert states == {"night": True, "day": False}


@pytest.mark.parametrize("body", [b"", b'{"on":"false"}', b'{"on":1}', b'{"on":true}' + b" " * 512])
def test_unknown_led_does_not_prevent_capture(tmp_path: Path, capsys: pytest.CaptureFixture[str], body: bytes) -> None:
    with patch("scripts.collect_images.HTTPConnection", autospec=True) as connection:
        connection.return_value.getresponse.side_effect = [response("application/json", body), response(RGB565, PIXELS)]
        main(["board:8081", str(tmp_path), "--count", "1"])
        connection.assert_called_once_with("board:8081", timeout=10)
    assert "LED state unknown" in capsys.readouterr().err
    metadata = json.loads(next(tmp_path.glob("*/session.json")).read_text())
    assert metadata["led_on_at_start"] is None
    assert metadata["lighting"] is None
    assert metadata["frames_saved"] == 1


@pytest.mark.parametrize("stopped", [True, False])
def test_interruption_preserves_frames_and_records_reason(tmp_path: Path, stopped: bool) -> None:
    with patch("scripts.collect_images.HTTPConnection", autospec=True) as connection:
        connection.return_value.getresponse.side_effect = [
            response("application/json", b'{"on":true}'),
            response(RGB565, PIXELS),
            KeyboardInterrupt() if stopped else ConnectionResetError("camera disconnected"),
        ]
        if stopped:
            main([str(tmp_path)])
        else:
            with pytest.raises(SystemExit) as error:
                main([str(tmp_path)])
            assert error.value.code == 1
    (folder,) = tmp_path.iterdir()
    metadata = json.loads((folder / "session.json").read_text())
    assert metadata["frames_saved"] == 1
    assert metadata["status"] == ("stopped" if stopped else "failed")
    if not stopped:
        assert "camera disconnected" in metadata["error"]
    assert metadata["ended_at_utc"] >= metadata["session_id"]
    assert [path.read_bytes() for path in folder.glob("*.raw")] == [PIXELS]


def test_existing_session_is_never_overwritten(tmp_path: Path) -> None:
    folder = tmp_path / "20261229T123456Z"
    folder.mkdir()
    previous = folder / "session.json"
    previous.write_text("{}")
    with (
        patch("scripts.collect_images.utc_timestamp", return_value=folder.name),
        patch("scripts.collect_images.time.sleep") as sleep,
        pytest.raises(SystemExit) as error,
    ):
        main([str(tmp_path)])
    sleep.assert_called_once_with(1)
    assert error.value.code == 1
    assert previous.read_text() == "{}"


def test_blank_lighting_rejected_before_creating_session(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as error:
        main([str(tmp_path), "--lighting", "  "])
    assert error.value.code == 2
    assert not list(tmp_path.iterdir())
