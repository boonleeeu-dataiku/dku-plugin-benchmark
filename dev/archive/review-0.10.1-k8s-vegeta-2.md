# Review of a real run: rebuilt 0.10.1 (main 835b309), Kubernetes test mode, vegeta, no ramp

This run was made on 2026-12-16 between 07:51 and 07:54 UTC with the 0.10.1 bundle rebuilt from main 835b309, which
makes every report and log text state information only. It uses the same pod, endpoint and settings as the
[first 0.10.1 Kubernetes review](../review-0.10.1-k8s-vegeta.md): one pod, metrics-server readings, vegeta, and three
main runs at concurrency 32 for 60 s, with no ramp.

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the load
balancer, the cluster's API server, the namespace, the selector, the pod and the generator host. The scrubbed capture
is [`tests/captures/real-k8s-vegeta-0.10.1-2.json`](../../tests/captures/real-k8s-vegeta-0.10.1-2.json). In it the pod
is `pod-1`, `uncapped_pods` is `[]`, and there is no host, address, namespace, selector, cluster or key.

The rule applied (spec sections 1 and 13): every text states information only, with no explanation, consequence,
possibility, meaning or advice. A sentence that is false for part of its band is fixed by cutting the false part.

**Result: no findings. OK to tag v0.10.1.**

## The build

The plugin version is the same as the last run's (0.10.1), so the build was identified from its wording:

- Utilization: "100% CPU is 2 cores, the pod's CPU limit." (835b309's `cpu_scale` `pod_limit`). The earlier 0.10.1
  build printed "CPU is a share of the pod's CPU limit (a container without a limit counts its request): 100% = 2
  cores."
- `ramp` `off`: "No ramp was run." (the "so this is not a capacity test … Tick …" clause is gone).
- Legend: "for Kubernetes, only pods with a CPU limit on every container", and "Lagging" without "so …".

The log is **truncated again**. It starts at 07:52:55, during main run 2, so the `SETTINGS RECEIVED` line and run 1's
summary line are missing. The capture's `plugin_version` is 0.10.1.

## The run

| Main run | Requests/s | Total | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|---|
| 1 (planning run) | 2849.53 | 170994 | 3.66 | 71.46 | 73.80 | 84.35 |
| 2 | 2856.23 | 171396 | 3.75 | 60.55 | 64.66 | 73.71 |
| 3 | 2858.48 | 171542 | 3.73 | 51.99 | 72.56 | 104.09 |

No request failed. Run 1 is the planning run because, with no failures, the lowest throughput decides. The gaps
between runs were 8.17 s and 8.09 s.

| # | Reading t (s) | Window began | Pod CPU % | Kept |
|---|---|---|---|---|
| 0 | −5.1 | −24.4 | 0.19 | no: before the run |
| 1 | 11.9 | −5.3 | 50.72 | no: window began before the run (`start_left_out`) |
| 2 | 28.9 | 12.6 | 99.49 | yes |
| 3 | 54.9 | 28.5 | 99.49 | yes |
| 4 | 72.9 | 55.3 | 53.26 | no: covers pause 1 (64.14–72.30) |
| 5 | 87.9 | 72.7 | 99.68 | yes |
| 6 | 104.9 | 88.4 | 99.22 | yes |
| 7 | 131.9 | 104.3 | 97.89 | yes (it ends before pause 2 begins at 132.32) |
| 8 | 148.9 | 132.2 | 54.09 | no: covers pause 2 |
| 9 | 168.9 | 149.2 | 99.32 | yes |
| 10 | 190.9 | 168.9 | 99.65 | yes |
| 11 | 204.9 | 191.1 | 65.74 | no: after the run (end 200.42) |

7 readings are kept. They average 99.249% and peak at 99.68%, which matches the utilization table's 99.2% / 99.7% /
7 samples.

## 1. Bands (check 1)

I reran `assess()` (main 835b309) on an `evidence()` rebuilt from the capture. It used the readings, the window, the
pauses, the three runs, `collector_cores` [2.0], and the capture's own `pod_cpu_limit` True and `uncapped_pods` [].
All 30 facts give the logged verdict's band and figures, and the notes are the same. In `numbers`, the pod name
differs (it is scrubbed), and `node_cpu.avg` differs in its last floating-point digit. The text summary rendered from
the replay is identical, line for line, to the log's `BENCHMARK REPORT SUMMARY`.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures and no delay shape: the highest p99 is 73.8 ms. |
| `ramp`, `recommended`, `shape`, `cpu_at_peak`, `idle`, `position`, `ramp_stop` | `off`, `none`, `none`, `unknown`, `none`, `none`, `none` | There was no ramp. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `steady` | (2858.48 − 2849.53) / 2858.48 = 0.31%, which is at most 10%. |
| `main_failures` | `none` | 0 of 513932 requests failed. |
| `main_cpu` | `full`, who "the pod" | 99.249%, which is 90% or more. It comes from the one pod, which is capped. |
| `cpu_scale` | `pod_limit`, cores 2.0 | One pod with a CPU limit on every container. |
| `uncapped_pods` | `no` | `uncapped_pods` is empty. |
| `notes_count` | `several`, 2 | `start_left_out` and `pauses_left_out`. |
| `main_readings_few`, `main_readings_none` | `no`, `no` | 7 readings were kept. |
| `cpu_source` | `measured` | metrics-server. |
| The other notes | `no` | The generator used at most 7.2% of 8 cores. |

## 2. Sentences (check 2)

**The run's sentences.** Each one states its band's range or definition, and each is true for every run in that
band:

- "No ramp was run."
- "… within 10% of each other. Figures from the worst run: …" (`STEADY_SPREAD`)
- "No requests failed."
- "During the main run the pod used on average 90% or more of its CPU."
- "2 notes: see Notes."
- "100% CPU is 2 cores, the pod's CPU limit." The `pod_limit` band means one pod with a CPU limit on every container,
  so its 100% is the sum of those limits.
- The two notes.

None of them explains, gives a consequence or possibility, or advises. The figures are raw (99.24947267857142).

**The whole catalogue.** `docs/report-wording.md` (generated from `benchmark_wording.py` and `RAMP_STOP_TEXT`) holds
no "so", "may", "might", "can", "should", "which can", "means", "because", "usually" or advice verb.

The rewritten `cpu_scale` sentences are each true for their whole band:

- `node_cores`: "100% CPU is all of the host's cores."
- `per_pod`: "… for each of the {pods} pods". This is the scale each pod's % is computed on.
- `differs`: "not the same amount of CPU for every pod". This now includes a pod with neither a limit nor a request,
  which was review 0.10.1 finding 7.
- `no_limit`: "No pod sets a CPU limit on every container." This was review 0.10.1 finding 6.

Both earlier false sentences are cut.

**The legend.** Every line states a definition or what the report does:

- The CPU line ("… the busiest one's; for Kubernetes, only pods with a CPU limit on every container") matches
  `_busiest_cpu` and `step_node_cpu`, which take the busiest pod, and the `judged_*` evidence.
- "(usually about 15 s)" describes metrics-server's window. It is not a possibility clause. In this run the windows
  were 13.8–27.7 s.

**The log.** The text summary, `MAIN RUN … BENCHMARK SUMMARY`, `WORST OF 3 RUNS`, `BENCHMARK VERDICT` and `CAPTURE`
lines state values only. The log's `logger.info`/`warning` strings in `runnable.py` hold no explanation or advice.

## 3. Formatters (check 3)

I scanned the report and the log, with the images, styles, JSON lines and URLs removed, for numbers with two or more
decimals. The only match is the "0.10" of "0.10.1".

- **rps:** whole (2850, 2856, 2858).
- **ms:** one decimal below 100 ms (0.9, 3.7, 71.5, 84.3 ms) and whole from 100 ms (104 ms).
- **CPU:** one decimal (99.2%, 99.7%, 7.1%).
- **Seconds:** one decimal (60.0 s, 5.0 s). **Memory:** whole MiB (656, 657). **Cores:** "2 cores".

## 4. Notes (check 4)

The section heading is `<h2>Notes</h2>`. The summary says "2 notes: see Notes.", and the log's text summary has a
"Notes:" block with the same two sentences. "Warning" appears nowhere.

## 5. Ramp stop (check 5)

There was no ramp: `ramp_stop` is `none`, and Test conditions says "disabled".

## 6. The CPU-limit check (check 6)

The capture gives `pod_cpu_limit` True and `uncapped_pods` [] for one pod. With one pod these two must agree
(`has_cpu_limit = len(uncapped_pods) < len(pods)`, `benchmark_collectors.py:344`), and they do.

Neither file prints each container's limits:

- The truncated log has no pod-list call.
- Test conditions shows "CPU 2 cores per pod (1 pod; the limit, or the request when no limit is set)".
- The utilization table shows usage only.

The readings are consistent with a 2-core cap. Across this run's 7 kept readings and the two earlier Kubernetes runs'
16, the saturated pod stayed between 97.89% and 99.88% and never passed 100%. Confirming every container outright
needs the pod spec (`kubectl get pod … -o jsonpath='{.spec.containers[*].resources.limits.cpu}'`).

Finding 8 of the [first 0.10.1 review](../review-0.10.1-k8s-vegeta.md) (uncapped pods' CPU in the delay check and the
stalled-step marking) is not hit. No pod is uncapped, and there is no ramp.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | All 30 facts are in the right band. The replay equals the logged verdict, and its text summary equals the log's. | Not a fault | – |
| 2 | Every sentence in the report, the log and the catalogue is true for its whole band and states information only. Both earlier false `cpu_scale` sentences are cut. | Not a fault | – |
| 3 | Every number goes through its unit's formatter. | Not a fault | – |
| 4 | The section is called Notes everywhere, and the summary counts 2 notes. | Not a fault | – |
| 5 | No ramp ran, so there is no stop note. | Not a fault | – |
| 6 | `pod_cpu_limit` True and `uncapped_pods` [] agree, and the readings fit a capped pod. The files cannot show each container. | Not a fault | – |
| 7 | Outside the report and log: the macro's refusal messages, raised before anything is sent, still give reasons and advice ("…, so fast steps end early …", "Choose …", "Enter …", "leave it empty for …"). None of them appeared in this run. If the rule covers them, the parts to cut are the "so …" clause and the advice sentences. | Scope question for the user | `runnable.py:39–46, 117–118, 121–122, 128` |
| 8 | The log is truncated, so the build was identified from the wording and the capture. | Input, not code | – |
| 9 | Test conditions says "5.0 s pause between runs", which is the setting. The measured gaps between runs (from one run's end to the next run's start) were 8.17 s and 8.09 s. | Observation only | – |

No plugin code was changed.
