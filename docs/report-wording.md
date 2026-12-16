[Docs index](README.md)

# Report wording catalogue

Every sentence the report can print, one per band of each fact, filled with example figures. Generated from `python-lib/benchmark_wording.py` by `tests/test_wording.py` (run it with `UPDATE_CATALOGUE=1` after a wording change); do not edit by hand. The facts and their bands are in the [spec](report-assessment-spec.md#3-facts-and-bands).

## `validity`

| Band | Sentence |
|---|---|
| `usable` | *(empty)* |
| `inconclusive` | **Results inconclusive.** Some requests took far longer than most, so these figures may describe those delays rather than what the endpoint can handle. Use them as a reference only. |
| `unusable` | **Results not usable.** More than 1% of the requests failed in every ramp step or, without a ramp, in at least one main run, so the report gives no capacity figures. The failed requests are listed in the main run section. |

## `ramp`

| Band | Sentence |
|---|---|
| `off` | **No ramp was run,** so this is not a capacity test: there is no peak, recommended level or safe ceiling. Tick "Run a concurrency ramp" to get them. |
| `slow` | **The ramp found no peak:** fewer than 2 steps gave usable results, and in at least one step requests took longer than the step itself. Use longer ramp steps. |
| `too_few` | **The ramp found no peak:** fewer than 2 steps gave usable results. |
| `stalled` | **The ramp found no peak:** throughput fell below 80% of an earlier step while the measured CPU of the node was under 30%. The best step was concurrency 8: 720 requests/s. |
| `generator_limited` | **The ramp found no peak:** in the last ramp step the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99). The best step was concurrency 8: 720 requests/s. |
| `found` | **Peak: 1150 requests/s at concurrency 16** (p50 13.0 ms, p95 60.2 ms, p99 90.1 ms). |

## `recommended`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `found` | **Recommended concurrency: 8**, the lowest level that reached 90% of the peak: 1100 requests/s (p50 6.8 ms, p95 9.5 ms, p99 14.2 ms). |

## `shape`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `rising` | Throughput was highest at concurrency 64, the highest level with a measured throughput, so the limit may be higher. |
| `flattened` | Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to concurrency 64. |
| `degraded` | **Safe ceiling: concurrency 16.** At concurrency 32, throughput fell below 80% of the peak. |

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
| `steady` | **3 runs at concurrency 32:** 1080 to 1150 requests/s served, within 10% of each other. Figures from the worst run: p50 6.9 ms, p95 9.6 ms, p99 14.0 ms. |
| `variable` | **3 runs at concurrency 32:** 900 to 1150 requests/s served, more than 10% apart, so one run is not a reliable measure. Figures from the worst run: p50 6.9 ms, p95 9.6 ms, p99 14.0 ms. |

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
| `below_rec` | Concurrency 4 is below the recommended concurrency (8). |
| `at_rec` | Concurrency 8 is the recommended concurrency. |
| `past_rec` | Concurrency 12 is above the recommended concurrency (8). |
| `past_safe` | **Concurrency 32 is above the safe ceiling (16).** |
| `open_below` | A sent rate of 1000 requests/s is below 90% of the ramp's peak (1150 requests/s). |
| `open_near` | A sent rate of 1100 requests/s is at least 90% of the ramp's peak (1150 requests/s), but below it. |
| `open_past` | **A sent rate of 1200 requests/s is at or above the ramp's peak (1150 requests/s).** |
| `above_peak` | **The main run served more than 1.1 times the ramp's peak (1150 requests/s),** so that peak understates what the endpoint can serve. |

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
| `estimated` | API node CPU was not measured (Black-box test mode): the CPU estimate in this section is the highest ramp throughput x the mean time of one request at concurrency 1 / the cores entered, so it counts waiting as CPU and may read high. |
| `not_measured` | API node CPU was not measured (Black-box test mode), so the report gives no API node CPU figures. |

## `ramp_stop`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `errors` | The ramp stopped at concurrency 32: that step had failed requests, so higher concurrency was not tried. |
| `generator_bound` | The ramp stopped at concurrency 32: in that step the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99), so higher concurrency was not tried. |
| `knee_confirmed` | The ramp stopped at concurrency 32: two or more steps after one step (the throughput knee) each served less than 10% more than it. |
| `knee_unconfirmed` | The ramp stopped at concurrency 32: a throughput knee was confirmed while the ramp ran, but it rests on steps that stalled (throughput below 80% of an earlier step while the measured API node CPU was under 30%). |
| `max_concurrency` | The ramp stopped at concurrency 32: it reached the maximum ramp concurrency. Raise "Ramp: maximum concurrency" to test higher levels. |

## `cpu_scale`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `node_cores` | CPU is the whole host's use of all its cores: 100% means every core was busy. |
| `pod_limit` | CPU is a share of the pod's CPU limit (a container without a limit counts its request): 100% = 2 cores. |
| `per_pod` | CPU is a share of each pod's own CPU limit (a container without a limit counts its request): 100% = 2 cores, the limit of one pod (3 pods). |
| `differs` | CPU is a share of each pod's own CPU limit (a container without a limit counts its request), which differs between pods: 100% is the limit of the pod in that row. |
| `no_limit` | No pod sets a CPU limit on every container, so CPU can pass 100% (100% is a pod's CPU request, or one core without a request), and the report does not say how full the pods' CPU was. |

## `failed_peak`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | The ramp step with the most throughput had failed requests, so the peak is the best step without them. |

## `generator_near_limit`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | The load generator used 80% or more of its CPU in at least one ramp step, so the steps where it did may understate the endpoint. |

## `generator_limiting`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | During the main run the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99), so the main run's figures may understate the endpoint. |

## `new_connections`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | More than 10% of the requests opened a new TCP connection, so those requests' response times include connection setup. |

## `port_exhaustion`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Some failed requests reported "cannot assign requested address" or "address not available" (EADDRNOTAVAIL), which can mean the load generator host ran out of local ports. |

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
| `yes` | At least one ramp step had no CPU reading whose whole window lay inside it: its CPU is n/a, or includes load from before the step. |

## `main_readings_few`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Each node or pod had fewer than 3 CPU readings covering the main run alone. A longer main run gives more. |

## `main_readings_none`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | No CPU reading covers the main run alone, so the report gives no CPU figure for it. A longer main run gives more. |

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
| `yes` | At least one pod has a container without a CPU limit, so its CPU can pass 100%. The summary's CPU sentences leave such pods out. |
