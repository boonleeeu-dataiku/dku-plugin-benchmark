# Phase 7 review: what each fix changes in the report

Step 5 of [report-verdict.md](report-verdict.md#order-of-work), done on 2026-12-13. Local commits only: nothing is pushed, the version is not bumped and step 6 (the release) is not done.

Each section gives the commit, what changed, and the report text before and after. "Before" is the report at `46c3246` (0.7.50 plus the refactor), "after" is the report now. Excerpts come from the snapshots where one changed, and otherwise from the fault's own simulated case. Lines starting `-` were removed and lines starting `+` were added.

Questions for you are marked **Question**. Each one is a choice I made where the docs did not settle the answer, so the most conservative wording is in place until you decide.

## Commits

| Commit | Fault |
|---|---|
| `d4f4753` | F1: "Results not usable" box |
| `c18119b` | F2: busiest node |
| `5d4c7aa` | F16: SSH reading begun before a short run |
| `9a3bd02` | F7, F11: "overloaded" only with grounds, `OVERLOAD_CPU_PCT` = 90 |
| `05b3a47` | F3: Kubernetes CPU scale per pod |
| `2692c0e` | F12: a ramp that gives no peak says why (and F24 recorded) |
| `7a362e5` | F19: no "not the limit" beside "at its CPU limit" |
| `97114ba` | F22: saturated generator with a failed request |
| `03da4ac` | F1 follow-up: a fault the F1 commit introduced, fixed |
| `0621ec2` | F23: an open-loop run that fails entirely |
| `62365f3` | F1 wording: brackets |
| `79d6114` | F2 wording: "pods" for Kubernetes |
| `9722eaa` | Verdict schema 1 → 2 |
| `25bf5d6` | Docs: test plan, design record, this file |

---

## F1: every request fails, yet a peak and recommendation are given

Commits `d4f4753`, `03da4ac` (follow-up) and `62365f3` (wording).

**What changed.** When no ramp step has at least 99% successful requests, or when the ramp is off and a closed-loop run has more than 1% failures, the verdict is "unusable". The summary is then a "Results not usable" box that lists the failures, with their error kinds, per ramp step and for the main run. As for an inconclusive run, the figures below the box are greyed as reference only. The report gives no peak, recommendation, safe ceiling or CPU conclusion, and does not compare the main run with the ramp. The ramp table keeps its "failed requests" note but loses "peak, recommended".

Snapshot `wrong-api-key` (every request gets HTTP 401):

```
-## Capacity summary
-- Peak throughput: about 25 requests/s, reached with 1 concurrent request (typical response mean n/a).
-- Recommended concurrency: 1. It is the lowest level that reaches 90% of the peak throughput; it is the highest level tested, so higher levels were not tried.
-- No slowdown was seen up to 1 concurrent request, so the real limit may be higher. ...
-- One request on its own typically (median) takes about n/a.
-- Some requests failed during the ramp, so it stopped early. See the failed column below.
+## Results not usable
+- These results cannot be used for sizing. No ramp step had at least 99% of its requests succeed, so no peak, recommendation or safe ceiling is given.
+- Ramp at 1 concurrent request: 125 of 125 requests failed (HTTP 401 x125).
+- Main run: 3000 of 3000 requests failed (HTTP 401 x3000).
+- Fix what causes these errors and run the test again.
+The figures below are kept as evidence of what happened. Do not use them for capacity decisions.
+Reference only: not usable for capacity decisions.
 ...
-1 | 25 | n/a | n/a | n/a | n/a | 125 | 10% | peak, recommended, failed requests |
+1 | 25 | n/a | n/a | n/a | n/a | 125 | 10% | failed requests |
 ...
-The ramp did not find the node's peak. This main run reached 100 requests/s with 8 concurrent requests, 300% above the ramp's peak of 25 requests/s at 1. ...
```

A single closed-loop run with 5% failures (no snapshot):

```
-## Run summary
-- Single run, not a capacity test. This is one measurement at 8 concurrent requests: about 100 requests/s (p50 80.0 ms, p95 94.4 ms, p99 95.7 ms).
-- 150 of 3000 requests failed in this run (5.0%). Errors: HTTP 503 x150.
-- Peak throughput, recommended concurrency and the safe ceiling are not available. Tick Run a concurrency ramp to get them.
+## Results not usable
+- These results cannot be used for sizing. 150 of 3000 requests failed in this run (5.0%; HTTP 503 x150). With more than 1% of requests failing, neither the throughput nor the response times describe the node.
+- Fix what causes these errors and run the test again.
```

With SSH and 30% failures, the box also replaces "API node CPU at 1 concurrent request ... 27%" and "The node was not the limit". The ramp table still shows the measured CPU.

**Follow-up (`03da4ac`).** The F1 commit introduced a fault. The warning under the main run, "every request failed, so the latency and requests/s figures are not meaningful", has the same code as the new box. So beside a usable ramp, an open-loop main run whose requests all failed removed the whole capacity summary. The precedence table now acts only on findings shown in the summary. No snapshot and no generated draw reached this case; I found it while working on F23. A whole-macro test now covers it.

- **Question.** When some requests fail and requests are also delayed, the run counts as "unusable" and the connection-delay check is not made. Only the failures are reported.
- **Question.** The box gives no advice beyond "Fix what causes these errors and run the test again". The error kinds are listed, and the first error response stays in the ramp and main-run sections.

## F2: two nodes, one saturated and one idle, averaged to 52% with no warning

Commits `c18119b` and `79d6114` (wording).

**What changed.** The main run's CPU is now judged on the busiest node, as the ramp steps already were. This applies to the saturation warning, the single run's CPU line and the connection-delay check, which used the nodes' average. With several nodes the warning names the busiest node.

Snapshot `two-uneven-nodes-ssh`:

```
 - Single run, not a capacity test. This is one measurement at 8 concurrent requests: about 100 requests/s (...).
+- The busiest of the 2 API nodes (node-1) was saturated. Its CPU averaged 99% (peak 99%) during this run, so it was close to out of CPU. That does not mean this rate is the node's maximum: past its peak, throughput can drop. Run the concurrency ramp to find the peak.
```

With Kubernetes it reads "The busiest of the 2 pods (pod-1) was saturated."

The "also seen" symptom is fixed too: a slow tail with one node at 99% and one idle node is no longer called "connection delays".

```
-## Results not conclusive
-- These results are not conclusive. A share of the requests lost seconds before they were served (main run: ...; node CPU only 52%), ...
+## Run summary
+- Single run, not a capacity test. This is one measurement at 8 concurrent requests: about 100 requests/s (p50 80.6 ms, p95 244 ms, p99 3089 ms).
+- The busiest of the 2 API nodes (node-1) was saturated. Its CPU averaged 99% ...
```

The metamorphic relation "an idle second node changes nothing" is now also checked with the ramp off and with a slow tail (300 draws by hand, see the end).

- **Question.** The plain CPU line ("API node CPU during this run (measured): about X%") is still shown only for one node, as in 0.7.50. With several nodes and none saturated, the summary gives no CPU figure, and the table shows each node's.

## F16: an SSH main run of a few seconds averages a reading that began before it

Commit `5d4c7aa`.

**What changed.** The first SSH reading of the main run covers time before the run, often the last ramp step. It is now always left out. Before, it was kept whenever leaving it out left fewer than 2 readings. A run of a few seconds then has too few readings for a figure, so it shows the too-short-run note instead of a CPU figure that was partly measured before the run.

Snapshot `short-run-ssh` (a 1 s run). The only reading in it began before the run, so the note now says that, not "no reading was taken":

```
-Only 1 CPU/memory reading fell inside this run, which is not enough to show utilization. The main run lasted 1.0 s, but the SSH collector samples every 5 s, so a single reading covers a longer window than the run and mostly reflects idle time before the load. Make the main run last at least 30 s. ...
+No CPU or memory reading covers this run alone, so no utilization is shown. The main run lasted 1.0 s, but the SSH collector samples every 5 s. The reading taken during it also covers time before the run (or a pause between repeats), so it is not used. Make the main run last at least 30 s. ...
```

The F16 case: a 2.5 s run on a node at 99%, ramp off.

```
-- API node CPU during this run (measured): about 90% on average, peak 99%.
-### API node utilization during the main run (measured: ssh)
-... node-1 | 89.8 | 99.0 | ... | 2 |
+### API node utilization (ssh)
+Only 1 CPU/memory reading fell inside this run, which is not enough to show utilization. ...
+Possible port exhaustion. At about 1200 requests/s, a 30 s run without connection reuse opens about 36000 new connections. ...
```

- **Question.** With only one clean reading of 99% left, the report gives no figure and no saturation warning. This keeps `MIN_RUN_READINGS` = 2. Should one clean reading be enough to warn?
- **Note.** The "Only 1 reading ... mostly reflects idle time before the load" sentence above is F13 (phase 8). Its strict xfail now uses a 2 s run, because a 1 s run no longer reaches that sentence.
- **Note.** The port-exhaustion warning belongs to the too-short-run note. It now shows for such short, fast SSH runs without keep-alive.

## F7, F11: "overloaded" with no CPU reading, or at 40% CPU

Commit `9a3bd02`. `OVERLOAD_CPU_PCT` is now 90.

**What changed.** The note for an open-loop rate above the ramp's peak, and the note for a main run above the safe ceiling, no longer say the node was overloaded. A new note, `OVERLOADED`, follows either one only when there are grounds: the busiest node's CPU in the main run at 90% or more, or failed requests. It says which.

F7 (open loop at 80 requests/s, peak 50, no failures, black box):

```
-Note: this main run sent a fixed 80 requests/s, above the peak of about 50 requests/s found by the ramp, so the node was overloaded. Use the Capacity summary at the top for sizing.
+Note: this main run sent a fixed 80 requests/s, above the peak of about 50 requests/s found by the ramp. Use the Capacity summary at the top for sizing.
```

F11, snapshot `collapse-python-ssh` (CPU in the main run about 40%):

```
-Note: this main run used 8 concurrent requests, above the safe ceiling of 4 found by the ramp. Its numbers describe an overloaded node; use the Capacity summary at the top for sizing.
+Note: this main run used 8 concurrent requests, above the safe ceiling of 4 found by the ramp. Its numbers describe a node past its safe level; use the Capacity summary at the top for sizing.
```

With grounds, snapshot `open-loop-above-capacity-vegeta-ssh`:

```
-Note: this main run sent a fixed 130 requests/s, above the peak of about 100 requests/s found by the ramp, so the node was overloaded. Use the Capacity summary at the top for sizing.
+Note: this main run sent a fixed 130 requests/s, above the peak of about 100 requests/s found by the ramp. Use the Capacity summary at the top for sizing.
+The node was overloaded in this main run: the busiest node's CPU averaged 99%, and 900 requests failed.
```

- **Question.** Failed requests alone count as grounds, even with low CPU, because the decision says "or failed requests". But when the summary says "the node was not the limit", `OVERLOADED` is left out. The design never allows the two together, and the failures could come from whatever the limit was.

## F3: Kubernetes with several pods, "100% = N cores" summed over all pods

Commit `05b3a47`. No snapshot has several pods.

**What changed.** The note under the utilization table now gives one pod's limit, because each pod's CPU % is relative to its own limit. With one pod the wording is as before.

```
-CPU is a share of the pod's CPU limit (or request): 100% = 4 cores.
+CPU is a share of each pod's own CPU limit (or request): 100% = 2 cores, the limit of one pod (2 pods, 4 cores in all).
```

With different limits per pod: "CPU is a share of each pod's own CPU limit (or request), which differs between pods (1, 2 cores): 100% is the limit of the pod in that row."

## F12: a server slower than a ramp step, "tick Run a concurrency ramp" and "about 0 requests/s"

Commit `2692c0e`.

**What changed.** When the ramp ran but gave no result, the summary and the note under the main run say why instead of telling you to switch the ramp on. Throughput below 1 request/s is printed with two significant digits, everywhere `_rps` is used.

Snapshot `very-slow-server`:

```
-- Single run, not a capacity test. This is one measurement at 8 concurrent requests: about 0 requests/s (p50 16760 ms, ...).
-- Peak throughput, recommended concurrency and the safe ceiling are not available. Tick Run a concurrency ramp to get them.
+- Single run, not a capacity test. This is one measurement at 8 concurrent requests: about 0.4 requests/s (p50 16760 ms, ...).
+- The ramp gave no peak: requests took longer than a ramp step. At 1 concurrent request a request took about 8000 ms on average, longer than the 5 s each step lasted, so no step measured its throughput. Peak throughput, recommended concurrency and the safe ceiling are not available. Run again with a Ramp step duration several times the response time.
 ...
-No peak value in this report. ... A peak (and the recommended concurrency) needs the concurrency ramp: tick Run a concurrency ramp and run again.
+No peak value in this report. ... The ramp ran but gave no peak (see the summary at the top).
```

- **Question.** The advice says "several times the response time" and gives no number of seconds. The docs give no rule for one.
- **Question: new fault F24.** The "also seen" symptom is a measurement fault, not a verdict fault. A ramp step shorter than one response shows 0 requests/s in the ramp table and chart (true 7.2). Fixing it means changing how the Python generator counts a step, which the design does not cover. I recorded it as F24, a strict xfail, for phase 8. In 3000 generated draws it never led to a wrong verdict; in 20000 it did twice (seed 13848, see "Changes beyond the faults themselves").

## F19: "the pod is at its CPU limit" and "the node was not the limit" together

Commit `7a362e5`. No snapshot reaches it.

**What changed.** When a ramp step takes a pod to its CPU limit, "the node was not the limit" is no longer said beside it. The step may have had failed requests, and the lower reading at the peak does not change that.

```
 - The pod is at its CPU limit (about 99% of it at 8 concurrent requests). Kubernetes enforces a CPU limit by pausing the container's threads ...
-- The node was not the limit. At the peak (4 concurrent requests) the node used only about 50% of its CPU, so the peak reflects something else: ... With Kubernetes, run again with Reuse connections to measure the pod itself.
```

## F22: saturated load generator and a failed request in the same step

Commit `97114ba`. No snapshot reaches it.

**What changed.** The ramp checks failures first, so that step stops the ramp "for errors". It is now counted as limited by the load generator all the same, so no peak or recommendation is given. The ramp's stop reason and the failed-step line are unchanged.

```
-- Peak throughput: about 100 requests/s, reached with 1 concurrent request (typical response p50 10.0 ms, p95 11.8 ms, p99 12.0 ms).
-- Recommended concurrency: 1. It is the lowest level that reaches 90% of the peak throughput; it is the highest level tested, so higher levels were not tried.
-- No slowdown was seen up to 1 concurrent request, so the real limit may be higher. The ramp stopped because a step had failed requests, ...
+- This result is limited by the load generator, not the node. With 1 concurrent request the node answered at least 100 requests/s (response p50 10.0 ms, p95 11.8 ms, p99 12.0 ms) while the generator was close to saturation, so the node's true capacity is higher. Run the test from a stronger machine, or use vegeta.
```

## F23: an open-loop run, or one repeat of it, fails entirely

Commit `0621ec2`. No snapshot reaches it.

**What changed.** The single run's first line now says that every request failed, instead of "about 0 requests/s ... (mean n/a)". The open-loop line of the capacity summary does the same.

Three open-loop repeats, the second failing entirely (ramp off):

```
-- Not a capacity test. This is one measurement at an open-loop rate of 10 requests/s (the rate we sent). The node served about 0 requests/s successfully (mean n/a). Figures in this line are from the worst of 3 runs.
+- Not a capacity test. This is one measurement at an open-loop rate of 10 requests/s (the rate we sent), and every request of the worst of the 3 runs failed, so it gave no throughput or response time.
```

A usable ramp, then an open-loop main run that fails entirely:

```
-- Open-loop test at 10 requests/s: 100.0% of requests failed (HTTP 503 x300), and the node served about 0 requests/s. p95 n/a, p99 n/a. The node could not sustain this rate ...
+- Open-loop test at 10 requests/s: every request failed (HTTP 503 x300), so the node served none at this rate and no response time was measured. The node could not sustain this rate ...
```

- **Question.** The single run's first line is descriptive text with no finding code, as in 0.7.50. It now says "every request failed", which is a claim. The failure counts still come with their own codes on the next line (`MAIN_FAILURES`, or `OPEN_LOOP_RATE` for repeats). Should the first line carry a code too?

---

## Changes beyond the faults themselves

- **The verdict's schema is 2** (`9722eaa`). It has new codes `OVERLOADED` and `SLOWER_THAN_STEP`, the kind `unusable`, and new variants.
- **Precedence acts only on summary findings** (`03da4ac`). A finding shown only in a section removes nothing. This was already true of every precedence finding before F1.
- **Throughput below 1 request/s** prints as "0.4", not "0", everywhere.
- **The ramp table's "failed requests" note** now also shows for an inconclusive run, which has no capacity result either. No snapshot changed.
- **`benchmark_collectors.main_run_gaps()`** no longer takes `min_keep`. It always leaves out the start of the run (F16).
- **`K8sCollector.pod_cores`** is new: each pod's own CPU limit (F3). `cores` is still the sum, used by the utilization-law estimate.
- **Test rules** changed:
  - `expected.py` now says what an unusable run does not say, when `OVERLOADED` is due, and that a ramp never says to switch the ramp on.
  - The stale "node-saturation" rule name is gone; it hid other problems in runs with two uneven nodes.
  - "ssh-short-run" is now given only to a short SSH run, so the vegeta drain (F8) shows under its own name.
  - The "notes" rule skips sentences that say readings are "not used".
- **The truth model's main-run reading count follows F16** (`25bf5d6`). `expected.py` counted the reading that began before an SSH main run, which F16 now leaves out. In short SSH runs (1.5 to 2.5 s) it then expected a CPU figure, a saturation warning, or a busy node ruling out connection delays, and the plugin rightly had no reading to give them from. The count is now a range (fewest, most), because the plugin takes a reading to begin 1.2 s before its timestamp and the simulator 1.0 s. With no reading of the run's own, a slow tail is judged as it is without collectors. Found by the 20000-draw batch (seeds 3000 and up). No plugin change.
- **Two problems moved to known faults** (`25bf5d6`), both found by the 20000-draw batch:
  - Seed 13848: a ramp whose first steps are each shorter than one response shows them at 0 requests/s (F24). Only the failed step is left to choose from, so it is advised. `RECOMMENDED` and `SAFE_CEILING` now count as F24 in a run with a slow step, as they counted as F12 before.
  - Seed 13614: vegeta with a slow last response (F8) gives a wrong "the node was not the limit", which removes `OVERLOADED`. `OVERLOADED` is now one of F8's codes.
- **`test_generated.py`'s shrink test** shrinks the F24 case. The F16 case it used no longer gives a problem.
- **One problem moved to F8.** With F2's rule name gone, one draw (vegeta, slow tail, two nodes) showed `RAMP_MISSED_PEAK` without grounds. It is the vegeta drain (F8): the ramp shows 63 requests/s against a true 100, with one node or two, so it is now reported under F8.

## Checks

- Full suite on the last commit: 662 passed, 28 skipped (Layer C, no server here), 14 xfailed. That is the 23 known faults, minus the 10 fixed, plus the new F24.
- After each commit: the full suite, and 3000 generated draws (seeds 0 to 2999) with 0 problems.
- At the end: see "Large runs" below.
- **Question.** F24 now also explains a recommendation at a failed step (seed 13848). Should the fix for F24 in phase 8 also make sure a step with no counted request is not dropped from the peak's choice, or should a ramp with only one usable step be judged unusable?
- **Large runs**, on the docs commit:
  - 20000 generated draws (seeds 0 to 19999): 19904 ran, 96 refused, 0 problems. The first pass, before the docs commit, found 15 kinds of problem in seeds 3000 and up. All 15 were test-rule gaps, explained under "Changes beyond the faults themselves".
  - Metamorphic relations at `METAMORPHIC_DRAWS=300`: 6 passed.
- Not run here: `tests.yml` on Python 3.9 to 3.11 and Layer C. Both are manual checks after the push.
