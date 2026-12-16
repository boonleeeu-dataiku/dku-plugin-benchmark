[Docs index](README.md)

# Design objectives

What the plugin is for and the principles the code follows. It describes current behaviour, not a roadmap.

## Goal

For a Dataiku API node endpoint, measure how many requests per second it handles, at what concurrency and with what response times, without anyone reading raw load-test output. The report leads with a capacity summary and keeps the detail underneath.

## Principles

1. **Works with nothing installed.** The Python (asyncio) generator and the black-box ramp need no binary and no access to the API node. Apache Bench, vegeta, SSH and Kubernetes are optional.
2. **Agentless.** Nothing is installed or left on the API node. CPU and memory come from `/proc` over SSH or from metrics-server.
3. **Black-box first.** The ramp finds the throughput knee from outside the node. Measured CPU (SSH or Kubernetes) replaces the black-box estimate; the two are never shown side by side.
4. **Comparable across generators.** The same defaults where possible: a new connection per request, the same timed ramp steps, the same failure rules.
5. **Information only.** Every sentence states one measured fact and is true for every run in its band ([report wording spec](report-assessment-spec.md)): no guesses at causes and no advice. A Kubernetes run too short to measure CPU is refused or extended, not reported without CPU.
6. **The chosen test mode is required.** If the SSH or Kubernetes collector cannot start, or 3 readings in a row fail during the run, the run stops with the reason and no report. It never becomes a black-box run. Single failed readings are listed in the `collector_errors` note.
7. **Settings that have no effect are hidden** for the chosen generator, loop type, ramp setting and test mode ([settings matrix](settings-matrix.md)).
8. **Safe by construction.** `ab` and `vegeta` are started with argument lists, not a shell. Certificates are verified unless Trust all SSL certificates is ticked, and the test conditions say which applied.

## Parameter layout

The form follows the user's decisions: what to test (target), how to load it (generator, test mode, connections, run size), what to learn (ramp, latency target, CPU cores), then rarely changed advanced settings. Test mode sits right after the load generator because it is the second big decision.

## Closed vs open loop

The ramp is always closed loop, because it measures capacity. Open loop (a fixed arrival rate, vegeta only) checks a given load ([load generators](load-generators.md#notes)).

## Code layout

| File | Role |
|---|---|
| `python-runnables/ab-benchmarking/runnable.json` | Macro parameters and visibility rules |
| `python-runnables/ab-benchmarking/runnable.py` | Orchestration: settings checks, collectors, ramp, main run, tables, charts and test conditions |
| `python-lib/benchmark_loadgen.py` | The three load generators (Python asyncio, `ab`, vegeta) and their statistics |
| `python-lib/benchmark_collectors.py` | SSH and Kubernetes collectors, `ab` output parsing, the ramp, knee and black-box estimate |
| `python-lib/benchmark_verdict.py` | `evidence()`, the band edges and `assess()` |
| `python-lib/benchmark_wording.py` | Every sentence: `WORDING[fact][band]` |
| `python-lib/benchmark_format.py` | One formatter per unit |
| `python-lib/benchmark_report.py` | `compose()`, `render_html()`, `render_text()`, tables and charts |
| `python-lib/benchmark_capture.py` | The scrubbed `BENCHMARK CAPTURE` log line |
| `tests/` | Tests, in the repository only ([test plan](../tests/TEST_PLAN.md)) |

How the report's sentences are built is in [spec section 2](report-assessment-spec.md#2-design).
