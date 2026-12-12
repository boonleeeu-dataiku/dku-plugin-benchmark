# Test plan

Written 2026-12-11 at plugin version 0.7.48. The remaining phases were reordered the same day, and again on 2026-12-12 (see "Why the order changed"). Status: **phases 1 to 3 done. Phase 4: Layer C spike done, findings checked, corpus recorded; refactor steps 1 to 4 not started. Phases 5 to 9 not started.**

## Pick up here

State on 2026-12-12, at plugin 0.7.50 (no plugin change since commit `4341b56`): CI green, 490 tests and 13 expected failures on Python 3.9 and 3.11. Everything below is committed and pushed.

**Phase 4: the spike and tasks 4 and 5 are done (2026-12-12).**

- **Findings list checked.** Every claim in `benchmark_report.py` and `runnable.py` maps to a code in [dev/report-verdict.md](../dev/report-verdict.md#3-findings): 7 codes were added, and the function-to-codes mapping is in "Where each code comes from". Three places show one code twice (see "What the check found" there): decide them at step 1.
- **Refactor corpus recorded** with `tests/refactor_corpus.py`: 1720 cases (every scenario x generator x test mode x ramp on/off x CPU sampling phases, plus latency-target, keep-alive, repeat and open-loop options on seven scenarios), report text and macro log each, under `/tmp/refactor-corpus` (not in the repository; `/tmp` may be cleared, so record it again on the same commit if so). `python tests/refactor_corpus.py compare` re-runs everything (10 s) and ignores a `BENCHMARK VERDICT` line and the plugin version. Two runs on the current code were identical. Record on a commit with no plugin change, never after one.
- **Layer C spike done: reliable**, so phase 6 builds the Kubernetes part of Layer C. Results and what they mean for phase 6 are under "Layer C" ("Spike result"). It also turned up a suspected fault, F14 in the faults table.

**Next: step 1 of [dev/report-verdict.md](../dev/report-verdict.md#order-of-work)**: add `benchmark_verdict.py` with `evidence()`, `decide()`, the constants and `SUPPRESSES`, reproducing today's decisions (faults included). Then steps 2 and 3, one commit per moved function. After each commit: `compare` says identical, and the full tests pass with the snapshots unchanged. Delete the corpus after step 3.

All of F1 to F13 are still in 0.7.50, and F14 is suspected. They are fixed in phases 7 and 8, after the new checks (phases 5 and 6) have had a chance to find more.

- Most likely to mislead a sizing decision, so fix first in phase 7: F1, F2. F8 waits for phase 6 (real vegeta).
- The choices for F1 and F2 are agreed (see Decisions). For F2, note that 0.7.50 added measured CPU to the no-ramp summary for a single host or pod only.
- How to fix one is described under "Phase 3 results".
- The plugin design for the verdict refactor (decide then render) is in [dev/report-verdict.md](../dev/report-verdict.md), with one open question at its end. The test side is under "Structured verdict" below.
- Releases have also been made from other sessions the same day: fetch and read `git log` before starting, and take the next free version number.

To run the tests on a fresh machine:

```
python3 -m venv /tmp/bench-venv && /tmp/bench-venv/bin/pip install -r requirements-dev.txt
/tmp/bench-venv/bin/python -m pytest tests
```

## Goal

Reports that are accurate and consistent with what the load generator got back, checked automatically, so that a release does not depend on a person running real tests and comparing reports.

"Correct" means four things, each with its own tests:

| | Question | Tested by |
|---|---|---|
| Measurement | Do the generators and collectors count and time what the server and node really did? | Layers A and C |
| Reporting | Do the report's numbers equal the measurements, everywhere they appear? | Layer B |
| Conclusions | Is every verdict, recommendation and warning justified by those numbers? | Layer B |
| Consistency | Does the same behaviour give the same conclusions across generators, test modes and repeat runs? | Layers A and B |

## Where things are

| What | Where |
|---|---|
| Function-level tests | `tests/test_{collectors,loadgen,report,runnable_report}.py` |
| Simulated node, report rules, whole-macro scenarios | `tests/simulator.py`, `tests/report_rules.py`, `tests/test_simulated_runs.py` |
| Behaviour scenarios, snapshots, stability, known faults | `tests/scenarios.py`, `tests/test_{behaviour_runs,snapshots,stability,known_faults}.py`, `tests/snapshots/` |
| Macro orchestration and report assembly | `python-runnables/ab-benchmarking/runnable.py` (`run`, `_utilization_html`, `_python_report_html`) |
| Form (not strict JSON: it has `/* */` comments) | `python-runnables/ab-benchmarking/runnable.json` |
| Collectors, ramp, capacity and CPU rules | `python-lib/benchmark_collectors.py` |
| Summary text and HTML | `python-lib/benchmark_report.py` |
| Load generators | `python-lib/benchmark_loadgen.py` |

Build on `tests/test_runnable_report.py`: stubbed `dataiku` modules, `_run_config`, `_QuietCollector`, `_FailingCollector`, and the full-`run()` test with a faked `run_load`.

Form and docs checks are in `tests/test_form_docs.py`; CI is `.github/workflows/tests.yml`. Locally, tests whose packages are missing are skipped; with `CI` set, the run fails instead.

Line coverage is not the target: `benchmark_report.py` was at 98% when most of the faults below were found.

## Open faults (all still present at 0.7.50)

F1 to F9 were found while writing this plan, F10 to F13 by the tests, F14 by the Layer C spike.

| # | Fault | How known |
|---|---|---|
| F1 | Every request fails (HTTP 401) with the ramp on: "Peak throughput: about 900 requests/s ... Recommended concurrency: 1" | reproduced |
| F2 | Two hosts or pods, one at 100% CPU and one at 4%: the summary averages them to 52% and gives no saturation warning. Ramp steps use the busiest node instead | reproduced |
| F3 | Kubernetes with several replicas: the note says "100% = N cores" with N summed over all pods, but each pod's CPU % is relative to its own limit | code reading |
| F4 | The ramp's "no CPU reading" note asks for steps of at least 30 s; the run is refused below 45 s | reproduced |
| F5 | The short-run note says the SSH collector samples every 5 s; it samples every 1 s | reproduced |
| F6 | One failure in 100,000 prints "with 0.0% of requests failing" | reproduced |
| F7 | Open-loop rate above the ramp's peak says "the node was overloaded" with no CPU reading and no failures (0.7.30 removed this claim elsewhere) | reproduced |
| F8 | vegeta throughput includes the wait for the last responses; the Python generator excludes it (0.7.34, 0.7.36). The same server can give different requests/s | code reading |
| F9 | The macro log's `measured_node_cpu_main_run` keeps the Kubernetes start-of-run readings that the report table leaves out | code reading |
| F10 | SSH with 5 s ramp steps: a step's CPU includes the reading left over from the step before (99% shown as 91%) | simulated, phase 2 |
| F11 | After a collapse the main-run note says "an overloaded node" whenever CPU was measured, even at 40% | simulated, phase 3 |
| F12 | A server slower than a ramp step: the summary says to tick "Run a concurrency ramp" although it ran, and shows "about 0 requests/s" | simulated, phase 3 |
| F13 | The too-few-readings note says the reading mostly shows idle time when the ramp had just run, and for Kubernetes that a 15 s reading covers more than a 60 s run | simulated, phase 3 |
| F14 | Kubernetes: the plugin takes every metrics-server reading to average 15 s (`K8S_METRICS_WINDOW_S`) and ignores the reading's own `window`. In `kind`, 53 of 128 windows were longer than 15 s (up to 33 s), so a reading counted as settled, or kept as inside the run, can include load from before its ramp step or before the main run | suspected: seen in the spike, not yet reproduced. Reproduce in phase 5 once the simulator's window varies (see "Spike result"); fix in phase 8 by reading `window` per reading |

## Past bugs to guard against

| Version | Bug | Condition to reproduce |
|---|---|---|
| 0.7.39 | Main-run and ramp tables and charts mixed and unlabelled | any run with the ramp |
| 0.7.40 | Chart heading and alt text said "main run and ramp" with the ramp off | SSH or Kubernetes, ramp off |
| 0.7.41 | Main-run average CPU included the idle pauses between repeats | SSH, vegeta, repeats > 1 |
| 0.7.41 | "1.1% to 1.1% of requests failing" | repeats whose failure rates round alike |
| 0.7.42 | Main-run peak CPU showed the last ramp step | SSH, ramp on, light main run |
| 0.7.43 | Readings from before the run kept without saying so | Kubernetes, short main run |
| 0.7.44 | "The node was not the limit" while the main run showed 100% | Kubernetes, 5 s ramp steps |
| 0.7.45 | Form notices contradicted the new timing rules | form text |
| 0.7.46 | Notes warned about idle or earlier-load readings when none were used | Kubernetes, long steps and run |
| 0.7.47 | Main-run average CPU included the pauses between repeats | Kubernetes, vegeta, repeats > 1 |
| 0.7.48 | Note said a left-out reading "mostly shows idle" when it covered the ramp | Kubernetes, ramp on |
| 0.7.49 | Note suggested a 60 s ramp step when the steps already lasted 60 s | Kubernetes, 60 s steps |
| 0.7.49 | CPU limit warning said the average CPU "looks moderate" beside 100% | Kubernetes, pod at its limit |
| 0.7.49 | Response time chart axis labelled only 10 ms | latencies mostly within one power of ten |
| 0.7.50 | Node CPU included the idle time while the generator processed its results | SSH or Kubernetes, large runs |

## Design

### Layer B: simulated runs of the whole macro (build first)

One scenario = a form config + a server model + a node model. The real `run()` produces the report; the test knows the truth because it defined it.

- **Virtual clock.** Patch `time.time` and `time.sleep` so 60 s steps run instantly.
- **Fake the load at the lowest practical level**, so the parsing and statistics code runs:
  - Python: replace `lg._run` (records, wall, lags, window).
  - vegeta: fake `subprocess.run` and emit `vegeta encode` JSON.
  - ab: fake `subprocess.run`; emit ab's text output and `output.csv`.
- **Fake collector** that computes samples from the load timeline when read, with no background thread. Samples must be readable during the ramp, because stalled-step detection reads them live.
  - SSH: every 1 s, the average of the last second.
  - metrics-server: every 13 to 20 s, the average of the previous 15 s, published late.
- **Independent truth.** The simulator keeps its own window and cadence constants and imports no thresholds from the code under test.
- **Sweep timing.** Run each CPU scenario with several seeded sampling phases. The 0.7.41 to 0.7.48 bugs depend on where a reading lands.
- **Pin the host.** Fake `platform.node`, `os.cpu_count`, `tcp_retransmits` (it reads real `/proc` on Linux), `shutil.which` and `find_vegeta`.

**Scenario axes**

| Axis | Values |
|---|---|
| Structure | generator (python, vegeta, ab) x test mode (black-box, SSH, Kubernetes) x ramp on/off. ab with Kubernetes is refused |
| Load options | vegeta open loop (below and above peak), repeats, latency target (met, exceeded, unmeasurable), keep-alive |
| Server behaviour | scales then flat; collapses past the peak; still climbing at the maximum; all fail; some 503 "queue is full"; rare single failure; fails in one repeat only; timeouts; slow tail with an idle node; stalled steps; noisy and erratic; slower than the step length |
| Node | CPU-bound; idle while throughput is flat; one node; two uneven nodes; pods with no CPU limit; one failed reading; collector dies |
| Generator | healthy; saturated |

Do not run the full cross product. Run every structure row with a healthy server, then each behaviour, node and generator value against at least one structure per test mode.

**Rules every report must pass**

Numbers:
- Request, failure and error-kind counts equal the server model's, in the result table, repeat table, ramp table, summary and macro log.
- Requests/s and percentiles equal the model's within rounding, including the data passed to the charts.
- CPU in the table, summary and log agree with each other and are within 3 points of the truth, or marked unreliable.
- Several nodes: each figure says which node, or how nodes were combined.

Conclusions:
- No peak, recommendation or safe ceiling when failures, stalls, delays or a saturated generator make them meaningless.
- The recommended and safe concurrency were tested, had no failures, and satisfy the stated percentages.
- "Overloaded", "saturated", "at its CPU limit" and "not the limit" appear only when measured CPU supports them.
- "No failures" and "sustainable" appear only when the failure count is zero.
- The summary, section notes and ramp labels never contradict one another.
- Warnings about idle or earlier-load readings appear only when such readings were used.

Text and form:
- No mention of the ramp when it was off. Every table and chart title says main run or ramp.
- No `None`, `nan`, "n/a" in a summary sentence, "X% to X%", or a non-zero failure rate shown as 0.0%. HTML tags balanced.
- Error text from the server is escaped.
- Advice in the text (minimum durations, sampling intervals) matches the code's constants.

**Snapshots.** Save the report of about 20 representative scenarios as normalised text in `tests/snapshots/` (no images, date or host). A change to any wording or number then shows as a diff to review. This is what replaces comparing reports by hand.

**Stability.** Change throughput and latency by a few percent and move the CPU sampling phase, away from decision thresholds: the verdicts and warnings must not change. Test each threshold (90%, 80%, 30%, 70%, 85%, 90% CPU) on both sides.

**Cross-generator.** The same server model through python, vegeta and ab gives the same verdicts and counts.

### Layer A: real generators against a local server

Built in phase 5 as part of Layer C (below), which adds the real collectors.

A small server in the tests with scripted behaviour (fixed delay, concurrency limit, 503 "Request queue is full", stalled requests, a slow last response, HTTP/1.0 close). Its own request log is the truth.

- Python, ab and vegeta each: counts and error kinds match the log; requests/s and percentiles within 10 to 20% using delays of 50 ms or more; keep-alive really reuses connections; timeouts and TLS verification behave as the form says.
- Save real ab and vegeta output as fixtures, and check that Layer B's fakes have the same shape.
- CI installs `apache2-utils` and a pinned, checksummed vegeta release. A missing tool fails in CI and skips locally.

### Form and docs checks

- Every `config.get(...)` name exists in the form, and every name in a `visibilityCondition` exists.
- Form thresholds (45, 60) and documented defaults match the code.
- Links and anchors in `README.md` and `docs/` resolve.

### Setup

- `requirements-dev.txt`; GitHub Actions on push and pull request.
- Python 3.9 and 3.11, matching `code-env/python/desc.json`.
- In CI, fail rather than skip when `pandas` or `matplotlib` is missing.

## Phase 2 results

Each past bug was checked by running the new tests on the code just before and just after its fix: every one has a rule that fails before and passes after. 0.7.45 (short Kubernetes settings) is held by the refusal test and the form checks.

Still not checked by the rules after phase 3:
- For Apache Bench, main-run figures other than the request count.
- The latency lines in the charts.

The rules find claims by their wording, so rewording a sentence can silently switch a rule off. The phase 3 snapshots cover this: any wording change then shows as a diff.

## Phase 3 results

All of F1 to F13 are reproduced by the simulator, F8 and F9 included (found earlier by reading the code only). Each has a strict expected failure in `tests/test_known_faults.py`.

To fix a fault: change the plugin, remove its entry from `KNOWN_FAULT_RULES` in `tests/report_rules.py` and its row in `test_known_faults.py`, then update the snapshots (`UPDATE_SNAPSHOTS=1`) and read the diff. Several snapshots record faulty text on purpose, so each fix shows there.

While a rule is listed as a known fault, the scenario tests ignore it, so a second problem of the same kind would go unnoticed until the fault is fixed. Phase 5 narrows this to the (finding code, scenario) pairs where each fault shows.

## Why the order changed

Phases 1 to 3 find faults only inside what someone thought of: hand-picked scenarios, checked against a simulator written from the same understanding as the plugin. The real generators, the SSH and Kubernetes collectors and metrics-server never run in CI. Until that changes, any fault outside the model is found by the user running the macro against a real API node, which is what this plan set out to end.

So the work that finds faults without the user now comes before the fixes: generated scenarios, metamorphic relations, and the real stack in CI (Layer C, which takes in Layer A). Real runs against real API nodes are kept, but only to check that the simulator and Layer C still match reality, not as the way faults are found.

**Changed again on 2026-12-12: the verdict refactor comes first (phase 4).** The generated scenarios and metamorphic relations would otherwise be written on regular expressions over the report's wording, then rewritten on the verdict when it arrives. On the verdict, each relation is a comparison of data. The refactor fixes nothing and changes no text, so faults are still found before any is fixed: only the fixes wait. Writing every judgement into `decide()` and listing the `CONFLICTS` pairs also makes each rule explicit, which tends to show inconsistencies of the F11 kind. This means phase 4 changes the plugin, although not its behaviour. It needs no release of its own and ships with the first fix release (phase 7).

## Refactor corpus (phase 4)

The 20 snapshots are too few to prove that the refactor changed no text: a branch that none of them reaches could change unseen. So before step 1:

- Record a temporary corpus (done: `tests/refactor_corpus.py`): every scenario in `scenarios.py`, for each generator and test mode it allows, with the ramp on and off, and with a few CPU sampling phases. That is a few hundred reports, normalised the same way as the snapshots (`as_text`), plus each run's macro log.
- Keep it out of the repository (for example under `/tmp`), with a script in `tests/` that records it and compares against it.
- After each commit of steps 1 to 3, every report and log must be byte-identical. The only exception is the new `BENCHMARK VERDICT` line, which the comparison ignores.
- Delete the corpus after step 3. The snapshots and the verdict rules take over.

## Generated scenarios (phase 5)

The rules state general claims, so they can be checked on scenarios nobody wrote. Built on the verdict from phase 4:

- A seeded generator draws server, node, generator and form settings from the scenario axes (including combinations of behaviours), runs the macro in the simulator, and compares its `BENCHMARK VERDICT` with `expected(run)`.
- About 50 draws on every push; several thousand nightly, with the seed printed so a failure can be repeated. A failing draw is shrunk to the smallest settings that still fail and added to `scenarios.py`.
- Use `hypothesis` if its shrinking works with the simulator's run time; otherwise a plain seeded generator.
- **Undefined cases.** Some combinations have no agreed right answer (for example a collapse, a saturated generator and a failed reading together). `expected(run)` returns "undefined" for a finding it has no rule for, and the draw is recorded, not failed. The nightly job reports how many draws were undefined and for which codes, which shows the next rules to write.
- **Nightly reporting.** A failing nightly run opens a GitHub issue, or comments on the open one, with the seed and the shrunk settings. A red scheduled run on its own is easy to miss.
- **Mutation testing, once.** When `decide()` exists, run a mutation tool (for example `mutmut`) on `benchmark_verdict.py` and note which changed thresholds or conditions no test catches. Add rules or scenarios for those. Not part of CI.

## Metamorphic relations (phase 5)

These need no known right answer, so they still catch faults where the simulator itself is wrong. Each compares the verdicts of two runs and is checked on generated scenarios. Ramp steps are discrete and verdicts have thresholds, so each relation holds only within one ramp step, and only for draws whose figures are away from the thresholds:

- More capacity never lowers the peak or the recommended concurrency.
- Making every request slower never raises throughput.
- Adding an idle second node does not change the verdict; adding a busy one is reported.
- Failures added only above the peak do not change the peak.
- The same server through python, vegeta and ab gives the same verdict (in phase 3 for chosen scenarios; extended to generated ones).
- Moving the CPU sampling phase, or scaling throughput a few percent away from a threshold, does not change the verdict (likewise).

## Layer C: the real stack in CI (phase 6, spike in phase 4)

The collectors do not depend on what the server is, so no DSS API node is needed. This takes in Layer A.

- **Test server.** A small HTTP server answering the API node's predict URL and response shape, with a scripted CPU cost per request (busy loop), a worker limit, and a queue that answers 503 "Request queue is full" when full; also Layer A's behaviours (stalls, a slow last response, HTTP/1.0 close). Its request log and its known CPU cost per request are the truth.
- **SSH mode.** The test server in a container with `sshd`. The real `SSHCollector` reads the container's `/proc`.
- **Kubernetes mode.** A `kind` cluster with metrics-server (`--kubelet-insecure-tls`), the test server as a Deployment with a CPU limit, and a ServiceAccount with the RBAC the docs ask for. The real `K8sCollector` reads `metrics.k8s.io`. This exercises the real reading timing behind the 0.7.43 to 0.7.49 bugs, and the RBAC calls.
- **Generators.** The real python, ab and vegeta generators against both. CI installs `apache2-utils` and a pinned, checksummed vegeta release.
- **Checks.** The same `report_rules.check`, with the truth taken from the server log and the CPU model, not from the simulator. Counts exact; requests/s and percentiles within 10 to 20% (delays of 50 ms or more); CPU within a margin set from the first runs (shared runners are noisy). Only verdicts that hold far from their thresholds: CPU-bound, not the limit, requests failed, queue full.
- **Calibration.** Record the metrics-server reading times and windows seen in `kind`, and check that the simulator's constants (`K8S_SPAN_S`, `K8S_EVERY_S`, `K8S_PUBLISH_DELAY_S`) cover them. Save real ab and vegeta output as fixtures and check that the simulator's fakes produce the same shape.
- **Where it runs.** A separate workflow on push to `main` and nightly, so pull requests stay fast.
- **First step: a spike.** Before building the rest, a workflow that only starts `kind` and metrics-server and reads one pod's CPU, run several times on GitHub Actions to see whether it is reliable and how long metrics-server takes to publish a first reading. It cannot be tried locally: Docker is not installed on the development machine. If it is not reliable, Kubernetes mode stays simulated and phase 9 carries that risk. Run it during phase 4, so its answer is known before phase 6 is planned in detail.

**Spike result (2026-12-12): reliable, so phase 6 builds the Kubernetes part of Layer C.** 8 runs of `.github/workflows/k8s-spike.yml` (kind preinstalled on `ubuntu-24.04`, metrics-server v0.7.2, 5 minutes of polling every 2 s, about 6.5 minutes per job). The cluster, metrics-server and the pod came up in all 8. 7 runs passed; the other stopped in the spike's own poller, which could not parse a window of `369ms` (since fixed, and a ninth run with the fix passed; it is not in the figures below). 128 readings:

| | Seen in `kind` | `tests/simulator.py` |
|---|---|---|
| First reading after container start | 15 to 24 s (8 runs) | |
| CPU of one busy loop under a 500m limit | 497m to 502m, median 500m | |
| `window` | 4 to 33 s, median 15; 5th to 95th percentile 10 to 20; one of 0.37 s | `K8S_SPAN_S` = 15 |
| Between reading timestamps | 5 to 33 s, median 15; 76% within 13 to 20 | `K8S_EVERY_S` = 13 to 20 |
| Timestamp to first seen (includes up to about 2 s of polling) | 0.3 to 16.5 s, median 7.4; 70% within 3 to 12 | `K8S_PUBLISH_DELAY_S` = 3 to 12 |

For phase 6:

- The simulator's constants have the right middle but miss both tails. Widen them when calibrating, and let the simulator's window vary.
- Do not assert on reading times or counts in `kind`. Check CPU only against settled readings; the margin for a real test server is still to be set, as the busy loop above is the steadiest load there is.
- To check in the plugin (now F14 in the faults table): it takes every reading to average 15 s (`K8S_METRICS_WINDOW_S`) and ignores the `window` field. 53 of the 128 windows were longer than 15 s, so a reading counted as settled can include load from before its step.

Not covered by Layer C: how the report looks in DSS, the DSS API node's own queueing and threading, and environments unlike anything modelled (proxies, other metrics-server versions).

## Structured verdict

Phase 4 changes how the plugin builds the report text: a new `benchmark_verdict.decide()` works out numbers and finding codes, precedence between findings is one table, and `benchmark_report.py` only renders templates. The plugin design, the order of work and the open questions are in [dev/report-verdict.md](../dev/report-verdict.md). Read it before starting phase 4. This section covers only the test side.

How it is checked:

- **Steps 1 to 3 change no text.** The snapshots must stay byte-identical; that is the proof that pulling out the decisions changed nothing.
- **Step 5 (phase 7) fixes one fault per commit.** Each removes its strict xfail and updates the snapshots, with the diff read.

### How the tests change

- **Truth as a verdict.** `simulator.py` gains `expected(run)`, which returns the expected `kind`, numbers and the findings that must or must not appear. It is written from the simulator's own constants, not imported from the plugin.
- **`report_rules.py` is split in two.**
  - Verdict rules compare the `BENCHMARK VERDICT` line with `expected(run)`: numbers within rounding, and codes present or absent.
  - Rendering rules check that the `data-finding` codes in the HTML equal the verdict's findings, in the same places. They also check that each finding's template filled with no `None`, `nan` or "X% to X%", that tags are balanced, and that server error text is escaped.
  - The current regular-expression rules stay until each one has a verdict equivalent, then they are removed.
- **New tests.** `MESSAGES` covers every code and variant. Rendering each one with sample data gives clean text. No pair in `CONFLICTS` appears in any scenario's verdict.
- **Known faults** are listed by code, with the (code, scenario) pairs from phase 5. `test_known_faults.py` keeps strict xfails.
- **Snapshots** stay as the check on wording. `as_text` already drops the tags, so `data-finding` does not change them.

## Phases

| Phase | Content | Done when |
|---|---|---|
| 1 | Setup, CI, form and docs checks | CI green on the current tests (done) |
| 2 | Simulator, structure matrix, rules, past bugs | The new tests fail on the commit before each fix in the past-bugs table (done) |
| 3 | Behaviour and node scenarios, snapshots, stability, cross-generator | F1 to F13 each caught by a rule (done) |
| 4 | Verdict refactor: Layer C spike alongside; refactor corpus; steps 1 to 4 of [dev/report-verdict.md](../dev/report-verdict.md#order-of-work) | Corpus and snapshots byte-identical through steps 1 to 3; every claim in the report comes from a finding code; rules check the verdict and the `data-finding` codes; no `CONFLICTS` pair in any scenario; the spike's answer recorded |
| 5 | On the verdict: known faults hidden per (code, scenario), not per rule; generated scenarios; metamorphic relations; one mutation-testing pass | Every rule active wherever no known fault applies; nightly sweep running and reporting to an issue; 5 nightly sweeps in a row with no new fault; new faults added to the faults table |
| 6 | Layer C: test server, SSH container, `kind` cluster (if the spike says it is reliable), real generators, calibration | Three generators and both collectors checked against the server log in CI; simulator constants cover what `kind` showed |
| 7 | Fix what the report concludes (F1, F2, F3, F7, F11, F12): steps 5 and 6 of [dev/report-verdict.md](../dev/report-verdict.md#order-of-work); release | Those expected failures gone |
| 8 | Fix the rest (F4 to F6, F8 to F10, F13, F14 once reproduced, and anything phases 5 and 6 found); capture block in the macro log; release | No expected failures left |
| 9 | Release check: one real SSH and one Kubernetes run per release, compared with the simulator and Layer C | A mismatch is a fault in the simulator, Layer C or the plugin: find out which, then fix it there |

Until a fault is fixed, its test is `xfail(strict=True)`, so CI stays green and a fix cannot go unnoticed.

F8 (vegeta drain) is fixed after phase 6, because the fix depends on how real vegeta ends a run. The fixes are split into two releases so that each real-run check covers fewer changes.

The capture block (phase 8) is a bundle change: the macro writes step results, CPU readings and the verdict to its log as one JSON block, which phase 9 compares with the simulator. Remove host names, IPs, pod names and keys before committing a capture: the repository is on GitHub.

## What stays manual

- How the form and report look in DSS.
- How the DSS API node itself behaves under load (its queue and threads): Layer C uses a test server.
- Environments unlike anything modelled. A real run per release, and when DSS, metrics-server or a generator version changes (phase 9).

## Decisions (agreed 2026-12-11 and 2026-12-12)

| Question | Decision |
|---|---|
| Fix the faults found within this work? | Yes, phases 7 and 8, as their own releases |
| Order of the remaining work | Checks that find faults without a real API node (phases 5 and 6) come before the fixes; real runs only calibrate |
| Order, changed 2026-12-12 | The verdict refactor, with no change to the text, comes first (phase 4), so phase 5's checks are written on the verdict. The Layer C spike runs alongside it |
| What the report says when requests fail (F1) | When no ramp step has at least 99% successful requests: no peak or recommendation, only a "results not usable" box with the error kinds. The same box for a single run with over 1% failures in closed loop |
| Several nodes (F2) | Judge saturation by the busiest node, as ramp steps already do |
| Add the capture block to the bundle (phase 8)? | Yes |
| How report text is built (2026-12-12) | Decide, then render: `benchmark_verdict.decide()` returns numbers and finding codes, precedence is one table, `benchmark_report.py` only renders templates. Details in [dev/report-verdict.md](../dev/report-verdict.md) |

## Working rules

- Commit, push and build only when the user asks or agrees, each time.
- Releases bump `plugin.json` and add a `docs/changelog.md` entry. Test-only changes do not change the bundle (`build.sh` leaves out `tests/`).
