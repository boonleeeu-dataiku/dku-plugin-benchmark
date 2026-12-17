[Docs index](README.md)

# Report wording catalogue

Every sentence the report can print, one per band of each fact, filled with example figures. Generated from `python-lib/benchmark_wording.py` by `tests/test_wording.py` (run it with `UPDATE_CATALOGUE=1` after a wording change); do not edit by hand. The facts and their bands are in the [spec](report-assessment-spec.md#3-facts-and-bands).

## `validity`

| Band | Sentence |
|---|---|
| `usable` | *(empty)* |
| `inconclusive` | **Results inconclusive.** Some requests took far longer than most. |
| `unusable` | **Results not usable.** More than 1% of the requests failed in every ramp step or, without a ramp, in at least one main run. The failed requests are listed in the main run section. |

## `ramp`

| Band | Sentence |
|---|---|
| `off` | **No ramp was run.** |
| `slow` | **The ramp found no peak:** fewer than 2 steps gave usable results, and in at least one step requests took longer than the step itself. |
| `too_few` | **The ramp found no peak:** fewer than 2 steps gave usable results. |
| `stalled` | **The ramp found no peak:** throughput fell below 80% of an earlier step while the measured CPU of the node was under 30%. The best step was concurrency 8: 720 requests/s. |
| `generator_limited` | **The ramp found no peak:** in the last ramp step the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99). The best step was concurrency 8: 720 requests/s. |
| `found` | **Peak: 1150 requests/s at concurrency 16** (p50 13.0 ms, p95 60.2 ms, p99 90.1 ms). |

## `recommended`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `found` | **Concurrency 8 was the lowest level that reached 90% of the peak:** 1100 requests/s (p50 6.8 ms, p95 9.5 ms, p99 14.2 ms). |

## `shape`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `rising` | Throughput was highest at concurrency 64, the highest level with a measured throughput. |
| `flattened` | Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to concurrency 64. |
| `degraded` | At concurrency 32, throughput fell below 80% of the peak. |

## `cpu_at_peak`

| Band | Sentence |
|---|---|
| `unknown` | *(empty)* |
| `low` | At the peak the node used under 70% of its CPU. |
| `busy` | At the peak the node used 70% to under 90% of its CPU. |
| `full` | At the peak the node used 90% or more of its CPU. |

## `idle`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `measured` | One request at a time took 4.5 ms (median) and 5.0 ms (mean). |

## `target`

| Band | Sentence |
|---|---|
| `none_set` | *(empty)* |
| `met_all` | Latency target (p95 response time of 50.0 ms): met at every level tested. |
| `best_level` | Latency target (p95 response time of 50.0 ms): met at concurrency 1, 2, 4 and 8, not at 16 and 32. The most throughput within it was 1100 requests/s, at concurrency 8. |
| `met_none` | Latency target (p95 response time of 50.0 ms): not met at any level tested. |
| `not_measured` | Latency target (p95 response time of 50.0 ms): that percentile was not measured. |

## `main_result`

| Band | Sentence |
|---|---|
| `single` | **One run at concurrency 32:** 1095 requests/s served (p50 6.9 ms, p95 9.6 ms, p99 14.0 ms). |
| `steady` | **3 runs at concurrency 32:** 1080 to 1150 requests/s served, within 10% of each other. Figures from run 2 (the largest share of failed requests, then the lowest throughput): p50 6.9 ms, p95 9.6 ms, p99 14.0 ms. |
| `variable` | **3 runs at concurrency 32:** 900 to 1150 requests/s served, more than 10% apart. Figures from run 2 (the largest share of failed requests, then the lowest throughput): p50 6.9 ms, p95 9.6 ms, p99 14.0 ms. |

## `main_failures`

| Band | Sentence |
|---|---|
| `none` | No requests failed. |
| `some` | 36 of 36000 requests failed: 1% or less. |
| `many` | **1800 of 36000 requests failed: more than 1%.** |

## `main_cpu`

| Band | Sentence |
|---|---|
| `unknown` | *(empty)* |
| `low` | During the main run the node used on average under 70% of its CPU. |
| `busy` | During the main run the node used on average 70% to under 90% of its CPU. |
| `full` | During the main run the node used on average 90% or more of its CPU. |

## `position`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `below_rec` | Concurrency 4 is below concurrency 8, the lowest level that reached 90% of the peak. |
| `at_rec` | Concurrency 8 is the lowest level that reached 90% of the peak. |
| `past_rec` | Concurrency 12 is above concurrency 8, the lowest level that reached 90% of the peak. |
| `past_safe` | Concurrency 32 is above concurrency 16, the last step before throughput fell below 80% of the peak. |
| `open_below` | A sent rate of 1000 requests/s is below 90% of the ramp's peak (1150 requests/s). |
| `open_near` | A sent rate of 1100 requests/s is at least 90% of the ramp's peak (1150 requests/s), but below it. |
| `open_past` | **A sent rate of 1200 requests/s is at or above the ramp's peak (1150 requests/s).** |
| `above_peak` | **The main run served more than 1.1 times the ramp's peak (1150 requests/s).** |

## `notes_count`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `one` | 1 note: see Notes. |
| `several` | 3 notes: see Notes. |

## `cpu_source`

| Band | Sentence |
|---|---|
| `measured` | API node CPU is read by the test mode's collector (SSH, or Kubernetes metrics-server). |
| `estimated` | API node CPU was not measured (Black-box test mode): the CPU estimate in this section is the highest ramp throughput x the mean time of one request at concurrency 1 / the cores entered. |
| `not_measured` | API node CPU was not measured (Black-box test mode). |

## `ramp_stop`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `errors` | The ramp stopped at concurrency 32: that step had failed requests. |
| `generator_bound` | The ramp stopped at concurrency 32: in that step the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99). |
| `knee_confirmed` | The ramp stopped at concurrency 32: two or more steps after one step (the throughput knee) each served less than 10% more than it. |
| `knee_unconfirmed` | The ramp stopped at concurrency 32: a throughput knee was confirmed while the ramp ran, but it rests on steps that stalled (throughput below 80% of an earlier step while the measured API node CPU was under 30%). |
| `max_concurrency` | The ramp stopped at concurrency 32: it reached the maximum ramp concurrency. |

## `cpu_scale`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `node_cores` | 100% CPU is all of the host's cores. |
| `pod_limit` | 100% CPU is 2 cores, the pod's CPU limit. |
| `per_pod` | 100% CPU is 2 cores for each of the 3 pods. |
| `differs` | 100% CPU is not the same amount of CPU for every pod. |
| `no_limit` | No pod sets a CPU limit on every container. |

## `failed_peak`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | The ramp step with the most throughput had failed requests; the peak is the best step without them. |

## `generator_near_limit`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | The load generator used 80% or more of its CPU in at least one ramp step. |

## `generator_limiting`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | During the main run the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99). |

## `new_connections`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | More than 10% of the requests opened a new TCP connection. |

## `port_exhaustion`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Some failed requests reported "cannot assign requested address" or "address not available" (EADDRNOTAVAIL). |

## `retransmits`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | During the test, 0.5% or more of the load generator host's TCP packets were retransmitted. |

## `certificate_errors`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Some failed requests reported an SSL or certificate error. |

## `queue_full`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Some failed requests reported "queue is full". |

## `ramp_readings_missing`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | At least one ramp step had no CPU reading whose whole window lay inside it. |

## `main_readings_few`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Each node or pod had fewer than 3 CPU readings covering the main run alone. |

## `main_readings_none`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | No CPU reading covers the main run alone. |

## `start_left_out`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | CPU readings that cover time before the main run were left out of its figures. |

## `pauses_left_out`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | CPU readings from the pauses between the repeated runs were left out of the main run's figures. |

## `collector_errors`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | The SSH or Kubernetes collector reported errors while reading the API node; the macro log lists them under COLLECTOR ERRORS. |

## `uncapped_pods`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | At least one pod has a container without a CPU limit. The summary's CPU sentences leave such pods out. |
