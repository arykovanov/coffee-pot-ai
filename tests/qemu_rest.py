"""Check the HTTP routes of an already running QEMU instance."""

import os
from contextlib import closing
from http.client import HTTPConnection, HTTPException


def request(address: str, method: str, path: str, body: str | None = None) -> None:
    headers = {"Content-Type": "application/json"} if body is not None else {}
    with closing(HTTPConnection(address, timeout=10)) as client:
        client.request(method, path, body=body, headers=headers)
        with client.getresponse() as response:
            response.read()
            print(f"{method} {path} -> {response.status}", flush=True)
            if response.status != 200:
                raise RuntimeError(f"{method} {path} returned HTTP {response.status}")


def check_routes(address: str) -> None:
    request(address, "GET", "/")
    request(address, "GET", "/device/info")
    request(address, "GET", "/camera/config")
    request(address, "GET", "/camera/frame")
    request(address, "GET", "/led/config")
    request(address, "POST", "/led/off")
    request(address, "POST", "/led/on")
    request(address, "POST", "/led/config", '{"pin":1,"on":true}')
    request(address, "POST", "/buzz/config", '{"pin":2}')
    request(address, "POST", "/buzz")
    request(address, "GET", "/")


def test_rest_api() -> None:
    import pytest

    address = os.environ.get("COFFEE_POT_ADDRESS", "")
    if not address.startswith("127.0.0.1:"):
        pytest.skip("LED and buzzer commands require a local QEMU address")
    check_routes(address)


if __name__ == "__main__":
    address = "127.0.0.1:" + (os.environ.get("QEMU_HTTP_PORT") or "8081")
    try:
        check_routes(address)
    except (OSError, HTTPException, RuntimeError) as error:
        raise SystemExit(f"REST check failed at {address}: {error}") from error
