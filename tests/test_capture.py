"""The capture block: one scrubbed JSON line with what a run measured and decided (test plan, phase 8)."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))
import benchmark_capture as bcap  # noqa: E402


def test_the_scrubber_removes_hosts_addresses_names_and_bodies():
    scrub = bcap.Scrubber(["api-node-7f9c-abcde", "api-node-7f9c-xyz12"], ("dss.example.com", "gen-host-1"), "pod")
    out = scrub({
        "error": 'Post "https://dss.example.com:11200/public/api/v1/svc/ep/predict": dial tcp 10.1.2.3:11200: i/o timeout',
        "v6": "dial tcp [fe80::1ff:fe23:4567:890a]:443: connection refused",
        "node": "api-node-7f9c-xyz12", "nodes": ["api-node-7f9c-abcde"],
        "where": "load generated on gen-host-1 against dss.example.com",
        "sample": ["HTTP 500", "<html>secret</html>"], "error_samples": {"HTTP 500": "trace"},
        "numbers": {"rps": 1.5, "ok": True, "none": None, 50: 2.0}, "time": "12:30:45"})
    text = json.dumps(out)
    for leaked in ("dss.example.com", "10.1.2.3", "fe80", "api-node", "gen-host-1", "secret", "trace", "https://"):
        assert leaked not in text, leaked
    assert out["error"] == "Post \"<url>\": dial tcp <ip>: i/o timeout"
    assert out["node"] == "pod-2" and out["nodes"] == ["pod-1"]
    assert out["sample"] == out["error_samples"] == "<removed>"
    assert out["numbers"] == {"rps": 1.5, "ok": True, "none": None, 50: 2.0}
    assert out["time"] == "12:30:45"   # a clock time is not an address
    assert scrub("HTTP 503 x3, timeout x1") == "HTTP 503 x3, timeout x1"


def test_the_block_keeps_no_target_key_or_ssh_settings():
    config = {"url": "https://dss.example.com:11200", "service": "svc", "endpoint": "ep", "api_key": "s3cr3t",
              "ssh_hosts": "10.0.0.5", "ssh_password": "pw", "post_variables": '{"x": 1}', "concurrency": 8,
              "load_generator": "python", "collector": "ssh"}
    block = bcap.capture(config, [], [], None, {"rps": 1.0}, 0.0, 10.0, [], {"kind": "single_run"},
                         target_host="dss.example.com")
    text = json.dumps(block)
    for leaked in ("dss.example.com", "s3cr3t", "10.0.0.5", "pw", "svc", "\"x\""):
        assert leaked not in text, leaked
    assert block["settings"] == {"concurrency": 8, "load_generator": "python", "collector": "ssh"}
    assert block["schema"] == bcap.SCHEMA and block["main"] == {"rps": 1.0, "start": 0.0, "end": 10.0}


pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from simulator import Server, config  # noqa: E402
import report_rules  # noqa: E402


def _capture(run):
    lines = [line for line in run.log.splitlines() if "BENCHMARK CAPTURE " in line]
    assert len(lines) == 1, "%d BENCHMARK CAPTURE lines in the log" % len(lines)
    return lines[0], json.loads(lines[0].split("BENCHMARK CAPTURE ", 1)[1])


@pytest.mark.parametrize("generator,mode,ramp", [
    ("python", "kubernetes", True), ("vegeta", "ssh", True), ("ab", "ssh", True), ("python", "none", False),
    ("vegeta", "kubernetes", False)])
def test_every_run_writes_one_capture_that_matches_the_run(macro, generator, mode, ramp):
    run = macro(config(generator, mode, ramp, api_key="k3y-not-in-the-log", use_api_key=True,
                       **({"repeat_runs": 2} if not ramp else {})),
                Server(failing=lambda c, total: 1 if (c or 0) >= 8 else 0))
    line, block = _capture(run)
    assert "127.0.0.1" not in line and "http://" not in line and "k3y-not-in-the-log" not in line
    verdict = report_rules.verdict_of(run)
    assert block["verdict"]["kind"] == verdict["kind"]
    assert [f["code"] for f in block["verdict"]["findings"]] == [f["code"] for f in verdict["findings"]]
    assert [st["concurrency"] for st in block["ramp"]] == [l.concurrency for l in run.ramp]
    assert [st["failed"] for st in block["ramp"]] == [l.failed for l in run.ramp]
    assert block["settings"]["load_generator"] == generator
    if mode != "none":
        assert block["readings"] and {x["node"] for x in block["readings"]} <= {"pod-1", "node-1"}
        assert all(x["t"] is not None and x["cpu_pct"] is not None for x in block["readings"])
    else:
        assert block["readings"] == []
    assert block["main"]["start"] < block["main"]["end"]
    if generator == "vegeta" and not ramp:   # only vegeta repeats its main run
        assert len(block["main_runs"]) == 2
    else:
        assert block["main_runs"] is None
