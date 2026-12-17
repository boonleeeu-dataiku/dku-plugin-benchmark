[Docs index](README.md)

# Changelog

## 0.10.4
After a real black-box vegeta run of 0.10.3: an open loop at 2000 requests/s, repeated 3 times, whose results were not usable.
- **Repeated runs name the run the figures come from by its number** instead of calling it "the worst run": "Figures from run 3 (the largest share of failed requests, then the lowest throughput): …". The note under the repeat table, Test conditions ("details show run 3") and the log ("RUN 3 OF 3") say the same. Which run is used has not changed.
- **CPU cores of the API node is used and shown only with the ramp on**, as the form shows it. With the ramp off, a value left from an earlier run was printed in Test conditions, although nothing used it.

## 0.10.3
- **No "safe ceiling" or "recommended concurrency".** Both judged the run: a step past the drop can still serve every request, only more slowly, and "recommended" was advice. The summary now states the facts only. "Concurrency 8 was the lowest level that reached 90% of the peak: …" replaces "Recommended concurrency: 8, …", and "At concurrency 16, throughput fell below 80% of the peak." replaces "Safe ceiling: concurrency 8. At concurrency 16, …". Where the main run sits reads, for example, "Concurrency 32 is above concurrency 8, the last step before throughput fell below 80% of the peak.", no longer in bold. The ramp table's Note column says "lowest at 90% of peak", and the legend no longer defines a safe ceiling. Raised while reading a real black-box ramp run of 0.10.2.

## 0.10.2
- **The stalled-step and delay checks judge CPU only from pods with a CPU limit on every container**, as the summary's CPU sentences do since 0.10.1. A pod without one was still counted, its CPU measured against its request: it could mark a ramp step stalled, or stop the delay check from marking the results inconclusive. When no pod has a CPU limit on every container, these checks run without CPU, as in black-box mode. Found by reading the code in the review of the first real Kubernetes run of 0.10.1.
- **CPU cores of the API node** is shown in black-box mode only, and used only there. In Kubernetes mode it had no effect on any figure.
- The help text of "Run a concurrency ramp" says that in black-box mode CPU is estimated only when the cores are entered.

## 0.10.1
After a real Kubernetes vegeta run with 0.10.0, whose review found this in the code (the run itself did not hit it).
- **Kubernetes CPU is judged per pod.** A pod is judged only when every one of its containers sets a CPU limit. Until now one CPU limit in any container of any pod was enough, so a pod whose CPU was not capped (a sidecar without a limit, or a second pod without one) could get a CPU range sentence measured against its request, which it can pass. The summary's two CPU sentences now come from the other pods only and say so ("the pod with a CPU limit on every container"), and a new note says when pods were left out. When no pod has a CPU limit on every container, CPU is not judged, as before.
- **Every sentence states information only**: no explanation, consequence ("so …"), possibility ("may …") or advice, in the summary, every section, the notes, the ramp stop reasons and the legend ([spec section 1](report-assessment-spec.md#1-the-rule)). For example "3 runs at concurrency 32: 900 to 1150 requests/s served, more than 10% apart." no longer adds "so one run is not a reliable measure", and "No ramp was run." no longer explains what that means or how to turn it on. The review of a real Kubernetes run found an explanation of what 100% CPU means that was false for some pods in its band.
- **Kubernetes CPU readings are each counted once.** metrics-server can return an older reading after a newer one; the collector kept it again, because it skipped a reading only when it repeated the last one. It now keeps a reading only when it is newer than the last one kept for that pod. In a real ramp run four readings were counted twice: one step's CPU read 87.2% instead of 87.1%, and the main run 9 readings instead of 7.
- The capture records, for Kubernetes, whether a pod has a CPU limit on every container and which pods do not (by their scrubbed names).

## 0.10.0
The report's wording is rebuilt on one rule ([report wording spec](report-assessment-spec.md)): every sentence comes from a fixed band of one fact and is true for every run in that band. There are no sentences for combinations of figures, no conditional clauses and no guesses at causes. Every sentence the report can print is listed in the [wording catalogue](report-wording.md).
- **Capacity summary**: a banner when the results are inconclusive or not usable, then "What the node can do" (the ramp's peak or why it found none, the recommended concurrency, the safe ceiling or how throughput behaved past the peak, the CPU at the peak, one request at a time, the latency target) and "Your load" (the main run's result, its failures, its CPU, where its load sits against the ramp, and how many notes there are). There is no bottom line.
- **CPU** is said on one scale everywhere, as its range only: under 70%, 70% to under 90%, or 90% or more. It is not judged for pods without a CPU limit, which can pass 100%.
- **Measured values are not rounded toward a band.** A sentence about a band states its range ("70% to under 90% of its CPU", "more than 10% apart", "fell below 80% of the peak", "1% or less"), the same words for every run in the band; the measured CPU, failure share and spread are in the tables. CPU is shown to one decimal in every table and in the log, so 90.82% reads 90.8%, not 90% in the summary and 91% in the ramp table. Response times use one formatter in the summary and the tables.
- **Every text checked against every run that can print it** ([audit](../dev/wording-audit-0.10.0.md)), after a real run whose stop reason said the steps after the knee were "flat or lower" while one served 6.3% more. The five ramp stop reasons now state their edge ("two or more steps after one step (the throughput knee) each served less than 10% more than it") and guess nothing. Load generator limits are given as "more than 80% of its CPU, or event-loop lag above 20 ms" instead of "saturated". Several sentences no longer assume one node, one slow step, one repeat or one failure kind, and none points at a table the run does not show. Without a peak, the ramp table and chart no longer label a step "peak", "recommended" or "degraded". The main-run result and percentile tables print values as the summary does (275 requests/s, not 274.73). Collector errors are logged as `COLLECTOR ERRORS`.
- **One format per kind of number**, everywhere: the summary, every table, the charts, Test conditions and the log. Requests/s are whole, response times one decimal below 100 ms (whole from it, and whole for Apache Bench, which reports no finer), CPU one decimal, durations one decimal of a second, memory whole MiB. The latency target therefore reads "50.0 ms", durations "20.0 s", and the utilization table's CPU "99.5%".
- **Repeated main runs**: every main-run figure comes from the planning run, the one with the most failures and then the lowest throughput (it was the highest p99). Repeats more than 10% apart are called variable.
- **Notes** (called warnings until now) are listed once, in a Notes section, and the summary counts them ("1 note: see Notes."). None of them says something is wrong, and several are routine, so the section is not called Warnings.
- **Sections** hold the data and one fixed sentence each: the ramp's CPU source and stop reason, and what 100% CPU means. The failed requests of every ramp step and main run are in one table in the main run section.
- **Gone**: the bottom line, "CPU busy with one request", "erratic past the peak", "CPU high during a collapse" and its possible causes, "two groups" at concurrency 1, "the node was (not) the limit", the request-count guide for a too-short run and the port-exhaustion projection. A run whose results are not usable shows only the banner, the failed requests, the notes and the test conditions.
- **Log**: `BENCHMARK REPORT SUMMARY` gives the report's sentences as plain text, replacing `CAPACITY SUMMARY` and `BLACK-BOX INFERENCE`. `BENCHMARK VERDICT` is the assessment, schema 4: each fact's band and figures, replacing the findings. The capture keeps its format.

## 0.9.8
After a real SSH vegeta run with 0.9.7: three closed-loop runs at 32 concurrent, no ramp.
- A run without the ramp, repeated in closed loop: the summary's first line gives the lowest throughput of the runs and the highest p50, p95 and p99, as the repeats line does. It used the run shown in the details (most failures, then highest p99), which can be the fastest run: it said 341 requests/s from "the worst of 3 runs" while the runs gave 319 to 341.
- "The API node was saturated": at 90% CPU or more it now says that is all the CPU the node has, so at this load more requests only wait in line, instead of "close to out of CPU".

## 0.9.7
- When the line on CPU during a collapse is hedged (a later step or the main run did better), it also says not to size from results above the peak, and the separate "Throughput past the peak was not monotonic" line is left out: the same advice once, not twice.

## 0.9.6
After a real SSH vegeta run with 0.9.5 and 20 s ramp steps (test plan phase 9).
- "The node's CPU stayed high while throughput collapsed", when a later step or the main run did better: with ramp steps of 15 s or more it no longer calls the collapse a possible one-off stall or asks for longer steps. It says the step was too long for a passing stall, that the node handles that level badly, and to repeat the ramp or test levels around it (for example a thread, worker or connection pool size). Steps under 15 s keep the earlier wording.

## 0.9.5
Fixes from a real SSH vegeta run with 0.9.4 (test plan phase 9).
- The main-run CPU line and the bottom line give the same share of the peak: both use the main run's throughput as the summary quotes it (the slowest of repeated runs).
- Past the safe ceiling, the bottom line says to plan on the recommended level, with its p95, and to stay at or below the safe ceiling, instead of planning on the safe ceiling.
- "The node's CPU stayed high while throughput collapsed" is also hedged when a closed-loop main run at higher concurrency served at least 1.5 times the collapsed step's throughput: that step then caught a passing stall.

## 0.9.4
The capacity summary says what a main run past the safe ceiling means, after a real SSH vegeta run (test plan phase 9).
- A closed-loop main run above the safe ceiling gets a bottom line: what the node gave there against the peak, its p95 against the safe ceiling's, and to plan on the safe ceiling or fewer. Before, the summary had no bottom line, and the "above the safe ceiling" and "overloaded" notes only showed under the main run's tables.
- The main run's CPU line says when the node (or a pod without a CPU limit) used 90% or more of its CPU: that is all the CPU it has, so more requests only wait in line.
- "The node's CPU stayed high while throughput collapsed" no longer claims overload overhead from a single step when a later ramp step did better: it says the step may be a one-off stall and that longer ramp steps would tell.

## 0.9.3
A report whose requests failed stays readable and says what the node served, after a real SSH vegeta run (test plan phase 9).
- vegeta's connection errors are named without the connection's addresses (`read: connection reset by peer`), so the failures of thousands of connections count as one kind of error instead of one kind each. That run's report had 17,758 error rows and a summary line of 1.7 MB.
- With every generator, a result keeps the 10 most frequent kinds of error and counts the others together ("12 other kinds of error"), and a summary line names the 4 most frequent and counts the rest ("2 other kinds x169"). Long error names are cut between words.
- An open-loop main run shows what the node served: the main-run and per-run tables have a "Served/s" column (successful responses per second during the run) instead of "Requests/s", and the summary line for repeated runs gives the served rate. Above the node's capacity most answers are quick rejections, so the old figure (every answer, failed ones included) read high: 1238 requests/s in that run, while only 15,272 of its 60,000 requests succeeded. "How to read this report" no longer calls that figure the rate we sent.

## 0.9.2
The capacity summary separates what the ramp found from the main run, after a real Kubernetes run (test plan phase 9).
- The capacity summary is split into titled parts: what the ramp found about the node, the main run ("Your load"), and a bottom line. The main-run part now gives the node's measured CPU during the main run, so "the pod reaches its CPU limit" (said of the ramp's busiest steps) is no longer read as being about a main run that used far less CPU. The bottom line says whether the main run's load fits: for an open-loop rate below the peak, how much throughput is left and the rate to plan for; for a closed-loop run, its concurrency against the recommended one; or that there is no headroom when the main run itself used all the CPU it may. Verdict schema 3: new codes `MAIN_CPU` and `MAIN_HEADROOM`.

## 0.9.1
Fixes to the capacity summary's wording, found by real SSH and Kubernetes runs (test plan phase 9).
- Little CPU headroom: when the node already used 85% or more of its CPU at 1 concurrent request while throughput still at least doubled with more concurrency, the summary says the node's CPU does not follow the load (threads spinning while they wait, as OpenMP or MKL do) and to limit those threads, instead of saying that more capacity needs more CPU cores.
- One request on its own: when its response times fall into two groups (the mean below 90% of the median), the summary gives the mean and says so, instead of calling the median typical.

## 0.9.0
Fixes to what the report measures and says, found by the automated checks (simulated API node, and real generators and collectors).
- Kubernetes: each metrics-server reading is judged by its own window (often longer than 15 s), so a ramp step's or the main run's CPU no longer takes in load from before it.
- vegeta: throughput leaves out the wait for the last responses, as the Python generator's does, so the same server gives the same requests/s with both.
- SSH: a ramp step's CPU leaves out the reading begun in the step before.
- Apache Bench: a timed ramp step's mean time counts only the requests that were answered, so a slow server is no longer read as "connection delays".
- A ramp step whose requests take longer than the step is marked "requests longer than the step, not used" instead of showing 0 requests/s, and a peak needs at least two usable steps.
- The macro log, the summary and the utilization table use the same CPU readings of the main run, and never one that covers time before the run or a pause between repeats.
- The notes on too few CPU readings give the SSH interval (about a second), the right reason, and a run or step length the macro accepts.
- The capacity summary says when a Python or vegeta main run had failures.
- Failure shares are never printed as 0.0%; "11 concurrent requests" and "1 concurrent request"; vegeta error labels name the error, not the URL.
- The macro log has a `BENCHMARK CAPTURE` line: what the run measured and decided, as JSON, without the target, the API key, host names, addresses or pod names.
- The macro log's single-run summary is headed "RUN SUMMARY (the ramp gave no peak)" when the ramp ran but gave no peak, instead of "(no ramp)".

## 0.7.12 to 0.8.0
Condensed; the full entries are [archived](../dev/archive/changelog-0.7-0.8.md).
- **0.8.0**: the report's conclusions are decided in one place (`benchmark_verdict.py`) and logged as `BENCHMARK VERDICT`. "Results not usable" when requests fail. CPU judged by the busiest host or pod.
- **0.7.33 to 0.7.50**: the chosen test mode is required, and a failed collector stops the run. Kubernetes timing rules (ramp steps of at least 45 s, main run of at least 60 s). Readings from before the run and from pauses between repeats are left out. "Results inconclusive" for requests delayed while the node was not busy. Loop type selector for vegeta. "Trust all SSL certificates" replaces "Verify SSL certificate", so certificates are verified by default. Ramp steps with failed requests no longer define the peak.
- **0.7.12 to 0.7.32**: Test mode (black-box, SSH or Kubernetes) placed under the load generator. Apache Bench reports its own CPU, and is refused with Kubernetes. Stalled ramp steps. Python generator closed loop only. "Use an API key" checkbox. Documentation split into the README and `docs/`, which the bundle includes.
