import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))
import benchmark_collectors as bc


def test_proc_stat():
    busy, total = bc.parse_proc_stat("cpu  100 0 50 800 40 5 5 0 0 0")
    assert total == 1000 and busy == 160  # idle = 800 + iowait 40


def test_meminfo():
    used, total = bc.parse_meminfo("MemTotal: 2097152 kB\nMemFree: 100 kB\nMemAvailable: 1048576 kB\n")
    assert total == 2048 and used == 1024


def test_k8s_quantities():
    assert bc.parse_cpu_quantity("250m") == 0.25
    assert abs(bc.parse_cpu_quantity("1500000n") - 0.0015) < 1e-9
    assert bc.parse_cpu_quantity("2") == 2.0
    assert bc.parse_mem_quantity_mb("512Mi") == 512
    assert bc.parse_mem_quantity_mb("2Gi") == 2048


def test_parse_ab_text():
    text = ("Failed requests:        0\nRequests per second:    250.50 [#/sec] (mean)\n"
            "Time per request:       39.920 [ms] (mean)\n"
            "Time per request:       3.992 [ms] (mean, across all concurrent requests)\n")
    r = bc.parse_ab_text(text)
    assert r == {"rps": 250.5, "latency_ms": 39.92, "failed": 0, "non_2xx": 0}


def test_parse_ab_text_counts_non_2xx_as_failures():
    text = ("Complete requests:      5000\nFailed requests:        2\nNon-2xx responses:      24\n"
            "Requests per second:    282.45 [#/sec] (mean)\n"
            "Time per request:       113.296 [ms] (mean)\n")
    r = bc.parse_ab_text(text)
    assert r["failed"] == 26 and r["non_2xx"] == 24
    # ab prints "Failed requests: 0" even when every response was an HTTP error
    assert bc.parse_ab_text("Failed requests:        0\nNon-2xx responses:      7\n")["failed"] == 7


def test_infer():
    ramp = [{"concurrency": 1, "rps": 100, "latency_ms": 10},
            {"concurrency": 2, "rps": 190, "latency_ms": 10.5},
            {"concurrency": 4, "rps": 200, "latency_ms": 20}]
    r = bc.infer_utilization(ramp, main_rps=200, cores=4)
    assert r["saturation_concurrency"] == 2
    assert abs(r["cpu_pct_estimate"] - 50.0) < 1e-6  # 200 * 0.010 / 4


def _steps(rps_list):
    return [{"concurrency": c, "rps": r, "latency_ms": 10} for c, r in zip((1, 2, 4, 8, 16), rps_list)]


def test_knee_confirmed_needs_two_flat_steps():
    # plateau from c=4 on: both later steps stay within 10% -> confirmed
    assert bc.find_knee(_steps([100, 190, 330, 345, 350])) == (4, True)
    # keeps climbing then a single flat step at the end -> tentative
    assert bc.find_knee(_steps([100, 190, 330, 361])) == (4, False)
    # never flattens
    assert bc.find_knee(_steps([100, 200, 400, 800, 1600])) == (None, False)


def test_knee_ignores_noise_dip_before_real_plateau():
    # a later step that jumps >10% above an early flat-looking step is not a knee at that step
    assert bc.find_knee(_steps([100, 105, 300, 310, 312]))[0] == 4


def test_cpu_estimate_is_not_clamped_and_reports_implied_cpu_time():
    ramp = [{"concurrency": 1, "rps": 142, "latency_ms": 7.0},
            {"concurrency": 2, "rps": 229, "latency_ms": 8.7},
            {"concurrency": 4, "rps": 330, "latency_ms": 12.0},
            {"concurrency": 8, "rps": 361, "latency_ms": 21.7},
            {"concurrency": 10, "rps": 372, "latency_ms": 25.3}]
    r = bc.infer_utilization(ramp, main_rps=378, cores=2)
    assert r["cpu_pct_estimate"] > 100  # 378 * 0.007 / 2 = 132%
    assert abs(r["implied_cpu_ms_per_request"] - 2000.0 / 372) < 1e-6


def _server(cap_rps, per_c=100, **extra):
    def step(c):
        d = {"rps": min(per_c * c, cap_rps), "latency_ms": 10.0, "failed": 0}
        d.update(extra)
        return d
    return step


def test_adaptive_ramp_stops_when_knee_confirmed():
    seen = []

    def step(c):
        seen.append(c)
        return _server(400)(c)
    steps, why = bc.adaptive_ramp(step, 128)
    # 100, 200, 400, 400, 400: knee at 4 confirmed by the two flat steps 8 and 16
    assert why == "knee_confirmed" and seen == [1, 2, 4, 8, 16]
    assert [s["concurrency"] for s in steps] == seen


def test_adaptive_ramp_respects_max_concurrency():
    steps, why = bc.adaptive_ramp(_server(10 ** 9), 10)  # scales forever
    assert why == "max_concurrency" and [s["concurrency"] for s in steps] == [1, 2, 4, 8, 10]


def test_adaptive_ramp_stops_on_errors_and_saturated_generator():
    steps, why = bc.adaptive_ramp(lambda c: {"rps": 100, "latency_ms": 5, "failed": 3 if c == 4 else 0}, 128)
    assert why == "errors" and steps[-1]["concurrency"] == 4
    steps, why = bc.adaptive_ramp(lambda c: {"rps": 100 * c, "latency_ms": 5, "failed": 0, "gen_bound": c >= 8}, 128)
    assert why == "generator_bound" and steps[-1]["concurrency"] == 8


def test_adaptive_ramp_result_feeds_inference():
    steps, why = bc.adaptive_ramp(_server(400), 128)
    r = bc.infer_utilization(steps, main_rps=400, cores=2)
    assert r["saturation_concurrency"] == 4 and r["saturation_confirmed"] is True


RUN1 = [(1, 176, 5.68), (2, 287, 6.96), (4, 391, 10.2), (8, 412, 19.4), (16, 91, 175.0)]
RUN2 = [(1, 209, 4.77), (2, 403, 4.96), (4, 575, 6.95), (8, 698, 11.4), (16, 99, 160.9), (32, 257, 124.2)]


def _ramp(rows):
    return [{"concurrency": c, "rps": r, "latency_ms": l, "failed": 0} for c, r, l in rows]


def test_real_ramp_with_collapse_is_flagged_and_cpu_uses_peak():
    r = bc.infer_utilization(_ramp(RUN2), main_rps=277, cores=2, main_concurrency=32)
    assert r["saturation_concurrency"] == 8 and r["saturation_confirmed"]
    pk = r["past_knee"]
    assert pk["collapsed"] and pk["worst_concurrency"] == 16 and pk["worst_rps"] == 99
    assert 85 < pk["drop_pct"] < 87
    assert pk["erratic"]  # c=16 (99) is followed by the much better c=32 (257)
    assert abs(r["cpu_pct_at_peak"] - 100 * 698 * 0.00477 / 2) < 0.5  # ~166%, not the ~66% main-run figure
    assert r["cpu_pct_estimate"] < 70 and r["main_beyond_knee"]


def test_collapse_without_recovery_is_not_erratic():
    r = bc.infer_utilization(_ramp(RUN1), main_rps=235, cores=2, main_concurrency=8)
    assert r["past_knee"]["collapsed"] and not r["past_knee"]["erratic"]
    assert r["saturation_concurrency"] == 4  # c=8 added only 5% over c=4
    assert r["main_beyond_knee"]
    assert not bc.infer_utilization(_ramp(RUN1), main_rps=235, cores=2, main_concurrency=4)["main_beyond_knee"]


def test_plain_plateau_is_not_a_collapse():
    steps = _ramp([(1, 100, 10), (2, 190, 10.5), (4, 330, 12), (8, 345, 25), (16, 350, 45)])
    r = bc.infer_utilization(steps, main_rps=340, cores=4, main_concurrency=8)
    assert r["past_knee"] == {"collapsed": False, "erratic": False}


def _ramp_p(rows):
    """rows: (c, rps, mean, p50, p95, p99)"""
    return [{"concurrency": c, "rps": r, "latency_ms": m, "p50": a, "p95": b, "p99": d, "failed": 0}
            for c, r, m, a, b, d in rows]


RUN2P = _ramp_p([(1, 209, 4.8, 4.5, 6.5, 9), (2, 403, 5.0, 4.8, 7.0, 11), (4, 575, 6.9, 6.5, 11, 16),
                 (8, 698, 11.4, 10.5, 19, 28), (16, 99, 161, 150, 230, 330), (32, 257, 124, 118, 200, 290)])


def test_capacity_peak_recommended_and_ceiling():
    cap = bc.analyze_capacity(RUN2P)
    assert cap["peak"]["concurrency"] == 8
    assert cap["recommended"]["concurrency"] == 8  # c=4 gives 575 < 90% of 698
    assert cap["degraded_at"]["concurrency"] == 16 and cap["max_safe"]["concurrency"] == 8
    assert cap["labels"][8] == ["peak", "recommended"] and cap["labels"][16] == ["degraded"] == cap["labels"][32]
    assert cap["idle"]["concurrency"] == 1


def test_capacity_recommended_can_be_lower_than_peak():
    cap = bc.analyze_capacity(_ramp_p([(1, 100, 10, 10, 12, 14), (2, 190, 10, 10, 12, 14), (4, 340, 12, 12, 15, 18),
                                        (8, 360, 22, 22, 30, 40), (16, 365, 44, 44, 60, 80)]))
    assert cap["peak"]["concurrency"] == 16 and cap["recommended"]["concurrency"] == 4  # 340 >= 0.9 * 365 (328)
    assert cap["degraded_at"] is None and cap["max_safe"] is None


def test_latency_target_statuses():
    met = bc.analyze_capacity(RUN2P, latency_target_ms=20, target_percentile=95)["target"]
    assert met["status"] == "met" and met["best"]["concurrency"] == 8 and met["first_exceeding"] == 16
    tight = bc.analyze_capacity(RUN2P, latency_target_ms=10, target_percentile=95)["target"]
    assert tight["status"] == "met" and tight["best"]["concurrency"] == 2  # p95 6.5 / 7.0 ms pass, 11 ms does not
    none = bc.analyze_capacity(RUN2P, latency_target_ms=1, target_percentile=95)["target"]
    assert none["status"] == "none" and none["best"] is None
    allok = bc.analyze_capacity(RUN2P, latency_target_ms=10000, target_percentile=99)["target"]
    assert allok["status"] == "all" and allok["best"]["concurrency"] == 8 and allok["first_exceeding"] is None
    nodata = bc.analyze_capacity(_ramp(RUN2), latency_target_ms=20)["target"]  # steps without percentiles
    assert nodata["status"] == "unavailable"


def test_latency_target_ignores_steps_with_failures():
    steps = _ramp_p([(1, 100, 10, 10, 12, 14), (2, 190, 10, 10, 12, 14)])
    steps[1]["failed"] = 2
    t = bc.analyze_capacity(steps, latency_target_ms=50)["target"]
    assert t["best"]["concurrency"] == 1


def test_parse_ab_details():
    text = ("Complete requests:      9196\nPercentage of the requests served within a certain time (ms)\n"
            "  50%      4\n  66%      5\n  75%      5\n  80%      6\n  90%      7\n  95%      9\n  98%     12\n"
            "  99%     15\n 100%     44 (longest request)\n")
    assert bc.parse_ab_details(text) == {"p50": 4.0, "p95": 9.0, "p99": 15.0, "total": 9196}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")


def test_step_node_cpu_averages_samples_inside_the_step():
    samples = [{"t": 1, "node": "a", "cpu_pct": 10.0}, {"t": 6, "node": "a", "cpu_pct": 40.0},
               {"t": 7, "node": "a", "cpu_pct": 60.0}, {"t": 7, "node": "b", "cpu_pct": 20.0},
               {"t": 20, "node": "a", "cpu_pct": 99.0}]
    r = bc.step_node_cpu(samples, 5, 10)
    assert r["avg"] == 50.0 and r["peak"] == 60.0 and r["samples"] == 2   # busiest node, samples inside the step only
    assert bc.step_node_cpu(samples, 30, 35) is None and bc.step_node_cpu(samples, None, 5) is None


def test_normalize_key_text_repairs_flattened_keys():
    body = "A" * 70
    good = "-----BEGIN RSA PRIVATE KEY-----\n" + body[:64] + "\n" + body[64:] + "\n-----END RSA PRIVATE KEY-----\n"
    flat = "-----BEGIN RSA PRIVATE KEY----- " + body[:64] + " " + body[64:] + " -----END RSA PRIVATE KEY-----"
    assert bc.normalize_key_text(flat) == good
    assert bc.normalize_key_text(flat.replace(" ", "\\n")).count("\n") >= 3     # literal backslash-n
    assert bc.normalize_key_text(good.strip()) == good                         # already fine: same key
    assert bc.normalize_key_text("not a key") == "not a key"


def test_normalize_key_text_tolerates_lookalike_dashes_and_missing_end():
    body = "B" * 70
    good = "-----BEGIN RSA PRIVATE KEY-----\n" + body[:64] + "\n" + body[64:] + "\n-----END RSA PRIVATE KEY-----\n"
    fancy = "–––––BEGIN RSA PRIVATE KEY––––– " + body + " –––––END RSA PRIVATE KEY–––––"
    assert bc.normalize_key_text(fancy) == good
    no_end = "-----BEGIN RSA PRIVATE KEY----- " + body
    assert bc.normalize_key_text(no_end) == good                     # END line lost: added back
    multi = "-----BEGIN RSA PRIVATE KEY-----\r\n  " + body[:64] + "  \r\n" + body[64:] + "\r\n-----END RSA PRIVATE KEY-----"
    assert bc.normalize_key_text(multi) == good                      # real line breaks, stray spaces and CRLF
    d = bc.describe_key_text(good)
    assert "first line '-----BEGIN RSA PRIVATE KEY-----'" in d and body not in d


# ---------------- collectors: SSH polling and Kubernetes de-duplication ----------------

class _FakeStdout(object):
    def __init__(self, text):
        self._text = text

    def read(self):
        return self._text.encode("utf-8")


class _FakeSSHClient(object):
    """Stands in for paramiko's client: records every command and answers like a Linux node."""
    def __init__(self):
        self.commands = []

    def exec_command(self, command, timeout=None):
        self.commands.append(command)
        if "cpuinfo" in command:
            return None, _FakeStdout("4\n"), None
        return None, _FakeStdout("cpu  100 0 50 800 40 5 5 0 0 0\nMemTotal: 2048000 kB\nMemAvailable: 1024000 kB\n"), None


def test_ssh_reads_cores_once_and_polls_without_cpuinfo():
    col = bc.SSHCollector("h")
    col._client = _FakeSSHClient()
    col._t0 = 0.0
    col.cores = int(col._run(bc._SSH_CORES_CMD).split()[0])
    assert col.cores == 4
    col._poll()
    col._poll()
    polls = [c for c in col._client.commands if c == bc._SSH_CMD]
    assert len(polls) == 2 and "cpuinfo" not in bc._SSH_CMD
    assert sum("cpuinfo" in c for c in col._client.commands) == 1   # only the one-off core count
    assert abs(col._read()[1][0] - 1000.0) < 1e-6 and abs(col._read()[1][1] - 2000.0) < 1e-6


class _FakeMetrics(object):
    def __init__(self, items):
        self.items = items

    def list_namespaced_custom_object(self, *args, **kwargs):
        return {"items": self.items}


def _pod_metrics(stamp, cpu="500m", window=None):
    item = {"metadata": {"name": "p1"}, "timestamp": stamp, "containers": [{"usage": {"cpu": cpu, "memory": "256Mi"}}]}
    if window is not None:
        item["window"] = window
    return item


def test_k8s_keeps_each_readings_own_window():
    """F14: metrics-server says how long each reading averaged; the sample keeps it."""
    col = bc.K8sCollector("ns", "app=x")
    col._t0 = 0.0
    col._limits = {"p1": (1.0, 512.0)}
    col._custom = _FakeMetrics([_pod_metrics("2026-11-13T10:00:00Z", window="17.802s")])
    col._poll()
    col._custom = _FakeMetrics([_pod_metrics("2026-11-13T10:00:20Z")])   # no window: none recorded
    col._poll()
    assert col.samples[0]["window_s"] == 17.802 and "window_s" not in col.samples[1]


def test_parse_go_duration():
    assert bc.parse_go_duration("15s") == 15.0
    assert bc.parse_go_duration("17.802s") == 17.802
    assert bc.parse_go_duration("1m0.5s") == 60.5
    assert abs(bc.parse_go_duration("369ms") - 0.369) < 1e-9
    assert abs(bc.parse_go_duration("1.5\u00b5s") - 1.5e-6) < 1e-15
    assert bc.parse_go_duration(None) is None and bc.parse_go_duration("") is None and bc.parse_go_duration("x") is None


def test_k8s_keeps_one_sample_per_metrics_refresh():
    col = bc.K8sCollector("ns", "app=x")
    col._t0 = 0.0
    col._limits = {"p1": (1.0, 512.0)}
    col._custom = _FakeMetrics([_pod_metrics("2026-11-13T10:00:00Z")])
    col._poll(); col._poll(); col._poll()          # same refresh seen three times
    assert len(col.samples) == 1
    col._custom = _FakeMetrics([_pod_metrics("2026-11-13T10:00:15Z", "800m")])
    col._poll()                                    # a new refresh
    assert [round(s["cpu_pct"]) for s in col.samples] == [50, 80]
    assert col.samples[1]["t"] - col.samples[0]["t"] == 15.0   # timed by the metrics timestamp, not the poll
    assert abs(col.samples[0]["mem_total_mb"] - 512.0) < 1e-9


def test_k8s_skips_an_older_reading_returned_after_a_newer_one():
    """A real ramp run: metrics-server returned the readings of 10:00:00 and 10:00:20 again after 10:00:40."""
    col = bc.K8sCollector("ns", "app=x")
    col._t0 = 0.0
    col._limits = {"p1": (1.0, 512.0)}
    for stamp in ("2026-11-13T10:00:00Z", "2026-11-13T10:00:20Z", "2026-11-13T10:00:40Z",
                  "2026-11-13T10:00:00Z", "2026-11-13T10:00:20Z", "2026-11-13T10:01:00Z"):
        col._custom = _FakeMetrics([_pod_metrics(stamp)])
        col._poll()
    assert [s["t"] - col.samples[0]["t"] for s in col.samples] == [0.0, 20.0, 40.0, 60.0]


def test_k8s_without_a_timestamp_still_samples_every_poll():
    col = bc.K8sCollector("ns", "app=x")
    col._t0 = 0.0
    col._custom = _FakeMetrics([_pod_metrics(None)])
    col._poll(); col._poll()
    assert len(col.samples) == 2


def test_metrics_epoch():
    assert bc._metrics_epoch("2026-11-13T10:00:15Z") - bc._metrics_epoch("2026-11-13T10:00:00Z") == 15.0
    assert bc._metrics_epoch(None) is None and bc._metrics_epoch("garbage") is None


def _k8s_open(monkeypatch, pods):
    """K8sCollector._open() against fake pods: pods = {name: [container limits/requests as (limits, requests)]}."""
    from types import ModuleType, SimpleNamespace as NS
    spec = [NS(metadata=NS(name=n), spec=NS(containers=[NS(resources=NS(limits=lim, requests=req)) for lim, req in cs]))
            for n, cs in pods.items()]
    client = ModuleType("kubernetes.client")
    client.CustomObjectsApi = lambda: _FakeMetrics([])
    client.CoreV1Api = lambda: NS(list_namespaced_pod=lambda *a, **k: NS(items=spec))
    config = ModuleType("kubernetes.config")
    config.load_incluster_config = lambda: None
    k8s = ModuleType("kubernetes")
    k8s.client, k8s.config = client, config
    for name, mod in (("kubernetes", k8s), ("kubernetes.client", client), ("kubernetes.config", config)):
        monkeypatch.setitem(sys.modules, name, mod)
    col = bc.K8sCollector("ns", "app=x")
    col._open()
    return col


def test_k8s_a_pod_is_capped_only_when_every_container_has_a_cpu_limit(monkeypatch):
    capped = ({"cpu": "1"}, {"cpu": "500m"})
    sidecar = (None, {"cpu": "100m"})   # a request alone does not throttle
    col = _k8s_open(monkeypatch, {"p1": [capped], "p2": [capped, sidecar], "p3": [(None, None)]})
    assert col.uncapped_pods == ["p2", "p3"] and col.has_cpu_limit
    col = _k8s_open(monkeypatch, {"p2": [capped, sidecar]})
    assert col.uncapped_pods == ["p2"] and not col.has_cpu_limit


def test_k8s_limits_text():
    c = bc.K8sCollector("ns", "app=x")
    assert c.limits_text() is None
    c._limits = {"a": (2.0, 4096.0)}
    assert c.limits_text() == "CPU 2 cores, memory 4096 MiB per pod (1 pod; the limit, or the request when no limit is set)"
    c._limits = {"a": (1.0, 0.0), "b": (1.0, 0.0), "c": (2.0, 0.0)}
    t = c.limits_text()
    assert "3 pods" in t and "differs between pods" in t and "CPU 1 core," in t.replace(";", ",")


AB_NO_KA = "Complete requests:      5000\nFailed requests:        0\nKeep-Alive requests:    0\n"


AB_TIMED_SLOW = """Concurrency Level:      4
Time taken for tests:   4.002 seconds
Complete requests:      8
Failed requests:        0
Requests per second:    2.00 [#/sec] (mean)
Time per request:       2001.000 [ms] (mean)
Time per request:       500.250 [ms] (mean, across all concurrent requests)

Connection Times (ms)
              min  mean[+/-sd] median   max
Connect:        0    0   0.1      0       1
Processing:  1500 1502   1.2   1502    1505
Waiting:     1500 1502   1.2   1502    1505
Total:       1500 1502   1.2   1502    1505
"""


def test_ab_mean_time_leaves_out_unanswered_requests_of_a_timed_run():
    """F18: in a 4 s ab -t run with 1.5 s requests, 'Time per request' (4 x 4 s / 8) counts the 4 unanswered ones."""
    assert bc.parse_ab_text(AB_TIMED_SLOW)["latency_ms"] == 1502.0
    # within the whole-ms rounding of "Total", Time per request (more precise) is kept
    fast = AB_TIMED_SLOW.replace("2001.000 [ms] (mean)\n", "1502.400 [ms] (mean)\n")
    assert bc.parse_ab_text(fast)["latency_ms"] == 1502.4
    assert bc.parse_ab_text(AB_NO_KA + "Time per request:       2.300 [ms] (mean)\n")["latency_ms"] == 2.3


def test_parse_ab_keepalive():
    assert bc.parse_ab_keepalive(AB_NO_KA) == (0, 5000)
    assert bc.parse_ab_keepalive("Complete requests: 100\nKeep-Alive requests:    97\n") == (97, 100)
    assert bc.parse_ab_keepalive("Complete requests: 100\n") is None


def test_readings_in_run_skips_first_window_only_when_enough_remain():
    s = [{"t": t, "cpu_pct": v} for t, v in [(-5, 0), (6, 17), (24, 99), (43, 99.5), (55, 99.4), (80, 30)]]
    r, skipped = bc.readings_in_run(s, 4, 73, skip_s=15)
    assert [x["t"] for x in r] == [24, 43, 55] and skipped == 1
    r, skipped = bc.readings_in_run(s, 4, 73, skip_s=0)      # no skipping asked for
    assert len(r) == 4 and skipped == 0
    r, skipped = bc.readings_in_run(s, 4, 30, skip_s=15)     # only one reading left after skipping: keep all
    assert [x["t"] for x in r] == [6, 24] and skipped == 0


def test_readings_in_run_uses_each_readings_own_window():
    """F14: a reading with a 30 s window at t=24 began before a run that started at 4; one with 10 s did not."""
    s = [{"t": 24, "cpu_pct": 60, "window_s": 30.0}, {"t": 30, "cpu_pct": 99, "window_s": 10.0},
         {"t": 45, "cpu_pct": 99, "window_s": 15.0}, {"t": 50, "cpu_pct": 99}]
    r, skipped = bc.readings_in_run(s, 4, 73, skip_s=15)
    assert [x["t"] for x in r] == [30, 45, 50] and skipped == 1


def test_a_reading_with_its_own_window_covers_a_pause_only_if_its_window_reaches_into_it():
    pause = [(10.0, 15.0)]
    assert bc.in_a_pause({"t": 28.0, "window_s": 15.0}, pause, 20)      # began at 13, inside the pause
    assert not bc.in_a_pause({"t": 31.0, "window_s": 15.0}, pause, 20)  # began at 16, after it
    assert bc.in_a_pause({"t": 31.0}, pause, 20)                        # no window: taken to cover 20 s
    assert not bc.in_a_pause({"t": 9.0, "window_s": 30.0}, pause, 20)   # taken before the pause began


def _ab_ramp_with_stall():
    # the real ab ramp from the k8s run: c=8 and c=16 stalled while the pod was nearly idle
    rows = [(1, 422, 11), (2, 793, 20), (4, 1549, 42), (8, 3, 13), (16, 350, 1)]
    return [{"concurrency": c, "rps": r, "latency_ms": 2.5, "failed": 0, "node_cpu_avg": cpu} for c, r, cpu in rows]


def test_mark_stalled_steps_flags_collapse_with_low_cpu_only():
    ramp = _ab_ramp_with_stall()
    assert [s["concurrency"] for s in bc.mark_stalled_steps(ramp)] == [8, 16]
    assert ramp[2].get("stalled") is None
    # a collapse with the node busy is a real overload, not a stall
    busy = [dict(s) for s in _ab_ramp_with_stall()]
    busy[3]["node_cpu_avg"], busy[4]["node_cpu_avg"] = 98.0, 99.0
    assert bc.mark_stalled_steps(busy) == []
    # no collector, no CPU figure: nothing can be called a stall
    nocpu = [{k: v for k, v in s.items() if k != "node_cpu_avg"} for s in _ab_ramp_with_stall()]
    assert bc.mark_stalled_steps(nocpu) == []


def test_analyze_capacity_leaves_stalled_steps_out():
    ramp = _ab_ramp_with_stall()
    bc.mark_stalled_steps(ramp)
    cap = bc.analyze_capacity(ramp)
    assert cap["peak"]["concurrency"] == 4 and cap["degraded_at"] is None and cap["max_safe"] is None
    assert cap["highest_tested"] == 4
    assert cap["labels"][8] == ["stalled"] and cap["labels"][16] == ["stalled"]


class _Stub(bc.Collector):
    """Collector whose open/poll behaviour is scripted, to test failure handling without a cluster or SSH host."""
    def __init__(self, open_error=None, poll_results=()):
        bc.Collector.__init__(self, interval=0.01)
        self.label = "stub"
        self._open_error, self._results = open_error, list(poll_results)

    def _open(self):
        if self._open_error:
            raise ValueError(self._open_error)

    def _poll(self):
        r = self._results.pop(0) if self._results else "ok"
        if r == "fail":
            raise RuntimeError("boom")
        self._add("n", 10.0, 1.0, 2.0)


def test_collector_start_failure_is_marked_failed_and_calls_back():
    seen = []
    c = _Stub(open_error="cannot resolve host")
    c.on_fail = seen.append
    c.start()
    assert c.failed and "could not start" in c.failed and "cannot resolve host" in c.failed
    assert seen == [c.failed] and c.errors


def test_collector_tolerates_one_failed_reading_but_not_a_streak():
    import time
    ok = _Stub(poll_results=["fail", "ok", "fail", "ok", "ok"])
    ok.start()
    time.sleep(0.3)
    ok.stop()
    assert ok.failed is None and ok.samples            # isolated failures are only warnings
    bad = _Stub(poll_results=["fail"] * bc.MAX_POLL_FAILURES)
    bad.start()
    time.sleep(0.3)
    bad.stop()
    assert bad.failed and "readings in a row failed" in bad.failed


def test_adaptive_ramp_does_not_count_stalled_steps_towards_the_knee():
    # 460 at c=1, a stall at c=2 (node idle), 419 at c=4: without the stall rule this "confirms a knee" at 3 steps
    rps = {1: 460, 2: 199, 4: 419, 8: 900, 16: 1800, 32: 1800, 64: 1800}
    seen = []

    def step(c):
        seen.append(c)
        return {"rps": rps[c], "latency_ms": 5, "failed": 0, "node_cpu_avg": 11}
    steps, why = bc.adaptive_ramp(step, 128, mark_stalled=bc.mark_stalled_steps)
    assert seen[:4] == [1, 2, 4, 8] and len(seen) > 3     # kept going past the stall
    assert steps[1].get("stalled") and why == "knee_confirmed"
    assert bc.knee_confirmed_without_stalled(steps)


def test_table_does_not_label_a_peak_when_steps_stalled():
    steps = [{"concurrency": 1, "rps": 460, "latency_ms": 2, "failed": 0},
             {"concurrency": 2, "rps": 199, "latency_ms": 10, "failed": 0, "stalled": True},
             {"concurrency": 4, "rps": 419, "latency_ms": 9, "failed": 0}]
    labels = bc.analyze_capacity(steps)["labels"]
    assert "peak" not in labels[1] and "recommended" not in labels[1] and labels[2] == ["stalled"]


def test_connection_delays_detected_from_the_k8s_runs():
    main = {"latency_ms": 48.07, "p50": 1.15, "p99": 2033.6}
    assert bc.has_connection_delays(main, 18.5)
    assert bc.has_connection_delays({"latency_ms": 21.3, "p50": 1.0, "p99": 5.0}, 12)      # mean far above p99
    assert not bc.has_connection_delays({"latency_ms": 2.5, "p50": 0.9, "p99": 3.7}, 16)   # c=1 of that ramp: clean
    # a healthy, loaded run and an overloaded node are not "delays"
    assert not bc.has_connection_delays({"latency_ms": 12.0, "p50": 10.0, "p99": 30.0}, 60)
    assert not bc.has_connection_delays(main, 95)
    assert not bc.has_connection_delays({"latency_ms": None, "p50": 1, "p99": 5})


def test_inconclusive_verdict_is_whole_run():
    ramp = [{"concurrency": 1, "latency_ms": 2.5, "p50": 0.9, "p99": 3.7},
            {"concurrency": 2, "latency_ms": 9.6, "p50": 0.9, "p99": 4.1},
            {"concurrency": 4, "latency_ms": 9.8, "p50": 1.0, "p99": 4.3}]
    clean_main = {"latency_ms": 2.0, "p50": 1.0, "p99": 3.0}
    v = bc.inconclusive_verdict(ramp, clean_main)
    assert v and v["steps"] == [2, 4] and not v["main"] and ramp[1]["delayed"] and not ramp[0].get("delayed")
    assert bc.inconclusive_verdict(ramp[:2], clean_main) is None        # one affected step is left to the stall rule
    assert bc.inconclusive_verdict(ramp[:1], {"latency_ms": 48, "p50": 1.1, "p99": 2000})["main"]


def test_retransmit_delta():
    assert bc.retransmit_delta((1000, 10), (3000, 40)) == {"sent": 2000, "retrans": 30, "fraction": 0.015}
    assert bc.retransmit_delta(None, (1, 1)) is None


def test_verdict_lists_queue_full_steps():
    err = {"HTTP 503": 5}
    smp = {"HTTP 503": '{"message":"Request queue is full"}'}
    ramp = [{"concurrency": 2, "latency_ms": 9.6, "p50": 0.9, "p99": 4.1},
            {"concurrency": 4, "latency_ms": 9.8, "p50": 1.0, "p99": 4.3},
            {"concurrency": 64, "latency_ms": 79, "p50": 1.5, "p99": 2047, "errors": err, "error_samples": smp}]
    v = bc.inconclusive_verdict(ramp, {"latency_ms": 2, "p50": 1, "p99": 3})
    assert v["queue_full"] == [64]


def test_step_cpu_prefers_readings_taken_wholly_inside_the_step():
    s = [{"t": t, "node": "p", "cpu_pct": v} for t, v in ((22.0, 52.0), (40.0, 90.0), (55.0, 100.0))]
    assert bc.step_node_cpu(s, 21.0, 26.0, 15)["settled"] is False
    full = bc.step_node_cpu(s, 20.0, 60.0, 15)
    assert full["settled"] is True and full["samples"] == 2 and full["avg"] == 95.0
    assert bc.step_node_cpu(s, 21.0, 26.0)["settled"] is True   # SSH: no window
    # F14: each reading's own window, where it gives one: 40 s with a 25 s window began at 15, before the step
    s[1]["window_s"], s[2]["window_s"] = 25.0, 10.0
    own = bc.step_node_cpu(s, 20.0, 60.0, 15)
    assert own["samples"] == 1 and own["avg"] == 100.0


def test_lagging_low_cpu_does_not_mark_a_step_stalled():
    steps = [{"concurrency": 4, "rps": 2000}, {"concurrency": 8, "rps": 100, "node_cpu_avg": 10.0, "node_cpu_settled": False}]
    assert bc.mark_stalled_steps(steps) == []
