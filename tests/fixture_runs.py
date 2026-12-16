"""The saved evidence() inputs in tests/fixtures/: load(name) -> evidence(), with what the runnable derives from the
ramp (the capacity result, the stalled steps, each step's CPU) derived the same way."""
import json
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "python-lib"))
import benchmark_verdict as bv  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures")
NAMES = sorted(f[:-5] for f in os.listdir(FIXTURES) if f.endswith(".json"))


def _keys(pc):
    return {(int(k) if float(k).is_integer() else float(k)): v for k, v in pc.items()}


def load(name):
    ev = json.load(open(os.path.join(FIXTURES, name + ".json")))["evidence"]
    if ev.get("py_result"):
        ev["py_result"]["percentiles_ms"] = _keys(ev["py_result"]["percentiles_ms"])
    ev["pauses"] = [tuple(p) for p in ev.get("pauses") or ()]
    ramp = ev.get("ramp") or []
    ev["node_cpu_by_c"] = {s["concurrency"]: {"avg": s["node_cpu_avg"], "peak": s.get("node_cpu_peak"),
                                              "samples": s.get("node_cpu_samples"),
                                              "settled": s.get("node_cpu_settled", True)}
                           for s in ramp if s.get("node_cpu_avg") is not None}
    ev["stalled_steps"] = [s for s in ramp if s.get("stalled")]
    ev["cap"] = bv.capacity(ramp, ev.get("target_ms"), ev.get("target_pct") or 95, ev.get("ramp_stop")) if ramp else None
    return bv.evidence(**ev)
