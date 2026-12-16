# Test plan at 0.9.8 (archived 2026-12-16)

Status on 2026-12-15: **phases 1 to 8 done; plugin 0.9.0 released (tag `v0.9.0`). Phase 6 (Layer C) has open follow-ups. Phase 9 runs done for 0.9.0 (SSH and Kubernetes, [Phase 9 runs](#phase-9-runs)); F26 and F27, found by them, are fixed in 0.9.1; 0.9.2 splits the capacity summary into the ramp, the main run and a bottom line; 0.9.3 fixes F28 and F29, found by a 0.9.2 SSH vegeta run; 0.9.4 makes the summary say what a main run past the safe ceiling means, after a 0.9.3 SSH vegeta run; 0.9.5 gives one main-run share, plans on the recommended level past the safe ceiling and hedges a collapse the main run contradicts, after a 0.9.4 SSH vegeta run; 0.9.6 no longer calls a collapse on long ramp steps a passing stall, after a 0.9.5 SSH vegeta run with 20 s steps; 0.9.7 says the past-peak advice once (bundle built, not tagged); 0.9.8, after a 0.9.7 SSH run without the ramp, heads a repeated single run with its slowest repeat (bundle built, not tagged). Per-run wording fixes stop at 0.9.8: the report wording redesign for 0.10.0 is approved, not built ([spec](../../docs/report-assessment-spec.md) (since rewritten; this plan refers to its 2026-12-15 version, `b61d587`)).** The full record of phases 1 to 8 (faults table, refactor corpus, spike and calibration figures, every decision) is archived in [dev/archive/test-plan-0.9.0.md](test-plan-0.9.0.md).

## Pick up here

**State.** 0.9.0 has the verdict refactor (phase 4), the phase 7 and 8 fixes and the `BENCHMARK CAPTURE` log line. Faults F1 to F25 are all fixed; no known fault is left (`KNOWN_FAULTS` in `tests/report_rules.py` and `tests/test_known_faults.py` are empty). Last checks, on `551393d` and `eb76d47`: suite 693 passed, 31 skipped; 20,000 generated draws, 0 problems; metamorphic relations at 300 draws, 6 passed. Before the release, `tests.yml` passed on Python 3.9, 3.10 and 3.11, and Layer C passed in both modes, on `18263d3`.

**Next: the report wording redesign (0.10.0), phase 2 of its plan.** The spec, [docs/report-assessment-spec.md](../../docs/report-assessment-spec.md) (since rewritten; this plan refers to its 2026-12-15 version, `b61d587`), was approved on 2026-12-15 with decisions D1 to D6 accepted. Phase 2 builds `assess()`, `python-lib/benchmark_wording.py`, `compose()` and the new renderers beside the current code on their own branch, without changing the runnable. Its tests are the six in the spec's section 9. It ends with two reviews: the generated wording catalogue, and the replay diff of every recorded run. Phase 3 then switches the runnable over and deletes the old statement codes. Until then, a real run changes the code only for a wrong figure or a false claim, not for wording (spec section 10). Tag 0.9.8 if a release is wanted before then.

**After that:** the phase 6 follow-ups: calibration of the simulator's metrics-server timings (now with real spacing figures from phase 9), the whole macro under Layer C, fixtures. The real runs found no mismatch in how the plugin times or attributes readings.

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

Layer B is the whole macro run against a simulated node (`tests/simulator.py`, `tests/report_rules.py`). Layer C is the real generators and collectors against a test server in GitHub Actions, started by hand.

## Where things are

| What | Where |
|---|---|
| Function-level tests | `tests/test_{collectors,loadgen,report,runnable_report,capture}.py` |
| Simulated node and what it fakes; report rules; whole-macro scenarios | `tests/simulator.py`, `tests/report_rules.py`, `tests/test_simulated_runs.py` |
| Behaviour scenarios, snapshots, stability, known faults | `tests/scenarios.py`, `tests/test_{behaviour_runs,snapshots,stability,known_faults}.py`, `tests/snapshots/` |
| What each run's verdict should say | `tests/expected.py`, checked against the code list and `CONFLICTS` by `tests/test_verdict_rules.py` |
| The verdict, its renderers and each threshold from both sides | `tests/test_verdict.py`, `tests/test_rendering.py`, `tests/test_verdict_thresholds.py` |
| Generated scenarios and metamorphic relations | `tests/generated.py`, `tests/test_generated.py`, `tests/test_metamorphic.py` |
| Refactor corpus script (phase 4; no longer run) | `tests/refactor_corpus.py` |
| Real-run captures (phase 9) | `tests/captures/` |
| Form and docs checks (form names, defaults, thresholds, links and anchors, changelog version) | `tests/test_form_docs.py` |
| CI | `.github/workflows/tests.yml`: the whole suite on Python 3.9, on push to `main` and pull requests; the only automatic check. Other Python versions by hand (Run workflow, input `python`). Layer C by hand: `.github/workflows/layer-c.yml` |
| Layer C: test server, container, `kind` manifests, checks | `tests/layer_c/` (`layerc.py` lists the `LAYER_C_*` settings; without them every test there skips) |
| Macro orchestration and report assembly | `python-runnables/ab-benchmarking/runnable.py` |
| Form (not strict JSON: it has `/* */` comments) | `python-runnables/ab-benchmarking/runnable.json` |
| Verdict, report wording, collectors, generators, capture | `python-lib/benchmark_{verdict,report,collectors,loadgen,capture}.py`; the verdict design is in [dev/report-verdict.md](report-verdict-0.9.8.md) |

- New tests build on `tests/test_runnable_report.py`: stubbed `dataiku` modules, `_run_config`, `_QuietCollector`, `_FailingCollector`, and the full-`run()` test with a faked `run_load`.
- Locally, tests whose packages are missing are skipped; with `CI` set, the run fails instead.
- Line coverage is not the target: `benchmark_report.py` was at 98% when most of the faults were found.

## Faults

F1 to F25 were found by phases 2 to 6 and fixed in 0.8.0 (phase 7) and 0.9.0 (phase 8). The changelog says what each release changed for users; the [archived plan](test-plan-0.9.0.md#open-faults) has each fault's description, evidence and commits.

F26 and F27 were found by the phase 9 real runs ([Phase 9 runs](#phase-9-runs)) and fixed in 0.9.1:

| Fault | What was wrong | Fix | Guarded by |
|---|---|---|---|
| F26 | The node near 100% CPU at concurrency 1 while throughput still grew (SSH run: 94% at 1, peak at 8); the summary said only that more capacity needs more cores | `LOW_HEADROOM` variant `busy_at_one` (`BUSY_AT_ONE_GROWTH`): says CPU does not follow the load and to limit spinning threads | rule `cpu-at-one`; scenario `cpu-busy-at-one`; snapshot |
| F27 | Response times at concurrency 1 in two groups (Kubernetes run: mean 1.65 ms, median 2.11 ms); the summary called the median typical | `IDLE_LATENCY` variant `two_groups` (`TWO_GROUPS_RATIO`): gives the mean and says the times fall into two groups | rule `idle-latency`; scenario `two-latency-groups-at-one`; snapshot |

F28 and F29 were found by the phase 9 SSH vegeta run of 0.9.2 and fixed in 0.9.3:

| Fault | What was wrong | Fix | Guarded by |
|---|---|---|---|
| F28 | vegeta's connection errors name the connection (`read tcp 10.x:57955->10.y:13000: read: connection reset by peer`), so each connection was a kind of error of its own: 17,758 error rows, a 1.7 MB summary line and a 3 MB report no one could read | `vegeta_error_label` drops the addresses (`read: connection reset by peer`) and cuts long names between words; `summarize` keeps the 10 most frequent kinds and counts the rest together (all generators); a summary line names 4 kinds and counts the rest (`KINDS_NAMED`) | rule `length` (report text, error kinds in the verdict and capture); scenario `connections-reset` with every generator; snapshot `open-loop-connections-reset-vegeta-ssh`; unit tests |
| F29 | An open-loop main run's Requests/s counted every answer inside the run, quick rejections included (1238 for 2000 sent; the node served far fewer), and the legend called it the rate sent | vegeta's result has `served_rps` (successes inside the attack's window over its duration, as for throughput, F8); open-loop tables show "Served/s", the repeat summary line gives the served rate, and the legend says what it is | rule `counts` (Served/s against the simulator's true served rate); snapshots `open-loop-above-capacity-vegeta-ssh`, `open-loop-connections-reset-vegeta-ssh`; unit tests |

**A new fault** gets the next number (F28), a row in this section, and a strict expected failure (`xfail(strict=True)`) in `tests/test_known_faults.py`, plus an entry in `KNOWN_FAULTS` in `tests/report_rules.py` listing its rule and codes, so CI stays green and the fix cannot go unnoticed.

**To fix a fault:** change the plugin, remove its `KNOWN_FAULTS` entry and its xfail, update the snapshots (`UPDATE_SNAPSHOTS=1`) and read the diff.

**Known gaps in the checks:**

- A known fault hides problems by rule name and finding code, so while one is open a second problem with the same codes in the same kind of run goes unnoticed.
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
| 0.9.1 | Ramp and main-run lines in one capacity-summary list, so "the pod is at its CPU limit" (ramp) read as about the main run; untested until phase 9 (rule `summary-source`) | Kubernetes, ramp on, main run below the peak |

## Phases

| Phase | Delivered or delivers | State |
|---|---|---|
| 1 to 3 | Setup and CI; the simulator, rules and past bugs; behaviour scenarios, snapshots, stability and cross-generator checks | Done |
| 4 | Verdict refactor with no change to the report text ([dev/report-verdict.md](report-verdict-0.9.8.md)) | Done, shipped in 0.8.0 |
| 5 | Generated scenarios, metamorphic relations, one mutation-testing pass | Done |
| 6 | Layer C: real generators and collectors against a test server, SSH container and `kind` | Built; follow-ups open (see [Layer C](#layer-c)) |
| 7 | Fixes to what the report concludes (F1, F2, F3, F7, F11, F12, F16, F19, F22, F23) | Released as 0.8.0 |
| 8 | Fixes to the rest (F4 to F6, F8 to F10, F13 to F15, F17, F18, F20, F21, F24, F25); capture block in the macro log | Released as 0.9.0 |
| 9 | Release check: one real SSH and one Kubernetes run per release, compared with the simulator and Layer C | Runs done for 0.9.0 (SSH and Kubernetes); F26 and F27 fixed. Done when a mismatch has been traced to the simulator, Layer C or the plugin, and fixed there |

**Why this order.** Hand-written scenarios only find faults someone thought of, and the real generators and collectors never run in CI. So the checks that find faults without a real API node (phases 5 and 6) came before the fixes, and real runs (phase 9) only calibrate. The capture block is what makes phase 9 possible: the macro writes step results, CPU readings and the verdict to its log as one JSON line. Remove host names, IPs, pod names and keys before committing a capture: the repository is on GitHub.

## Ongoing checks

### Generated scenarios

`tests/generated.py` draws server, node, generator and form settings from the axes below, runs the macro in the simulator and checks every rule. A crash counts as a failure; a refusal (the macro stopping with its own message) does not. A draw is a dictionary of settings, and shrinking drops one setting at a time.

- **On every push** `tests/test_generated.py` runs draws 0 to 49, the same each time; `GENERATED_SEED=<n>` starts elsewhere.
- **By hand, before a release:** `python tests/generated.py --draws 20000 [--start n]` (about 3 minutes) prints each kind of problem with its smallest failing settings, and the count of undefined draws per code. A new kind is a new fault or a gap in `expected(run)` or a rule. A failing draw worth keeping goes into `scenarios.py` or `test_known_faults.py`.
- **Undefined cases.** `expected(run)` returns "undefined" for a finding it has no agreed answer for, or a run too close to a threshold; the draw is not failed for it.

| Axis | Values |
|---|---|
| Structure | generator (python, vegeta, ab) x test mode (black-box, SSH, Kubernetes) x ramp on/off. ab with Kubernetes is refused |
| Load options | vegeta open loop (below and above peak), repeats, latency target (met, exceeded, unmeasurable), keep-alive |
| Server behaviour | scales then flat; collapses past the peak; still climbing at the maximum; all fail; some 503 "queue is full"; rare single failure; fails in one repeat only; timeouts; slow tail with an idle node; stalled steps; noisy and erratic; slower than the step length |
| Node | CPU-bound; idle while throughput is flat; one node; two uneven nodes; pods with no CPU limit; one failed reading; collector dies; metrics-server windows longer than 15 s |
| Generator | healthy; saturated |

### Metamorphic relations

`tests/test_metamorphic.py`: 8 draws per relation on every push, `METAMORPHIC_DRAWS=300` by hand (about 5 minutes). They need no known right answer, so they still catch faults where the simulator itself is wrong. Each relation holds only within one ramp step and for draws away from the thresholds:

- More capacity never lowers the peak or the recommended concurrency.
- Making every request slower never raises throughput.
- Adding an idle second node does not change the verdict, wherever the busy one is listed, with the ramp on or off and with a slow tail.
- Failures added only above the peak do not change the peak.
- The same server through python, vegeta and ab gives the same verdict (slow servers left out).
- Moving the CPU sampling phase, or scaling throughput a few percent away from a threshold, does not change the verdict.

### Layer C

`.github/workflows/layer-c.yml`, started by hand only: before a release, and after a change to a generator or collector. Two jobs on `ubuntu-24.04` (about 3 minutes for SSH, 8 for Kubernetes), artifacts kept 5 days. vegeta 12.13.0 and the metrics-server v0.7.2 manifest are pinned by SHA-256. Keys, passwords, the TLS certificate and tokens are made for each run; none is in the repository.

- **Test server** (`tests/layer_c/server.py`): answers the API node's predict URL and response shape, with a scripted CPU cost per request, a worker limit, a 503 "Request queue is full" queue, stalled requests and an HTTP/1.0 close mode. Its request log and cgroup CPU counter are the truth.
- **SSH job:** the server in a container with `sshd`; the real `SSHCollector` with a key file, a pasted key and a password. TLS verification on and off for python and vegeta.
- **Kubernetes job:** `kind` with metrics-server and the server as a Deployment with a 500m CPU limit. `bench-reader` has exactly the RBAC in `docs/test-modes.md`. The real `K8sCollector` is checked against the pod's cgroup over each reading's own window.
- **Generators**, in both jobs: python, ab and vegeta, with counts and error kinds checked exactly against the server log, throughput and p50 within a margin, keep-alive on and off, timeouts, and how each ends a timed run.
- **Margins:** CPU within 10 points of the cgroup (12 for SSH), from 3 runs. Widen them only if a run shows noise, never to pass a fault.

**Open follow-ups:**

- **Calibration.** The simulator's metrics-server timings (`K8S_EVERY_S`, `K8S_PUBLISH_DELAY_S`) miss the tails seen in `kind` (spacing 10 to 28 s, publish delay up to 22.6 s). Reading windows already vary (`Server(window=...)`, used by the generated draws). Figures in the [archived plan](test-plan-0.9.0.md#layer-c-as-built-2026-12-12).
- **The whole macro** (`runnable.run`) against the real stack, with `report_rules.check` and truth from the server log. Until then the capture block has no Layer C check.
- **Fixtures:** real ab and vegeta output saved in the repository, with a test that the simulator's fakes match their shape (today only kept as an artifact).
- The slow-last-response and stalled-step server behaviours in a ramp.

### Phase 9 runs

Captures are kept in `tests/captures/`, one JSON file per run, exactly as the macro logged them (already scrubbed by the plugin: `node-1` or `pod-1`, no URLs or addresses). No test reads them yet.

**SSH, python, 0.9.0, 2026-12-14** ([capture](../../tests/captures/phase9-ssh-python-2026-12-14.json)). A 2-core API node; ramp of 5 s steps (1 to 32) and a main run of 10,000 requests at concurrency 32, closed loop, keep-alive. A first run the same day, whose log was lost, gave the same shape (peak at 8, collapse at 16, partial recovery at 32) with a peak of 332 req/s against 461 here.

- **SSH reading span: 1.2 s holds.** A reading is the CPU between two reads of `/proc/stat`, so its window is the gap since the previous reading: 1.02 to 1.08 s (median 1.05 s). The reading that straddles the start of the warm-up fits that window to within about 10 ms, so the reading's time has no offset to speak of. With 1.2 s no straddling reading was kept; it dropped one clean reading (concurrency 16: 3 readings kept, 4 clean), with no change to the average. Possible refinement, not a fault: use each reading's own window (previous reading to this one) instead of a fixed span.
- **Reporting.** The step CPU figures recomputed from the readings with `step_node_cpu` equal the capture's; the verdict follows from the numbers.
- **The node, not the plugin: CPU not proportional to load.** Idle before the run (1.9% and 1.5%), then 94% of both cores at concurrency 1 (172 req/s, 5.8 ms each: about 10.9 ms of CPU per request), and about 0.6 s of whole-host CPU after the last response (readings of 80% and 29% where about 45% and 2% were expected). Most likely model-library threads that spin while waiting for work (OpenMP in xgboost, lightgbm or MKL). The simulator has no such node. The report's "more capacity needs more CPU cores" (`LOW_HEADROOM`) can be misleading there; this is F26 (fixed).
- **Not checked by this run:** the run-length advice with repeats (vegeta only) and Kubernetes timings; the Kubernetes run below covers both.

**Kubernetes, vegeta, 0.9.0, 2026-12-14** ([capture](../../tests/captures/phase9-k8s-vegeta-2026-12-14.json)). One pod with a 2-core CPU limit behind a load balancer; ramp of 60 s steps (1 to 32, stopped at a confirmed knee), then 3 closed-loop runs of 60 s at concurrency 32 with 5 s pauses, keep-alive. Peak 2943 req/s at concurrency 8, flat (no collapse) up to 32; vegeta used 7% of 8 cores.

- **Reading windows and timing: right.** metrics-server readings came 10 to 32 s apart (the simulator assumes about 15 s; `kind` gave 10 to 28 s), and each reading's `window_s` matches its spacing. Readings whose window straddles a step end or a repeat pause match the value expected from the step times and the pod being idle in between: 87.6% expected and logged at the end of concurrency 8, 78.6% against 78.5% across the 16-to-32 boundary, and within 3 points for the 5 readings around the pauses and the end of the main run. So there is no clock offset, and the one 2 s warm-up (before the first step only) is the only load outside the steps.
- **Reporting.** The step CPU figures recomputed from the readings whose window lies inside each step equal the capture's (2 to 4 readings per step); the verdict follows from the numbers.
- **Pod CPU proportional to load**, unlike the SSH node: about 0.6 to 0.8 ms of CPU per request at every level (0.83 ms at concurrency 1, 0.64 at 4, 0.68 at 8, 0.72 in the main run). `LOW_HEADROOM` is right here.
- **CPU-limit throttling fits `POD_AT_CPU_LIMIT`.** The pod sits at about 100% of its limit from concurrency 8, and latency splits into two groups there: p95 3.4 ms but p99 34.5 ms at 8, p95 47.9 ms at 16, p75 4.7 ms but p90 55 ms in the main run. Not confirmed from `cpu.stat`.
- **Repeats.** The 3 runs were close (2751 to 2763 req/s, p95 61 to 72 ms), so `REPEATS_SPREAD` gave its `ok` variant; the advice for a wide spread was not exercised.
- **Metrics-server noise at low load.** At a steady concurrency 1, single readings ranged from 18% to 41%. With 60 s steps only 2 or 3 readings fall inside a step; the `RAMP_CPU_LAG` advice (90 s steps) is right.
- **F27 (fixed): the idle-latency sentence.** `IDLE_LATENCY` says one request alone "typically (median) takes about 2.1 ms" (the concurrency-1 p50), while the peak line gives p50 1.3 ms at 8 and concurrency 2 has p50 1.1 ms. At concurrency 1 the mean (1.65 ms) is below the median, so the times fall into two groups (cause unknown: load balancer nodes, or CPU idle states). Possible fix: use the mean when it is below the median, or say the times fall into two groups.

**SSH, vegeta, 0.9.2, 2026-12-14** (no capture: the log handed over held only the last 79 lines, the tail of the HTML result, without the `BENCHMARK` lines). The same 2-core node as the SSH python run; ramp of 5 s steps (1 to 32, stopped at a confirmed knee), then 3 open-loop runs of 30 s at 2000 req/s with 5 s pauses, keep-alive. Peak 545 req/s at concurrency 8, collapse to 110 at 16, 258 at 32; 93% CPU at concurrency 1 (F26's node).

- **F28 (fixed): the report could not be read.** The main run sent 3.7 times the peak, so most requests failed (71.5% to 74.5%): 503 "Request queue is full", plus connection errors from vegeta. Go names a connection error by its two addresses, the local port different for each connection, so each connection became an error kind: the Errors block had 17,758 rows and the "Your load" line listed every one (1.7 MB). The report was 3 MB, and the macro log's lines so long that the log as copied lost its `BENCHMARK` lines.
- **The environment, not the plugin: the rate.** 2000 req/s on a node that peaks at 545 cannot succeed; the report says so (`OPEN_LOOP_ABOVE_PEAK`, "not sustainable"). The load generator ran out of local ports (`bind: address already in use`, 3646 requests): in an open loop vegeta opens a new connection for each request while the earlier ones wait up to the 60 s timeout. That is the overload seen from the generator, not a fault in how the plugin drives vegeta.
- **F29 (fixed): what the node served.** The main-run table's Requests/s (1238) counted every answer that came back inside the 30 s, mostly quick 503s, while the successes were far fewer (15,272 of 60,000). "How to read this report" called the column the rate sent (2000), which it was not.

## Decisions in force

| Question | Decision |
|---|---|
| How report text is built | Decide, then render: `benchmark_verdict.decide()` returns numbers and finding codes, precedence is one table, `benchmark_report.py` only renders templates ([dev/report-verdict.md](report-verdict-0.9.8.md)) |
| When requests fail | No ramp step with at least 99% successful requests, or a single closed-loop run with over 1% failures: no peak or recommendation, only a "Results not usable" box with the error kinds |
| Several nodes | Judge saturation by the busiest node |
| "Overloaded" | Needs the busiest node's measured CPU at 90% or more (`OVERLOAD_CPU_PCT`), or failed requests |
| A ramp with one usable step | A single run with a summary line, no peak or recommendation (`MIN_USABLE_STEPS` = 2) |
| Capture block | One JSON line in the macro log, scrubbed so it can be committed |
| SSH reading span | Keep the 1.2 s assumption: confirmed by the phase 9 SSH run (2026-12-14) as a safe upper bound |

The archived plan lists every decision taken during phases 4 to 8, with dates.

## What stays manual

- How the form and report look in DSS.
- How the DSS API node itself behaves under load (its queue and threads): Layer C uses a test server.
- Environments unlike anything modelled (proxies, other metrics-server versions). A real run per release, and when DSS, metrics-server or a generator version changes (phase 9).

## Working rules

- Commit, push and build only when the user asks or agrees, each time.
- Only `tests.yml` on Python 3.9 runs automatically. Before a release, run the manual checks: `tests.yml` with `python` set to `all`, Layer C in both modes, and a large generated run.
- Releases bump `plugin.json` and add a `docs/changelog.md` entry. Test-only changes do not change the bundle (`build.sh` leaves out `tests/`).
