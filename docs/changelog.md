[Docs index](README.md)

# Changelog

## 0.10.1
After a real Kubernetes vegeta run with 0.10.0, whose review found this in the code (the run itself did not hit it).
- **Kubernetes CPU is judged per pod.** A pod is judged only when every one of its containers sets a CPU limit. Until now one CPU limit in any container of any pod was enough, so a pod whose CPU was not capped (a sidecar without a limit, or a second pod without one) could get a CPU range sentence measured against its request, which it can pass. The summary's two CPU sentences now come from the other pods only and say so ("the pod with a CPU limit on every container"), and a new note says when pods were left out. When no pod has a CPU limit on every container, CPU is not judged, as before.
- **Every sentence states information only**: no explanation, consequence ("so …"), possibility ("may …") or advice, in the summary, every section, the notes, the ramp stop reasons and the legend ([spec section 13](report-assessment-spec.md#13-0101-information-only)). For example "3 runs at concurrency 32: 900 to 1150 requests/s served, more than 10% apart." no longer adds "so one run is not a reliable measure", and "No ramp was run." no longer explains what that means or how to turn it on. The review of a real Kubernetes run found an explanation of what 100% CPU means that was false for some pods in its band.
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
- **Gone**: the bottom line, "CPU busy with one request", "erratic past the peak", "CPU high during a collapse" and its possible causes, "two groups" at concurrency 1, "the node was (not) the limit", the request-count guide for a too-short run and the port-exhaustion projection. A run whose results are not usable shows only the banner, the failed requests, the warnings and the test conditions.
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

## 0.8.0
Fixes to what the report concludes, found by new automated checks against a simulated API node. Other wording is unchanged.
- Every request failing no longer gives a peak and a recommendation. When no ramp step has at least 99% of its requests succeed, or a single closed-loop run has more than 1% failures, a "Results not usable" box replaces the Capacity summary. It lists the failures and their error kinds per ramp step and for the main run, and the figures below are marked reference only.
- Several hosts or pods: saturation is judged by the busiest one instead of their average (one at 100% and one at 4% no longer reads as 52% with no warning). A single run on several nodes also shows the busiest node's CPU in the summary.
- "The node was overloaded" now needs the node's measured CPU at 90% or more, or failed requests. It is no longer said with no CPU reading, or at 40% CPU after a collapse.
- Kubernetes with several pods: "100% = N cores" gives one pod's limit, which is what each pod's CPU % is relative to, not the sum over all pods.
- A server slower than a ramp step: the summary says the ramp gave no peak because requests took longer than a step, and to lengthen the step. It no longer says to tick "Run a concurrency ramp" when it ran, or shows "about 0 requests/s" (throughput below 1 request/s now shows as, for example, 0.4).
- SSH main runs of a few seconds: the reading that began before the run is always left out, so a busy node is no longer shown as less busy (99% as 90%) or the run blamed on connection delays.
- The summary no longer says both "the pod is at its CPU limit" and "the node was not the limit".
- A saturated load generator with a failed request in the same ramp step gives "limited by the load generator", not a peak and recommendation.
- An open-loop run, or one repeat, in which every request failed says so first, instead of "about 0 requests/s ... (mean n/a)".
- Short, fast SSH runs without connection reuse now get the possible port exhaustion warning.
- Internal: the report's conclusions are decided in one place (`python-lib/benchmark_verdict.py`) and then worded from a message catalogue. Each claim in the HTML report carries a `data-finding` attribute, and the macro log has one `BENCHMARK VERDICT` line with the verdict as JSON.

## 0.7.50
- SSH and Kubernetes: node CPU and memory figures for the main run and the ramp steps no longer count the time the load generator spends processing its results after the load ends. The node is idle then, which understated the average after large runs (for example 63% instead of about 65% at 2000 requests/s).
- Without the ramp, the summary gives the measured node CPU (one host or pod; at 90% or more it keeps the saturation warning instead).

## 0.7.49
- Kubernetes: the note about ramp steps with few CPU readings no longer suggests a 60 s step when the steps already last that long. It suggests 90 s, and only for shorter steps.
- The pod CPU limit warning no longer ends "even though the average CPU looks moderate": it appears only when the average is 90% or more.
- Response time charts (log scale) label millisecond values on the axis instead of powers of ten only.

## 0.7.48
- Kubernetes: the note about start-of-run readings left out of the main run says they cover the end of the ramp when the ramp ran, not idle time.

## 0.7.47
- Kubernetes with "Repeat main run": the main run's CPU and memory figures leave out readings that cover the pauses between repeats (up to 20 s after each), which understated the average (for example 92% instead of about 99%). They are kept only if fewer than two readings would remain.

## 0.7.46
- Kubernetes notes under the ramp and main run tables no longer warn about readings that include earlier load or idle time when none were used.

## 0.7.45
- Documentation reviewed against the current behaviour; stale statements removed (for example that collector failures only warn, and that a 30 s Kubernetes run is enough).
- Kubernetes test mode: each ramp step must be at least 45 s and a vegeta Run length at least 60 s; shorter values are refused before any traffic is sent. Both fields are now empty by default, which means 60 s in Kubernetes mode (ramp step 5 s and Run length 30 s elsewhere, as before).
- Kubernetes test mode with the Python generator: Requests is a minimum, and the main run keeps sending until 60 s have passed. The report's main run heading gives the number actually sent.
- Shorter Kubernetes notes and field descriptions on the form, updated to the new rules.
- Saved settings that hold a ramp step of 5 s or a Run length of 30 s are refused in Kubernetes mode: clear the field.

## 0.7.44
- Kubernetes: a ramp step's CPU now uses readings whose 15 s window lies inside the step. A step with none is marked "lagging" in the ramp table, and a low lagging figure no longer leads to "The node was not the limit", to a step being marked stalled, or to it counting as idle in the "Results not conclusive" check. With the default 5 s steps the summary says there is no reliable CPU figure and to use 60 s steps.

## 0.7.43
- CPU and memory chart: each reading is marked with a dot when there are 30 or fewer per pod or host.
- Kubernetes: when readings covering time before the main run are kept (too few would remain without them), the note under the utilization table says how many, and that the average is affected.

## 0.7.42
- SSH test mode: the main run's node CPU and memory figures leave out the first second of the run. That reading mostly covers the time before it, so after a ramp the peak CPU could show the last ramp step (for example 87% on a run that stayed under 20%). It is kept when the run is too short to spare it.

## 0.7.41
- Repeated open-loop summary: failure rates that round to the same value are shown once ("1.1%", not "1.1% to 1.1%").
- SSH test mode with "Repeat main run": the main run's node CPU and memory figures no longer include the idle 5 s pauses between repeats, which understated the average CPU (for example 90% instead of about 100%). The time-series chart still shows the whole test. Kubernetes readings are unchanged, because each one averages a window longer than a pause.

## 0.7.40
- The CPU/memory time-series block no longer says "main run and ramp" in its heading when the ramp is off; the chart description (alt text) follows the same rule.

## 0.7.39
- Report layout: the details are now in three labelled blocks that do not mix. "Concurrency ramp" holds the ramp chart, table and notes; "Main run" holds the result table, latency percentiles, response-time chart and the API node use during that run; "API node CPU and memory over the whole test (main run and ramp)" holds the time-series chart. Every table and chart title says whether it is the main run or the ramp. The ramp block comes first because the Capacity summary comes from it.

## 0.7.38
- Results-not-conclusive box: the node CPU figure is shown only when the main run itself is affected; the box now also lists ramp steps where the API node's request queue was full (HTTP 503 "Request queue is full") as a real service-side limit, with a note that the level reached may be affected by the delays.
- The ramp footer no longer mentions "stalled" steps when the verdict hides the stalled labels.
- CPU throttling warning (Kubernetes): it now considers every tested level where the pod used 90% or more of its CPU limit and names them, not only the recommended or peak level.
- "Requests needed for a 60 s run" table (shown when the main run was too short for CPU readings): with a ramp, each concurrency uses the best throughput the ramp measured at or below it (and the main run's own rate at its concurrency) instead of an estimate from the loaded run's p50, which understated the low levels several times.

## 0.7.37
- New whole-run verdict "Results not conclusive". When a share of the requests lost seconds before being served while the node was not busy (a p99 of a second or more against a median of milliseconds, or a mean well above the p99; measured node CPU below 70%), in the main run or in two or more ramp steps, the red box replaces the Capacity summary and says to run the test again (ideally with Reuse connections, or from a host closer to the node). It does not diagnose the cause.
- In that case no peak, recommended concurrency, safe ceiling, utilization estimate, peak-comparison note or latency-target verdict is given. The tables and charts stay, greyed and marked "Reference only", with affected ramp steps marked "delayed requests". Node CPU and memory readings stay valid.
- On a Linux load generator host the box also shows the TCP segments the host retransmitted during the run.

## 0.7.36
- Ramp: stalled steps (throughput collapsed while the node CPU was low, measured with SSH or Kubernetes) no longer count towards confirming the knee, so the ramp keeps going past them instead of stopping after a few steps. If the knee still rests on stalled steps, the report says no knee was confirmed.
- Ramp table: when steps stalled, no step is labelled "peak, recommended" (the summary gives none); the best usable step is labelled "highest usable step".
- Fixed-request runs: throughput is the requests that finished before the last request started divided by that time, so one slow straggler no longer stretches the wall time and understates the rate (timed runs were fixed in 0.7.34).
- Summary wording: "run it again with Reuse connections" (it said to use the Python generator even on a Python run); "1 concurrent request".

## 0.7.35
- Form: new Loop type selector (Closed loop or Open loop) right below Test mode, shown for vegeta. Open loop no longer means "Target rate above 0": Target rate and its field appear only for Open loop, Concurrency only for Closed loop. Saved configs without Loop type keep working (Target rate above 0 is read as open loop). An open-loop run with no Target rate is rejected.

## 0.7.34
- A ramp step with failed requests no longer defines the peak or the recommended concurrency (unless every step failed). If the highest throughput had failures, the summary says so, and the step is labelled "failed requests" in the ramp table.
- Flattening is reported even when the ramp stopped because of failed requests (before, "No slowdown was seen ... the real limit may be higher" appeared next to flat throughput). The line "going higher only adds waiting" now appears only when throughput actually flattened or fell; when the peak is the last level tested it says higher levels were not tried.
- With measured node CPU: at 95% or more the summary says the node is at its CPU limit instead of "the real limit may be higher"; below 70% at the peak it says "The node was not the limit" (the peak reflects connection setup, a load balancer, the network, the load generator or a service queue) and, for Kubernetes without Reuse connections, suggests re-running with it.
- Kubernetes: when the pod has a CPU limit and its CPU reaches 90% of it, the summary warns about CPU throttling (the container is paused for the rest of each 100 ms period once its quota is used, adding delays of up to about 100 ms) and says how to confirm it (`nr_throttled` and `throttled_usec` in `/sys/fs/cgroup/cpu.stat`).
- Failed ramp steps now say why: error counts per step and the first error response body. An API node reply "Request queue is full" (HTTP 503) is explained as the service's queue limit.
- Python generator, timed steps: throughput is now the requests that finished inside the step divided by the step length. Before, the wall time included waiting for the slowest requests, which understated the rate at higher concurrency by about 10-15% when a few requests took seconds. Fixed-request runs are unchanged.
- Shorter macro description in the macro list.
- SSL checkbox reversed: "Verify SSL certificate" (off by default, so nothing was checked) is now "Trust all SSL certificates", unticked by default, so the certificate is verified unless you tick it. Behaviour change: an endpoint with a self-signed or internal-CA certificate now fails with a certificate error (and a tip) until you tick it. Settings saved with the old checkbox keep their old behaviour. The test conditions and the log say "Trust all SSL certificates is ticked" when verification is off.

## 0.7.33
- The test mode you choose is now required, not best effort. If SSH or Kubernetes was selected and its collector cannot start (for example the Kubernetes API host does not resolve, a bad SSH key or host, no pod matches the selector, metrics-server is missing or not permitted), the run stops before any load is sent, with the reason, instead of running as black-box with a warning at the bottom of the report. With several SSH hosts, every host must connect.
- A collector that stops delivering readings during the run (3 readings in a row fail) also stops the run, and no report is produced. A single failed reading is tolerated and only shown as a warning. The Python generator stops sending as soon as the collector fails; Apache Bench and vegeta stop at the end of the current step or run, because they run as separate processes.
- Kubernetes: the collector now checks that the metrics API answers when the run starts.

## 0.7.32
- SSH test mode with no SSH host set is now rejected before the run starts ("Test mode is SSH but no SSH host is set"). Before, the run went ahead as a black-box run with no node CPU readings while the report still said SSH.

## 0.7.31
- The warning and error for Apache Bench with Kubernetes now give one reason: ab stops a timed ramp step after 50,000 requests, so fast steps end early and get too few metrics-server CPU readings. The statements about connection reuse and stalled ramps were removed (the cause of the zero keep-alive count was not established).

## 0.7.30
- The new-connection port warning is now conditional. It says the generator host may run out of ephemeral ports only if the generator closes connections first, shows how to check (`ss -s`, `timewait` count), and no longer withholds the Requests table. In testing against a non-Kubernetes endpoint, 5,000 requests with a new connection each left `timewait` at 266, so the server closed first and no ports were held.
- Without node CPU readings (black-box), the report no longer says the node is overloaded: the main-run note and the Degraded definition say the cause (CPU overload, or a connection or queue limit) cannot be told. With SSH or Kubernetes readings the overload wording stays.
- The safe-ceiling line now says "Keep real traffic at or below N concurrent requests", and the recommended-concurrency line says throughput fell at higher concurrency instead of "makes things worse".

## 0.7.29
- Apache Bench is not supported with Kubernetes test mode: the form shows a warning when both are selected and the run is rejected before it starts, saying to use the Python generator (with Reuse connections) or vegeta. Apache Bench still works with Black-box and SSH.
- Removed the Apache Bench ramp note about steps ending at 50,000 requests (it only mattered for the metrics-server CPU readings in Kubernetes mode).

## 0.7.28
- Stalled ramp steps: when a step's throughput collapses (below 80% of the best earlier step) while the measured node CPU is under 30%, the node was not busy, so the step says nothing about node capacity. It is marked "stalled (node not busy)" in the ramp table (amber), left out of the peak, recommended concurrency, safe ceiling and the black-box inference, and the Capacity summary gives no peak, recommendation or safe ceiling: it says the steps stalled (not node overload), shows the highest usable step as "not the node's peak", and advises repeating the ramp. Needs a collector (SSH or Kubernetes) to know the CPU.
- The ramp-stop line says when stalled steps counted towards a "knee", which is then not a real knee.
- If the main run reaches more than 10% above the ramp's peak at a higher concurrency, the report warns that the ramp did not find the node's peak, instead of calling the main run an overloaded node.

## 0.7.27
- Fix: a ramp with Apache Bench failed with "NameError: name 'generator' is not defined" while building the report (introduced in 0.7.26 with the ab step-cap note). The report-building code now has a test that runs every generator and ramp combination.

## 0.7.26
- Apache Bench keep-alive wording: Test conditions now say only what ab reported (0 keep-alive requests, so every request used a new connection), without saying which side closed the connections.
- The port-exhaustion warning in the run-length note now applies only to the Python generator without keep-alive, where the collapse was measured. It no longer appears for Apache Bench: a 170,000-request ab run with no connection reuse ran at a steady rate (the server closes first with HTTP/1.0, so the ports are freed on the generator host). Vegeta is untested, so it is left out.
- An Apache Bench ramp now says which steps ended early: ab stops a timed run after 50,000 requests, so fast steps are shorter than the Ramp step duration set and get fewer CPU readings.
- Kubernetes CPU average: readings from the first 15 s of the main run are left out of the average, peak and the "node was saturated" check when at least 2 readings remain, because they average a window that began before the load. The same load no longer gets a lower average (and no "saturated" line) just because a reading landed early. The note under the table says how many were left out.

## 0.7.25
- New-connection runs: when connections are not reused (keep-alive off, or Apache Bench's keep-alive did not work) and the recommended 60 s run would open more than about 25,000 connections, the run-length note no longer recommends a Requests figure. It warns that the generator host will run out of ephemeral ports (TIME_WAIT) and throughput will collapse, and points to the Python generator with Reuse connections on. The Apache Bench keep-alive warning says "all" instead of "most" when no connection was reused.
- Untested against a real cluster so far, apart from the report text.

## 0.7.24
- The ramp table has a "CPU readings" column (how many collector readings fell inside each step) when the node CPU is measured.
- A Kubernetes ramp now notes that a step's CPU lags the load (each metrics-server reading averages the previous ~15 s, so the first reading in a step includes the step before) and names steps with fewer than 3 readings as approximate.
- Apache Bench with keep-alive: the report now checks ab's own "Keep-Alive requests" count. If ab reused few or no connections (it sends HTTP/1.0, which a server can only keep open when the response has a Content-Length), Test conditions say what actually happened instead of "reused (keep-alive)", and a warning explains it and points to the Python generator.
- A single collector reading inside the main run is no longer shown as utilization (it averages a window longer than a short run and mostly reflects idle time). Fewer than 2 readings now gives the run-length note with the Requests table (worded for one reading or none), and no CPU figure in the summary.
- Untested against a real cluster so far, apart from the report text.

## 0.7.23
- Test conditions show "Pod resources (detected)" for Kubernetes (CPU and memory limit, or the request when there is no limit). "API node CPU cores (entered)" is only shown when a number was entered, so it no longer prints 0 in black-box and Kubernetes runs.
- The Kubernetes utilization notes now state the CPU basis (for example 100% = 2 cores) and that a reading near the start of the run includes idle time.
- Kubernetes runs keep collecting for 20 s after the load (was 3 s), because metrics-server publishes readings up to about 15 s late and the last window of the run was being missed. A Kubernetes run therefore takes about 17 s longer.
- When Test mode is Kubernetes, the form shows how long to run: at least 60 s for the main run (with example Requests at several requests/s, and vegeta's Run length), and a Ramp step duration of at least 30 s (60 s for 3-4 readings per step). The Ramp step duration description says the same.
- A Kubernetes ramp now says under the ramp table which steps had no CPU reading and why, with the step duration to use.
- Untested against a real cluster so far, apart from the report text.

## 0.7.22
- The empty utilization chart is no longer drawn when no reading falls inside the run (unless a ramp ran); its caption only describes what applies (ramp bands only with a ramp, the Kubernetes or SSH explanation for the mode used).
- The Requests-per-concurrency recommendation is more accurate: below the tested concurrency it uses the typical (p50) response time, and above it caps at what a single-core load generator can send (marked "load generator limit"). It is labelled a rough guide.

## 0.7.21
- When no CPU/memory reading falls inside the main run (typical for Kubernetes, where metrics-server refreshes about every 15 s, and for runs shorter than the sampling interval), the utilization table is no longer shown: those figures would be idle readings from before or after the load. The report says so and recommends a run of at least 60 s (Kubernetes) or 30 s (SSH), with an estimate of the Requests needed at several concurrency levels (or Run length for vegeta).
- Untested against a real cluster so far, apart from the report text.

## 0.7.20
- Test conditions now state the Test mode (black-box, SSH or Kubernetes).
- The API node utilization table has units in its column headers and calls the first column "Pod" (Kubernetes) or "Host" (SSH) instead of "node".
- The utilization table now says when a row rests on fewer than 3 samples, and, for Kubernetes, when the pods have no CPU limit or request (CPU is then cores used x 100).
- Report guide wording: "p95 = 95 of every 100 requests".
- Untested against a real cluster so far, apart from the report text.

## 0.7.19
- API key is now behind a "Use an API key" checkbox (off by default); the key box appears when ticked. Saved configs that already had a key keep using it.
- Verify SSL certificate is now off by default (tick to verify), with a shorter description. The "verification is off" log line is informational and no longer shown for Apache Bench.

## 0.7.18
- Plugin metadata: author is now boonleeeu-dataiku and the plugin URL points to the GitHub repository.

## 0.7.17
- A failed Apache Bench run now reports ab's exit status and what it printed (for example a refused or reset connection), instead of a bare exit status.
- Concurrency is hidden in a vegeta open-loop run, where it is not used.

## 0.7.16
- The `docs/` folder is now included in the plugin zip, so the README's links to it work in the installed plugin.

## 0.7.15
- Documentation: changelog added, report guide mentions load generator CPU in the test conditions.

## 0.7.14
- The Python generator is closed loop only. Its open-loop code, and the latency fields and report text that only served it, are removed. Open loop remains vegeta only.

## 0.7.13
- Apache Bench now reports its own CPU use (against one core): ramp table column, test-conditions row, generator-bound warning and early ramp stop.
- SSH reads the node's core count once instead of on every poll.
- Kubernetes keeps one sample per metrics-server refresh and times it by the metrics timestamp, so repeated readings no longer skew averages.
- Error labels are escaped in the report. Figures are built in memory. Dead code and unused macro fields removed. Report percentages follow the constants that drive the logic.

## 0.7.12
- Test mode (black-box, SSH or Kubernetes) moved directly under Load generator and always visible, with its connection fields.
- CPU cores of the API node moved out of the advanced settings.
- Verify SSL certificate shown only for https with Python or vegeta.
- Documentation split into a short README plus the `docs/` folder.
