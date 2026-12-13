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
5. **Honest about limits.** The report says when a result is tentative, when the load generator rather than the node was the bottleneck, when the node's CPU estimate is only an upper bound, when a measured CPU figure is too coarse to rely on, and when a single run is not a capacity test. Where a run would be too short to measure at all (Kubernetes), it is refused or extended rather than reported without CPU.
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
| `python-lib/benchmark_verdict.py` | The report's conclusions: thresholds, `evidence()`, `decide()`, precedence and the message catalogue |
| `python-lib/benchmark_report.py` | Renders the verdict's findings, tables, charts and conditions HTML |
| `python-lib/benchmark_capture.py` | The scrubbed `BENCHMARK CAPTURE` log line |
| `tests/` | Tests (in the repository, not the plugin bundle) |

## How the report text is built

Decide, then render. `benchmark_verdict.evidence()` gathers the run's figures, and `decide()` turns them into a verdict: its kind (capacity, single run, inconclusive or unusable), the key numbers, and a list of findings. Each finding is a code (for example `OVERLOADED`), a severity, the places it appears and its data. The thresholds are named constants, and which finding hides which is one table (`SUPPRESSES`), with pairs that must never appear together in another (`CONFLICTS`). The report functions only word findings, from one catalogue of messages. Each claim in the HTML carries `data-finding="CODE"`, and the macro log has one `BENCHMARK VERDICT` line with the verdict as JSON, so tests check conclusions rather than wording.

## Testing

Three layers of `pytest` tests: unit tests of each module; whole macro runs against a simulated API node, with scenarios, snapshots and generated draws checked against what the simulator knows to be true; and, started by hand, the real Python, Apache Bench and vegeta (12.13.0) generators and the real SSH and Kubernetes collectors against a test server. The plan, and how to run each layer, is `tests/TEST_PLAN.md` in the repository.
