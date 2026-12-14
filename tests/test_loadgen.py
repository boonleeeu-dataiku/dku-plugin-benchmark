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
    recs = [{"latency_ms": 10.0, "ok": True, "error": None},
            {"latency_ms": 30.0, "ok": True, "error": None},
            {"latency_ms": 999.0, "ok": False, "error": "HTTP 500"}]
    s = lg.summarize(recs, 2.0, "closed", concurrency=2)
    assert s["total"] == 3 and s["failed"] == 1 and s["errors"] == {"HTTP 500": 1}
    assert s["latency_ms"] == 20.0 and s["max_ms"] == 30.0
    assert s["rps"] == 1.5


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # allow keep-alive
    delay = 0.02
    status = 200
    reply = b"{}"
    seen = []

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        type(self).seen.append((self.headers.get("Content-Type"), self.headers.get("Authorization"),
                                self.rfile.read(n)))
        time.sleep(type(self).delay)
        self.send_response(type(self).status)
        self.send_header("Content-Length", str(len(type(self).reply)))
        self.end_headers()
        self.wfile.write(type(self).reply)

    def log_message(self, *a):
        pass


class _Server(ThreadingHTTPServer):
    # the default queue of 5 overflows when several new connections arrive at once; on Linux the client then retries
    # after about 1 s, a straggler no test asked for
    request_queue_size = 128


@pytest.fixture
def server():
    pytest.importorskip("aiohttp")
    _Handler.delay, _Handler.status, _Handler.seen, _Handler.reply = 0.02, 200, [], b"{}"
    srv = _Server(("127.0.0.1", 0), _Handler)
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


def test_new_connection_per_request_by_default(server):
    ports = []
    orig = _Handler.do_POST

    def spy(self):
        ports.append(self.client_address[1])
        orig(self)
    _Handler.do_POST = spy
    try:
        lg.run_load(server, "{}", n=12, concurrency=1)
        assert len(set(ports)) == 12
        ports.clear()
        lg.run_load(server, "{}", n=12, concurrency=1, keep_alive=True)
        assert len(set(ports)) == 1
    finally:
        _Handler.do_POST = orig


def test_python_generator_is_closed_loop_only(server):
    # open loop (a fixed rate) is vegeta only: the Python generator takes no rate
    with pytest.raises(TypeError):
        lg.run_load(server, "{}", n=5, concurrency=1, rate=100)
    s = lg.run_load(server, "{}", n=5, concurrency=1)
    assert s["mode"] == "closed" and s["target_rate"] is None and s["generator"] == "python"


def test_http_errors_are_failures(server):
    _Handler.status = 500
    s = lg.run_load(server, "{}", n=5, concurrency=2)
    assert s["failed"] == 5 and s["errors"] == {"HTTP 500": 5}


def test_first_error_body_is_captured(server):
    _Handler.status = 400
    _Handler.reply = b'{"error": "missing feature amount"}'
    s = lg.run_load(server, "{}", n=5, concurrency=2)
    assert s["error_samples"] == {"HTTP 400": '{"error": "missing feature amount"}'}


def test_error_body_is_truncated():
    assert lg._body_snippet(b"x" * 2000).endswith("...") and len(lg._body_snippet(b"x" * 2000)) == lg.ERROR_BODY_LIMIT + 3
    assert lg._body_snippet(b"") is None


def test_vegeta_error_body_is_decoded():
    import base64
    line = json.dumps({"code": 400, "timestamp": "2026-01-01T00:00:00Z", "latency": 1000000, "error": "",
                       "body": base64.b64encode(b"bad feature").decode()})
    records, _ = lg.parse_vegeta_json(line)
    assert records[0]["body"] == "bad feature"


def test_closed_loop_duration_limited(server):
    s = lg.run_load(server, "{}", n=0, concurrency=2, duration_s=0.5)
    assert 0.45 <= s["wall_s"] < 1.0  # runs for the time limit, not a request count
    assert s["total"] > 10 and s["failed"] == 0


def test_timed_run_throughput_counts_requests_inside_the_window(server):
    s = lg.run_load(server, "{}", n=0, concurrency=2, duration_s=0.5)
    assert 0 < s["rps"] <= s["total"] / 0.5 + 1e-9    # requests finished in the window / window, never above total / window


def test_abort_event_stops_the_run_early(server):
    import threading
    abort = threading.Event()
    threading.Timer(0.3, abort.set).start()
    s = lg.run_load(server, "{}", n=0, concurrency=2, duration_s=5, abort=abort)
    assert s["wall_s"] < 2.0          # a 5 s run stopped soon after the event was set


def test_generator_load_flags_saturation():
    low = lg.generator_load(0.3, 1.0)
    assert abs(low["generator_cpu_pct"] - 30.0) < 1e-9 and not low["generator_bound"]
    assert lg.generator_load(0.95, 1.0)["generator_bound"]
    # vegeta budget is all cores: 3 CPU-seconds in 1s on 8 cores is fine, on 2 cores it is saturated
    assert not lg.generator_load(3.0, 1.0, 8.0)["generator_bound"]
    assert lg.generator_load(1.9, 1.0, 2.0)["generator_bound"]
    # a late-waking event loop alone marks the generator as bound
    assert lg.generator_load(0.1, 1.0, 1.0, loop_lag_p99_ms=50.0)["generator_bound"]
    # ordinary scheduling jitter (a few ms) with an idle generator is not saturation
    assert not lg.generator_load(0.2, 1.0, 1.0, loop_lag_p99_ms=5.0)["generator_bound"]
    assert lg.generator_load(0.1, 0.0)["generator_cpu_pct"] is None


def test_run_load_reports_generator_load(server):
    s = lg.run_load(server, "{}", n=30, concurrency=3)
    assert s["generator_cpu_pct"] is not None and 0 <= s["generator_cpu_pct"] < 1000
    assert s["loop_lag_p99_ms"] is not None
    assert s["generator_bound"] in (True, False)


def test_connection_refused_is_failure():
    pytest.importorskip("aiohttp")
    s = lg.run_load("http://127.0.0.1:1/x", "{}", n=3, concurrency=1)
    assert s["failed"] == 3 and s["latency_ms"] is None


# ---------------- vegeta (parser, args and plumbing; the real binary is not required) ----------------

VEGETA_JSON = "\n".join([
    '{"attack":"","seq":0,"code":200,"timestamp":"2026-01-01T00:00:00.000000000Z","latency":10000000,"error":""}',
    '{"attack":"","seq":1,"code":200,"timestamp":"2026-01-01T00:00:00.500000000Z","latency":30000000,"error":""}',
    '{"attack":"","seq":2,"code":503,"timestamp":"2026-01-01T00:00:01.000000000Z","latency":5000000,"error":""}',
    '{"attack":"","seq":3,"code":0,"timestamp":"2026-01-01T00:00:01.500000000+00:00","latency":1000000,"error":"dial tcp: connection refused"}',
])


def test_parse_vegeta_json():
    records, wall = lg.parse_vegeta_json(VEGETA_JSON)
    assert [r["ok"] for r in records] == [True, True, False, False]
    assert records[0]["latency_ms"] == 10.0
    assert records[2]["error"] == "HTTP 503"
    assert records[3]["error"].startswith("dial tcp")
    assert abs(wall - 1.501) < 1e-6  # first send -> last send + its latency
    s = lg.summarize(records, wall, "open", target_rate=2, generator="vegeta")
    assert s["failed"] == 2 and s["latency_ms"] == 20.0 and s["mode"] == "open"


def test_vegeta_attack_args():
    a = lg.build_vegeta_attack_args("/bin/vegeta", "/tmp/b.json", 50, 2.0, 30, api_key="k")
    assert a[:2] == ["/bin/vegeta", "attack"] and "-rate=50" in a and "-duration=2.000s" in a
    assert "-body=/tmp/b.json" in a and "-timeout=30s" in a
    assert "-header=Authorization: Basic azo=" in a and not any(x.startswith("-max-workers") for x in a)
    c = lg.build_vegeta_attack_args("/bin/vegeta", "/tmp/b.json", 0, 3, 30, max_workers=8)
    assert "-rate=0" in c and "-max-workers=8" in c
    assert "-keepalive=false" in a and "-keepalive=false" in c
    d = lg.build_vegeta_attack_args("/bin/vegeta", "/tmp/b.json", 50, 2.0, 30, keep_alive=True)
    assert "-keepalive=false" not in d


def test_find_vegeta_missing(tmp_path):
    with pytest.raises(Exception) as e:
        lg.find_vegeta(str(tmp_path / "nope"))
    assert "vegeta is not installed" in str(e.value)


def test_run_vegeta_plumbing(tmp_path):
    fake = tmp_path / "vegeta"
    canned = tmp_path / "canned.json"
    canned.write_text(VEGETA_JSON)
    fake.write_text('#!/bin/sh\n'
                    'if [ "$1" = "attack" ]; then cat > "%s/targets.txt"; printf "%%s\\n" "$@" > "%s/args.txt"; fi\n'
                    'if [ "$1" = "encode" ]; then cat "%s"; fi\n' % (tmp_path, tmp_path, canned))
    fake.chmod(0o755)
    s = lg.run_vegeta("http://h/x", '{"a":1}', 100, 4, rate=50, api_key=None, timeout_s=10,
                      workdir=str(tmp_path), vegeta_path=str(fake))
    assert (tmp_path / "targets.txt").read_text() == "POST http://h/x\n"
    args = (tmp_path / "args.txt").read_text().split("\n")
    assert "-rate=50" in args and "-duration=2.000s" in args  # 100 requests at 50/s
    assert s["generator"] == "vegeta" and s["mode"] == "open" and s["total"] == 4


def test_vegeta_insecure_flag_only_when_not_verifying():
    a = lg.build_vegeta_attack_args("/bin/vegeta", "/tmp/b.json", 50, 2.0, 30)
    assert "-insecure" not in a
    b = lg.build_vegeta_attack_args("/bin/vegeta", "/tmp/b.json", 50, 2.0, 30, verify_ssl=False)
    assert "-insecure" in b


@pytest.fixture
def https_server(tmp_path):
    pytest.importorskip("aiohttp")
    import shutil
    import ssl
    import subprocess
    if not shutil.which("openssl"):
        pytest.skip("openssl not available")
    cert, key = str(tmp_path / "c.pem"), str(tmp_path / "k.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", cert,
                    "-days", "1", "-subj", "/CN=localhost"], check=True, capture_output=True)
    _Handler.delay, _Handler.status, _Handler.seen, _Handler.reply = 0.0, 200, [], b"{}"
    srv = _Server(("127.0.0.1", 0), _Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "https://127.0.0.1:%d/x" % srv.server_address[1]
    srv.shutdown()


def test_self_signed_https_fails_unless_verification_is_off(https_server):
    strict = lg.run_load(https_server, "{}", n=3, concurrency=1)
    assert strict["failed"] == 3  # self-signed certificate is rejected by default
    relaxed = lg.run_load(https_server, "{}", n=3, concurrency=1, verify_ssl=False)
    assert relaxed["failed"] == 0 and relaxed["total"] == 3


def test_run_vegeta_closed_loop_uses_duration_and_workers(tmp_path):
    fake = tmp_path / "vegeta"
    canned = tmp_path / "canned.json"
    canned.write_text(VEGETA_JSON)
    fake.write_text('#!/bin/sh\n'
                    'if [ "$1" = "attack" ]; then cat > /dev/null; printf "%%s\\n" "$@" > "%s/args.txt"; fi\n'
                    'if [ "$1" = "encode" ]; then cat "%s"; fi\n' % (tmp_path, canned))
    fake.chmod(0o755)
    s = lg.run_vegeta("http://h/x", "{}", 5000, 4, rate=None, workdir=str(tmp_path), vegeta_path=str(fake),
                      ramp_seconds=30)
    args = (tmp_path / "args.txt").read_text().split("\n")
    assert "-rate=0" in args and "-duration=30.000s" in args and "-max-workers=4" in args
    assert s["generator"] == "vegeta" and s["mode"] == "closed"


# ---------------- Apache Bench generator CPU ----------------

def _fake_ab(tmp_path, body):
    """Executable stand-in for ab: runs `body` as a Python script, then prints a line."""
    fake = tmp_path / "ab"
    fake.write_text("#!%s\n%s\nprint('ab output')\n" % (sys.executable, body))
    fake.chmod(0o755)
    return str(fake)


@pytest.mark.skipif(lg._children_cpu_s() is None, reason="child CPU time not available on this platform")
def test_run_ab_measures_a_busy_generator(tmp_path):
    # interpreter start-up counts as wall time, so only assert "clearly busy", not the exact warning threshold
    busy = "import time\nt=time.process_time()\nwhile time.process_time()-t<1.0: pass"
    text, gen = lg.run_ab([_fake_ab(tmp_path, busy)])
    assert text.strip() == "ab output"
    assert gen["generator_cpu_pct"] > 60
    assert gen["loop_lag_p99_ms"] is None


def test_run_ab_flags_saturation_against_one_core(tmp_path, monkeypatch):
    cpu = iter([10.0, 10.0 + 0.9 * 1.0])   # placeholders, rescaled below to a known ratio
    clock = iter([100.0, 101.0])           # 1.0 s wall
    monkeypatch.setattr(lg.time, "perf_counter", lambda: next(clock))
    monkeypatch.setattr(lg, "_children_cpu_s", lambda: next(cpu))
    text, gen = lg.run_ab([_fake_ab(tmp_path, "pass")])
    assert abs(gen["generator_cpu_pct"] - 90.0) < 1e-6 and gen["generator_bound"] is True   # 0.9 core-s in 1 s > 80%
    cpu = iter([10.0, 10.5])
    clock = iter([100.0, 101.0])
    text, gen = lg.run_ab([_fake_ab(tmp_path, "pass")])
    assert abs(gen["generator_cpu_pct"] - 50.0) < 1e-6 and gen["generator_bound"] is False


@pytest.mark.skipif(lg._children_cpu_s() is None, reason="child CPU time not available on this platform")
def test_run_ab_idle_generator_is_not_bound(tmp_path):
    text, gen = lg.run_ab([_fake_ab(tmp_path, "import time\ntime.sleep(0.6)")])
    assert text.strip() == "ab output"
    assert gen["generator_cpu_pct"] < 20
    assert gen["generator_bound"] is False


def test_run_ab_without_child_cpu_support(tmp_path, monkeypatch):
    monkeypatch.setattr(lg, "_children_cpu_s", lambda: None)
    text, gen = lg.run_ab([_fake_ab(tmp_path, "pass")])
    assert text.strip() == "ab output" and gen is None


def test_run_ab_failure_message_includes_what_ab_printed(tmp_path):
    body = "import sys\nsys.stderr.write('apr_socket_recv: Connection reset by peer (54)\\n')\nsys.exit(3)"
    with pytest.raises(RuntimeError) as e:
        lg.run_ab([_fake_ab(tmp_path, body)])
    msg = str(e.value)
    assert "exit status 3" in msg and "Connection reset by peer (54)" in msg


def test_run_ab_failure_without_output_and_long_output(tmp_path):
    with pytest.raises(RuntimeError) as e:
        lg.run_ab([_fake_ab(tmp_path, "import sys\nsys.exit(1)")])   # exits before printing anything
    assert "exit status 1" in str(e.value) and "printed nothing" in str(e.value)
    msg = lg._ab_failure_message(1, b"", b"y" * 5000)   # long output keeps only the tail
    assert msg.count("y") == 800 and "It reported: ..." in msg
    assert "printed nothing" in lg._ab_failure_message(2, b"", b"")
    assert "boom" in lg._ab_failure_message(2, b"boom", b"")   # falls back to stdout when stderr is empty


def test_fixed_count_throughput_is_not_stretched_by_the_drain(server):
    s = lg.run_load(server, "{}", n=200, concurrency=8)
    assert s["total"] == 200
    # requests finished before the last one started / that time: close to total / wall when there is no straggler
    assert 0.8 * s["total"] / s["wall_s"] <= s["rps"] <= 1.2 * s["total"] / s["wall_s"]


@pytest.mark.parametrize("n,min_s,extended", [(5, 0.4, True), (400, 0.05, False)])
def test_min_duration_keeps_sending_until_both_count_and_time_are_met(monkeypatch, n, min_s, extended):
    import asyncio
    import time

    async def fake_request(session, url, body, headers, records):
        start = time.perf_counter()
        await asyncio.sleep(0.005)
        end = time.perf_counter()
        records.append({"latency_ms": (end - start) * 1000.0, "ok": True, "error": None, "body": None, "end": end})

    monkeypatch.setattr(lg, "_one_request", fake_request)
    t0 = time.perf_counter()
    out = lg.run_load("http://127.0.0.1:9", "{}", n, 4, min_duration_s=min_s)
    assert time.perf_counter() - t0 >= min_s
    assert (out["total"] > n) if extended else (out["total"] == n)
    assert out["rps"] > 100


def _vegeta_line(seq, error, code=0):
    return json.dumps({"attack": "", "seq": seq, "code": code, "timestamp": "2026-01-01T00:00:%02d.000000000Z" % (seq % 60),
                       "latency": 1000000, "error": error})


def test_vegeta_connection_errors_are_one_kind_whatever_the_port():
    """F28: Go names each connection by its addresses, so every connection's error was a kind of its own (17,000
    rows in one report). The label keeps what went wrong, not which connection."""
    url = 'Post "http://10.0.0.2:13000/public/api/v1/s/e/predict": '
    lines = [_vegeta_line(i, url + "read tcp 10.0.0.1:%d->10.0.0.2:13000: read: connection reset by peer" % (40000 + i))
             for i in range(50)]
    lines += [_vegeta_line(50 + i, url + "dial tcp 0.0.0.0:0->10.0.0.2:13000: bind: address already in use")
              for i in range(3)]
    lines += [_vegeta_line(60, url + "dial tcp 10.0.0.2:13000: connect: connection refused"),
              _vegeta_line(61, url + "dial tcp: lookup api-node on 127.0.0.53:53: no such host"),
              _vegeta_line(62, url + "context deadline exceeded (Client.Timeout exceeded while awaiting headers)")]
    records, _ = lg.parse_vegeta_json("\n".join(lines))
    s = lg.summarize(records, 1.0, "open", target_rate=10, generator="vegeta")
    assert s["errors"] == {"read: connection reset by peer": 50, "dial: bind: address already in use": 3,
                           "dial: connect: connection refused": 1,
                           "dial tcp: lookup api-node on 127.0.0.53:53: no such host": 1,
                           "context deadline exceeded (Client.Timeout exceeded while awaiting headers)": 1}


def test_a_long_error_is_cut_between_words():
    label = lg.vegeta_error_label("x " * 80)
    assert label.endswith("...") and len(label) <= lg.ERROR_LABEL_LIMIT + 3 and " ..." not in label


def test_summarize_keeps_the_most_frequent_error_kinds():
    """F28: whatever the labels, a result holds a bounded number of error kinds; the rest are counted together."""
    records = [{"latency_ms": 1.0, "ok": False, "error": "kind %d" % i, "body": None}
               for i in range(30) for _ in range(i + 1)]
    s = lg.summarize(records, 1.0, "closed", concurrency=1)
    assert len(s["errors"]) == lg.ERROR_KINDS_KEPT + 1
    assert s["errors"]["kind 29"] == 30
    assert s["errors"]["20 other kinds of error"] == sum(range(1, 21))
    assert sum(s["errors"].values()) == s["failed"]


def test_vegeta_open_loop_served_counts_the_successes_inside_the_run(tmp_path):
    """F29: throughput counts every answer inside the attack, quick rejections included; served counts the
    successes. 2 s attack: 10 fast 503s and 2 successes inside it, 1 success after it."""
    lines = [_vegeta_line(i, "", 503) for i in range(10)]
    lines += [json.dumps({"attack": "", "seq": 10 + i, "code": 200, "timestamp": "2026-01-01T00:00:01.000000000Z",
                          "latency": 10000000, "error": ""}) for i in range(2)]
    lines.append(json.dumps({"attack": "", "seq": 12, "code": 200, "timestamp": "2026-01-01T00:00:01.500000000Z",
                             "latency": 900000000, "error": ""}))
    lines = [l.replace("00:00:%02d" % (i % 60), "00:00:00", 1) if i < 10 else l for i, l in enumerate(lines)]
    fake, canned = tmp_path / "vegeta", tmp_path / "canned.json"
    canned.write_text("\n".join(lines))
    fake.write_text('#!/bin/sh\nif [ "$1" = "encode" ]; then cat "%s"; fi\n' % canned)
    fake.chmod(0o755)
    s = lg.run_vegeta("http://h/x", "{}", 100, 4, rate=50, workdir=str(tmp_path), vegeta_path=str(fake))
    assert s["rps"] == 6.0 and s["served_rps"] == 1.0
