[Docs index](README.md)

# Report wording catalogue

Every sentence the report can print, one per band of each fact, filled with example figures. Generated from `python-lib/benchmark_wording.py` by `tests/test_wording.py` (run it with `UPDATE_CATALOGUE=1` after a wording change); do not edit by hand. The facts and their bands are in the [spec](report-assessment-spec.md#3-facts-and-bands).

## `validity`

| Band | Sentence |
|---|---|
| `usable` | *(empty)* |
| `inconclusive` | **Results inconclusive.** Some requests took far longer than most, so these figures may describe those delays rather than what the endpoint can handle. Use them as a reference only. |
| `unusable` | **Results not usable.** More than 1% of the requests failed in every ramp step, or in the main run without a ramp, so the report gives no capacity figures. The failed requests are listed in the main run section. |

## `ramp`

| Band | Sentence |
|---|---|
| `off` | **No ramp was run,** so this is not a capacity test: there is no peak, recommended level or safe ceiling. Tick "Run a concurrency ramp" to get them. |
| `slow` | **The ramp found no peak:** fewer than 2 steps gave usable results, and in some steps requests took longer than the step itself. Use longer ramp steps. |
| `too_few` | **The ramp found no peak:** fewer than 2 steps gave usable results. |
| `stalled` | **The ramp found no peak:** throughput fell below 80% of an earlier step while the measured CPU of the node was under 30%. The best step was concurrency 8: 720 requests/s. |
| `generator_limited` | **The ramp found no peak:** the load generator became saturated, so the ramp stopped. The best step was concurrency 8: 720 requests/s. |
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
| `rising` | Throughput was still rising at the highest level tested (concurrency 64), so the limit may be higher. |
| `flattened` | Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to concurrency 64. |
| `degraded` | **Safe ceiling: concurrency 16.** At concurrency 32, throughput fell below 80% of the peak. |

## `cpu_at_peak`

| Band | Sentence |
|---|---|
| `unknown` | *(empty)* |
| `low` | At the peak the node used under 70% of its CPU, so it had CPU to spare. |
| `busy` | At the peak the node used 70% to under 90% of its CPU: busy, but not full. |
| `full` | At the peak the node used 90% or more of its CPU: all or nearly all of it. |

## `idle`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `measured` | One request at a time took 4.5 ms (median) and 5.0 ms (mean). |

## `target`

| Band | Sentence |
|---|---|
| `none_set` | *(empty)* |
| `met_all` | Latency target (p95 response time of 50 ms): met at every level tested. |
| `best_level` | Latency target (p95 response time of 50 ms): met at concurrency 1, 2, 4 and 8, not at 16 and 32. The most throughput within it was 1100 requests/s, at concurrency 8. |
| `met_none` | Latency target (p95 response time of 50 ms): not met at any level tested. |
| `not_measured` | Latency target (p95 response time of 50 ms): that percentile was not measured. |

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
| `low` | During the main run the node used on average under 70% of its CPU, so it had CPU to spare. |
| `busy` | During the main run the node used on average 70% to under 90% of its CPU: busy, but not full. |
| `full` | During the main run the node used on average 90% or more of its CPU: all or nearly all of it. |

## `position`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `below_rec` | Concurrency 4 is below the recommended concurrency (8). |
| `at_rec` | Concurrency 8 is the recommended concurrency. |
| `past_rec` | Concurrency 12 is above the recommended concurrency (8). |
| `past_safe` | **Concurrency 32 is above the safe ceiling (16).** |
| `open_below` | A sent rate of 1000 requests/s is below 90% of the ramp's peak (1150 requests/s). |
| `open_near` | A sent rate of 1100 requests/s is within 10% of the ramp's peak (1150 requests/s). |
| `open_past` | **A sent rate of 1200 requests/s is at or above the ramp's peak (1150 requests/s).** |
| `above_peak` | **The main run served more than the ramp's peak (1150 requests/s),** so that peak understates what the endpoint can serve. |

## `warnings_count`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `one` | 1 warning: see Warnings. |
| `several` | 3 warnings: see Warnings. |

## `cpu_source`

| Band | Sentence |
|---|---|
| `measured` | API node CPU was measured by the test mode's collector (SSH, or Kubernetes metrics-server). |
| `estimated` | API node CPU was not measured (Black-box test mode): the estimate below is throughput x the time of one request at concurrency 1 / the cores entered, so it counts waiting as CPU and may read high. |
| `not_measured` | API node CPU was not measured (Black-box test mode), so the report gives no API node CPU figures. |

## `ramp_stop`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `errors` | The ramp stopped at concurrency 32: a step had failed requests, so higher concurrency was not tried (see the failed column). |
| `generator_bound` | The ramp stopped at concurrency 32: the load generator became saturated, so higher concurrency would only measure the generator. |
| `knee_confirmed` | The ramp stopped at concurrency 32: the throughput knee was confirmed by two later steps that did not scale (flat or lower). |
| `knee_unconfirmed` | The ramp stopped at concurrency 32: the steps after the throughput drop stalled (the node was not busy), so no knee was confirmed; repeat the ramp. |
| `max_concurrency` | The ramp stopped at concurrency 32: the maximum ramp concurrency was reached without confirming a knee (raise it, or the server may scale further). |

## `cpu_scale`

| Band | Sentence |
|---|---|
| `none` | *(empty)* |
| `node_cores` | CPU is the whole host's use of all its cores: 100% means every core was busy. |
| `pod_limit` | CPU is a share of the pod's CPU limit: 100% = 2 cores. |
| `per_pod` | CPU is a share of each pod's own CPU limit: 100% = 2 cores, the limit of one pod (3 pods). |
| `differs` | CPU is a share of each pod's own CPU limit, which differs between pods: 100% is the limit of the pod in that row. |
| `no_limit` | The pods have no CPU limit, so CPU can pass 100% (100% is a pod's CPU request, or one core without a request), and the report does not say how full their CPU was. |

## `failed_peak`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | The ramp step with the most throughput had failed requests, so the peak is the best step without them. |

## `generator_near_limit`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | The load generator used 80% or more of its CPU in some ramp steps, so those steps may understate the endpoint. |

## `generator_limiting`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | The load generator was saturated during the main run, so the main run's figures may understate the endpoint. |

## `new_connections`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Most or all requests opened a new TCP connection, so their response times include connection setup. |

## `port_exhaustion`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Some requests failed because the load generator host ran out of local ports. |

## `retransmits`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | During the test, 0.5% or more of the load generator host's TCP packets were retransmitted. |

## `certificate_errors`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Some requests failed with SSL or certificate errors. |

## `queue_full`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | The API node rejected some requests with "Request queue is full". |

## `ramp_readings_missing`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Some ramp steps had no CPU reading whose window lay inside the step: their CPU is shown as n/a or marked lagging in the ramp table. |

## `main_readings_few`

| Band | Sentence |
|---|---|
| `no` | *(empty)* |
| `yes` | Fewer than 3 CPU readings cover the main run alone. A longer main run gives more. |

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
| `yes` | The SSH or Kubernetes collector reported errors; they are in the macro log. |
