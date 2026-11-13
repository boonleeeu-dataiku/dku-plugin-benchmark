# Benchmark (Dataiku DSS plugin)

A Dataiku DSS plugin that measures the speed and success rate of a Dataiku API node endpoint using either [Apache Bench](https://httpd.apache.org/docs/2.4/programs/ab.html) (`ab`) a built-in Python (asyncio) load generator, or [vegeta](https://github.com/tsenart/vegeta).

## What it does

The plugin provides one macro (Python runnable), **Benchmarking**. It sends a configurable load of POST requests to an API endpoint and returns an HTML report containing:

- the exact `ab` command that was run,
- Apache Bench's text output (requests per second, latency percentiles, failed requests, and so on),
- a scatter plot of response time against the percentage of requests served,
- optionally, the API node's CPU and memory utilization (see below).

## Parameters

| Parameter | Description |
|---|---|
| URL and port | Base URL of the API node (use `127.0.0.1` for localhost). Default `http://127.0.0.1:11050` |
| Service ID | Service name as listed on the API node |
| Endpoint ID | Endpoint name as listed on the API node |
| Endpoint type | Prediction, code, query or dataset lookup endpoint |
| JSON payload | Body POSTed to the endpoint |
| Requests | Total number of requests to send (default 100) |
| Load generator | Python (asyncio) (default), Apache Bench or vegeta. See [Load generators](#load-generators) |
| Concurrency | Number of simultaneous requests (default 10) |
| Target rate | Python and vegeta. Requests per second for an open-loop run. Python: empty or 0 means closed loop. vegeta: required (it runs for Requests / rate seconds) |
| Reuse connections | All generators. Off (default): new TCP connection per request. On: keep-alive |
| Request timeout | Python and vegeta. Per-request timeout in seconds (default 60) |
| vegeta path | vegeta only. Optional full path to the binary if it is not on the DSS host's `PATH` |
| API key | Optional. Only needed if the endpoint is protected by Basic Auth |

## Load generators

Three load generators are available. All send the same POST payload and feed the same optional CPU/memory sections.

### Comparison

| | Python (asyncio) | Apache Bench | vegeta |
|---|---|---|---|
| Install | Nothing (`aiohttp` from the code env) | `ab` on the DSS host's `PATH` | Single binary on the DSS host (`PATH` or "vegeta path") |
| Load model | Closed loop, or open loop at a target rate | Closed loop | Open loop at a fixed rate (closed loop only for the concurrency ramp) |
| Latency resolution | Sub-millisecond, p50 to p99.9 | Integer milliseconds, coarse percentile table | Nanosecond-level, p50 to p99.9 |
| Latency basis in open loop | From the *intended* send time (corrects coordinated omission); service time reported separately | n/a | From the actual send time. Workers scale up as needed, so client-side queueing is small |
| Connections | New connection per request by default; reused when "Reuse connections" is ticked | Same (`-k` when reuse is ticked) | Same |
| Client efficiency | Single Python process (one core, GIL) | Single-threaded C | Multi-core Go, the most efficient of the three |
| Run length | Exactly `Requests` | Exactly `Requests` | About `Requests`: runs for Requests / rate seconds |
| Client-overload warning | Yes (reports when the sender fell behind schedule) | No | No |

### Strengths

- **Python (asyncio):** nothing to install, so it works everywhere the plugin's code env does. Supports both closed loop and open loop. Open loop latency counts queueing, so it shows what a real client would experience when the node falls behind. Warns when the generator itself is the bottleneck.
- **Apache Bench:** familiar, ubiquitous, and the baseline most teams already know. Exact request count. Good for a quick, rough "how many requests per second can it handle" check.
- **vegeta:** the most accurate and efficient client for fixed-rate tests, and the best choice for high rates because it uses all cores. Gives a full latency distribution at nanosecond resolution.

### When to use which

| If you need... | Use |
|---|---|
| A quick sanity check with a tool you may already have | Apache Bench |
| To run with nothing installed on the DSS host (locked-down or managed hosts) | Python (asyncio) |
| Tail latency (p99, p99.9) that is not distorted by a slow server | Python (open loop) or vegeta |
| To answer "does the endpoint hold N requests/s?" | Python (open loop) or vegeta |
| A rate above what one Python core can send (roughly a few thousand requests/s) | vegeta |
| An exact number of requests | Apache Bench or Python |
| Maximum throughput with N concurrent clients (closed loop) | Apache Bench or Python (leave Target rate empty) |
| The least client-side measurement noise | vegeta |
| The CPU inference ramp without installing anything | Python (asyncio) |

Rule of thumb: start with Python (asyncio) because it needs no setup. Switch to vegeta when you need high rates or the cleanest numbers. Use Apache Bench if you already have it and want a quick check. Whichever you pick, compare runs only against earlier runs made with the same generator and the same connection setting.

### Notes

- **Closed vs open loop.** In a closed loop each connection waits for its response before sending again, so a slow server slows the sender and hides overload. In an open loop requests are sent on a fixed schedule whatever the server does, so overload shows up as growing latency and failures.
- **Failures.** Python and vegeta count timeouts, connection errors and HTTP status 300 and above as failures and exclude them from the latency statistics.
- **Python generator limits.** It runs in one process. A "could not keep to its schedule" warning means the load generator, not the API node, is the bottleneck: lower the rate or concurrency, or switch to vegeta.
- **vegeta specifics.** The macro runs `vegeta attack` then `vegeta encode --to json` and computes the statistics itself. The concurrency ramp (CPU inference) runs each step for "Ramp step duration" seconds (default 5) with `-rate=0 -max-workers=<concurrency>`, which needs a recent vegeta 12.x. The vegeta integration has been unit-tested with a stub binary; check it against your installed version on first use.
- **Connections.** By default every request opens a new TCP connection, for all three generators, so their results are comparable. Tick "Reuse connections (keep-alive)" to reuse connections instead (`ab -k`, a pooled Python session, vegeta's default). Match it to your real clients: new connections suit many independent or short-lived callers, or when you want the TCP (and TLS) setup cost included; reuse suits a service calling the node through a connection pool. At high rates, new connections can exhaust the load generator's ephemeral ports (TIME_WAIT), and the failures then come from the client, not the API node; tick reuse or lower the rate. vegeta's `-keepalive=false` flag has not been checked against the real binary.
- **Placement.** Run the load generator from a host other than the API node when you can, so the two do not compete for CPU.

## API node CPU and memory utilization

All methods are agentless: nothing is installed or left on the API node. Assumes no other workload on the node.

| Method | Setting | What it gives | Needs |
|---|---|---|---|
| Black-box inference | "Infer CPU from a concurrency ramp" (default on) | Throughput knee and an estimated CPU % (utilization law, U = X x S / cores). Approximate; no memory. | Nothing; optionally the node's core count |
| SSH | Measure with: SSH | Whole-host CPU % and memory used, sampled every second from `/proc/stat` and `/proc/meminfo`, for one or more hosts | SSH access from the DSS host, by private key (file path or pasted, optional passphrase) or password |
| Kubernetes | Measure with: Kubernetes | Pod CPU (relative to the pod limit/request) and memory from metrics-server, sampled every 5 s | A kubeconfig (or in-cluster access) and metrics-server. Its resolution is coarse, so use runs longer than ~30 s |

SSH host keys are accepted automatically. Collector failures never fail the benchmark; they appear as warnings in the report.

### Setup per option

**Black-box inference (no setup)**
1. Leave "Infer CPU from a concurrency ramp" ticked.
2. After a discarded 2-second warm-up, the ramp runs concurrency 1, 2, 4, 8, ... for "Ramp step duration" seconds each (default 5, the same for every load generator). It keeps doubling until the throughput knee is confirmed, so you do not have to guess a concurrency level. "Ramp: maximum concurrency" (default 128) is only a safety cap. The ramp also stops early if a step has failed requests or the load generator saturates, and the report says why it stopped.
3. Read the result:
   - **Throughput knee.** The concurrency after which throughput stops scaling. It is "confirmed" when at least two later steps stay within 10%; otherwise it is "tentative" (this happens only when the ramp hit the maximum concurrency; raise "Ramp: maximum concurrency").
   - **CPU estimate.** U = X x S / cores, not capped at 100%. A value above 100% means the service time S includes non-CPU time (network, connection setup) or the node has more cores than entered, so treat it as an upper bound. The report also gives the CPU time per request implied if the node is saturated at the plateau (cores / max throughput).
   - **Generator CPU.** Python and vegeta report the load generator's own CPU use per step; if it is near saturation the plateau may be the generator, not the server.
4. Enter "CPU cores of the API node" to get a CPU % estimate (optional). Without it you still get the throughput curve and saturation point.

**SSH**
1. Pick a user on the API node that can read `/proc` (any normal user; no root or sudo needed) and make sure the DSS host can reach the node on the SSH port.
2. For key login, create a key pair if you don't have one: `ssh-keygen -t ed25519 -f ~/.ssh/benchmark_key`. Append the `.pub` file to `~/.ssh/authorized_keys` of that user on each API node (`ssh-copy-id -i ~/.ssh/benchmark_key.pub user@node`).
3. Confirm it works from the DSS host, as the OS user that runs DSS: `ssh -i ~/.ssh/benchmark_key user@node 'head -n1 /proc/stat'`.
4. In the macro: set "Measure CPU / memory with" to SSH, enter the host(s) (comma-separated for several API nodes), port and user.
5. Choose "Private key" and give either the key file path (readable by the DSS OS user) or paste the key text. Fill the passphrase only if the key is encrypted. Or choose "Password" and enter it.
6. Make sure the code env includes `paramiko` (it is in `requirements.txt`; update the code env after installing or upgrading the plugin).

**Kubernetes**
1. Check metrics-server is installed in the cluster: `kubectl top pods -n <namespace>` should return values.
2. Give the DSS host access: a kubeconfig file readable by the DSS OS user, or run DSS inside the cluster with a service account. The account needs `get`/`list` on `pods` (core API) and on `pods` in `metrics.k8s.io` in the target namespace.
3. Find the API node pods' namespace and a label that selects only them: `kubectl get pods -n <namespace> --show-labels` (e.g. `app=my-api-service`).
4. In the macro: set "Measure CPU / memory with" to Kubernetes, enter namespace and label selector. Kubeconfig path and context are optional; if blank it tries in-cluster config, then `~/.kube/config`.
5. Set pod CPU and memory limits (or requests) on the deployment so CPU % is meaningful; without them CPU is shown as cores x 100.
6. Use a run of 30 seconds or more, since metrics-server updates only every 15-60 s.
7. Make sure the code env includes `kubernetes` (in `requirements.txt`).

## Requirements

- Apache Bench (`ab`) on the `PATH` of the machine running DSS, only if you use the Apache Bench generator.
- The `vegeta` binary on the DSS host (v12.x), only if you use the vegeta generator.
- A plugin code environment with `matplotlib`, `aiohttp`, `paramiko` and `kubernetes`. pandas comes from DSS's core packages.

## Building

`./build.sh` writes the plugin bundle to `dist/dss-plugin-<id>-<version>.zip`, ready to install in DSS.
