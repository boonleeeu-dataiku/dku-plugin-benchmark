[Docs index](README.md)

# Design objectives

What the plugin is for, and the principles the code follows. This describes the current behaviour; it is not a roadmap.

## Goal

Answer, for a Dataiku API node endpoint: how many requests per second can it handle, at what concurrency, and with what response times, without anyone having to read raw load-test output. The report leads with a plain-language capacity summary and keeps the detail underneath.

## Principles

1. **Works with nothing installed.** The Python (asyncio) generator and the black-box ramp need no binary and no access to the API node. Apache Bench, vegeta, SSH and Kubernetes are optional upgrades.
2. **Agentless.** Nothing is installed or left on the API node. CPU and memory come from `/proc` over SSH or from metrics-server.
3. **Black-box first.** The concurrency ramp finds the throughput knee from outside the node. Measured node CPU (SSH or Kubernetes) is added when available, and replaces the timing-based estimate rather than sitting beside a contradicting one.
4. **Comparable across generators.** All generators use the same defaults where possible: a new connection per request, the same timed ramp steps, the same failure rules. Compare runs only against runs with the same generator and connection setting.
5. **Honest about limits.** Every sentence states one measured fact and is true for every run in its band ([report wording spec](report-assessment-spec.md)): no guesses at causes, no advice that does not hold for the whole band. The report says when the load generator saturated, when a CPU figure rests on too few readings, and when a single run is not a capacity test. Where a run would be too short to measure at all (Kubernetes), it is refused or extended rather than reported without CPU.
6. **The test mode you choose is required.** If the SSH or Kubernetes collector cannot start, or stops delivering readings during the run (3 readings in a row fail), the run stops with the reason and no report is produced. It never silently becomes a black-box run that looks like a measured one. A single failed reading is tolerated and only shown as a warning.
7. **Settings you can't use are hidden.** The macro hides parameters that have no effect for the chosen generator, loop type, ramp setting or test mode (see the [settings matrix](settings-matrix.md)).
8. **Safe by construction.** `ab` and `vegeta` are launched with argument lists, not a shell, so configuration values cannot inject commands. Certificates are verified unless you tick Trust all SSL certificates, and the test conditions record which applied.

## Parameter layout

The order follows the decisions a user makes: what to test (target), how to load it (generator, then test mode, then connections and run size), what to learn (ramp, latency target, CPU cores), and only then rarely changed advanced settings. Test mode sits directly after the load generator because it is the second big decision.

## Closed vs open loop

The ramp is always closed loop, because its job is to find capacity. Open loop (a fixed arrival rate, vegeta only) is for checking a given load; see [Load generators](load-generators.md#notes) for the difference.

## Code layout

| File | Role |
|---|---|
| `python-runnables/ab-benchmarking/runnable.json` | Macro parameters and visibility rules |
| `python-runnables/ab-benchmarking/runnable.py` | Orchestration: build the call, start collectors, ramp, main run, assemble the report |
| `python-lib/benchmark_loadgen.py` | Python asyncio and vegeta load generators, statistics |
| `python-lib/benchmark_collectors.py` | SSH and Kubernetes collectors, `ab` output parsing, ramp, knee and utilization inference |
| `python-lib/benchmark_verdict.py` | What the report says: `evidence()`, the band edges, and `assess()`, which puts every fact in one band |
| `python-lib/benchmark_wording.py` | Every sentence: `WORDING[fact][band]`, and one formatter per unit |
| `python-lib/benchmark_report.py` | `compose()`, `render_html()`, `render_text()`, and the tables, charts and conditions HTML |
| `python-lib/benchmark_capture.py` | The scrubbed `BENCHMARK CAPTURE` log line |
| `tests/` | Tests (in the repository, not the plugin bundle) |

## How the report text is built

Assess, then compose. `benchmark_verdict.evidence()` gathers the run's figures, and `assess()` puts every fact of the report (the ramp's result, the shape past the peak, the CPU at the peak, the main run's result and failures, each warning, ...) in one band, with the figures that band's sentence prints. All band edges are named constants in one block. `compose()` looks up one sentence per slot, `WORDING[fact][band]`, and the only thing that hides a slot is the gating (an inconclusive or unusable run, a ramp without a peak). Nothing is worded for a combination of facts: when two facts matter together, the report shows both sentences. Each sentence in the HTML carries `data-fact` and `data-band`, and the macro log has one `BENCHMARK VERDICT` line with the assessment as JSON. The generated [wording catalogue](report-wording.md) lists every sentence the report can print.

## Testing

`pytest` tests of each module. The report is tested by its band edges (one table per fact), a check that every band has a sentence whose figures `assess()` gives, the catalogue being up to date, and snapshots of ten saved runs ([report wording spec](report-assessment-spec.md#8-tests)). The plan is `tests/TEST_PLAN.md` in the repository.
