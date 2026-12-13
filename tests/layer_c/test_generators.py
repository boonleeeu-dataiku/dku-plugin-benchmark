"""Layer C: the three real load generators against the test server, checked against the server's own log.

Counts and error kinds must match exactly; times within 20% (every check uses delays of 50 ms or more, so the
network adds little). Each test runs in both modes of the workflow (server in the SSH container, and in `kind`).
"""
import base64
import json
import os
import statistics

import pytest

import benchmark_collectors as bc
import benchmark_loadgen as lg
from layerc import BODY, need_env, need_tool, record, save

TIME_SLACK = 0.20


def predict(log):
    return [r for r in log if r["path"].startswith("/public/api/v1/")]


def statuses(log):
    out = {}
    for r in log:
        out[r["status"]] = out.get(r["status"], 0) + 1
    return out


def server_rate(log):
    span = max(r["t_end"] for r in log) - min(r["t_start"] for r in log)
    return len(log) / span


def server_p50_ms(log):
    return statistics.median((r["t_end"] - r["t_start"]) * 1000.0 for r in log)


def close_to(shown, true, slack=TIME_SLACK):
    return abs(shown - true) <= slack * true


def ab_args(url, data_path, n=None, c=1, keep_alive=False, duration=None, api_key=None, csv_path=None):
    """The command line runnable.py's build_ab_args() builds (python-runnables/ab-benchmarking/runnable.py)."""
    args = ["ab"]
    if csv_path:
        args += ["-e", csv_path]
    if api_key:
        args += ["-A", api_key + ":"]
    if keep_alive:
        args.append("-k")
    args += (["-t", str(duration)] if duration else ["-n", str(n)])
    return args + ["-c", str(c), "-l", "-p", data_path, "-T", "application/json", url]


@pytest.fixture
def body_file(tmp_path):
    p = tmp_path / "body.json"
    p.write_text(BODY)
    return str(p)


@pytest.fixture(scope="module")
def vegeta():
    return need_tool("vegeta")


@pytest.fixture(scope="module")
def ab():
    return need_tool("ab")


# --------------------------------------------------------------------------
# Python (asyncio) generator
# --------------------------------------------------------------------------

def test_python_counts_times_and_auth(server, mode):
    server.configure(delay_ms=50, cost_ms=1, tag="py-count")
    r = lg.run_load(server.url, BODY, 200, 8, api_key="layer-c-key")
    log = predict(server.log())
    assert r["total"] == len(log) == 200
    assert r["failed"] == 0 and statuses(log) == {200: 200}
    assert {x["method"] for x in log} == {"POST"}
    assert {x["body_len"] for x in log} == {len(BODY)}
    assert {x["auth"] for x in log} == {"Basic " + base64.b64encode(b"layer-c-key:").decode()}
    p50, true_p50 = r["percentiles_ms"][50], server_p50_ms(log)
    record("python_" + mode, {"rps": r["rps"], "server_rps": server_rate(log), "p50_ms": p50, "server_p50_ms": true_p50})
    assert true_p50 <= p50 <= true_p50 * (1 + TIME_SLACK) + 10
    assert close_to(r["rps"], server_rate(log))


def test_python_timed_run_counts_every_request(server):
    server.configure(delay_ms=50, tag="py-timed")
    r = lg.run_load(server.url, BODY, 0, 4, duration_s=4)
    log = predict(server.log())
    assert r["total"] == len(log) and r["failed"] == 0
    # throughput is the requests that finished inside the 4 s, over 4 s
    inside = sum(1 for x in log if x["t_end"] <= min(y["t_start"] for y in log) + 4.0)
    assert close_to(r["rps"], inside / 4.0)


@pytest.mark.parametrize("keep_alive", [False, True])
def test_python_connections(server, keep_alive):
    server.configure(delay_ms=50, tag="py-ka")
    r = lg.run_load(server.url, BODY, 100, 4, keep_alive=keep_alive)
    log = predict(server.log())
    conns = {x["conn"] for x in log}
    assert r["total"] == len(log) == 100
    if keep_alive:
        assert len(conns) <= 8, "keep-alive asked for, but %d connections for 100 requests" % len(conns)
    else:
        assert len(conns) == 100 and {x["conn_req"] for x in log} == {1}


def test_python_queue_full(server):
    server.configure(workers=2, queue=0, delay_ms=100, tag="py-503")
    r = lg.run_load(server.url, BODY, 200, 12)
    log = predict(server.log())
    n503 = statuses(log).get(503, 0)
    assert r["total"] == len(log) == 200
    assert n503 > 0 and r["failed"] == n503 and r["errors"] == {"HTTP 503": n503}
    assert "Request queue is full" in r["error_samples"]["HTTP 503"]


def test_python_timeout(server):
    server.configure(stall_every=1, stall_ms=3000, tag="py-timeout")
    r = lg.run_load(server.url, BODY, 4, 2, timeout_s=1)
    log = predict(server.log())
    assert r["total"] == 4 and r["errors"] == {"timeout": 4}
    assert len(log) == 4   # every request reached the server
    assert r["max_ms"] is None   # no successful request, so no latency


def test_python_tls_verification():
    tls = os.environ.get("LAYER_C_TLS_URL")
    if not tls and os.environ.get("LAYER_C_MODE") == "kubernetes":
        pytest.skip("TLS is checked in the SSH job only")
    url = need_env("LAYER_C_TLS_URL").rstrip("/") + "/public/api/v1/svc/ep/predict"
    strict = lg.run_load(url, BODY, 3, 1, verify_ssl=True)
    assert strict["failed"] == 3, strict["errors"]
    assert all("Certificate" in k or "SSL" in k for k in strict["errors"]), strict["errors"]
    trusting = lg.run_load(url, BODY, 3, 1, verify_ssl=False)
    assert trusting["failed"] == 0


# --------------------------------------------------------------------------
# Apache Bench
# --------------------------------------------------------------------------

def test_ab_counts_and_times(server, ab, body_file, tmp_path, mode):
    server.configure(delay_ms=50, cost_ms=1, tag="ab-count")
    text, gen = lg.run_ab(ab_args(server.url, body_file, n=200, c=8, csv_path=str(tmp_path / "ab.csv")))
    save("ab-%s.txt" % mode, text)
    log = predict(server.log())
    parsed, details = bc.parse_ab_text(text), bc.parse_ab_details(text)
    assert details["total"] == len(log) == 200
    assert parsed["failed"] == 0 and statuses(log) == {200: 200}
    assert None not in (parsed["rps"], parsed["latency_ms"], details["p50"], details["p95"], details["p99"])
    record("ab_" + mode, {"rps": parsed["rps"], "server_rps": server_rate(log), "p50_ms": details["p50"],
                          "server_p50_ms": server_p50_ms(log), "generator_cpu_pct": (gen or {}).get("generator_cpu_pct")})
    assert close_to(parsed["rps"], server_rate(log))
    assert server_p50_ms(log) - 1 <= details["p50"] <= server_p50_ms(log) * (1 + TIME_SLACK) + 10


def test_ab_queue_full_counts_non_2xx_once(server, ab, body_file):
    server.configure(workers=2, queue=0, delay_ms=100, tag="ab-503")
    text, _ = lg.run_ab(ab_args(server.url, body_file, n=200, c=12))
    log = predict(server.log())
    n503 = statuses(log).get(503, 0)
    parsed = bc.parse_ab_text(text)
    assert n503 > 0
    assert parsed["non_2xx"] == n503 and parsed["failed"] == n503
    assert bc.parse_ab_details(text)["total"] == len(log)


def test_ab_keep_alive_matches_server(server, ab, body_file):
    server.configure(delay_ms=50, tag="ab-ka")
    text, _ = lg.run_ab(ab_args(server.url, body_file, n=100, c=4, keep_alive=True))
    log = predict(server.log())
    reused, total = bc.parse_ab_keepalive(text)
    assert total == len(log) == 100
    assert len({x["conn"] for x in log}) <= 8
    assert reused == sum(1 for x in log if x["keepalive"])


def test_ab_keep_alive_with_a_closing_http10_server(server, ab, body_file):
    """The report says: ab -k sends HTTP/1.0, so a server that closes the connection gives 0 keep-alive requests."""
    server.configure(delay_ms=50, http10=True, tag="ab-http10")
    text, _ = lg.run_ab(ab_args(server.url, body_file, n=40, c=2, keep_alive=True))
    log = predict(server.log())
    assert bc.parse_ab_keepalive(text) == (0, 40)
    assert len({x["conn"] for x in log}) == 40


def test_ab_timed_run(server, ab, body_file, mode):
    """ab -t (used for timed ramp steps): how many started requests does it leave unanswered at the end?"""
    server.configure(delay_ms=200, tag="ab-timed")
    text, _ = lg.run_ab(ab_args(server.url, body_file, c=4, duration=3))
    log = predict(server.log())
    total = bc.parse_ab_details(text)["total"]
    record("ab_timed_" + mode, {"ab_total": total, "server_requests": len(log),
                                "server_answered": sum(1 for x in log if x.get("sent"))})
    assert total <= len(log) <= total + 4


def test_ab_timed_run_mean_time_of_slow_requests(server, ab, body_file, mode):
    """F18: with requests slower than a second, a timed step's mean time per request is what the completed requests
    took, not ab's 'Time per request' (concurrency x time taken / completed), which counts the unanswered ones."""
    server.configure(delay_ms=1500, tag="ab-timed-slow")
    text, _ = lg.run_ab(ab_args(server.url, body_file, c=4, duration=4))
    log = [x for x in predict(server.log()) if x.get("sent")]
    shown = bc.parse_ab_text(text)["latency_ms"]
    record("ab_timed_slow_" + mode, {"latency_ms": shown, "server_p50_ms": server_p50_ms(log), "text": text[-900:]})
    assert close_to(shown, server_p50_ms(log) + 2), (shown, server_p50_ms(log))


# --------------------------------------------------------------------------
# vegeta
# --------------------------------------------------------------------------

def _vegeta(server, vegeta, tmp_path, **kw):
    return lg.run_vegeta(server.url, BODY, kw.pop("n", 0), kw.pop("concurrency", 4), workdir=str(tmp_path),
                         vegeta_path=vegeta, **kw)


def test_vegeta_closed_loop_counts_and_times(server, vegeta, tmp_path, mode):
    server.configure(delay_ms=50, cost_ms=1, tag="vegeta-closed")
    r = _vegeta(server, vegeta, tmp_path, concurrency=4, ramp_seconds=4)
    log = predict(server.log())
    out = lg.subprocess.run([vegeta, "encode", "--to", "json", str(tmp_path / "vegeta_results.bin")],
                            check=True, stdout=lg.subprocess.PIPE).stdout.decode()
    save("vegeta-%s.jsonl" % mode, "\n".join(out.splitlines()[:50]) + "\n")
    assert r["total"] == len(log) and r["failed"] == 0
    assert len({x["conn"] for x in log}) == len(log)   # -keepalive=false: a new connection per request
    record("vegeta_closed_" + mode, {"rps": r["rps"], "server_rps": server_rate(log), "wall_s": r["wall_s"],
                                     "p50_ms": r["percentiles_ms"][50], "server_p50_ms": server_p50_ms(log)})
    assert close_to(r["percentiles_ms"][50], server_p50_ms(log) + 2)
    assert close_to(r["rps"], server_rate(log))


def test_vegeta_open_loop_rate(server, vegeta, tmp_path, mode):
    server.configure(delay_ms=50, tag="vegeta-open")
    r = _vegeta(server, vegeta, tmp_path, n=120, rate=30)   # 4 s at 30 requests/s
    log = predict(server.log())
    assert r["total"] == len(log) == 120 and r["failed"] == 0
    starts = sorted(x["t_start"] for x in log)
    arrival = (len(starts) - 1) / (starts[-1] - starts[0])
    record("vegeta_open_" + mode, {"target": 30, "server_arrival_rate": arrival, "rps": r["rps"]})
    assert close_to(arrival, 30.0, 0.05)


def test_vegeta_keep_alive(server, vegeta, tmp_path):
    server.configure(delay_ms=50, tag="vegeta-ka")
    r = _vegeta(server, vegeta, tmp_path, concurrency=4, ramp_seconds=3, keep_alive=True)
    log = predict(server.log())
    assert r["total"] == len(log)
    assert len({x["conn"] for x in log}) <= 8


def test_vegeta_queue_full(server, vegeta, tmp_path):
    server.configure(workers=2, queue=0, delay_ms=100, tag="vegeta-503")
    r = _vegeta(server, vegeta, tmp_path, concurrency=12, ramp_seconds=3)
    log = predict(server.log())
    n503 = statuses(log).get(503, 0)
    assert r["total"] == len(log) and n503 > 0
    assert r["errors"] == {"HTTP 503": n503}
    assert "Request queue is full" in r["error_samples"]["HTTP 503"]


def test_vegeta_timeout(server, vegeta, tmp_path):
    server.configure(stall_every=1, stall_ms=3000, tag="vegeta-timeout")
    r = _vegeta(server, vegeta, tmp_path, concurrency=2, ramp_seconds=1, timeout_s=1)
    log = predict(server.log())
    record("vegeta_timeout_labels", {"labels": sorted(r["errors"])})   # F15: the error kind is cut off
    assert r["total"] == len(log) > 0 and r["failed"] == r["total"]


# The real error text vegeta 12.13.0 gives for a client timeout (Layer C, 2026-12-12)
VEGETA_TIMEOUT_ERROR = ('Post "http://127.0.0.1:8080/public/api/v1/svc/ep/predict": context deadline exceeded '
                        '(Client.Timeout exceeded while awaiting headers)')


def test_vegeta_error_label_names_the_error_kind():
    """Runs without the server: parse_vegeta_json on the real timeout line vegeta writes. The 'Post "<URL>": ' prefix
    is dropped before the label is cut to 60 characters (F15)."""
    line = json.dumps({"code": 0, "error": VEGETA_TIMEOUT_ERROR, "latency": 1000000000,
                       "timestamp": "2026-12-12T14:47:30.123456789Z"})
    records, _ = lg.parse_vegeta_json(line)
    assert "timeout" in records[0]["error"].lower() or "deadline" in records[0]["error"].lower(), records[0]["error"]
    assert records[0]["error"].startswith("context deadline exceeded"), records[0]["error"]


def test_vegeta_tls_verification(vegeta, tmp_path):
    if not os.environ.get("LAYER_C_TLS_URL") and os.environ.get("LAYER_C_MODE") == "kubernetes":
        pytest.skip("TLS is checked in the SSH job only")
    base = need_env("LAYER_C_TLS_URL").rstrip("/")
    url = base + "/public/api/v1/svc/ep/predict"
    strict = lg.run_vegeta(url, BODY, 3, None, rate=3, workdir=str(tmp_path), vegeta_path=vegeta, ramp_seconds=1)
    assert strict["total"] > 0 and strict["failed"] == strict["total"], strict["errors"]
    trusting = lg.run_vegeta(url, BODY, 3, None, rate=3, workdir=str(tmp_path), vegeta_path=vegeta, ramp_seconds=1,
                             verify_ssl=False)
    assert trusting["total"] > 0 and trusting["failed"] == 0, trusting["errors"]


def test_how_vegeta_and_python_end_a_timed_run(server, vegeta, tmp_path, mode):
    """How real vegeta ends a run: it waits for the responses still on their way (2026-12-12: 13 requests, wall 6.0 s
    for a 4 s attack). Since F8 was fixed its throughput leaves that wait out, as Python's does: both count the
    requests that finished inside the run's window, so they agree to within one request per worker."""
    server.configure(delay_ms=1500, tag="end-of-run")
    v = _vegeta(server, vegeta, tmp_path, concurrency=4, ramp_seconds=4)
    vlog = predict(server.log())
    server.configure(delay_ms=1500, tag="end-of-run-py")
    p = lg.run_load(server.url, BODY, 0, 4, duration_s=4)
    plog = predict(server.log())
    record("end_of_run_" + mode, {
        "vegeta_total": v["total"], "vegeta_server": len(vlog), "vegeta_wall_s": v["wall_s"], "vegeta_rps": v["rps"],
        "python_total": p["total"], "python_server": len(plog), "python_wall_s": p["wall_s"], "python_rps": p["rps"]})
    assert v["total"] == len(vlog) and p["total"] == len(plog)
    assert abs(v["rps"] - p["rps"]) * 4 <= 4, (v["rps"], p["rps"])   # F8: 4 s, 4 workers
    assert v["wall_s"] > 4.5   # vegeta did wait for its last responses: the case F8 is about


def test_a_step_shorter_than_one_response(server, vegeta, tmp_path, mode):
    """F24: a 1 s timed run against 1.5 s requests. No worker finishes a request inside it, so neither generator
    measured a throughput there: both say slower_than_run, and fall back to every request over the time they took."""
    server.configure(delay_ms=1500, tag="shorter-than-a-response")
    v = _vegeta(server, vegeta, tmp_path, concurrency=4, ramp_seconds=1)
    server.configure(delay_ms=1500, tag="shorter-than-a-response-py")
    p = lg.run_load(server.url, BODY, 0, 4, duration_s=1)
    record("shorter_than_a_response_" + mode, {
        "vegeta_total": v["total"], "vegeta_wall_s": v["wall_s"], "vegeta_rps": v["rps"],
        "vegeta_slow": v.get("slower_than_run"), "python_total": p["total"], "python_wall_s": p["wall_s"],
        "python_rps": p["rps"], "python_slow": p.get("slower_than_run")})
    assert v.get("slower_than_run") and p.get("slower_than_run"), (v.get("slower_than_run"), p.get("slower_than_run"))
    for r in (v, p):
        assert r["total"] and r["rps"] > 0 and abs(r["rps"] - r["total"] / r["wall_s"]) < 0.01 * r["rps"] + 1e-6
