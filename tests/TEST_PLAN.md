# Test plan

Written 2026-12-11 at plugin version 0.7.48. Status: **phases 1 to 3 done. Phases 4 to 6 not started.**

## Pick up here

State on 2026-12-11, at plugin 0.7.50 (commit `4341b56`): CI green, 488 tests and 13 expected failures on Python 3.9 and 3.11.

**Next: phase 4**, fixing F1 to F13 and releasing as 0.7.51. Nothing is started. The choices for F1 and F2 are agreed (see Decisions); the other faults need no further decision to begin. All 13 are still in 0.7.50.

- Most likely to mislead a sizing decision, so fix first: F1, F2, F8.
- For F2, note that 0.7.50 added measured CPU to the no-ramp summary for a single host or pod only.
- How to fix one is described under "Phase 3 results".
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
| Measurement | Do the generators count and time what the server really did? | Layer A |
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

F1 to F9 were found while writing this plan, F10 to F13 by the tests.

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

While a rule is listed as a known fault, the scenario tests ignore it, so a second problem of the same kind would go unnoticed until the fault is fixed.

## Phases

| Phase | Content | Done when |
|---|---|---|
| 1 | Setup, CI, form and docs checks | CI green on the current tests |
| 2 | Simulator, structure matrix, rules, past bugs | The new tests fail on the commit before each fix in the past-bugs table |
| 3 | Behaviour and node scenarios, snapshots, stability, cross-generator | F1 to F13 each caught by a rule |
| 4 | Fix F1 to F13, release 0.7.51 | No expected failures left |
| 5 | Layer A | Three generators checked against the server log |
| 6 | Capture and replay of real runs; manual release checklist | One real SSH and one Kubernetes run replayed |

Until a fault is fixed, its test is `xfail(strict=True)`, so CI stays green and a fix cannot go unnoticed.

Phase 6 needs a bundle change: the macro writes step results and CPU readings to its log as one JSON block. It also calibrates the simulator against real metrics-server timing. Remove host names, IPs, pod names and keys before committing a capture: the repository is on GitHub.

## What stays manual

- How the form and report look in DSS.
- That SSH, Kubernetes RBAC and metrics-server work in a real environment.
- Whether the simulator still matches reality. Repeat a real run when DSS, metrics-server or a generator version changes.

## Decisions (agreed 2026-12-11)

| Question | Decision |
|---|---|
| Fix the faults found within this work? | Yes, phase 4, as its own release |
| What the report says when requests fail (F1) | When no ramp step has at least 99% successful requests: no peak or recommendation, only a "results not usable" box with the error kinds. The same box for a single run with over 1% failures in closed loop |
| Several nodes (F2) | Judge saturation by the busiest node, as ramp steps already do |
| Add the capture block to the bundle (phase 6)? | Yes |

## Working rules

- Commit, push and build only when the user asks or agrees, each time.
- Releases bump `plugin.json` and add a `docs/changelog.md` entry. Test-only changes do not change the bundle (`build.sh` leaves out `tests/`).
