"""Verify synthetic MP4s through decoding, HTTP delivery, and Chromium playback."""

from argparse import ArgumentParser
from fractions import Fraction
from base64 import b64decode
from contextlib import contextmanager, suppress
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from re import fullmatch
from json import dumps, loads
from pathlib import Path
from subprocess import DEVNULL, Popen, TimeoutExpired, check_output, run
from sys import executable
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.request import Request, urlopen

from websocket import WebSocketConnectionClosedException, create_connection



def eventually(read, seconds=10):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        result = read()
        if result:
            return result
        sleep(0.05)
    raise AssertionError("Browser did not reach the expected state")


@contextmanager
def browser(executable):
    with TemporaryDirectory(prefix="instructional-preview-") as profile, Popen(
        [executable, "--headless", "--remote-debugging-port=0", f"--user-data-dir={profile}",
         "--autoplay-policy=no-user-gesture-required", "about:blank"],
        stdout=DEVNULL, stderr=DEVNULL,
    ) as process:
        try:
            endpoint = Path(profile) / "DevToolsActivePort"
            port = eventually(lambda: endpoint.read_text().splitlines()[0] if endpoint.is_file() else None)
            with urlopen(f"http://localhost:{port}/json/list", timeout=5) as request:
                address = loads(request.read())[0]["webSocketDebuggerUrl"]
            connection = create_connection(address, suppress_origin=True, timeout=10)
            try:
                yield connection
            finally:
                # Let Chromium flush profile writers before removing the temporary profile.
                with suppress(WebSocketConnectionClosedException):
                    connection.send(dumps({"id": 0, "method": "Browser.close"}))
                connection.close()
                with suppress(TimeoutExpired):
                    process.wait(timeout=5)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


class Session:
    def __init__(self, socket):
        self.socket = socket
        self.message_id = 0

    def call(self, method, **params):
        self.message_id += 1
        self.socket.send(dumps({"id": self.message_id, "method": method, "params": params}))
        while True:
            result = loads(self.socket.recv())
            if result.get("id") == self.message_id:
                if "error" in result:
                    raise AssertionError(result["error"])
                return result["result"]

    def script(self, expression):
        result = self.call(
            "Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True,
        )
        if "exceptionDetails" in result:
            raise AssertionError(result["exceptionDetails"])
        return result["result"].get("value")


def byte_range(header, length):
    match = fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", header)
    if not match or not any(match.groups()):
        raise ValueError("Expected one byte range")
    start, end = match.groups()
    if not start:
        first, last = max(0, length - int(end)), length - 1
    else:
        first, last = int(start), min(length - 1, int(end)) if end else length - 1
    if first > last:
        raise ValueError("The requested range is outside the media")
    return first, last


def handler_for(directory):
    files = {"/" + path.name: path for path in directory.glob("*.mp4")}

    class ReviewHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                page = (directory / "index.html").read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(page)
            elif self.path in files:
                self.serve_video(files[self.path])
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def serve_video(self, path):
            try:
                source = path.open("rb")
            except OSError:
                self.send_error(HTTPStatus.NOT_FOUND, "Video file unavailable")
                return
            with source:
                length = source.seek(0, 2)
                header = self.headers.get("Range")
                if header is None:
                    first, last = 0, length - 1
                    self.send_response(HTTPStatus.OK)
                else:
                    try:
                        first, last = byte_range(header, length)
                    except ValueError:
                        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                        self.send_header("Content-Range", f"bytes */{length}")
                        self.end_headers()
                        return
                    self.send_response(HTTPStatus.PARTIAL_CONTENT)
                    self.send_header("Content-Range", f"bytes {first}-{last}/{length}")
                remaining = last - first + 1
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(remaining))
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                source.seek(first)
                # Browsers can close a request when the user seeks elsewhere.
                with suppress(BrokenPipeError, ConnectionResetError):
                    while remaining and (block := source.read(min(65536, remaining))):
                        self.wfile.write(block)
                        remaining -= len(block)

    return ReviewHandler


@contextmanager
def serve(directory):
    handler = handler_for(directory)
    with ThreadingHTTPServer(("localhost", 0), handler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://localhost:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()
