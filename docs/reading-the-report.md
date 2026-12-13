[Docs index](README.md)

# Reading the report

All figures are measured from the DSS host, so response times include network time to the node. Concurrency means requests in flight at once. The true peak can fall between tested levels.

**Results not conclusive** (red box replacing the Capacity summary): shown when a share of the requests lost seconds before being served while the node was not busy. The signature is a p99 of a second or more against a median of milliseconds, or a mean well above the p99, in the main run or in two or more ramp steps, with measured node CPU below 70% (or not measured; a lagging Kubernetes figure counts as not measured). The report then gives no peak, recommended concurrency, safe ceiling, utilization estimate or latency-target verdict. The tables and charts stay, greyed and marked "reference only", with affected ramp steps marked "delayed requests". The node CPU and memory readings are still valid. Run the test again, ideally with Reuse connections ticked or from a host closer to the node, and compare. The plugin does not diagnose the cause (connection setup, the network path or a service limit). On a Linux load generator host the box also shows the TCP segments the host retransmitted during the run.

**Capacity summary** (top box, needs the ramp):
- **Peak throughput**: the highest requests/s seen, at which concurrency, with the latency at that point.
- **Recommended concurrency**: the lowest tested level reaching 90% of the peak. Going higher mostly adds waiting.
- **Safe ceiling and collapse**: if throughput falls below 80% of the peak at higher concurrency, the report names the level where it degrades. If it only flattens, it says so. Erratic results (a degraded step followed by a large recovery) are called out as unstable.
- **Latency target**: with a target set, the best tested level that meets it and its throughput, or the lowest level that already exceeds it, or a note that every tested level meets it.
- **Single-request time**: latency at concurrency 1.
- **Failed steps and the peak**: a ramp step with failed requests is not used for the peak or the recommendation; the summary says when the highest throughput was such a step. The reasons for the failures (for example HTTP 503 "Request queue is full") are listed under the ramp table.
- **"The node was not the limit"**: when node CPU at the peak is low (never concluded from a lagging Kubernetes reading), the peak measures something else (connection setup, a load balancer, the network, the load generator or a service queue). With Kubernetes, compare a run with and without Reuse connections: with new connections the path may cap throughput long before the pod's CPU does.
- **CPU limit and throttling (Kubernetes)**: a pod at its CPU limit is paused for the rest of each 100 ms period once its quota is used, so expect a group of slow requests at p90 and above. Check `nr_throttled` and `throttled_usec` in `/sys/fs/cgroup/cpu.stat` inside the pod, and raise the limit or lower the concurrency.
- **No reliable node CPU figure (Kubernetes)**: the ramp steps were too short for a reading taken wholly inside the step.
- **Repeated main runs (vegeta)**: how many repeats had failures and, in open loop, whether the rate looks sustainable.
- **Warnings**: failed requests, a generator-bound result, a main run above the safe ceiling.

**Run summary** (top box, ramp off): one measurement at the configured load, with throughput, latency, failures, the latency-target verdict if set, and with SSH or Kubernetes a warning when the node was saturated. It gives no peak, recommended concurrency or safe ceiling.

**Layout of the details**: labelled blocks follow the summary. Each table and chart title says whether it belongs to the ramp or the main run.

| Block | Shown when | Holds |
|---|---|---|
| **Concurrency ramp** | the ramp is on | Chart of requests/s and p50/p95/p99 (log scale) per concurrency, with the target line and shading for degraded levels. A table adding mean, failed requests and generator CPU (and node CPU with SSH or Kubernetes), with a Note column marking the peak, recommended and degraded rows. Why the ramp stopped, and the CPU estimate (black-box) or measured CPU cost per request (SSH) |
| **Main run** | always | One run at the configured Requests and Concurrency (or Run length): result table, latency percentiles, errors, response time of each request, one row per repeat, node use during the run (SSH or Kubernetes) and how it compares with the ramp. With Apache Bench, its own output replaces the first tables |
| **API node CPU and memory over the whole test** | SSH or Kubernetes | Time-series chart of the main run and, when it ran, the ramp steps. Readings are marked with dots when there are 30 or fewer per host or pod |

The Capacity summary comes from the ramp, not the main run. A main run above the safe ceiling describes an overloaded node.

**Collapsed sections**: the CPU estimate or CPU cost per request, a "How to read this report" legend, and the test conditions (date in UTC, plugin version, target URL, test mode, generator and host, load generator CPU use in the main run, connection mode, payload size, timeout, main run, ramp settings, latency target, cores entered, detected pod resources).

The macro log also contains plain-text `BENCHMARK SUMMARY`, `CAPACITY SUMMARY` and `BLACK-BOX INFERENCE` blocks, which are handy to copy because the log screen truncates HTML. Two JSON lines follow them: `BENCHMARK VERDICT` (what the report concludes) and `BENCHMARK CAPTURE` (the settings that shape the measurement, each ramp step, the main run, every CPU reading and the verdict), which the plugin's own checks compare with its simulator. The capture leaves out the target URL, the API key, the payload and the SSH settings; host names and IP addresses are replaced by `<host>` and `<ip>`, node and pod names by `node-1`, `pod-1` and so on, and response bodies are left out. Check it before sharing it all the same: an error message can name a host the plugin does not know.
