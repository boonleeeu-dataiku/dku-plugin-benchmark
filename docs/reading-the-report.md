[Docs index](README.md)

# Reading the report

All figures are measured from the DSS host, so response times include network time to the node. Concurrency means requests in flight at once. The true peak can fall between tested levels.

**Results not conclusive** (red box replacing the Capacity summary): shown when a share of the requests lost seconds before being served while the node was not busy. The signature is a p99 of a second or more against a median of milliseconds, or a mean well above the p99, in the main run or in two or more ramp steps, with measured node CPU below 70%. The report then gives no peak, recommended concurrency, safe ceiling, utilization estimate or latency-target verdict. The tables and charts stay, greyed and marked "reference only", with affected ramp steps marked "delayed requests". The node CPU and memory readings are still valid. Run the test again, ideally with Reuse connections ticked or from a host closer to the node, and compare. The plugin does not diagnose the cause (connection setup, the network path or a service limit). On a Linux load generator host the box also shows the TCP segments the host retransmitted during the run.

**Capacity summary** (top box, needs the ramp):
- **Peak throughput**: the highest requests/s seen, at which concurrency, with the latency at that point.
- **Recommended concurrency**: the lowest tested level reaching 90% of the peak. Going higher mostly adds waiting.
- **Safe ceiling and collapse**: if throughput falls below 80% of the peak at higher concurrency, the report names the level where it degrades. If it only flattens, it says so. Erratic results (a degraded step followed by a large recovery) are called out as unstable.
- **Latency target**: with a target set, the best tested level that meets it and its throughput, or the lowest level that already exceeds it, or a note that every tested level meets it.
- **Single-request time**: latency at concurrency 1.
- **Failed steps and the peak**: a ramp step with failed requests is not used for the peak or the recommendation; the summary says when the highest throughput was such a step. The reasons for the failures (for example HTTP 503 "Request queue is full") are listed under the ramp table.
- **"The node was not the limit"**: when node CPU at the peak is low, the peak measures something else (connection setup, a load balancer, the network, the load generator or a service queue). With Kubernetes, compare a run with and without Reuse connections: with new connections the path may cap throughput long before the pod's CPU does.
- **CPU limit and throttling (Kubernetes)**: a pod at its CPU limit is paused for the rest of each 100 ms period once its quota is used, so expect a group of slow requests at p90 and above. Check `nr_throttled` and `throttled_usec` in `/sys/fs/cgroup/cpu.stat` inside the pod, and raise the limit or lower the concurrency.
- **Warnings**: failed requests, a generator-bound result, a main run above the safe ceiling.

**Layout of the details**: three labelled blocks follow the summary. **Concurrency ramp** (shown when the ramp is on) holds the ramp chart, the ramp table and its notes; every row there is a timed ramp step. **Main run** holds the result table, latency percentiles, the response-time chart and the API node use during that run; these are one run at the configured Requests and Concurrency (or Run length). **API node CPU and memory over the whole test** holds the time-series chart covering the main run, and the ramp steps when the ramp ran (SSH and Kubernetes modes only). The Capacity summary comes from the ramp block, not the main run.

**Ramp chart and table**: requests/s and p50/p95/p99 (log scale) per concurrency, the target line, and shading for degraded levels. The table adds mean, failed requests and generator CPU, and a Note column marking the peak, recommended and degraded rows.

**Collapsed sections**: the indicative CPU estimate, a "How to read this report" legend, and the test conditions (date in UTC, plugin version, target URL, generator and host, load generator CPU use in the main run, connection mode, payload size, timeout, main run, ramp settings, latency target, cores entered).

The macro log also contains plain-text `BENCHMARK SUMMARY`, `CAPACITY SUMMARY` and `BLACK-BOX INFERENCE` blocks, which are handy to copy because the log screen truncates HTML.
