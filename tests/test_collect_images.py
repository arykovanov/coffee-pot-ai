import hashlib
import json
import os
from collections.abc import Iterator
from datetime import datetime
from http.client import HTTPConnection, HTTPResponse
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, call, patch

import pytest

from scripts.collect_images import capture_frame, main

RGB565 = "image/x.rgb565; width=2; height=1; byte-order=big-endian"
PIXELS = b"\xf8\x00\x00\x1f"
DEVICE = {"device_id": "02:00:00:00:00:01"}
CAMERA = {"sensor": "OV7670", "width": 2, "height": 1, "pixel_format": "RGB565", "byte_order": "big-endian"}


def response(content_type: str, data: bytes, status: int = 200, *, length: int | None = None) -> HTTPResponse:
    if length is None:
        length = len(data)
    headers = f"HTTP/1.1 {status} Test\r\nContent-Type: {content_type}\r\nContent-Length: {length}\r\n\r\n"
    sock = Mock()
    sock.makefile.return_value = BytesIO(headers.encode("ascii") + data)
    result = HTTPResponse(sock)
    result.begin()
    return result


def json_response(config: object) -> HTTPResponse:
    return response("application/json", json.dumps(config).encode())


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
                json_response(DEVICE),
                json_response(CAMERA),
                json_response({"on": on, "pin": 1}),
                response(RGB565, PIXELS),
                response(RGB565, PIXELS),
            ]
            main([str(root), "--lighting", lighting, "--count", "2"])
            connection.assert_called_with("coffee-pot.local", timeout=10)
            assert camera.request.call_args_list == [
                call("GET", "/device/info"),
                call("GET", "/camera/config"),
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
        assert metadata["device_id"] == DEVICE["device_id"]
        assert metadata["camera"] == CAMERA
        datetime.strptime(metadata["ended_at_utc"], "%Y%m%dT%H%M%SZ")
        assert metadata["status"] == "completed"
        assert metadata["frames_saved"] == 2
        states[metadata["lighting"]] = metadata["led_on_at_start"]
        assert [path.read_bytes() for path in folder.glob("*.raw")] == [PIXELS, PIXELS]
    assert states == {"night": True, "day": False}


def test_files_follow_capture_order_even_when_clock_moves_backwards(tmp_path: Path) -> None:
    timestamps = ["20261230T120000Z", "20261230T120002.000000Z", "20261230T120001.000000Z", "20261230T120003Z"]
    synchronized = response(RGB565, PIXELS[::-1])
    synchronized.headers["X-Captured-At-Ms"] = "1798632000007"
    with (
        patch("scripts.collect_images.utc_timestamp", side_effect=timestamps),
        patch("scripts.collect_images.HTTPConnection", autospec=True) as connection,
    ):
        connection.return_value.getresponse.side_effect = [
            json_response(DEVICE),
            json_response(CAMERA),
            json_response({"on": True}),
            response(RGB565, PIXELS),
            synchronized,
        ]
        main([str(tmp_path), "--count", "2"])
    folder = tmp_path / timestamps[0]
    metadata = json.loads((folder / "session.json").read_text())
    first, second = [f"{timestamp}_2x1_rgb565_big-endian.raw" for timestamp in timestamps[1:3]]
    assert metadata["files"] == [
        {"filename": first, "sha256": hashlib.sha256(PIXELS).hexdigest(), "captured_at_utc": None},
        {
            "filename": second,
            "sha256": hashlib.sha256(PIXELS[::-1]).hexdigest(),
            "captured_at_utc": "2026-12-30T12:00:00.007Z",
        },
    ]
    assert {p.name for p in folder.iterdir()} == {"session.json", first, second}


@pytest.mark.parametrize("values", [[""], ["invalid"], ["1704067200"], ["-704067200000"], ["1704067200000"] * 2])
def test_invalid_capture_time_writes_nothing(tmp_path: Path, values: list[str]) -> None:
    camera = Mock(spec=HTTPConnection)
    frame = response(RGB565, PIXELS)
    for value in values:
        frame.headers["X-Captured-At-Ms"] = value
    camera.getresponse.return_value = frame
    with pytest.raises(ValueError, match="X-Captured-At-Ms"):
        capture_frame(camera, tmp_path)
    assert not list(tmp_path.iterdir())


def test_recording_checkpoints_file_list(tmp_path: Path) -> None:
    def responses() -> Iterator[HTTPResponse]:
        yield json_response(DEVICE)
        yield json_response(CAMERA)
        yield json_response({"on": True})
        yield response(RGB565, PIXELS)
        yield response(RGB565, PIXELS)
        metadata = json.loads(next(tmp_path.glob("*/session.json")).read_text())
        assert metadata["status"] == "recording"
        assert metadata["frames_saved"] == len(metadata["files"]) == 2
        yield response(RGB565, PIXELS)

    with (
        patch("scripts.collect_images.CHECKPOINT_FRAMES", 2),
        patch("scripts.collect_images.HTTPConnection", autospec=True) as connection,
    ):
        connection.return_value.getresponse.side_effect = responses()
        main([str(tmp_path), "--count", "3"])
    metadata = json.loads(next(tmp_path.glob("*/session.json")).read_text())
    assert metadata["status"] == "completed"
    assert metadata["frames_saved"] == len(metadata["files"]) == 3


def test_capture_session_from_qemu(tmp_path: Path) -> None:
    address = os.environ.get("COFFEE_POT_ADDRESS", "")
    if not address.startswith("127.0.0.1:"):
        pytest.skip("Requires a local QEMU address")
    main([address, str(tmp_path), "--count", "2"])
    (folder,) = tmp_path.iterdir()
    metadata = json.loads((folder / "session.json").read_text())
    assert metadata["device_id"] == "qemu-esp32s3"
    assert metadata["camera"] == {**CAMERA, "width": 160, "height": 120}
    assert metadata["frames_saved"] == len(metadata["files"]) == 2
    for entry in metadata["files"]:
        data = (folder / entry["filename"]).read_bytes()
        assert len(data) == 160 * 120 * 2
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        timestamp = entry["captured_at_utc"]
        if timestamp is not None:
            assert len(timestamp) == 24
            datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S.%fZ")


@pytest.mark.parametrize(("status", "body"), [(404, b""), (200, b'{"device_id": " "}'), (200, b"[]")])
def test_unknown_device_id_warns_and_preserves_capture(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: int, body: bytes
) -> None:
    with patch("scripts.collect_images.HTTPConnection", autospec=True) as connection:
        connection.return_value.getresponse.side_effect = [
            response("application/json", body, status),
            json_response(CAMERA),
            json_response({"on": True}),
            response(RGB565, PIXELS),
        ]
        main([str(tmp_path), "--count", "1"])
    assert "Device ID unknown" in capsys.readouterr().err
    metadata = json.loads(next(tmp_path.glob("*/session.json")).read_text())
    assert metadata["device_id"] is None
    assert metadata["camera"] == CAMERA
    assert metadata["frames_saved"] == 1


@pytest.mark.parametrize(
    "invalid",
    [{"sensor": ""}, {"width": 0}, {"height": True}, {"pixel_format": "JPEG"}, {"byte_order": None}],
)
def test_invalid_camera_config_stops_before_capture(tmp_path: Path, invalid: dict[str, object]) -> None:
    with patch("scripts.collect_images.HTTPConnection", autospec=True) as connection:
        connection.return_value.getresponse.side_effect = [json_response(DEVICE), json_response(CAMERA | invalid)]
        with pytest.raises(SystemExit) as error:
            main([str(tmp_path), "--count", "1"])
    assert error.value.code == 1
    metadata = json.loads(next(tmp_path.glob("*/session.json")).read_text())
    assert metadata["status"] == "failed"
    assert metadata["frames_saved"] == 0
    assert metadata["files"] == []
    assert not list(tmp_path.glob("*/*.raw"))


def test_changed_layout_preserves_only_matching_frames(tmp_path: Path) -> None:
    with patch("scripts.collect_images.HTTPConnection", autospec=True) as connection:
        connection.return_value.getresponse.side_effect = [
            json_response(DEVICE),
            json_response(CAMERA),
            json_response({"on": True}),
            response(RGB565, PIXELS),
            response(RGB565.replace("big-endian", "little-endian"), PIXELS[::-1]),
        ]
        with pytest.raises(SystemExit) as error:
            main([str(tmp_path), "--count", "2"])
    assert error.value.code == 1
    metadata = json.loads(next(tmp_path.glob("*/session.json")).read_text())
    assert metadata["status"] == "failed"
    assert "/camera/config" in metadata["error"]
    assert metadata["camera"] == CAMERA
    assert metadata["frames_saved"] == 1
    (frame,) = tmp_path.glob("*/*.raw")
    assert frame.read_bytes() == PIXELS
    assert metadata["files"] == [
        {"filename": frame.name, "sha256": hashlib.sha256(PIXELS).hexdigest(), "captured_at_utc": None}
    ]


@pytest.mark.parametrize("body", [b"", b'{"on":"false"}', b'{"on":1}', b'{"on":true}' + b" " * 512])
def test_unknown_led_does_not_prevent_capture(tmp_path: Path, capsys: pytest.CaptureFixture[str], body: bytes) -> None:
    with patch("scripts.collect_images.HTTPConnection", autospec=True) as connection:
        connection.return_value.getresponse.side_effect = [
            json_response(DEVICE),
            json_response(CAMERA),
            response("application/json", body),
            response(RGB565, PIXELS),
        ]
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
            json_response(DEVICE),
            json_response(CAMERA),
            json_response({"on": True}),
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
    assert metadata["device_id"] == DEVICE["device_id"]
    assert metadata["camera"] == CAMERA
    assert metadata["frames_saved"] == 1
    assert metadata["status"] == ("stopped" if stopped else "failed")
    if not stopped:
        assert "camera disconnected" in metadata["error"]
    assert metadata["ended_at_utc"] >= metadata["session_id"]
    (frame,) = folder.glob("*.raw")
    assert frame.read_bytes() == PIXELS
    assert metadata["files"] == [
        {"filename": frame.name, "sha256": hashlib.sha256(PIXELS).hexdigest(), "captured_at_utc": None}
    ]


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
