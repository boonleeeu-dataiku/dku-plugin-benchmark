"""Band edges: for each fact, a value on each side of every edge gives the right band (spec section 3).
One table per fact. Combinations of bands are not tested: no sentence depends on one."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))
import benchmark_verdict as bv  # noqa: E402


def step(c, rps, failed=0, total=1000, **kw):
    return dict(concurrency=c, rps=rps, latency_ms=5.0, p50=5.0, p95=8.0, p99=10.0, failed=failed, total=total, **kw)


def run(rps, failed=0, total=1000, p95=8.0):
    return {"rps": rps, "failed": failed, "total": total, "p50": 5.0, "p95": p95, "p99": 10.0, "latency_ms": 5.0}


def ev(ramp=(), runs=None, **kw):
    """A black-box Python run: evidence() of a closed-loop main run at concurrency 8, with a ramp when given."""
    r = (runs or [run(100)])[0]
    py = {"rps": r["rps"], "latency_ms": 5.0, "percentiles_ms": {50: 5.0, 95: r["p95"], 99: 10.0}, "failed": r["failed"],
          "total": r["total"], "errors": {}}
    ramp = [dict(s) for s in ramp]
    args = dict(ramp=ramp, ramp_stop=kw.pop("ramp_stop", "knee_confirmed" if ramp else None), py_result=py,
                concurrency=8, keep_alive=True, repeat={"runs": runs} if runs and len(runs) > 1 else None)
    args["cap"] = bv.capacity(ramp, kw.get("target_ms"), 95, args["ramp_stop"]) if ramp else None
    args.update(kw)
    return bv.evidence(**args)


def band(a, fact):
    return a["facts"][fact]["band"]


@pytest.mark.parametrize("pct,expected", [
    (None, "unknown"), (0, "low"), (69.9, "low"), (70, "busy"), (89.9, "busy"), (90, "full"), (100, "full")])
def test_cpu_scale(pct, expected):
    assert bv.cpu_band(pct) == expected


@pytest.mark.parametrize("failed,total,expected", [
    (0, 1000, "none"), (1, 1000, "some"), (10, 1000, "some"), (11, 1000, "many"), (1000, 1000, "many")])
def test_main_failures(failed, total, expected):
    assert bv.failures_band(failed, total) == expected


@pytest.mark.parametrize("ramp,runs,delays,expected", [
    ([], [run(100, 10)], None, "usable"),                                   # 1% failed: still usable
    ([], [run(100, 11)], None, "unusable"),                                 # more than 1%
    ([], [run(100), run(90, 11)], None, "unusable"),                        # the planning run decides
    ([step(1, 100, 11), step(2, 150, 10)], [run(100, 500)], None, "usable"),   # one usable ramp step is enough
    ([step(1, 100, 11), step(2, 150, 20)], [run(100)], None, "unusable"),   # every ramp step failed more than 1%
    ([], [run(100)], {"main": True}, "inconclusive"),
    ([], [run(100, 11)], {"main": True}, "unusable"),                       # unusable comes first
])
def test_validity(ramp, runs, delays, expected):
    assert bv.validity_band(ramp, runs, delays) == expected


def test_validity_inconclusive_edge_is_the_delay_check():
    slow_tail = dict(latency_ms=5.0, p50=5.0, p99=1000.0)
    import benchmark_collectors as bc   # the delay check's edges live there; benchmark_verdict names them
    assert bc.has_connection_delays(slow_tail) and not bc.has_connection_delays(dict(slow_tail, p99=999.0))
    assert not bc.has_connection_delays(slow_tail, node_cpu=bv.DELAY_MAX_NODE_CPU)
    assert bc.has_connection_delays(slow_tail, node_cpu=bv.DELAY_MAX_NODE_CPU - 0.1)


GOOD = [step(1, 100), step(2, 190), step(4, 300)]


@pytest.mark.parametrize("ramp,stop,expected", [
    ([], None, "off"),
    (GOOD, "knee_confirmed", "found"),
    (GOOD[:2], "knee_confirmed", "found"),                                  # 2 usable steps are enough
    (GOOD[:1] + [step(2, 190, 20)], "errors", "too_few"),                   # 1 usable step
    (GOOD[:1] + [step(2, 5, slow=True)], "max_concurrency", "slow"),
    (GOOD[:2] + [step(4, 120, stalled=True)], "knee_unconfirmed", "stalled"),
    (GOOD[:2] + [step(4, 200, gen_bound=True)], "generator_bound", "generator_limited"),
    (GOOD[:2] + [step(4, 200, 5, gen_bound=True)], "errors", "generator_limited"),
    (GOOD[:2] + [step(4, 200, 5)], "errors", "found"),
])
def test_ramp(ramp, stop, expected):
    assert bv.ramp_band(ramp, stop) == expected


@pytest.mark.parametrize("later,expected", [
    ([step(8, 299)], "flattened"),                         # past the peak, not above it
    ([step(8, 240)], "flattened"),                         # 80% of the peak: not degraded
    ([step(8, 239)], "degraded"),                          # below 80%
    ([step(8, 301)], "rising"),                            # the highest level tested had the most throughput
    ([step(8, 200), step(16, 290)], "degraded"),           # a recovery after it changes nothing
])
def test_shape(later, expected):
    ramp = GOOD + later
    assert bv.shape_band(ramp, bv.bc.analyze_capacity(ramp)) == expected


@pytest.mark.parametrize("target_ms,levels,expected", [
    (None, [(1, 10.0)], "none_set"),
    (50, [(1, None)], "not_measured"),
    (50, [(1, 50.0), (2, 49.0)], "met_all"),               # equal to the target meets it
    (50, [(1, 50.1), (2, 60.0)], "met_none"),
    (50, [(1, 40.0), (2, 50.1)], "best_level"),
    (50, [(1, 51.0), (2, 40.0)], "best_level"),            # some levels met it, whichever
])
def test_target(target_ms, levels, expected):
    assert bv.target_band(target_ms, levels, "p95")[0] == expected


def test_target_without_a_ramp_needs_every_run_to_meet_it():
    assert band(bv.assess(ev(runs=[run(100, p95=50.0), run(100, p95=50.0)], target_ms=50)), "target") == "met_all"
    assert band(bv.assess(ev(runs=[run(100, p95=50.0), run(100, p95=50.1)], target_ms=50)), "target") == "met_none"


@pytest.mark.parametrize("rates,expected", [
    ([100], "single"), ([100, 90], "steady"), ([100, 89.9], "variable"), ([100, 100, 100], "steady")])
def test_main_result(rates, expected):
    assert bv.main_result_band([run(r) for r in rates]) == expected


PEAK, REC, SAFE = {"concurrency": 16, "rps": 1000.0}, {"concurrency": 8}, {"concurrency": 32}


@pytest.mark.parametrize("open_loop,rate,c,served,safe,expected", [
    (False, None, 4, 500, SAFE, "below_rec"),
    (False, None, 8, 500, SAFE, "at_rec"),
    (False, None, 9, 500, SAFE, "past_rec"),
    (False, None, 32, 500, SAFE, "past_rec"),             # at the safe ceiling
    (False, None, 33, 500, SAFE, "past_safe"),
    (False, None, 64, 500, None, "past_rec"),             # no safe ceiling
    (True, 899, None, 500, None, "open_below"),
    (True, 900, None, 500, None, "open_near"),
    (True, 999, None, 500, None, "open_near"),
    (True, 1000, None, 500, None, "open_past"),
    (False, None, 64, 1100, SAFE, "past_safe"),           # 1.1 x the peak: not above it
    (False, None, 64, 1100.1, SAFE, "above_peak"),        # takes precedence
    (True, 2000, None, 1100.1, None, "above_peak"),
])
def test_position(open_loop, rate, c, served, safe, expected):
    assert bv.position_band(open_loop, rate, c, served, PEAK, REC, safe) == expected


@pytest.mark.parametrize("gen_cpu,expected", [(79.9, False), (80, True)])
def test_note_generator_near_limit(gen_cpu, expected):
    a = bv.assess(ev(GOOD[:2] + [step(4, 300, gen_cpu_pct=gen_cpu)]))
    assert (band(a, "generator_near_limit") == "yes") == expected


@pytest.mark.parametrize("fraction,expected", [(0.0049, False), (0.005, True)])
def test_note_retransmits(fraction, expected):
    a = bv.assess(ev(retrans={"sent": 10000, "retrans": 1, "fraction": fraction}))
    assert (band(a, "retransmits") == "yes") == expected


def _readings(times, node="node-1"):
    return [{"t": float(t), "node": node, "cpu_pct": 50.0} for t in times]


@pytest.mark.parametrize("times,few,none", [
    ([], False, True), ([12], True, False), ([12, 14], True, False), ([12, 14, 16], False, False)])
def test_notes_main_readings(times, few, none):
    a = bv.assess(ev(collector="ssh", samples=_readings(times), has_collectors=True, ab_start=10.0, ab_end=20.0))
    assert (band(a, "main_readings_few"), band(a, "main_readings_none")) == ("yes" if few else "no",
                                                                             "yes" if none else "no")


@pytest.mark.parametrize("errors,note", [
    ({"OSError: Cannot assign requested address": 3}, "port_exhaustion"),
    ({"ClientConnectorCertificateError": 3}, "certificate_errors"),
    ({"SSLError": 1}, "certificate_errors"),
])
def test_notes_from_error_kinds(errors, note):
    e = ev(runs=[run(100, 3)])
    e["main"]["errors"] = errors
    assert band(bv.assess(e), note) == "yes"
    assert band(bv.assess(ev()), note) == "no"


@pytest.mark.parametrize("keep_alive,ab_keep_alive,expected", [
    (False, None, True), (True, None, False), (True, (899, 1000), True), (True, (900, 1000), False)])
def test_note_new_connections(keep_alive, ab_keep_alive, expected):
    e = ev(keep_alive=keep_alive)
    e["ab_keep_alive"] = ab_keep_alive
    assert (band(bv.assess(e), "new_connections") == "yes") == expected


@pytest.mark.parametrize("collector,samples,limit,cores,expected", [
    (None, False, False, None, "none"),
    ("ssh", True, False, 4, "node_cores"),
    ("kubernetes", True, False, [2.0], "no_limit"),
    ("kubernetes", True, True, [2.0], "pod_limit"),
    ("kubernetes", True, True, [2.0, 2.0], "per_pod"),
    ("kubernetes", True, True, [1.0, 2.0], "differs"),
])
def test_cpu_scale_meaning(collector, samples, limit, cores, expected):
    e = {"has_samples": samples, "collector": collector, "pod_cpu_limit": limit, "collector_cores": cores}
    assert bv.cpu_scale_band(e)[0] == expected


def test_cpu_is_not_judged_for_pods_without_a_cpu_limit():
    kube = dict(collector="kubernetes", has_collectors=True, ab_start=10.0, ab_end=100.0,
                samples=[{"t": float(t), "node": "pod-1", "cpu_pct": 95.0, "window_s": 5} for t in (40, 60, 80)])
    assert band(bv.assess(ev(pod_cpu_limit=True, **kube)), "main_cpu") == "full"
    assert band(bv.assess(ev(pod_cpu_limit=False, **kube)), "main_cpu") == "unknown"


def test_planning_run_has_the_most_failures_then_the_lowest_throughput():
    runs = [run(100), run(90), run(120, 1)]
    assert bv.planning_run(runs) is runs[2]
    assert bv.planning_run(runs[:2]) is runs[1]


def test_apache_bench_failures_count_non_2xx_responses_once():
    text = ("Complete requests:      5000\nFailed requests:        2\nNon-2xx responses:      24\n"
            "Requests per second:    282.45 [#/sec] (mean)\nTime per request:       113.296 [ms] (mean)\n"
            "  50%     98\n  95%    180\n  99%    240\n")
    a = bv.assess(bv.evidence(generator="ab", ab_text=text, concurrency=32, keep_alive=False))
    assert a["facts"]["main_failures"] == {"band": "some", "figures": {"failed": 26, "total": 5000}}
    assert band(a, "new_connections") == "yes" and band(a, "main_result") == "single"
    # ab prints "Failed requests: 0" even when every response was an HTTP error
    ab0 = bv.evidence(generator="ab", ab_text="Failed requests:        0\nNon-2xx responses:      7\n", concurrency=8)
    assert bv.assess(ab0)["facts"]["main_failures"]["figures"]["failed"] == 7


def test_cpu_bands_leave_out_pods_with_a_container_without_a_cpu_limit():
    """A pod with a container without a CPU limit can pass 100%: the CPU bands come from the other pods only."""
    def r(t, node, pct):
        return {"t": float(t), "node": node, "cpu_pct": pct, "window_s": 5}
    samples = [r(t, "pod-1", 50.0) for t in (40, 60, 80)] + [r(t, "pod-2", 300.0) for t in (40, 60, 80)]
    ramp = [step(1, 100, t_start=30.0, t_end=90.0), step(2, 100), step(4, 100)]
    kube = dict(collector="kubernetes", has_collectors=True, ab_start=10.0, ab_end=100.0, samples=samples,
                pod_cpu_limit=True, ramp=ramp, node_cpu_by_c={1: bv.bc.step_node_cpu(samples, 30.0, 90.0, 5)})
    every = bv.assess(ev(**kube))
    assert (band(every, "main_cpu"), band(every, "cpu_at_peak"), band(every, "uncapped_pods")) == ("full", "full", "no")
    assert every["facts"]["main_cpu"]["figures"]["who"] == "the busiest pod"
    capped = bv.assess(ev(uncapped_pods=["pod-2"], cpu_window_s=5, **kube))
    assert (band(capped, "main_cpu"), band(capped, "cpu_at_peak"), band(capped, "uncapped_pods")) == ("low", "low", "yes")
    for fact in ("main_cpu", "cpu_at_peak"):
        assert capped["facts"][fact]["figures"]["who"] == "the pod with a CPU limit on every container"
    # no pod with a CPU limit on every container: CPU is not judged, and the no_limit sentence says why instead
    none = bv.assess(ev(uncapped_pods=["pod-1", "pod-2"], **dict(kube, pod_cpu_limit=False)))
    assert (band(none, "main_cpu"), band(none, "uncapped_pods")) == ("unknown", "no")


def test_the_delay_checks_cpu_leaves_out_pods_with_a_container_without_a_cpu_limit():
    def r(t, node, pct):
        return {"t": float(t), "node": node, "cpu_pct": pct, "window_s": 5}
    samples = [r(t, "pod-1", 20.0) for t in (40, 60, 80)] + [r(t, "pod-2", 300.0) for t in (40, 60, 80)]
    kube = dict(collector="kubernetes", has_collectors=True, ab_start=10.0, ab_end=100.0, samples=samples,
                pod_cpu_limit=True)
    assert ev(**kube)["main_node_cpu"] == 300.0
    assert ev(uncapped_pods=["pod-2"], **kube)["main_node_cpu"] == 20.0
    assert ev(uncapped_pods=["pod-1", "pod-2"], **dict(kube, pod_cpu_limit=False))["main_node_cpu"] is None
