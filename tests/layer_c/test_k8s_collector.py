"""Layer C: the real K8sCollector against the test server running as a pod with a CPU limit in `kind`.

The truth for CPU is the pod's own cgroup counter, which the test server reports (GET /_stats) and which is what
metrics-server rates over each reading's window. Alongside the collector, a raw poller records every reading's
timestamp and `window` (which the collector keeps since F14 was fixed), and when it could first be read: the
calibration of tests/simulator.py's K8S_* constants.
"""
import bisect
import os
import statistics
import threading
import time

import pytest

import benchmark_collectors as bc
import benchmark_loadgen as lg
from layerc import BODY, need_env, record, save

CPU_MARGIN = 10.0     # percentage points of the limit between a reading and the cgroup over the same window
SETTLED_MARGIN = 10.0
SIM = {"K8S_SPAN_S": 15.0, "K8S_EVERY_S": (13.0, 20.0), "K8S_PUBLISH_DELAY_S": (3.0, 12.0)}   # tests/simulator.py


@pytest.fixture(scope="module")
def k8s():
    if os.environ.get("LAYER_C_MODE") == "ssh":
        pytest.skip("Kubernetes collector is checked in the Kubernetes job")
    return dict(kubeconfig=need_env("LAYER_C_KUBECONFIG"), namespace=need_env("LAYER_C_NAMESPACE"),
                selector=need_env("LAYER_C_SELECTOR"), limit=float(need_env("LAYER_C_CPU_LIMIT")))


def collector(k8s, kubeconfig=None):
    return bc.K8sCollector(k8s["namespace"], k8s["selector"], kubeconfig or k8s["kubeconfig"])


def go_duration_s(s):
    return bc.parse_go_duration(s)


def test_reader_rbac_is_enough(k8s):
    """The RBAC the docs ask for (get/list pods, and pods in metrics.k8s.io) lets the collector start and read."""
    col = collector(k8s)
    col.interval = 2
    col.start()
    time.sleep(1)
    col.stop()
    assert col.failed is None, col.errors
    assert col.cores == pytest.approx(k8s["limit"]) and col.has_cpu_limit
    assert col.limits_text().startswith("CPU %g cores" % k8s["limit"])


def test_missing_metrics_rbac_stops_the_collector(k8s):
    col = collector(k8s, need_env("LAYER_C_KUBECONFIG_NO_METRICS"))
    col.start()
    col.stop()
    assert col.failed and "could not start" in col.failed
    assert "403" in col.failed or "Forbidden" in col.failed


class Sampler(threading.Thread):
    """Calls fn every `every` seconds until stopped; keeps (time, result) pairs."""

    def __init__(self, fn, every):
        threading.Thread.__init__(self, daemon=True)
        self.fn, self.every, self.rows, self.errors = fn, every, [], []
        self.halt = threading.Event()

    def run(self):
        while not self.halt.is_set():
            try:
                self.rows.append((time.time(), self.fn()))
            except Exception as e:   # a slow answer under CPU throttling is not a failure of the test
                self.errors.append(repr(e))
            self.halt.wait(self.every)


def cgroup_rate(stats, a, b):
    """Cores used by the pod between epoch times a and b, from the cgroup counter samples (interpolated)."""
    times = [s["time"] for s in stats]
    if a < times[0] or b > times[-1]:
        return None

    def at(t):
        i = min(max(bisect.bisect_left(times, t), 1), len(times) - 1)
        t0, t1 = times[i - 1], times[i]
        c0, c1 = stats[i - 1]["cgroup_cpu_s"], stats[i]["cgroup_cpu_s"]
        return c0 + (c1 - c0) * (t - t0) / (t1 - t0)

    return (at(b) - at(a)) / (b - a)


def test_k8s_readings_match_the_pods_cgroup(k8s, server, mode):
    from kubernetes import client, config
    api = client.CustomObjectsApi(config.new_client_from_config(config_file=k8s["kubeconfig"]))
    assert server.stats()["cgroup_cpu_s"] is not None, "the pod's cgroup CPU counter cannot be read"
    limit = k8s["limit"]

    stats = Sampler(server.stats, 1.0)

    def raw():
        return api.list_namespaced_custom_object("metrics.k8s.io", "v1beta1", k8s["namespace"], "pods",
                                                 label_selector=k8s["selector"])["items"]
    poller = Sampler(raw, 2.0)
    col = collector(k8s)   # the plugin's own polling interval (5 s)
    t0 = time.time()
    stats.start()
    poller.start()
    col.start(t0)
    phases = []

    def phase(name, seconds, action=None):
        a = time.time()
        if action:
            action()
        rest = a + seconds - time.time()
        if rest > 0:
            time.sleep(rest)
        phases.append((name, a, time.time()))

    server.configure(cost_ms=5, tag="k8s-requests")
    phase("idle", 40)
    phase("burn", 75, lambda: server.burn(1, 75))   # one full core under a smaller limit: 100% of the limit
    phase("idle", 40)
    phase("requests", 0, lambda: lg.run_load(server.url, BODY, 0, 8, duration_s=75))
    phase("idle", 35)
    col.stop()
    poller.halt.set()
    stats.halt.set()
    poller.join()
    stats.join()
    assert col.failed is None, col.errors
    srows = [s for _, s in stats.rows]

    # every distinct reading the raw poller saw, with its window and when it was first readable
    seen = {}
    for when, items in poller.rows:
        for it in items:
            key = (it["metadata"]["name"], it["timestamp"])
            if key not in seen:
                seen[key] = {"ts": bc._metrics_epoch(it["timestamp"]), "window": go_duration_s(it["window"]),
                             "seen": when, "milli": 1000 * sum(bc.parse_cpu_quantity(c["usage"]["cpu"])
                                                               for c in it["containers"])}
    raw_by_ts = {round(r["ts"], 3): r for r in seen.values()}

    rows, misses, wrong_window = [], 0, []
    for s in col.samples:
        ts = s["t"] + t0
        r = raw_by_ts.get(round(ts, 3))
        if r is None:   # read by the collector, missed by the 2 s poller (it was replaced in between)
            misses += 1
            continue
        if s.get("window_s") is None or abs(s["window_s"] - r["window"]) > 1e-3:   # F14: the collector keeps it
            wrong_window.append((s["t"], s.get("window_s"), r["window"]))
        true_w = cgroup_rate(srows, ts - r["window"], ts)
        true_15 = cgroup_rate(srows, ts - 15.0, ts)
        if true_w is None:
            continue
        rows.append({"t": round(s["t"], 1), "window": r["window"], "cpu_pct": round(s["cpu_pct"], 1),
                     "true_pct": round(100 * true_w / limit, 1),
                     "true_15s_pct": None if true_15 is None else round(100 * true_15 / limit, 1),
                     "phase": next((n for n, a, b in phases if a <= ts - r["window"] and ts <= b), "mixed")})
    save("k8s-readings-%s.json" % mode, {"phases": phases, "t0": t0, "rows": rows, "raw": sorted(
        seen.values(), key=lambda r: r["ts"]), "stats_errors": stats.errors, "poller_errors": poller.errors})
    assert len(rows) >= 10, "too few readings matched: %d (missed %d)" % (len(rows), misses)

    off = [r for r in rows if abs(r["cpu_pct"] - r["true_pct"]) > CPU_MARGIN]
    burn = [r["cpu_pct"] for r in rows if r["phase"] == "burn"]
    idle = [r["cpu_pct"] for r in rows if r["phase"] == "idle"]
    busy_req = [r for r in rows if r["phase"] == "requests"]

    # calibration of the simulator: reading windows, spacing, and delay before a reading can be read
    raws = sorted(seen.values(), key=lambda r: r["ts"])
    windows = [r["window"] for r in raws]
    gaps = [b["ts"] - a["ts"] for a, b in zip(raws, raws[1:])]
    delays = [r["seen"] - r["ts"] for r in raws]
    f14 = [r for r in rows if r["true_15s_pct"] is not None and r["window"] > 16
           and abs(r["true_15s_pct"] - r["true_pct"]) > CPU_MARGIN]

    def outside(vals, lo, hi):
        return sum(1 for v in vals if v < lo or v > hi)

    record("k8s_" + mode, {
        "readings_matched": len(rows), "collector_samples": len(col.samples), "missed_by_poller": misses,
        "max_abs_error_pct": max(abs(r["cpu_pct"] - r["true_pct"]) for r in rows),
        "over_margin": len(off), "burn_readings": burn, "idle_readings": idle,
        "request_readings": [(r["cpu_pct"], r["true_pct"]) for r in busy_req],
        "window_s": [min(windows), statistics.median(windows), max(windows)],
        "gap_s": [min(gaps), statistics.median(gaps), max(gaps)],
        "publish_delay_s": [min(delays), statistics.median(delays), max(delays)],
        "windows_not_15s": outside(windows, 14.5, 15.5), "gaps_outside_sim": outside(gaps, *SIM["K8S_EVERY_S"]),
        "delays_outside_sim": outside(delays, SIM["K8S_PUBLISH_DELAY_S"][0] - 2, SIM["K8S_PUBLISH_DELAY_S"][1] + 2),
        "readings": len(raws), "f14_readings_where_15s_differs": len(f14)})

    # F14: the plugin judges a step by the readings whose own window lies inside it. Burn and the idle phase after it,
    # each taken as a ramp step: a reading whose window reaches back into the burn must not count as settled idle.
    by_name = [(n, a - t0, b - t0) for n, a, b in phases]
    burn_step = bc.step_node_cpu(col.samples, by_name[1][1], by_name[1][2], bc.K8S_METRICS_WINDOW_S)
    idle_step = bc.step_node_cpu(col.samples, by_name[2][1], by_name[2][2], bc.K8S_METRICS_WINDOW_S)
    record("k8s_steps_" + mode, {"burn_step": burn_step, "idle_after_burn_step": idle_step,
                                 "wrong_window": wrong_window})

    assert not wrong_window, "samples without the reading's own window: %s" % wrong_window
    assert burn_step and burn_step["settled"] and abs(burn_step["avg"] - 100) <= SETTLED_MARGIN, burn_step
    # 40 s of idle can hold no reading whose window lies wholly inside it (then this proves nothing; see the record)
    assert not (idle_step and idle_step["settled"]) or idle_step["peak"] <= 15, idle_step
    assert not off, "readings off the cgroup by more than %g points: %s" % (CPU_MARGIN, off)
    assert burn and all(abs(v - 100) <= SETTLED_MARGIN for v in burn), burn
    assert idle and all(v <= 15 for v in idle), idle
