[Docs index](README.md)

# Test modes: black-box, SSH and Kubernetes

Test mode is chosen right after the load generator. No mode installs or leaves anything on the API node. Every mode assumes no other workload on the node.

| Test mode | What it gives | Needs |
|---|---|---|
| Black-box | The ramp's throughput and response times. With the node's cores entered, an estimated CPU %. No memory | Nothing |
| SSH | Whole-host CPU % and memory, read every second from `/proc/stat` and `/proc/meminfo`, for one or more hosts | SSH access from the DSS host, by private key or password |
| Kubernetes | Pod CPU (against the pod's CPU limit or request) and memory, from metrics-server | A kubeconfig or in-cluster access, and metrics-server. Long ramp steps and main run ([timing rules](#kubernetes-timing-rules)) |

## The ramp (every mode)

1. Leave "Run a concurrency ramp" ticked.
2. After a discarded 2 s warm-up, the ramp runs concurrency 1, 2, 4, 8, … for "Ramp step duration" each: 5 s by default, 60 s in Kubernetes mode (minimum 45 s), the same for every load generator. "Ramp: maximum concurrency" (default 128) is a safety cap.
3. The ramp stops when two or more steps after one step (the throughput knee) each serve less than 10% more than it, when a step has failed requests, when the load generator used more than 80% of its CPU or its event loop lagged more than 20 ms (p99), or at the cap. The ramp section says which.
4. The load generator's own CPU is shown per step: of one core for Python and Apache Bench, of all cores for vegeta. For Apache Bench and vegeta it is the child process's CPU, so it is not available on Windows.

## Black-box

No setup. Enter "CPU cores of the API node" for a CPU estimate: the highest ramp throughput x the mean time of one request at concurrency 1 / the cores. That time includes network and connection setup, so the estimate is an upper bound and can pass 100%. Without the cores you still get the throughput curve and the peak.

## SSH

1. Pick a user on the API node that can read `/proc` (no root or sudo needed). The DSS host must reach the node on the SSH port.
2. For key login, create a key pair if needed: `ssh-keygen -t ed25519 -f ~/.ssh/benchmark_key`, then `ssh-copy-id -i ~/.ssh/benchmark_key.pub user@node` for each API node.
3. Check it from the DSS host, as the OS user that runs DSS: `ssh -i ~/.ssh/benchmark_key user@node 'head -n1 /proc/stat'`.
4. In the macro, set Test mode to SSH and enter the host(s) (comma-separated), port and user.
5. Choose "Private key" and give the key file path (readable by the DSS OS user) or paste the key; fill the passphrase only for an encrypted key. Or choose "Password".
6. The code env needs `paramiko` (in `requirements.txt`; update the code env after installing or upgrading the plugin).

SSH host keys are accepted automatically. CPU is read every second, so 5 s ramp steps are fine. The main run's CPU and memory leave out its first second (that reading mostly covers the load before it) and, with Repeat main run, the pauses between repeats. The chart shows the whole test.

## Kubernetes

Apache Bench is not supported in this mode: it stops a timed ramp step after 50,000 requests, so fast steps get too few readings. The form warns and the run is refused. Use Python (with Reuse connections) or vegeta.

1. Check that metrics-server is installed: `kubectl top pods -n <namespace>` returns values.
2. Give the DSS host access: a kubeconfig readable by the DSS OS user, or DSS inside the cluster with a service account. The account needs `get` and `list` on `pods` (core API) and on `pods` in `metrics.k8s.io` in the namespace.
3. Find the namespace and a label that selects only the API node pods: `kubectl get pods -n <namespace> --show-labels` (for example `app=my-api-service`).
4. In the macro, set Test mode to Kubernetes and enter the namespace and label selector. Kubeconfig path and context are optional: when blank, the plugin tries in-cluster config, then `~/.kube/config` of the OS user that runs DSS.
5. Set CPU limits on every container of the pods. CPU is put in a range (under 70%, 70% to under 90%, 90% or more) only for pods with a CPU limit on every container. Without a limit, 100% is the request, or one core with no request either, and CPU can pass 100%.
6. Leave "Ramp step duration" and vegeta's "Run length" empty ([timing rules](#kubernetes-timing-rules)).
7. The code env needs `kubernetes` (in `requirements.txt`).

### Kubernetes timing rules

A metrics-server reading averages pod usage over a window before its timestamp, usually about 15 s (seen from 4 to 33 s). A new one appears about every 15 s, sometimes 20 s or more. The collector polls every 5 s and keeps each reading once.

| Setting | Left empty | Too short |
|---|---|---|
| Ramp step duration | 60 s | under 45 s: refused before any traffic |
| vegeta Run length | 60 s | under 60 s: refused before any traffic |
| Python main run | sends Requests, then keeps going until 60 s have passed | not refused |

- With Python, the endpoint can receive far more requests than entered. Keep Reuse connections ticked for long runs.
- A ramp step uses only readings whose window lies inside the step. A step with none is marked "lagging" in the ramp table and gets no CPU range.
- The main run leaves out readings whose window began before it, and, with Repeat main run, readings that reach into a pause between repeats.
- The plugin keeps collecting for 20 s after the load, because readings arrive late.

### Checking CPU throttling

metrics-server averages CPU over about 15 s, so it cannot show throttling. A pod at its CPU limit is paused for the rest of each 100 ms period once its quota is used, which adds up to about 100 ms to some requests even when the average looks moderate. To check, sample the container's counters during the test:

```
kubectl exec <pod> -- sh -c 'while true; do echo "$(date +%s) $(tr "\n" " " < /sys/fs/cgroup/cpu.stat)"; sleep 2; done' | tee cpustat.log
```

`nr_periods`, `nr_throttled` and `throttled_usec` only grow. If `nr_throttled` rises by nearly as much as `nr_periods` during a ramp step, almost every 100 ms period was throttled. This needs `exec` permission, a shell in the image and cgroup v2 (on cgroup v1 the file is `/sys/fs/cgroup/cpu/cpu.stat`, with `throttled_time` in nanoseconds).

### A load balancer in front of the pods

With a load balancer between the generator and the pods, a ramp that opens a new connection per request also measures connection setup on that path. Run again with Reuse connections ticked and compare the two.

## If the SSH or Kubernetes connection fails

The test mode you choose is required. If the collector cannot start (an unresolvable Kubernetes API host, a wrong SSH key or host, no pod matching the selector, no metrics-server), the run stops before any load is sent, with the reason. It does not fall back to black-box. If 3 readings in a row fail during the run, the run stops and no report is produced. Single failed readings appear in the Notes. Choose Black-box for a run without node access.
