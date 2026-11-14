[Docs index](README.md)

# Test modes: black-box, SSH and Kubernetes

Test mode is chosen right after the load generator. All modes are agentless: nothing is installed or left on the API node. Assumes no other workload on the node.

| Test mode | Setting | What it gives | Needs |
|---|---|---|---|
| Black-box inference | Test mode: Black-box, with "Run a concurrency ramp" (default on) | Throughput knee and an estimated CPU % (utilization law, U = X x S / cores). Approximate; no memory. | Nothing; optionally the node's core count |
| SSH | Test mode: SSH | Whole-host CPU % and memory used, sampled every second from `/proc/stat` and `/proc/meminfo`, for one or more hosts | SSH access from the DSS host, by private key (file path or pasted, optional passphrase) or password |
| Kubernetes | Test mode: Kubernetes | Pod CPU (relative to the pod limit/request) and memory from metrics-server, one sample per metrics-server refresh (polled every 5 s, repeated readings dropped) | A kubeconfig (or in-cluster access) and metrics-server. Its resolution is coarse, so use runs longer than ~30 s |

SSH host keys are accepted automatically. Collector failures never fail the benchmark; they appear as warnings in the report.

## Setup per option

### Black-box inference (no setup)
1. Leave "Run a concurrency ramp" ticked.
2. After a discarded 2-second warm-up, the ramp runs concurrency 1, 2, 4, 8, ... for "Ramp step duration" seconds each (default 5, the same for every load generator). It keeps doubling until the throughput knee is confirmed, so you do not have to guess a concurrency level. "Ramp: maximum concurrency" (default 128) is only a safety cap. The ramp also stops early if a step has failed requests or the load generator saturates, and the report says why it stopped.
3. Read the result:
   - **Throughput knee.** The concurrency after which throughput stops scaling. It is "confirmed" when at least two later steps stay within 10%; otherwise it is "tentative" (this happens only when the ramp hit the maximum concurrency; raise "Ramp: maximum concurrency").
   - **CPU estimate.** U = X x S / cores, not capped at 100%. A value above 100% means the service time S includes non-CPU time (network, connection setup) or the node has more cores than entered, so treat it as an upper bound. The report also gives the CPU time per request implied if the node is saturated at the plateau (cores / max throughput).
   - **Generator CPU.** All three generators report their own CPU use per step (for Apache Bench and vegeta it is the CPU of the child process, so it is not available on Windows). A step is flagged generator-bound when that use exceeds 80% of the generator's CPU budget (one core for Python and Apache Bench, all cores for vegeta) or, for Python, when the event loop wakes more than 20 ms late (p99). The ramp then stops and the report says the result is limited by the load generator, not the node. Small lags of a few ms are ordinary OS jitter and are not flagged.
4. Enter "CPU cores of the API node" to get a CPU % estimate (optional). Without it you still get the throughput curve and saturation point.

### SSH
1. Pick a user on the API node that can read `/proc` (any normal user; no root or sudo needed) and make sure the DSS host can reach the node on the SSH port.
2. For key login, create a key pair if you don't have one: `ssh-keygen -t ed25519 -f ~/.ssh/benchmark_key`. Append the `.pub` file to `~/.ssh/authorized_keys` of that user on each API node (`ssh-copy-id -i ~/.ssh/benchmark_key.pub user@node`).
3. Confirm it works from the DSS host, as the OS user that runs DSS: `ssh -i ~/.ssh/benchmark_key user@node 'head -n1 /proc/stat'`.
4. In the macro: set "Test mode" to SSH, enter the host(s) (comma-separated for several API nodes), port and user.
5. Choose "Private key" and give either the key file path (readable by the DSS OS user) or paste the key text. Fill the passphrase only if the key is encrypted. Or choose "Password" and enter it.
6. Make sure the code env includes `paramiko` (it is in `requirements.txt`; update the code env after installing or upgrading the plugin).

### If the SSH or Kubernetes connection fails

The mode you choose is required. If the collector cannot start (unresolvable Kubernetes API host, wrong SSH key or host, no pod matching the selector, metrics-server missing) the run stops before any load is sent and the error says why; it does not fall back to Black-box. The same happens if the collector fails during the run (3 readings in a row), and no report is produced. Set Test mode to Black-box if you want a run without node access.

### Kubernetes

Apache Bench is not supported in this mode (the run is rejected). Use the Python generator with Reuse connections, or vegeta.
1. Check metrics-server is installed in the cluster: `kubectl top pods -n <namespace>` should return values.
2. Give the DSS host access: a kubeconfig file readable by the DSS OS user, or run DSS inside the cluster with a service account. The account needs `get`/`list` on `pods` (core API) and on `pods` in `metrics.k8s.io` in the target namespace.
3. Find the API node pods' namespace and a label that selects only them: `kubectl get pods -n <namespace> --show-labels` (e.g. `app=my-api-service`).
4. In the macro: set "Test mode" to Kubernetes, enter namespace and label selector. Kubeconfig path and context are optional; if blank it tries in-cluster config, then `~/.kube/config`.
5. Set pod CPU and memory limits (or requests) on the deployment so CPU % is meaningful; without them CPU is shown as cores x 100.
6. Use a run of 30 seconds or more, since metrics-server updates only every 15-60 s.
7. Make sure the code env includes `kubernetes` (in `requirements.txt`).
