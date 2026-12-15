"""HTML building blocks for the benchmark report (kept free of any DSS dependency so they can be unit-tested).

The report answers one question first: what can this API node handle (concurrency, requests/s, latency)?
"""
import base64
import io
import re
from html import escape

import benchmark_verdict as bv
from benchmark_verdict import (EPHEMERAL_PORTS, GEN_USABLE_FRACTION, K8S_STEP_FOR_MORE_READINGS_S,  # noqa: F401
                               NEW_CONN_BUDGET, UTIL_MIN_RUN_S, estimate_rps, requests_for_run)

# Okabe-Ito colour-blind-safe palette
BLUE, GREEN, ORANGE, VERMILLION, GREY = "#0072B2", "#009E73", "#E69F00", "#D55E00", "#6b7280"


def _ms(v):
    return "n/a" if v is None else ("%.0f ms" % v if v >= 100 else "%.1f ms" % v)


def _rps(v):
    """Requests/s as printed: whole numbers, and two significant digits below 1 (not "0" for 0.4: F12)."""
    return "n/a" if v is None else "%.2g" % v if 0 < v < 1 else "%.0f" % v


def _whole_ms(step):
    """True when p50/p95/p99 are all whole milliseconds: Apache Bench only reports whole ms, so showing '10.0 ms'
    would claim a precision the tool does not have."""
    vals = [step.get(k) for k in ("p50", "p95", "p99") if step.get(k) is not None]
    return bool(vals) and all(float(v).is_integer() for v in vals)


def _pms(step, key):
    v = step.get(key)
    return "%.0f ms" % v if v is not None and _whole_ms(step) else _ms(v)


def _pct_text(fraction):
    """0.9 -> '90%' (so the wording follows the constants that drive the logic)."""
    return "%d%%" % round(100 * fraction)


def _failed_pct(failed, total):
    """A failure share as printed, without the % sign: one decimal, but never 0.0 for a failure nor 100.0 for a run
    in which some request succeeded (F6): 1 in 100,000 is 0.001."""
    pct = 100.0 * failed / total if total else 0.0
    if failed and pct < 0.05:
        return "%.1g" % pct if pct >= 0.0001 else "<0.0001"
    if failed < total and pct >= 99.95:
        return "99.9"
    return "%.1f" % pct


def _kinds(errs):
    """The error kinds in brackets after a count of failures, or nothing."""
    if not errs:
        return ""
    return _m("TEXT.error_kinds", kinds=_kind_list(errs))


KINDS_NAMED = 4   # a summary line names this many kinds of error, the most frequent, and counts the rest (F28)


def _kind_list(errs):
    """{'HTTP 500': 3, 'timeout': 1} -> 'HTTP 500 x3, timeout x1', most frequent first; past KINDS_NAMED kinds, the
    rest as '2 other kinds x5'."""
    ranked = sorted(errs.items(), key=lambda kv: -kv[1])
    named = ranked if len(ranked) <= KINDS_NAMED + 1 else ranked[:KINDS_NAMED]
    text = _Data(", ".join("%s x%s" % kv for kv in named))
    if len(named) == len(ranked):
        return text
    rest = ranked[len(named):]
    return _m("TEXT.other_kinds", named=text, n=len(rest), count=sum(v for _, v in rest))


def _concurrent(n, trim=True):
    """"1 concurrent request", "8 concurrent requests", "11 concurrent requests": the singular for 1 alone (F20; it was
    used after any number ending in 1). n: a number or a list of them as text. trim: kept for callers, no effect."""
    return _m("TEXT.concurrent_request" if str(n).strip() == "1" else "TEXT.concurrent_requests", n=n)


_concurrent_exact = _concurrent


# ---------------------------------------------------------------------------
# Wording: the catalogue and its renderers
# ---------------------------------------------------------------------------

# One template per finding, with named {fields}: no conditions and no HTML (**bold** and `code` are marked). A key is a
# finding code, or CODE.part where the code has more than one sentence or variant; TEXT.* makes no claim of its own.
MESSAGES = {
    "CONNECTION_DELAYS": "**These results are not conclusive.** A share of the requests lost seconds before they were "
                         "served ({main}{cpu}), so the throughput and response times below describe those delays, not what "
                         "the node can handle. No peak, recommended concurrency, safe ceiling or utilization estimate is "
                         "given.",
    "CONNECTION_DELAYS.main": "main run: {stats}",
    "CONNECTION_DELAYS.ramp_only": "ramp steps only",
    "CONNECTION_DELAYS.node_cpu": "; node CPU only {cpu}%",
    "CONNECTION_DELAYS.again": "**Run the test again**, {how}, and compare the two reports. If the delays remain, the cause "
                               "is outside this plugin's measurements (connection setup, the network path, or a limit in "
                               "the service).",
    "CONNECTION_DELAYS.how.keep_alive_off": "ideally with **Reuse connections (keep-alive)** ticked or from a host closer "
                                            "to the node",
    "CONNECTION_DELAYS.how.keep_alive_already_on": "from a host closer to the node (Reuse connections was already on)",
    "CONNECTION_DELAYS.steps": "Ramp steps affected: {at} (marked in the ramp table).",
    "CONNECTION_DELAYS.still_valid": "Still valid: the measured node CPU and memory (they show what the node did), and the "
                                     "median response time of requests that were not delayed.",
    "CONNECTION_DELAYS.foot": "The figures below are kept as evidence of what happened. Do not use them for capacity "
                              "decisions.",
    "CONNECTION_DELAYS.log": "RESULTS NOT CONCLUSIVE: requests lost seconds before being served (main run: {main}; ramp "
                             "steps affected: {steps}). No capacity figures are given. Run the test again, ideally with "
                             "Reuse connections or from a host closer to the node.",
    "RETRANSMITS": "The load generator host retransmitted {retrans} of {sent} TCP segments ({pct}%) during the run.",
    "QUEUE_FULL": "**The API node's own request queue filled up** (HTTP 503 \"Request queue is full\") at {at}. "
                  "That limit belongs to the service, not to the network, so it is real. The "
                  "concurrency at which it was reached may be affected by the delays, so repeat the test before relying "
                  "on the level.",
    "OPEN_LOOP_RATE.head": "**Open-loop test at {rate} requests/s:** ",
    "OPEN_LOOP_RATE.ok": "no failures in this run; p95 {p95}, p99 {p99}. This is one run: stalls on a node can be "
                         "intermittent, so repeat the run to confirm the rate is sustainable.",
    "OPEN_LOOP_RATE.rejected": "**{pct}% of requests failed**{kinds}, and the node served about {served} requests/s. p95 "
                               "{p95}, p99 {p99}. The node could not sustain this rate without rejecting requests{end}",
    "OPEN_LOOP_RATE.all_rejected": "**every request failed**{kinds}, so the node served none at this rate and no response "
                                   "time was measured. The node could not sustain this rate without rejecting "
                                   "requests{end}",
    "OPEN_LOOP_RATE.end.rejected": ".",
    "OPEN_LOOP_RATE.end.rejected_below_closed_loop_peak": ", although it is below the closed-loop peak. Plan real traffic "
                                                          "below this rate.",
    "TEXT.error_kinds": " ({kinds})",
    "TEXT.other_kinds": "{named}, {n} other kinds x{count}",
    "OPEN_LOOP_RATE.repeat_head": "**Open-loop test at {rate} requests/s, {n} runs of {run_s} s:** ",
    "OPEN_LOOP_RATE.repeats_ok": "all {n} runs had no failures. Worst p95 {p95}, worst p99 {p99}. This rate looks "
                                 "sustainable.",
    "OPEN_LOOP_RATE.repeats_rejected": "{who}{kinds}, with {spread} of requests failing{served}. Worst p99 {p99}. "
                                       "{verdict}; plan real traffic below it.",
    "OPEN_LOOP_RATE.repeats_served": ", and the node served about {served} requests/s",
    "OPEN_LOOP_RATE.who.all": "**every run rejected requests**",
    "OPEN_LOOP_RATE.who.some": "**{bad} of {n} runs rejected requests**",
    "OPEN_LOOP_RATE.verdict.all": "This rate is not sustainable",
    "OPEN_LOOP_RATE.verdict.some": "This rate is not reliably sustainable",
    "REPEATS_SPREAD.head": "**Main run at {at}, {n} runs of {run_s} s:** ",
    "REPEATS_SPREAD": "throughput {low} to {high} requests/s, worst p95 {p95}.",
    "REPEATS_SPREAD.ok": " No failures in any run.",
    "REPEATS_SPREAD.failures": " **{bad} of {n} runs had failed requests**{kinds} ({spread} of requests).",
    "TEXT.range": "{low} to {high}",
    "TEXT.concurrent_request": "{n} concurrent request",
    "TEXT.concurrent_requests": "{n} concurrent requests",
    "GENERATOR_LIMITED": "**This result is limited by the load generator, not the node.** With {at} the node answered at "
                         "least {rps} requests/s (response {pcts}) while the generator was close to saturation, so the "
                         "node's true capacity is higher. Run the test from a stronger machine, or use vegeta.",
    "STALLED_STEPS": "**Some ramp steps stalled, so no peak, recommendation or safe ceiling is given.** At {levels}, "
                     "throughput collapsed ({rates}) while the node's CPU was only {cpus}, so the node was not busy: the "
                     "requests were not reaching it (connection setup, the network or the load generator) or the service "
                     "has a limit that is not CPU. This is not node overload. Repeat the ramp, or run it again with Reuse "
                     "connections, before trusting this ramp.",
    "STALLED_STEPS.highest": "**Highest throughput in the usable steps: about {rps} requests/s** with {at} (typical "
                             "response {pcts}). That is not the node's peak: the ramp did not reach it.",
    "STALLED_STEPS.cpu": " Node CPU there: about {avg}% on average, peak {peak}%.",
    "PEAK": "**Peak throughput: about {rps} requests/s**, reached with {at} (typical response {pcts}).",
    "FAILED_PEAK": "**The highest throughput had failed requests.** {rps} requests/s at {at} had {failed} failed requests, "
                   "so that level is not used for the peak or the recommendation (see the failed column).",
    "RECOMMENDED.below_peak": "**Recommended concurrency: {c}.** It is the lowest level that reaches {share} of the peak "
                              "throughput ({rps} requests/s there, response {pcts}); going higher adds latency for little "
                              "gain.",
    "RECOMMENDED": "**Recommended concurrency: {c}.** It is the lowest level that reaches {share} of the peak throughput; "
                   "{tail}.",
    "RECOMMENDED.degraded": "throughput fell at higher concurrency, see the safe ceiling below",
    "RECOMMENDED.flat": "going higher only adds waiting",
    "RECOMMENDED.highest_tested": "it is the highest level tested, so higher levels were not tried",
    "CPU_UNSETTLED": "**No reliable API node CPU figure for {at}.** The ramp steps are shorter than the time one Kubernetes "
                     "reading averages (about 15 s), so its reading includes lighter load from before the step. Set **Ramp "
                     "step duration** to 60 s to measure it.",
    "CPU_AT_RECOMMENDED": "API node CPU at {at} (measured): about **{avg}%** on average, peak {peak}%.",
    "LOW_HEADROOM": "**Little CPU headroom at the recommended level.** The node is already using most of its CPU there, so "
                    "more capacity needs more CPU cores or a faster CPU, not more concurrency.",
    "LOW_HEADROOM.busy_at_one": "**Little CPU headroom at the recommended level, but the node's CPU does not follow the "
                                "load.** It already used about {at_one}% of its CPU at 1 concurrent request, while "
                                "throughput still grew {grew} times with more concurrency. Threads that keep spinning "
                                "while they wait for work (common with OpenMP or MKL in model libraries) do this, and then "
                                "more cores may not raise capacity: limit those threads (for example `OMP_NUM_THREADS=1` "
                                "in the API node's environment) and measure again.",
    "POD_AT_CPU_LIMIT": "**When pushed to its peak, the pod reaches its CPU limit** (about {avg}% of it at {at} in the "
                        "ramp). Kubernetes enforces a CPU limit by pausing the container's threads for the rest of each 100 ms period once its quota is used "
                        "(throttling), which adds delays of up to about 100 ms to some requests: expect a group of slow "
                        "requests at p90 and above. For more throughput, raise the pod's CPU limit or add pods; otherwise keep the load below the peak. To confirm, read "
                        "`nr_throttled` and `throttled_usec` in `/sys/fs/cgroup/cpu.stat` inside the pod during the run.",
    "NODE_NOT_LIMIT": "**The node was not the limit.** At the peak ({at}) the node used only about {avg}% of its CPU, so "
                      "the peak reflects something else: connection setup, a load balancer or the network, the load "
                      "generator, or a request queue in the service. It is not the node's CPU capacity.{advice}",
    "NODE_NOT_LIMIT.keep_alive": " With Kubernetes, run again with **Reuse connections** to measure the pod itself.",
    "SAFE_CEILING": "**Safe ceiling (tested): {safe}.** At {c} concurrent, throughput fell to about {rps} requests/s "
                    "({drop}% below the peak) and response time rose to {pcts}. Keep real traffic {keep}.",
    "SAFE_CEILING.at_or_below": "at or below {at}",
    "SAFE_CEILING.below": "below {at}",
    "TEXT.less_than": "less than {n}",
    "CPU_HIGH_DURING_COLLAPSE": "**The node's CPU stayed high while throughput collapsed.** At {at} the CPU averaged "
                                "{avg}%, yet each request cost about {cost} ms of CPU against {peak_cost} ms at {peak_c} "
                                "concurrent. That points to overload overhead on the node, not just requests waiting in "
                                "line.",
    "CPU_HIGH_DURING_COLLAPSE.uneven": "At {at} the node's CPU averaged {avg}% while each request cost about {cost} ms of "
                                       "CPU, against {peak_cost} ms at {peak_c} concurrent. {better}, so "
                                       "this may be a one-off stall during that step rather than steady overload "
                                       "overhead; {longer}. Do not size from results above the peak.",
    "CPU_HIGH_DURING_COLLAPSE.level": "At {at} the node's CPU averaged {avg}% while each request cost about {cost} ms of "
                                      "CPU, against {peak_cost} ms at {peak_c} concurrent. {better}, and a {s} s step is "
                                      "too long for a passing stall to explain, so this is not overhead that grows with "
                                      "load: the node handles that level badly. Repeating the ramp, or testing levels around "
                                      "{c}, would show whether it is steady node behaviour (for example the size of a "
                                      "thread, worker or connection pool). Do not size from results above the peak.",
    "CPU_HIGH_DURING_COLLAPSE.better.step": "A later step did better",
    "CPU_HIGH_DURING_COLLAPSE.better.main": "The main run did better at {at} (about {rps} requests/s{over})",
    "CPU_HIGH_DURING_COLLAPSE.over": " over {s} s",
    "CPU_HIGH_DURING_COLLAPSE.longer": "longer ramp steps than {s} s would tell",
    "CPU_HIGH_DURING_COLLAPSE.longer_plain": "repeating the ramp would tell",
    "FLATTENED": "**Throughput flattened** at about {rps} requests/s: more than {knee} only adds waiting. No collapse was "
                 "seen up to {highest}.",
    "NODE_AT_CPU_LIMIT": "The node's CPU was already at about {avg}% at {at}, so the node is at its CPU limit: more "
                         "concurrency will not raise throughput.{stop}",
    "NO_SLOWDOWN": "No slowdown was seen up to {at}, so the real limit may be higher.{stop}",
    "TEXT.ramp_stop_reason": " The ramp stopped because {reason}.",
    "TEXT.target_label": "p{percentile} response time of {ms}",
    "TARGET_UNAVAILABLE": "Latency target ({label}): not available for this load generator.",
    "TARGET_NONE": "**Latency target ({label}): not met at any tested concurrency**, not even with one request at a time.",
    "TARGET_BEST_LEVEL": "**Latency target ({label}): best tested level is {at}, about {rps} requests/s** (p{percentile} "
                         "{value} there).",
    "TARGET_BEST_LEVEL.exceeded": " The target was exceeded from {at} upward.",
    "TARGET_ALL": " The target was met at every tested level, so latency did not limit the result.",
    "IDLE_LATENCY": "One request on its own typically (median) takes about {ms}.",
    "TEXT.group_ramp": "What the node can do (ramp: {levels})",
    "TEXT.group_main.rate": "Your load (main run: {rate} requests/s, open loop{runs})",
    "TEXT.group_main.concurrency": "Your load (main run: {at}{runs})",
    "TEXT.group_main.plain": "Your load (main run{runs})",
    "TEXT.group_runs": ", {n} runs of {run_s} s",
    "TEXT.group_verdict": "Bottom line",
    "MAIN_CPU": "{who} CPU during the main run (measured): about **{avg}%** on average, peak {peak}%{share}.{tail}",
    "MAIN_CPU.who.node": "API node",
    "MAIN_CPU.who.pod": "API pod",
    "MAIN_CPU.who.busiest_node": "Busiest API node",
    "MAIN_CPU.who.busiest_pod": "Busiest API pod",
    "MAIN_CPU.share": ", with the main run at about {pct}% of the ramp's peak throughput",
    "MAIN_CPU.below_limit": " That is below the pod's CPU limit, so Kubernetes throttling is unlikely at this load.",
    "MAIN_CPU.near_limit": " That is close to the pod's CPU limit: bursts may be throttled, adding delays to some requests.",
    "MAIN_CPU.at_limit": " **The pod is at its CPU limit at this load too**, so Kubernetes throttles it: expect a group "
                         "of slow requests at p90 and above. Raise the pod's CPU limit or add pods.",
    "MAIN_CPU.no_limit": "",
    "MAIN_CPU.full": " **That is all the CPU the {who_short} has**, so at this load more requests only wait in line.",
    "MAIN_CPU.who_short.node": "node",
    "MAIN_CPU.who_short.pod": "pod",
    "MAIN_HEADROOM.fits": "**{rate} requests/s fits, with about {head}% of throughput to spare** before the peak of about "
                          "{peak} requests/s. Plan real traffic up to about {plan} requests/s ({share} of the peak) to "
                          "keep responses fast{more}.",
    "MAIN_HEADROOM.near_peak": "**{rate} requests/s works, but is close to the peak** of about {peak} requests/s (only "
                               "about {head}% to spare). Above about {plan} requests/s ({share} of the peak) responses "
                               "slow down{more}.",
    "MAIN_HEADROOM.closed_fits": "**A load of {at} fits, with about {head}% of throughput to spare**: it gave "
                                 "about {rps} requests/s, against a peak of about {peak} requests/s. Up to {rec} "
                                 "(about {rec_rps} requests/s) keeps responses fast.{more}",
    "MAIN_HEADROOM.closed_full": "**A load of {at} already takes the node to its throughput limit**: about {rps} "
                                 "requests/s, against a peak of about {peak} requests/s. More concurrency only adds "
                                 "waiting: for fast responses, plan on {rec} or fewer.{more}",
    "MAIN_HEADROOM.closed_full.at_rec": "**A load of {at} is the recommended level, the most the node usefully "
                                        "takes**: about {rps} requests/s, against a peak of about {peak} requests/s. "
                                        "More concurrency only adds waiting.{more}",
    "MAIN_HEADROOM.closed_past_safe": "**A load of {at} is past the safe ceiling of {safe}**: the node gave about {rps} "
                                      "requests/s, {share}% of the peak of about {peak} requests/s{slower}. Plan on "
                                      "{plan}; more concurrency only slows the node down.",
    "MAIN_HEADROOM.closed_past_safe.plan": "{safe} or fewer",
    "MAIN_HEADROOM.closed_past_safe.plan_rec": "{rec}, the recommended level{rec_p95}, and stay at or below {safe}",
    "MAIN_HEADROOM.closed_past_safe.rec_p95": " (p95 {p95})",
    "MAIN_HEADROOM.closed_past_safe.slower": ", with p95 {p95} against {safe_p95} at the safe ceiling",
    "MAIN_HEADROOM.load.open": "{rate} requests/s",
    "MAIN_HEADROOM.load.closed": "{at}, about {rps} requests/s",
    "MAIN_HEADROOM.at_cpu_limit": "**The main run ({load}) had no failures, but already used all the CPU the {who} "
                                  "may use**, so there is no headroom for more traffic{below}. {fix}",
    "MAIN_HEADROOM.at_cpu_limit.below": ", although the ramp reached about {peak} requests/s",
    "MAIN_HEADROOM.who.pod": "pod",
    "MAIN_HEADROOM.who.node": "node",
    "MAIN_HEADROOM.fix.pod": "Raise the pod's CPU limit or add pods before planning more than this load.",
    "MAIN_HEADROOM.fix.node": "More traffic needs more CPU cores or a faster CPU.",
    "MAIN_HEADROOM.more.pod": "; beyond that, more throughput needs more CPU: raise the pod's CPU limit or add pods",
    "MAIN_HEADROOM.more.node": "; beyond that, more throughput needs more CPU cores or a faster CPU",
    "MAIN_HEADROOM.more_closed.pod": " More throughput needs more CPU: raise the pod's CPU limit or add pods.",
    "MAIN_HEADROOM.more_closed.node": " More throughput needs more CPU cores or a faster CPU.",
    "MAIN_HEADROOM.more_closed.none": "",
    "MAIN_HEADROOM.more.none": "",
    "IDLE_LATENCY.two_groups": "One request on its own takes about {mean} on average, but its response times fall into "
                               "two groups (median {median}), so no single figure is typical.",
    "MAIN_FAILURES.ab_non_2xx": "**{failed} requests in the main run failed or returned an HTTP error** ({non_2xx} "
                                "non-2xx). Apache Bench does not say which status codes; throughput and latency of that "
                                "run include them.",
    "ERRATIC_PAST_PEAK": "Throughput past the peak was not monotonic (a slow step was followed by a faster one), so do not "
                         "size from results above the peak. If the same dip shows up in repeated runs it is real node "
                         "behaviour (for example connection or queue limits), not noise; testing levels between the peak "
                         "and the dip would locate the knee.",
    "GENERATOR_NEAR_SATURATION": "The load generator itself was close to saturation in some steps, so those results may "
                                 "understate what the node can do.",
    "RAMP_STEP_FAILED": "Some requests failed during the ramp, so it stopped early. See the failed column below.",
    "SINGLE_RUN.single_title": "**Single run, not a capacity test.**",
    "SINGLE_RUN.repeated_title": "**Not a capacity test.**",
    "SINGLE_RUN.open": "{title} This is one measurement at an open-loop rate of {rate} requests/s (the rate we sent). "
                            "The node served about **{served} requests/s** successfully ({pcts}).",
    "SINGLE_RUN.open_dead": "{title} This is one measurement at an open-loop rate of {rate} requests/s (the rate we "
                                 "sent), and **every request {of}failed**, so it gave no throughput or response time.",
    "SINGLE_RUN.of_worst": "of the worst of the {n} runs ",
    "SINGLE_RUN.closed": "{title} This is one measurement at {how}: about **{rps} requests/s** ({pcts}).",
    "TEXT.this_run": "this run",
    "SINGLE_RUN.worst_of": " Figures in this line are from the worst of {n} runs.",
    "SINGLE_RUN.lowest_of": " Throughput is the lowest of the {n} runs, and each response time the highest.",
    "MAIN_FAILURES.single_run": "{failed} of {total} requests failed in this run{pct}.{kinds}{advice}",
    "MAIN_FAILURES.main_run": "**{failed} of {total} requests failed in the main run{pct}.**{kinds} The ramp's figures "
                              "above come from its own steps; see the main run's results below.",
    "MAIN_FAILURES.pct": " ({pct}%)",
    "MAIN_FAILURES.kinds": " Errors: {kinds}.",
    "MAIN_FAILURES.open_loop": " The node could not sustain this rate without rejecting requests.",
    "NODE_SATURATED.one": "**The API node was saturated.**",
    "NODE_SATURATED.busiest": "**The busiest of the {n} {what} ({node}) was saturated.**",
    "NODE_SATURATED.nodes": "API nodes",
    "NODE_SATURATED.pods": "pods",
    "NODE_SATURATED": "{head} Its CPU averaged {avg}% (peak {peak}%) during this run: that is all the CPU it has, "
                      "so at this load more requests only wait in line. That does not mean this rate is the node's maximum: past its peak, throughput "
                      "can drop. Run the concurrency ramp to find the peak.",
    "CPU_SINGLE_RUN": "API node CPU during this run (measured): about **{avg}%** on average, peak {peak}%.",
    "CPU_SINGLE_RUN.busiest": "CPU of the busiest of the {n} {what} ({node}) during this run (measured): about **{avg}%** "
                              "on average, peak {peak}%.",
    "TARGET_NOT_MEASURED": "Latency target ({p} of {ms} ms): {p} was not measured in this run.",
    "TARGET_MET": "Latency target ({p} response time of {ms} ms): **met** in this run ({p} {value}). This says nothing "
                  "about higher concurrency.",
    "TARGET_EXCEEDED": "Latency target ({p} response time of {ms} ms): **exceeded** in this run ({p} {value}). Try a "
                       "lower concurrency.",
    "NO_PEAK_SINGLE_RUN": "Peak throughput, recommended concurrency and the safe ceiling are not available. Tick **Run a "
                          "concurrency ramp** to get them.",
    "SSL_CERTIFICATE_TIP": "**Tip:** these look like SSL certificate errors. If the endpoint uses a self-signed or internal "
                           "certificate, tick **Trust all SSL certificates** and run again.",
    "RESULTS_UNUSABLE.every_request_failed": "**Warning:** every request failed, so the latency and requests/s figures are "
                                             "not meaningful.",
    "RESULTS_UNUSABLE.ramp": "**These results cannot be used for sizing.** No ramp step had at least {share} of its "
                             "requests succeed, so no peak, recommendation or safe ceiling is given.",
    "RESULTS_UNUSABLE.single_run": "**These results cannot be used for sizing.** {failed} of {total} requests failed in "
                                   "this run ({pct}%{kinds}). With more than {max} of requests failing, neither the "
                                   "throughput nor the response times describe the node.",
    "RESULTS_UNUSABLE.kinds": "; {kinds}",
    "RESULTS_UNUSABLE.step": "Ramp at {at}: {failed} of {total} requests failed{kinds}.",
    "RESULTS_UNUSABLE.main": "Main run: {failed} of {total} requests failed{kinds}.",
    "RESULTS_UNUSABLE.fix": "Fix what causes these errors and run the test again.",
    "RESULTS_UNUSABLE.foot": "The figures below are kept as evidence of what happened. Do not use them for capacity "
                             "decisions.",
    "RESULTS_UNUSABLE.reference_only": "**Reference only: not usable for capacity decisions.**",
    "RESULTS_UNUSABLE.log": "RESULTS NOT USABLE: {what} No capacity figures are given. Fix what causes these errors and "
                            "run the test again.",
    "MAIN_GENERATOR_BOUND": "**Warning: generator-bound.** The load generator was close to saturated, so throughput may be "
                            "capped by the generator and latencies include client-side delay. The server's real capacity "
                            "is likely higher than measured. Lower the rate/concurrency, run from a less loaded host, or "
                            "use vegeta.",
    "MAIN_FAILURES.ab_section": "**Warning:** {failed} requests failed or returned an HTTP error ({non_2xx} non-2xx "
                                "responses, which ab does not count under \"Failed requests\"). Throughput and latency "
                                "include them. Apache Bench does not say which status codes; the Python load generator "
                                "reports them and shows the first error response.",
    "AB_NO_KEEPALIVE": "**Warning: connections were not reused.** Keep-alive was on (ab -k), but ab reported {reused} "
                       "keep-alive requests out of {total}, so {share} requests opened a new connection. ab speaks "
                       "HTTP/1.0, which a server can only keep open when its response has a Content-Length; a chunked or "
                       "streamed response is closed after each request. Results include connection setup. Use the Python "
                       "load generator, which speaks HTTP/1.1, to measure with reused connections.",
    "AB_NO_KEEPALIVE.all": "all",
    "AB_NO_KEEPALIVE.most": "most",
    "AB_GENERATOR_BOUND": "**Warning: generator-bound.** Apache Bench used {cpu}% of one core (it is single-threaded), so "
                          "throughput may be capped by ab and latencies include client-side delay. The server's real "
                          "capacity is likely higher than measured. Lower the concurrency, run from a less loaded host, "
                          "or use vegeta, which uses all cores.",
    "FEW_SAMPLES": "Some rows rest on fewer than 3 samples, so average and peak are not meaningful (a Kubernetes sample "
                   "appears only about every 15 s). Use a longer run.",
    "CPU_SCALE.limit": "CPU is a share of the pod's CPU limit (or request): 100% = {cores} {unit}.",
    "CPU_SCALE.limit_per_pod": "CPU is a share of each pod's own CPU limit (or request): 100% = {cores} {unit}, the "
                               "limit of one pod ({pods} pods, {total} cores in all).",
    "CPU_SCALE.limit_differs": "CPU is a share of each pod's own CPU limit (or request), which differs between pods "
                               "({cores} cores): 100% is the limit of the pod in that row.",
    "CPU_SCALE.no_limit": "The measured pods have no CPU limit or request, so CPU is cores used x 100 (100% = one core), "
                          "not a share of a limit.",
    "START_READINGS_LEFT_OUT": "Average and peak leave out {left} of the run: each reading averages usage over "
                               "metrics-server's window (about 15 s), so one near the start also covers {covers}.",
    "START_READINGS_LEFT_OUT.one": "the first reading",
    "START_READINGS_LEFT_OUT.many": "the first {n} readings",
    "START_READINGS_LEFT_OUT.ramp": "the end of the ramp",
    "START_READINGS_LEFT_OUT.idle": "idle time before the load",
    "READINGS_IN_WINDOW": "Each reading averages pod usage over metrics-server's window before it (usually about 15 s); the "
                          "window of every reading used here began after the main run began.",
    "PAUSES_LEFT_OUT": "Average, peak and Samples leave out {what}.",
    "PAUSES_LEFT_OUT.first_second": "the first second of the run (its reading mostly shows the time before it)",
    "PAUSES_LEFT_OUT.between_repeats": "the idle pauses between the repeated runs",
    "PAUSES_LEFT_OUT.both": "{first} and {between}",
    "RAMP_STOPPED": "Ramp stopped at concurrency {c} because {reason}.{stalled}",
    "RAMP_STOPPED.stalled_not_counted": " Steps marked stalled were not counted towards the knee.",
    "GENERATOR_NEAR_SATURATION.ramp": "**Warning:** the load generator was near saturation in some ramp steps (see the load "
                                      "generator CPU column), so those results may reflect the generator, not the node.",
    "NO_UTILIZATION.some_readings": "**Only {readings} CPU/memory reading fell inside this run, which is not enough to show "
                                    "utilization.** The main run lasted {run_s} s, but {refresh}, so {why}.",
    "NO_UTILIZATION.some_left_out": "**Only {readings} CPU/memory reading fell inside this run alone, which is not enough "
                                    "to show utilization.** The main run lasted {run_s} s, but {refresh}. The other "
                                    "{others} taken during it also {verb} time before the run (or a pause between "
                                    "repeats), so {pronoun} not used.",
    "NO_UTILIZATION.why.shorter": "a single reading covers a longer window than the run and mostly reflects {before}",
    "NO_UTILIZATION.why.before.ramp": "the end of the ramp before it",
    "NO_UTILIZATION.why.before.idle": "idle time before the load",
    "NO_UTILIZATION.why.few": "too few readings fell inside the run",
    "NO_UTILIZATION.why.few.ssh": "the first one, which mostly shows the time before the run, is left out, and too few "
                                  "others fell inside the run",
    "NO_UTILIZATION.no_readings": "**No CPU or memory reading was taken during this run, so no utilization is shown.** The "
                                  "main run lasted {run_s} s, but {refresh}. Any figure from this run would be an idle "
                                  "reading from before or after the load.",
    "NO_UTILIZATION.left_out": "**No CPU or memory reading covers this run alone, so no utilization is shown.** The main "
                               "run lasted {run_s} s, but {refresh}. The {readings} taken during it also {verb} time "
                               "before the run (or a pause between repeats), so {pronoun} not used.",
    "NO_UTILIZATION.refresh.kubernetes": "metrics-server refreshes pod usage only about every 15 s, more slowly on some "
                                         "clusters",
    "NO_UTILIZATION.refresh.ssh": "the SSH collector takes a reading only about every second",
    "NO_UTILIZATION.refresh.other": "the collector samples slowly",
    "NO_UTILIZATION.need": " Make the main run last **at least {need} s**",
    "NO_UTILIZATION.run_length": " (**Run length (s)** for vegeta).",
    "NO_UTILIZATION.requests": ". Rough **Requests** for that, from this run's {rps} requests/s at concurrency {c}:",
    "NO_UTILIZATION.this_run": " (this run)",
    "NO_UTILIZATION.generator_limited": " (load generator limit)",
    "NO_UTILIZATION.guide": "A rough guide only. {basis} If this note appears again, add about 50% more requests.",
    "NO_UTILIZATION.basis.ramp": "With the ramp, each level uses the best throughput the ramp measured at or below that "
                                 "concurrency, so levels above the ramp's peak assume it does not grow.",
    "NO_UTILIZATION.basis.p50": "Below this run's concurrency it uses the typical (p50) response time; above it, it assumes "
                                "throughput keeps growing, which stops when the node or the load generator saturates (then "
                                "fewer requests are needed).",
    "PORT_EXHAUSTION_RISK": "**Possible port exhaustion.** At about {rps} requests/s, a {need} s run without connection "
                            "reuse opens about {connections} new connections. If the load generator closes them first, its "
                            "host keeps each port in TIME_WAIT for about 60 s and has roughly {ports} ephemeral ports, so it "
                            "can run out and throughput can collapse. If the server closes first, this does not apply. To "
                            "check, run `ss -s` on the generator host during or just after a run: a `timewait` count close "
                            "to the number of requests sent means the generator holds the ports; a low count means the "
                            "server closes first. Tick **Reuse connections (keep-alive)** to avoid the risk.",
    "RAMP_CPU_LAG": "Each Kubernetes CPU reading averages pod usage over metrics-server's window before it (usually about "
                    "15 s).",
    "RAMP_CPU_LAG.settled": " The figures use only readings whose window lies inside their step.",
    "RAMP_CPU_LAG.lagging": " Figures marked **lagging** have no reading whose window lies inside their step, so they "
                            "include the load before it: do not read them as the CPU at that concurrency. The other figures "
                            "use only readings from within their own step.",
    "RAMP_CPU_LAG.few": " Fewer than {min} readings in the {steps} at concurrency {levels}, so treat {them} as "
                        "approximate{longer}.",
    "RAMP_CPU_LAG.longer": "; a **Ramp step duration** of {s} s gives more",
    "RAMP_STEP_FAILED.ramp": "**Failed requests in the ramp.**",
    "RAMP_STEP_FAILED.step": "{at}: {failed} failed ({detail})",
    "RAMP_STEP_FAILED.no_reason": "reason not available",
    "RAMP_STEP_FAILED.sample": "First error response: `{error}: {body}`",
    "QUEUE_FULL.ramp": "**The API node rejected requests because its request queue was full.** It was receiving more "
                       "concurrent requests than it could queue, so those requests are failures of the service's capacity, "
                       "not of the network. Lower the concurrency, or add replicas or CPU.",
    "RAMP_NO_CPU": "**No CPU reading fell inside the ramp {steps} at concurrency {levels}.** Each step lasted {step_s} s, and "
                   "metrics-server refreshes pod usage only about every 15 s, more slowly on some clusters. Use a longer **Ramp "
                   "step duration**, {suggest_s} s or more, to get a CPU figure for every step. Throughput and latency "
                   "are not affected.",
    "NO_PEAK_SINGLE_RUN.main": "**No peak value in this report.** Requests/s above is the average over {which}, and Max (ms) "
                               "is the slowest single response, not a throughput peak. A peak (and the recommended "
                               "concurrency) needs the concurrency ramp: tick **Run a concurrency ramp** and run again.",
    "NO_PEAK_SINGLE_RUN.one_run": "this single run",
    "SLOWER_THAN_STEP.slow": "**The ramp gave no peak: requests took longer than a ramp step.** At {at} a request took "
                             "about {ms} on average, longer than the {step_s} s each step lasted, so no step measured "
                             "its throughput inside the step. Peak throughput, recommended concurrency and the safe ceiling are not "
                             "available. Run again with a **Ramp step duration** several times the response time.",
    "SLOWER_THAN_STEP.one_step": "**The ramp gave no peak: only one ramp step was usable** (at {at}). A peak needs at "
                                 "least two steps that measured their throughput with nearly every request succeeding, "
                                 "so peak throughput, recommended concurrency and the safe ceiling are not available. "
                                 "See the ramp table.",
    "SLOWER_THAN_STEP.no_throughput": "**The ramp gave no peak:** no ramp step measured a usable throughput, so peak "
                                      "throughput, recommended concurrency and the safe ceiling are not available. See "
                                      "the ramp table.",
    "SLOWER_THAN_STEP.main": "**No peak value in this report.** Requests/s above is the average over {which}, and Max "
                             "(ms) is the slowest single response, not a throughput peak. The ramp ran but gave no peak "
                             "(see the summary at the top).",
    "NO_PEAK_SINGLE_RUN.repeats": "the worst of the {n} repeated runs",
    "RAMP_MISSED_PEAK": "**The ramp did not find the node's peak.** This main run reached {rps} requests/s with {at}, "
                        "{pct}% above the ramp's peak of {peak_rps} requests/s at {peak_c}. Treat the "
                        "Capacity summary's peak, recommendation and safe ceiling with care (see any stalled steps in the "
                        "ramp table) and repeat the ramp.",
    "MAIN_ABOVE_SAFE": "**Note:** this main run used {c} concurrent requests, above the safe ceiling of {safe} found by the "
                       "ramp. {cause}; use the Capacity summary at the top for sizing.",
    "MAIN_ABOVE_SAFE.cpu_measured": "Its numbers describe a node past its safe level",
    "MAIN_ABOVE_SAFE.no_cpu": "Throughput fell above that level, but without node CPU readings the cause cannot be told (CPU "
                              "overload, or a connection or queue limit), so its numbers describe a node past its safe level",
    "OPEN_LOOP_ABOVE_PEAK": "**Note:** this main run sent a fixed {rate} requests/s, above the peak of about {peak_rps} "
                            "requests/s found by the ramp. Use the Capacity summary at the top for sizing.",
    "OVERLOADED": "**The node was overloaded in this main run:** {why}.",
    "OVERLOADED.cpu": "the busiest node's CPU averaged {avg}%",
    "OVERLOADED.failures": "{failed} requests failed",
    "OVERLOADED.both": "{cpu}, and {failures}",
    "TEXT.rate_below_peak": "**Note:** this main run sent a fixed {rate} requests/s, below the peak of about {peak_rps} "
                            "requests/s found by the ramp.",
    "OPEN_LOOP_BELOW_PEAK_FAILURES": " Even so, {failed} requests failed. Errors at a rate well below the peak point to "
                                     "short stalls or queue limits on the node, not a steady overload; look at the error "
                                     "details above.",
    "CPU_ESTIMATE.above_100": "The utilization law (throughput x time per request / cores) gives {pct}% of {cores} cores, "
                              "which is above 100%. That means the time per request includes waiting that is not CPU "
                              "(network, connection setup) or the node has more than {cores} cores, so treat it as an upper "
                              "bound, not a CPU figure; use the per-request CPU below.",
    "CPU_ESTIMATE.at_peak": "At peak throughput the node would be using about **{pct}%** of its {cores} CPU cores "
                            "(utilization law: throughput x time per request / cores).",
    "CPU_ESTIMATE.needs_cores": "Enter 'CPU cores of the API node' in the macro settings to get a CPU estimate.",
    "CPU_ESTIMATE.main_beyond_peak": "The main run used {c} concurrent requests, past the peak, so its own figure (~{pct}%) "
                                     "is not representative; use the one above.",
    "CPU_ESTIMATE.implied": "**If the node is saturated at the peak, each request needs about {ms} ms of CPU** (cores / peak "
                            "throughput).",
    "CPU_ESTIMATE.waiting": " That leaves about {waiting} ms of the {service} ms mean single-request time as waiting.",
    "CPU_ESTIMATE.caveat": "This is inferred from timings from outside the node and assumes no other workload on it.",
    "CONNECTION_DELAYS.reference_only": "**Reference only: not usable for capacity decisions.**",
    "TEXT.row.peak": "peak",
    "TEXT.row.recommended": "recommended",
    "TEXT.row.degraded": "degraded",
    "TEXT.row.failed": "failed requests",
    "TEXT.row.stalled": "stalled (node not busy)",
    "TEXT.row.delayed": "delayed requests",
    "TEXT.row.highest_usable": "highest usable step",
    "TEXT.row.slow": "requests longer than the step, not used",
}   # end of MESSAGES

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_CODE = re.compile(r"`(.+?)`")
# As html.escape, except that '&' stays: how error names have always appeared in the log
_LOG_ESCAPES = str.maketrans({"<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#x27;"})


class _Data(str):
    """A field holding text from the node or the load generator: escaped when rendered."""


class _Msg:
    def __init__(self, key, fields):
        self.key, self.fields = key, fields


def _m(key, **fields):
    """A template of MESSAGES with its fields, ready to render. A field may itself be an _m()."""
    return _Msg(key, fields)


def _render(msg, mark, data):
    fields = {k: _render(v, mark, data) if isinstance(v, _Msg) else data(v) if isinstance(v, _Data) else v
              for k, v in msg.fields.items()}
    return mark(MESSAGES[msg.key]).format(**fields)


def render_html(*msgs):
    """The sentences for the report."""
    def mark(template):
        return _CODE.sub(r"<code>\1</code>", _BOLD.sub(r"<b>\1</b>", template))
    return "".join(_render(m, mark, escape) for m in msgs)


def render_text(*msgs):
    """The same sentences for the macro log, without markup."""
    def mark(template):
        return _CODE.sub(r"\1", _BOLD.sub(r"\1", template))
    return "".join(_render(m, mark, lambda s: s.translate(_LOG_ESCAPES)) for m in msgs)


class Line(tuple):
    """(kind, html) of one summary line, with the finding it says (code; None for descriptive text) and the same
    sentence for the log (plain)."""

    def __new__(cls, kind, code, *msgs):
        self = tuple.__new__(cls, (kind, render_html(*msgs)))
        self.code, self.plain, self.msgs = code, render_text(*msgs), msgs
        return self

    def without_head(self):
        """The same line without its first sentence part (its bold opener), the rest starting with a capital: for a
        line whose opener repeats the title it is shown under."""
        line = Line(self[0], self.code, *self.msgs[1:])
        out = tuple.__new__(Line, (self[0], _LEADING_LOWER.sub(_upper, line[1], count=1)))
        out.code, out.msgs = self.code, line.msgs
        out.plain = line.plain[:1].upper() + line.plain[1:]
        return out


_LEADING_LOWER = re.compile(r"^((?:<[^>]+>)*)([a-z])")


def _upper(match):
    return match.group(1) + match.group(2).upper()


def _attr(code):
    """The attribute naming the finding an element shows (DSS ignores it; tests read it instead of the wording)."""
    return ' data-finding="%s"' % code if code else ""


def _plural(n, one, many):
    return one if n == 1 else many


def _p(code, *msgs, attrs=""):
    """A paragraph that shows one finding."""
    return "<p%s%s>%s</p>" % (_attr(code), attrs, render_html(*msgs))


# A note set off by a grey bar
_NOTE_STYLE = ' style="margin:8px 0;padding:6px 10px;border-left:4px solid %s"' % GREY

_KIND_COLORS = {"ok": GREEN, "warn": VERMILLION, "info": GREY}


def _summary_box(title, lines, foot="", foot_code=None):
    """The boxed list of (kind, text) lines shown at the top of the report."""
    items = "".join('<li style="margin:12px 0 4px 0;list-style:none;font-weight:bold;opacity:.85">%s</li>' % line[1]
                    if line[0] == "heading" else
                    '<li%s style="margin:6px 0;border-left:4px solid %s;padding-left:8px;list-style:none">%s</li>'
                    % (_attr(getattr(line, "code", None)), _KIND_COLORS[line[0]], line[1]) for line in lines)
    foot = ('<p%s style="font-size:90%%;margin:8px 0 2px 0;opacity:.8">%s</p>' % (_attr(foot_code), foot)) if foot else ""
    return ('<div style="border:2px solid %s;border-radius:8px;padding:10px 16px;margin:8px 0">'
            '<h2 style="margin:4px 0 8px 0">%s</h2><ul style="padding-left:0;margin:0">%s</ul>%s</div>'
            % (BLUE, title, items, foot))


def _pcts(step):
    parts = ["%s %s" % (k, _pms(step, k)) for k in ("p50", "p95", "p99") if step.get(k) is not None]
    return ", ".join(parts) if parts else "mean %s" % _ms(step.get("latency_ms"))


# ---------------------------------------------------------------------------
# Capacity summary (top of the report)
# ---------------------------------------------------------------------------

def open_loop_line(ol, peak_rps=None, finding=None):
    """One summary line for an open-loop main run (fixed rate). ol: dict(rate, rps, p95, p99, failed, total, errors).
    finding: its OPEN_LOOP_RATE finding (made from ol when not given)."""
    f = finding or bv.open_loop_finding(ol, peak_rps)
    total, failed = ol.get("total") or 0, ol.get("failed") or 0
    served = _served(ol)
    head = _m("OPEN_LOOP_RATE.head", rate=ol.get("rate"))
    variant = f["data"]["variant"]
    if variant != "ok" and total and failed == total:   # nothing served: say so, not "about 0 requests/s" (F23)
        body = _m("OPEN_LOOP_RATE.all_rejected", kinds=_kinds(ol.get("errors") or {}),
                  end=_m("OPEN_LOOP_RATE.end." + variant))
    elif variant != "ok":
        body = _m("OPEN_LOOP_RATE.rejected", pct=_failed_pct(failed, total), kinds=_kinds(ol.get("errors") or {}),
                  served=_rps(served), p95=_ms(ol.get("p95")), p99=_ms(ol.get("p99")),
                  end=_m("OPEN_LOOP_RATE.end." + variant))
    else:
        body = _m("OPEN_LOOP_RATE.ok", p95=_ms(ol.get("p95")), p99=_ms(ol.get("p99")))
    return Line(f["severity"], f["code"], head, body)


def _served(r):
    """Successful responses per second of a run: its own figure, or (results without one) its throughput times the
    share of requests that succeeded (F29)."""
    if r.get("served_rps") is not None:
        return r["served_rps"]
    total, failed = r.get("total") or 0, r.get("failed") or 0
    return (r.get("rps") or 0) * (total - failed) / total if total else None


def run_stats(r):
    """The few numbers of one main run kept for the repeat summary. r: a load generator result dict."""
    pc = r.get("percentiles_ms") or {}
    return {"rps": r.get("rps"), "served_rps": _served(r), "p50": pc.get(50), "p95": pc.get(95), "p99": pc.get(99), "max": r.get("max_ms"),
            "failed": r.get("failed") or 0, "total": r.get("total") or 0, "errors": r.get("errors") or {}}


def _fail_pct(run):
    return 100.0 * run["failed"] / run["total"] if run.get("total") else 0.0


def repeat_line(rep, finding=None, trim=False):
    """One summary line for a main run repeated several times. rep: dict(runs=[run_stats...], run_s, rate, concurrency).
    Open loop (rate set) answers 'is this rate sustainable?'; closed loop reports the spread. finding: its
    OPEN_LOOP_RATE or REPEATS_SPREAD finding (made from rep when not given). trim: see _concurrent."""
    f = finding or bv.repeat_finding(rep)
    code, variant = f["code"], f["data"]["variant"]
    runs = rep["runs"]
    n = len(runs)
    bad = [r for r in runs if r["failed"]]
    worst_p95 = max((r["p95"] for r in runs if r.get("p95") is not None), default=None)
    worst_p99 = max((r["p99"] for r in runs if r.get("p99") is not None), default=None)
    errs = {}
    for r in bad:
        for k, v in r["errors"].items():
            errs[k] = errs.get(k, 0) + v
    pcts = sorted(bad, key=_fail_pct)
    shown = ["%s%%" % _failed_pct(r["failed"], r["total"]) for r in (pcts[0], pcts[-1])] if pcts else []
    # compare as printed, so two rates that round alike do not read as "1.1% to 1.1%"
    spread = "" if not shown else shown[0] if shown[0] == shown[1] else _m("TEXT.range", low=shown[0], high=shown[1])
    if code == "OPEN_LOOP_RATE":
        head = _m("OPEN_LOOP_RATE.repeat_head", rate=rep["rate"], n=n, run_s=rep.get("run_s"))
        if variant == "repeats_ok":
            return Line(f["severity"], code, head, _m("OPEN_LOOP_RATE.repeats_ok", n=n, p95=_ms(worst_p95),
                                                      p99=_ms(worst_p99)))
        which = "all" if variant == "repeats_all_rejected" else "some"
        return Line(f["severity"], code, head, _m(
            "OPEN_LOOP_RATE.repeats_rejected", who=_m("OPEN_LOOP_RATE.who." + which, bad=len(bad), n=n),
            kinds=_kinds(errs), spread=spread, p99=_ms(worst_p99), verdict=_m("OPEN_LOOP_RATE.verdict." + which),
            served=_served_range(runs)))
    rates = [r["rps"] for r in runs if r.get("rps")]
    head = _m("REPEATS_SPREAD.head", at=_concurrent(rep.get("concurrency"), trim), n=n, run_s=rep.get("run_s"))
    body = _m("REPEATS_SPREAD", low=_rps(min(rates)) if rates else "n/a", high=_rps(max(rates)) if rates else "n/a",
              p95=_ms(worst_p95))
    if variant == "failures":
        end = _m("REPEATS_SPREAD.failures", bad=len(bad), n=n, kinds=_kinds(errs), spread=spread)
    else:
        end = _m("REPEATS_SPREAD.ok")
    return Line(f["severity"], code, head, body, end)


def _served_range(runs):
    """', and the node served about 300 requests/s' (or '280 to 320') for repeated open-loop runs; nothing when every
    request failed (F29)."""
    served = sorted(_served(r) for r in runs if _served(r))
    if not served:
        return ""
    low, high = _rps(served[0]), _rps(served[-1])
    return _m("OPEN_LOOP_RATE.repeats_served", served=low if low == high else _m("TEXT.range", low=low, high=high))


SERVED_HEAD = "Served/s"   # an open-loop run's successful responses per second (F29)


def repeat_table_html(runs, rate=None, concurrency=None):
    """Per-run table for a repeated main run; runs with failures are highlighted.
    The heading names the load model: open loop at a rate, or closed loop at a concurrency. An open loop shows what
    the node served (successful responses per second), not every answer: above the node's capacity most answers
    are quick rejections (F29)."""
    head = ["Run", SERVED_HEAD if rate else "Requests/s", "Failed", "p50", "p95", "p99", "Max"]
    th = "".join("<th>%s</th>" % h for h in head)
    rows = ""
    for i, r in enumerate(runs, 1):
        style = ' style="background:#fde8df;color:#111"' if r["failed"] else ""
        failed = ("%d (%s%%)" % (r["failed"], _failed_pct(r["failed"], r["total"]))) if r["failed"] else "0"
        cells = [str(i), _rps(_served(r) if rate else r.get("rps")), failed, _ms(r.get("p50")), _ms(r.get("p95")), _ms(r.get("p99")),
                 _ms(r.get("max"))]
        rows += "<tr%s>%s</tr>" % (style, "".join('<td style="white-space:nowrap">%s</td>' % c for c in cells))
    mode = ("open-loop run at %s requests/s" % rate if rate else
            "closed-loop run at %s" % render_text(_concurrent(concurrency)) if concurrency else "run")
    return ("<h3>Main %s, one row per repeat</h3><table border='1' cellpadding='4'><tr>%s</tr>%s</table>"
            "<p>The details above show the worst run (most failures, then highest p99).</p>" % (mode, th, rows))


def _delay_text(st):
    return "median %s, p99 %s, mean %s" % (_ms(st.get("p50")), _ms(st.get("p99")), _ms(st.get("latency_ms")))


def _shown(findings, place):
    """{code: data} of the findings shown in one place of the report."""
    return {f["code"]: f["data"] for f in findings if place in f["where"]}


def _summary_findings(findings):
    """The findings shown in the summary box, in order."""
    return [f for f in findings if "summary" in f["where"]]


def _inconclusive_findings(v):
    """v: a verdict from benchmark_verdict.decide(), or (older callers) benchmark_collectors.inconclusive_verdict()."""
    return _summary_findings(v["findings"] if "findings" in v else bv.inconclusive_findings(v))


def inconclusive_summary_html(v, ramp=None):
    """The box that replaces the capacity summary when the run lost seconds on a share of requests. It says the results
    cannot be used and what to do; it does not diagnose. v: see _inconclusive_findings."""
    lines, still_valid = [], False
    # Part of CONNECTION_DELAYS, shown after RETRANSMITS
    valid = Line("info", "CONNECTION_DELAYS", _m("CONNECTION_DELAYS.still_valid"))
    for f in _inconclusive_findings(v):
        d, code, sev = f["data"], f["code"], f["severity"]
        if code == "CONNECTION_DELAYS":
            lines.append(Line(sev, code, _m(
                "CONNECTION_DELAYS",
                main=_m("CONNECTION_DELAYS.main", stats=_delay_text(d["main_stats"])) if d["main"]
                else _m("CONNECTION_DELAYS.ramp_only"),
                cpu=_m("CONNECTION_DELAYS.node_cpu", cpu="%.0f" % d["node_cpu"]) if d["node_cpu"] is not None else "")))
            lines.append(Line(sev, code, _m("CONNECTION_DELAYS.again", how=_m("CONNECTION_DELAYS.how." + d["variant"]))))
            if d["steps"]:
                lines.append(Line("info", code, _m("CONNECTION_DELAYS.steps", at=_concurrent(", ".join(str(c) for c in d["steps"])))))
            still_valid = True
        elif code == "RETRANSMITS":
            lines.append(Line(sev, code, _m(code, retrans="%d" % d["retrans"], sent="%d" % d["sent"],
                                            pct="%.2f" % (100 * d["fraction"]))))
        elif code == "QUEUE_FULL":
            if still_valid:
                lines.append(valid)
                still_valid = False
            lines.append(Line(sev, code, _m(code, at=_concurrent(", ".join(str(c) for c in d["levels"])))))
    if still_valid:
        lines.append(valid)
    return _summary_box("Results not conclusive", lines, render_html(_m("CONNECTION_DELAYS.foot")), "CONNECTION_DELAYS")


def inconclusive_summary_text(v):
    d = next(f["data"] for f in _inconclusive_findings(v) if f["code"] == "CONNECTION_DELAYS")
    return render_text(_m("CONNECTION_DELAYS.log", main=_delay_text(d["main_stats"]) if d["main"] else "not affected",
                          steps=", ".join(str(c) for c in d["steps"]) or "none"))


def _unusable_lines(v):
    """The lines of the box shown instead of the summary when too many requests failed (F1). v: decide()'s verdict."""
    f = next(f for f in _summary_findings(v["findings"]) if f["code"] == "RESULTS_UNUSABLE")
    d, code, lines = f["data"], f["code"], []
    m = d["main"]
    if d["variant"] == "ramp":
        lines.append(Line(f["severity"], code, _m("RESULTS_UNUSABLE.ramp", share=_pct_text(d["success_share"]))))
        for st in d["steps"]:
            lines.append(Line(f["severity"], code, _m("RESULTS_UNUSABLE.step", at=_concurrent_exact(st["concurrency"]),
                                                      failed=st["failed"], total=st["total"],
                                                      kinds=_kinds(st["errors"]))))
        if m["failed"]:
            lines.append(Line(f["severity"], code, _m("RESULTS_UNUSABLE.main", failed=m["failed"], total=m["total"],
                                                      kinds=_kinds(m["errors"]))))
    else:
        lines.append(Line(f["severity"], code, _m(
            "RESULTS_UNUSABLE.single_run", failed=m["failed"], total=m["total"],
            pct=_failed_pct(m["failed"], m["total"]),
            kinds=_m("RESULTS_UNUSABLE.kinds", kinds=_kind_list(m["errors"])) if m["errors"] else "",
            max=_pct_text(d["max_failed_share"]))))
    lines.append(Line("info", code, _m("RESULTS_UNUSABLE.fix")))
    return lines


def unusable_summary_html(v):
    """The box that replaces the capacity summary when too many requests failed to measure anything (F1)."""
    return _summary_box("Results not usable", _unusable_lines(v), render_html(_m("RESULTS_UNUSABLE.foot")),
                        "RESULTS_UNUSABLE")


def unusable_summary_text(v):
    lines = _unusable_lines(v)
    return render_text(_m("RESULTS_UNUSABLE.log", what=" ".join(line.plain for line in lines[:-1])))


def ssl_tip_html(findings):
    """Under the Python or vegeta generator's error counts."""
    if "SSL_CERTIFICATE_TIP" not in _shown(findings, "main"):
        return ""
    return _p("SSL_CERTIFICATE_TIP", _m("SSL_CERTIFICATE_TIP"))


def main_result_warnings_html(findings):
    """Warnings under the Python or vegeta generator's main run."""
    shown = _shown(findings, "main")
    html = ""
    if shown.get("RESULTS_UNUSABLE", {}).get("every_request_failed"):
        html += _p("RESULTS_UNUSABLE", _m("RESULTS_UNUSABLE.every_request_failed"))
    if "MAIN_GENERATOR_BOUND" in shown:
        html += _p("MAIN_GENERATOR_BOUND", _m("MAIN_GENERATOR_BOUND"))
    return html


def ab_warnings_html(findings):
    """Warnings under Apache Bench's output."""
    shown = _shown(findings, "main")
    html = ""
    d = shown.get("MAIN_FAILURES")
    if d:
        html += _p("MAIN_FAILURES", _m("MAIN_FAILURES.ab_section", failed="%d" % d["failed"], non_2xx="%d" % d["non_2xx"]))
    d = shown.get("AB_NO_KEEPALIVE")
    if d:
        html += _p("AB_NO_KEEPALIVE", _m("AB_NO_KEEPALIVE", reused="%d" % d["reused"], total="%d" % d["total"],
                                         share=_m("AB_NO_KEEPALIVE." + d["variant"])))
    d = shown.get("AB_GENERATOR_BOUND")
    if d:
        html += _p("AB_GENERATOR_BOUND", _m("AB_GENERATOR_BOUND", cpu="%.0f" % d["cpu_pct"]))
    return html


def utilization_notes_html(findings):
    """The notes under the utilization table."""
    shown = _shown(findings, "main")
    notes = []   # (code, message)

    def note(code, key=None, **fields):
        notes.append((code, _m(key or code, **fields)))

    if "FEW_SAMPLES" in shown:
        note("FEW_SAMPLES")
    d = shown.get("CPU_SCALE")
    if d:
        if d["variant"] in ("limit", "limit_per_pod"):
            note("CPU_SCALE", "CPU_SCALE." + d["variant"], cores="%g" % d["cores"],
                 unit=_plural(d["cores"], "core", "cores"), pods="%d" % d.get("pods", 1),
                 total="%g" % (d["cores"] * d.get("pods", 1)))
        elif d["variant"] == "limit_differs":
            note("CPU_SCALE", "CPU_SCALE.limit_differs", cores=", ".join("%g" % c for c in d["cores"]))
        else:
            note("CPU_SCALE", "CPU_SCALE.no_limit")
    d = shown.get("START_READINGS_LEFT_OUT")
    if d:
        note("START_READINGS_LEFT_OUT",
             left=_m("START_READINGS_LEFT_OUT.one") if d["skipped"] == 1
             else _m("START_READINGS_LEFT_OUT.many", n="%d" % d["skipped"]),
             covers=_m("START_READINGS_LEFT_OUT.ramp" if d["ramp"] else "START_READINGS_LEFT_OUT.idle"))
    if "READINGS_IN_WINDOW" in shown:
        note("READINGS_IN_WINDOW")
    d = shown.get("PAUSES_LEFT_OUT")
    if d:
        what = (_m("PAUSES_LEFT_OUT.both", first=_m("PAUSES_LEFT_OUT.first_second"),
                   between=_m("PAUSES_LEFT_OUT.between_repeats")) if d["variant"] == "both"
                else _m("PAUSES_LEFT_OUT." + d["variant"]))
        note("PAUSES_LEFT_OUT", what=what)
    return "".join("<p%s><i>%s</i></p>" % (_attr(code), render_html(msg)) for code, msg in notes)


def ramp_stopped_html(findings):
    """Under the ramp table: why the ramp stopped."""
    d = _shown(findings, "ramp").get("RAMP_STOPPED")
    if not d:
        return ""
    return _p("RAMP_STOPPED", _m("RAMP_STOPPED", c="%d" % d["concurrency"], reason=d["reason"],
                                 stalled=_m("RAMP_STOPPED.stalled_not_counted") if d["stalled_not_counted"] else ""))


def ramp_generator_warning_html(findings):
    """Under the ramp table: the load generator was close to saturation in some steps."""
    if "GENERATOR_NEAR_SATURATION" not in _shown(findings, "ramp"):
        return ""
    return _p("GENERATOR_NEAR_SATURATION", _m("GENERATOR_NEAR_SATURATION.ramp"))


def collector_warnings_html(findings):
    """What the node collectors reported, as it came (their text, not a template of MESSAGES)."""
    d = _shown(findings, "warnings").get("COLLECTOR_WARNINGS")
    if not d:
        return ""
    return "<h3>Collector warnings</h3><pre%s>%s</pre>" % (_attr("COLLECTOR_WARNINGS"), "\n".join(d["errors"]))


def section_html(title, body):
    """One labelled block of the report (ramp, main run, node usage over time). Empty body: nothing is drawn."""
    if not body:
        return ""
    return ('<div style="border:1px solid %s;border-radius:8px;padding:4px 16px 8px 16px;margin:16px 0">'
            '<h2 style="margin:8px 0">%s</h2>%s</div>' % (GREY, escape(title), body))


def timeline_title(with_ramp):
    """Heading of the CPU/memory time-series block: it names the ramp only when one ran."""
    return "API node CPU and memory over the whole test (%s)" % ("main run and ramp" if with_ramp else "main run")


def reference_only_open_html(code="CONNECTION_DELAYS"):
    """Opens the greyed block that holds the figures of an inconclusive (or unusable: RESULTS_UNUSABLE) run."""
    return '<div style="opacity:.6">' + _p(code, _m(code + ".reference_only"), attrs=' style="margin:8px 0"')


def _stalled_lines(f):
    """STALLED_STEPS: ramp steps stalled (throughput collapsed while the node was not busy), so there is no peak or
    recommendation, because the steps that would define them say nothing about the node."""
    d, code = f["data"], f["code"]
    peak = d["highest"]
    lines = [Line(f["severity"], code, _m(
        code, levels=", ".join(render_text(_concurrent("%d" % st["concurrency"])) for st in d["stalled"]),
        rates=", ".join("%s requests/s" % _rps(st["rps"]) for st in d["stalled"]),
        cpus=", ".join("%.0f%%" % st["cpu"] for st in d["stalled"])))]
    msgs = [_m("STALLED_STEPS.highest", rps=_rps(peak["rps"]), at=_concurrent("%d" % peak["concurrency"]), pcts=_pcts(peak))]
    if d["cpu"]:
        msgs.append(_m("STALLED_STEPS.cpu", avg="%.0f" % d["cpu"]["avg"], peak="%.0f" % d["cpu"]["peak"]))
    lines.append(Line("info", code, *msgs))
    return lines


def capacity_lines(cap, inf=None, ctx=None, findings=None):
    """List of (kind, text) lines in plain language; kind in ok/warn/info. Shared by the HTML box and the log.
    findings: the verdict's (benchmark_verdict.decide); made from cap, inf and ctx when not given."""
    if findings is None:
        findings = bv.apply_suppresses(bv.capacity_findings(cap, inf, ctx))[0]
    return _capacity_lines(_summary_findings(findings), ctx)


# The capacity summary's parts: what the ramp found about the node, what the main run (the load that was asked for)
# showed, and the bottom line that weighs one against the other. Every other summary finding is the ramp's.
MAIN_SUMMARY_CODES = ("OPEN_LOOP_RATE", "REPEATS_SPREAD", "MAIN_FAILURES", "MAIN_CPU")
VERDICT_SUMMARY_CODES = ("MAIN_HEADROOM",)
# Main-run lines whose bold opener ("Open-loop test at 2000 requests/s, 3 runs of 60 s:") repeats the part's title
HEADED_MAIN_CODES = ("OPEN_LOOP_RATE", "REPEATS_SPREAD")


def summary_group(code):
    """ramp, main or verdict: the part of the capacity summary a finding is shown in."""
    return "main" if code in MAIN_SUMMARY_CODES else "verdict" if code in VERDICT_SUMMARY_CODES else "ramp"


class Heading(Line):
    """A part's title in the capacity summary (kind "heading"; it shows no finding)."""

    def __new__(cls, *msgs):
        return Line.__new__(cls, "heading", None, *msgs)


def _group_title(group, ctx):
    if group == "verdict":
        return _m("TEXT.group_verdict")
    if group == "ramp":
        return _m("TEXT.group_ramp", levels=_concurrent(", ".join(str(c) for c in ctx.get("tested") or [])
                                                           or "?"))
    rep, m = ctx.get("repeat"), ctx.get("main") or {}
    runs = _m("TEXT.group_runs", n=len(rep["runs"]), run_s=rep.get("run_s")) if rep else ""
    rate = m.get("rate") or (ctx.get("open_loop") or {}).get("rate") or (rep or {}).get("rate")
    if rate:
        return _m("TEXT.group_main.rate", rate=rate, runs=runs)
    c = m.get("concurrency") or (rep or {}).get("concurrency")
    if c:
        return _m("TEXT.group_main.concurrency", at=_concurrent(c), runs=runs)
    return _m("TEXT.group_main.plain", runs=runs)


def _capacity_lines(findings, ctx=None):
    """The summary's lines; with findings in more than one part, each part under its title (ramp, main, verdict)."""
    groups = {}
    for f in findings:
        groups.setdefault(summary_group(f["code"]), []).append(f)
    parts = [g for g in ("ramp", "main", "verdict") if g in groups]
    lines = []
    for g in parts:
        if len(parts) > 1:
            lines.append(Heading(_group_title(g, ctx or {})))
        lines += [line.without_head() if len(parts) > 1 and f["code"] in HEADED_MAIN_CODES else line
                  for f in groups[g] for line in _render_capacity(f)]
    return lines


def _ramp_stop_reason(d):
    return _m("TEXT.ramp_stop_reason", reason=d["ramp_stop_text"]) if d["ramp_stop_text"] else ""


def _render_capacity(f):
    """The lines of one finding of the capacity summary."""
    d = f["data"]
    code, sev = f["code"], f["severity"]

    def line(key=code, **fields):
        return [Line(sev, code, _m(key, **fields))]

    def at(level):
        return _concurrent("%d" % level)

    if code == "GENERATOR_LIMITED":
        peak = d["peak"]
        return line(at=at(peak["concurrency"]), rps=_rps(peak["rps"]), pcts=_pcts(peak))
    if code == "STALLED_STEPS":
        return _stalled_lines(f)
    if code == "PEAK":
        peak = d["peak"]
        return line(rps=_rps(peak["rps"]), at=at(peak["concurrency"]), pcts=_pcts(peak))
    if code == "FAILED_PEAK":
        fp = d["level"]
        return line(rps=_rps(fp["rps"]), at=at(fp["concurrency"]), failed="%d" % d["failed"])
    if code == "RECOMMENDED":
        rec = d["recommended"]
        c, share = "%d" % rec["concurrency"], _pct_text(bv.RECOMMEND_FRACTION)
        if d["variant"] == "below_peak":
            return line("RECOMMENDED.below_peak", c=c, share=share, rps=_rps(rec["rps"]), pcts=_pcts(rec))
        return line(c=c, share=share, tail=_m("RECOMMENDED." + d["variant"]))
    if code == "CPU_UNSETTLED":
        return line(at=at(d["concurrency"]))
    if code == "CPU_AT_RECOMMENDED":
        return line(at=at(d["concurrency"]), avg="%.0f" % d["avg"], peak="%.0f" % d["peak"])
    if code == "LOW_HEADROOM":
        if d.get("variant") == "busy_at_one":
            return line("LOW_HEADROOM.busy_at_one", at_one="%.0f" % d["at_one"], grew="%.1f" % d["grew"])
        return line()
    if code == "POD_AT_CPU_LIMIT":
        return line(avg="%.0f" % d["avg"], at=_concurrent(", ".join(str(c) for c in d["levels"])))
    if code == "NODE_NOT_LIMIT":
        return line(at=at(d["concurrency"]), avg="%.0f" % d["avg"],
                    advice=_m("NODE_NOT_LIMIT.keep_alive") if d["advise_keep_alive"] else "")
    if code == "SAFE_CEILING":
        deg, safe = d["degraded"], d["safe"]
        return line(safe=_concurrent(safe if safe else render_text(_m("TEXT.less_than", n="%d" % deg["concurrency"]))),
                    c="%d" % deg["concurrency"], rps=_rps(deg["rps"]), drop="%.0f" % d["drop_pct"], pcts=_pcts(deg),
                    keep=_m("SAFE_CEILING.at_or_below", at=at(safe)) if safe
                    else _m("SAFE_CEILING.below", at=at(deg["concurrency"])))
    if code == "CPU_HIGH_DURING_COLLAPSE" and d.get("variant") == "uneven":
        step = d.get("step_s")
        longer = _m("CPU_HIGH_DURING_COLLAPSE.longer", s="%g" % step) if step else \
            _m("CPU_HIGH_DURING_COLLAPSE.longer_plain")
        better = _m("CPU_HIGH_DURING_COLLAPSE.better.main", at=at(d["main_concurrency"]), rps=_rps(d["main_rps"]),
                    over=_m("CPU_HIGH_DURING_COLLAPSE.over", s="%g" % d["main_s"]) if d.get("main_s") else "") \
            if d.get("main_concurrency") else _m("CPU_HIGH_DURING_COLLAPSE.better.step")
        if step and not d.get("short_steps", True):
            return line("CPU_HIGH_DURING_COLLAPSE.level", better=better, at=at(d["concurrency"]), avg="%.0f" % d["avg"],
                        cost="%.1f" % d["cpu_ms_per_request"], peak_cost="%.1f" % d["peak_cpu_ms_per_request"],
                        peak_c="%d" % d["peak_concurrency"], s="%g" % step, c="%d" % d["concurrency"])
        return line("CPU_HIGH_DURING_COLLAPSE.uneven", better=better, at=at(d["concurrency"]), avg="%.0f" % d["avg"],
                    cost="%.1f" % d["cpu_ms_per_request"], peak_cost="%.1f" % d["peak_cpu_ms_per_request"],
                    peak_c="%d" % d["peak_concurrency"], longer=longer)
    if code == "CPU_HIGH_DURING_COLLAPSE":
        return line(at=at(d["concurrency"]), avg="%.0f" % d["avg"], cost="%.1f" % d["cpu_ms_per_request"],
                    peak_cost="%.1f" % d["peak_cpu_ms_per_request"], peak_c="%d" % d["peak_concurrency"])
    if code == "FLATTENED":
        return line(rps=_rps(d["rps"]), knee=at(d["knee"]), highest=at(d["highest_tested"]))
    if code == "MAIN_CPU":
        who = ("busiest_" if d["nodes"] > 1 else "") + ("pod" if d["pods"] else "node")
        return line(who=_m("MAIN_CPU.who." + who), avg="%.0f" % d["avg"], peak="%.0f" % d["peak"],
                    share=_m("MAIN_CPU.share", pct="%.0f" % (100 * d["share"])) if d["share"] else "",
                    tail=_m("MAIN_CPU." + d["variant"], who_short=_m("MAIN_CPU.who_short." + ("pod" if d["pods"] else "node"))))
    if code == "MAIN_HEADROOM":
        if d["variant"] == "closed_past_safe":
            slower = _m("MAIN_HEADROOM.closed_past_safe.slower", p95=_ms(d["p95"]), safe_p95=_ms(d["safe_p95"])) \
                if d.get("p95") is not None and d.get("safe_p95") is not None else ""
            rec_c = d.get("rec_concurrency")
            plan = _m("MAIN_HEADROOM.closed_past_safe.plan_rec", rec=_concurrent(rec_c),
                      safe=_concurrent(d["safe_concurrency"]),
                      rec_p95=_m("MAIN_HEADROOM.closed_past_safe.rec_p95", p95=_ms(d["rec_p95"]))
                      if d.get("rec_p95") is not None else "") \
                if rec_c and rec_c < d["safe_concurrency"] else \
                _m("MAIN_HEADROOM.closed_past_safe.plan", safe=_concurrent(d["safe_concurrency"]))
            return line("MAIN_HEADROOM.closed_past_safe", at=_concurrent(d["concurrency"]), plan=plan,
                        safe=_concurrent(d["safe_concurrency"]), rps=_rps(d["rps"]), peak=_rps(d["peak_rps"]),
                        share="%.0f" % (100.0 * d["rps"] / d["peak_rps"]), slower=slower)
        more = "none" if not d["cpu_bound"] else "pod" if d["pods"] else "node"
        if d["variant"] == "at_cpu_limit":
            who = "pod" if d["pods"] else "node"
            load = _m("MAIN_HEADROOM.load.closed", at=_concurrent(d["concurrency"]), rps=_rps(d["rps"])) \
                if d.get("loop") == "closed" else _m("MAIN_HEADROOM.load.open", rate=_rps(d["rate"]))
            load_rps = d["rate"] if d.get("loop") != "closed" else d["rps"]
            below = _m("MAIN_HEADROOM.at_cpu_limit.below", peak=_rps(d["peak_rps"])) \
                if load_rps < bv.RECOMMEND_FRACTION * d["peak_rps"] else ""
            return line("MAIN_HEADROOM.at_cpu_limit", load=load, below=below,
                        who=_m("MAIN_HEADROOM.who." + who), fix=_m("MAIN_HEADROOM.fix." + who))
        if d["variant"].startswith("closed_"):
            key = "MAIN_HEADROOM." + d["variant"]
            if d["variant"] == "closed_full" and d["concurrency"] == d["rec_concurrency"]:
                key += ".at_rec"
            return line(key, at=_concurrent(d["concurrency"]), rps=_rps(d["rps"]), peak=_rps(d["peak_rps"]),
                        head="%.0f" % max(d["headroom_pct"], 0), rec=_concurrent(d["rec_concurrency"]),
                        rec_rps=_rps(d["rec_rps"]), more=_m("MAIN_HEADROOM.more_closed." + more))
        return line("MAIN_HEADROOM." + d["variant"], rate=_rps(d["rate"]), peak=_rps(d["peak_rps"]),
                    head="%.0f" % d["headroom_pct"], plan=_rps(d["plan_rps"]), share=_pct_text(bv.RECOMMEND_FRACTION),
                    more=_m("MAIN_HEADROOM.more." + more))
    if code == "NODE_AT_CPU_LIMIT":
        return line(avg="%.0f" % d["avg"], at=at(d["concurrency"]), stop=_ramp_stop_reason(d))
    if code == "NO_SLOWDOWN":
        return line(at=at(d["highest_tested"]), stop=_ramp_stop_reason(d))
    return _render_tail(f)


def _target_label(d):
    return _m("TEXT.target_label", percentile="%d" % d["percentile"], ms=_ms(d["ms"]))


def _render_tail(f):
    """The lines of one finding of the capacity summary's tail."""
    d = f["data"]
    code, sev = f["code"], f["severity"]

    def best():
        b = d["best"]
        return _m("TARGET_BEST_LEVEL", label=_target_label(d), at=_concurrent("%d" % b["concurrency"]),
                  rps=_rps(b["rps"]), percentile="%d" % d["percentile"], value=_ms(b["value"]))

    if code in ("OPEN_LOOP_RATE", "REPEATS_SPREAD"):
        if "repeat" in d:
            return [repeat_line(d["repeat"], f, trim=True)]
        return [open_loop_line(d["open_loop"], d["peak_rps"], f)]
    if code in ("TARGET_UNAVAILABLE", "TARGET_NONE"):
        msgs = [_m(code, label=_target_label(d))]
    elif code == "TARGET_ALL":
        msgs = [best(), _m(code)]
    elif code == "TARGET_BEST_LEVEL":
        msgs = [best()]
        if d["first_exceeding"]:
            msgs.append(_m("TARGET_BEST_LEVEL.exceeded", at=_concurrent("%d" % d["first_exceeding"])))
    elif code == "IDLE_LATENCY":
        idle = d["idle"]
        if d.get("variant") == "two_groups":   # F27: the median alone is not what a request typically takes
            msgs = [_m("IDLE_LATENCY.two_groups", mean=_ms(idle["latency_ms"]), median=_pms(idle, "p50"))]
        else:
            msgs = [_m(code, ms=_pms(idle, "p50") if idle.get("p50") is not None else _ms(idle.get("latency_ms")))]
    elif code == "MAIN_FAILURES" and d.get("variant") == "main_run":   # Python or vegeta, closed loop (F17)
        errs = d.get("errors") or {}
        msgs = [_m("MAIN_FAILURES.main_run", failed="%d" % d["failed"], total=d["total"] or "?",
                   pct=_m("MAIN_FAILURES.pct", pct=_failed_pct(d["failed"], d["total"])) if d["total"] else "",
                   kinds=_m("MAIN_FAILURES.kinds", kinds=_kind_list(errs)) if errs else "")]
    elif code == "MAIN_FAILURES":   # variant ab_non_2xx
        msgs = [_m("MAIN_FAILURES.ab_non_2xx", failed="%d" % d["failed"], non_2xx="%d" % d["non_2xx"])]
    elif code in ("ERRATIC_PAST_PEAK", "GENERATOR_NEAR_SATURATION", "RAMP_STEP_FAILED"):
        msgs = [_m(code)]
    else:
        raise ValueError("no summary line for finding %s" % code)
    return [Line(sev, code, *msgs)]


def capacity_summary_html(cap, inf=None, ctx=None, findings=None):
    ctx = ctx or {}
    tested = ", ".join(str(c) for c in ctx.get("tested", []))
    foot = ("Measured from the DSS host in steps of %s s at concurrency levels %s; the true peak can fall between tested "
            "levels. Response times include network time between the DSS host and the node. "
            "Concurrency = requests in flight at the same time." % (ctx.get("step_seconds", "?"), tested))
    return _summary_box("Capacity summary", capacity_lines(cap, inf, ctx, findings), foot)


def capacity_summary_text(cap, inf=None, ctx=None, findings=None):
    """The same summary as plain text for the macro log."""
    return "CAPACITY SUMMARY:\n" + "\n".join(("" if line[0] == "heading" else "- ") + line.plain
                                              for line in capacity_lines(cap, inf, ctx, findings))


def single_run_lines(main, target_ms=None, target_percentile=95, concurrency=None, open_loop=False, rate=None,
                     repeat=None, node_cpu=None, findings=None):
    """Summary lines for a run without the ramp: what this one run showed, the latency-target verdict and
    what is missing. main: dict(rps, p50, p95, p99, failed, total). repeat: see repeat_line (main is the worst run).
    findings: the verdict's (benchmark_verdict.decide); made from the other arguments when not given."""
    if findings is None:
        findings = bv.apply_suppresses(bv.single_run_findings(main, target_ms, target_percentile, open_loop, rate, repeat,
                                                              node_cpu, concurrency))[0]
    f = next((f for f in findings if f["code"] == "SINGLE_RUN"), None) or \
        bv.single_run_finding(main, concurrency, open_loop, rate, repeat)
    return [single_run_line(f)] + [line for f in _summary_findings(findings) if f["code"] != "SINGLE_RUN"
                                   for line in _render_single_run(f)]


def single_run_line(f):
    """The first line of a single run's summary: what this one run measured. f: its SINGLE_RUN finding (variants
    closed, open, open_dead: an open-loop run that every request failed, F23)."""
    d = f["data"]
    title = _m("SINGLE_RUN.repeated_title" if d["runs"] else "SINGLE_RUN.single_title")
    main = {k: d[k] for k in ("p50", "p95", "p99")}
    if d["variant"] == "open_dead":
        msgs = [_m("SINGLE_RUN.open_dead", title=title, rate=d["rate"],
                   of=_m("SINGLE_RUN.of_worst", n=d["runs"]) if d["runs"] else "")]
    elif d["variant"] == "open":
        served = (d["rps"] or 0) * (d["total"] - d["failed"]) / d["total"] if d["total"] else None
        msgs = [_m("SINGLE_RUN.open", title=title, rate=d["rate"], served=_rps(served), pcts=_pcts(main))]
    else:
        how = _concurrent(d["concurrency"], trim=False) if d["concurrency"] else _m("TEXT.this_run")
        msgs = [_m("SINGLE_RUN.closed", title=title, how=how, rps=_rps(d["rps"]), pcts=_pcts(main))]
    if d["runs"] and d["variant"] != "open_dead":
        msgs.append(_m("SINGLE_RUN.lowest_of" if d.get("across_runs") else "SINGLE_RUN.worst_of", n=d["runs"]))
    return Line(f["severity"], f["code"], *msgs)


def _render_single_run(f):
    """The lines of one finding of the single-run summary."""
    d = f["data"]
    code, sev = f["code"], f["severity"]
    if code in ("OPEN_LOOP_RATE", "REPEATS_SPREAD"):
        return [repeat_line(d["repeat"], f)]
    if code == "MAIN_FAILURES":   # variants closed_loop, open_loop
        errs = d["errors"] or {}
        msg = _m("MAIN_FAILURES.single_run", failed=d["failed"], total=d["total"] or "?",
                 pct=_m("MAIN_FAILURES.pct", pct=_failed_pct(d["failed"], d["total"])) if d["total"] else "",
                 kinds=_m("MAIN_FAILURES.kinds", kinds=_kind_list(errs)) if errs else "",
                 advice=_m("MAIN_FAILURES.open_loop") if d["variant"] == "open_loop" else "")
    elif code == "NODE_SATURATED":
        what = _m("NODE_SATURATED.pods" if d.get("pods") else "NODE_SATURATED.nodes")
        msg = _m(code, head=_m("NODE_SATURATED." + d.get("variant", "one"), n=d.get("nodes"), what=what,
                               node=_Data(d.get("node"))),
                 avg="%.0f" % d["avg"], peak="%.0f" % d["peak"])
    elif code == "CPU_SINGLE_RUN":   # variants one, busiest
        if d.get("variant") == "busiest":
            msg = _m("CPU_SINGLE_RUN.busiest", n=d["nodes"], node=_Data(d.get("node")), avg="%.0f" % d["avg"],
                     peak="%.0f" % d["peak"], what=_m("NODE_SATURATED.pods" if d.get("pods") else "NODE_SATURATED.nodes"))
        else:
            msg = _m(code, avg="%.0f" % d["avg"], peak="%.0f" % d["peak"])
    elif code in ("TARGET_NOT_MEASURED", "TARGET_MET", "TARGET_EXCEEDED"):
        fields = {"p": "p%d" % d["percentile"], "ms": "%g" % d["ms"]}
        if code != "TARGET_NOT_MEASURED":
            fields["value"] = _ms(d["value"])
        msg = _m(code, **fields)
    elif code == "NO_PEAK_SINGLE_RUN":
        msg = _m(code)
    elif code == "SLOWER_THAN_STEP":
        msg = _slower_than_step(d)
    else:
        raise ValueError("no single-run summary line for finding %s" % code)
    return [Line(sev, code, msg)]


def single_run_summary_html(lines):
    return _summary_box("Run summary", lines)


def single_run_summary_text(lines, ramp_ran=False):
    """The single-run summary for the macro log. ramp_ran: the ramp ran but gave no peak (F12, F24), which the header
    says instead of "no ramp"; both keep the "RUN SUMMARY" users search for."""
    head = "RUN SUMMARY (the ramp gave no peak):" if ramp_ran else "RUN SUMMARY (no ramp):"
    return head + "\n" + "\n".join("- " + line.plain for line in lines)


def no_utilization_note_html(collector, run_s, rps=None, concurrency=None, by_requests=True, p50_ms=None,
                             gen_cpu_pct=None, readings=0, new_conn=False, ramp=None, findings=None, left_out=0):
    """Shown in place of the utilization table when fewer than 2 collector readings fell inside the main run.
    findings: the verdict's (benchmark_verdict.decide); made from the other arguments when not given."""
    if findings is None:
        findings = bv.no_utilization_findings(collector, run_s, rps, concurrency, by_requests, p50_ms, gen_cpu_pct,
                                              readings, new_conn, ramp, left_out)
    shown = _shown(findings, "main")
    d = shown.get("NO_UTILIZATION")
    if not d:
        return ""
    code = "NO_UTILIZATION"
    refresh = _m("NO_UTILIZATION.refresh." + (d["collector"] if d["collector"] in ("kubernetes", "ssh") else "other"))
    fields = {"run_s": "%.1f" % d["run_s"], "refresh": refresh}
    variant = d["variant"]
    if variant == "some_readings" and d.get("left_out"):   # readings were left out, not too few taken (F25)
        variant, n = "some_left_out", d["left_out"]
        fields.update(readings="%d" % d["readings"], others=_plural(n, "reading", "%d readings" % n),
                      verb=_plural(n, "covers", "cover"), pronoun=_plural(n, "it is", "they are"))
    elif variant == "some_readings":
        fields["readings"] = "%d" % d["readings"]
        # why one reading is not enough: it covers more than the run, or the run holds too few (F13)
        fields["why"] = (_m("NO_UTILIZATION.why.shorter", before=_m("NO_UTILIZATION.why.before."
                                                                     + ("ramp" if d.get("after_ramp") else "idle")))
                         if d.get("shorter_than_reading") else
                         _m("NO_UTILIZATION.why.few" + (".ssh" if d["collector"] == "ssh" else "")))
    elif d["variant"] == "left_out":
        n = d["left_out"]
        fields.update(readings=_plural(n, "reading", "%d readings" % n), verb=_plural(n, "covers", "cover"),
                      pronoun=_plural(n, "it is", "they are"))
    need = d["need_s"]
    head = [_m("NO_UTILIZATION." + variant, **fields), _m("NO_UTILIZATION.need", need="%d" % need)]
    html = "<h3>API node utilization (%s)</h3>" % d["collector"]
    port_note = ""
    port = shown.get("PORT_EXHAUSTION_RISK")
    if port:
        port_note = _p("PORT_EXHAUSTION_RISK", _m(
            "PORT_EXHAUSTION_RISK", rps="%.0f" % port["rps"], need="%d" % port["need_s"],
            connections="%d" % port["connections"], ports="%d" % port["ports"]), attrs=_NOTE_STYLE)
    if d["rows"] is None:
        return html + _p(code, *head + [_m("NO_UTILIZATION.run_length")], attrs=_NOTE_STYLE) + port_note
    head.append(_m("NO_UTILIZATION.requests", rps="%.0f" % d["rps"], c="%d" % d["concurrency"]))
    rows = "".join("<tr><td>%d%s</td><td>about %d%s</td><td>%d</td></tr>" % (
        r["concurrency"], render_html(_m("NO_UTILIZATION.this_run")) if r["this_run"] else "", round(r["rps"]),
        render_html(_m("NO_UTILIZATION.generator_limited")) if r["generator_limited"] else "", r["requests"])
        for r in d["rows"])
    basis = _m("NO_UTILIZATION.basis." + ("ramp" if d["from_ramp"] else "p50"))
    return (html + _p(code, *head, attrs=_NOTE_STYLE)
            + "<table%s border='1' cellpadding='4'><tr><th>Concurrency</th><th>Requests/s (estimate)</th>"
              "<th>Requests for %d s</th></tr>%s</table>" % (_attr(code), need, rows)
            + "<p%s><i>%s</i></p>" % (_attr(code), render_html(_m("NO_UTILIZATION.guide", basis=basis)))
            + port_note)


def label_ms_log_axis(ax):
    """Log response-time axis: label plain millisecond values. The default labels powers of ten only, which often
    leaves a single "10^1" on the whole axis. Call after plotting."""
    from matplotlib.ticker import FixedLocator, FuncFormatter, MaxNLocator, NullFormatter
    low, high = ax.get_ylim()
    for steps in ((1, 2, 5), (1, 1.5, 2, 3, 5, 7)):
        ticks = [m * 10.0 ** e for e in range(-3, 8) for m in steps if low <= m * 10.0 ** e <= high]
        if len(ticks) >= 3:
            break
    # A range too narrow for those (for example 1.4 to 1.9 ms) gets evenly spaced values
    ax.yaxis.set_major_locator(FixedLocator(ticks) if len(ticks) >= 3 else MaxNLocator(5))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: "%g" % value))
    ax.yaxis.set_minor_formatter(NullFormatter())


def ramp_cpu_lag_note_html(ramp, step_seconds=None, min_readings=3, findings=None):
    """Kubernetes only: a step's CPU figure lags the load, and steps with few readings are the least reliable.
    findings: the verdict's (benchmark_verdict.decide); made from the other arguments when not given."""
    if findings is None:
        findings = bv.ramp_cpu_lag_findings(ramp, step_seconds, min_readings)
    d = _shown(findings, "ramp").get("RAMP_CPU_LAG")
    if not d:
        return ""
    msgs = [_m("RAMP_CPU_LAG"), _m("RAMP_CPU_LAG." + d["variant"])]
    few = d["few"]
    if few:
        msgs.append(_m("RAMP_CPU_LAG.few", min="%d" % d["min_readings"], steps=_plural(len(few), "step", "steps"),
                       levels=", ".join(str(c) for c in few), them=_plural(len(few), "it", "them"),
                       longer=_m("RAMP_CPU_LAG.longer", s="%d" % d["longer_step_s"]) if d["longer_step_s"] else ""))
    return "<p%s><i>%s</i></p>" % (_attr("RAMP_CPU_LAG"), render_html(*msgs))


def ramp_failures_html(ramp, findings=None):
    """Why ramp steps had failed requests: error counts per step and the first error response body seen.
    findings: the verdict's (benchmark_verdict.decide); made from ramp when not given."""
    shown = _shown(bv.ramp_failure_findings(ramp) if findings is None else findings, "ramp")
    html = ""
    if "RAMP_STEP_FAILED" in shown:
        d, attr = shown["RAMP_STEP_FAILED"], _attr("RAMP_STEP_FAILED")
        rows = []
        for s in d["steps"]:
            errs = s["errors"]
            detail = (_Data(", ".join("%s: %d" % kv for kv in errs.items())) if errs
                      else _m("RAMP_STEP_FAILED.no_reason"))
            rows.append("<li>%s</li>" % render_html(_m("RAMP_STEP_FAILED.step", at=_concurrent("%d" % s["concurrency"]),
                                                       failed="%d" % s["failed"], detail=detail)))
        html += _p("RAMP_STEP_FAILED", _m("RAMP_STEP_FAILED.ramp"), attrs=_NOTE_STYLE)
        html += "<ul%s>%s</ul>" % (attr, "".join(rows))
        if d["sample"]:
            html += _p("RAMP_STEP_FAILED", _m("RAMP_STEP_FAILED.sample", error=_Data(d["sample"][0]),
                                              body=_Data(d["sample"][1])))
    if "QUEUE_FULL" in shown:
        html += _p("QUEUE_FULL", _m("QUEUE_FULL.ramp"))
    return html


def ramp_no_cpu_note_html(missing, step_s, findings=None):
    """Kubernetes only: explains empty CPU cells in the ramp table (no metrics-server reading fell inside the step).
    findings: the verdict's (benchmark_verdict.decide); made from missing and step_s when not given."""
    d = _shown(bv.ramp_no_cpu_findings(missing, step_s) if findings is None else findings, "ramp").get("RAMP_NO_CPU")
    if not d:
        return ""
    return _p("RAMP_NO_CPU", _m("RAMP_NO_CPU", steps=_plural(len(d["levels"]), "step", "steps"),
                                levels=", ".join(str(c) for c in d["levels"]), step_s=d["step_s"],
                                suggest_s=ramp_step_to_suggest(d["step_s"])), attrs=_NOTE_STYLE)


def ramp_step_to_suggest(step_s):
    """The step to suggest when a step had no CPU reading: the 90 s the few-readings note suggests too, or twice the
    step when it was already that long (a step under 45 s is refused, so asking for less is no advice: F4)."""
    return bv.K8S_STEP_FOR_MORE_READINGS_S if step_s < bv.K8S_STEP_FOR_MORE_READINGS_S else 2 * int(step_s)


def _slower_than_step(d):
    """SLOWER_THAN_STEP's summary line (F12)."""
    if d["variant"] == "slow":
        return _m("SLOWER_THAN_STEP.slow", at=_concurrent_exact(d["concurrency"]), ms=_ms(d["latency_ms"]),
                  step_s="%g" % d["step_s"])
    if d["variant"] == "one_step":
        return _m("SLOWER_THAN_STEP.one_step", at=_concurrent_exact(d["concurrency"]))
    return _m("SLOWER_THAN_STEP.no_throughput")


def no_peak_note_html(repeats=1, findings=None):
    """Shown under the main run when there is no capacity result: the ramp was off (NO_PEAK_SINGLE_RUN) or gave no
    peak (SLOWER_THAN_STEP, F12). Explains why the tables and plot have no peak.
    findings: the verdict's (benchmark_verdict.decide); made from repeats when not given."""
    shown = _shown([bv.no_peak_finding(repeats)] if findings is None else findings, "main")
    code = "SLOWER_THAN_STEP" if "SLOWER_THAN_STEP" in shown else "NO_PEAK_SINGLE_RUN"
    d = shown.get(code)
    if not d:
        return ""
    which = (_m("NO_PEAK_SINGLE_RUN.repeats", n="%d" % d["runs"]) if d["runs"] > 1
             else _m("NO_PEAK_SINGLE_RUN.one_run"))
    return _p(code, _m(code + ".main", which=which), attrs=_NOTE_STYLE)


def main_run_note_html(cap, main_concurrency, main_rps=None, cpu_measured=False, findings=None):
    """Warn when the main run used a concurrency above the tested safe ceiling, or beat the ramp's peak.
    findings: the verdict's (benchmark_verdict.decide); made from the other arguments when not given."""
    if findings is None:
        findings = bv.main_run_findings(cap, main_concurrency, main_rps, cpu_measured)
    shown = _shown(findings, "main")
    if "RAMP_MISSED_PEAK" in shown:
        d = shown["RAMP_MISSED_PEAK"]
        return _p("RAMP_MISSED_PEAK", _m(
            "RAMP_MISSED_PEAK", rps=_rps(d["main_rps"]), at=_concurrent("%d" % d["concurrency"]), pct="%.0f" % d["above_pct"],
            peak_rps=_rps(d["peak_rps"]), peak_c="%d" % d["peak_concurrency"]), attrs=_NOTE_STYLE)
    if "MAIN_ABOVE_SAFE" in shown:
        d = shown["MAIN_ABOVE_SAFE"]
        return _p("MAIN_ABOVE_SAFE", _m("MAIN_ABOVE_SAFE", c="%d" % d["concurrency"], safe="%d" % d["safe"],
                                        cause=_m("MAIN_ABOVE_SAFE." + d["variant"]))) + _overloaded_html(shown)
    return ""


def _overloaded_html(shown):
    """OVERLOADED, right after the note about a main run past the peak or the safe ceiling (F7, F11)."""
    d = shown.get("OVERLOADED")
    if not d:
        return ""
    cpu = _m("OVERLOADED.cpu", avg="%.0f" % d["avg"]) if d["avg"] is not None else None
    failures = _m("OVERLOADED.failures", failed=d["failed"]) if d["failed"] else None
    why = _m("OVERLOADED.both", cpu=cpu, failures=failures) if d["variant"] == "both" else cpu or failures
    return _p("OVERLOADED", _m("OVERLOADED", why=why))


def main_rate_note_html(cap, rate, failed=None, findings=None):
    """Open-loop main run: compare the fixed rate with the peak throughput the ramp found.
    findings: the verdict's (benchmark_verdict.decide); made from the other arguments when not given."""
    peak = cap.get("peak") if cap else None
    try:
        rate = float(rate)
    except (TypeError, ValueError):
        return ""
    if not peak or not peak.get("rps"):
        return ""
    peak_rps = peak["rps"]
    shown = _shown(bv.main_rate_findings(cap, rate, failed) if findings is None else findings, "main")
    if rate > peak_rps:
        d = shown.get("OPEN_LOOP_ABOVE_PEAK")
        if not d:
            return ""
        return _p("OPEN_LOOP_ABOVE_PEAK", _m("OPEN_LOOP_ABOVE_PEAK", rate="%.0f" % d["rate"],
                                             peak_rps="%.0f" % d["peak_rps"])) + _overloaded_html(shown)
    # Below the peak: the first sentence only describes the run, so it is no finding
    msgs = [_m("TEXT.rate_below_peak", rate="%.0f" % rate, peak_rps="%.0f" % peak_rps)]
    d = shown.get("OPEN_LOOP_BELOW_PEAK_FAILURES")
    if d:
        msgs.append(_m("OPEN_LOOP_BELOW_PEAK_FAILURES", failed=d["failed"]))
    return _p("OPEN_LOOP_BELOW_PEAK_FAILURES" if d else None, *msgs)


# ---------------------------------------------------------------------------
# Ramp table and chart
# ---------------------------------------------------------------------------

def ramp_table_html(ramp, cap=None, gen_unit=None):
    labels = (cap or {}).get("labels", {})
    has_gen = any(s.get("gen_cpu_pct") is not None for s in ramp)
    head = ["Concurrent requests", "Requests/s", "Mean", "p50", "p95", "p99", "Failed"]
    if has_gen:
        head.append("Load generator CPU" + (" (%s)" % gen_unit if gen_unit else ""))
    has_node = any(s.get("node_cpu_avg") is not None for s in ramp)
    has_readings = any("node_cpu_samples" in s for s in ramp)
    if has_node:
        head.append("API node CPU (measured)")
    if has_readings:
        head.append("CPU readings")
    head.append("Note")
    th = "".join("<th>%s</th>" % h for h in head)
    rows = ""
    for s in ramp:
        tags = list(labels.get(s["concurrency"], []))
        if cap is None and s.get("failed"):   # no capacity result (an unusable or inconclusive run): still say so
            tags.append("failed")
        if s.get("delayed"):
            tags.append("delayed")
        if s.get("slow"):   # measured no throughput: not used for the peak (F24)
            tags.append("slow")
        note = ", ".join(render_html(_m("TEXT.row." + t)) for t in tags)
        style = ""
        if "degraded" in tags:
            style = ' style="background:#fde8df;color:#111"'
        elif "stalled" in tags or "delayed" in tags or "slow" in tags:
            style = ' style="background:#fdf3d0;color:#111"'
        elif "peak" in tags or "recommended" in tags:
            style = ' style="background:#dff3ea;color:#111;font-weight:bold"'
        cells = [str(s["concurrency"]), _rps(s.get("rps")), _ms(s.get("latency_ms")), _pms(s, "p50"),
                 _pms(s, "p95"), _pms(s, "p99"), str(s.get("failed", ""))]
        if has_gen:
            cells.append("n/a" if s.get("gen_cpu_pct") is None else "%.0f%%" % s["gen_cpu_pct"])
        if has_node:
            cells.append("n/a" if s.get("node_cpu_avg") is None else "%.0f%% (peak %.0f%%)%s" % (
                s["node_cpu_avg"], s["node_cpu_peak"], "" if s.get("node_cpu_settled", True) else ", lagging"))
        if has_readings:
            cells.append(str(s.get("node_cpu_samples") or 0))
        cells.append(note)
        rows += "<tr%s>%s</tr>" % (style, "".join('<td style="white-space:nowrap">%s</td>' % c for c in cells))
    return "<table border='1' cellpadding='4'><tr>%s</tr>%s</table>" % (th, rows)


def ramp_chart_html(ramp, cap=None, target_ms=None, target_percentile=95):
    """Throughput and latency against concurrency. Returns an <img> tag or '' if there is too little data."""
    import matplotlib.pyplot as plt
    steps = [s for s in ramp if s.get("rps")]
    if len(steps) < 2:
        return ""
    xs = [s["concurrency"] for s in steps]
    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(7, 5.6))
    ax1.plot(xs, [s["rps"] for s in steps], marker="o", color=BLUE, lw=2)
    ax1.set_ylabel("Throughput (requests per second)")
    ax1.set_ylim(bottom=0)
    if cap:
        pk = cap["peak"]
        ax1.annotate("peak %s req/s" % _rps(pk["rps"]), (pk["concurrency"], pk["rps"]), textcoords="offset points",
                     xytext=(0, 10), ha="center", fontsize=9, color=BLUE)
    series = [("p50", GREEN), ("p95", ORANGE), ("p99", VERMILLION)]
    plotted = False
    for key, color in series:
        pts = [(s["concurrency"], s[key]) for s in steps if s.get(key) is not None]
        if pts:
            ax2.plot(*zip(*pts), marker="o", color=color, lw=2, label=key)
            plotted = True
    if not plotted:
        ax2.plot(xs, [s["latency_ms"] for s in steps], marker="o", color=GREEN, lw=2, label="mean")
    if target_ms:
        ax2.axhline(target_ms, color=GREY, ls="--", lw=1.2)
        ax2.annotate("target p%d = %s ms" % (int(target_percentile), "%g" % target_ms), (xs[0], target_ms),
                     textcoords="offset points", xytext=(4, 4), fontsize=9, color=GREY)
    ax2.set_yscale("log")
    ax2.set_ylabel("Response time (ms, log scale)")
    ax2.set_xlabel("Concurrency (requests in flight at the same time)")
    ax2.legend(fontsize=8, loc="upper left")
    ax2.set_xscale("log", base=2)
    ax2.set_xticks(xs)
    ax2.set_xticklabels([str(x) for x in xs])
    ax2.minorticks_off()
    label_ms_log_axis(ax2)
    if cap and cap.get("degraded_at"):
        d = cap["degraded_at"]["concurrency"]
        safe = cap["max_safe"]["concurrency"] if cap.get("max_safe") else d / 1.5
        start = (safe * d) ** 0.5
        for ax in (ax1, ax2):
            ax.axvspan(start, max(xs) * 1.15, color=VERMILLION, alpha=0.08)
        ax1.annotate("degraded", (max(xs), ax1.get_ylim()[1] * 0.9), ha="right", fontsize=9, color=VERMILLION)
    for ax in (ax1, ax2):
        ax.grid(True, alpha=0.25)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100)
    plt.close(fig)
    return ('<img alt="Throughput and response time against concurrency" src="data:image/png;base64,%s">'
            % base64.b64encode(buf.getvalue()).decode("ascii"))


# ---------------------------------------------------------------------------
# Details sections
# ---------------------------------------------------------------------------

def cpu_details_html(inf, cores, main_concurrency=None, findings=None):
    """Collapsed, heavily caveated CPU section (black-box only: derived from timings, not measured on the node;
    when the node's CPU was measured, measured_cpu_details_html is used instead). findings: the verdict's
    (benchmark_verdict.decide); made from the other arguments when not given."""
    if findings is None:
        findings = bv.cpu_estimate_findings(inf, cores, main_concurrency)
    d = _shown(findings, "ramp").get("CPU_ESTIMATE")
    if not d:
        return ""
    # above 100% is not a CPU figure (the time per request includes waiting), so it is not headlined
    fields = {} if d["variant"] == "needs_cores" else {"pct": "%.0f" % d["pct"], "cores": d["cores"]}
    paragraphs = [[_m("CPU_ESTIMATE." + d["variant"], **fields)]]
    beyond = d["main_beyond_peak"]
    if beyond:
        paragraphs.append([_m("CPU_ESTIMATE.main_beyond_peak", c=beyond["concurrency"], pct="%.0f" % beyond["pct"])])
    implied, service = d["implied_ms"], d["service_ms"]
    if implied is not None:
        msgs = [_m("CPU_ESTIMATE.implied", ms="%.1f" % implied)]
        if service > implied:
            msgs.append(_m("CPU_ESTIMATE.waiting", waiting="%.1f" % (service - implied), service="%.1f" % service))
        paragraphs.append(msgs)
    body = "".join(_p("CPU_ESTIMATE", *msgs) for msgs in paragraphs)
    body += "<p%s><i>%s</i></p>" % (_attr("CPU_ESTIMATE"), render_html(_m("CPU_ESTIMATE.caveat")))
    return "<details><summary><b>Indicative CPU estimate</b> (black-box, read with care)</summary>%s</details>" % body


def measured_cpu_details_html(ramp, cores):
    """Collapsed table of measured node CPU and CPU cost per request for each ramp step (SSH collector only: whole-host
    CPU, so CPU per request = CPU % x cores / throughput). Returns '' when there is nothing to show."""
    rows = ""
    for s in ramp or []:
        if s.get("node_cpu_avg") is None or not s.get("rps") or not cores:
            continue
        per = s["node_cpu_avg"] * cores * 10.0 / s["rps"]
        rows += "<tr><td>%d</td><td>%s</td><td>%.0f%%</td><td>%.1f ms</td></tr>" % (
            s["concurrency"], _rps(s["rps"]), s["node_cpu_avg"], per)
    if not rows:
        return ""
    return ("<details><summary><b>Measured CPU cost per request</b></summary><table border='1' cellpadding='4'>"
            "<tr><th>Concurrent requests</th><th>Requests/s</th><th>Node CPU (avg)</th><th>CPU per request</th></tr>%s</table>"
            "<p><i>CPU per request = average whole-host CPU x %s cores / requests per second. It includes everything running "
            "on the node (for example the web server in front), so read it as an upper bound for the API itself. A sharp "
            "rise at higher concurrency means the node is spending CPU on overhead, not on answering requests.</i></p>"
            "</details>" % (rows, cores))


def legend_html(open_loop=False):
    extra = ("<li><b>Open-loop main run</b>: requests are sent at a fixed rate whether or not earlier ones have finished, so "
             "Concurrency is not used. If the node stalls, requests pile up and its queue can fill (HTTP 503). The rate "
             "we sent is in the main run's title.</li>"
             "<li><b>Served/s</b> (open-loop main run): how many requests per second the node answered successfully "
             "during the run. Failed requests are left out: above the node's capacity most answers are quick "
             "rejections.</li>"
             if open_loop else "")
    return ("<details><summary><b>How to read this report</b></summary><ul>" + extra +
            "<li><b>Concurrent requests (concurrency)</b>: how many requests are in flight at the same time. In closed-loop "
            "runs (and the ramp) each simulated client sends a request, waits for the answer, then sends the next.</li>"
            "<li><b>Requests/s</b>: how many answers the node returns per second.</li>"
            "<li><b>p50 / p95 / p99</b>: response time that 50%, 95% or 99% of requests beat. p95 = 95 of every 100 requests were "
            "at least that fast. Use p95/p99 for what users feel in the worst cases.</li>"
            "<li><b>Peak</b>: the tested concurrency with the highest throughput.</li>"
            "<li><b>Recommended</b>: the lowest concurrency reaching " + _pct_text(bv.RECOMMEND_FRACTION) + " of the peak. "
            "Beyond it, throughput barely grows while responses get slower.</li>"
            "<li><b>Degraded</b>: throughput fell below " + _pct_text(bv.COLLAPSE_FRACTION) + " of the peak as concurrency "
            "kept rising: the node is overloaded, or hit a connection or queue limit (a Test mode with CPU readings tells which).</li>"
            "<li>The ramp doubles the concurrency (1, 2, 4, 8, ...) and stops once throughput stops growing, so the true peak "
            "can lie between two tested levels.</li></ul></details>")


def conditions_html(conditions):
    rows = "".join("<tr><td><b>%s</b></td><td>%s</td></tr>" % (escape(str(k)), escape(str(v)))
                   for k, v in conditions if v not in (None, ""))
    return ("<details><summary><b>Test conditions</b></summary><table border='1' cellpadding='4'>%s</table></details>"
            % rows)
