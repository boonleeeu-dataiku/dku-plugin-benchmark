[Docs index](README.md)

# Settings matrix

Which settings take effect under each combination. "Open" and "closed" mean open-loop (fixed arrival rate) and closed-loop (N workers). Black-box means Test mode = Black-box. Derived from `runnable.json`, `runnable.py`, `benchmark_loadgen.py` and the collector and report code.

Legend: ✅ used, ❌ ignored, ⚠️ partly or conditionally used, – not possible.

## 1. Used by every combination

`url`, `service`, `endpoint`, `endpoint_type`, `post_variables`, `keep_alive`, `latency_target_ms` and `latency_target_percentile`.

- `use_api_key` (default off) gates `api_key`, which is sent as `ab -A key:`, as a Basic auth header in Python, and as a header in vegeta.
- `keep_alive` is `-k` for ab, `force_close` for Python, and `-keepalive=false` for vegeta.
- The latency target gives the best tested concurrency under the target when the ramp is on, and a met/exceeded verdict for the main run when it is off.

## 2. Generator × loop type (main run)

| Setting | Python | ab | vegeta closed | vegeta open |
|---|---|---|---|---|
| Loop type | closed only (open loop not built yet) | closed only | ✅ (Loop type = Closed) | ✅ (Loop type = Open) |
| `num_requests` | ✅ exact N (Kubernetes: a minimum, at least 60 s) | ✅ `-n` | ❌ | ❌ |
| `concurrency` | ✅ workers | ✅ `-c` | ✅ workers | ❌ unused (field hidden) |
| `run_seconds` | ❌ | ❌ | ✅ | ✅ |
| `target_rate` | ❌ | ❌ | ❌ (hidden) | ✅ |
| `repeat_runs` | ❌ (forced 1) | ❌ | ✅ | ✅ |
| `request_timeout` | ✅ | ❌ (ab default) | ✅ | ✅ |
| `trust_all_ssl` | ✅ | ❌ ab never verifies (checkbox hidden) | ✅ `-insecure` | ✅ |
| `vegeta_path` | ❌ | ❌ | ✅ | ✅ |
| Latency measured from | request start | request start | actual send time | actual send time |
| Generator CPU / saturation check | ✅ one core + event-loop lag | ✅ one core (not on Windows) | ✅ all cores (not on Windows) | ✅ |
| Percentiles | exact, all requests | ab's table, whole ms | exact | exact |

- The Loop type selector appears for vegeta only. Python open loop is not built yet (the selector will extend to Python later), and ab is closed loop only.
- The ramp is always closed loop. In an open-loop run the ramp still runs closed loop, and the main-run note is a rate note instead of a concurrency note.

## 3. Ramp on vs off (all generators)

| Setting | Ramp on | Ramp off |
|---|---|---|
| `ramp_max_concurrency` | ✅ safety cap; the warm-up concurrency is `min(2, cap)` | ❌ |
| `ramp_step_seconds` | ✅ same for all generators (empty: 5 s; Kubernetes: 60 s, minimum 45 s) | ❌ |
| `cpu_cores` | ✅ fallback if no test mode reports cores | ❌ (shown in the conditions only) |
| `num_requests` / `concurrency` / `run_seconds` | ✅ size the main run, which follows the ramp (ramp steps are timed, at 1, 2, 4, …, and ignore them) | ✅ size the only run |
| Output | peak throughput, knee, recommended concurrency, utilization estimate | one "Single run, not a capacity test" summary |
| Node CPU | per ramp step plus main run | main run only |

## 4. Test mode (independent of generator)

| | Black-box | SSH | Kubernetes |
|---|---|---|---|
| Fields used | none | `ssh_hosts`, `ssh_port`, `ssh_user`, `ssh_auth`, key path, pasted key, passphrase or password | `k8s_namespace`, `k8s_selector`, `k8s_kubeconfig`, `k8s_context` |
| `cpu_cores` | ✅ the only source of cores | ❌ field hidden; `nproc` from the node wins | ⚠️ fallback only if the pods have no CPU limit or request |
| CPU% source | **estimated** from timings (utilization law) | **measured**, whole host `/proc/stat` | **measured**, pod CPU relative to its limit |
| Sampling interval | – | 1 s | polled every 5 s, one sample kept per metrics-server refresh (typically every 15 s or more) |
| Memory chart | ❌ | ✅ | ✅ (against the pod limit) |
| CPU-per-request table (ramp on) | ✅ estimated, "if saturated" | ✅ measured | ❌ not shown |
| "Estimated CPU" text | ✅ | omitted (measured replaces it) | omitted |
| Per-step CPU (ramp on) | ❌ | ✅ | ✅ marked "lagging" if no reading lies wholly inside the step |
| Saturation warning (CPU ≥ 90%, ramp off) | ❌ | ✅ | ✅ |

Apache Bench with Kubernetes is not a supported combination: the form warns and the run is rejected before it starts.

## Known limitations

1. **Kubernetes sampling is coarse.** metrics-server refreshes about every 15 s (the collector keeps one sample per refresh and ignores repeated readings), so short ramp steps get no usable CPU figure. Kubernetes mode therefore needs longer runs ([timing rules](test-modes.md#kubernetes-timing-rules)).
2. **Kubernetes cores are computed but not used for per-request CPU.** Only SSH passes `cores` into that part of the report.
