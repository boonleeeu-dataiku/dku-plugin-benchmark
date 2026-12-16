# Review of a real run: 0.10.0, SSH test mode, vegeta

Run of 2026-12-16 02:24–02:26 UTC. Inputs: the macro log and the HTML report (kept outside the repository; they name
the target and hosts). The scrubbed capture is [`tests/captures/real-ssh-vegeta-0.10.0.json`](../../tests/captures/real-ssh-vegeta-0.10.0.json).
Checked against [the spec](../../docs/report-assessment-spec.md) sections 1, 3, 9 and 12 and [the catalogue](../../docs/report-wording.md).

**Result: no wrong band, no false sentence, no wrong figure. Under the section 9 rule this run changes no code.**

## The run

| Setting | Value |
|---|---|
| Plugin | 0.10.0 (`SETTINGS RECEIVED (plugin 0.10.0)`, capture `plugin_version` 0.10.0) |
| Verdict / capture schema | `BENCHMARK VERDICT` schema 4; `BENCHMARK CAPTURE` present, capture schema 1 |
| Test mode, generator | SSH, vegeta, closed loop (`loop_type` closed; the form's `target_rate` 2000 is ignored), keep-alive on |
| Main run | concurrency 32 for 30 s, 3 repeats, 5 s pause; no ramp; no latency target (`latency_target_ms` 0) |
| Load generator host | 8 cores |

| Run | Window (s, run clock) | Total | Done in 30 s | Requests/s | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|---|---|---|
| 1 | 3.918 – 33.931 | 3730 | 3697 | 123.23 | 163.85 | 721.06 | 939.60 | 2008.01 |
| 2 | 39.224 – 69.228 | 5047 | 5014 | 167.13 | 128.93 | 514.99 | 643.78 | 897.96 |
| 3 | 74.633 – 104.637 | 5682 | 5649 | 188.30 | 125.20 | 433.42 | 554.59 | 721.68 |

No failed requests. Node CPU (SSH, one host): 82 readings kept, average 99.903%, at most 100.0%.

## 1. Bands

`assess()` was rerun on an `evidence()` rebuilt from the capture (readings, main window, pauses, the three runs, the
planning run as `py_result`): every one of the 29 facts gives the same band and figures as the logged verdict. Each
was also checked by hand against the band edges:

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No ramp; planning run 0 of 3730 failed (≤ 1%). Delay check: CPU 99.9% ≥ 70% stops it; the shape also fails it (p99 939.6 ms < 1000 ms; mean 258.3 ms < 1.5 × p99). |
| `ramp` | `off` | No ramp steps. |
| `recommended`, `shape`, `idle`, `position` | `none` | No peak. |
| `cpu_at_peak` | `unknown` | No peak. |
| `target` | `none_set` | Target 0. |
| `main_result` | `variable` | Spread (188.30 − 123.23) / 188.30 = 34.55% > 10%. |
| `main_failures` | `none` | 0 failed over 14 459 requests. |
| `main_cpu` | `full` | 99.903% ≥ 90%; SSH, so judged. |
| `warnings_count` | `several` | 2 warnings. |
| `start_left_out` | `yes` | The reading at 4.17 s covers 2.97–4.17 s (span 1.2 s), from before the start at 3.918 s. |
| `pauses_left_out` | `yes` | Readings at 34.80–39.99 s and 69.74–75.00 s cover the two pauses. |
| `new_connections` | `no` | Keep-alive on, vegeta. |
| `generator_limiting`, `generator_near_limit` | `no` | `generator_bound` false in every run; generator CPU 0.43% of 8 cores; no ramp. |
| `main_readings_few`, `main_readings_none` | `no` | 82 readings ≥ 3. |
| `ramp_readings_missing`, `failed_peak` | `no` | No ramp. |
| `port_exhaustion`, `certificate_errors`, `queue_full` | `no` | No errors. |
| `retransmits` | `no` | No retransmit figure in this run. |
| `collector_errors` | `no` | None logged. |
| `cpu_source` | `measured` | SSH collector. |
| `ramp_stop` | `none` | No ramp. |
| `cpu_scale` | `node_cores` | SSH. |

## 2. Findings

| # | Finding | Evidence | Kind | Smallest fix |
|---|---|---|---|---|
| 1 | Every band is right. | `assess()` on the rebuilt evidence equals the logged verdict for all 29 facts; the hand check above agrees. | Not a fault | None |
| 2 | Every sentence printed is its band's catalogue sentence, filled correctly, in the HTML and in the log's summary alike. | `ramp` `off`; `main_result` `variable`: "3 runs at concurrency 32: 123 to 188 requests/s served, 34.6% apart … Figures from the worst run: p50 164 ms, p95 721 ms, p99 940 ms" (run 1: 123.23, 163.85, 721.06, 939.60; run 3: 188.30; spread 34.55); `main_failures` `none`; `main_cpu` `full`: "99% … (100% at most)"; "2 warnings"; `cpu_scale` `node_cores`; the two warnings. | Not a fault | None |
| 3 | Every sentence is true for this run. "One run is not a reliable measure" holds: the three runs served 123, 167 and 188 requests/s. "All or nearly all of it" holds at 99.9%. Both warnings name readings that were left out (13 readings inside the main run's span: 1 at the start, 12 in or just after the pauses). | Readings list in the capture. | Not a fault | None |
| 4 | The summary prints 99% where the utilization table prints 99.9 for the same average. | `node_cpu.avg` 99.903; `cpu` uses `pct_floor` (rounds down so a figure never reads as the next band); the table prints one decimal. Same figure, two precisions; the table's 82 samples are the same readings as the summary's. | Not a fault | None |
| 5 | Requests/s is not Requests / Wall time in the main run table (3730 / 30.19 s = 123.55, shown 123.23). | vegeta's throughput is the requests that finished within the 30 s attack (3697) / 30 s (F8, `run_vegeta`); total and wall time include the 33 still in flight at the deadline (33 in each run, with 32 workers). Matches the defined "how many answers the node returns per second". | Not a fault | None |
| 6 | The main runs' windows and the pauses line up with the readings. | Each window is 30.00 s from vegeta's first request (deadline), the pauses are 5.29 s and 5.41 s (5 s sleep plus decoding vegeta's results), `ab_end` 104.637 is run 3's deadline; reading spacing ~1.05 s against a 1.2 s span. | Not a fault | None |
| 7 | The load generator's CPU reads "0% of all 8 cores". | 0.43% (rusage of the finished vegeta child over the attack); about 0.03 cores for 123–188 requests/s with keep-alive is plausible for vegeta. `generator_bound` false. | Not a fault | None |
| 8 | `cpu_source` (`measured`) is not printed. | The spec places it in the ramp section (section 4), which is absent without a ramp; the utilization heading says "measured: ssh". | Not a fault (layout as specified) | None |
| 9 | The host stayed at 52–62% CPU through the whole second pause, with no load sent. | Readings 70.78–75.00 s: 52.4, 54.0, 58.7, 52.2, 62.0; after run 1 it fell to 3.4% by 38.93 s; after run 3 to 2.9%. The SSH figure is the whole host's CPU, so the `main_cpu` sentence stays true as measured. | Not a fault (observation only; no wording, per section 9) | None |
| 10 | "How to read this report" prints the ramp and Kubernetes paragraphs on a run with neither. | Fixed text; each paragraph is a definition that holds for any run. | Not a fault | None |

## 3. Recommendation

No code change from this run: no fact landed in the wrong band and no printed sentence is false. From this run's
side, 0.10.0 can be tagged.

Optional, not a fix: make the capture a snapshot fixture (`tests/fixtures/capture-ssh-vegeta.json` in `evidence()`
form, built as above: `samples` = readings, `ab_start`/`ab_end` = `main.start`/`main.end`, `pauses`, `py_result` =
`main`, `repeat` = `{"runs": main_runs}`, `target_rate` null as the loop is closed). It would be the only fixture with
vegeta repeats, SSH pauses and `main_cpu` `full`.
