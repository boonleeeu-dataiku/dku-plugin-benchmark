# Benchmark (Dataiku DSS plugin)

A Dataiku DSS plugin that measures the speed and success rate of a Dataiku API node endpoint using either [Apache Bench](https://httpd.apache.org/docs/2.4/programs/ab.html) (`ab`) or a built-in Python (asyncio) load generator.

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
| Load generator | Apache Bench (default) or Python (asyncio). See below |
| Concurrency | Number of simultaneous requests (default 10) |
| Target rate | Python only. Requests per second for an open-loop run. Empty or 0 means closed loop |
| Request timeout | Python only. Per-request timeout in seconds (default 60) |
| API key | Optional. Only needed if the endpoint is protected by Basic Auth |

## Load generators

| | Apache Bench | Python (asyncio) |
|---|---|---|
| Install | `ab` must be on the DSS host's `PATH` | Nothing; uses `aiohttp` from the code env |
| Load model | Closed loop: `Concurrency` connections, each sending its next request when the previous one returns | Closed loop (same), or open loop at a fixed `Target rate` |
| Latency resolution | Integer milliseconds, coarse percentile table | Sub-millisecond, p50 to p99.9 |
| Latency in open loop | n/a | Measured from the *intended* send time, so queueing behind a slow server is counted (corrects coordinated omission). Service time is reported separately |
| Connections | New connection per request (no keep-alive) | Pooled and reused (keep-alive) |

Notes for the Python generator:
- Failed requests (timeouts, connection errors, HTTP status 300 and above) are counted separately and excluded from the latency statistics.
- It runs in a single process. If the report shows a "could not keep to its schedule" warning, the load generator, not the API node, is the bottleneck: lower the rate or concurrency, or run from a less loaded host.
- Because of keep-alive, its numbers are not directly comparable with `ab`'s.
- Run it from a host other than the API node when you can, so the two do not compete for CPU.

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
2. Set Concurrency to the highest level you want to probe (e.g. 16). The ramp runs 1, 2, 4, 8, 16 with up to 200 requests per step.
3. Optional: enter "CPU cores of the API node" to get a CPU % estimate. Without it you still get the throughput curve and saturation point.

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
- A plugin code environment with `matplotlib`, `aiohttp`, `paramiko` and `kubernetes`. pandas comes from DSS's core packages.

## Building

`./build.sh` writes the plugin bundle to `dist/dss-plugin-<id>-<version>.zip`, ready to install in DSS.
