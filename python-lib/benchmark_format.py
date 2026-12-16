"""One formatter per unit: every number the report, its tables, charts and the macro log print goes through one of
these, so one kind of number always looks the same (dev/wording-audit-0.10.0.md, "Number formats").

A formatter shows the measured value as measured, at its unit's one precision, and never rounds it toward a band edge.
None prints as "n/a". No other module formats a number with its own spec (tests/test_wording.py checks it).
"""


def rps(v):
    """Requests per second (throughput, served, a sent rate): whole numbers; two significant digits below 1."""
    return "n/a" if v is None else "%.2g" % v if 0 < v < 1 else "%.0f" % v


def ms(v):
    """Milliseconds (response times, a latency target, CPU per request): one decimal below 100 ms, whole from it."""
    return "n/a" if v is None else ("%.0f ms" % v if v >= 100 else "%.1f ms" % v)


def step_ms(x, key):
    """One response time of a step or run, x[key]: whole milliseconds when its p50, p95 and p99 are all whole (Apache
    Bench reports no finer, so no false decimals are added), else ms()."""
    v = x.get(key)
    vals = [x.get(k) for k in ("p50", "p95", "p99") if x.get(k) is not None]
    whole_ms = bool(vals) and all(float(u).is_integer() for u in vals)
    return "%.0f ms" % v if v is not None and whole_ms else ms(v)


def cpu_pct(v):
    """A CPU %, measured or estimated: one decimal (90.82 -> '90.8%')."""
    return "n/a" if v is None else "%.1f%%" % v


def failed_pct(v):
    """A share of failed requests in %: one decimal, but never 0.0 for a failure nor 100.0 when some request
    succeeded (0.004 -> '0.004', 99.97 -> '99.9')."""
    if v is None:
        return "n/a"
    if 0 < v < 0.05:
        return "%.1g" % v if v >= 0.0001 else "<0.0001"
    if 99.95 <= v < 100:
        return "99.9"
    return "%.1f" % v


def count(v):
    """A count (requests, failures, readings, runs, pods, bytes, characters): a whole number."""
    return "n/a" if v is None else "%d" % v


def concurrency(v):
    """A concurrency level: a whole number."""
    return count(v)


def levels(v):
    """Concurrency levels: [1, 2, 4] -> '1, 2 and 4'."""
    v = [concurrency(c) for c in v or ()]
    return " and ".join(v) if len(v) < 3 else ", ".join(v[:-1]) + " and " + v[-1]


def seconds(v):
    """A duration in seconds (run length, ramp step, pause, wall time, timeout): one decimal."""
    return "n/a" if v is None else "%.1f s" % float(v)


def cores(v):
    """CPU cores (a host's, a pod's limit, the cores entered): as many digits as given, no trailing zeros."""
    return "n/a" if v is None else "%g" % float(v)


def mib(v):
    """Memory in MiB: whole."""
    return "n/a" if v is None else "%.0f MiB" % v
