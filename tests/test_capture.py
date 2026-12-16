"""The capture block: one scrubbed JSON line with what a run measured and decided. That the macro writes it once
per run is checked by tests/test_runnable_report.py."""
import glob
import json
import os
import re
import sys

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


def test_a_kubernetes_block_says_which_pods_have_no_cpu_limit_by_their_scrubbed_names():
    readings = [{"t": 1.0, "node": "api-7f9c-abcde", "cpu_pct": 50.0}]
    block = bcap.capture({"collector": "kubernetes"}, readings, [], None, {"rps": 1.0}, 0.0, 10.0, [], {},
                         pod_cpu_limit=True, uncapped_pods=["api-7f9c-zzzzz"])
    assert "api-7f9c" not in json.dumps(block)
    assert (block["pod_cpu_limit"], block["uncapped_pods"]) == (True, ["pod-2"])


# What a committed capture or fixture must not hold: an IPv4 address, a URL, a host or cluster name, a key
LEAKS = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b|[a-z]+://|\.(?:svc|internal|local|com|net|org|io)\b|PRIVATE KEY", re.I)


def test_committed_captures_and_fixtures_are_scrubbed():
    here = os.path.dirname(__file__)
    paths = glob.glob(os.path.join(here, "captures", "*.json")) + glob.glob(os.path.join(here, "fixtures", "*.json"))
    assert paths
    bad = ["%s: %s" % (os.path.basename(p), m.group(0)) for p in paths for m in LEAKS.finditer(open(p).read())]
    assert bad == []
