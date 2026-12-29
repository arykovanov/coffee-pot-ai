"""Read-only integration check for an ESP32-S3 or a camera-equipped test image."""

import json
import os
from contextlib import closing
from http.client import HTTPConnection

import pytest

from scripts.collect_images import read_frame


def test_camera_config_matches_frame() -> None:
    address = os.environ.get("COFFEE_POT_ADDRESS")
    if not address:
        pytest.skip("Set COFFEE_POT_ADDRESS to the board hostname or host:port")

    with closing(HTTPConnection(address, timeout=10)) as camera:
        camera.request("GET", "/camera/config")
        with camera.getresponse() as response:
            assert response.status == 200
            assert response.headers.get_content_type() == "application/json"
            config = json.loads(response.read())

        assert set(config) == {"sensor", "width", "height", "pixel_format", "byte_order"}
        assert config["sensor"] == "OV7670"
        assert (config["width"], config["height"]) in {(160, 120), (320, 240), (640, 480)}
        assert config["pixel_format"] == "RGB565"
        assert config["byte_order"] == "big-endian"

        # Request more frames than the two buffers in the current driver.
        expected = f"{config['width']}x{config['height']}_rgb565_{config['byte_order']}"
        for _ in range(3):
            camera.request("GET", "/camera/frame")
            with camera.getresponse() as response:
                layout, _ = read_frame(response)
            assert layout == expected
