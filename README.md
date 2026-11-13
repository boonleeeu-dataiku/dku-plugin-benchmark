# Benchmark (Dataiku DSS plugin)

A Dataiku DSS plugin that measures the speed and success rate of a Dataiku API node endpoint using either [Apache Bench](https://httpd.apache.org/docs/2.4/programs/ab.html) (`ab`) a built-in Python (asyncio) load generator, or [vegeta](https://github.com/tsenart/vegeta).

## What it does

The plugin provides one macro (Python runnable), **Benchmarking**. It sends a configurable load of POST requests to an API endpoint and returns an HTML report containing:

- a plain-language **Capacity summary** at the top: peak throughput, recommended concurrency, safe ceiling, latency-target result, warnings,
- the main run's results (the exact command, throughput, latency percentiles, failed requests) and a plot of response time against the percentage of requests served,
- the concurrency ramp: a chart and table of throughput and latency per concurrency level, and why the ramp stopped,
- an indicative CPU estimate, a "How to read this report" legend and the test conditions (collapsed sections),
- optionally, the API node's CPU and memory utilization from SSH or Kubernetes (see below).

See [Reading the report](#reading-the-report).

## Parameters

| Parameter | Description |
|---|---|
| URL and port | Base URL of the API node (use `127.0.0.1` for localhost). Default `http://127.0.0.1:11050` |
| Service ID | Service name as listed on the API node |
| Endpoint ID | Endpoint name as listed on the API node |
| Endpoint type | Prediction, code, query or dataset lookup endpoint |
| JSON payload | Body POSTed to the endpoint |
| Requests | Python and Apache Bench only. Total number of requests to send (default 100). Hidden for vegeta, which runs for Run length |
| Load generator | Python (asyncio) (default), Apache Bench or vegeta. See [Load generators](#load-generators) |
| Concurrency | Number of simultaneous requests (default 10) |
| Run length (s) | vegeta only. Length of the main run, closed or open loop (default 30). Requests is not used with vegeta |
| Target rate | vegeta only. 0 or empty (default) means closed loop: Concurrency workers send as fast as the server answers. Above 0, open loop at that fixed rate (Concurrency is not used) for Run length seconds |
| Repeat main run (times) | vegeta only, with or without the ramp. Runs the main run 1 to 10 times (default 1, 5 s pause between runs) and reports how many runs had failures. One clean run does not prove a rate is sustainable, because stalls on a node can be intermittent. The ramp runs once |
| Verify SSL certificate | Shown for https URLs, default on. Untick to test an endpoint with a self-signed or internal-CA certificate. Applies to Python (aiohttp) and vegeta (`-insecure`). Apache Bench never verifies certificates, so it is unaffected. With verification on, a self-signed certificate shows up as failed requests with a certificate error and a tip in the report. The test conditions record whether the certificate was verified |
| Reuse connections | All generators. Off (default): new TCP connection per request. On: keep-alive |
| Request timeout | Python and vegeta. Per-request timeout in seconds (default 60) |
| vegeta path | vegeta only. Optional full path to the binary if it is not on the DSS host's `PATH` |
| API key | Optional. Only needed if the endpoint is protected by Basic Auth |
| Run a concurrency ramp | Default on. Runs the ramp that produces the capacity summary (peak throughput, recommended concurrency), chart and table. Useful with or without SSH/Kubernetes; without them it also estimates node CPU. Related settings (ramp maximum concurrency, step duration, CPU cores) appear when ticked |
| Show advanced settings | Default off. Reveals the request timeout, vegeta path, ramp maximum concurrency, ramp step duration, CPU cores and the CPU/memory collector (SSH, Kubernetes). The defaults suit most runs |
| Latency target (ms) | Optional. The summary then reports the best tested concurrency and throughput that keep the chosen percentile under this target |
| Latency target percentile | p50, p95 (default) or p99. Shown when a latency target is set |

## Load generators

Three load generators are available. All send the same POST payload and feed the same optional CPU/memory sections.

### Comparison

| | Python (asyncio) | Apache Bench | vegeta |
|---|---|---|---|
| Install | Nothing (`aiohttp` from the code env) | `ab` on the DSS host's `PATH` | Single binary on the DSS host (`PATH` or "vegeta path") |
| Load model | Closed loop | Closed loop | Closed loop (default) or open loop at a fixed rate, both timed (Run length, default 30 s) |
| Latency resolution | Sub-millisecond, p50 to p99.9 | Integer milliseconds, coarse percentile table | Nanosecond-level, p50 to p99.9 |
| Latency basis in open loop | n/a (closed loop only) | n/a | From the actual send time. Workers scale up as needed, so client-side queueing is small |
| Connections | New connection per request by default; reused when "Reuse connections" is ticked | Same (`-k` when reuse is ticked) | Same |
| Client efficiency | Single Python process (one core, GIL) | Single-threaded C | Multi-core Go, the most efficient of the three |
| Run length | Exactly `Requests` | Exactly `Requests` | Timed: Run length seconds (default 30), `Requests` not used |
| Client-overload warning | Yes (reports when the generator is saturated) | No | No |

### Strengths

- **Python (asyncio):** nothing to install, so it works everywhere the plugin's code env does. Closed loop only. Warns when the generator itself is the bottleneck.
- **Apache Bench:** familiar, ubiquitous, and the baseline most teams already know. Exact request count. Good for a quick, rough "how many requests per second can it handle" check.
- **vegeta:** the most accurate and efficient client for fixed-rate tests, and the best choice for high rates because it uses all cores. Gives a full latency distribution at nanosecond resolution.

### When to use which

| If you need... | Use |
|---|---|
| A quick sanity check with a tool you may already have | Apache Bench |
| To run with nothing installed on the DSS host (locked-down or managed hosts) | Python (asyncio) |
| Tail latency (p99, p99.9) that is not distorted by a slow server | vegeta (open loop) |
| To answer "does the endpoint hold N requests/s?" | vegeta (open loop) |
| Throughput above what one Python core can send (roughly a few thousand requests/s) | vegeta |
| An exact number of requests | Apache Bench or Python |
| Maximum throughput with N concurrent clients (closed loop) | Apache Bench, Python or vegeta (Target rate 0) |
| The least client-side measurement noise | vegeta |
| The CPU inference ramp without installing anything | Python (asyncio) |

Rule of thumb: start with Python (asyncio) because it needs no setup. Switch to vegeta when you need high rates or the cleanest numbers. Use Apache Bench if you already have it and want a quick check. Whichever you pick, compare runs only against earlier runs made with the same generator and the same connection setting.

### Notes

- **Closed vs open loop.** In a closed loop each connection waits for its response before sending again, so a slow server slows the sender and hides overload. In an open loop requests are sent on a fixed schedule whatever the server does, so overload shows up as growing latency and failures.
- **Failures.** Python and vegeta count timeouts, connection errors and HTTP status 300 and above as failures and exclude them from the latency statistics.
- **Python generator limits.** It runs in one process. A "generator-bound" warning means the load generator, not the API node, is the bottleneck: lower the concurrency, run from a less loaded host, or switch to vegeta.
- **vegeta specifics.** The macro runs `vegeta attack` then `vegeta encode --to json` and computes the statistics itself. Without a target rate the main run is closed loop (`-rate=0 -max-workers=<Concurrency>`); with a rate it is open loop. Both last Run length seconds (default 30). The concurrency ramp (CPU inference) runs each step for "Ramp step duration" seconds (default 5) with `-rate=0 -max-workers=<concurrency>`, which needs a recent vegeta 12.x. The vegeta integration has been unit-tested with a stub binary; check it against your installed version on first use.
- **Connections.** By default every request opens a new TCP connection, for all three generators, so their results are comparable. Tick "Reuse connections (keep-alive)" to reuse connections instead (`ab -k`, a pooled Python session, vegeta's default). Match it to your real clients: new connections suit many independent or short-lived callers, or when you want the TCP (and TLS) setup cost included; reuse suits a service calling the node through a connection pool. At high rates, new connections can exhaust the load generator's ephemeral ports (TIME_WAIT), and the failures then come from the client, not the API node; tick reuse or lower the rate. vegeta's `-keepalive=false` flag has not been checked against the real binary.
- **Placement.** Run the load generator from a host other than the API node when you can, so the two do not compete for CPU.

## Reading the report

All figures are measured from the DSS host, so response times include network time to the node. Concurrency means requests in flight at once. The true peak can fall between tested levels.

**Capacity summary** (top box, needs the ramp):
- **Peak throughput**: the highest requests/s seen, at which concurrency, with the latency at that point.
- **Recommended concurrency**: the lowest tested level reaching 90% of the peak. Going higher mostly adds waiting.
- **Safe ceiling and collapse**: if throughput falls below 80% of the peak at higher concurrency, the report names the level where it degrades. If it only flattens, it says so. Erratic results (a degraded step followed by a large recovery) are called out as unstable.
- **Latency target**: with a target set, the best tested level that meets it and its throughput, or the lowest level that already exceeds it, or a note that every tested level meets it.
- **Single-request time**: latency at concurrency 1.
- **Warnings**: failed requests, a generator-bound result, a main run above the safe ceiling.

**Ramp chart and table**: requests/s and p50/p95/p99 (log scale) per concurrency, the target line, and shading for degraded levels. The table adds mean, failed requests and generator CPU, and a Note column marking the peak, recommended and degraded rows.

**Collapsed sections**: the indicative CPU estimate, a "How to read this report" legend, and the test conditions (date in UTC, plugin version, target URL, generator and host, connection mode, payload size, timeout, main run, ramp settings, latency target, cores entered).

The macro log also contains plain-text `BENCHMARK SUMMARY`, `CAPACITY SUMMARY` and `BLACK-BOX INFERENCE` blocks, which are handy to copy because the log screen truncates HTML.

## API node CPU and memory utilization

All methods are agentless: nothing is installed or left on the API node. Assumes no other workload on the node.

| Method | Setting | What it gives | Needs |
|---|---|---|---|
| Black-box inference | "Run a concurrency ramp" (default on) | Throughput knee and an estimated CPU % (utilization law, U = X x S / cores). Approximate; no memory. | Nothing; optionally the node's core count |
| SSH | Measure with: SSH | Whole-host CPU % and memory used, sampled every second from `/proc/stat` and `/proc/meminfo`, for one or more hosts | SSH access from the DSS host, by private key (file path or pasted, optional passphrase) or password |
| Kubernetes | Measure with: Kubernetes | Pod CPU (relative to the pod limit/request) and memory from metrics-server, sampled every 5 s | A kubeconfig (or in-cluster access) and metrics-server. Its resolution is coarse, so use runs longer than ~30 s |

SSH host keys are accepted automatically. Collector failures never fail the benchmark; they appear as warnings in the report.

### Setup per option

**Black-box inference (no setup)**
1. Leave "Run a concurrency ramp" ticked.
2. After a discarded 2-second warm-up, the ramp runs concurrency 1, 2, 4, 8, ... for "Ramp step duration" seconds each (default 5, the same for every load generator). It keeps doubling until the throughput knee is confirmed, so you do not have to guess a concurrency level. "Ramp: maximum concurrency" (default 128) is only a safety cap. The ramp also stops early if a step has failed requests or the load generator saturates, and the report says why it stopped.
3. Read the result:
   - **Throughput knee.** The concurrency after which throughput stops scaling. It is "confirmed" when at least two later steps stay within 10%; otherwise it is "tentative" (this happens only when the ramp hit the maximum concurrency; raise "Ramp: maximum concurrency").
   - **CPU estimate.** U = X x S / cores, not capped at 100%. A value above 100% means the service time S includes non-CPU time (network, connection setup) or the node has more cores than entered, so treat it as an upper bound. The report also gives the CPU time per request implied if the node is saturated at the plateau (cores / max throughput).
   - **Generator CPU.** Python and vegeta report the load generator's own CPU use per step. A step is flagged generator-bound when that use exceeds 80% of the generator's CPU budget (one core for Python, all cores for vegeta) or when the event loop wakes more than 20 ms late (p99). The ramp then stops and the report says the result is limited by the load generator, not the node. Small lags of a few ms are ordinary OS jitter and are not flagged.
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
