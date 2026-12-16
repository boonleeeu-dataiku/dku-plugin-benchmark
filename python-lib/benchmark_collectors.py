"""Agentless collectors of API-node CPU and memory utilization.

Nothing is installed on the API node: SSH only reads /proc, Kubernetes only
queries the metrics-server API. Heavy dependencies (paramiko, kubernetes) are
imported lazily so the parsers can be unit-tested without them.
"""
import io
import logging
import re
import threading
import time

import benchmark_format as bf

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------
# Pure parsers (unit-tested)
# --------------------------------------------------------------------------

def parse_proc_stat(line):
    """Parse the aggregate 'cpu ...' line of /proc/stat -> (busy_jiffies, total_jiffies)."""
    parts = line.split()
    if not parts or parts[0] != "cpu":
        raise ValueError("not an aggregate cpu line: %r" % line)
    vals = [int(v) for v in parts[1:]]
    # user nice system idle iowait irq softirq steal ...
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    total = sum(vals[:8])  # guest times are already included in user/nice
    return total - idle, total


def parse_meminfo(text):
    """Parse /proc/meminfo text -> (used_mb, total_mb); used = MemTotal - MemAvailable."""
    kb = {}
    for line in text.splitlines():
        m = re.match(r"(\w+):\s+(\d+)", line)
        if m:
            kb[m.group(1)] = int(m.group(2))
    total = kb["MemTotal"]
    available = kb.get("MemAvailable", kb.get("MemFree", 0))
    return (total - available) / 1024.0, total / 1024.0


_CPU_SUFFIX = {"n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0, "k": 1e3}
_MEM_SUFFIX = {"": 1, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12, "P": 1e15,
               "Ki": 2 ** 10, "Mi": 2 ** 20, "Gi": 2 ** 30, "Ti": 2 ** 40, "Pi": 2 ** 50}


def _split_quantity(q):
    m = re.match(r"^([0-9.eE+-]+?)([a-zA-Z]*)$", str(q).strip())
    if not m:
        raise ValueError("bad quantity: %r" % q)
    return float(m.group(1)), m.group(2)


def parse_cpu_quantity(q):
    """Kubernetes CPU quantity ('250m', '1500000n', '2') -> cores (float)."""
    num, suffix = _split_quantity(q)
    return num * _CPU_SUFFIX[suffix]


def parse_mem_quantity_mb(q):
    """Kubernetes memory quantity ('512Mi', '2Gi', '1000000') -> MiB (float)."""
    num, suffix = _split_quantity(q)
    return num * _MEM_SUFFIX[suffix] / (2 ** 20)


# --------------------------------------------------------------------------
# Collector base
# --------------------------------------------------------------------------

MAX_POLL_FAILURES = 3   # consecutive failed readings after which a collector counts as failed and the run is stopped


class Collector(object):
    """Polls in a background thread. Rows: dict(t, node, cpu_pct, mem_used_mb, mem_total_mb)."""

    def __init__(self, interval=1.0):
        self.interval = interval
        self.samples = []
        self.errors = []
        self.cores = None
        self.label = "collector"
        self.failed = None      # reason text once the collector can no longer deliver readings (the run is then stopped)
        self.on_fail = None     # optional callback(reason), called from the collector thread when it fails
        self._stop = threading.Event()
        self._thread = None
        self._t0 = None

    # subclasses implement these
    def _open(self):
        pass

    def _poll(self):
        raise NotImplementedError

    def _close(self):
        pass

    def _fail(self, reason):
        if self.failed is None:
            self.failed = reason
            if self.on_fail:
                self.on_fail(reason)

    def start(self, t0=None):
        """Open the connection and start polling. A start failure is recorded in errors and in failed; the caller
        (the macro) stops the run when a requested collector failed, so a run never silently becomes black-box."""
        self._t0 = t0 if t0 is not None else time.time()
        try:
            self._open()
        except Exception as e:
            msg = "%s: could not start (%s)" % (self.label, e)
            self.errors.append(msg)
            logger.warning(msg)
            self._fail(msg)
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        in_a_row = 0
        while not self._stop.is_set():
            try:
                self._poll()
                in_a_row = 0
            except Exception as e:
                msg = "%s: sample failed (%s)" % (self.label, e)
                if msg not in self.errors:
                    self.errors.append(msg)
                in_a_row += 1
                if in_a_row >= MAX_POLL_FAILURES:   # one hiccup is tolerated, a streak is a failed collector
                    self._fail("%s: %s readings in a row failed (%s)" % (self.label, bf.count(in_a_row), e))
                    return
            self._stop.wait(self.interval)

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
        try:
            self._close()
        except Exception:
            pass
        return self.samples

    def _add(self, node, cpu_pct, mem_used_mb, mem_total_mb, at=None):
        """Record one sample; at = epoch seconds it was taken (default: now)."""
        self.samples.append({"t": (time.time() if at is None else at) - self._t0, "node": node,
                             "cpu_pct": cpu_pct, "mem_used_mb": mem_used_mb,
                             "mem_total_mb": mem_total_mb})


# --------------------------------------------------------------------------
# SSH (agentless: reads /proc over one persistent session)
# --------------------------------------------------------------------------

_SSH_CMD = "head -n1 /proc/stat; grep -E '^(MemTotal|MemAvailable|MemFree):' /proc/meminfo"
_SSH_CORES_CMD = "grep -c '^processor' /proc/cpuinfo"   # constant, so read once at start, not every poll


_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"   # look-alike hyphens that copy/paste can introduce


def normalize_key_text(text):
    """Repair pasted private key text. The DSS password box is a single line, so the line breaks of a key are often
    lost (turned into spaces) or typed as a literal backslash-n; copy/paste can also swap the dashes for look-alike
    characters or drop the END line. Rebuilds a clean PEM/OpenSSH layout; text that is already well formed (real line
    breaks, or an encrypted legacy-PEM header block) is left as it is."""
    text = (text or "").strip().strip('"').strip("'")
    for d in _DASHES:
        text = text.replace(d, "-")
    text = text.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\r\n", "\n").replace("\r", "\n")
    m = re.match(r"^-{3,}\s*BEGIN ([A-Z0-9 ]+?)\s*-{3,}(.*?)(?:-{3,}\s*END [A-Z0-9 ]+?\s*-{3,})?$", text, re.S)
    if not m:
        return text
    kind, body = m.groups()
    head, foot = "-----BEGIN %s-----" % kind, "-----END %s-----" % kind
    if "Proc-Type" in body:
        return text
    if "\n" in body.strip():
        body = "\n".join(line.strip() for line in body.strip().split("\n") if line.strip())
        return head + "\n" + body + "\n" + foot + "\n"
    body = "".join(body.split())
    return head + "\n" + "\n".join(body[i:i + 64] for i in range(0, len(body), 64)) + "\n" + foot + "\n"


def describe_key_text(text):
    """Safe description of pasted key text for error messages: shape only, never the secret body."""
    lines = [l for l in (text or "").strip().splitlines() if l.strip()]
    if not lines:
        return "the pasted key text is empty"
    first, last = lines[0].strip(), lines[-1].strip()
    show = lambda l: ("'%s'" % l[:45]) if l.startswith("-") else "(not a '-----' line)"
    return "pasted text: %s characters, %s lines, first line %s, last line %s%s" % (
        bf.count(len(text)), bf.count(len(lines)), show(first), show(last),
        ", contains non-ASCII characters" if any(ord(c) > 127 for c in text) else "")


def load_private_key(paramiko, key_path=None, key_text=None, passphrase=None):
    """Load a private key (any paramiko-supported type) from a file path or pasted text."""
    classes = [getattr(paramiko, n) for n in ("Ed25519Key", "ECDSAKey", "RSAKey", "DSSKey")
               if hasattr(paramiko, n)]
    key_text = normalize_key_text(key_text) if key_text else key_text
    errors = []
    for cls in classes:
        try:
            if key_text:
                return cls.from_private_key(io.StringIO(key_text), password=passphrase or None)
            return cls.from_private_key_file(key_path, password=passphrase or None)
        except Exception as e:
            errors.append("%s: %s" % (cls.__name__, e))
    hint = ""
    if key_text:
        hint = (" After repair, %s. The key must be the whole key including the BEGIN and END lines, and a passphrase "
                "must be entered if the key has one." % describe_key_text(key_text))
    raise ValueError("could not load private key (%s).%s" % ("; ".join(errors), hint))


class SSHCollector(Collector):
    def __init__(self, host, port=22, user=None, auth="private_key", password=None,
                 key_path=None, key_text=None, passphrase=None, interval=1.0):
        Collector.__init__(self, interval)
        self.host, self.port, self.user = host, int(port or 22), user
        self.auth, self.password = auth, password
        self.key_path, self.key_text, self.passphrase = key_path, key_text, passphrase
        self.label = "ssh:" + host
        self._client = None
        self._prev = None

    def _open(self):
        import paramiko
        for name in ('paramiko', 'paramiko.transport'):  # its DEBUG output floods the log; set the child too in case the host set its level
            logging.getLogger(name).setLevel(logging.WARNING)
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        kwargs = dict(hostname=self.host, port=self.port, username=self.user, timeout=15,
                      allow_agent=False, look_for_keys=False)
        if self.auth == "private_key":
            if not (self.key_path or self.key_text):
                raise ValueError("private key auth selected but no key path or key text given")
            kwargs["pkey"] = load_private_key(paramiko, self.key_path, self.key_text, self.passphrase)
        else:
            kwargs["password"] = self.password
        client.connect(**kwargs)
        self._client = client
        self.cores = int(self._run(_SSH_CORES_CMD).split()[0])

    def _run(self, command):
        _, stdout, _ = self._client.exec_command(command, timeout=10)
        return stdout.read().decode("utf-8", "replace")

    def _read(self):
        lines = self._run(_SSH_CMD).splitlines()
        return parse_proc_stat(lines[0]), parse_meminfo("\n".join(lines[1:]))

    def _poll(self):
        cpu, mem = self._read()
        if self._prev is not None:
            d_busy, d_total = cpu[0] - self._prev[0], cpu[1] - self._prev[1]
            if d_total > 0:
                self._add(self.host, 100.0 * d_busy / d_total, mem[0], mem[1])
        self._prev = cpu

    def _close(self):
        if self._client is not None:
            self._client.close()


# --------------------------------------------------------------------------
# Kubernetes (metrics-server; read-only)
# --------------------------------------------------------------------------

_GO_UNITS = {"h": 3600.0, "m": 60.0, "s": 1.0, "ms": 1e-3, "us": 1e-6, "\u00b5s": 1e-6, "ns": 1e-9}


def parse_go_duration(text):
    """A Go duration as metrics-server writes a reading's window ('15s', '17.802s', '1m0.5s', '369ms') -> seconds, or
    None if missing or unparsable."""
    parts = re.findall("([0-9.]+)(ms|us|\u00b5s|ns|h|m|s)", str(text or ""))
    try:
        return sum(float(n) * _GO_UNITS[u] for n, u in parts) if parts else None
    except ValueError:
        return None


def _metrics_epoch(stamp):
    """metrics-server RFC3339 timestamp ('2026-11-13T10:45:27Z') -> epoch seconds, or None if missing or unparsable."""
    if not stamp:
        return None
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


class K8sCollector(Collector):
    """CPU% is relative to the pod CPU limit (or request); falls back to cores used x100."""

    def __init__(self, namespace, selector, kubeconfig=None, context=None, interval=5.0):
        Collector.__init__(self, interval)
        self.namespace, self.selector = namespace, selector
        self.kubeconfig, self.context = kubeconfig or None, context or None
        self.label = "k8s:%s/%s" % (namespace, selector)
        self._custom = None
        self._limits = {}
        self.has_cpu_limit = False   # True when at least one pod sets a CPU limit on every container
        self.uncapped_pods = []      # pods with a container without a CPU limit: their CPU can pass 100%, so not judged
        self._last_stamp = {}   # pod -> timestamp of the last metrics seen

    def _open(self):
        from kubernetes import client, config
        if self.kubeconfig or self.context:
            config.load_kube_config(config_file=self.kubeconfig, context=self.context)
        else:
            try:
                config.load_incluster_config()
            except Exception:
                config.load_kube_config()
        self._custom = client.CustomObjectsApi()
        core = client.CoreV1Api()
        pods = core.list_namespaced_pod(self.namespace, label_selector=self.selector).items
        if not pods:
            raise ValueError("no pods match selector %r in namespace %r" % (self.selector, self.namespace))
        # metrics-server missing or not permitted would otherwise only show up as readings that never arrive
        self._custom.list_namespaced_custom_object("metrics.k8s.io", "v1beta1", self.namespace, "pods",
                                                   label_selector=self.selector)
        for pod in pods:
            cpu_lim = mem_lim = 0.0
            capped = bool(pod.spec.containers)
            for c in pod.spec.containers:
                res = c.resources
                lim = (res.limits or {}) if res else {}
                req = (res.requests or {}) if res else {}
                cpu_lim += parse_cpu_quantity(lim.get("cpu") or req.get("cpu") or 0)
                capped = capped and bool(lim.get("cpu"))   # a request alone does not throttle
                mem_lim += parse_mem_quantity_mb(lim.get("memory") or req.get("memory") or 0)
            self._limits[pod.metadata.name] = (cpu_lim, mem_lim)
            if not capped:
                self.uncapped_pods.append(pod.metadata.name)
        self.has_cpu_limit = len(self.uncapped_pods) < len(pods)
        self.cores = sum(v[0] for v in self._limits.values()) or None
        # each pod's own CPU limit (or request): its CPU % is relative to that, not to the sum (F3)
        self.pod_cores = [v[0] for v in self._limits.values()] if self.cores else None

    def limits_text(self):
        """Detected pod resources for the report, or None when the pods have no CPU limit or request."""
        if not any(v[0] for v in self._limits.values()):
            return None
        distinct = sorted(set(self._limits.values()))
        def one(cpu, mem):
            return "CPU %s core%s%s" % (bf.cores(cpu), "" if cpu == 1 else "s", ", memory %s" % bf.mib(mem) if mem else "")
        shown = one(*distinct[0]) + " per pod" if len(distinct) == 1 else "; ".join(one(*d) for d in distinct) + " (differs between pods)"
        return "%s (%s pod%s; the limit, or the request when no limit is set)" % (
            shown, bf.count(len(self._limits)), "" if len(self._limits) == 1 else "s")

    def _poll(self):
        items = self._custom.list_namespaced_custom_object(
            "metrics.k8s.io", "v1beta1", self.namespace, "pods",
            label_selector=self.selector).get("items", [])
        for item in items:
            name = item["metadata"]["name"]
            # metrics-server refreshes about every 15 s; polling faster returns the same reading again, and a replica
            # can return an older reading after a newer one. Keep a reading only when it is newer than the last one
            # kept for that pod, so each refresh is one sample.
            stamp = item.get("timestamp")
            at, last = _metrics_epoch(stamp), self._last_stamp.get(name)
            if stamp and (stamp == last or (at is not None and _metrics_epoch(last) is not None
                                            and at <= _metrics_epoch(last))):
                continue
            self._last_stamp[name] = stamp
            cpu = sum(parse_cpu_quantity(c["usage"]["cpu"]) for c in item["containers"])
            mem = sum(parse_mem_quantity_mb(c["usage"]["memory"]) for c in item["containers"])
            cpu_lim, mem_lim = self._limits.get(name, (0.0, 0.0))
            cpu_pct = 100.0 * cpu / cpu_lim if cpu_lim else 100.0 * cpu
            self._add(name, cpu_pct, mem, mem_lim or None, at=_metrics_epoch(stamp))
            # the reading is the average over its own window before the timestamp, not always 15 s (F14)
            window = parse_go_duration(item.get("window"))
            if window:
                self.samples[-1]["window_s"] = window


# --------------------------------------------------------------------------
# Black-box inference from ramp results (no node access at all)
# --------------------------------------------------------------------------

def parse_ab_text(text):
    """Extract requests/sec, mean latency (ms) and failures from Apache Bench text output.

    ab reports connection/length failures ("Failed requests") separately from HTTP errors ("Non-2xx responses"),
    and a run with only HTTP errors shows "Failed requests: 0". Both are failures for our purposes, so 'failed'
    is their sum and 'non_2xx' is kept for the report.
    """
    rps = re.search(r"Requests per second:\s+([\d.]+)", text)
    lat = re.search(r"Time per request:\s+([\d.]+) \[ms\] \(mean\)\s*\n", text)
    latency = float(lat.group(1)) if lat else None
    # "Time per request" is concurrency x time taken / completed requests. In a timed run (-t, the ramp steps) the time
    # taken includes the requests still unanswered at the end, which ab drops, so with responses of a second or more it
    # is well above what a request took (F18). "Total" under Connection Times is the mean of the completed requests,
    # in whole ms: used when "Time per request" is above it by more than that rounding.
    total = re.search(r"^Total:\s+\d+\s+(\d+)", text, flags=re.M)
    if total and latency is not None and latency > max(float(total.group(1)) + 1, 1.1 * float(total.group(1))):
        latency = float(total.group(1))
    failed = re.search(r"Failed requests:\s+(\d+)", text)
    non2xx = re.search(r"Non-2xx responses:\s+(\d+)", text)
    n_non2xx = int(non2xx.group(1)) if non2xx else 0
    n_failed = (int(failed.group(1)) + n_non2xx) if failed else (n_non2xx or None)
    return {"rps": float(rps.group(1)) if rps else None,
            "latency_ms": latency,
            "failed": n_failed, "non_2xx": n_non2xx}


def parse_ab_keepalive(text):
    """(keep-alive requests, complete requests) from Apache Bench text output, or None if either line is missing.
    ab -k sends HTTP/1.0 requests, so a server that cannot keep an HTTP/1.0 connection open (for example one that
    answers without a Content-Length) makes ab report 0 keep-alive requests."""
    ka = re.search(r"Keep-Alive requests:\s+(\d+)", text)
    total = re.search(r"Complete requests:\s+(\d+)", text)
    return (int(ka.group(1)), int(total.group(1))) if ka and total else None


def parse_ab_details(text):
    """Percentiles (p50/p95/p99, whole ms) and request count from Apache Bench text output."""
    pct = {int(p): float(v) for p, v in re.findall(r"^\s*(\d+)%\s+(\d+)", text, flags=re.M)}
    total = re.search(r"Complete requests:\s+(\d+)", text)
    return {"p50": pct.get(50), "p95": pct.get(95), "p99": pct.get(99),
            "total": int(total.group(1)) if total else None}


RECOMMEND_FRACTION = 0.9  # recommended concurrency: the lowest level reaching this fraction of the peak throughput
COLLAPSE_FRACTION = 0.8   # a step below this fraction of the peak throughput counts as degraded
RECOVERY_FACTOR = 1.5     # ... and a later step this much above a degraded one makes the curve erratic


STALL_CPU_PCT = 30.0   # a collapsed step with node CPU below this was not limited by the node's CPU


def measure_step_cpu(st, samples, window_s, uncapped=()):
    """Set a ramp step's measured CPU (node_cpu_*) from the readings, and return step_node_cpu()'s result. With pods
    whose CPU is not capped (uncapped: a container without a CPU limit), also set judged_cpu_avg/_settled from the
    other pods only: the checks that judge CPU use those (judged_step_cpu)."""
    cpu = step_node_cpu(samples, st.get("t_start"), st.get("t_end"), window_s)
    if cpu:
        st["node_cpu_avg"], st["node_cpu_peak"], st["node_cpu_samples"] = cpu["avg"], cpu["peak"], cpu["samples"]
        st["node_cpu_settled"] = cpu["settled"]
    if uncapped:
        judged = step_node_cpu([x for x in samples if x.get("node") not in uncapped], st.get("t_start"),
                               st.get("t_end"), window_s)
        st["judged_cpu_avg"] = judged["avg"] if judged else None
        st["judged_cpu_settled"] = judged["settled"] if judged else True
    return cpu


def judged_step_cpu(st):
    """The step's CPU for the checks that judge it, or None: from the pods with a CPU limit on every container when
    some pods have none, else the step's measured CPU; None when it is not measured or its readings lag the step."""
    if "judged_cpu_avg" in st:
        avg, settled = st["judged_cpu_avg"], st.get("judged_cpu_settled", True)
    else:
        avg, settled = st.get("node_cpu_avg"), st.get("node_cpu_settled", True)
    return avg if settled else None


def mark_stalled_steps(steps):
    """Flag ramp steps whose throughput collapsed while the node was not busy (measured node CPU below STALL_CPU_PCT):
    the pod was not CPU-bound, so requests did not reach it (connection setup, network, generator) or the service has a
    non-CPU limit. Sets step['stalled'] = True and returns the stalled steps. Needs node_cpu_avg, so it only flags
    steps from a run with a collector. A stalled step does not raise the bar for the next ones."""
    stalled, best = [], 0.0
    for s in steps:
        rps = s.get("rps") or 0.0
        cpu = judged_step_cpu(s)
        if best and rps < COLLAPSE_FRACTION * best and cpu is not None and cpu < STALL_CPU_PCT:
            s["stalled"] = True
            stalled.append(s)
        else:
            best = max(best, rps)
    return stalled


def analyze_capacity(steps, latency_target_ms=None, target_percentile=95):
    """Turn ramp steps into a plain capacity picture.

    steps: ordered dicts(concurrency, rps, latency_ms, failed, p50/p95/p99 optional).
    Returns None or dict(peak, recommended, idle, degraded_at, max_safe, labels, target).
    - labels: concurrency -> the tags of its ramp table row (benchmark_report words them).
    - peak: the step with the highest throughput.
    - recommended: the lowest concurrency reaching RECOMMEND_FRACTION of the peak (beyond it latency grows for little gain).
    - degraded_at / max_safe: first step past the peak that fell below COLLAPSE_FRACTION of the peak, and the last
      tested step before it (None when no degradation was seen).
    - target: for a latency target, the best step that stays within it (status met/all/none/unavailable) and the
      lowest concurrency that exceeded it.
    """
    # stalled steps say nothing about the node, and a step slower than one response measured no throughput (F24)
    usable = [s for s in steps if s.get("rps") and not s.get("stalled") and not s.get("slow")]
    if not usable:
        return None
    # A step with failed requests does not define the peak or the recommendation (unless every step failed).
    clean = [s for s in usable if not s.get("failed")] or usable
    peak = max(clean, key=lambda s: s["rps"])
    best_any = max(usable, key=lambda s: s["rps"])
    failed_peak = best_any if (best_any is not peak and best_any.get("failed") and best_any["rps"] > peak["rps"]) else None
    recommended = next(s for s in clean if s["rps"] >= RECOMMEND_FRACTION * peak["rps"])
    degraded = [s for s in usable
                if s["concurrency"] > peak["concurrency"] and s["rps"] < COLLAPSE_FRACTION * peak["rps"]]
    degraded_at = min(degraded, key=lambda s: s["concurrency"]) if degraded else None
    max_safe = None
    if degraded_at:
        before = [s for s in clean if s["concurrency"] < degraded_at["concurrency"]]
        max_safe = before[-1] if before else None
    knee_c, knee_confirmed = find_knee(usable)   # throughput stopped scaling, even if the ramp stopped for another reason
    labels = {}
    for s in usable:
        tags = []
        if s["concurrency"] == peak["concurrency"]:
            tags.append("peak")
        if s["concurrency"] == recommended["concurrency"]:
            tags.append("recommended")
        if any(s["concurrency"] == d["concurrency"] for d in degraded):
            tags.append("degraded")
        if s.get("failed"):
            tags.append("failed")
        labels[s["concurrency"]] = tags
    for s in steps:
        if s.get("stalled"):
            labels[s["concurrency"]] = ["stalled"]
    if any(s.get("stalled") for s in steps):
        # The summary gives no peak or recommendation when steps stalled, so the table must not label one either.
        for c, tags in list(labels.items()):
            if "stalled" not in tags:
                labels[c] = ["highest_usable" if t == "peak" else t for t in tags if t != "recommended"]
    target = None
    if latency_target_ms:
        key = "p%d" % int(target_percentile)
        target = {"ms": float(latency_target_ms), "percentile": int(target_percentile), "status": "unavailable",
                  "best": None, "first_exceeding": None}
        have = [s for s in usable if s.get(key) is not None]
        if have:
            ok = [s for s in have if not s.get("failed") and s[key] <= latency_target_ms]
            over = [s["concurrency"] for s in have if s[key] > latency_target_ms]
            target["first_exceeding"] = min(over) if over else None
            if not ok:
                target["status"] = "none"
            else:
                target["best"] = max(ok, key=lambda s: s["rps"])
                target["status"] = "all" if len(ok) == len(have) else "met"
    return {"peak": peak, "recommended": recommended, "idle": usable[0] if usable[0]["concurrency"] == 1 else None,
            "degraded_at": degraded_at, "max_safe": max_safe, "labels": labels, "target": target,
            "highest_tested": usable[-1]["concurrency"], "failed_peak": failed_peak,
            "flat_at": knee_c if knee_confirmed else None}


def find_knee(steps, gain=1.10):
    """Concurrency after which throughput stops scaling: the first step i such that no later step reaches
    gain x its rps. Returns (concurrency or None, confirmed). confirmed needs >= 2 later steps that all
    stay flat; with only one later step the knee is reported as tentative (confirmed False)."""
    for i, cur in enumerate(steps[:-1]):
        later = steps[i + 1:]
        if all(r["rps"] < cur["rps"] * gain for r in later):
            return cur["concurrency"], len(later) >= 2
    return None, False


RAMP_STOP_TEXT = {
    "knee_confirmed": "two or more steps after one step (the throughput knee) each served less than 10% more than it",
    "max_concurrency": "it reached the maximum ramp concurrency",
    "errors": "that step had failed requests",
    "generator_bound": "in that step the load generator used more than 80% of its CPU, or its event loop lagged more "
                       "than 20 ms (p99)",
    "knee_unconfirmed": "a throughput knee was confirmed while the ramp ran, but it rests on steps that stalled "
                        "(throughput below 80% of an earlier step while the measured API node CPU was under 30%)",
}


# ---------------------------------------------------------------------------
# Inconclusive runs: requests that lost seconds before being served
# ---------------------------------------------------------------------------

DELAY_TAIL_MS = 1000.0      # p99 at or above this, with a median this far below it, means some requests waited seconds
DELAY_TAIL_RATIO = 20.0     # ... and p99 at least this many times the median
DELAY_MEAN_MS = 5.0         # a mean above 1.5 x p99 means over 1% of requests carry most of the time
DELAY_MEAN_RATIO = 1.5
DELAY_MAX_NODE_CPU = 70.0   # with the node this busy, a slow tail is overload, not lost connections
RETRANS_WARN_FRACTION = 0.005   # TCP segments retransmitted by the load generator host, as a share of those sent


def has_connection_delays(stats, node_cpu=None):
    """Did a share of the requests lose seconds before being served while the node was not busy?
    stats: dict(latency_ms (mean), p50, p99). A healthy run has a mean close to its median and a p99 within a few
    times the median. Two shapes give it away: a p99 of a second or more against a median of milliseconds, or a mean
    well above p99 (over 1% of requests so slow that they carry most of the time). This says nothing about the cause
    (connection setup, the network, a service limit): the run just cannot be used to size the node.
    node_cpu: measured average node CPU %, when known; above DELAY_MAX_NODE_CPU the tail is overload, not a delay."""
    mean, p50, p99 = stats.get("latency_ms"), stats.get("p50"), stats.get("p99")
    if mean is None or p50 is None or p99 is None:
        return False
    if node_cpu is not None and node_cpu >= DELAY_MAX_NODE_CPU:
        return False
    tail = p99 >= DELAY_TAIL_MS and p99 >= DELAY_TAIL_RATIO * max(p50, 0.1)
    heavy = mean >= DELAY_MEAN_MS and mean > DELAY_MEAN_RATIO * p99
    return bool(tail or heavy)


def tcp_retransmits():
    """(segments sent, segments retransmitted) by this host so far, from /proc/net/snmp; None where unavailable
    (not Linux). Compare two readings to see retransmits during a run."""
    try:
        with open("/proc/net/snmp") as f:
            rows = [line.split() for line in f if line.startswith("Tcp:")]
        names, vals = rows[0][1:], rows[1][1:]
        d = dict(zip(names, vals))
        return int(d["OutSegs"]), int(d["RetransSegs"])
    except Exception:
        return None


def retransmit_delta(before, after):
    """Two tcp_retransmits() readings -> dict(sent, retrans, fraction) or None."""
    if not before or not after:
        return None
    sent, retrans = after[0] - before[0], after[1] - before[1]
    if sent <= 0 or retrans < 0:
        return None
    return {"sent": sent, "retrans": retrans, "fraction": retrans / float(sent)}


def inconclusive_verdict(ramp, main_stats, main_node_cpu=None, retrans=None):
    """Whole-run verdict. Marks affected ramp steps (step['delayed'] = True) and returns None when the run is usable,
    or dict(main, steps, main_stats, retrans) when it is not: the main run is affected, or two or more ramp steps are.
    A single affected step is left to the stalled-step rule."""
    steps = []
    for st in ramp:
        st.pop("delayed", None)
        # a lagging CPU reading says nothing about how busy the node was in this step
        if has_connection_delays(st, judged_step_cpu(st)):
            st["delayed"] = True
            steps.append(st["concurrency"])
    main = has_connection_delays(main_stats or {}, main_node_cpu)
    if not main and len(steps) < 2:
        return None
    queue_full = [st["concurrency"] for st in ramp
                  if (st.get("errors") or {}).get("HTTP 503") and "queue is full" in str((st.get("error_samples") or {}).get("HTTP 503", ""))]
    return {"main": main, "steps": steps, "queue_full": queue_full, "main_stats": main_stats, "main_node_cpu": main_node_cpu, "retrans": retrans}


def knee_confirmed_without_stalled(steps, gain=1.10):
    """Is the knee confirmed by steps that did not stall? Stalled steps (flagged by mark_stalled_steps) say nothing about
    the node, so they must not count as 'did not scale'."""
    usable = [r for r in steps if r.get("rps") and not r.get("stalled")]
    return len(usable) >= 3 and find_knee(usable, gain)[1]


def adaptive_ramp(step_fn, max_concurrency, gain=1.10, mark_stalled=None):
    """Run steps at concurrency 1, 2, 4, ... until the knee is confirmed, a step fails or saturates the
    load generator, or max_concurrency is reached. step_fn(c) -> dict(rps, latency_ms, failed[, gen_bound]).

    Returns (steps, stop_reason) with stop_reason in RAMP_STOP_TEXT. Each step gets its 'concurrency' set.
    mark_stalled: optional callable(steps) that flags stalled steps (step['stalled'] = True) from node CPU readings.
    Stalled steps do not count towards confirming the knee, so the ramp keeps going past them.
    """
    max_concurrency = max(1, int(max_concurrency))
    steps, c = [], 1
    while True:
        step = step_fn(c)
        step["concurrency"] = c
        steps.append(step)
        if step.get("failed"):
            return steps, "errors"
        if step.get("gen_bound"):
            return steps, "generator_bound"
        if mark_stalled:
            mark_stalled(steps)
        usable = [r for r in steps if r.get("rps") and not r.get("stalled")]
        if len(usable) >= 3 and find_knee(usable, gain)[1]:
            return steps, "knee_confirmed"
        if c >= max_concurrency:
            return steps, "max_concurrency"
        c = min(c * 2, max_concurrency)


def analyze_past_knee(steps, knee):
    """What happens after the knee? Returns dict(collapsed, worst_concurrency, worst_rps, drop_pct, erratic) or None.

    collapsed: some later step fell below COLLAPSE_FRACTION x the peak (overload makes throughput worse, not just flat).
    erratic: a degraded step is followed by a clearly better one (non-monotonic), so results past the knee
    are unstable and the ramp should be repeated.
    """
    if not knee:
        return None
    peak = max(r["rps"] for r in steps)
    later = [r for r in steps if r["concurrency"] > knee]
    degraded = [r for r in later if r["rps"] < peak * COLLAPSE_FRACTION]
    if not degraded:
        return {"collapsed": False, "erratic": False}
    worst = min(degraded, key=lambda r: r["rps"])
    erratic = any(b["rps"] > a["rps"] * RECOVERY_FACTOR
                  for i, a in enumerate(later) for b in later[i + 1:] if a["rps"] < peak * COLLAPSE_FRACTION)
    return {"collapsed": True, "worst_concurrency": worst["concurrency"], "worst_rps": worst["rps"],
            "drop_pct": 100.0 * (1 - worst["rps"] / peak), "erratic": erratic}


K8S_METRICS_WINDOW_S = 15   # what a metrics-server reading averages when it does not say (it gives its own window)


def reading_start(x, default_s=0.0):
    """When a reading's averaging began, on its own clock: its timestamp minus its own window (metrics-server gives one
    per reading, F14), or minus default_s when it has none."""
    return x["t"] - (x.get("window_s") or default_s)


def readings_in_run(samples, t_start, t_end, skip_s=0.0, min_keep=2):
    """Collector samples inside [t_start, t_end] -> (readings, skipped). With skip_s, the readings whose averaging
    window began before t_start are left out (they mostly show idle or earlier load); skip_s is the window of a reading
    that does not give its own. They are left out only when at least min_keep readings remain; otherwise all are kept
    and skipped is 0."""
    inside = [x for x in samples if t_start <= x["t"] <= t_end and x.get("cpu_pct") is not None]
    steady = [x for x in inside if reading_start(x, skip_s) >= t_start]
    if skip_s and len(steady) >= min_keep and len(steady) < len(inside):
        return steady, len(inside) - len(steady)
    return inside, 0


def in_a_pause(x, pauses, lag_s):
    """Whether a reading covers part of a pause: taken after the pause began, and averaging from before it ended. A
    reading with its own window (metrics-server) covers exactly that; otherwise it is taken to cover lag_s."""
    began = x["t"] - x["window_s"] if x.get("window_s") else x["t"] - lag_s
    return any(start < x["t"] and began <= end for start, end in pauses)


def without_pauses(samples, pauses, lag_s):
    """Collector samples without those covering a pause between repeated main runs. pauses: [(start, end)] on the
    samples' clock. A reading covers the interval before it, so readings up to lag_s after a pause are left out too
    (or, for a reading that gives its own window, those whose window reaches into the pause)."""
    return [x for x in samples if not in_a_pause(x, pauses, lag_s)]


def pauses_to_leave_out(samples, t_start, t_end, pauses, lag_s, min_keep=2, window_s=0.0):
    """The pauses between repeated runs, if leaving their readings out still keeps min_keep readings of one node
    between t_start and t_end (readings whose window began before t_start not counted; window_s for one that gives
    none); otherwise none."""
    per_node = {}
    for x in without_pauses(samples, pauses, lag_s):
        if t_start <= x["t"] <= t_end and reading_start(x, window_s) >= t_start:
            per_node[x["node"]] = per_node.get(x["node"], 0) + 1
    return list(pauses) if max(per_node.values(), default=0) >= min_keep else []


def main_run_gaps(samples, t_start, t_end, pauses, lag_s):
    """The intervals whose readings are left out of the main run's figures: the pauses between repeats and the start
    of the run, whose first reading mostly covers what happened before it (often the last ramp step). The start is
    left out even when that leaves too few readings to show (F16): a figure from a reading that began before the run
    is not shown as the run's. samples, t_end: kept for callers."""
    return list(pauses) + [(t_start - 0.001, t_start)]


def step_node_cpu(samples, t_start, t_end, window_s=0):
    """Measured node CPU during one ramp step: dict(avg, peak, samples) or None. With several nodes, the busiest
    node's average is reported. samples: collector samples (t, node, cpu_pct).

    window_s: how long a reading averages before its timestamp, for a reading that does not give its own window
    (metrics-server gives one per reading, F14). A reading is settled when that whole window lies inside the step. Settled readings are used when there are any; otherwise all readings are, and the
    result says settled=False: it includes earlier load, so a low figure proves nothing."""
    if t_start is None or t_end is None:
        return None
    inside = [s for s in samples if t_start <= s["t"] <= t_end and s.get("cpu_pct") is not None]
    full = [s for s in inside if reading_start(s, window_s) >= t_start]
    per_node = {}
    for s in full or inside:
        per_node.setdefault(s["node"], []).append(s["cpu_pct"])
    if not per_node:
        return None
    node = max(per_node, key=lambda n: sum(per_node[n]) / len(per_node[n]))
    vals = per_node[node]
    return {"avg": sum(vals) / len(vals), "peak": max(vals), "samples": len(vals), "settled": bool(full)}


def infer_utilization(ramp, main_rps, cores, main_concurrency=None):
    """Estimate CPU% via the utilization law U = X * S / cores.

    ramp: list of dicts(concurrency, rps, latency_ms) ordered by concurrency; the
    first step (concurrency 1) gives the service time S. Returns dict or None.
    Estimates are NOT clamped: above 100 means S includes non-CPU time (network, connection setup)
    or the real core count is higher.
    - cpu_pct_at_peak uses the peak ramp throughput (the node is busiest there) and is the meaningful one.
    - cpu_pct_estimate uses the main run's throughput; main_beyond_knee marks a main run at a concurrency past
      the knee, whose throughput may be degraded and so understates utilization.
    - implied_cpu_ms_per_request assumes the node is saturated at the plateau (cores / max_rps).
    """
    steps = [r for r in ramp if r.get("rps") and r.get("latency_ms")]
    if not steps or steps[0]["concurrency"] != 1:
        return None
    service_s = steps[0]["latency_ms"] / 1000.0
    knee, confirmed = find_knee(steps)
    out = {"service_time_ms": steps[0]["latency_ms"], "saturation_concurrency": knee,
           "saturation_confirmed": confirmed,
           "cores": cores, "max_rps": max(r["rps"] for r in steps),
           "past_knee": analyze_past_knee(steps, knee),
           "main_beyond_knee": bool(knee and main_concurrency and int(main_concurrency) > knee)}
    if cores:
        out["cpu_pct_at_peak"] = 100.0 * out["max_rps"] * service_s / cores
    if cores and main_rps:
        out["cpu_pct_estimate"] = 100.0 * main_rps * service_s / cores
    if cores and knee:
        out["implied_cpu_ms_per_request"] = 1000.0 * cores / out["max_rps"]
    return out
