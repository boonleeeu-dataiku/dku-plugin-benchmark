[Docs index](README.md)

# Test modes: black-box, SSH and Kubernetes

Test mode is chosen right after the load generator. All modes are agentless: nothing is installed or left on the API node. Assumes no other workload on the node.

| Test mode | Setting | What it gives | Needs |
|---|---|---|---|
| Black-box inference | Test mode: Black-box, with "Run a concurrency ramp" (default on) | Throughput knee and an estimated CPU % (utilization law, U = X x S / cores). Approximate; no memory. | Nothing; optionally the node's core count |
| SSH | Test mode: SSH | Whole-host CPU % and memory used, sampled every second from `/proc/stat` and `/proc/meminfo`, for one or more hosts | SSH access from the DSS host, by private key (file path or pasted, optional passphrase) or password |
| Kubernetes | Test mode: Kubernetes | Pod CPU (relative to the pod limit/request) and memory from metrics-server, one sample per metrics-server refresh (polled every 5 s, repeated readings dropped) | A kubeconfig (or in-cluster access) and metrics-server. Its resolution is coarse, so ramp steps are at least 45 s and the main run at least 60 s |

SSH host keys are accepted automatically. A collector that cannot start or stops delivering readings stops the run ([details](#if-the-ssh-or-kubernetes-connection-fails)).

## Setup per option

### Black-box inference (no setup)
1. Leave "Run a concurrency ramp" ticked.
2. After a discarded 2-second warm-up, the ramp runs concurrency 1, 2, 4, 8, ... for "Ramp step duration" seconds each (default 5, or 60 in Kubernetes mode with a minimum of 45; the same for every load generator). It keeps doubling until the throughput knee is confirmed, so you do not have to guess a concurrency level. "Ramp: maximum concurrency" (default 128) is only a safety cap. The ramp also stops early if a step has failed requests or the load generator saturates, and the report says why it stopped.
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

CPU is read every second, so short runs and 5 s ramp steps are fine. The main run's CPU and memory figures leave out its first second (that reading mostly shows the load before it, often the last ramp step) and, with Repeat main run, the pauses between repeats. The time-series chart shows the whole test.

### If the SSH or Kubernetes connection fails

The mode you choose is required. If the collector cannot start (unresolvable Kubernetes API host, wrong SSH key or host, no pod matching the selector, metrics-server missing) the run stops before any load is sent and the error says why; it does not fall back to Black-box. The same happens if the collector fails during the run (3 readings in a row), and no report is produced. Set Test mode to Black-box if you want a run without node access.

### Kubernetes

Apache Bench is not supported in this mode (the run is rejected). Use the Python generator with Reuse connections, or vegeta.
1. Check metrics-server is installed in the cluster: `kubectl top pods -n <namespace>` should return values.
2. Give the DSS host access: a kubeconfig file readable by the DSS OS user, or run DSS inside the cluster with a service account. The account needs `get`/`list` on `pods` (core API) and on `pods` in `metrics.k8s.io` in the target namespace.
3. Find the API node pods' namespace and a label that selects only them: `kubectl get pods -n <namespace> --show-labels` (e.g. `app=my-api-service`).
4. In the macro: set "Test mode" to Kubernetes, enter namespace and label selector. Kubeconfig path and context are optional; if blank it tries in-cluster config, then `~/.kube/config` of the OS user that runs DSS, so set that kubeconfig up for that user (for example `aws eks update-kubeconfig --name <cluster> --region <region>` run as that user) or fill in the path.
5. Set pod CPU and memory limits (or requests) on the deployment so CPU % is meaningful; without them CPU is shown as cores x 100.
6. Leave **Ramp step duration** (and vegeta's **Run length**) empty. See the timing rules below.
7. Make sure the code env includes `kubernetes` (in `requirements.txt`).

### Kubernetes timing rules

A metrics-server reading averages pod usage over a window before its timestamp, usually about 15 s (seen from 4 to 33 s), and a new one appears only about every 15 s (sometimes 20 s or more). Each reading gives its own window, and the plugin uses it. So:

| Setting | Left empty | Too short |
|---|---|---|
| Ramp step duration | 60 s | under 45 s: refused before any traffic is sent |
| vegeta Run length | 60 s | under 60 s: refused before any traffic is sent |
| Python main run | sends Requests, then keeps going until 60 s have passed | not refused |

- The Python rule means the endpoint can receive far more requests than entered. Keep **Reuse connections** ticked for long runs, or the generator opens a very large number of connections.
- A ramp step uses only readings whose window lies inside the step. A step with none is marked **lagging** in the ramp table: its figure includes earlier, lighter load, so a low value does not show that the node was idle.
- In the main run, readings whose window began before the run are left out when at least two others remain. Otherwise they are kept and a note under the table says so.
- With Repeat main run, readings whose window reaches into a pause between repeats are also left out.

### Checking CPU throttling (Kubernetes)

metrics-server reports CPU averaged over about 15 s, so it cannot show CPU throttling. When a pod reaches its CPU limit, Kubernetes pauses the container for the rest of each 100 ms period once its quota is used. That adds delays of up to about 100 ms to some requests (a group of slow requests at p90 and above) even when the average CPU looks moderate. The report warns when the pod's CPU reaches 90% of its limit. To confirm, sample the container's counters while the test runs:

```
kubectl exec <pod> -- sh -c 'while true; do echo "$(date +%s) $(tr "\n" " " < /sys/fs/cgroup/cpu.stat)"; sleep 2; done' | tee cpustat.log
```

`nr_periods`, `nr_throttled` and `throttled_usec` only grow. A rise in `nr_throttled` of nearly the same size as `nr_periods` during a ramp step means almost every 100 ms period was throttled. This needs `exec` permission on the pod, a shell in the image, and cgroup v2 (on cgroup v1 the file is `/sys/fs/cgroup/cpu/cpu.stat` and uses `throttled_time` in nanoseconds). If the pod is throttled, raise its CPU limit or lower the concurrency.

### New connections through a load balancer

With a load balancer in front of the pod (for example an ELB), a ramp that opens a new connection per request can be limited by connection setup on that path long before the pod's CPU is used. The report then says "The node was not the limit". Run again with Reuse connections to measure the pod itself, and compare the two.
