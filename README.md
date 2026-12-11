# Benchmark (Dataiku DSS plugin)

A DSS plugin with one macro, **Benchmarking**, that load-tests a Dataiku API node endpoint and reports the throughput, response times and concurrency it can handle. It uses a built-in Python (asyncio) load generator, [Apache Bench](https://httpd.apache.org/docs/2.4/programs/ab.html) or [vegeta](https://github.com/tsenart/vegeta).

## Quick start

1. Install the plugin and update its code environment.
2. Run the **Benchmarking** macro from a project.
3. Fill in the target: URL and port, Service ID, Endpoint ID, Endpoint type and the JSON payload (tick "Use an API key" if the endpoint needs one).
4. Pick a **Load generator**. Python needs nothing installed.
5. Pick a **Test mode**:
   - **Black-box**: no access to the API node. CPU is estimated from throughput.
   - **SSH** or **Kubernetes**: also measures the node's real CPU and memory.
6. Leave **Run a concurrency ramp** ticked. Optionally set a **Latency target**, and in black-box mode the **CPU cores of the API node**.
7. Run it. The report opens with a plain-language capacity summary: peak throughput, recommended concurrency, safe ceiling and warnings. The details follow in labelled blocks for the ramp and the main run.

**Ramp and main run.** The ramp runs first, in timed steps at concurrency 1, 2, 4, ..., and produces the capacity summary. The main run follows at the load you set (Requests and Concurrency, or Run length). With the ramp off, you get that one run only, which is not a capacity test.

**Kubernetes mode takes longer**, so the pod's CPU can be measured: ramp steps are 60 s by default (at least 45 s) and the main run lasts at least 60 s. With the Python generator, the endpoint can then receive far more requests than you entered. Allow about 7 minutes for a ramp to concurrency 32.

## Key parameters

| Parameter | Notes |
|---|---|
| Load generator | Python (default), Apache Bench or vegeta |
| Test mode | Black-box (default), SSH or Kubernetes. A failed SSH or Kubernetes connection stops the run |
| Requests / Concurrency | Size of the main run (ramp steps are timed and ignore them). vegeta uses Run length instead of Requests. In Kubernetes mode with Python, Requests is a minimum |
| Run a concurrency ramp | Default on. Finds peak throughput and recommended concurrency |
| Latency target (ms) | Optional. The summary reports what meets it |
| Trust all SSL certificates | Shown for https with Python or vegeta. Unticked by default, so the certificate is verified; tick to accept any certificate |

All parameters, and which ones apply to which generator, are in the [parameter reference](docs/parameters.md) and the [settings matrix](docs/settings-matrix.md).

## Requirements

- Apache Bench (`ab`) on the `PATH` of the DSS host, only for the Apache Bench generator.
- The `vegeta` binary on the DSS host (v12.x), only for the vegeta generator.
- A plugin code environment with `matplotlib`, `aiohttp`, `paramiko` and `kubernetes`. pandas comes from DSS.

## Documentation

See [docs/](docs/README.md):

- [Parameter reference](docs/parameters.md)
- [Load generators](docs/load-generators.md)
- [Test modes](docs/test-modes.md) (black-box, SSH, Kubernetes setup)
- [Reading the report](docs/reading-the-report.md)
- [Settings matrix](docs/settings-matrix.md)
- [Design objectives](docs/design.md)
- [Changelog](docs/changelog.md)

## Building

`./build.sh` writes the plugin bundle to `dist/dss-plugin-<id>-<version>.zip`, ready to install in DSS.
