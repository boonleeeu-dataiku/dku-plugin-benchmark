"""What the benchmark report concludes, decided once (see dev/report-verdict.md).

`evidence()` gathers what a run measured, `decide()` turns it into numbers and finding codes, and `benchmark_report.py`
only writes the sentences. No I/O, no HTML and no wording here.
"""
# Thresholds that already exist stay where they are and are imported from here.
from benchmark_collectors import (COLLAPSE_FRACTION, DELAY_MAX_NODE_CPU, DELAY_MEAN_MS, DELAY_MEAN_RATIO,  # noqa: F401
                                  DELAY_TAIL_MS, DELAY_TAIL_RATIO, RECOMMEND_FRACTION, RECOVERY_FACTOR,
                                  RETRANS_WARN_FRACTION, STALL_CPU_PCT)

# Node CPU thresholds (percent of the node, or of the pod's limit)
NOT_LIMIT_CPU_PCT = 70       # below this at the peak, the node was not the limit
HEADROOM_CPU_PCT = 85        # little headroom; an unsettled reading below it is not quoted; CPU high during a collapse
POD_LIMIT_CPU_PCT = 90       # pod at its CPU limit
SATURATED_CPU_PCT = 90       # single run: node saturated
AT_LIMIT_CPU_PCT = 95        # ramp stopped with the node at its CPU limit
OVERLOAD_CPU_PCT = 85        # to confirm before step 5: "overloaded" needs measured CPU at or above this (F7, F11)
OVERLOAD_COST_RATIO = 2      # CPU per request at the collapse against at the peak
RAMP_MISSED_PEAK_FACTOR = 1.1   # main run throughput above this times the ramp's peak: the ramp missed the peak
USABLE_SUCCESS_FRACTION = 0.99  # F1 (step 5): a ramp step counts as usable only with at least this share successful
SINGLE_RUN_MAX_FAILED = 0.01    # F1 (step 5): a single closed-loop run above this failed share is unusable
MIN_RUN_READINGS = 2         # readings needed to quote CPU for a run
FEW_SAMPLES = 3              # rows resting on fewer samples get the "fewer than 3 samples" note

# Moved from benchmark_report.py
UTIL_MIN_RUN_S = {"kubernetes": 60, "ssh": 30}   # long enough for several collector readings inside the run
GEN_USABLE_FRACTION = 0.8    # a single-core generator is treated as saturated above this share of the core
EPHEMERAL_PORTS = 28000      # default Linux range (32768-60999)
NEW_CONN_BUDGET = 25000      # new connections a generator host can open in about 60 s (ports stay in TIME_WAIT for ~60 s)
