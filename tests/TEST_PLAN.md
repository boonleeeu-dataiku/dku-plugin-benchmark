# Testing improvements: handoff

Written 2026-12-11, at plugin version 0.7.46 (bug list updated to 0.7.48). Status: **agreed to build in a separate thread; nothing built yet.**

## Why

Versions 0.7.39 to 0.7.46 mostly fixed bugs that were found by a person reading real reports. The tests check functions one at a time with a few hand-made values; none checks that a whole report agrees with itself.

## Where things are

| What | Where |
|---|---|
| Tests (147 passing at 0.7.46) | `tests/test_{collectors,loadgen,report,runnable_report}.py` |
| Macro orchestration and report assembly | `python-runnables/ab-benchmarking/runnable.py` (`run`, `_utilization_html`, `_python_report_html`) |
| Form | `python-runnables/ab-benchmarking/runnable.json` (not strict JSON: `json.load` fails on it) |
| Collectors, ramp, capacity and CPU rules | `python-lib/benchmark_collectors.py` (`step_node_cpu`, `main_run_gaps`, `without_pauses`, `mark_stalled_steps`, `inconclusive_verdict`, `K8S_METRICS_WINDOW_S`) |
| Summary text and HTML | `python-lib/benchmark_report.py` |
| Load generators | `python-lib/benchmark_loadgen.py` |

Existing pieces to build on, in `tests/test_runnable_report.py`: stubbed `dataiku` modules, `_run_config`, `_QuietCollector`, `_FailingCollector`, and `test_whole_macro_builds_the_report_for_a_ramp_that_flattens_and_then_fails` (full `run()` with faked `run_load`).

Running the tests needs `pytest pandas matplotlib aiohttp` in a virtualenv; none is installed system-wide. `test_runnable_report.py` uses `importorskip`, so without `pandas` and `matplotlib` it is silently skipped.

## Bugs to guard against

Each should be caught by a test that does not just repeat the fix's own unit test.

| Version | Bug | Condition to reproduce |
|---|---|---|
| 0.7.39 | Main-run and ramp tables and charts mixed and unlabelled | any run with the ramp |
| 0.7.40 | Chart heading and alt text said "main run and ramp" with the ramp off | SSH or Kubernetes, ramp off |
| 0.7.41 | Main-run average CPU included the idle pauses between repeats (about 55% shown, about 64% true) | SSH, vegeta, Repeat main run > 1 |
| 0.7.41 | "1.1% to 1.1% of requests failing" | repeats whose failure rates differ but round alike |
| 0.7.42 | Main-run peak CPU showed the last ramp step (87% on a run under 20%) | SSH, ramp on, light main run |
| 0.7.43 | Readings from before the run were kept without saying so | Kubernetes, short main run |
| 0.7.44 | Summary said "the node was not the limit" (52% CPU) while the main run showed 100% | Kubernetes, 5 s ramp steps |
| 0.7.45 | Old form notices still said 30 s steps were enough, contradicting the new rules | form text |
| 0.7.46 | Notes warned about idle time or earlier load when no such reading was used | Kubernetes, long steps and run |
| 0.7.47 | Main-run average CPU included the pauses between repeats (92% shown, about 99% true); the 0.7.41 fix covered SSH only | Kubernetes, vegeta, Repeat main run > 1. Check every CPU rule in **both** collector modes |
| 0.7.48 | Note said a left-out start reading "mostly shows idle" when it covered the ramp | Kubernetes, ramp on. Check note wording with the ramp on **and** off |

## Plan

Agreed order of value. Suggested first slice: **1, 2 and 6**, plus 3 as it is cheap. The user has not yet picked; confirm the scope before building.

### 1. Simulated node for whole-macro tests
- Fake clock (patch `time.time`, `time.sleep`, `time.perf_counter` consistently) so 60 s Kubernetes steps run instantly. Collectors poll in background threads, so the simulation probably needs to generate samples from the load timeline instead of polling.
- Fake `run_load` / `run_vegeta` / `run_ab` that records a load timeline (start, end, rate).
- CPU truth follows the load. Sample it two ways:
  - SSH: every second, average of the last second.
  - metrics-server: one reading every 13 to 20 s, each the average of the previous 15 s.
- Samples are dicts: `t`, `node`, `cpu_pct`, `mem_used_mb`, `mem_total_mb`; `t` is seconds since the run's `t0`.
- Matrix: generator (python, vegeta, ab) x test mode (none, ssh, kubernetes) x ramp on/off, plus vegeta open loop and repeats. ab with Kubernetes is refused by design.

### 2. Rules every generated report must pass
- No mention of the ramp when it was off.
- The summary never contradicts the main run's measured CPU.
- Reported CPU is within a stated margin of the simulated truth, or marked as unreliable.
- Every table and chart title says main run or ramp.
- No `None`, `nan`, or "X% to X%". HTML tags balanced.
- Warnings about idle or earlier-load readings appear only when such readings were used.

### 3. Form and docs checks
- Every `config.get(...)` name in `runnable.py` exists in the form, and every name in a `visibilityCondition` exists.
- Thresholds in the form (45, 60) match `K8S_MIN_RAMP_STEP_S` and `K8S_MIN_MAIN_RUN_S`.
- Documented defaults match the code; links and anchors in `README.md` and `docs/` resolve.

### 4. Replay of real runs
- Optional dump of raw step results and CPU readings from the macro, replayable as a test.
- Remove host names, IPs, pod names and keys before committing anything: the repository is on GitHub.

### 5. Local test server for the real generators
- Return HTTP 503 "Request queue is full", stall some requests, close HTTP/1.0 connections (Apache Bench keep-alive).
- vegeta has only been tested against a stub binary.

### 6. Setup
- `requirements-dev.txt` and a CI workflow on push.
- In CI, fail rather than skip when `pandas` or `matplotlib` is missing.

## Stays manual
How the form and report look in DSS. A short per-release checklist would cover it.

## Working rules
- The user commits, pushes and builds only when they ask or agree, each time.
- Releases bump `plugin.json` and add a `docs/changelog.md` entry. Test-only changes do not change the bundle (`build.sh` leaves out `tests/`).
