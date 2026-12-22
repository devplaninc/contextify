"""Exercise JSON paths used by tracing, streaming, and checkpoint dependencies."""

import importlib.metadata
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone
from uuid import UUID

import numpy as np
import pytest
from langgraph.checkpoint.postgres.base import BasePostgresSaver
from langgraph_sdk.sse import BytesLineDecoder, SSEDecoder
from langsmith._internal._serde import dumps_json
from pydantic import BaseModel


def test_upstream_orjson_is_not_installed():
    with pytest.raises(importlib.metadata.PackageNotFoundError):
        importlib.metadata.distribution("orjson")
    assert importlib.util.find_spec("orjson") is None


def test_langsmith_preserves_trace_payload_types():
    class Payload(BaseModel):
        label: str
        count: int

    identifier = UUID("12345678-1234-5678-1234-567812345678")
    encoded = dumps_json(
        {
            "id": identifier,
            "created_at": datetime(2026, 12, 22, tzinfo=timezone.utc),
            "model": Payload(label="trace 🟢", count=3),
            "values": np.array([1e-300, 1e300, -0.0], dtype=np.float64),
        }
    )
    assert isinstance(encoded, bytes)
    decoded = json.loads(encoded)
    assert decoded["id"] == str(identifier)
    assert datetime.fromisoformat(decoded["created_at"]) == datetime(
        2026, 12, 22, tzinfo=timezone.utc
    )
    assert decoded["model"] == {"label": "trace 🟢", "count": 3}
    assert decoded["values"] == [1e-300, 1e300, -0.0]


def test_langgraph_decodes_json_across_stream_chunk_boundaries():
    lines, events = BytesLineDecoder(), SSEDecoder()
    wire = (
        'event: updates\r\ndata: {"answer":"ready 🟢","values":[1,2]}\r\n\r\n'.encode()
    )
    decoded = []
    for offset in range(0, len(wire), 3):
        for line in lines.decode(wire[offset : offset + 3]):
            event = events.decode(line)
            if event is not None:
                decoded.append(event)
    assert len(decoded) == 1
    assert decoded[0].event == "updates"
    assert decoded[0].data == {"answer": "ready 🟢", "values": [1, 2]}


def test_postgres_checkpoint_channel_payloads_round_trip():
    saver = BasePostgresSaver()
    values = {"messages": [{"role": "user", "content": "hello 🟢"}], "count": 3}
    blobs = saver._dump_blobs(
        "thread", "namespace", values, {"messages": "1", "count": "2"}
    )
    stored = [
        (channel.encode(), kind.encode(), payload)
        for _, _, channel, _, kind, payload in blobs
    ]
    assert saver._load_blobs(stored) == values


def test_replacement_handles_nested_arrays_numpy_and_released_buffers():
    # Keep native-parser failures isolated from the test runner.
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json
import meteorjson
import numpy as np

for depth in [1, 16, 128, 200]:
    value = ["x" * 255, 1e300, -2, None]
    for _ in range(depth):
        value = [value]
    assert json.loads(meteorjson.dumps(value)) == value
values = np.array([1e-300, -1e-300, 1e300, -1e300] * 4096, dtype=np.float64)
assert json.loads(meteorjson.dumps(values, option=meteorjson.OPT_SERIALIZE_NUMPY)) == values.tolist()
view = memoryview(b'{"secret":"value"}')
view.release()
try:
    meteorjson.loads(view)
except (meteorjson.JSONDecodeError, ValueError):
    pass
else:
    raise AssertionError("released memoryview was accepted")
""",
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr


def test_langsmith_sends_trace_json_to_a_real_http_endpoint():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from queue import Queue
    from threading import Thread

    from langsmith import Client

    received = Queue()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.put((self.path, json.loads(body)))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = Client(
        api_url=f"http://127.0.0.1:{server.server_port}",
        api_key="local-test-key",
        auto_batch_tracing=False,
        timeout_ms=2000,
        info={"version": "0.16.12"},
    )
    try:
        client.create_run(
            "json-migration", {"text": "hello 🟢", "values": [1, 2]}, "chain"
        )
        path, body = received.get(timeout=2)
        assert path == "/runs"
        assert body["name"] == "json-migration"
        assert body["inputs"] == {"text": "hello 🟢", "values": [1, 2]}
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
