# Benchmark (Dataiku DSS plugin)

A DSS plugin with one macro, **Benchmarking**, that load-tests a Dataiku API node endpoint and reports the throughput, response times and concurrency it can handle. It uses a built-in Python (asyncio) load generator, [Apache Bench](https://httpd.apache.org/docs/2.4/programs/ab.html) or [vegeta](https://github.com/tsenart/vegeta).

## Quick start

1. Install the plugin and update its code environment.
2. Run the **Benchmarking** macro from a project.
3. Fill in the target: URL and port, Service ID, Endpoint ID, Endpoint type and the JSON payload. Tick "Use an API key" if the endpoint needs one.
4. Pick a **Load generator**. Python needs nothing installed.
5. Pick a **Test mode**:
   - **Black-box**: no access to the API node.
   - **SSH** or **Kubernetes**: also measures the node's CPU and memory. If the connection fails, the run stops.
6. Leave **Run a concurrency ramp** ticked. Optionally set a **Latency target**, and in black-box mode the **CPU cores of the API node** for a CPU estimate.
7. Run it. The report opens with a capacity summary: the peak throughput, the lowest concurrency reaching 90% of it, how throughput behaved past the peak, your main run's result and a count of notes. The details follow in sections for the ramp, the main run and the node's CPU and memory.

**Ramp and main run.** The ramp runs first, in timed steps at concurrency 1, 2, 4, …, and gives the capacity summary. The main run follows at the load you set (Requests and Concurrency, or vegeta's Run length). With the ramp off you get that one run only.

**Kubernetes mode takes longer**, so that the pod's CPU can be measured: ramp steps are 60 s by default and the main run lasts at least 60 s ([timing rules](docs/test-modes.md#kubernetes-timing-rules)). A ramp to concurrency 32 takes about 7 minutes. Apache Bench is not supported in this mode.

## Requirements

- Apache Bench (`ab`) on the `PATH` of the DSS host, only for the Apache Bench generator.
- The `vegeta` binary (v12.x) on the DSS host, only for the vegeta generator.

How to install both on RHEL: [Installing Apache Bench and vegeta](docs/load-generators.md#installing-apache-bench-and-vegeta).
- A plugin code environment with `matplotlib`, `aiohttp`, `paramiko` and `kubernetes`. pandas comes from DSS.

## Documentation

The [documentation index](docs/README.md) covers every parameter, the load generators, test mode setup, reading the report, which settings apply when, the design and the changelog.

## Building and testing

`./build.sh` writes the plugin bundle to `dist/dss-plugin-benchmark-<version>.zip`, ready to install in DSS. Tests and developer notes are in the GitHub repository only, not in the bundle: start with [tests/TEST_PLAN.md](tests/TEST_PLAN.md) and [CLAUDE.md](CLAUDE.md).
