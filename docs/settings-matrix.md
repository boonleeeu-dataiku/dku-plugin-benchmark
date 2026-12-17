[Docs index](README.md)

# Settings matrix

Which settings take effect under each combination, by their names in `runnable.json`. Labels and defaults are in the [parameter reference](parameters.md). Open loop is a fixed arrival rate; closed loop is N workers.

Legend: ✅ used, ❌ not used, ⚠️ partly used, – not possible.

## 1. Used by every combination

`url`, `service`, `endpoint`, `endpoint_type`, `post_variables`, `keep_alive`, `latency_target_ms` and `latency_target_percentile`.

- `use_api_key` shows `api_key`, sent as Basic auth: `ab -A key:`, a header in Python and in vegeta.
- `keep_alive` off is `force_close` for Python and `-keepalive=false` for vegeta; on is `-k` for ab.
- The latency target is judged per ramp level with the ramp, and for the main run without it.

## 2. Generator × loop type (main run)

| Setting | Python | ab | vegeta closed | vegeta open |
|---|---|---|---|---|
| Loop type | closed only | closed only | ✅ (Loop type = Closed) | ✅ (Loop type = Open) |
| `num_requests` | ✅ exact N (Kubernetes: a minimum, at least 60 s) | ✅ `-n` | ❌ | ❌ |
| `concurrency` | ✅ workers | ✅ `-c` | ✅ workers | ❌ unused (field hidden) |
| `run_seconds` | ❌ | ❌ | ✅ | ✅ |
| `target_rate` | ❌ | ❌ | ❌ (hidden) | ✅ |
| `repeat_runs` | ❌ (forced 1) | ❌ | ✅ | ✅ |
| `request_timeout` | ✅ | ❌ (ab default) | ✅ | ✅ |
| `trust_all_ssl` | ✅ | ❌ ab never verifies (checkbox hidden) | ✅ `-insecure` | ✅ |
| `vegeta_path` | ❌ | ❌ | ✅ | ✅ |
| Latency measured from | request start | request start | actual send time | actual send time |
| Generator CPU (80% limit) | ✅ one core + event-loop lag | ✅ one core (not on Windows) | ✅ all cores (not on Windows) | ✅ |
| Percentiles | exact, all requests | ab's table, whole ms | exact | exact |

- Loop type appears for vegeta only. The ramp is always closed loop, also before an open-loop main run, whose position in the summary is then given as a rate against the peak.

## 3. Ramp on vs off (all generators)

| Setting | Ramp on | Ramp off |
|---|---|---|
| `ramp_max_concurrency` | ✅ safety cap; the warm-up concurrency is `min(2, cap)` | ❌ |
| `ramp_step_seconds` | ✅ same for all generators (empty: 5 s; Kubernetes: 60 s, minimum 45 s) | ❌ |
| `cpu_cores` | ✅ black-box only (see section 4) | ❌ hidden |
| `num_requests` / `concurrency` / `run_seconds` | ✅ size the main run, which follows the ramp (ramp steps are timed, at 1, 2, 4, …, and ignore them) | ✅ size the only run |
| Summary | peak, lowest concurrency reaching 90% of it, shape past the peak, CPU at the peak | "No ramp was run." and the main run |
| Node CPU | per ramp step plus main run | main run only |

## 4. Test mode (independent of generator)

| | Black-box | SSH | Kubernetes |
|---|---|---|---|
| Fields used | none | `ssh_hosts`, `ssh_port`, `ssh_user`, `ssh_auth`, key path, pasted key, passphrase or password | `k8s_namespace`, `k8s_selector`, `k8s_kubeconfig`, `k8s_context` |
| `cpu_cores` | ✅ gives the CPU estimate | ❌ hidden; the node's core count is read | ❌ hidden; CPU is measured against the pods' limits |
| CPU source | **estimated** from throughput (cores entered), else none | **measured**, whole host `/proc/stat` | **measured**, pod CPU against its limit (or request) |
| Sampling interval | – | 1 s | polled every 5 s, one sample kept per metrics-server refresh (typically every 15 s or more) |
| Memory chart | ❌ | ✅ | ✅ (against the pod limit) |
| Ramp CPU table (ramp on) | "Indicative CPU estimate", with the cores entered | "Measured CPU per request", one SSH host only | ❌ |
| Per-step CPU (ramp on) | ❌ | ✅ | ✅ |
| CPU in the summary | ❌ | ✅ | ✅ pods with a CPU limit on every container only |

Apache Bench with Kubernetes is not a supported combination: the form warns and the run is rejected before it starts.

A ramp step whose CPU readings do not lie wholly inside it is marked "lagging" and gets no CPU range, with SSH or Kubernetes. Kubernetes steps need to be long for that reason ([timing rules](test-modes.md#kubernetes-timing-rules)).
