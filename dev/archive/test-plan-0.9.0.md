# Test plan

> Archived: the test plan as it stood at the 0.9.0 release (2026-12-13), with the full detail of phases 1 to 8. The current plan is [tests/TEST_PLAN.md](../../tests/TEST_PLAN.md).

Status on 2026-12-13: **phases 1 to 5 done. Phase 6 (Layer C) built; its simulator calibration is open. Phase 7 done: released as 0.8.0. Phase 8 done: released as 0.9.0. Phase 9 not started.**

## Pick up here

**State.** Plugin 0.9.0: the verdict refactor (phase 4), the phase 7 fixes and the phase 8 fixes and capture block. Everything is committed and pushed.

**Done in phase 4:**

- **Findings list checked.** Every claim in `benchmark_report.py` and `runnable.py` maps to a code in [dev/report-verdict.md](report-verdict.md#3-findings) (mapping in "Where each code comes from"). Three places show one code twice ("What the check found" there): decide them at step 1.
- **Refactor corpus recorded**: see [Refactor corpus](#refactor-corpus-phase-4).
- **Layer C spike: reliable**, so phase 6 builds the Kubernetes part. It also found suspected fault F14. See [Layer C](#layer-c-phase-6).
- **Step 1 of the verdict refactor.** `python-lib/benchmark_verdict.py` has the named thresholds, `evidence()`, `decide()` and `SUPPRESSES`. `_capacity_lines`, `_tail_lines`, `single_run_lines` and `inconclusive_summary_*` render `decide()`'s findings. Each commit left the corpus identical and the snapshots unchanged; `tests/test_verdict.py` adds 6 tests. What steps 2 and 3 must keep (one finding per code, `where` as a list, the `SUPPRESSES` rows) is in [dev/report-verdict.md](report-verdict.md#step-1-as-built-2026-12-12).

- **Step 2 of the verdict refactor.** Every claim in the report now comes from `decide()`: the section notes of `benchmark_report.py` and the inline notes of `runnable.py` render its findings, one per code, with `where` listing the places (`summary`, `main`, `ramp`, `warnings`). Each commit left the corpus identical and the snapshots unchanged. See [dev/report-verdict.md](report-verdict.md#step-2-as-built-2026-12-12).
- **Step 3.** The sentences are templates in `MESSAGES`, rendered by `render_html` and `render_text`; findings carry `data-finding` in the report and the verdict is logged. See [dev/report-verdict.md](report-verdict.md#step-3-as-built-2026-12-12).
- **Step 4.** `tests/expected.py` says what each simulated run's verdict should hold, and the rules check the verdict instead of the wording. The refactor corpus is deleted. See [dev/report-verdict.md](report-verdict.md#step-4-as-built-2026-12-12).

**Phase 6 (Layer C) built** (2026-12-12): `.github/workflows/layer-c.yml`, started by hand, runs the real python, ab and vegeta generators and the real SSH and Kubernetes collectors against `tests/layer_c/server.py`, in an SSH container and in `kind`. Every check passed in the last 2 runs (the first found F15). Last run: https://github.com/boonleeeu-dataiku/dku-plugin-benchmark/actions/runs/48989094187. It found F15 and gave the first real evidence for F14. Open: the simulator calibration, the whole macro under Layer C, and the fixtures. See [Layer C as built](#layer-c-as-built-2026-12-12).

**Phase 5 done** (2026-12-13), see [Generated scenarios](#generated-scenarios-phase-5):

- Generated scenarios: 50 draws on every push; large runs by hand with `python tests/generated.py`. The last two, seeds 0 to 19999 and 500000 to 519999 on the final state, found nothing.
- Six metamorphic relations in `tests/test_metamorphic.py`.
- One mutation pass on `benchmark_verdict.py`.
- F14 reproduced in the simulator.
- **New faults F16 to F23**, recorded as strict xfails, none fixed. F16, F19, F22 and F23 join phase 7 (decided 2026-12-13); the others go to phase 8.

**Phase 7 done, released as 0.8.0** (2026-12-13, commits `d4f4753` to `24c0f10`, then the release commit): F1, F2, F3, F7, F11, F12, F16, F19, F22 and F23 fixed, one commit each (F7 and F11 together), plus a follow-up that fixes a fault the F1 commit introduced, two wording follow-ups and the verdict's schema 2. `OVERLOAD_CPU_PCT` is 90. What each fix changes in the report, with before and after text and the open questions, is in [dev/phase7-review.md](phase7-review.md). The F12 fix left a measurement fault of its own, recorded as F24 (phase 8). The nine review questions are decided (2026-12-13); Q3 (`442cf2d`) and Q8 (`a8b886e`) changed the report, Q9 is in the F24 row. Suite: 668 passed, 28 skipped, 14 xfailed. Before the release, `tests.yml` passed on Python 3.9, 3.10 and 3.11, and Layer C passed in both modes, on `24c0f10`.

**Phase 8 done, released as 0.9.0** (2026-12-13, commits `e506cd7` to `9b678f3`, then the docs commits, the log header fix `eb76d47` and the release commit): F4, F5, F6, F8, F9, F10, F13, F14, F15, F17, F18, F20, F21 and F24 fixed, plus F25 (found while fixing F14, fixed with F9 and F21), one commit per fault (F5 with F13, F9 with F21 and F25), a wording follow-up for F14 and one commit of follow-ups found by the 20,000 draws (F8, F13, F20). The capture block is in (`BENCHMARK CAPTURE`, `python-lib/benchmark_capture.py`). No known fault is left. What each fix changes in the report, the Layer C checks to run after the push and the open questions are in [dev/phase8-review.md](phase8-review.md). Final checks on `551393d`: suite 691 passed, 31 skipped, no xfail; 20,000 generated draws (seeds 0 to 19999), 0 problems; metamorphic relations at 300 draws, 6 passed.

**Next: phase 9**: one real SSH and one real Kubernetes run with 0.9.0, each compared with the simulator through its `BENCHMARK CAPTURE` line (remove host names, IPs, pod names and keys before committing a capture). Check there the SSH reading span of 1.2 s and the run-length advice with repeats (phase 8 review answers). Before the release, `tests.yml` passed on Python 3.9, 3.10 and 3.11, and Layer C passed in both modes, on `18263d3`. Phase 6 follow-ups (calibration of the simulator's metrics-server timings, the whole macro under Layer C, fixtures) are separate.

**Before starting.** Releases are also made from other sessions: fetch, read `git log`, and take the next free version number. On a fresh machine:

```
python3 -m venv /tmp/bench-venv && /tmp/bench-venv/bin/pip install -r requirements-dev.txt
/tmp/bench-venv/bin/python -m pytest tests
```

## Goal

Reports that are accurate and consistent with what the load generator got back, checked automatically, so that a release does not depend on a person running real tests and comparing reports.

"Correct" means four things, each with its own tests:

| | Question | Tested by |
|---|---|---|
| Measurement | Do the generators and collectors count and time what the server and node really did? | Layer C |
| Reporting | Do the report's numbers equal the measurements, everywhere they appear? | Layer B |
| Conclusions | Is every verdict, recommendation and warning justified by those numbers? | Layer B |
| Consistency | Does the same behaviour give the same conclusions across generators, test modes and repeat runs? | Layers B and C |

Layer B is the whole macro run against a simulated node (built: `tests/simulator.py`, `tests/report_rules.py`). Layer C is the real generators and collectors against a test server in GitHub Actions, started by hand (phase 6).

## Where things are

| What | Where |
|---|---|
| Function-level tests | `tests/test_{collectors,loadgen,report,runnable_report}.py` |
| Simulated node and what it fakes; report rules; whole-macro scenarios | `tests/simulator.py`, `tests/report_rules.py`, `tests/test_simulated_runs.py` |
| Behaviour scenarios, snapshots, stability, known faults | `tests/scenarios.py`, `tests/test_{behaviour_runs,snapshots,stability,known_faults}.py`, `tests/snapshots/` |
| What each run's verdict should say | `tests/expected.py`, checked against the code list and `CONFLICTS` by `tests/test_verdict_rules.py` |
| Generated scenarios and metamorphic relations (phase 5) | `tests/generated.py`, `tests/test_generated.py`, `tests/test_metamorphic.py` |
| Each verdict threshold and branch from both sides | `tests/test_verdict_thresholds.py` |
| Refactor corpus script (phase 4) | `tests/refactor_corpus.py` |
| Form and docs checks (form names, thresholds, links and anchors) | `tests/test_form_docs.py` |
| CI | `.github/workflows/tests.yml`: the whole suite on Python 3.9, on push to `main` and pull requests; the only automatic check. Other Python versions by hand (Run workflow, input `python`). Layer C, by hand: `.github/workflows/layer-c.yml` |
| Layer C: test server, container, `kind` manifests, checks | `tests/layer_c/` (`layerc.py` lists the `LAYER_C_*` settings; without them every test there skips) |
| Macro orchestration and report assembly | `python-runnables/ab-benchmarking/runnable.py` (`run`, `_utilization_html`, `_python_report_html`) |
| Form (not strict JSON: it has `/* */` comments) | `python-runnables/ab-benchmarking/runnable.json` |
| Collectors, ramp, capacity and CPU rules | `python-lib/benchmark_collectors.py` |
| Summary text and HTML | `python-lib/benchmark_report.py` |
| Load generators | `python-lib/benchmark_loadgen.py` |

- New tests build on `tests/test_runnable_report.py`: stubbed `dataiku` modules, `_run_config`, `_QuietCollector`, `_FailingCollector`, and the full-`run()` test with a faked `run_load`.
- Locally, tests whose packages are missing are skipped; with `CI` set, the run fails instead.
- Line coverage is not the target: `benchmark_report.py` was at 98% when most of these faults were found.

## Open faults

All present in 0.7.50; F24 was split from F12 when it was fixed. The faults not yet fixed each have a strict expected failure in `tests/test_known_faults.py` (F15 in `tests/layer_c/test_generators.py`); a fixed fault's row says so, and its expected failure is gone.

| # | Fault | How known |
|---|---|---|
| F1 | Every request fails (HTTP 401) with the ramp on: "Peak throughput: about 900 requests/s ... Recommended concurrency: 1" | reproduced; **fixed in phase 7** (`d4f4753, 03da4ac, 62365f3`; released in 0.8.0) |
| F2 | Two hosts or pods, one at 100% CPU and one at 4%: the summary averages them to 52% and gives no saturation warning. Ramp steps use the busiest node instead. (0.7.50 added measured CPU to the no-ramp summary for a single host or pod only.) | reproduced; **fixed in phase 7** (`c18119b, 79d6114`; released in 0.8.0) |
| F3 | Kubernetes with several replicas: the note says "100% = N cores" with N summed over all pods, but each pod's CPU % is relative to its own limit | reproduced; **fixed in phase 7** (`05b3a47`; released in 0.8.0) |
| F4 | The ramp's "no CPU reading" note asks for steps of at least 30 s; the run is refused below 45 s | reproduced; **fixed in phase 8** (`e17a285`; released in 0.9.0) |
| F5 | The short-run note says the SSH collector samples every 5 s; it samples every 1 s | reproduced; **fixed in phase 8** (`88547ec`; released in 0.9.0) |
| F6 | One failure in 100,000 prints "with 0.0% of requests failing" | reproduced; **fixed in phase 8** (`d5deca0`; released in 0.9.0) |
| F7 | Open-loop rate above the ramp's peak says "the node was overloaded" with no CPU reading and no failures (0.7.30 removed this claim elsewhere) | reproduced; **fixed in phase 7** (`9a3bd02`; released in 0.8.0) |
| F8 | vegeta throughput includes the wait for the last responses; the Python generator excludes it (0.7.34, 0.7.36). The same server can give different requests/s | reproduced; **fixed in phase 8** (`50f4eb8`; released in 0.9.0) |
| F9 | The macro log's `measured_node_cpu_main_run` keeps the Kubernetes start-of-run readings that the report table leaves out | reproduced; **fixed in phase 8** (`d2d77bd`; released in 0.9.0) |
| F10 | SSH with 5 s ramp steps: a step's CPU includes the reading left over from the step before (99% shown as 91%) | reproduced; **fixed in phase 8** (`9305c93`; released in 0.9.0) |
| F11 | After a collapse the main-run note says "an overloaded node" whenever CPU was measured, even at 40% | reproduced; **fixed in phase 7** (`9a3bd02`; released in 0.8.0) |
| F12 | A server slower than a ramp step: the summary says to tick "Run a concurrency ramp" although it ran, and shows "about 0 requests/s" | reproduced; **fixed in phase 7** (`2692c0e`; released in 0.8.0) |
| F13 | The too-few-readings note says the reading mostly shows idle time when the ramp had just run, and for Kubernetes that a 15 s reading covers more than a 60 s run | reproduced; **fixed in phase 8** (`88547ec`; released in 0.9.0) |
| F14 | Kubernetes: the plugin takes every metrics-server reading to average 15 s (`K8S_METRICS_WINDOW_S`) and ignores the reading's own `window`. In `kind`, 53 of 128 windows were longer than 15 s (up to 33 s), so a reading counted as settled, or kept as inside the run, can include load from before its ramp step or before the main run. Layer C: 3 readings in 3 runs where the 15 s assumption is off by more than 10 points. In one, a reading with a 17.8 s window read 69.9%, matching the pod's cgroup over those 17.8 s (68.9%); the 15 s the plugin assumes held 82% | seen in Layer C; reproduced in the simulator with `Server(window=(25, 33))`: an idle-node main run after the ramp shows 52% peak CPU where the node used 26%, under the note that every reading used was taken well after the run began. Fix in phase 8 by reading `window` per reading; **fixed in phase 8** (`e506cd7, cb092a8`; released in 0.9.0) |
| F15 | vegeta: an error's label is cut to 60 characters (`parse_vegeta_json`). vegeta's error text starts with `Post "<URL>": `, so for an ordinary URL the label keeps the URL and loses the error kind: a timeout shows as `Post "http://127.0.0.1:8080/public/api/v1/svc/ep/predict": c`, and different errors of one URL can share a label | found by Layer C; strict xfail `test_vegeta_error_label_names_the_error_kind` (runs in `tests.yml`, no server needed). Fix in phase 8: drop the `Post "<URL>": ` prefix before cutting; **fixed in phase 8** (`ddc3bf6`; released in 0.9.0) |
| F16 | SSH main run of a few seconds: the table and summary average a reading that began before the run. A node at 99% is shown at 90% with no saturation warning, and with slow requests the lower figure turns the whole run into "connection delays" | found by generated scenarios; reproduced; **fixed in phase 7** (`5d4c7aa`; released in 0.8.0) |
| F17 | With a ramp that had no failures, the Python or vegeta closed-loop main run's failures (30% of them, say) are not in the capacity summary | reproduced; **fixed in phase 8** (`9d60cc4`; released in 0.9.0) |
| F18 | Apache Bench, server slower than about 1 s: a timed ramp step's mean time per request is wall time x concurrency / completed requests, which counts the unfinished ones, so the report says requests were delayed before being served and gives no result | found by generated scenarios; reproduced in the simulator with ab's own formula; **fixed in phase 8** (`f18d618`; released in 0.9.0) |
| F19 | A ramp step with failed requests takes a pod to its CPU limit: the summary says both "the pod is at its CPU limit" and "the node was not the limit" (at the peak, a lower step) | found by generated scenarios; reproduced; **fixed in phase 7** (`7a362e5`; released in 0.8.0) |
| F20 | "11 concurrent request": the capacity summary uses the singular after any number ending in 1 | reproduced (kept by the phase 4 refactor); **fixed in phase 8** (`e03e87b`; released in 0.9.0) |
| F21 | Repeated main runs with a metrics-server slower than usual: when leaving out the pauses between repeats would leave fewer than 2 readings, all are kept, and the note says all were taken well after the run began | found by generated scenarios; reproduced; **fixed in phase 8** (`d2d77bd`; released in 0.9.0) |
| F22 | The load generator is saturated and the same ramp step has a failed request: the ramp stops "for errors", and a peak and recommendation are given instead of "limited by the load generator" | found by generated scenarios; reproduced; **fixed in phase 7** (`97114ba`; released in 0.8.0) |
| F23 | An open-loop run, or one repeat of it, fails entirely: the first line is about that run, "about 0 requests/s ... (mean n/a)" | found by generated scenarios; reproduced; **fixed in phase 7** (`0621ec2`; released in 0.8.0) |
| F24 | A ramp step shorter than one response: the Python generator counts no request in it, so the ramp table and chart show 0 requests/s (true 7.2). When every step that succeeded is such a step, the peak and recommendation fall on a step with failed requests | split from F12 at its fix (2026-12-13): the summary no longer says to tick the ramp, but the step's figure is still 0; found by generated scenarios. Phase 8. Decided (2026-12-13): the fix also judges a ramp with only one usable step as unusable (no peak or recommendation from it); **fixed in phase 8** (`254bc50`; released in 0.9.0) |
| F25 | Kubernetes, metrics-server windows longer than 15 s (25 to 33 s): fewer than 2 readings of the main run began inside it, so the plugin keeps those that began before it, and the summary judges the pod's CPU on them ("saturated, 95%" from the ramp's load) | found while fixing F14 (2026-12-13); strict xfail; **fixed in phase 8** with F9 and F21 (`d2d77bd`; released in 0.9.0) |

**Also seen by generated scenarios, the same causes as faults above** (each fix should be checked against these): F1, all requests failing also prints "Latency target ... not available for this load generator"; F2, the delay check uses the nodes' average CPU, so a slow tail with one node at 99% and one idle is "connection delays"; F8, vegeta's wait for late responses also lowers the load generator's CPU share and the main run's node CPU, and can make an open-loop rate look above the peak; F12, a ramp step shorter than the response time shows 0 requests/s, counts it as a collapse, and can advise a level whose requests failed.

**Fix order.** Faults are fixed in phases 7 and 8, after phases 5 and 6 have had a chance to find more. F1 and F2 most mislead a sizing decision, so they go first (phase 7); their fixes are agreed (see [Decisions](#decisions)). F16, F19, F22 and F23 also give wrong or contradictory conclusions, so they join phase 7; F16 sits with F2, since both are about which CPU readings count. F8 waits for phase 6, because its fix depends on how real vegeta ends a run.

**To fix a fault:** change the plugin, remove its entry from `KNOWN_FAULTS` in `tests/report_rules.py` and its row in `test_known_faults.py`, then update the snapshots (`UPDATE_SNAPSHOTS=1`) and read the diff. Several snapshots record faulty text on purpose, so each fix shows there.

**Known gaps in the current checks:**

- A known fault hides problems by rule name and finding code, and `_rule` in `tests/report_rules.py` gives a fault's name only in a run that has what the fault needs. In such a run (vegeta with a slow tail for F8, say) a second problem with the same codes goes unnoticed until the fault is fixed. Fixing F2 and F16 showed one each (both F8, now named so).
- Most generated draws have at least one finding with no agreed answer (most often the table notes, the ramp-against-main findings, and anything the run's kind removes). `python tests/generated.py` prints the count per code; those are the next rules to write.
- Not checked by any rule: Apache Bench main-run figures other than the request count; the latency lines in the charts.

## Past bugs to guard against

Each has a rule that fails on the code before its fix and passes after; 0.7.45 is held by the refusal test and the form checks.

| Version | Bug | Condition |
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

## Phases

Phases 1 to 3 are done: setup and CI; the simulator, rules and past bugs; behaviour scenarios, snapshots, stability and cross-generator checks, with F1 to F13 each caught by a rule.

| Phase | Delivers | Done when |
|---|---|---|
| 4 | Verdict refactor, steps 1 to 4 of [dev/report-verdict.md](report-verdict.md#order-of-work), using the refactor corpus. Layer C spike alongside (done) | Corpus and snapshots byte-identical through steps 1 to 3; every claim in the report comes from a finding code; rules check the verdict and the `data-finding` codes; no `CONFLICTS` pair in any scenario; the spike's answer recorded (done) |
| 5 | On the verdict: known faults hidden per (code, scenario), not per rule (done as a rule name given only in a run that has what the fault needs); generated scenarios; metamorphic relations; one mutation-testing pass | Every rule active wherever no known fault applies; generated scenarios running on every push; one large run (several thousand draws) with no new fault before the phase closes; new faults added to the faults table |
| 6 | Layer C: test server, SSH container, `kind` cluster, real generators, calibration | Three generators and both collectors checked against the server log in CI; simulator constants cover what `kind` showed |
| 7 | Fix what the report concludes (F1, F2, F3, F7, F11, F12, F16, F19, F22, F23): steps 5 and 6 of [dev/report-verdict.md](report-verdict.md#order-of-work); release | Those expected failures gone |
| 8 | Fix the rest (F4 to F6, F8 to F10, F13 to F15, F17, F18, F20, F21, and anything found later); capture block in the macro log; release | No expected failures left |
| 9 | Release check: one real SSH and one Kubernetes run per release, compared with the simulator and Layer C | A mismatch is a fault in the simulator, Layer C or the plugin: find out which, then fix it there |

**Why this order.** Phases 1 to 3 only find faults inside what someone thought of, and the real generators and collectors never run in CI; so the checks that find faults without a real API node (phases 5 and 6) come before the fixes, and real runs only calibrate. The verdict refactor comes first so that those checks compare data instead of matching the report's wording; it changes no text, so faults are still found before any is fixed.

- Phase 4 changes the plugin but not its behaviour. It needs no release of its own and ships with the first fix release (phase 7).
- Until a fault is fixed, its test is `xfail(strict=True)`, so CI stays green and a fix cannot go unnoticed.
- The fixes are split into two releases so that each real-run check covers fewer changes.
- The capture block (phase 8) is a bundle change: the macro writes step results, CPU readings and the verdict to its log as one JSON block, which phase 9 compares with the simulator. Remove host names, IPs, pod names and keys before committing a capture: the repository is on GitHub.

## What each phase needs

### Refactor corpus (phase 4)

The 20 snapshots are too few to prove that the refactor changed no text: a branch none of them reaches could change unseen.

- **Recorded** by `tests/refactor_corpus.py`: 1720 cases (every scenario x generator x test mode x ramp on/off x CPU sampling phases, plus latency-target, keep-alive, repeat and open-loop options on seven scenarios), report text (normalised by `as_text`, like the snapshots) and macro log each.
- **Where:** `/tmp/refactor-corpus`, not in the repository. If `/tmp` is cleared, record it again on the same commit. Record only on a commit with no plugin change, never after one.
- **Check:** `python tests/refactor_corpus.py compare` re-runs everything (10 s). After each commit of steps 1 to 3, every report and log must be byte-identical; it ignores the new `BENCHMARK VERDICT` line and the plugin version. Two runs on the current code were identical.
- **Deleted after step 4.** The snapshots and the verdict rules took over; the script stays.

### Structured verdict

Phase 4 test side; the plugin design is in [dev/report-verdict.md](report-verdict.md).

- **Steps 1 to 3 change no text.** Snapshots and corpus stay byte-identical: the proof that pulling out the decisions changed nothing.
- **Truth as a verdict.** `simulator.py` gains `expected(run)`, which returns the expected `kind`, numbers and the findings that must or must not appear. It is written from the simulator's own constants, not imported from the plugin.
- **`report_rules.py` is split in two.**
  - Verdict rules compare the `BENCHMARK VERDICT` line with `expected(run)`: numbers within rounding, and codes present or absent.
  - Rendering rules check that the `data-finding` codes in the HTML equal the verdict's findings, in the same places; that each finding's template filled with no `None`, `nan` or "X% to X%"; that tags are balanced; and that server error text is escaped.
  - Today's wording rules (grouped by kind in `report_rules.py`) stay until each has a verdict equivalent, then are removed.
- **New tests.** `MESSAGES` covers every code and variant, and rendering each with sample data gives clean text. No pair in `CONFLICTS` appears in any scenario's verdict.
- **Known faults** are listed by code, with the (code, scenario) pairs from phase 5. `test_known_faults.py` keeps strict xfails.
- **Snapshots** stay as the check on wording. `as_text` already drops the tags, so `data-finding` does not change them.
- **Step 5 (phase 7)** fixes one fault per commit; each removes its strict xfail and updates the snapshots, with the diff read.

### Generated scenarios (phase 5)

The rules state general claims, so they can be checked on scenarios nobody wrote.

- **Built.** `tests/generated.py` draws server, node, generator and form settings from the axes below (combinations included), runs the macro in the simulator and checks every rule, not only the verdict rules. A crash counts as a failure; a refusal (the macro stopping with its own message) does not. A plain seeded generator, not `hypothesis`: a draw is a dictionary of settings, and shrinking drops one setting at a time.
- **On every push** `tests/test_generated.py` runs draws 0 to 49. They are the same each time, so a push cannot fail for a scenario it did not touch; `GENERATED_SEED=<n>` starts elsewhere.
- **By hand:** `python tests/generated.py --draws 20000 [--start n]` (about 3 minutes on a laptop) prints each kind of problem with its smallest failing settings, and the count of undefined draws per code. A new kind is a new fault (a row and a strict xfail) or a gap in `expected(run)` or a rule. A failing draw worth keeping goes into `scenarios.py` or `test_known_faults.py`.
- **Undefined cases.** `expected(run)` returns "undefined" for a finding it has no agreed answer for, or a run too close to a threshold; the draw is not failed for it.
- **F14.** Reproduced: `Server(window=(min, max))` varies how long a reading averages; the default stays 15 s, so snapshots and draws are unchanged. The other calibration gaps (reading spacing, publish delay; see [Layer C as built](#layer-c-as-built-2026-12-12)) are still open.
- **Mutation testing, once** (done 2026-12-13, with a one-off AST script, not kept: 472 changes to `benchmark_verdict.py` one at a time). The suite caught 370. Most of the rest were thresholds and branches the simulator stays away from on purpose, so `tests/test_verdict_thresholds.py` now tries each from both sides; it catches 430. The 42 left: constants only step 5 will use, defaults no caller relies on, `or 0` fallbacks, comparisons that differ only at an exact tie, and a few values passed through to a sentence (for example the repeat count in the no-peak note).

| Axis | Values |
|---|---|
| Structure | generator (python, vegeta, ab) x test mode (black-box, SSH, Kubernetes) x ramp on/off. ab with Kubernetes is refused |
| Load options | vegeta open loop (below and above peak), repeats, latency target (met, exceeded, unmeasurable), keep-alive |
| Server behaviour | scales then flat; collapses past the peak; still climbing at the maximum; all fail; some 503 "queue is full"; rare single failure; fails in one repeat only; timeouts; slow tail with an idle node; stalled steps; noisy and erratic; slower than the step length |
| Node | CPU-bound; idle while throughput is flat; one node; two uneven nodes; pods with no CPU limit; one failed reading; collector dies |
| Generator | healthy; saturated |

### Metamorphic relations (phase 5)

Built in `tests/test_metamorphic.py`: 8 draws per relation on every push, `METAMORPHIC_DRAWS=300` by hand (5 minutes; all passed on 2026-12-13). These need no known right answer, so they still catch faults where the simulator itself is wrong. Each compares the verdicts of two runs on generated scenarios. Ramp steps are discrete and verdicts have thresholds, so each relation holds only within one ramp step and for draws whose figures are away from the thresholds:

- More capacity never lowers the peak or the recommended concurrency.
- Making every request slower never raises throughput.
- Adding an idle second node does not change the verdict, wherever the busy one is listed. Since the F2 fix, also asked with the ramp off and with a slow tail.
- Failures added only above the peak do not change the peak.
- The same server through python, vegeta and ab gives the same verdict (checked for chosen scenarios in phase 3; extended to generated ones, leaving out slow servers: F18).
- Moving the CPU sampling phase, or scaling throughput a few percent away from a threshold, does not change the verdict (likewise).

### Layer C (phase 6)

The real stack in CI. The collectors do not depend on what the server is, so no DSS API node is needed.

- **Test server.** A small HTTP server answering the API node's predict URL and response shape, with a scripted CPU cost per request (busy loop), a worker limit, and a queue that answers 503 "Request queue is full" when full; also stalled requests, a slow last response and HTTP/1.0 close. Its request log and its known CPU cost per request are the truth.
- **SSH mode.** The test server in a container with `sshd`. The real `SSHCollector` reads the container's `/proc`.
- **Kubernetes mode.** A `kind` cluster with metrics-server (`--kubelet-insecure-tls`), the test server as a Deployment with a CPU limit, and a ServiceAccount with the RBAC the docs ask for. The real `K8sCollector` reads `metrics.k8s.io`. This exercises the real reading timing behind the 0.7.43 to 0.7.49 bugs, and the RBAC calls.
- **Generators.** The real python, ab and vegeta against both. CI installs `apache2-utils` and a pinned, checksummed vegeta release; a missing tool fails in CI and skips locally.
- **Checks.** The same `report_rules.check`, with the truth taken from the server log and the CPU model, not from the simulator. Counts and error kinds exact; requests/s and percentiles within 10 to 20% (delays of 50 ms or more); keep-alive really reuses connections; timeouts and TLS verification behave as the form says; CPU within a margin set from the first runs (shared runners are noisy). Only verdicts that hold far from their thresholds: CPU-bound, not the limit, requests failed, queue full.
- **Calibration.** Check that the simulator's constants (`K8S_SPAN_S`, `K8S_EVERY_S`, `K8S_PUBLISH_DELAY_S`) cover the metrics-server reading times and windows seen in `kind`. Save real ab and vegeta output as fixtures and check that the simulator's fakes produce the same shape.
- **Where it runs.** A separate workflow, started by hand only (`workflow_dispatch`): before a release, and after a change to a generator or collector. It has a `timeout-minutes` limit and keeps its artifacts a few days. Replaces `k8s-spike.yml`, which is then deleted.

**Spike result (2026-12-12): reliable.** 8 runs of `.github/workflows/k8s-spike.yml` (kind preinstalled on `ubuntu-24.04`, metrics-server v0.7.2, 5 minutes of polling every 2 s, about 6.5 minutes per job). Cluster, metrics-server and pod came up in all 8; 7 passed, and the eighth stopped in the spike's own poller on a `369ms` window (fixed; a ninth run passed and is not in the figures). 128 readings:

| | Seen in `kind` | `tests/simulator.py` |
|---|---|---|
| First reading after container start | 15 to 24 s (8 runs) | |
| CPU of one busy loop under a 500m limit | 497m to 502m, median 500m | |
| `window` | 4 to 33 s, median 15; 5th to 95th percentile 10 to 20; one of 0.37 s | `K8S_SPAN_S` = 15 |
| Between reading timestamps | 5 to 33 s, median 15; 76% within 13 to 20 | `K8S_EVERY_S` = 13 to 20 |
| Timestamp to first seen (includes up to about 2 s of polling) | 0.3 to 16.5 s, median 7.4; 70% within 3 to 12 | `K8S_PUBLISH_DELAY_S` = 3 to 12 |

For phase 6:

- The simulator's constants have the right middle but miss both tails. Widen them when calibrating, and let the simulator's window vary.
- Do not assert on reading times or counts in `kind`. Check CPU only against settled readings. The margin for a real test server is still to be set: the busy loop above is the steadiest load there is.
- The plugin ignores the reading's `window` (F14).

#### Layer C as built (2026-12-12)

`.github/workflows/layer-c.yml`, `workflow_dispatch` only, two jobs on standard `ubuntu-24.04` runners, `timeout-minutes` 20 and 25, artifacts kept 5 days (server log extracts, the real ab and vegeta output, every Kubernetes reading with its cgroup truth, `results.json`; the job summary prints the figures). It takes about 3 minutes for SSH and 8 for Kubernetes. vegeta 12.13.0 and the metrics-server v0.7.2 manifest are checked against pinned SHA-256s. The SSH key, the password, the TLS certificate and the ServiceAccount tokens are made for each run; none is in the repository.

- **Test server** (`tests/layer_c/server.py`, standard library only). It answers the predict URL with the API node's response shape. CPU per request is a busy loop on thread CPU time, plus a delay and a worker limit. A queue that answers 503 "Request queue is full", stalled requests and an HTTP/1.0 close mode are set per test with `POST /_config`. Each request is logged with its connection, connection reuse, status, `Authorization` header and times, and `/_stats` gives the container's cgroup CPU counter. `/_burn` busy-loops k cores for a set time.
- **SSH job.** The server runs in a container with `sshd` (host network, so `/proc/stat` is the runner's, as on an API node host). The real `SSHCollector` connects with a key file, a key pasted on one line, and a password, and a wrong password stops it. Burning 2 of 4 cores raised the readings by 50.1 to 50.4 points in 3 runs (50 expected), at one reading per 1.00 s. Under request load, the machine reading covered the server's own cgroup use. Also TLS: python and vegeta fail on the self-signed certificate when verifying and pass with verification off.
- **Kubernetes job.** `kind` with metrics-server and the server as a Deployment with a 500m CPU limit behind NodePort 30080. `bench-reader` has exactly the RBAC in `docs/test-modes.md`, and that is enough. `bench-no-metrics` (pods only) makes the collector fail at start with 403. The real `K8sCollector` (5 s polling) is checked against the pod's cgroup over each reading's own `window`, through idle, burn (one core, so 100% of the limit), request load and idle phases. Max difference 7.2, 6.8 and 3.5 points of the limit in the three runs. Burn readings 99.7 to 100.2%, idle readings 0.2 to 1.9%.
- **Generators**, in both jobs. Python (fixed count, timed, keep-alive on and off, 503s, timeout, API key), ab (`runnable.py`'s command line: count, 503s, `-k`, `-k` against an HTTP/1.0 closing server gives 0 keep-alive requests, `-t`) and vegeta (closed loop, open loop, keep-alive, 503s, timeout). Requests and error counts equal the server log exactly. ab's `Failed requests` plus `Non-2xx` counts each 503 once. Throughput is within 1% of the server's rate, and p50 within 1.2 ms of the server's time, with 50 ms requests. vegeta's open-loop arrival rate was 30.0/s for 30 requested.
- **How the generators end a run** (for F8): with 1.5 s requests, 4 workers and a 4 s run, vegeta waited for its last responses (13 requests, wall 6.0 s, 2.16 requests/s), while Python counted 12 requests over its 4 s window (2.0 requests/s). ab `-t 3` with 4 workers reported 54 requests where the server received 57: it drops the requests still on their way at the end.

**Calibration gaps** (3 runs, 54 metrics-server readings, 2026-12-12). tests/simulator.py was not changed: another session relies on its snapshots. Do this as a phase 5 follow-up, together with F14:

| | Seen in Layer C | `tests/simulator.py` |
|---|---|---|
| `window` | 10.3 to 28.2 s, medians 15.7 to 16.7; 49 of 54 not within 15 +/- 0.5 s | fixed `K8S_SPAN_S` = 15 |
| Between reading timestamps | 10 to 28 s, medians 15 to 16; 13 of 51 outside 13 to 20 | `K8S_EVERY_S` = 13 to 20 |
| Timestamp to first seen (polled every 2 s) | 1.5 to 22.6 s, medians 6.9 to 9.9; 9 of 54 outside 1 to 14 | `K8S_PUBLISH_DELAY_S` = 3 to 12 |
| SSH reading spacing | 1.00 s | `SSH_SPAN_S` = 1 |
| ab text | real output has `Failed requests`, `Non-2xx responses` and `Keep-Alive requests` in the places the parsers expect (artifact `ab-*.txt`) | the fake prints the same lines; its `Failed requests` is always 0, as with the real server |
| vegeta JSON | real lines also carry `attack`, `seq`, `bytes_in`, `bytes_out`, `method`, `url`, `headers`, and an error text that starts with `Post "<URL>": ` (F15) | the fake writes `code`, `error`, `latency`, `timestamp`, `body`, and the error `503 error` or `timeout` |

**Not built yet in Layer C** (follow-ups): the whole macro (`runnable.run`) against the real stack with `report_rules.check` and truth from the server log. Real ab and vegeta output saved as fixtures in the repository, with a test that the simulator's fakes match their shape (today it is only kept as an artifact). The slow-last-response and stalled-step server behaviours in a ramp. The CPU margins (10 points against the cgroup, 12 for SSH) come from 3 runs: widen them only if a run shows noise, never to pass a fault.

## Decisions

Agreed 2026-12-11 to 2026-12-13.

| Question | Decision |
|---|---|
| Fix the faults found within this work? | Yes, phases 7 and 8, as their own releases |
| Order of the remaining work | Verdict refactor first, with no change to the text (phase 4), Layer C spike alongside. Then checks that find faults without a real API node (phases 5 and 6), then the fixes. Real runs only calibrate |
| What the report says when requests fail (F1) | When no ramp step has at least 99% successful requests: no peak or recommendation, only a "results not usable" box with the error kinds. The same box for a single run with over 1% failures in closed loop |
| Several nodes (F2) | Judge saturation by the busiest node, as ramp steps already do |
| Kubernetes part of Layer C | Built in phase 6: the spike showed `kind` with metrics-server is reliable on GitHub Actions |
| Add the capture block to the bundle (phase 8)? | Yes |
| Which new faults join phase 7 | F16, F19, F22 and F23 (wrong or contradictory conclusions). F15, F17, F18, F20 and F21 go to phase 8 |
| `OVERLOAD_CPU_PCT` | 90, the same as `SATURATED_CPU_PCT`: "overloaded" needs measured CPU of at least 90%, or failed requests |
| How report text is built | Decide, then render: `benchmark_verdict.decide()` returns numbers and finding codes, precedence is one table, `benchmark_report.py` only renders templates. Details in [dev/report-verdict.md](report-verdict.md) |

## What stays manual

- How the form and report look in DSS.
- How the DSS API node itself behaves under load (its queue and threads): Layer C uses a test server.
- Environments unlike anything modelled (proxies, other metrics-server versions). A real run per release, and when DSS, metrics-server or a generator version changes (phase 9).

## Working rules

- Commit, push and build only when the user asks or agrees, each time.
- Only `tests.yml` on Python 3.9 runs automatically. Before a release, run the manual checks: `tests.yml` with `python` set to `all`, Layer C (once built), and a large generated run (once built).
- Releases bump `plugin.json` and add a `docs/changelog.md` entry. Test-only changes do not change the bundle (`build.sh` leaves out `tests/`).
