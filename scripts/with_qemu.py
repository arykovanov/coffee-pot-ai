"""Run a command against one temporary instance of the built firmware."""

import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path

FIRMWARE = Path(__file__).resolve().parents[1] / "firmware"


def wait_for_http(process: subprocess.Popen[bytes], address: str) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("QEMU exited before the HTTP server was ready")
        try:
            with closing(HTTPConnection(address, timeout=2)) as client:
                client.request("GET", "/")
                with client.getresponse() as response:
                    response.read()
                    if response.status != 200:
                        raise RuntimeError(f"GET / returned HTTP {response.status}")
                    return
        except (OSError, HTTPException):
            time.sleep(0.5)
    raise TimeoutError(f"No HTTP response from {address} within 60 seconds")


def main(command: list[str]) -> int:
    if not command:
        raise SystemExit("Usage: python scripts/with_qemu.py COMMAND [ARG ...]")

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    address = f"127.0.0.1:{port}"
    env = {**os.environ, "QEMU_HTTP_PORT": str(port), "COFFEE_POT_ADDRESS": address}

    with subprocess.Popen(
        ["idf.py", "qemu"],
        cwd=FIRMWARE,
        env=env,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    ) as process:
        try:
            wait_for_http(process, address)
            return subprocess.run(command, env=env).returncode
        finally:
            # idf.py and its QEMU child share a dedicated process group.
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
