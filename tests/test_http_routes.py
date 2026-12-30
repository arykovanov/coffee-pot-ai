"""Check HTTP routing without changing the board's configuration."""

import json
import os
from contextlib import closing
from http.client import HTTPConnection

import pytest


def test_device_id_is_stable() -> None:
    address = os.environ.get("COFFEE_POT_ADDRESS")
    if not address:
        pytest.skip("Set COFFEE_POT_ADDRESS to the board hostname or host:port")

    ids = []
    with closing(HTTPConnection(address, timeout=10)) as client:
        for _ in range(2):
            client.request("GET", "/device/info")
            with client.getresponse() as response:
                assert response.status == 200
                assert response.headers.get_content_type() == "application/json"
                device_id = json.loads(response.read())["device_id"]
                assert isinstance(device_id, str) and device_id.strip()
                ids.append(device_id)
    assert ids[0] == ids[1]
    if address.startswith("127.0.0.1:"):
        assert ids[0] == "qemu-esp32s3"


def test_led_config_routes_by_method() -> None:
    address = os.environ.get("COFFEE_POT_ADDRESS")
    if not address:
        pytest.skip("Set COFFEE_POT_ADDRESS to the board hostname or host:port")

    with closing(HTTPConnection(address, timeout=10)) as client:
        client.request("GET", "/led/config")
        with client.getresponse() as response:
            assert response.status == 200
            config = json.loads(response.read())
            assert isinstance(config["on"], bool)

        # Exercise JSON parsing without sending a command to switch the LED.
        payload = json.dumps({"pin": config["pin"]})
        client.request("POST", "/led/config", body=payload, headers={"Content-Type": "application/json"})
        with client.getresponse() as response:
            assert response.status == 400
            assert response.read() == b"Invalid 'On' field"
