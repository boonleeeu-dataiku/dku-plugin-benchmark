"""What a simulated run's verdict should say, worked out from the truth of the run (see simulator.py).

expected(run) returns the kind, the capacity numbers and, per finding code, True (must appear), False (must not) or
None (undefined: no agreed answer, or the run is too close to a threshold to tell). Nothing is imported from the
plugin: the thresholds below are the agreed rules, written down a second time so that a changed constant is noticed.
"""
import math
from collections import namedtuple

from simulator import IDLE_CPU, K8S_EVERY_S, node_cpu

# the agreed thresholds, and how close to one a figure may be before there is no right answer
FAILED_SHARE = 0.01                          # above this a ramp step or a single run is unusable (F1)
RECOMMENDED, COLLAPSE, KNEE_GAIN, MISSED_PEAK = 0.9, 0.8, 1.10, 1.1
STALL_CPU, NOT_LIMIT_CPU, BUSY_DELAY_CPU, HEADROOM_CPU, LIMIT_CPU, SATURATED_CPU, AT_LIMIT_CPU = 30, 70, 70, 85, 90, 90, 95
GENERATOR_BUSY = 0.8
NEW_CONNECTIONS = 25000                      # new connections a generator host can open in about a minute
NEEDED_S = {"kubernetes": 60, "ssh": 30}     # the run length the too-short note asks for
RATIO_MARGIN = 0.03                          # relative, for throughput against a threshold
CPU_MARGIN = 6.0                             # percentage points
PLUGIN_SSH_SPAN_S = 1.2                      # how long before its timestamp the plugin takes an SSH reading to begin

# every code the verdict can hold (test_verdict_rules.py checks the list against benchmark_verdict.py)
CODES = (
    "AB_GENERATOR_BOUND", "AB_NO_KEEPALIVE", "COLLECTOR_WARNINGS", "CONNECTION_DELAYS", "CPU_AT_RECOMMENDED",
    "CPU_ESTIMATE", "CPU_HIGH_DURING_COLLAPSE", "CPU_SCALE", "CPU_SINGLE_RUN", "CPU_UNSETTLED",
    "ERRATIC_PAST_PEAK", "FAILED_PEAK", "FEW_SAMPLES", "FLATTENED", "GENERATOR_LIMITED", "GENERATOR_NEAR_SATURATION",
    "IDLE_LATENCY", "LOW_HEADROOM", "MAIN_ABOVE_SAFE", "MAIN_CPU", "MAIN_FAILURES", "MAIN_GENERATOR_BOUND",
    "MAIN_HEADROOM", "NODE_AT_CPU_LIMIT",
    "NODE_NOT_LIMIT", "NODE_SATURATED", "NO_PEAK_SINGLE_RUN", "NO_SLOWDOWN", "NO_UTILIZATION",
    "OPEN_LOOP_ABOVE_PEAK", "OPEN_LOOP_BELOW_PEAK_FAILURES", "OPEN_LOOP_RATE", "OVERLOADED", "PAUSES_LEFT_OUT", "PEAK",
    "POD_AT_CPU_LIMIT", "PORT_EXHAUSTION_RISK", "QUEUE_FULL", "RAMP_CPU_LAG", "RAMP_MISSED_PEAK", "RAMP_NO_CPU",
    "RAMP_STEP_FAILED", "RAMP_STOPPED", "READINGS_IN_WINDOW", "RECOMMENDED", "REPEATS_SPREAD", "RESULTS_UNUSABLE",
    "RETRANSMITS", "SAFE_CEILING", "SINGLE_RUN", "SLOWER_THAN_STEP", "SSL_CERTIFICATE_TIP", "STALLED_STEPS", "START_READINGS_LEFT_OUT",
    "TARGET_ALL", "TARGET_BEST_LEVEL", "TARGET_EXCEEDED", "TARGET_MET", "TARGET_NONE", "TARGET_NOT_MEASURED",
    "TARGET_UNAVAILABLE")
CAPACITY = ("PEAK", "RECOMMENDED", "FAILED_PEAK", "SAFE_CEILING", "FLATTENED", "NO_SLOWDOWN", "MAIN_HEADROOM")
NODE_CPU = ("CPU_AT_RECOMMENDED", "CPU_UNSETTLED", "LOW_HEADROOM", "POD_AT_CPU_LIMIT", "NODE_NOT_LIMIT",
            "NODE_AT_CPU_LIMIT", "CPU_HIGH_DURING_COLLAPSE", "MAIN_CPU")

AFTER_F1 = ("NO_PEAK_SINGLE_RUN", "IDLE_LATENCY", "MAIN_FAILURES", "RAMP_MISSED_PEAK", "MAIN_ABOVE_SAFE", "CPU_ESTIMATE",
            "NODE_SATURATED", "CPU_SINGLE_RUN", "OPEN_LOOP_ABOVE_PEAK", "OPEN_LOOP_BELOW_PEAK_FAILURES", "TARGET_ALL",
            "TARGET_BEST_LEVEL", "TARGET_NONE", "TARGET_MET", "TARGET_EXCEEDED", "STALLED_STEPS", "ERRATIC_PAST_PEAK",
            "TARGET_UNAVAILABLE", "TARGET_NOT_MEASURED", "OVERLOADED")

Expected = namedtuple("Expected", "kind numbers codes unusable")


def share_failed(load):
    return load.failed / float(load.total) if load.total else 0.0


def worst(loads):
    """The main run the report details: most failures, then highest p99."""
    return max(loads, key=lambda l: (share_failed(l), l.p99 or 0))


def unusable(run):
    """Agreed rule (F1): with more than 1% failures at every ramp level (or in a single closed-loop run) there is no
    capacity to report."""
    if run.ramp:
        return all(share_failed(l) > FAILED_SHARE for l in run.ramp)
    return run.config.get("loop_type") != "open" and share_failed(worst(run.main)) > FAILED_SHARE


def _above(value, threshold, margin):
    """True / False, or None within the margin."""
    if value >= threshold + margin:
        return True
    return False if value <= threshold - margin else None


def _same(a, b):
    """a when both answers agree, otherwise None."""
    return a if a == b else None


def _any(values):
    values = list(values)
    return True if any(v is True for v in values) else None if any(v is None for v in values) else False


def _busiest(run, load):
    """True CPU of the busiest node under a load, or None without collectors."""
    return None if run.world.mode == "none" else node_cpu(load.cpu, max(run.world.server.nodes))


def _node_above(run, load, threshold, margin):
    """_above for a ramp level's node CPU (an SSH step no longer takes in the step before: F10)."""
    return _above(_busiest(run, load), threshold, margin)


def _delayed(load, cpu):
    """Did a share of this load's requests lose seconds while the node was not busy?"""
    mean, p50, p99 = load.latency_ms, load.p50, load.p99
    if mean is None or p50 is None or p99 is None:
        return False
    times = p99 / max(p50, 0.1)   # a slow tail: the slowest 1% take 1 s or more and 20 times the median
    tail = False if p99 <= 900 or times <= 17 else True if p99 >= 1100 and times >= 23 else None
    heavy = None if mean >= 4 and 1.35 < mean / p99 < 1.65 else mean >= 5 and mean > 1.5 * p99
    slow = _any([tail, heavy])
    if slow is False or cpu is None:
        return slow
    busy = _above(cpu, BUSY_DELAY_CPU, CPU_MARGIN)
    return False if busy else None if busy is None else slow


def _stalls(run):
    """Per ramp level: True (throughput collapsed while the node was not busy), False, or None."""
    out, best = [], 0.0
    # readings of a slow metrics-server say too little about one step
    unsettled = run.world.mode == "kubernetes" and run.world.server.metrics_every != K8S_EVERY_S
    for load in run.ramp:
        cpu = _busiest(run, load)
        if cpu is None or not best:
            stalled = False
        elif unsettled and load.rps < COLLAPSE * best + RATIO_MARGIN * best:
            stalled = None
        else:
            fell = None if abs(load.rps / best - COLLAPSE) < RATIO_MARGIN else load.rps < COLLAPSE * best
            idle = None if abs(cpu - STALL_CPU) < CPU_MARGIN + 2 else cpu < STALL_CPU
            stalled = False if fell is False or idle is False else None if fell is None or idle is None else True
        out.append(stalled)
        if stalled is not True:
            best = max(best, load.rps)
    return out


def _knee(levels):
    """True when two or more later levels never scaled past some level; None near the gain."""
    found = False
    for i, cur in enumerate(levels[:-2]):
        ratios = [later.rps / cur.rps for later in levels[i + 1:]] if cur.rps else []
        if ratios and max(ratios) < KNEE_GAIN - RATIO_MARGIN:
            return True
        if ratios and max(ratios) < KNEE_GAIN + RATIO_MARGIN:
            found = None
    return found


def _too_slow(run):
    """A step in which not every worker finished a request measures no throughput: no rules for those runs yet."""
    seconds = run.config.get("ramp_step_seconds") or (60 if run.world.mode == "kubernetes" else 5)
    return any(l.end - l.start > seconds + 1 or l.rps * seconds < 100 for l in run.ramp)


def _main_readings(run):
    """How many CPU readings per node fall inside the main run: (fewest, most) the plugin may keep. An SSH reading that
    began before the run is not the run's (F16). The plugin leaves out every reading that may have, taking a reading
    to begin PLUGIN_SSH_SPAN_S before its timestamp, so one that began just after the start may be kept or not."""
    start, end = run.main[0].start, run.main[-1].end
    inside = [(t, span) for t, span in run.world.readings(end + 60) if start <= t <= end]
    if run.world.mode == "kubernetes":
        # metrics-server gives each reading's window: one that began before the run or reaches into a pause between
        # repeats is never kept (F9, F21, F25)
        gaps = [(a.end, b.start) for a, b in zip(run.main, run.main[1:])]
        kept = [t for t, span in inside if t - span >= start and not any(g0 < t and t - span <= g1 for g0, g1 in gaps)]
        return len(kept), len(kept)
    if run.world.mode != "ssh":
        return len(inside), len(inside)
    return (len([t for t, _ in inside if t - PLUGIN_SSH_SPAN_S > start]),
            len([t for t, span in inside if t - span >= start]))


def _enough_readings(run):
    """Whether the main run has the 3 readings a figure needs (True), none (False), or a number in between or
    unsure (None)."""
    fewest, most = _main_readings(run)
    return False if most == 0 else True if fewest >= 3 else None


def _main_cpu_seen(run, main):
    """The main run's busiest node CPU as far as the plugin can know it: None without a reading of the run's own,
    "unsure" when it may or may not have one."""
    cpu = _busiest(run, main)
    if cpu is None or run.world.mode != "ssh":
        return cpu
    fewest, most = _main_readings(run)
    return None if most == 0 else "unsure" if fewest == 0 else cpu


def _said_anyway(run):
    """What a report that draws no conclusion may or may not still say about the main run: not agreed."""
    out = {}
    if any(l.failed for l in run.main):
        out["MAIN_FAILURES"] = None
    if len(run.main) > 1:
        out["OPEN_LOOP_RATE" if run.config.get("loop_type") == "open" else "REPEATS_SPREAD"] = None
    elif run.config.get("loop_type") == "open":
        out["OPEN_LOOP_RATE"] = None
    return out


def expected(run):
    cfg, server, mode = run.config, run.world.server, run.world.mode
    generator = cfg["load_generator"]
    measured = mode != "none"
    open_loop = cfg.get("loop_type") == "open"
    repeated = generator == "vegeta" and len(run.main) > 1
    main = worst(run.main)
    main_c = None if open_loop else cfg.get("concurrency")
    codes = {code: False for code in CODES}
    numbers = {}
    ramp = run.ramp
    bound = None if abs(server.generator_cpu - GENERATOR_BUSY) < 0.02 else server.generator_cpu > GENERATOR_BUSY
    stalls = _stalls(run)
    stalled = _any(stalls)

    # -- which kind of verdict ----------------------------------------------
    main_cpu = _busiest(run, main)
    seen = _main_cpu_seen(run, main)
    # without a reading of the main run's own the plugin cannot tell a busy node from delays (F16)
    main_delayed = _same(_delayed(main, main_cpu), _delayed(main, None)) if seen == "unsure" else _delayed(main, seen)
    delays = _any([main_delayed,
                   {True: True, None: None, False: False}[
                       True if sum(_delayed(l, _busiest(run, l)) is True for l in ramp) >= 2 else
                       None if sum(_delayed(l, _busiest(run, l)) is not False for l in ramp) >= 2 else False]])
    if server.tail and delays is False and any(l.total < 200 for l in ramp + run.main):
        delays = None   # so few requests that the percentile's definition decides whether a slow one is in the p99
    if server.tail and mode == "kubernetes" and server.metrics_every != K8S_EVERY_S:
        delays = None   # unsettled readings cannot say whether the node was busy
    if unusable(run):
        kind = "unusable"
    elif delays is None or (ramp and _too_slow(run)):
        kind = None
    elif delays:
        kind = "inconclusive"
    else:
        kind = "capacity" if ramp else "single_run"
    # agreed (F24, 2026-12-13): a ramp with fewer than 2 usable levels (more than 99% successful, not stalled) gives no
    # peak, unless the load generator or a stalled level is what stopped it (their own findings say so)
    usable = [l for l, st in zip(ramp, stalls) if st is not True and share_failed(l) <= FAILED_SHARE]
    if kind == "capacity" and len(usable) < 2:
        near = any(abs(share_failed(l) - FAILED_SHARE) < 0.002 for l in ramp)
        kind = None if bound is None or stalled is None or near else kind if bound or stalled else "single_run"

    # -- the main run, whatever the kind --------------------------------------
    # every request of the detailed run failing without the run being unusable (an open loop): not agreed (F23)
    codes["RESULTS_UNUSABLE"] = True if unusable(run) else None if main.total and main.failed == main.total else False
    if generator == "ab":
        codes["MAIN_FAILURES"] = main.failed > 0
        codes["AB_GENERATOR_BOUND"] = bound
    else:
        codes["MAIN_GENERATOR_BOUND"] = bound
    if repeated:
        codes["OPEN_LOOP_RATE" if open_loop else "REPEATS_SPREAD"] = True
    elif open_loop:
        codes["OPEN_LOOP_RATE"] = kind == "capacity" if kind else None   # a single run says it in its first line
    codes["CONNECTION_DELAYS"] = delays

    # -- the ramp ---------------------------------------------------------------
    if ramp:
        codes["RAMP_STOPPED"] = True
        codes["RAMP_STEP_FAILED"] = any(l.failed for l in ramp)
        codes["GENERATOR_NEAR_SATURATION"] = bound
        codes["QUEUE_FULL"] = (generator != "ab" and server.error == 503 and "queue is full" in server.error_body
                               and any(l.failed for l in ramp))
        if mode == "kubernetes":
            codes["RAMP_CPU_LAG"] = True
            codes["RAMP_NO_CPU"] = False if server.metrics_every == K8S_EVERY_S else None
        codes["CPU_ESTIMATE"] = not measured and delays is False
        if delays is None:
            codes["CPU_ESTIMATE"] = False if measured else None
        # agreed (F12): a ramp that gives no peak says why; it never says to switch the ramp on
        codes["NO_PEAK_SINGLE_RUN"] = False
        codes["SLOWER_THAN_STEP"] = None if _too_slow(run) else False

    # -- the node while the main run ran --------------------------------------
    codes["COLLECTOR_WARNINGS"] = measured and bool(server.collector_errors)
    if measured:
        table = _enough_readings(run)
        codes["NO_UTILIZATION"] = None if table is None else not table
        for code in ("FEW_SAMPLES", "START_READINGS_LEFT_OUT", "READINGS_IN_WINDOW",
                     "PAUSES_LEFT_OUT"):
            codes[code] = False if table is False else None
        if mode == "ssh":
            codes["START_READINGS_LEFT_OUT"] = codes["READINGS_IN_WINDOW"] = False
        else:
            codes["CPU_SCALE"] = table
        if not repeated and mode == "kubernetes":
            codes["PAUSES_LEFT_OUT"] = False
        if codes["NO_UTILIZATION"] is not False:
            need = NEEDED_S[mode]
            run_s = run.main[-1].end - run.main[0].start
            if run_s >= need:   # the advice asks for twice a run already that long (F13)
                need = 2 * math.ceil(run_s)
            busy = main.rps * need / NEW_CONNECTIONS if main.rps else 0
            at_risk = generator == "python" and not cfg.get("keep_alive") and _above(busy, 1, 0.05)
            codes["PORT_EXHAUSTION_RISK"] = at_risk if codes["NO_UTILIZATION"] else False if at_risk is False else None

    # -- the latency target ---------------------------------------------------
    target = cfg.get("latency_target_ms")
    key = str(cfg.get("latency_target_percentile") or "p95")

    def within(load):
        value = getattr(load, key)
        return None if value is None or abs(value - target) <= max(1.5, 0.05 * target) else value <= target

    if target and kind == "single_run":
        met = within(main)
        codes["TARGET_MET"], codes["TARGET_EXCEEDED"] = met, None if met is None else not met
        codes["TARGET_NOT_MEASURED"] = getattr(main, key) is None
        if codes["TARGET_NOT_MEASURED"]:
            codes["TARGET_MET"] = codes["TARGET_EXCEEDED"] = False

    if kind is None:
        undefined = ("PEAK", "RECOMMENDED", "FAILED_PEAK", "SAFE_CEILING", "FLATTENED", "NO_SLOWDOWN",
                     "NO_PEAK_SINGLE_RUN", "STALLED_STEPS", "GENERATOR_LIMITED", "IDLE_LATENCY", "ERRATIC_PAST_PEAK",
                     "RAMP_MISSED_PEAK", "MAIN_ABOVE_SAFE", "OPEN_LOOP_ABOVE_PEAK", "OPEN_LOOP_BELOW_PEAK_FAILURES",
                     "NODE_SATURATED", "CPU_SINGLE_RUN", "OVERLOADED", "SINGLE_RUN", "MAIN_HEADROOM") + NODE_CPU
        codes.update({code: None for code in undefined})
        if ramp and _too_slow(run):
            codes.update({code: None for code in ("CPU_ESTIMATE", "TARGET_MET", "TARGET_EXCEEDED")})
        codes.update(_said_anyway(run))
        for code in ("TARGET_ALL", "TARGET_BEST_LEVEL", "TARGET_NONE") if ramp else ("TARGET_MET", "TARGET_EXCEEDED"):
            codes[code] = None if target else False
        return Expected(kind, numbers, codes, unusable(run))

    if kind == "single_run":
        codes["SINGLE_RUN"] = True   # its first line; report_rules checks its variant (phase 7, Q8)
        codes["NO_PEAK_SINGLE_RUN"] = not ramp
        codes["SLOWER_THAN_STEP"] = bool(ramp)   # the ramp ran but gave no peak: it says why (F12, F24)
        codes["MAIN_FAILURES"] = main.failed > 0 and not repeated and (generator == "ab" or not open_loop or main.failed > 0)
        if measured:
            enough = _enough_readings(run)
            if repeated:
                enough = None   # the pauses take readings away
            hot = _above(main_cpu, SATURATED_CPU, CPU_MARGIN / 2)
            codes["NODE_SATURATED"] = False if enough is False or hot is False else \
                None if enough is None or hot is None else True
            # agreed (phase 7, Q3): with several nodes, the busiest one's CPU
            codes["CPU_SINGLE_RUN"] = False if enough is False or hot is True else \
                None if enough is None or hot is None else True

    if kind == "inconclusive":
        codes.update(_said_anyway(run))
    elif kind == "capacity":
        _capacity(run, codes, numbers, bound, stalls, stalled, main, main_c, within if target else None)
    elif kind == "unusable":
        # agreed (F1): no capacity or CPU conclusion, nothing about the main run against the ramp, no advice to run the
        # ramp; only the "results not usable" box with the failures, and what the sections show about the main run
        codes.update({code: False for code in CAPACITY + NODE_CPU + AFTER_F1 + ("CONNECTION_DELAYS", "GENERATOR_LIMITED")})
        codes.update(_said_anyway(run))
    return Expected(kind, numbers, codes, unusable(run))


def _capacity(run, codes, numbers, bound, stalls, stalled, main, main_c, within):
    """What a ramp supports: peak, recommendation, safe ceiling, the node's CPU and the main run against them."""
    cfg, server, mode, ramp = run.config, run.world.server, run.world.mode, run.ramp
    measured, open_loop = mode != "none", cfg.get("loop_type") == "open"
    levels = [l for l, s in zip(ramp, stalls) if s is not True]
    clean = [l for l in levels if not l.failed] or levels
    peak = max(clean, key=lambda l: l.rps)
    rec = next(l for l in clean if l.rps >= RECOMMENDED * peak.rps)
    rec_known = not any(abs(l.rps / peak.rps - RECOMMENDED) < RATIO_MARGIN for l in clean)
    # two levels within a hair of each other: either may be measured as the peak
    peak_known = not any(l is not peak and l.rps / peak.rps > 0.98 for l in clean)
    past = [l for l in levels if l.concurrency > peak.concurrency]
    degraded = next((l for l in past if l.rps < COLLAPSE * peak.rps), None)
    deg_known = peak_known and not any(abs(l.rps / peak.rps - COLLAPSE) < RATIO_MARGIN for l in past)
    safe = [l for l in clean if degraded and l.concurrency < degraded.concurrency]

    codes["GENERATOR_LIMITED"] = bound
    codes["STALLED_STEPS"] = False if bound else stalled
    codes["IDLE_LATENCY"] = levels[0].concurrency == 1 and levels[0].rps > 0
    conclusive = False if bound or stalled else None if bound is None or stalled is None else True
    if conclusive is not True:
        codes.update({code: conclusive for code in CAPACITY + NODE_CPU})
    else:
        codes["PEAK"] = codes["RECOMMENDED"] = True
        if peak_known:
            numbers["peak"] = peak
        if rec_known and peak_known:
            numbers["recommended"] = rec
        higher = [l for l in levels if l.failed and l.rps > 0.98 * peak.rps]   # as fast: either may measure higher
        codes["FAILED_PEAK"] = any(l.rps > peak.rps * 1.02 for l in higher) or (None if higher else False)
        codes["SAFE_CEILING"] = bool(degraded) if deg_known else None
        if deg_known and degraded:
            numbers["degraded_at"] = degraded
            numbers["safe_ceiling"] = safe[-1] if safe else None
        _capacity_node(run, codes, peak, rec, degraded, deg_known, rec_known and peak_known, levels)

    # the latency target, over the levels that did not stall
    if within:
        met = [False if l.failed else within(l) for l in levels]
        if any(s is None for s in stalls):
            status = dict(TARGET_NONE=None, TARGET_ALL=None, TARGET_BEST_LEVEL=None)
        elif all(m is False for m in met):   # a level with failed requests did not meet the target
            status = dict(TARGET_NONE=True)
        elif all(m is True for m in met):
            status = dict(TARGET_ALL=True)
        elif any(m is True for m in met) and any(m is False for m in met):
            status = dict(TARGET_BEST_LEVEL=True)
        else:
            status = dict(TARGET_NONE=None, TARGET_ALL=None, TARGET_BEST_LEVEL=None)
        codes.update(status)

    failed = sum(l.failed for l in run.main)
    if run.config["load_generator"] != "ab" and not (cfg["load_generator"] == "vegeta" and len(run.main) > 1):
        codes["MAIN_FAILURES"] = None   # no agreed place yet for a closed-loop main run's failures beside a ramp
    erratic = [l for l in past if l.rps < COLLAPSE * peak.rps]
    codes["ERRATIC_PAST_PEAK"] = None if erratic else False

    # the main run against the ramp
    if open_loop:
        rate = float(cfg["target_rate"])
        above = _above(rate / peak.rps, 1.0, 0.02) if conclusive is True else None
        codes["OPEN_LOOP_ABOVE_PEAK"] = above
        codes["OPEN_LOOP_BELOW_PEAK_FAILURES"] = False if above or not failed else None if above is None else True
        # agreed: the summary's bottom line, for an open-loop rate below the peak that no request failed at
        if conclusive is True:
            codes["MAIN_HEADROOM"] = False if above or failed else None if above is None else True
    elif conclusive is True and main_c > peak.concurrency and abs(main.rps / peak.rps - MISSED_PEAK) >= RATIO_MARGIN:
        missed = main.rps > MISSED_PEAK * peak.rps
        codes["RAMP_MISSED_PEAK"] = missed
        codes["MAIN_ABOVE_SAFE"] = False if missed or not degraded else \
            None if not (deg_known and safe) else main_c > safe[-1].concurrency
    else:
        codes["MAIN_ABOVE_SAFE"] = False if not degraded and deg_known else None
        codes["RAMP_MISSED_PEAK"] = False if main_c <= peak.concurrency and peak_known else None
    if not open_loop and conclusive is True:
        # agreed: the summary's bottom line, for a closed-loop main run no request failed at and the ramp did not miss
        # the peak for: at or below the peak's concurrency, or past the safe ceiling (which it then says)
        codes["MAIN_HEADROOM"] = False if failed or codes.get("RAMP_MISSED_PEAK") \
            else True if (main_c <= peak.concurrency and peak_known) or codes.get("MAIN_ABOVE_SAFE") else None

    # agreed (F7, F11): "overloaded", beside a main run past the peak or the safe ceiling, needs failed requests or the
    # busiest node's measured CPU at 90% or more; never beside "the node was not the limit"
    past = codes["OPEN_LOOP_ABOVE_PEAK" if open_loop else "MAIN_ABOVE_SAFE"]
    enough = _enough_readings(run) if measured else False
    hot = False if not enough and enough is not None else None if enough is None else \
        _above(_busiest(run, main), SATURATED_CPU, CPU_MARGIN)
    grounds = True if main.failed else hot
    codes["OVERLOADED"] = False if past is False or grounds is False else \
        None if past is None or grounds is None else True
    if codes.get("NODE_NOT_LIMIT") and codes["OVERLOADED"] is not False:
        codes["OVERLOADED"] = False
    elif codes.get("NODE_NOT_LIMIT") is None and codes["OVERLOADED"]:
        codes["OVERLOADED"] = None


def _capacity_node(run, codes, peak, rec, degraded, deg_known, rec_known, levels):
    """The node CPU conclusions, judged on the busiest node."""
    server, mode, ramp = run.world.server, run.world.mode, run.ramp
    knee = _knee(levels)
    measured = mode != "none"
    margin = CPU_MARGIN
    # a slow metrics-server leaves readings unsettled
    settled = mode != "kubernetes" or server.metrics_every == K8S_EVERY_S
    peak_cpu = _busiest(run, peak)
    if deg_known and not degraded:
        at_limit = _node_above(run, peak, AT_LIMIT_CPU, 2.0) if measured else False
        codes["FLATTENED"] = knee
        codes["NODE_AT_CPU_LIMIT"] = False if knee is True else None if knee is None or not settled else at_limit
        codes["NO_SLOWDOWN"] = False if knee is True else None if knee is None or not settled or at_limit is None \
            else not at_limit
    elif not deg_known:
        codes["FLATTENED"] = codes["NODE_AT_CPU_LIMIT"] = codes["NO_SLOWDOWN"] = None
    if not measured:
        return
    # the main run's own CPU, beside the ramp's: shown when it has the readings a figure needs (the pauses between
    # repeats take some away, so a repeated run may or may not have them)
    enough = _enough_readings(run)
    codes["MAIN_CPU"] = None if enough and run.config["load_generator"] == "vegeta" and len(run.main) > 1 else enough
    if rec_known:
        headroom = _node_above(run, rec, HEADROOM_CPU, margin)
        # a slow metrics-server may leave a step with unsettled readings, or none
        codes["LOW_HEADROOM"] = headroom if settled else None
        codes["CPU_AT_RECOMMENDED"] = True if settled else None
        codes["CPU_UNSETTLED"] = False if settled else None
    else:
        codes["LOW_HEADROOM"] = codes["CPU_AT_RECOMMENDED"] = codes["CPU_UNSETTLED"] = None
    low = _node_above(run, peak, NOT_LIMIT_CPU, margin)
    codes["NODE_NOT_LIMIT"] = None if low is None or not settled else not low
    if mode == "kubernetes" and server.cpu_limit:
        codes["POD_AT_CPU_LIMIT"] = _any(_above(_busiest(run, l), LIMIT_CPU, 3.0) for l in ramp)
        if not settled and codes["POD_AT_CPU_LIMIT"]:
            codes["POD_AT_CPU_LIMIT"] = None
        if codes["POD_AT_CPU_LIMIT"] is not False and codes["NODE_NOT_LIMIT"]:
            # agreed: the report never says both (a step with failures may be the one at the limit)
            codes["NODE_NOT_LIMIT"] = False if codes["POD_AT_CPU_LIMIT"] else None
    if mode == "ssh" and degraded:
        # whole-host CPU per request at the collapse against at the peak (SSH only: the cores are the host's)
        hot = _node_above(run, degraded, HEADROOM_CPU, margin)
        ratio = (_busiest(run, degraded) / degraded.rps) / (peak_cpu / peak.rps) if degraded.rps and peak.rps else 0
        over = _above(ratio, 2.0, 0.4)
        codes["CPU_HIGH_DURING_COLLAPSE"] = False if hot is False or over is False else \
            None if hot is None or over is None or not deg_known else True
    elif not deg_known and mode == "ssh":
        codes["CPU_HIGH_DURING_COLLAPSE"] = None
