# Test plan

Written 2026-12-11 at plugin version 0.7.48; the remaining phases were reordered the same day (see "Why the order changed"). Status: **phases 1 to 3 done. Phases 4 to 8 not started.**

## Pick up here

State on 2026-12-11, at plugin 0.7.50 (commit `4341b56`): CI green, 488 tests and 13 expected failures on Python 3.9 and 3.11.

**Next: phase 4** (known faults hidden per rule and scenario, generated scenarios, metamorphic relations), then the Layer C spike. Both are test-only. Nothing is started. All of F1 to F13 are still in 0.7.50; they are fixed in phases 6 and 7, after the new checks have had a chance to find more.

- Most likely to mislead a sizing decision, so fix first in phase 6: F1, F2. F8 waits for phase 5 (real vegeta).
- The choices for F1 and F2 are agreed (see Decisions). For F2, note that 0.7.50 added measured CPU to the no-ramp summary for a single host or pod only.
- How to fix one is described under "Phase 3 results".
- Phase 6's design (structured verdict, decide then render) is written out under "Structured verdict", with two open questions at its end.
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

While a rule is listed as a known fault, the scenario tests ignore it, so a second problem of the same kind would go unnoticed until the fault is fixed. Phase 4 narrows this to the (rule, scenario) pairs where each fault shows.

## Why the order changed

Phases 1 to 3 find faults only inside what someone thought of: hand-picked scenarios, checked against a simulator written from the same understanding as the plugin. The real generators, the SSH and Kubernetes collectors and metrics-server never run in CI. Until that changes, any fault outside the model is found by the user running the macro against a real API node, which is what this plan set out to end.

So the work that finds faults without the user now comes before the fixes: generated scenarios, metamorphic relations, and the real stack in CI (Layer C, which takes in Layer A). Real runs against real API nodes are kept, but only to check that the simulator and Layer C still match reality, not as the way faults are found.

## Generated scenarios

The rules state general claims, so they can be checked on scenarios nobody wrote:

- A seeded generator draws server, node, generator and form settings from the scenario axes (including combinations of behaviours), runs the macro in the simulator and applies `report_rules.check`.
- About 50 draws on every push; several thousand nightly, with the seed printed so a failure can be repeated. A failing draw is shrunk to the smallest settings that still fail and added to `scenarios.py`.
- Use `hypothesis` if its shrinking works with the simulator's run time; otherwise a plain seeded generator.

## Metamorphic relations

These need no known right answer, so they still catch faults where the simulator itself is wrong. Each is checked on generated scenarios:

- More capacity never lowers the peak or the recommended concurrency.
- Making every request slower never raises throughput.
- Adding an idle second node does not change the verdict; adding a busy one is reported.
- Failures added only above the peak do not change the peak.
- The same server through python, vegeta and ab gives the same verdict (in phase 3 for chosen scenarios; extended to generated ones).
- Moving the CPU sampling phase, or scaling throughput a few percent away from a threshold, does not change the verdict (likewise).

## Layer C: the real stack in CI

The collectors do not depend on what the server is, so no DSS API node is needed. This takes in Layer A.

- **Test server.** A small HTTP server answering the API node's predict URL and response shape, with a scripted CPU cost per request (busy loop), a worker limit, and a queue that answers 503 "Request queue is full" when full; also Layer A's behaviours (stalls, a slow last response, HTTP/1.0 close). Its request log and its known CPU cost per request are the truth.
- **SSH mode.** The test server in a container with `sshd`. The real `SSHCollector` reads the container's `/proc`.
- **Kubernetes mode.** A `kind` cluster with metrics-server (`--kubelet-insecure-tls`), the test server as a Deployment with a CPU limit, and a ServiceAccount with the RBAC the docs ask for. The real `K8sCollector` reads `metrics.k8s.io`. This exercises the real reading timing behind the 0.7.43 to 0.7.49 bugs, and the RBAC calls.
- **Generators.** The real python, ab and vegeta generators against both. CI installs `apache2-utils` and a pinned, checksummed vegeta release.
- **Checks.** The same `report_rules.check`, with the truth taken from the server log and the CPU model, not from the simulator. Counts exact; requests/s and percentiles within 10 to 20% (delays of 50 ms or more); CPU within a margin set from the first runs (shared runners are noisy). Only verdicts that hold far from their thresholds: CPU-bound, not the limit, requests failed, queue full.
- **Calibration.** Record the metrics-server reading times and windows seen in `kind`, and check that the simulator's constants (`K8S_SPAN_S`, `K8S_EVERY_S`, `K8S_PUBLISH_DELAY_S`) cover them. Save real ab and vegeta output as fixtures and check that the simulator's fakes produce the same shape.
- **Where it runs.** A separate workflow on push to `main` and nightly, so pull requests stay fast.
- **First step: a spike.** Before building the rest, a workflow that only starts `kind` and metrics-server and reads one pod's CPU, run several times on GitHub Actions to see whether it is reliable and how long metrics-server takes to publish a first reading. It cannot be tried locally: Docker is not installed on the development machine. If it is not reliable, Kubernetes mode stays simulated and phase 8 carries that risk.

Not covered by Layer C: how the report looks in DSS, the DSS API node's own queueing and threading, and environments unlike anything modelled (proxies, other metrics-server versions).

## Structured verdict (phase 6)

Design agreed 2026-12-12. A new thread should be able to build phase 6 from this section alone. Read all of it before starting.

### How the report text is written now (0.7.50)

All text is fixed Python templates filled with `%` formatting. Deciding what is true, choosing what to say, and formatting it are mixed together:

- **Already data.** `bc.analyze_capacity()` (`benchmark_collectors.py`) returns `cap`: `peak`, `recommended`, `idle`, `degraded_at`, `max_safe`, `failed_peak`, `flat_at`, `highest_tested`, `target`, `labels`. `bc.inconclusive_verdict()` returns the connection-delay verdict.
- **Three-way branch in `runnable.run()`.** It uses `inconclusive_summary_*` when `inconclusive_verdict` returns something, `capacity_summary_*` when the ramp gave a `cap`, and `single_run_*` otherwise. It also builds a `ctx` dict of about 20 keys inline for the capacity summary.
- **Judgements made while sentences are written, with thresholds typed into the code:**
  - `_capacity_lines`: 85 (little headroom; also the cut-off for not quoting an unsettled reading, and for CPU staying high during a collapse), 90 (pod at its CPU limit), 70 (not the limit), 95 (at its CPU limit), and twice the CPU cost per request (overload overhead).
  - `single_run_lines`: 90 (saturated) and the "Tick Run a concurrency ramp" line (F12).
  - `main_run_note_html`: 1.1 times the peak (the ramp missed the peak), and "overloaded" whenever CPU was measured (F11).
  - `main_rate_note_html` (F7), `_tail_lines`, `no_utilization_note_html` (F5, F13), `ramp_cpu_lag_note_html`, `ramp_no_cpu_note_html` (F4), `ramp_failures_html`, `no_peak_note_html`.
- **Judgements written in `runnable.py` itself.**
  - `_utilization_html`: the Kubernetes "100% = N cores" note (F3), the fewer-than-3-samples note, start-of-run and early-reading notes, left-out pauses, the ramp-stopped line, and the generator-near-saturation warning.
  - `run()`: the ab keep-alive and generator-bound warnings.
- **Text patched after it is written.** `capacity_lines` uses `.replace("1 concurrent requests", ...)`. `analyze_capacity` rewrites the `labels` strings when steps stalled. HTML tags sit inside the sentences and are stripped again for the log.
- **Each note decides on its own,** so the summary and the notes can contradict each other (0.7.44, F11). `tests/report_rules.py` finds claims with regular expressions on the wording.

### Target: decide, then render

**1. One module decides: `python-lib/benchmark_verdict.py`.** It has no I/O, no HTML and no wording.

- `evidence(...)` collects everything `run()` now spreads over `ctx`, `node_cpu`, `main_stats` and the note arguments into one dict:
  - the ramp steps, `cap` and `ramp_stop`
  - main-run results per repeat
  - CPU readings per node, with the kept and left-out readings and the reason each one was left out
  - collector, cores, pod limits and requests
  - generator CPU and keep-alive results
  - the form settings that affect advice (step length, run length, latency target, open loop, rate, repeats)

  The reading-selection code (the pauses, the Kubernetes start-of-run skip, `readings_in_run`) moves from `run()` and `_utilization_html` into this one step. Steps 1 to 3 keep the table's selection and the log's selection separate, exactly as they are. Making both use one selection is the F9 fix, in phase 7.
- `decide(evidence) -> dict` returns:
  - `schema`: an integer, starting at 1. Raise it on any change to the fields or the codes.
  - `kind`: one of `unusable`, `inconclusive`, `capacity`, `single_run`. This replaces the three-way branch in `run()`. `inconclusive_verdict` is folded in.
  - `numbers`: peak, recommended, safe ceiling, degraded_at, flat_at, highest_tested and failed_peak (each as concurrency, rps and percentiles); main-run total, failed, failure rate, rps and percentiles; node CPU per node and per ramp level (avg, peak, settled, readings used), and which node is the busiest.
  - `findings`: an ordered list of `{"code", "severity" (ok/warn/info), "where" (summary/main/ramp/timeline/warnings), "data"}`. `data` holds only the values the sentence prints, already chosen. For example, the busiest node's CPU, never an average over nodes (F2).
  - `suppressed`: the codes that precedence removed, each with the code that removed it, for the log and the tests.
- **Naming:** `run()` already has a local called `verdict` (the result of `inconclusive_verdict`). Remove it when `decide()` takes that over. Don't create a second variable with the same name.

**2. All thresholds are named constants in `benchmark_verdict.py`.** The constants that already exist stay in `benchmark_collectors.py` and are imported: `RECOMMEND_FRACTION`, `COLLAPSE_FRACTION`, `RECOVERY_FACTOR`, `STALL_CPU_PCT`, `DELAY_*`, `RETRANS_WARN_FRACTION`. The new ones take over the numbers typed into the code today:

| Constant | Value | Used for |
|---|---|---|
| `NOT_LIMIT_CPU_PCT` | 70 | "the node was not the limit" (below) |
| `HEADROOM_CPU_PCT` | 85 | little headroom; unsettled reading not quoted; CPU high during a collapse |
| `POD_LIMIT_CPU_PCT` | 90 | pod at its CPU limit |
| `SATURATED_CPU_PCT` | 90 | single run: node saturated |
| `AT_LIMIT_CPU_PCT` | 95 | ramp stopped with the node at its CPU limit |
| `OVERLOAD_CPU_PCT` | 85, to confirm | "overloaded" needs measured CPU at or above this, or failed requests (F7, F11) |
| `OVERLOAD_COST_RATIO` | 2 | CPU per request at the collapse against at the peak |
| `RAMP_MISSED_PEAK_FACTOR` | 1.1 | main run above the ramp's peak |
| `USABLE_SUCCESS_FRACTION` | 0.99 | F1: a ramp step counts as usable only with at least this share successful |
| `SINGLE_RUN_MAX_FAILED` | 0.01 | F1: a single closed-loop run above this is unusable |
| `MIN_RUN_READINGS` | 2 | readings needed to quote CPU for a run |
| `FEW_SAMPLES` | 3 | the "fewer than 3 samples" note |

`UTIL_MIN_RUN_S`, `GEN_USABLE_FRACTION`, `EPHEMERAL_PORTS` and `NEW_CONN_BUDGET` move here from `benchmark_report.py`. The form and docs checks, and the "advice matches the code" rules, import these constants. The simulator does not, so its truth stays independent.

**3. Findings.** Every sentence that makes a claim (a verdict, a recommendation, a warning, or advice to change a setting) comes from exactly one code. Purely descriptive text stays as it is: headings, chart captions, the conditions table, table cells.

The starting list below is the 0.7.50 text. Before step 1, check it is complete by going through every `lines.append`, `<p>` and `<b>Warning` in `benchmark_report.py` and `runnable.py`.

| Group | Codes |
|---|---|
| Usability | `RESULTS_UNUSABLE` (new, F1), `CONNECTION_DELAYS`, `QUEUE_FULL`, `GENERATOR_LIMITED`, `STALLED_STEPS`, `RAMP_STEP_FAILED`, `MAIN_FAILURES`, `ERRATIC_PAST_PEAK`, `GENERATOR_NEAR_SATURATION`, `AB_GENERATOR_BOUND`, `AB_NO_KEEPALIVE`, `RETRANSMITS` |
| Capacity | `PEAK`, `FAILED_PEAK`, `RECOMMENDED` (variant: `below_peak`, `flat`, `degraded`, `highest_tested`), `SAFE_CEILING`, `FLATTENED`, `NO_SLOWDOWN`, `RAMP_STOPPED`, `RAMP_MISSED_PEAK`, `MAIN_ABOVE_SAFE`, `NO_PEAK_SINGLE_RUN` (F12: only when the ramp was off), `SLOWER_THAN_STEP` (new, F12) |
| Node CPU | `CPU_AT_RECOMMENDED`, `CPU_UNSETTLED`, `LOW_HEADROOM`, `POD_AT_CPU_LIMIT`, `NODE_NOT_LIMIT`, `NODE_AT_CPU_LIMIT`, `NODE_SATURATED`, `CPU_HIGH_DURING_COLLAPSE`, `OVERLOADED`, `CPU_SINGLE_RUN` |
| Readings | `CPU_SCALE` (Kubernetes: 100% = one pod's limit, F3), `FEW_SAMPLES`, `START_READINGS_LEFT_OUT`, `EARLY_READINGS_KEPT`, `PAUSES_LEFT_OUT`, `READINGS_IN_WINDOW`, `NO_UTILIZATION` (short run, F5, F13), `RAMP_CPU_LAG`, `RAMP_NO_CPU` (F4) |
| Latency target | `TARGET_UNAVAILABLE`, `TARGET_NONE`, `TARGET_ALL`, `TARGET_MET`, `TARGET_EXCEEDED`, `TARGET_NOT_MEASURED` |
| Open loop and repeats | `OPEN_LOOP_RATE`, `OPEN_LOOP_ABOVE_PEAK` (F7), `REPEATS_SPREAD` |
| Other | `IDLE_LATENCY` |

Codes are part of the schema: renaming one needs a schema bump.

**4. Precedence lives in `decide()`, as one table.** After all findings are collected, a `SUPPRESSES` table removes findings, and the removed ones are recorded in `suppressed`:

- `RESULTS_UNUSABLE` and `CONNECTION_DELAYS` remove every capacity finding and every CPU conclusion. They keep the failure counts, error kinds and `QUEUE_FULL`. This is the F1 decision.
- `GENERATOR_LIMITED` and `STALLED_STEPS` remove `PEAK`, `RECOMMENDED`, `SAFE_CEILING`, `FLATTENED` and `NO_SLOWDOWN`, as today.
- CPU conclusions about the same level are judged on the busiest node (F2). They can't disagree: `NODE_NOT_LIMIT` never appears together with `NODE_AT_CPU_LIMIT`, `POD_AT_CPU_LIMIT`, `NODE_SATURATED`, `OVERLOADED` or `LOW_HEADROOM`.
- A note about idle or earlier-load readings only when such readings were used (0.7.46, 0.7.48).
- Findings about the ramp only when the ramp ran. `NO_PEAK_SINGLE_RUN` only when it did not (F12).

A second table, `CONFLICTS`, lists pairs that must never appear in the same verdict. A test checks every scenario's verdict against it, including the phase 4 generated draws.

**5. Rendering: `benchmark_report.py` becomes renderers only.**

- `MESSAGES = {code: template}` holds one template per code (per variant where there is one), using named fields such as `{peak_rps}` and `{concurrency}`. Templates contain no conditions.
- Bold is marked `**…**` and code `` `…` ``. `render_html` turns these into `<b>` and `<code>`; `render_text` (for the log) drops them. No HTML inside templates, and no `.replace()` after rendering.
- A small set of helpers formats the numbers: `_rps`, `_ms`, `_pcts`, a plural helper (removes the `"1 concurrent requests"` patch), and `_pct_text`, which never shows a non-zero rate as 0.0% (F6).
- Each finding is placed by its `where` value: the summary box, a section note, or warnings. The HTML element for each finding carries `data-finding="CODE"`, which DSS ignores. This attribute is what the tests read instead of the wording.
- The ramp-table `labels` are rendered from the verdict too. `analyze_capacity` stops returning strings.

**6. Macro log.** After the summary, write one line `BENCHMARK VERDICT {json}` containing the whole `decide()` output. Keep the existing `BENCHMARK SUMMARY` lines unchanged, because users may search for them. The phase 7 capture block embeds this verdict, and phase 8 compares it with the simulator.

### How the tests change

- **Truth as a verdict.** `simulator.py` gains `expected(run)`, which returns the expected `kind`, numbers and the findings that must or must not appear. It is written from the simulator's own constants, not imported from the plugin.
- **`report_rules.py` is split in two.**
  - Verdict rules compare the `BENCHMARK VERDICT` line with `expected(run)`: numbers within rounding, and codes present or absent.
  - Rendering rules check that the `data-finding` codes in the HTML equal the verdict's findings, in the same places. They also check that each finding's template filled with no `None`, `nan` or "X% to X%", that tags are balanced, and that server error text is escaped.
  - The current regular-expression rules stay until each one has a verdict equivalent, then they are removed.
- **New tests.** `MESSAGES` covers every code and variant. Rendering each one with sample data gives clean text. No pair in `CONFLICTS` appears in any scenario's verdict.
- **Known faults** are listed by code, with the (code, scenario) pairs from phase 4. `test_known_faults.py` keeps strict xfails.
- **Snapshots** stay as the check on wording. `as_text` already drops the tags, so `data-finding` does not change them.

### Order of work

Each step is its own commit, with all tests passing and the snapshots unchanged unless the step says otherwise.

1. **Pull out the decisions with no change to the text.** Add `benchmark_verdict.py` with `evidence()`, `decide()`, the constants and `SUPPRESSES`. `decide()` reproduces today's decisions exactly, faults included. Change `_capacity_lines`, `single_run_lines` and `inconclusive_summary_*` to read `findings`. **The snapshots must stay byte-identical**: this is the proof that the move changed nothing.
2. **Move the notes** in `benchmark_report.py`, then the inline notes in `runnable.py`, one function per commit. The snapshots stay identical.
3. **Switch to `MESSAGES` and the renderers.** Remove the `.replace()` patches and the HTML inside sentences. Add `data-finding` and the `BENCHMARK VERDICT` log line. The snapshots stay identical. If a change in spacing can't be avoided, it is its own commit with the diff read.
4. **Tests:** `expected(run)`, the verdict rules, the rendering rules, the `CONFLICTS` test, and known faults by code. The phase 4 generated scenarios and metamorphic relations, if already built, move to the verdict.
5. **Fixes, one commit per fault.** Each is a change to `decide()`, a constant or `SUPPRESSES`, plus its template:
   - F1: `RESULTS_UNUSABLE`
   - F2: busiest node
   - F3: per-pod cores in `CPU_SCALE`
   - F7 and F11: `OVERLOADED` needs `OVERLOAD_CPU_PCT` or failures
   - F12: `SLOWER_THAN_STEP` replaces "tick the ramp" and "about 0 requests/s"

   For each: remove the xfail, update the snapshots, and read the diff.
6. **Release:** bump `plugin.json` and add a changelog entry. Steps 1 to 4 change the bundle but not the report, so they ship with this release, not on their own.

### Open questions (decide before the step named)

- **`OVERLOAD_CPU_PCT`** (before step 5): 85, as the rules use now, or the same as `SATURATED_CPU_PCT` (90)?
- **Steps 1 to 4 do not depend on phases 4 and 5** (before phase 4): they could start now. Then the phase 4 checks would be written on the verdict rather than on wording, which would avoid writing them twice.

## Phases

| Phase | Content | Done when |
|---|---|---|
| 1 | Setup, CI, form and docs checks | CI green on the current tests (done) |
| 2 | Simulator, structure matrix, rules, past bugs | The new tests fail on the commit before each fix in the past-bugs table (done) |
| 3 | Behaviour and node scenarios, snapshots, stability, cross-generator | F1 to F13 each caught by a rule (done) |
| 4 | Known faults hidden per (rule, scenario), not per rule; generated scenarios; metamorphic relations | Every rule active wherever no known fault applies; nightly sweep running; new faults added to the faults table |
| 5 | Layer C: spike, then test server, SSH container, `kind` cluster, real generators, calibration | Three generators and both collectors checked against the server log in CI; simulator constants cover what `kind` showed |
| 6 | Structured verdict, decide then render (see "Structured verdict", steps 1 to 6); fix what the report concludes (F1, F2, F3, F7, F11, F12); release | Snapshots unchanged through steps 1 to 3; every claim in the report comes from a finding code; rules check the verdict and the `data-finding` codes; no `CONFLICTS` pair in any scenario; those expected failures gone |
| 7 | Fix the rest (F4 to F6, F8 to F10, F13, and anything phases 4 and 5 found); capture block in the macro log; release | No expected failures left |
| 8 | Release check: one real SSH and one Kubernetes run per release, compared with the simulator and Layer C | A mismatch is treated as a fault in the simulator or Layer C, and fixed there |

Until a fault is fixed, its test is `xfail(strict=True)`, so CI stays green and a fix cannot go unnoticed.

F8 (vegeta drain) is fixed after phase 5, because the fix depends on how real vegeta ends a run. The fixes are split into two releases so that each real-run check covers fewer changes.

The capture block (phase 7) is a bundle change: the macro writes step results, CPU readings and the verdict to its log as one JSON block, which phase 8 compares with the simulator. Remove host names, IPs, pod names and keys before committing a capture: the repository is on GitHub.

## What stays manual

- How the form and report look in DSS.
- How the DSS API node itself behaves under load (its queue and threads): Layer C uses a test server.
- Environments unlike anything modelled. A real run per release, and when DSS, metrics-server or a generator version changes (phase 8).

## Decisions (agreed 2026-12-11)

| Question | Decision |
|---|---|
| Fix the faults found within this work? | Yes, phases 6 and 7, as their own releases |
| Order of the remaining work | Checks that find faults without a real API node (phases 4 and 5) come before the fixes; real runs only calibrate |
| What the report says when requests fail (F1) | When no ramp step has at least 99% successful requests: no peak or recommendation, only a "results not usable" box with the error kinds. The same box for a single run with over 1% failures in closed loop |
| Several nodes (F2) | Judge saturation by the busiest node, as ramp steps already do |
| Add the capture block to the bundle (phase 7)? | Yes |
| How report text is built (2026-12-12) | Decide, then render: `benchmark_verdict.decide()` returns numbers and finding codes, precedence is one table, `benchmark_report.py` only renders templates. Details under "Structured verdict" |

## Working rules

- Commit, push and build only when the user asks or agrees, each time.
- Releases bump `plugin.json` and add a `docs/changelog.md` entry. Test-only changes do not change the bundle (`build.sh` leaves out `tests/`).
