# Review of a real run: 0.10.1 (main 7f04c80), Kubernetes test mode, vegeta, no ramp

This run was made on 2026-12-16 between 07:02 and 07:05 UTC, with the 0.10.1 bundle. 0.10.1 judges Kubernetes CPU
only for pods that set a CPU limit on every container. The setup is one pod with metrics-server readings, vegeta, and
three main runs at concurrency 32 for 60 s, with no ramp. It is the same pod and endpoint as the
[0.10.0 Kubernetes review](archive/review-0.10.0-k8s-vegeta.md).

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the load
balancer, the cluster's API server, the namespace, the selector and the pod. The scrubbed capture is
[`tests/captures/real-k8s-vegeta-0.10.1.json`](../tests/captures/real-k8s-vegeta-0.10.1.json). In it the pod is
`pod-1`, `uncapped_pods` is `[]`, and there is no host, address, namespace, selector, cluster or key.

**Result: this run has no faults.** Every fact is in its band, and a replay with the capture's own `pod_cpu_limit` and
`uncapped_pods` gives the logged verdict. No pod was left out. The report's text is word for word what 0.10.0's code
gives for the same evidence, and the only addition is the `uncapped_pods` `no` fact.

**One finding in the fix itself, by reading the code and replaying it (not in this run):** 0.10.1 widened the
`no_limit` band to pods where some containers set a CPU limit and others don't. Its sentence is false for those pods
(finding 6). Findings 7 and 8 are latent cases of the same kind, left from 0.10.0.

## The run

| Setting | Value |
|---|---|
| Plugin | 0.10.1: the capture's `plugin_version` and the Test conditions row; `plugin.json` at 7f04c80 says 0.10.1. `BENCHMARK VERDICT` schema 4, capture schema 1, now with `pod_cpu_limit` True and `uncapped_pods` []. |
| Log | **Truncated again.** It starts at 07:03:33, during main run 2, so the `SETTINGS RECEIVED (plugin …)` line, the pod-list call and run 1's summary line are missing. The version therefore comes from the capture and the report. Neither records the commit. |
| Test mode, generator | Kubernetes (metrics-server, 1 pod, "CPU 2 cores per pod … the limit, or the request when no limit is set"); vegeta, closed loop, keep-alive on |
| Main run | concurrency 32 for 60 s, 3 repeats, 5 s pause setting (the actual gaps were 8.29 s and 8.14 s); no ramp, no latency target |

| Main run | Requests/s | Total | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|---|
| 1 | 2856.43 | 171419 | 3.64 | 62.03 | 64.46 | 78.28 |
| 2 (planning run) | 2856.08 | 171398 | 3.74 | 66.00 | 68.96 | 83.26 |
| 3 | 2860.13 | 171636 | 3.71 | 52.20 | 72.96 | 98.87 |

No request failed. Run 2 is the planning run: none failed, so the lowest throughput decides, and 2856.08 is below
2856.43. Both rows print 2856.

For the main run, 8 metrics-server readings were kept, at 31.9, 46.9, 63.9, 108.9, 119.9, 161.9, 178.9 and 189.9 s.
They average 99.417% and peak at 99.73%, which is the utilization table's 99.4% / 99.7% / 8. The other readings were
left out for these reasons:

- The reading at 15.9 s has a window from −0.2 s, before the run began at 4.14 s (`start_left_out`).
- The readings at 93.9, 136.9 and 150.9 s cover a pause (`pauses_left_out`).
- The readings at −18.1, −0.1 and 206.9 s lie outside the run.

Run 1 was not slower this time (in 0.10.0 it was 1867 against about 2800): the pod was already warm.

## 1. Bands (check 1)

I reran `assess()` (main 7f04c80) on an `evidence()` rebuilt from the capture. It used the readings, the window, the
pauses, the three runs, `collector_cores` [2.0], and **the capture's own `pod_cpu_limit` True and `uncapped_pods`
[]**, so nothing was inferred. All 30 facts give the logged verdict's band and figures, and the notes are the same.
In `numbers`, the pod name differs (it is scrubbed), and `node_cpu.avg` differs in its last digit of floating point
(99.41695475625001 against …625).

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures and no delay shape: the highest p99 is 73.0 ms. |
| `ramp`, `recommended`, `shape`, `cpu_at_peak`, `idle`, `position`, `ramp_stop` | `off`, `none`, `none`, `unknown`, `none`, `none`, `none` | There was no ramp. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `steady` | (2860.13 − 2856.08) / 2860.13 = 0.14%, which is at most 10%. |
| `main_failures` | `none` | 0 of 514453 requests failed. |
| `main_cpu` | `full`, who "the pod" | 99.417%, which is 90% or more. It is judged because `pod_cpu_limit` is True, and the pod is named plainly because no pod was left out. |
| `cpu_scale` | `pod_limit`, cores 2.0 | Kubernetes, one pod, fully capped. |
| `uncapped_pods` (new) | `no` | `uncapped_pods` is empty. |
| `notes_count` | `several`, 2 | `start_left_out` and `pauses_left_out`. |
| `start_left_out`, `pauses_left_out` | `yes`, `yes` | See the readings above. |
| `cpu_source` | `measured` | metrics-server. |
| The other notes | `no` | The generator used at most 7.2% of 8 cores, with no retransmits, new connections, certificate errors or queue full. |

## 2. Sentences (check 2)

The sentences shown are the same as in the 0.10.0 Kubernetes run, apart from `main_result` now being `steady`
("within 10% of each other", the same as `STEADY_SPREAD`). Each one states its band's range or definition, not a
measured value, and holds for every run in its band. The figures stay raw (99.41695475625). The cases where that
fails, which this run does not reach, are findings 6 and 7.

## 3. Formatters (check 3)

I scanned the report and the log, with the images, styles, JSON lines and URLs removed, for numbers with two or more
decimals. The only match is the "0.10" of "0.10.1".

- **rps:** whole (2856, 2860).
- **ms:** one decimal below 100 ms (0.9, 3.7, 66.0, 69.0, 98.9 ms).
- **CPU:** one decimal (99.4%, 99.7%, 7.2%).
- **Seconds:** one decimal (60.0 s, 5.0 s). **Memory:** whole MiB (655, 656). **Cores:** "2 cores".

## 4. Notes (check 4)

The section heading is `<h2>Notes</h2>`. The summary says "2 notes: see Notes.", and the log's text summary has a
"Notes:" block with the same two sentences. "Warning" appears nowhere. The `uncapped_pods` note does not appear,
which is right: its band is `no`.

## 5. Ramp stop (check 5)

There was no ramp: `ramp_stop` is `none`, and Test conditions says "disabled".

## 6. The 0.10.1 fix against this run

- **Is `pod_cpu_limit` right?** True, with `uncapped_pods` [], for one pod. With one pod these two must agree, and
  they do (`has_cpu_limit = len(uncapped_pods) < len(pods)`, `benchmark_collectors.py:344`). The log and the report
  cannot confirm it directly. The truncated log has no pod-list call, and neither file prints each container's
  limits: Test conditions says only "CPU 2 cores per pod (… the limit, or the request when no limit is set)". The
  readings are consistent with a 2-core cap: in both Kubernetes runs, 16 readings at saturation all stayed between
  99.05% and 99.88% and never passed 100%. To confirm it outright, the user can read the pod's
  `spec.containers[*].resources.limits.cpu` with kubectl.
- **Is `uncapped_pods` right?** Yes, by the same reasoning: [] with `pod_cpu_limit` True.
- **No pod was left out.** I replayed the same evidence through 0.10.0's code (bb51390) and 0.10.1's (7f04c80), then
  compared `render_text(compose(assess(ev)))`. The two texts are **identical**. The facts are the same apart from the
  new `uncapped_pods` `no`.
- **The left-out path, exercised on this capture.** I added a synthetic second pod (pod-1's readings × 1.6, so above
  100%) and replayed four cases:

  | Case | Result | Right? |
  |---|---|---|
  | pod-2 uncapped | `main_cpu` came from pod-1 only ("the pod with a CPU limit on every container used on average 90% or more of its CPU."), and the `uncapped_pods` note appeared | Yes |
  | every pod uncapped | `main_cpu` `unknown`, `cpu_scale` `no_limit`, and no `uncapped_pods` note (the `no_limit` sentence says it instead) | Yes |
  | pod-2 capped and busier | judged on pod-2 as "the busiest pod" | Yes |

  The fourth case, pod-2 uncapped with no request, is finding 7.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | All 30 facts are in the right band. The replay uses the capture's own `pod_cpu_limit` and `uncapped_pods` and equals the logged verdict. | Not a fault | – |
| 2 | Every sentence shown is true for every run in its band and states band ranges, with nothing rounded toward a band. | Not a fault | – |
| 3 | Every number goes through its unit's formatter. | Not a fault | – |
| 4 | The section is called Notes everywhere, and the summary counts 2 notes. | Not a fault | – |
| 5 | No ramp ran, so there is no stop note. | Not a fault | – |
| 6 | **The `cpu_scale` `no_limit` sentence is false for part of its band, which 0.10.1 widened.** The band now includes a pod where some containers set a CPU limit and others only a request. The new test does exactly this: `{"p2": [capped, sidecar]}` gives `not has_cpu_limit` (`tests/test_collectors.py:369`). That pod's 100% is the sum of each container's limit, or its request where it has none (`_open`, `benchmark_collectors.py:338`): 1 + 0.1 = 1.1 cores in the test. The sentence says "100% is a pod's CPU request, or one core without a request", and the request (0.6) is not 1.1. A wording true for the whole band would state the rule the collector applies, for example "100% is the sum of each container's CPU limit, or its request when it has no limit, or one core when the pod sets neither". | **False sentence** (latent; this run is `pod_limit`) | `benchmark_wording.py:119` (`cpu_scale` `no_limit`) |
| 7 | **`cpu_scale` `differs` is false for a pod that sets neither a limit nor a request** in any container, next to a capped pod. That pod's `pod_cores` entry is 0.0 and its CPU % is cores used × 100 (`benchmark_collectors.py:375`), so its 100% is one core. The sentence says "100% is the limit of the pod in that row". This was already the case in 0.10.0. | False sentence (latent) | `benchmark_verdict.py` `cpu_scale_band`; `benchmark_wording.py` `cpu_scale` `differs` |
| 8 | **The CPU of uncapped pods still decides two other facts.** The delay check's "the node was busy" test uses `main_node_cpu`, which is the busiest of *all* pods (`benchmark_verdict.py:150` and `:466` → `has_connection_delays`, 70% threshold). Stalled-step marking uses each step's CPU over all pods (`runnable.py` `step_node_cpu` → `mark_stalled_steps`, `benchmark_collectors.py:447`, 30% threshold). An uncapped pod's % is measured against its request, so it can set `validity` or `ramp` `stalled` wrongly. The `uncapped_pods` note ("The summary's CPU sentences leave such pods out") is still true, because these are not CPU sentences. This was already the case in 0.10.0, for `no_limit` runs too. | Wrong band possible (latent) | `benchmark_verdict.py:150, 466`; `runnable.py:351–356`; `benchmark_collectors.py:447` |
| 9 | The log is truncated, so the version and limits come from the capture and the report. Neither file shows which containers set a CPU limit: `limits_text` prints only the sum. | Input; optional | `benchmark_collectors.py` `limits_text` |
| 10 | `numbers.node_cpu` in the verdict is still the busiest of all pods, uncapped ones included, while `main_cpu` uses `judged_cpu`. Nothing prints it, but a reader of the log's VERDICT could take it for the judged figure. | Observation only | `benchmark_verdict.py:584` |

No plugin code was changed.
