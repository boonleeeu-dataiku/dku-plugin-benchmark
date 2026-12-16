"""The capture block: what one run measured and decided, as one JSON line in the macro log.

The macro writes `BENCHMARK CAPTURE {json}` once per run, after `BENCHMARK VERDICT`. It holds the settings that shape
the measurement, the ramp steps, the main run, every CPU reading and the verdict, so that a real run can be compared
with the simulator (test plan, phase 9) without the report's wording.

The block is scrubbed before it is written, because captures may be committed to a public repository: node and pod
names become node-1, pod-1, ... (in order of first reading), and URLs, IP addresses, the target's host name and the
load generator's host name are replaced in every string. Response bodies are left out. The API key and the request
payload are never part of it.

Times are seconds on the run's own clock (0 = the start of the macro's measurements), as the collectors' readings use.
"""
import re

SCHEMA = 1
BODY_KEYS = ("body", "bodies", "error_body", "error_samples", "sample", "payload")   # left out: server text
_URL = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s\"'<>]+")
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?![\d.])")
# an IPv6 address: hex groups and colons, with "::" or a hex letter or 7 colons (so not a clock time like 12:30:45)
_IPV6 = re.compile(r"\[?(?<![\w:])(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}(?![\w:])\]?(?::\d+)?")
# the macro settings that shape the measurement; never the target, the API key, the payload or the SSH settings
SETTINGS = ("load_generator", "collector", "loop_type", "keep_alive", "num_requests", "concurrency", "run_seconds",
            "target_rate", "repeat_runs", "infer_utilization", "latency_target_ms", "latency_target_percentile",
            "cpu_cores", "request_timeout", "ramp_max_concurrency", "ramp_step_seconds", "endpoint_type",
            "use_api_key", "trust_all_ssl")
STEP_KEYS = ("concurrency", "rps", "latency_ms", "p50", "p95", "p99", "failed", "total", "errors", "t_start", "t_end",
             "gen_cpu_pct", "gen_bound", "node_cpu_avg", "node_cpu_peak", "node_cpu_samples", "node_cpu_settled",
             "judged_cpu_avg", "judged_cpu_settled",
             "stalled", "slow")
MAIN_KEYS = ("rps", "served_rps", "latency_ms", "percentiles_ms", "failed", "total", "errors", "wall_s", "min_ms", "max_ms",
             "generator_cpu_pct", "generator_bound", "slower_than_run", "non_2xx", "p50", "p95", "p99", "max")
READING_KEYS = ("t", "node", "cpu_pct", "mem_used_mb", "mem_total_mb", "window_s")


class Scrubber(object):
    """Replaces node names, host names, URLs and IP addresses in strings, and leaves out response bodies."""

    def __init__(self, nodes=(), hosts=(), prefix="node"):
        self.alias = {}
        for n in nodes:
            if n is not None and n not in self.alias:
                self.alias[n] = "%s-%d" % (prefix, len(self.alias) + 1)
        self.hosts = sorted({h for h in hosts if h}, key=len, reverse=True)

    def text(self, s):
        s = _URL.sub("<url>", s)
        for name in sorted(self.alias, key=lambda n: len(str(n)), reverse=True):
            s = s.replace(str(name), self.alias[name])
        for h in self.hosts:
            s = s.replace(h, "<host>")
        s = _IPV4.sub("<ip>", s)
        return _IPV6.sub(lambda m: "<ip>" if _is_ipv6(m.group(0)) else m.group(0), s)

    def __call__(self, x):
        if isinstance(x, dict):
            return {self.text(k) if isinstance(k, str) else k: ("<removed>" if k in BODY_KEYS else self(v))
                    for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [self(v) for v in x]
        if isinstance(x, str):
            return self.text(x)
        if isinstance(x, (int, float, bool)) or x is None:
            return x
        return self.text(str(x))


def _is_ipv6(text):
    core = text.strip("[]").split("]")[0]
    return "::" in core or core.count(":") >= 7 or bool(re.search(r"[a-fA-F]", core))


def _pick(d, keys):
    return {k: d[k] for k in keys if d and k in d}


def capture(config, samples, ramp, ramp_stop, main, ab_start, ab_end, pauses, decision, plugin_version=None,
            target_host=None, generator_host=None, main_runs=None, pod_cpu_limit=None, uncapped_pods=None):
    """The capture block as a dict, scrubbed. config: the macro's settings; samples: every collector reading; ramp:
    the ramp steps; main: the main run's results (the Python/vegeta summary, or what was parsed from ab's output);
    main_runs: each run when repeated; decision: benchmark_verdict.decide(). pod_cpu_limit, uncapped_pods:
    (Kubernetes) whether a pod sets a CPU limit on every container, and the pods that do not."""
    collector = (config or {}).get("collector")
    scrub = Scrubber([x.get("node") for x in samples or ()] + list(uncapped_pods or ()), (target_host, generator_host),
                     "pod" if collector == "kubernetes" else "node")
    out = {
        "schema": SCHEMA,
        "plugin_version": plugin_version,
        "settings": _pick(config or {}, SETTINGS),
        "ramp": [_pick(st, STEP_KEYS) for st in ramp or ()],
        "ramp_stop": ramp_stop,
        "main": dict(_pick(main or {}, MAIN_KEYS), start=ab_start, end=ab_end),
        "main_runs": [_pick(r, MAIN_KEYS) for r in main_runs] if main_runs else None,
        "pauses": [list(p) for p in pauses or ()],
        "readings": [_pick(x, READING_KEYS) for x in samples or ()],
        "verdict": decision,
    }
    if collector == "kubernetes":
        out["pod_cpu_limit"] = pod_cpu_limit
        out["uncapped_pods"] = list(uncapped_pods or ())
    return scrub(out)
