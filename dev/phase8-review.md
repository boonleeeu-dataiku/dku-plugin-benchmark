# Phase 8 review: what each fix changes in the report

Phase 8 of the [test plan](../tests/TEST_PLAN.md), done on 2026-12-13. Local commits on top of 0.8.0 (`9599fbc`), **not pushed, not released**: you review every report change first.

Each section gives the commit, what changed, and the report text before and after. "Before" is the report of 0.8.0, "after" is the report at the end of phase 8 (so a later fix can show in an earlier fault's excerpt; where it does, the excerpt says so). Excerpts come from the snapshots where one changed, and otherwise from the fault's own simulated case. Lines starting `-` were removed, `+` added; `...` marks lines left out.

Questions for you are marked **Question**. Each is a choice I made where the docs did not settle the answer; I took the most conservative one and kept going. You answered the seven put to you on 2026-12-13 ("Yes, as recommended"); each carries its **Answer**, and the one that changed the plugin is under "Answers applied" at the end. Questions not put to you stay as built and say so.

## Commits

| Commit | Fault |
|---|---|
| `e506cd7` | F14: each metrics-server reading judged by its own window (and F25 recorded) |
| `50f4eb8` | F8: vegeta's throughput leaves out the wait for its last responses |
| `cb092a8` | F14 wording: the notes and docs speak of each reading's own window |
| `9305c93` | F10: an SSH ramp step leaves out the reading begun in the step before |
| `f18d618` | F18: Apache Bench's mean time per request leaves out unanswered requests |
| `254bc50` | F24: a step whose requests outlast it is marked and not used; a peak needs two usable steps |
| `e17a285` | F4: the no-CPU-reading note suggests a step the run accepts |
| `88547ec` | F5, F13: the too-few-readings note (one sentence holds both) |
| `d2d77bd` | F9, F21, F25: one reading selection for the log, the summary and the table |
| `9d60cc4` | F17: the capacity summary gives a Python or vegeta main run's failures |
| `d5deca0` | F6: a failure share is never "0.0%" |
| `ddc3bf6` | F15: a vegeta error label names the error, not the URL |
| `e03e87b` | F20: "concurrent request" is singular for 1 alone |
| `88c57dd` | Capture block: `BENCHMARK CAPTURE` in the macro log |
| docs commit | Test plan faults table and status, `report-verdict.md` as built, this file (with a changelog draft), Layer C check for F24 |

No known fault is left: `KNOWN_FAULTS` in `tests/report_rules.py` and the list in `tests/test_known_faults.py` are empty.

---

## Measurement faults

### F14: every metrics-server reading taken to average 15 s

Commits `e506cd7` and `cb092a8` (wording).

**What changed.** `K8sCollector` keeps each reading's own `window` (`window_s`, parsed by `bc.parse_go_duration`). `bc.reading_start()` gives where a reading's window began, its own or the 15 s default. A ramp step's settled readings, the readings left out at the start of the main run and those that reach into a pause all use it. The ramp note now says "metrics-server's window before it (usually about 15 s)" and "readings whose window lies inside their step", and `docs/test-modes.md` speaks of each reading's own window.

The F14 case: Kubernetes, windows of 25 to 33 s (as Layer C saw in `kind`), concurrency 1, 2000 requests. With a long window a reading counted as settled could still include the step before:

```
-- API node CPU at 4 concurrent requests (measured): about 95% on average, peak 99%.
+- API node CPU at 4 concurrent requests (measured): about 99% on average, peak 99%.
 ...
-1 | 25 | ... | 26% (peak 26%) | 3 | |
-2 | 50 | ... | 50% (peak 50%) | 2 | |
-4 | 100 | ... | 95% (peak 99%) | 3 | peak, recommended |
+1 | 25 | ... | 26% (peak 26%) | 2 | |
+2 | 50 | ... | 50% (peak 50%) | 1 | |
+4 | 100 | ... | 99% (peak 99%) | 2 | peak, recommended |
 ...
-Each Kubernetes CPU reading averages pod usage over the previous 15 s or so. The figures use only readings taken at least that long after their step began. Fewer than 3 readings in the step at concurrency 2, ...
+Each Kubernetes CPU reading averages pod usage over metrics-server's window before it (usually about 15 s). The figures use only readings whose window lies inside their step. Fewer than 3 readings in the steps at concurrency 1, 2, 4, 8, 16, ...
 ...
-measured_node_cpu_main_run=33% avg, 62% peak
+measured_node_cpu_main_run=26% avg, 26% peak      (the log line: F9)
```

No snapshot changed (the simulator's default window is 15 s). The generated scenarios have a new axis: 30% of Kubernetes draws get windows of 10 to 20, 10 to 28 or 4 to 33 s, drawn from their own random stream so the other draws are unchanged.

**New fault F25**, found by the F14 test: ramp off, windows 25 to 33 s, a 60 s run. Fewer than 2 of the run's readings began inside it, so the plugin kept those that began before it, and the summary said "The API node was saturated, 95%" from the ramp's load. Recorded as a strict xfail, then fixed with F9 and F21 (below).

- **Question.** SSH readings still have no window of their own: the plugin takes one to span 1.2 s (`SSH_READING_SPAN_S`). Layer C measures it in `test_ssh_collector.py`; is that enough, or should the SSH collector time its own readings?
  **Answer** (2026-12-13): keep the 1.2 s assumption; check it in phase 9's real SSH runs.

### F8: vegeta's throughput included the wait for its last responses

Commit `50f4eb8`.

**What changed.** `run_vegeta` reads vegeta's own start and end of each request. Throughput is the requests that finished within the attack's duration divided by the duration, as for the Python generator's timed run, and the load ends there (so the CPU readings of the wait are not the step's). When not every worker finished a request in that window (a server slower than the attack), it falls back to every request over the time they took and says so (`slower_than_run`, used by F24).

The F8 case: vegeta, SSH, one straggler of 3 s per step:

```
-- Peak throughput: about 62 requests/s, reached with 4 concurrent requests ...
+- Peak throughput: about 100 requests/s, reached with 4 concurrent requests ...
-- API node CPU at 4 concurrent requests (measured): about 63% on average, peak 99%.
-- The node was not the limit. At the peak (4 concurrent requests) the node used only about 63% of its CPU, ...
-- Throughput flattened at about 62 requests/s: ...
+- API node CPU at 4 concurrent requests (measured): about 99% on average, peak 99%.
+- Little CPU headroom at the recommended level. ...
+- Throughput flattened at about 100 requests/s: ...
 ...
-4 | 62 | 45.9 ms | ... | 63% (peak 99%) | 8 | peak, recommended |
+4 | 100 | 45.9 ms | ... | 99% (peak 99%) | 4 | peak, recommended |
 ...
-3000 | 0 | 33.00 | 90.91 | 80.89 | 64.00 | 3086.40 |
+3000 | 0 | 33.00 | 99.97 | 80.89 | 64.00 | 3086.40 |
 ...
-The ramp did not find the node's peak. This main run reached 91 requests/s with 8 concurrent requests, 45% above the ramp's peak of 62 requests/s at 4. ...
```

(The step's CPU also moved from 95% to 99% between F8 and the end: that is F10.)

The simulator's fake vegeta now ends a closed-loop request that fits inside the attack by its end, as real vegeta does.

- **Question.** The load generator's CPU share is still taken over the attack's whole wall time, wait included, so it reads a little low for vegeta. Dividing by the duration instead gave false "near saturation" warnings, so I kept the wall time.
  **Answer** (2026-12-13): not asked; settled by the follow-up `9b678f3`, which takes the share over the time until 95% of requests were back (the 20,000 draws showed the wait hiding a saturated generator).
- **Question.** With 1 or 2 responses per worker in a step, counting those inside the window is coarse (up to one request per worker off). Layer C allows exactly that.
  **Answer** (2026-12-13): not asked; stays as built.

### F10: an SSH ramp step's CPU included the reading from the step before

Commit `9305c93`.

**What changed.** The runnable gives `step_node_cpu` the SSH reading's span, so a step uses only readings that began inside it.

Snapshot `healthy-python-ssh` and others (shown on the F10 case, python and SSH):

```
-1 | 25 | ... | 27% (peak 31%) | 5 | |
-4 | 100 | ... | 97% (peak 99%) | 5 | peak, recommended |
+1 | 25 | ... | 26% (peak 26%) | 4 | |
+4 | 100 | ... | 99% (peak 99%) | 4 | peak, recommended |
 ...
-- API node CPU at 4 concurrent requests (measured): about 97% on average, peak 99%.
+- API node CPU at 4 concurrent requests (measured): about 99% on average, peak 99%.
```

Snapshots changed: CPU 97% to 99%, readings per step 5 to 4, and the stalled step's CPU 13% to 10%.

- **Question.** With 1 s SSH steps a step may now have no settled reading, and `CPU_UNSETTLED` can appear for SSH. The ramp's steps are 5 s by default, so this needs a step entered by hand.
  **Answer** (2026-12-13): not asked; stays as built.

### F18: Apache Bench's mean time per request counted unanswered requests

Commit `f18d618`.

**What changed.** In a timed run ab's "Time per request" is concurrency × time taken ÷ completed requests, which counts the requests still waiting at the end. When it is well above the "Total" row of ab's Connection Times (the mean of the completed requests), `parse_ab_text` uses that row. The simulator's fake ab prints the table.

The F18 case: ab, 3.2 s requests, 5 s steps:

```
-## Results not conclusive
-- These results are not conclusive. A share of the requests lost seconds before they were served (ramp steps only), ...
-- Ramp steps affected: 1, 2 concurrent requests (marked in the ramp table).
 ...
+## Capacity summary
+- Peak throughput: about 2 requests/s, reached with 8 concurrent requests (typical response p50 3280 ms, p95 3344 ms, p99 3344 ms).
+- Recommended concurrency: 8. ...
+- Throughput flattened at about 2 requests/s: more than 8 concurrent requests only adds waiting. No collapse was seen up to 8 concurrent requests.
 ...
-1 | 0.2 | 5000 ms | 3200 ms | ... | delayed requests |
-2 | 0.4 | 5000 ms | 3216 ms | ... | delayed requests |
+1 | 0.2 | 3200 ms | 3200 ms | ... | |
+2 | 0.4 | 3208 ms | 3216 ms | ... | |
 ...
-16 | 2 | 8000 ms | 6656 ms | ... | |
-32 | 2 | 16000 ms | 13824 ms | ... | |
+16 | 2 | 6640 ms | 6656 ms | ... | requests longer than the step, not used |
+32 | 2 | 13792 ms | 13824 ms | ... | requests longer than the step, not used |
```

(The "not used" marks and "No collapse ... up to 8" come from F24: those steps' requests outlast the step.) Snapshot `healthy-ab-ssh` only gained the Connection Times lines of the fake ab.

### F24: a ramp step shorter than one response showed 0 requests/s

Commit `254bc50`.

**What changed.** A step in which not every worker finished a request inside the step (Python and vegeta), or whose mean time is at least the step (ab), measured no throughput there. Its figure is now every request over the time they took (so 7, not 0), and the table marks it "requests longer than the step, not used". A peak needs at least two usable steps: measured inside the step, more than 99% successful, not stalled. With fewer, the report is a single run, and the summary says why, unless the load generator or a stalled step is what stopped the ramp (their own findings say so). The CPU estimate leaves those steps out.

Snapshot `very-slow-server` (8 s requests, 5 s steps):

```
-- The ramp gave no peak: requests took longer than a ramp step. ... so no step measured its throughput. ...
+- The ramp gave no peak: requests took longer than a ramp step. ... so no step measured its throughput inside the step. ...
 ## Concurrency ramp: 5 s steps at concurrency 1, 2, 4
+### Ramp: throughput and response time by concurrency (measured from outside the node)
+[picture: Throughput and response time against concurrency]
 ...
-1 | 0 | 8000 ms | ... | |
-2 | 0 | 8020 ms | ... | |
-4 | 0 | 8060 ms | ... | |
+1 | 0.1 | 8000 ms | ... | requests longer than the step, not used |
+2 | 0.2 | 8020 ms | ... | requests longer than the step, not used |
+4 | 0.4 | 8060 ms | ... | requests longer than the step, not used |
```

The fault's own case (a server that falls to 8, 7.2 and 6.5 requests/s at 32, 64 and 128):

```
-64 | 0 | 8231 ms | ... | |
-128 | 0 | 19136 ms | ... | |
-Ramp stopped at concurrency 128 because the maximum ramp concurrency was reached without confirming a knee ...
+64 | 7 | 8231 ms | ... | requests longer than the step, not used |
+Ramp stopped at concurrency 64 because the throughput knee was confirmed by two later steps that did not scale (flat or lower).
```

The Q9 case (decided 2026-12-13): 0.5% failures at every level, so the ramp stops at its first step:

```
-## Capacity summary
-- Peak throughput: about 60 requests/s, reached with 1 concurrent request ...
-- Recommended concurrency: 1. ...
+## Run summary
+- Single run, not a capacity test. This is one measurement at 8 concurrent requests: about 60 requests/s (p50 133 ms, p95 157 ms, p99 159 ms).
+- 15 of 3000 requests failed in this run (0.5%). Errors: HTTP 503 x15.
+- The ramp gave no peak: only one ramp step was usable (at 1 concurrent request). A peak needs at least two steps that measured their throughput with nearly every request succeeding, so peak throughput, recommended concurrency and the safe ceiling are not available. See the ramp table.
 ...
-1 | 60 | ... | 1 | 10% | peak, recommended, failed requests |
+1 | 60 | ... | 1 | 10% | failed requests |
```

- **Question.** I made the one-usable-step ramp a single run with a summary line (`SLOWER_THAN_STEP`, variant `one_step`) rather than the "Results not usable" box: the main run is still a valid measurement. The line does not repeat why the ramp stopped; the ramp table's stop line does.
  **Answer** (2026-12-13): keep as built: one usable step gives a single run with the summary line.
- **Question.** A step marked "not used" still counts towards confirming the knee (its whole-time figure is about right, and the ramp stops before even slower steps). It is not a peak or a recommendation.
  **Answer** (2026-12-13): keep as built.
- **Question.** When every step is "not used", the ramp chart is drawn (before, it was not, as every point was 0). Should it be left out?
  **Answer** (2026-12-13): keep as built: the chart is drawn.

## Notes

### F4: the no-CPU-reading note asked for steps the run refuses

Commit `e17a285`. The note now suggests the 90 s the few-readings note suggests, or twice the step when the step was already 90 s or more.

```
-No CPU reading fell inside the ramp step at concurrency 8. Each step lasted 45 s, and metrics-server refreshes pod usage only about every 15 s. Use a Ramp step duration of at least 30 s (60 s for about 3-4 readings per step) to get a CPU figure for every step. ...
+No CPU reading fell inside the ramp step at concurrency 8. Each step lasted 45 s, and metrics-server refreshes pod usage only about every 15 s, more slowly on some clusters. Use a longer Ramp step duration, 90 s or more, to get a CPU figure for every step. ...
```

### F5, F13: the too-few-readings note

Commit `88547ec`. One sentence holds both. The SSH collector takes a reading about every second (F5). The reason given now fits the run (F13): "a single reading covers a longer window than the run" only when the run is shorter than a reading, and then what it mostly shows is "the end of the ramp before it" when the ramp ran, or idle time; otherwise "too few readings fell inside the run". When the run was already as long as the minimum it asks for (a metrics-server slower than usual), it asks for twice the run.

Snapshot `short-run-ssh`:

```
-... The main run lasted 1.0 s, but the SSH collector samples every 5 s. The reading taken during it also covers time before the run ...
+... The main run lasted 1.0 s, but the SSH collector takes a reading only about every second. The reading taken during it also covers time before the run ...
```

Kubernetes, metrics-server every 50 to 70 s, a 60 s run:

```
-... The main run lasted 60.0 s, but metrics-server refreshes pod usage only about every 15 s, so a single reading covers a longer window than the run and mostly reflects idle time before the load. Make the main run last at least 60 s. ...
+... The main run lasted 60.0 s, but metrics-server refreshes pod usage only about every 15 s, more slowly on some clusters, so too few readings fell inside the run. Make the main run last at least 120 s. ...
```

An SSH run of 2 s after the ramp (since F9, its first reading counts as left out, so the note says that instead of a reason):

```
-Only 1 CPU/memory reading fell inside this run, which is not enough to show utilization. The main run lasted 2.0 s, but the SSH collector samples every 5 s, so a single reading covers a longer window than the run and mostly reflects idle time before the load. ...
+Only 1 CPU/memory reading fell inside this run alone, which is not enough to show utilization. The main run lasted 2.0 s, but the SSH collector takes a reading only about every second. The other reading taken during it also covers time before the run (or a pause between repeats), so it is not used. ...
```

A new rule checks that "Make the main run last at least N s" never asks for N at or below the run's own length.

### F9, F21, F25: three selections of the main run's readings

Commit `d2d77bd`.

**What changed.** `main_run_readings()` is now the one selection for the log line, the summary and the utilization table (F9). It never keeps a reading that covers a pause between repeats (F21) or, for Kubernetes, one whose window began before the run (F25), however few remain: the choice F16 made for SSH in phase 7. When too few remain, the note says how many readings were left out and why. `EARLY_READINGS_KEPT` ("2 of the 3 readings per pod cover time before the main run began, and are kept ...") can no longer arise and is gone.

F25 (windows 25 to 33 s, ramp off, 60 s):

```
-- The API node was saturated. Its CPU averaged 95% (peak 99%) during this run, so it was close to out of CPU. ...
 ...
-### API node utilization during the main run (measured: kubernetes)
-(table: pod-1 | 95.2 | 99.0 | 1000.0 | 1000.0 | 2)
-Some rows rest on fewer than 3 samples, ...
-Average and peak leave out the first reading of the run: ...
+### API node utilization (kubernetes)
+Only 1 CPU/memory reading fell inside this run alone, which is not enough to show utilization. The main run lasted 60.0 s, but metrics-server refreshes pod usage only about every 15 s, more slowly on some clusters. The other 2 readings taken during it also cover time before the run (or a pause between repeats), so they are not used. Make the main run last at least 120 s. ...
-## API node CPU and memory over the whole test (main run)
```

F21 (vegeta, 3 repeats, metrics-server every 50 to 70 s):

```
-- API node CPU during this run (measured): about 77% on average, peak 99%.
 ...
-Each reading averages pod usage over about the previous 15 s (metrics-server's window); all those used here were taken at least that long after the main run began.
+Only 1 CPU/memory reading fell inside this run alone, ... The main run lasted 190.0 s, ... The other 2 readings taken during it also cover time before the run (or a pause between repeats), so they are not used. Make the main run last at least 380 s (Run length (s) for vegeta).
```

F9 (Kubernetes, concurrency 1, 900 requests: the log line now uses the table's readings):

```
-INFO BLACK-BOX INFERENCE: ... measured_node_cpu_main_run=30% avg, 36% peak ...
+INFO BLACK-BOX INFERENCE: ... measured_node_cpu_main_run=26% avg, 26% peak ...
```

No snapshot changed.

- **Question.** Leaving such readings out always is the conservative choice, and matches F16. The other choice was the old one: keep them with a warning (`EARLY_READINGS_KEPT`). With it gone, a Kubernetes run on a slow metrics-server shows no CPU figure at all rather than a contaminated one.
  **Answer** (2026-12-13): keep as built; the note must say why there is no CPU figure. It does: "The other 2 readings taken during it also cover time before the run (or a pause between repeats), so they are not used", and with none left, "No CPU or memory reading covers this run alone ... The reading taken during it also covers time before the run ...".
- **Question.** With repeats, "Make the main run last at least 380 s (Run length (s) for vegeta)" is twice the whole span of the three repeats (pauses included), while Run length is per repeat. Should the advice be per repeat?
  **Answer** (2026-12-13): keep the advice for now; revisit in phase 9.
- **Question.** "(or a pause between repeats)" is printed for a run without repeats too (the wording F16 introduced). Should it be said only when there were repeats?
  **Answer** (2026-12-13): not asked; stays as built.

### F17: a Python or vegeta main run's failures were not in the capacity summary

Commit `9d60cc4`. A closed-loop, single main run with failures gets a line, as Apache Bench's already did:

```
+- 900 of 3000 requests failed in the main run (30.0%). Errors: HTTP 503 x900. The ramp's figures above come from its own steps; see the main run's results below.
```

- **Question.** Repeated and open-loop main runs keep their own lines (the repeats line and the open-loop findings), as before.
  **Answer** (2026-12-13): not asked; stays as built.

## Wording

### F6: one failure in 100,000 printed as 0.0%

Commit `d5deca0`. Every failure share in the report goes through `_failed_pct()`: one decimal, one significant digit below 0.05% (0.001%), "<0.0001" below that, and 99.9% when some request succeeded.

```
-- 1 of 100000 requests failed in this run (0.0%). Errors: HTTP 503 x1.
+- 1 of 100000 requests failed in this run (0.001%). Errors: HTTP 503 x1.
```

### F15: a vegeta error's label kept the URL and lost the error

Commit `ddc3bf6`. Go's `Post "<URL>": ` is dropped before the label is cut to 60 characters:

```
-Post "http://127.0.0.1:8080/public/api/v1/svc/ep/predict": c
+context deadline exceeded (Client.Timeout exceeded while awaiting h
```

### F20: "11 concurrent request"

Commit `e03e87b`. One helper, singular for 1 alone:

```
-- Peak throughput: about 189 requests/s, reached with 11 concurrent request ...
-- No slowdown was seen up to 11 concurrent request, ...
+- Peak throughput: about 189 requests/s, reached with 11 concurrent requests ...
+- No slowdown was seen up to 11 concurrent requests, ...
```

The plural rule now also looks for "1 concurrent requests", and found two more: the ramp failures list (snapshot `wrong-api-key`) and the repeat table's heading.

```
-- 1 concurrent requests: 125 failed (HTTP 401: 125)
+- 1 concurrent request: 125 failed (HTTP 401: 125)
-Main closed-loop run at 1 concurrent requests, one row per repeat
+Main closed-loop run at 1 concurrent request, one row per repeat
```

The affected-steps line and the missed-peak note go through the helper too.

## Capture block

Commit `88c57dd`. After `BENCHMARK VERDICT` the macro logs one line `BENCHMARK CAPTURE {json}` (`python-lib/benchmark_capture.py`, schema 1): the settings that shape the measurement, each ramp step (throughput, latencies, failures and their kinds, times, generator CPU, node CPU and whether it settled, stalled, slow), the main run and each repeat, the pauses, every CPU reading with its window, and the whole verdict. Times are on the run's own clock.

It is scrubbed so a capture can be committed: no target URL, service, endpoint, API key, payload or SSH settings; URLs, IPv4 and IPv6 addresses and the target's and the generator's host names are replaced by `<url>`, `<ip>` and `<host>`; node and pod names become `node-1`, `pod-1`, ... in order of first reading; response bodies are left out. A failure to write it is a warning, never a stopped run. `docs/reading-the-report.md` describes it, and says to check a capture before sharing it, since an error message can name a host the plugin does not know.

`tests/test_capture.py` checks the scrubber and that every simulated run writes one capture whose verdict, ramp steps and readings match the run, with no URL, address or key in it.

- **Question.** Is one JSON line right? A 10-minute Kubernetes run is a few hundred readings, so the line is tens of kilobytes. DSS keeps it whole in the log; a multi-line block would be easier to read but harder to cut out.
  **Answer** (2026-12-13): keep one JSON line.

## Changes beyond the faults themselves

- **The simulator and the truth model.** The fake vegeta ends a request that fits inside the attack by its end (F8); the fake ab prints Connection Times (F18); `SimCollector` gives Kubernetes readings a `window_s`; `expected.py` follows F24's rule on usable steps and counts only the readings the plugin may keep (F9, F21, F25); `expected.SSH_CARRIED` is gone (F10).
- **The rules.** The log-line CPU check is always named `log-cpu`. `_slow_step` also covers a mean latency over half the step. Steps the plugin marks "not used" are checked for grounds and left out of the throughput and chart checks. New rules: "1 concurrent requests", and a minimum run length at or below the run's own.
- **The generated scenarios** draw Kubernetes windows (F14). The shrink test plants its own problem now that F24 is fixed.
- **Layer C** (runs after the push): see below.
- **Left in the rules on purpose:** `_paused_readings` and `_early_readings_kept` still name rules `pause-readings` and `k8s-early-readings`. No fault hides them, so a regression shows under those names.

Seen but not changed:

- The log header "RUN SUMMARY (no ramp)" is written for every single-run verdict, also when the ramp ran but gave no peak (F12, F24). **Question:** reword it in the release, or leave it, since users may search the log for it?
  **Answer** (2026-12-13): change it. Done in `eb76d47` (below).

## Layer C checks to run after the push

Local runs skip them (no server, SSH container or `kind`). Run `layer-c.yml` by hand in both modes:

| Fix | Checks |
|---|---|
| F14 | `test_k8s_collector.py::test_k8s_readings_match_the_pods_cgroup`: the collector's `window_s` matches each raw metrics-server window; the burn step's settled readings are about 100%; a settled idle step after the burn peaks at 15% or less |
| F8 | `test_generators.py::test_how_vegeta_and_python_end_a_timed_run`: vegeta and Python agree to within one request per worker, and vegeta's wall time is over 4.5 s for a 4 s attack (the wait F8 is about) |
| F10 | `test_ssh_collector.py::test_ssh_cpu_follows_a_known_load`: the step after a burn reads idle, the burn step busy |
| F18 | `test_generators.py::test_ab_timed_run_mean_time_of_slow_requests` (new): ab with 1.5 s requests, c=4, `-t 4`, mean time per request from the completed requests |
| F15 | `test_generators.py::test_vegeta_error_label_names_the_error_kind` (no longer an xfail; runs in `tests.yml` too, no server needed) |
| F24 | `test_generators.py::test_a_step_shorter_than_one_response` (new): a 1 s timed run against 1.5 s requests; both generators say `slower_than_run` |
| Capture block | no Layer C check: the whole macro does not run under Layer C (a phase 6 follow-up). Phase 9's real runs are its first check |

## Changelog draft for the release

Not in `docs/changelog.md` yet: a test requires it to start with the plugin version, which is bumped only at the release.

Fixes to what the report measures and says. Each was found by the automated checks against a simulated API node, or by the checks against the real generators and collectors.
- Kubernetes: each metrics-server reading is judged by its own window (often longer than 15 s), so a ramp step's or the main run's CPU no longer takes in load from before it.
- vegeta: throughput leaves out the wait for the last responses, as the Python generator's does, so the same server gives the same requests/s with both.
- SSH: a ramp step's CPU leaves out the reading begun in the step before.
- Apache Bench: a timed ramp step's mean time counts only the requests that were answered, so a slow server is no longer read as "connection delays".
- A ramp step whose requests take longer than the step is marked "requests longer than the step, not used" instead of showing 0 requests/s, and a peak needs at least two usable steps.
- The macro log, the summary and the utilization table use the same CPU readings of the main run, and never one that covers time before the run or a pause between repeats.
- The notes on too few CPU readings give the SSH interval (about a second), the right reason, and a run or step length the macro accepts.
- The capacity summary says when a Python or vegeta main run had failures.
- Failure shares are never printed as 0.0%; "11 concurrent requests" and "1 concurrent request"; vegeta error labels name the error, not the URL.
- The macro log has a `BENCHMARK CAPTURE` line: what the run measured and decided, as JSON, without the target, the API key, host names, addresses or pod names.

## Checks

- After every fix commit: the full suite and 3,000 generated draws, 0 problems each time.
- Final full suite: 691 passed, 31 skipped (Layer C skips locally), no xfail left.
- Metamorphic relations, `METAMORPHIC_DRAWS=300`: 6 passed.
- 20,000 draws (seeds 0 to 19999) found 15 kinds of problem past seed 3,000, all fixed in the follow-up commit: vegeta requests ending exactly at the deadline, vegeta's generator CPU share diluted by a straggler's wait (the F8 question above, now answered in code: CPU over the time until 95% of requests were back), the slow tail outlasting a step, the truth model's port-exhaustion run length (F13), and "1 concurrent requests" in the queue-full line (F20). The six seeds that showed them are clean. Rerun on `551393d` (after the follow-up): 20,000 draws, 0 problems; metamorphic relations at 300 draws, 6 passed; suite 691 passed, 31 skipped.

## Answers applied

### The log header of a single run after a ramp that gave no peak

Commit `eb76d47`. `single_run_summary_text` takes `ramp_ran`; the runnable passes whether the ramp ran. The log line users search for keeps its "RUN SUMMARY" prefix:

```
-RUN SUMMARY (no ramp):
+RUN SUMMARY (the ramp gave no peak):
```

With the ramp off it still reads "RUN SUMMARY (no ramp):". No snapshot holds the log; `test_report.py` checks both headers, and `test_simulated_runs.py::test_the_single_run_log_header_says_whether_the_ramp_ran` checks them in whole simulated runs.

### Checks after the answers

On `eb76d47`: suite 693 passed, 31 skipped; 3,000 generated draws (seeds 0 to 2999), 0 problems.

