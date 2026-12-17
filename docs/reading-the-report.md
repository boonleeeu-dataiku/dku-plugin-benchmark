[Docs index](README.md)

# Reading the report

- All figures are measured from the DSS host, so response times include the network time to the node.
- Concurrency means requests in flight at once. The true peak can fall between two tested levels.
- Every sentence states one fact and says the same thing for every run where that fact falls in the same band. For example, CPU from 70% to under 90% always reads "70% to under 90% of its CPU". The [wording catalogue](report-wording.md) lists every sentence the report can print, and the [spec](report-assessment-spec.md#3-facts-and-bands) gives each band's edges.

## Capacity summary

**Banner**, shown only when the results cannot be used as they are:

| Banner | When | What the report then shows |
|---|---|---|
| **Results inconclusive** | Some requests took far longer than most (a p99 of 1 s or more and 20 times the median, or a mean above 1.5 times the p99), in the main run or in two or more ramp steps, while the node's measured CPU was under 70% or not measured | No summary below the banner. The data sections stay, greyed, and the affected ramp steps are marked "delayed requests" |
| **Results not usable** | More than 1% of the requests failed in every ramp step, or in a main run without a ramp | Only the failed requests (in the main run section), the notes and the test conditions |

**What the node can do** (from the ramp):

- The **peak**: the highest throughput of a usable step, with its response times. Or why the ramp found none: no ramp was run; fewer than 2 steps gave usable results (and whether requests took longer than a step); throughput stalled while the CPU was under 30%; or the load generator reached its limit (more than 80% of its CPU, or event-loop lag above 20 ms).
- With a peak:
  - the **lowest concurrency reaching 90% of the peak**;
  - one of: a later step whose throughput **fell below 80% of the peak**, throughput **highest at the highest level**, or throughput that **stopped growing** past the peak;
  - the **CPU at the peak**;
  - how long **one request at a time** took (median and mean);
  - the **latency target**, if set: met at every level, at some (named), or at none.
- Without a ramp, only the latency target of the main run.

**Your load** (from the main run):

- The **result**: one run, or several runs within 10% of each other, or more than 10% apart. With repeats, the figures are those of one run, named by its number: the largest share of failed requests, then the lowest throughput.
- **Failed requests** over all the runs: none, 1% or less, or more than 1%.
- The node's **CPU** during the main run.
- With a peak, **where the load sits**: below, at or above the lowest concurrency reaching 90% of the peak, or above the last step before throughput fell below 80% of the peak (closed loop); below 90% of the peak, from 90% to under it, or at or above it (open loop); or, in either loop, more than 1.1 times the peak served.
- How many **notes** there are.

**CPU** is the busiest node's or pod's average, stated as its range only: under 70%, 70% to under 90%, or 90% or more. The measured value is in the tables, to one decimal (90.82% is 90.8%), never rounded toward a range. CPU is not stated:

- for a ramp step with no reading whose window lies inside it (marked "lagging" in the ramp table);
- for Kubernetes pods with a container without a CPU limit. The summary uses only the pods with a CPU limit on every container, and a note says when others were left out.

## Sections

| Section | Shown when | Holds |
|---|---|---|
| **Concurrency ramp** | the ramp ran | A chart of requests/s and p50/p95/p99 per concurrency, with the latency target and degraded levels. A table adding the mean, failed requests, generator CPU and, with SSH or Kubernetes, node CPU, with a Note column (peak, lowest at 90% of peak, degraded, failed requests, stalled, delayed requests, requests longer than the step). Where the CPU figures come from and why the ramp stopped. Black-box with the cores entered: the CPU estimate (highest ramp throughput x the mean time of one request / cores). SSH with one host: the measured CPU per request |
| **Main run** | always | The generator's call, the result table, latency percentiles and each request's response time (Apache Bench: its own output). One row per repeat. The failed requests of every ramp step and main run, by kind, with the first error response body |
| **API node CPU and memory** | SSH or Kubernetes | CPU and memory of each node or pod during the main run, a chart over the whole test, and what 100% CPU is |
| **Notes** | any note is true | One line each. The list is in the [spec](report-assessment-spec.md#3-facts-and-bands) |

Collapsed at the end: **How to read this report** (the terms), and **Test conditions** (date in UTC, plugin version, target, test mode, generator and its host, generator CPU in the main run, connections, certificate check, payload size, timeout, main run, repeats, ramp settings, latency target, cores entered, detected pod resources).

## Macro log

| Line | Holds |
|---|---|
| `BENCHMARK SUMMARY` | Each main run's and ramp step's figures, as plain text |
| `COLLECTOR ERRORS` | The SSH or Kubernetes collector's errors, when there are any |
| `BENCHMARK REPORT SUMMARY` | The report's sentences as plain text, easy to copy (the log screen truncates HTML) |
| `BENCHMARK VERDICT` | One JSON line: each fact's band and figures (schema 4) |
| `BENCHMARK CAPTURE` | One JSON line: the settings that shape the measurement, each ramp step, the main run, every CPU reading and the verdict |

The capture leaves out the target URL, the API key, the payload, the SSH settings and response bodies. Host names and IP addresses become `<host>` and `<ip>`, and node and pod names `node-1`, `pod-1` and so on. Check it before sharing all the same: an error message can name a host the plugin does not know.
