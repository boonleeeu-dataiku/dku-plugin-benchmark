import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))
import benchmark_loadgen as lg


def test_percentile():
    v = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert lg.percentile(v, 50) == 3.0
    assert lg.percentile(v, 0) == 1.0 and lg.percentile(v, 100) == 5.0
    assert lg.percentile([], 50) is None
    assert abs(lg.percentile(v, 90) - 4.6) < 1e-9


def test_summarize_counts_failures_separately():
    recs = [{"latency_ms": 10.0, "service_ms": 10.0, "lag_ms": 0.0, "ok": True, "error": None},
            {"latency_ms": 30.0, "service_ms": 30.0, "lag_ms": 0.0, "ok": True, "error": None},
            {"latency_ms": 999.0, "service_ms": 999.0, "lag_ms": 0.0, "ok": False, "error": "HTTP 500"}]
    s = lg.summarize(recs, 2.0, "closed", concurrency=2)
    assert s["total"] == 3 and s["failed"] == 1 and s["errors"] == {"HTTP 500": 1}
    assert s["latency_ms"] == 20.0 and s["max_ms"] == 30.0
    assert s["rps"] == 1.5


class _Handler(BaseHTTPRequestHandler):
    delay = 0.02
    status = 200
    seen = []

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        type(self).seen.append((self.headers.get("Content-Type"), self.headers.get("Authorization"),
                                self.rfile.read(n)))
        time.sleep(type(self).delay)
        self.send_response(type(self).status)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    pytest.importorskip("aiohttp")
    _Handler.delay, _Handler.status, _Handler.seen = 0.02, 200, []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/x" % srv.server_address[1]
    srv.shutdown()


def test_closed_loop(server):
    s = lg.run_load(server, '{"a": 1}', n=40, concurrency=4, api_key="k")
    assert s["total"] == 40 and s["failed"] == 0 and s["mode"] == "closed"
    assert 20 <= s["percentiles_ms"][50] < 200
    ctype, auth, body = _Handler.seen[0]
    assert ctype == "application/json" and auth.startswith("Basic ") and json.loads(body) == {"a": 1}
    # 40 requests / 4 workers * 20ms ~ 0.2s => rps well above serial 50/s
    assert s["rps"] > 60


def test_open_loop_respects_rate(server):
    s = lg.run_load(server, "{}", n=30, concurrency=1, rate=100)
    assert s["mode"] == "open" and s["failed"] == 0
    assert 0.25 <= s["wall_s"] < 0.6  # 30 requests at 100/s ~ 0.3s


def test_open_loop_includes_queueing_delay(server):
    # Server handles ~1 request per 100ms at a time only if serialized; make it slow
    # relative to the rate so intended-time latency must exceed service time.
    _Handler.delay = 0.1
    s = lg.run_load(server, "{}", n=10, concurrency=1, rate=1000)
    assert s["latency_ms"] >= s["service_percentiles_ms"][50] * 0.9


def test_http_errors_are_failures(server):
    _Handler.status = 500
    s = lg.run_load(server, "{}", n=5, concurrency=2)
    assert s["failed"] == 5 and s["errors"] == {"HTTP 500": 5}


def test_connection_refused_is_failure():
    pytest.importorskip("aiohttp")
    s = lg.run_load("http://127.0.0.1:1/x", "{}", n=3, concurrency=1)
    assert s["failed"] == 3 and s["latency_ms"] is None
