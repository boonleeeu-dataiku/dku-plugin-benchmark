# Review of a real run: 0.10.0 (main bb51390), Kubernetes test mode, vegeta, no ramp

Run of 2026-12-16 06:11–06:14 UTC in Kubernetes test mode: one pod, metrics-server readings, vegeta, three main runs,
no ramp. Inputs: the macro log and the HTML report (kept outside the repository; they name the load balancer, the
cluster's API server, the namespace, the selector and the pod). The scrubbed capture is
[`tests/captures/real-k8s-vegeta-0.10.0.json`](../../tests/captures/real-k8s-vegeta-0.10.0.json) (the pod is `pod-1`;
it holds no host, address, namespace, selector, cluster or key). The SSH reviews are
[review-0.10.0-ssh-vegeta-run-4.md](../review-0.10.0-ssh-vegeta-run-4.md) and the earlier ones it links.

**Result: no faults in this run.** Every fact is in its band (a replay from the capture gives the logged verdict),
every sentence shown is true for every run in its band, every number goes through its unit's formatter, the section
is Notes everywhere, and the pod CPU is read, kept and judged as the code describes. One latent case was found by
reading the code, not in this run (finding 6): the CPU limit check is made once for all pods and containers, so a pod
without a CPU limit can be judged when another container or pod has one.

## The run

| Setting | Value |
|---|---|
| Plugin | 0.10.0 (Test conditions row and the capture's `plugin_version`); `BENCHMARK VERDICT` schema 4; capture schema 1 |
| Log | **Truncated**: it starts at 06:12:42, during main run 2. The `SETTINGS RECEIVED (plugin …)` line and run 1's summary line are not in it, so the version is confirmed from the report and the capture, not the log's first line. The bundle's commit cannot be read from either (both say only 0.10.0). |
| Test mode, generator | Kubernetes (metrics-server, 1 pod, CPU 2 cores: the limit, or the request when no limit is set); vegeta, closed loop, keep-alive on; `infer_utilization` off |
| Ramp | off |
| Main run | concurrency 32 for 60 s, 3 repeats, 5 s pause setting; no latency target |

| Main run | Window (s) | Requests/s | Total | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|---|---|
| 1 (planning run) | 4.14–64.15 | 1866.80 | 112028 | 4.37 | 80.20 | 88.50 | 201.16 |
| 2 | 71.23–131.24 | 2789.38 | 167396 | 3.75 | 53.22 | 74.15 | 88.38 |
| 3 | 139.23–199.24 | 2806.33 | 168408 | 3.58 | 71.58 | 74.06 | 81.01 |

No request failed. The pauses between runs lasted 7.08 s and 8.00 s (the 5 s setting plus starting the next run).

| Reading t (s) | Window began | Pod CPU % | Window (s) | Kept for the main run |
|---|---|---|---|---|
| −8.4 | −27.6 | 0.09 | 19.28 | no: before the run |
| 7.6 | −7.9 | 25.82 | 15.56 | no: window began before the run (`start_left_out`) |
| 38.6 | 7.4 | 99.84 | 31.20 | yes |
| 55.6 | 39.2 | 99.61 | 16.50 | yes |
| 65.6 | 54.9 | 77.02 | 10.77 | no: covers pause 1 |
| 79.6 | 66.1 | 65.41 | 13.53 | no: covers pause 1 |
| 98.6 | 79.9 | 99.24 | 18.78 | yes |
| 110.6 | 98.0 | 99.64 | 12.66 | yes |
| 122.6 | 111.1 | 99.27 | 11.52 | yes |
| 142.6 | 122.9 | 59.18 | 19.72 | no: covers pause 2 |
| 155.6 | 142.2 | 99.41 | 13.40 | yes |
| 170.6 | 156.0 | 99.88 | 14.64 | yes |
| 183.6 | 170.0 | 99.49 | 13.60 | yes |
| 203.6 | 183.8 | 73.58 | 19.84 | no: after the run |
| 216.6 | 203.8 | 0.05 | 12.81 | no: after the run |

8 readings kept, average 99.547%, peak 99.88%: the utilization table's 99.5% / 99.9% / 8 samples.

## 1. Bands (check 1)

`assess()` (main bb51390) was rerun on an `evidence()` rebuilt from the capture (collector `kubernetes`, the
readings, the main window, the pauses, the three runs; `pod_cpu_limit` True and `collector_cores` [2.0], which the
capture does not record but the logged `cpu_scale` `pod_limit` with `cores` 2.0 implies): all 29 facts give the
logged verdict's band and figures, the notes are the same, and `numbers` differs only in the pod's name (scrubbed).
`main_run_readings` keeps readings 2, 3, 6, 7, 8, 10, 11 and 12, as in the table above.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures; no delay shape (highest p99 88.5 ms). |
| `ramp`, `recommended`, `shape`, `cpu_at_peak`, `idle`, `position`, `ramp_stop` | `off`, `none`, `none`, `unknown`, `none`, `none`, `none` | No ramp. |
| `target` | `none_set` | Latency target 0. |
| `main_result` | `variable` | (2806.33 − 1866.80) / 2806.33 = 33.5% > 10%. |
| `main_failures` | `none` | 0 of 447832. |
| `main_cpu` | `full`, who "the pod" | 99.547% ≥ 90%, judged because `pod_cpu_limit` is True. With it False the replay gives `unknown` and `cpu_scale` `no_limit`, as it should. |
| `cpu_scale` | `pod_limit`, cores 2.0 | Kubernetes, a CPU limit seen, one pod. |
| `notes_count` | `several`, 2 | `start_left_out`, `pauses_left_out`. |
| `start_left_out`, `pauses_left_out` | `yes`, `yes` | Readings at 7.6 s (window from −7.9 s) and at 65.6, 79.6, 142.6 s. |
| `main_readings_few`, `main_readings_none` | `no`, `no` | 8 readings kept. |
| `cpu_source` | `measured` | metrics-server. |
| The other notes | `no` | No retransmits, new connections, generator limit (at most 7.0% of 8 cores), certificate errors or queue full. |

## 2. Sentences true for every run in their band (check 2)

The sentences shown: the `ramp` `off` sentence; `main_result` `variable` ("more than 10% apart, so one run is not a
reliable measure", from `STEADY_SPREAD`); `main_failures` `none`; `main_cpu` `full` ("During the main run the pod used
on average 90% or more of its CPU.", the band's range); `notes_count` `several`; `cpu_scale` `pod_limit`; the two
notes. Each states the band's definition, not this run's value, and holds for every run in its band. The verdict's
figures are raw (99.54730058125), not rounded toward 90.

## 3. One formatter per unit (check 3)

The report and the log (images, styles, JSON lines and URLs removed) hold no number with two or more decimals except
the plugin version "0.10". Requests/s whole (1867, 2789, 2806); ms one decimal below 100 (4.4, 80.2, 88.5, 1.0 ms for
a minimum of 0.98) and whole from 100 (201, 106 ms); CPU one decimal (99.5%, 99.9%, 7.0%, 4.7%); seconds one decimal
(60.0 s, 5.0 s); memory whole MiB (495, 496); cores as given ("2 cores").

## 4. Notes (check 4)

`<h2>Notes</h2>`; the summary says "2 notes: see Notes."; the log's text summary has a "Notes:" block with the same
two sentences. No "warning" in either file.

## 5. Ramp stop (check 5)

No ramp: `ramp_stop` `none`, no stop sentence; Test conditions says "disabled ('Run a concurrency ramp' is off)".

## 6. Kubernetes

- **How pod CPU is read.** `K8sCollector._poll` (`benchmark_collectors.py:356`) sums the containers' usage and
  divides by the pod's CPU, which `_open` (`:313–343`) sums per container as the limit, or the request when a
  container has no limit. One reading is kept per metrics-server timestamp; each keeps its own `window_s`. The main
  run keeps only readings whose window lies inside the run and touches no pause (`main_run_readings`,
  `benchmark_verdict.py:148`; `in_a_pause` uses the reading's own window). All of that matches this run, reading by
  reading.
- **Pods without a CPU limit.** `assess()` judges CPU only when `pod_cpu_limit` is True
  (`benchmark_verdict.py:432`); otherwise `main_cpu` and `cpu_at_peak` are `unknown` and `cpu_scale` is `no_limit`
  (checked by replay). Here a limit was seen; the readings never pass 100% (peak 99.88%), as a throttled pod's would.
  But see finding 6.
- **The busiest pod is the one named.** One pod: the summary says "the pod" (`_who`, `benchmark_verdict.py:336`)
  and the utilization table names it. With several pods `node_cpu` takes the busiest pod with enough readings and
  the sentence says "the busiest pod"; not exercised here.
- **K8s-only sentences.** `cpu_scale` `pod_limit`: "CPU is a share of the pod's CPU limit (a container without a
  limit counts its request): 100% = 2 cores." This defines the scale the collector uses, so it is true for every
  `pod_limit` run. The How-to-read line "Kubernetes CPU readings average a pod's use over metrics-server's window
  before each reading (usually about 15 s)" is hedged and true (here 10.8–31.2 s); "The main run's figures leave out
  readings whose window began before it" is what `main_run_readings` does.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | All 29 facts in the right band; replay from the capture equals the logged verdict. | Not a fault | – |
| 2 | Every sentence shown is true for its whole band; band ranges, not values; nothing rounded toward a band. | Not a fault | – |
| 3 | Every number through its unit's formatter. | Not a fault | – |
| 4 | Notes everywhere; summary counts 2 notes. | Not a fault | – |
| 5 | No ramp, no stop note; consistent. | Not a fault | – |
| 6 | **Latent, not in this run: the CPU limit check is one flag for all pods and containers.** `has_cpu_limit` becomes True when *any* container of *any* selected pod sets a CPU limit (`benchmark_collectors.py:337–338`), and the runnable ORs it over collectors (`runnable.py:417`). So a pod whose CPU is not capped (one of its containers, or a whole other pod, has no CPU limit) is still judged by `main_cpu` / `cpu_at_peak`, against a 100% that is its request (or, with no request either, 1 core: `cpu_pct = 100 × cores` at `:371`). That pod's fact can land in the wrong band (for example "90% or more of its CPU" for a pod that can use more). It needs a per-pod "every container has a CPU limit" check, and judging only pods that pass it. | Wrong band possible (latent) | `benchmark_collectors.py:330–343`, `runnable.py:417`, `benchmark_verdict.py:432` |
| 7 | The log is truncated (starts mid-run 2), so the plugin version comes from the report and capture. | Input, not code | – |
| 8 | Run 1 served 1867 requests/s while the pod was at 99.6–99.8% CPU; runs 2 and 3 served about 2800 at the same CPU. The first run after an idle pod costs more CPU per request; the `variable` band reports it correctly. | Observation only | – |
| 9 | The capture does not record whether a CPU limit was seen or each pod's CPU (`pod_cpu_limit`, `collector_cores`), nor `run_seconds` when the macro's config does not carry it, so a replay must infer them. | Optional | `benchmark_capture.py:23, 87` |

No plugin code was changed.
