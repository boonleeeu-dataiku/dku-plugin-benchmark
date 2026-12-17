# Review of a real run: 0.10.3 (main and tag v0.10.3 at 3f12f2d), black-box test mode, Python (asyncio) generator, ramp, 2 CPU cores entered

This run was made on 2026-12-17 between 07:54 and 07:56 UTC. It is the first real run of 0.10.3. There was no
collector, the generator was Python (asyncio), and the ramp was on: 5 s steps after a 2 s warm-up, at concurrency 1, 2,
4, 8 and 16. There was one main run at concurrency 32 with 20000 requests and keep-alive. "Infer utilization" was on,
with 2 CPU cores entered.

0.10.3 replaces "recommended concurrency" and "safe ceiling" with plain facts ([changelog](../docs/changelog.md)). The
previous black-box Python review is
[archive/review-0.10.2-blackbox-python-ramp-2.md](archive/review-0.10.2-blackbox-python-ramp-2.md).

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the endpoint's
address and the generator host. The scrubbed capture is
[`tests/captures/real-blackbox-python-ramp-0.10.3.json`](../tests/captures/real-blackbox-python-ramp-0.10.3.json). It
has no readings, and no address, URL or key.

**Result: no fault in this run.**

- Every fact is in its band, and every sentence this run prints is true and states information only.
- No judgment word is left in the visible text of the report or the log.

**Two latent findings** in the 0.10.3 sentences, which this run does not reach. In each, a sentence is false for part
of its band, because its figure is taken only from the ramp steps without failed requests:

- **Finding 1, new in 0.10.3:** "the last step before throughput fell below 80% of the peak".
- **Finding 2, carried over from 0.10.2:** "the lowest level that reached 90% of the peak".

Each is described, with a proposed fix, under [Findings](#findings). No plugin code was changed.

**Outcome: not fixed, because neither can happen in a real run.** Both need a ramp step with failed requests that has a later step after it. `adaptive_ramp` (`benchmark_collectors.py`) stops the ramp at the first step with any failed request, so such a step is always the last one: it cannot be the step before the degraded one, nor lie below a step without failures. The replays changed a middle step, which a real ramp cannot produce. The full suite
passes: 338 tests.

## The version and whether the files are new

**0.10.3.** The log has `SETTINGS RECEIVED (plugin 0.10.3)`, and the capture and Test conditions also say 0.10.3. The
files are dated 15:57 local time, after 6a88701 (15:28) and after the 0.10.3 commit (15:53). The capture differs from
the last one.

## The run

| Ramp c | Window (s) | Requests/s | Total | Mean | p50 | p95 | p99 | Gen CPU (one core) | Note column |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2.06–7.07 | 203.2 | 1017 | 4.92 | 4.34 | 8.06 | 12.89 | 4.85% | |
| 2 | 7.07–12.07 | 299.8 | 1501 | 6.66 | 5.61 | 13.24 | 17.21 | 7.08% | |
| 4 | 12.07–17.09 | 548.6 | 2747 | 7.29 | 6.56 | 12.54 | 20.65 | 10.93% | lowest at 90% of peak |
| 8 | 17.09–22.10 | 569.4 | 2855 | 14.03 | 11.09 | 33.35 | 53.53 | 11.90% | peak |
| 16 | 22.10–27.17 | 101.8 | 525 | 153.27 | 160.41 | 227.78 | 250.23 | 3.12% | degraded |

**Main run.** The window ran from 27.17 s to 95.18 s. 20000 requests, none failed, wall time 68.01 s, 294.13
requests/s:

- p50 79.8, p95 272, p99 330, p99.9 384 and max 442 ms;
- generator CPU 6.4% of one core, with a loop lag p99 of 1.1 ms.

As before, the requests/s is counted up to the start of the last request (`benchmark_loadgen.py:193–198, 234`).

## 1. Bands

I reran `mark_stalled_steps`, `find_knee`, `capacity()` and `assess()` (3f12f2d) on an `evidence()` rebuilt from the
capture:

- `collector='none'`, `has_collectors=False`, `generator='python'`, the planning run;
- the steps, 5 s each, no readings and no repeats;
- `cores` 2.

All 30 facts give the logged verdict's band and figures, and the notes are the same (none). `numbers` equals the
logged verdict, including `cpu_estimate`, apart from fields the capture leaves out. The rendered text summary equals
the log's line for line.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures. Without measured CPU, only the delay shapes count, and none is met: the highest p99 is 330 ms, and every mean is under p99. |
| `ramp` | `found`, peak c 8, 569.4 | 5 usable steps, none stalled, slow or `gen_bound`. |
| `recommended` | `found`, c 4, 548.6 | 90% of the peak is 512.5. c 4 is the lowest step at or above it: c 2 served 299.8. |
| `shape` | `degraded`, degraded c 16 | c 16 served 101.8, below 80% of the peak (455.5). 0.10.3 no longer carries `safe_c` here. |
| `cpu_at_peak` | `unknown` | No measured CPU. The estimate is not a measurement. |
| `idle` | `measured` | c 1: p50 4.34 ms, mean 4.92 ms. |
| `main_result` | `single` | One run. Repeats are vegeta-only. |
| `main_failures` | `none` | 0 of 20000 requests failed. |
| `main_cpu` | `unknown` | No readings. |
| `position` | `past_safe`, safe c 8 | c 32 is above `max_safe`, c 8: the last clean step before the first degraded one (`position_band`, `benchmark_verdict.py:355`). |
| `cpu_source` | `estimated` | No collector, and an estimate exists. |
| `ramp_stop` | `knee_confirmed`, stop c 16 | See check 5. |
| `cpu_scale` | `none` | No readings. |
| `notes_count` | `none` | No note applies. |
| `generator_*`, `new_connections` | `no` | Generator CPU at most 11.9% in the steps and 6.4% in the main run, lag 1.1 ms, and keep-alive requested. |

## 2. The 0.10.3 wording

**No judgment words.** I scanned the visible text of the report and the log for "recommended", "safe", "ceiling",
"optimal", "best", "ideal", "healthy", "good", "bad", "too high", "too low", "overload" and "sweet spot". The scan
covered the summary, the position sentence, the ramp table, the legend, Test conditions and the chart image. It found
none.

- The ramp table's Note column says "lowest at 90% of peak", "peak" and "degraded".
- The legend defines "Lowest at 90% of peak" and "Degraded", and no longer defines a safe ceiling.
- The throughput chart's only labels are "peak 569 req/s" and "degraded".
- The words remain only as internal identifiers, which no reader sees: the HTML attributes `data-fact="recommended"`
  and `data-band="past_safe"`, and the keys of the verdict JSON in the log (`recommended`, `safe_ceiling`, `safe_c`,
  `past_safe`). This is not a finding.

**The sentences this run prints.** Each is true here and states information only:

- "Concurrency 4 was the lowest level that reached 90% of the peak: 549 requests/s (…)." It is true: c 1 and c 2 served
  203.2 and 299.8, under 512.5, and no step had failed requests.
- "At concurrency 16, throughput fell below 80% of the peak." It is true for every run in the band: `degraded_at` is
  the first usable step past the peak under 80%.
- "Concurrency 32 is above concurrency 8, the last step before throughput fell below 80% of the peak." It is true
  here: c 8 is the step right before c 16, and it had no failed requests.
- The peak, idle, single, failures, `cpu_source` `estimated` and `knee_confirmed` sentences are as in the
  [last review](archive/review-0.10.2-blackbox-python-ramp-2.md).

**True for the whole band?** I replayed this capture with one step changed at a time. The 90% and 80% sentences are
false when a step with failed requests is skipped. See findings 1 and 2.

The hedge-word scan covered the report and the log, with the images, styles, JSON lines, attributes, URLs, addresses
and DSS's `DeprecationWarning` removed. It found no "so", "may", "might", "could", "should", "which can", "means",
"because", "likely", "probably" or advice verb.

## 3. The entered-cores row and the CPU estimate

- **Row.** Test conditions has "API node CPU cores (entered) | 2".
- **Estimate table.** "2 | 140.0% | 3.5 ms":
  - 100 × 569.4 × 0.0049158 s / 2 = 139.95%, printed as 140.0%;
  - 2 × 1000 / 569.4 = 3.512 ms, printed as 3.5 ms.
  - The verdict has 139.9528980278108 and 3.5124692658939236, from the entered cores and the ramp only, and not
    clamped.

## 4. Figures and formatters

The only number with two or more decimals is the "0.10" of "0.10.3".

- **rps:** whole (203 … 569, 294; chart "569 req/s").
- **ms:** one decimal below 100 ms (4.3, 53.5, 79.8, 3.5 ms) and whole from 100 ms (153, 160, 228, 250, 272, 330,
  442 ms).
- **CPU:** one decimal (140.0%, 6.4%).
- **Cores:** `%g` (2).
- **Seconds:** one decimal.
- **Counts:** whole.

## 5. The ramp stop and the knee

`find_knee` on the steps (203.2, 299.8, 548.6, 569.4, 101.8) gives (4, True).

- c 1 and c 2 are not the knee: 299.8 > 223.5, and 548.6 > 329.8.
- c 4 is the knee: c 8 (569.4) and c 16 (101.8) each served less than 1.1 × 548.6 = 603.5. With two later steps it is
  confirmed.
- The ramp stopped `knee_confirmed` at 16, below the maximum of 128.

The stop sentence names concurrency 16 and the knee rule, and it is true. The summary, Test conditions and both log
lines agree. The knee (c 4) is not the peak (c 8): the stop rule and the peak are separate facts, and no sentence
equates them.

## 6. Notes

No note applies, and the report has no Notes section. No plugin text says "warning".

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | The position sentence "{load} is above concurrency {safe_c}, the last step before throughput fell below 80% of the peak" is false when the step just before the first degraded step had failed requests. | Latent: a sentence false for part of its band. New in 0.10.3. Not reached by this run. | `benchmark_collectors.py:512–513` (`max_safe`); `benchmark_wording.py` `position.past_safe` |
| 2 | "Concurrency {rec_c} was the lowest level that reached 90% of the peak" is false when a lower step reached 90% but had failed requests. The same holds for the Note column's "lowest at 90% of peak", the legend entry, and the `below_rec`, `at_rec` and `past_rec` sentences. | Latent: a sentence false for part of its band. The same clause was in 0.10.2's "Recommended concurrency" sentence. Not reached by this run. | `benchmark_collectors.py:506` (`recommended`); `benchmark_wording.py` `recommended.found`, `position` |
| 3 | All 30 facts are in the right band. The replay equals the logged verdict, and its text summary equals the log's. | Not a fault | – |
| 4 | No judgment word is left in the visible report or log text, including the chart and the legend. | Not a fault | – |
| 5 | The entered-cores row and the estimate (140.0%, 3.5 ms) are right. | Not a fault | – |
| 6 | Every number goes through its unit's formatter. There are no notes, and none is shown. The stop is `knee_confirmed` at 16 with the knee at 4. | Not a fault | – |

### Finding 1: "the last step before throughput fell below 80% of the peak"

`max_safe` is the last step **without failed requests** before `degraded_at`:

```python
before = [s for s in clean if s["concurrency"] < degraded_at["concurrency"]]
```

The sentence names it as the last step before throughput fell. I replayed this capture with a step at c 16 added. It
served 500 requests/s (88% of the peak) with 1 failed request, and the old c 16 moved to c 32. The report then says:

- "At concurrency 32, throughput fell below 80% of the peak."
- "Concurrency 32 is above concurrency 8, the last step before throughput fell below 80% of the peak."

The last step before the fall is c 16, not c 8.

The rule "cut the false part" would leave "Concurrency 32 is above concurrency 8.", which no longer says what c 8 is.
The sentence is now a fact and no longer a judgment of which step is safe, so **the proposed fix is to the figure**:
take `before` from `usable` instead of `clean`. Then `max_safe` is the step the sentence describes. The chart's shaded
start also uses `max_safe`, and it moves with it.

### Finding 2: "the lowest level that reached 90% of the peak"

`recommended` is taken from `clean` steps only:

```python
recommended = next(s for s in clean if s["rps"] >= RECOMMEND_FRACTION * peak["rps"])
```

I replayed this capture with 1 failed request at c 4. c 4 still reached 548.6, which is 96% of the peak. The report
then says "Concurrency 8 was the lowest level that reached 90% of the peak", but c 4 reached it.

Leaving out failed steps made sense for advice, and 0.10.3 removed the advice. **Proposed fix:** take `recommended`
from `usable`, keeping 90% of the clean peak. The sentence, the Note column, the legend and the position sentences are
then true as worded, with no wording change.

The alternative is to keep the figure and cut the clause, but the clause is the sentence's whole content.

**Not proposed:** a qualifier such as "among the steps without failed requests". CLAUDE.md does not allow refining a
false sentence.

For either fix, a band-edge test in `tests/test_assess.py` would check that a step with failed requests is still
counted. That would be one step with failures below 90%, and one right before the degraded step.
