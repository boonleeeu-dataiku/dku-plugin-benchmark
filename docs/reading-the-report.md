[Docs index](README.md)

# Reading the report

All figures are measured from the DSS host, so response times include network time to the node. Concurrency means requests in flight at once. The true peak can fall between tested levels.

Every sentence in the report states one fact, and says the same thing for every run where that fact falls in the same band: for example, CPU under 70% is always "under 70% of its CPU". The [wording catalogue](report-wording.md) lists every sentence the report can print; the [report wording spec](report-assessment-spec.md#3-facts-and-bands) gives each band's exact edges.

## Capacity summary

The box at the top.

**Banner.** Shown only when the results cannot be used as they are:
- **Results inconclusive**: some requests took far longer than most (a p99 of a second or more against a median 20 times lower, or a mean above 1.5 times the p99), in the main run or in two or more ramp steps, while the node's measured CPU was under 70% or not measured. The summary gives nothing else; the data sections stay, greyed, with the affected ramp steps marked "delayed requests". Run the test again, for example with Reuse connections ticked or from a host closer to the node, and compare.
- **Results not usable**: more than 1% of the requests failed in every ramp step, or in the main run without a ramp. The report then shows only the failed requests (in the main run section), the notes and the test conditions.

**What the node can do** (from the ramp):
- The **peak**: the highest throughput of a step without failed requests, with its response times. Or why the ramp found none: no ramp was run, fewer than 2 steps gave usable results (and whether requests took longer than a step), throughput stalled while the CPU was under 30%, or the load generator reached its limit (more than 80% of its CPU, or event-loop lag above 20 ms).
- With a peak: the **recommended concurrency** (the lowest level reaching 90% of the peak); then one of: the **safe ceiling** (a later step fell below 80% of the peak), throughput **highest at the highest level** with a measured throughput, or throughput that **stopped growing** past the peak; the **CPU at the peak**; how long **one request at a time** took (median and mean); and the **latency target**, if set: met at every level, at some (named), or at none.
- Without a ramp, the latency target is said of the main run.

**Your load** (from the main run):
- The **result**: one run, or several runs within 10% of each other, or more than 10% apart. With repeats, the figures are the worst run's: the one with the most failures, then the lowest throughput.
- **Failed requests**: none, 1% or less, or more than 1%, over all the runs.
- The node's **CPU** during the main run, on the same scale as at the peak.
- With a peak, **where the load sits**: below, at or above the recommended concurrency, or above the safe ceiling (closed loop); below 90% of the peak, from 90% to under 100% of it, or at or above it (open loop); or, whatever the loop, serving more than 1.1 times the peak, which means the ramp's peak understates the endpoint.
- How many **notes** there are.

**CPU** is always the busiest node's or pod's average, on one scale, stated as its range only: under 70%, 70% to under 90%, or 90% or more. The summary states the band, not the measured value; the measured CPU is in the tables, to one decimal (90.82% is 90.8%), never rounded toward a band. It is not given for a pod with a container without a CPU limit (100% is then partly or wholly its request or one core, and it can pass 100%): with several pods, the summary uses only the pods with a CPU limit on every container, and a note says when others were left out, nor from a reading whose window began before the step or run.

## Sections

| Section | Shown when | Holds |
|---|---|---|
| **Concurrency ramp** | the ramp ran | Chart of requests/s and p50/p95/p99 (log scale) per concurrency, with the target line and shading for degraded levels. A table adding the mean, failed requests and generator CPU (and node CPU with SSH or Kubernetes), with a Note column marking the peak, recommended, degraded, failed, stalled, slow and delayed rows. Where the CPU figures come from, and why the ramp stopped. Black-box with the cores entered: the CPU estimate (throughput x the time of one request / cores, an upper bound). SSH: the measured CPU per request |
| **Main run** | always | The generator's call, result table, latency percentiles and the response time of each request (with Apache Bench, its own output). One row per repeat. The failed requests of every ramp step and main run, with their kinds, and the first error response body |
| **API node CPU and memory** | SSH or Kubernetes | The node's or pods' CPU and memory during the main run (with 2 or more readings), a chart over the whole test, and what 100% CPU means |
| **Notes** | any is true | One line each: the peak step had failures, the generator was near or at its limit, requests opened new connections, local ports ran out, TCP retransmits, certificate errors, "queue is full", ramp steps or the main run with too few CPU readings, readings left out (before the run, or in the pauses between repeats), collector errors |

**Collapsed sections**: "How to read this report", and the test conditions (date in UTC, plugin version, target URL, test mode, generator and host, load generator CPU use in the main run, connection mode, payload size, timeout, main run, ramp settings, latency target, cores entered, detected pod resources).

## Macro log

The log contains the plain-text `BENCHMARK SUMMARY` of each main run and the ramp steps, then `BENCHMARK REPORT SUMMARY`: the report's sentences as plain text, handy to copy because the log screen truncates HTML. Two JSON lines follow: `BENCHMARK VERDICT` (each fact's band and figures, schema 4) and `BENCHMARK CAPTURE` (the settings that shape the measurement, each ramp step, the main run, every CPU reading and the verdict). The capture leaves out the target URL, the API key, the payload and the SSH settings; host names and IP addresses are replaced by `<host>` and `<ip>`, node and pod names by `node-1`, `pod-1` and so on, and response bodies are left out. Check it before sharing it all the same: an error message can name a host the plugin does not know.
