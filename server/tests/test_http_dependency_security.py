"""Check the HTTP client security boundaries with real requests and a local server."""

import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import httpx2
import pytest


@pytest.mark.parametrize(
    "headers,content",
    [
        ({"Content-Length": "3"}, iter([b"abc"])),
        ({"Transfer-Encoding": "chunked"}, b"abc"),
    ],
)
def test_request_does_not_add_conflicting_framing_headers(headers, content):
    request = httpx2.Request("POST", "https://example.test", headers=headers, content=content)
    assert not {"content-length", "transfer-encoding"} <= set(request.headers)
    assert all(request.headers[key] == value for key, value in headers.items())


@pytest.mark.parametrize(
    "file",
    [
        ("upload.txt", b"safe", "text/plain\r\nX-Injected: yes"),
        ("upload.txt", b"safe", "text/plain", {"X-Note": "ok\r\nX-Injected: yes"}),
        ("upload.txt", b"safe", "text/plain", {"X-Note\r\nX-Injected": "yes"}),
    ],
)
def test_multipart_rejects_header_injection(file):
    with pytest.raises(ValueError, match="multipart header"):
        request = httpx2.Request("POST", "https://example.test", files={"upload": file})
        request.read()


def test_multipart_preserves_valid_file_headers():
    request = httpx2.Request(
        "POST", "https://example.test",
        files={"upload": ("upload.txt", b"safe", "text/plain", {"X-Note": "valid"})},
    )
    body = request.read()
    assert b"Content-Type: text/plain\r\n" in body
    assert b"X-Note: valid\r\n" in body
    assert b"\r\n\r\nsafe\r\n" in body


def test_gzip_response_streams_in_bounded_decoded_chunks():
    payload = b"a" * (4 * 1024 * 1024)
    compressed = gzip.compress(payload)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(compressed)))
            self.end_headers()
            self.wfile.write(compressed)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with httpx2.Client(trust_env=False, timeout=5) as client:
            with client.stream("GET", f"http://127.0.0.1:{server.server_port}") as response:
                response.raise_for_status()
                chunks = list(response.iter_bytes())
        assert b"".join(chunks) == payload
        # No application chunk_size: the decoder itself must bound expansion.
        assert max(map(len, chunks)) <= 1024 * 1024
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
