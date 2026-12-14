"""A simulated API node for running the whole macro without a network, a cluster or waiting.

The test defines how the server and node behave, so it knows the truth the report must state. Nothing here uses the
plugin's constants or statistics: the timing of CPU readings and the percentiles are worked out independently.

What is faked, at the lowest practical level so the plugin's own parsing and statistics still run:
  clock                   time.time / time.sleep are virtual, so 60 s steps take no time
  Python generator        benchmark_loadgen._run (returns request records)
  vegeta and Apache Bench subprocess.run (returns vegeta's JSON lines, or ab's text and CSV)
  collectors              CPU readings computed from the load timeline, when they are read
"""
import base64
import json
import logging
import os
import random
import statistics
import subprocess
import sys
import types
from collections import namedtuple
from datetime import datetime, timezone

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "python-lib"))
sys.path.insert(0, os.path.join(ROOT, "python-runnables", "ab-benchmarking"))
for _m in ("dataiku", "dataiku.runnables"):
    sys.modules.setdefault(_m, types.ModuleType(_m))
sys.modules["dataiku.runnables"].Runnable = object

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.axes  # noqa: E402
import matplotlib.figure  # noqa: E402
import matplotlib.pyplot  # noqa: E402,F401

import benchmark_collectors as bc  # noqa: E402
import benchmark_loadgen as lg  # noqa: E402
import runnable  # noqa: E402

IDLE_CPU = 2.0
GEN_CPU_SHARE = 0.1                 # the load generator is never the limit unless a test says so
SSH_SPAN_S = 1.0                    # an SSH reading is the average of the previous second, one per second
K8S_SPAN_S = 15.0                   # a metrics-server reading averages the previous 15 s ...
K8S_EVERY_S = (13.0, 20.0)          # ... a new one every 13 to 20 s ...
K8S_PUBLISH_DELAY_S = (3.0, 12.0)   # ... and it can be read this long after its timestamp
MEM_USED_MB, MEM_TOTAL_MB = 1000.0, 4000.0


class Server(object):
    """How the API node behaves. By default throughput grows with concurrency up to `knee`, then stays at `capacity`,
    and CPU follows throughput. Everything else is switched on per scenario.

    rps_at, cpu_at     {concurrency: value} overrides, for collapses, stalls and noisy curves
    failures           callable(load number, requests) -> how many of them fail
    failing            callable(concurrency, requests) -> how many of them fail
    error, error_body  what a failed request gets back: an HTTP status, "timeout", or "reset": the connection is
                       reset, and the error names its own local port (phase 9 SSH vegeta run, F28)
    tail               (share of requests, extra ms): requests that lose that long before being served
    straggler_s        a timed run's last response arrives this long after the deadline
    nodes              one CPU factor per host or pod (1.0 = does the full load)
    cpu_limit          False: Kubernetes pods without a CPU limit or request
    generator_cpu      share of its CPU budget the load generator uses
    collector_errors   warnings the collector collected without failing
    metrics_every      (min, max) seconds between metrics-server readings, when it is slower than usual
    processing_s       how long the generator takes to process its results after the load ends (the node is idle)
    window             (min, max) seconds a metrics-server reading averages over, when it is not the usual 15 s
    fast_at            {concurrency: (share, factor)}: that share of requests takes `factor` times as long, so the
                       response times fall into two groups (phase 9 Kubernetes run, F27)
    """

    def __init__(self, capacity=100.0, knee=4, full_cpu=99.0, failures=None, failing=None, rps_at=None, cpu_at=None,
                 error=503, error_body='{"message": "Request queue is full"}', tail=None, straggler_s=0.0,
                 nodes=(1.0,), cpu_limit=True, generator_cpu=GEN_CPU_SHARE, collector_errors=(), metrics_every=None,
                 processing_s=0.0, window=None, fast_at=None):
        self.capacity, self.knee, self.full_cpu = float(capacity), knee, full_cpu
        self.failures, self.failing, self.error, self.error_body = failures, failing, error, error_body
        self.rps_at, self.cpu_at, self.tail, self.straggler_s = rps_at or {}, cpu_at or {}, tail, straggler_s
        self.nodes, self.cpu_limit, self.generator_cpu = nodes, cpu_limit, generator_cpu
        self.collector_errors = list(collector_errors)
        self.metrics_every = metrics_every or K8S_EVERY_S
        self.processing_s, self.window = processing_s, window
        self.fast_at = fast_at or {}

    def rps(self, concurrency):
        if concurrency in self.rps_at:
            return float(self.rps_at[concurrency])
        return self.capacity * min(concurrency, self.knee) / self.knee

    def cpu(self, rps, concurrency=None):
        if concurrency in self.cpu_at:
            return float(self.cpu_at[concurrency])
        return IDLE_CPU + (self.full_cpu - IDLE_CPU) * min(1.0, rps / self.capacity)


# one load the generator sent: what really happened
# served: successful responses per second (an open loop's table shows it, F29)
Load = namedtuple("Load", "start end concurrency rate total failed rps latency_ms p50 p95 p99 cpu served")

def _percentiles(values):
    if len(values) < 2:
        v = values[0] if values else None
        return v, v, v
    cuts = statistics.quantiles(values, n=100, method="inclusive")
    return cuts[49], cuts[94], cuts[98]


def node_cpu(cpu, factor):
    return IDLE_CPU + (cpu - IDLE_CPU) * factor


class World(object):
    def __init__(self, server=None, mode="none", seed=0):
        self.server = server or Server()
        self.mode = mode
        self.now = self.t0 = 1_800_000_000.0
        self.loads = []
        self.plots = []        # (x, y) of every line drawn
        self._rng = random.Random(seed)
        self._phase = self._rng.random()
        self._k8s = []         # (timestamp, readable from)
        every = self.server.metrics_every
        t = self.t0 - 40.0 + self._phase * every[1]
        while t < self.t0 + 3000.0:
            self._k8s.append((t, t + self._rng.uniform(*K8S_PUBLISH_DELAY_S)))
            t += self._rng.uniform(*every)
        spans = random.Random(seed + 1)   # apart from the timestamps, which stay where they were
        self._spans = {t: spans.uniform(*self.server.window) if self.server.window else K8S_SPAN_S for t, _ in self._k8s}
        self._cpu_time = 0.0   # CPU used by the load generator
        self._ab_files = {}

    # -- clock ------------------------------------------------------------
    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += max(0.0, seconds)

    # -- node -------------------------------------------------------------
    def true_cpu(self, a, b, factor=1.0):
        """Average CPU between two moments of a node doing `factor` of the load."""
        busy = [(max(a, l.start), min(b, l.end), l.cpu) for l in self.loads if l.end > a and l.start < b]
        covered = sum(e - s for s, e, _ in busy)
        average = (sum((e - s) * c for s, e, c in busy) + (b - a - covered) * IDLE_CPU) / (b - a)
        return node_cpu(average, factor)

    def readings(self, until):
        """(timestamp, span) of every CPU reading a collector could have seen by `until`."""
        if self.mode == "ssh":
            first = self.t0 + 0.05 + self._phase * 0.9 + SSH_SPAN_S
            return [(first + k, SSH_SPAN_S) for k in range(int(max(0.0, until - first)) + 1) if first + k <= until]
        return [(t, self._spans[t]) for t, readable in self._k8s if readable <= until and t >= self.t0 - K8S_EVERY_S[1]]

    # -- load -------------------------------------------------------------
    def send(self, concurrency=None, rate=None, requests=None, seconds=None, min_seconds=None):
        """Apply one load to the server and return (records, wall seconds). Records: (latency_ms, ok)."""
        server = self.server
        rps = min(rate, server.capacity) if rate else server.rps(concurrency)
        base = 1000.0 * (server.knee if rate else concurrency) / rps   # Little's law
        done = None   # requests finished within a timed run's window
        if seconds and base / 1000.0 > seconds:   # slower than the run: one request per worker, none done in time
            total, wall, done = int(concurrency or 1), base / 1000.0, 0
        elif seconds:
            total, wall = int(round((rate or rps) * seconds)), float(seconds)
        else:
            total = max(requests, int(round(rps * (min_seconds or 0))))
            wall = total / rps
        overload = max(0, total - int(round(rps * wall))) if rate and rate > server.capacity else 0
        failed = overload + (server.failures(len(self.loads), total) if server.failures else 0)
        failed += server.failing(concurrency, total) if server.failing else 0
        failed = min(total, failed)
        latencies = [base * (0.8 + 0.4 * (i % 101) / 100.0) for i in range(total)]
        if concurrency in server.fast_at:
            share, factor = server.fast_at[concurrency]
            latencies = [ms * factor if i % 10 < share * 10 else ms for i, ms in enumerate(latencies)]
        if server.tail:
            share, extra = server.tail
            every = max(1, int(round(1.0 / share)))
            latencies = [ms + (extra if i % every == every - 1 else 0.0) for i, ms in enumerate(latencies)]
        records = [(latencies[i], i >= failed) for i in range(total)]
        good = [ms for ms, ok in records if ok]
        p50, p95, p99 = _percentiles(good)
        true_rps = rate or rps
        self.loads.append(Load(self.now, self.now + wall, concurrency, rate, total, failed, true_rps,
                               sum(good) / len(good) if good else None, p50, p95, p99, server.cpu(rps, concurrency),
                               (total - failed) / wall if wall else None))
        straggle = server.straggler_s if seconds and done is None else 0.0
        self.now += wall + straggle
        self._cpu_time += wall * server.generator_cpu
        return records, wall

    def _error_label(self, i=0):
        if self.server.error == "reset":   # stands for any error named differently each time, to show the cap (F28)
            return "ClientOSError on port %d" % (32768 + i)
        return "timeout" if self.server.error == "timeout" else "HTTP %d" % self.server.error

    # -- Python generator --------------------------------------------------
    async def python_run(self, url, body, n, concurrency, api_key, timeout_s, keep_alive, duration_s=None,
                         verify_ssl=True, abort=None, min_duration_s=None):
        records, wall = self.send(concurrency=concurrency, requests=n, seconds=duration_s, min_seconds=min_duration_s)
        body = None if self.server.error in ("timeout", "reset") else self.server.error_body
        out = [{"latency_ms": ms, "ok": ok, "error": None if ok else self._error_label(i),
                "body": None if ok else body, "end": 0.0} for i, (ms, ok) in enumerate(records)]
        load = self.loads[-1]
        # like the real generator: a timed run's throughput counts what finished inside the window
        window = (load.total if wall <= duration_s else 0, duration_s) if duration_s else None
        slow = self.server.straggler_s if duration_s else 0.0
        return out, wall + slow, [1.0] * 100, window

    # -- vegeta and Apache Bench -------------------------------------------
    def subprocess_run(self, args, **kwargs):
        def flag(name):
            return next((a.split("=", 1)[1] for a in args if a.startswith(name + "=")), None)
        if args[0] == "ab":
            return self._ab(args)
        if args[1] == "attack":
            rate = float(flag("-rate")) or None
            workers = None if rate else int(flag("-max-workers"))
            start = self.now
            records, wall = self.send(concurrency=workers, rate=rate, seconds=float(flag("-duration").rstrip("s")))
            self._attack = (start, records, wall, workers is not None)
            self._cpu_time += wall * self.server.generator_cpu * 7   # vegeta's budget is all 8 cores, not one
            return subprocess.CompletedProcess(args, 0, b"", b"")
        self.now += self.server.processing_s
        return subprocess.CompletedProcess(args, 0, self._vegeta_json().encode(), b"")

    def _vegeta_json(self):
        start, records, wall, closed = self._attack
        straggle = self.server.straggler_s
        gap = (wall - records[-1][0] / 1000.0) / max(1, len(records) - 1)   # the last response ends the attack
        lines = []
        for i, (ms, ok) in enumerate(records):
            at = start + i * gap
            if closed and ms / 1000.0 <= wall:   # a worker sends its next request only once the last one is back: one
                at = min(at, start + wall - ms / 1000.0)   # that fits in the attack is not still out at its end
            stamp = datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")
            if straggle and i == len(records) - 1:
                ms += straggle * 1000.0
            if ok:
                code, error = 200, ""
            elif self.server.error == "timeout":
                code, error = 0, "timeout"
            elif self.server.error == "reset":   # as Go names it: each connection by its own local port (F28)
                code, error = 0, ('Post "http://127.0.0.1:9/predict": read tcp 10.0.0.1:%d->10.0.0.2:13000: read: '
                                  'connection reset by peer' % (32768 + i % 28000))
            else:
                code, error = self.server.error, "%d error" % self.server.error
            line = {"code": code, "error": error, "latency": int(ms * 1e6), "timestamp": stamp}
            if not ok and code:
                line["body"] = base64.b64encode(self.server.error_body.encode()).decode()
            lines.append(json.dumps(line))
        return "\n".join(lines)

    def _ab(self, args):
        def value(name):
            return args[args.index(name) + 1] if name in args else None
        c = int(value("-c"))
        records, wall = self.send(concurrency=c, requests=int(value("-n") or 0),
                                  seconds=float(value("-t")) if "-t" in args else None)
        load = self.loads[-1]
        every = sorted(ms for ms, _ in records)   # ab times failed requests too
        pct = lambda p: int(round(every[min(len(every) - 1, int(len(every) * p / 100.0))]))
        lines = ["Concurrency Level:      %d" % c,
                 "Time taken for tests:   %.3f seconds" % wall,
                 "Complete requests:      %d" % load.total,
                 "Failed requests:        0"]
        if load.failed:
            lines.append("Non-2xx responses:      %d" % load.failed)
        if "-k" in args:
            lines.append("Keep-Alive requests:    %d" % load.total)
        lines += ["Requests per second:    %.2f [#/sec] (mean)" % (load.total / wall),
                  "Time per request:       %.3f [ms] (mean)" % (1000.0 * c * wall / load.total),
                  "Time per request:       %.3f [ms] (mean, across all concurrent requests)" % (1000.0 * wall / load.total),
                  "", "Connection Times (ms)", "              min  mean[+/-sd] median   max",
                  "Total:        %5d %5d %5.1f %6d %7d" % (pct(0), int(round(sum(every) / len(every))), 0.0, pct(50),
                                                             pct(100)),
                  "", "Percentage of the requests served within a certain time (ms)"]
        lines += ["  %d%%    %d" % (p, pct(p)) for p in (50, 66, 75, 80, 90, 95, 98, 99)]
        lines.append(" 100%%    %d (longest request)" % pct(100))
        if value("-e"):
            with open(value("-e"), "w") as f:
                f.write("Percentage served,Time in ms\n" + "".join("%d,%.3f\n" % (p, pct(p)) for p in range(100)))
        return subprocess.CompletedProcess(args, 0, ("\n".join(lines) + "\n").encode(), b"")


class SimCollector(bc.Collector):
    """Stands in for the SSH or Kubernetes collector: readings follow the load, without a polling thread."""

    def __init__(self, world):
        self.world, self.stopped_at = world, None
        bc.Collector.__init__(self)
        self.label = "sim:" + world.mode
        kube = world.mode == "kubernetes"
        self.nodes = [("%s-%d" % ("pod" if kube else "node", i + 1), f) for i, f in enumerate(world.server.nodes)]
        self.has_cpu_limit = kube and world.server.cpu_limit
        # like the real collectors: SSH reports a host's cores, Kubernetes the pods' limits added up
        self.cores = (2.0 * len(self.nodes) if self.has_cpu_limit else None) if kube else 2.0
        self.pod_cores = [2.0] * len(self.nodes) if kube and self.has_cpu_limit else None
        self.errors = list(world.server.collector_errors)

    def start(self, t0=None):
        self._t0 = t0

    def stop(self):
        if self.stopped_at is None:
            self.stopped_at = self.world.now
        return self.samples

    @property
    def samples(self):
        if self._t0 is None:
            return []
        until = self.stopped_at if self.stopped_at is not None else self.world.now
        kube = self.world.mode == "kubernetes"   # metrics-server gives each reading's window; SSH readings do not
        return [dict({"t": t - self._t0, "node": node, "cpu_pct": self.world.true_cpu(t - span, t, factor),
                      "mem_used_mb": MEM_USED_MB, "mem_total_mb": MEM_TOTAL_MB}, **({"window_s": span} if kube else {}))
                for t, span in self.world.readings(until) for node, factor in self.nodes]

    @samples.setter
    def samples(self, value):   # Collector.__init__ assigns an empty list
        pass

    def limits_text(self):
        if not self.has_cpu_limit:
            return None
        return "CPU 2 cores per pod (%d pod; the limit)" % len(self.nodes)


def config(generator="python", mode="none", ramp=True, **extra):
    """A form configuration: the form's own defaults, with a main run long enough for SSH readings."""
    cfg = {"url": "http://127.0.0.1:9", "service": "s", "endpoint": "e", "endpoint_type": "prediction",
           "post_variables": '{"features": {}}', "load_generator": generator, "collector": mode,
           "infer_utilization": ramp, "num_requests": 3000, "concurrency": 8}
    if mode == "ssh":
        cfg["ssh_hosts"] = "node-1"
    cfg.update(extra)
    return cfg


Run = namedtuple("Run", "html log config world main ramp")


def run_macro(monkeypatch, tmp_path, caplog, cfg, server=None, seed=0):
    """Run the real macro against a simulated node. Returns the report, the log and the truth."""
    world = World(server, cfg.get("collector", "none"), seed)
    clock = types.SimpleNamespace(perf_counter=world.time, process_time=lambda: world._cpu_time, time=world.time,
                                  sleep=world.sleep)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("time.time", world.time)
    monkeypatch.setattr("time.sleep", world.sleep)
    monkeypatch.setattr(lg, "time", clock)
    monkeypatch.setattr(lg, "_run", world.python_run)
    summarize = lg.summarize

    def slow_summarize(records, wall, mode, **kwargs):
        if kwargs.get("generator", "python") == "python":   # vegeta's processing time passes in 'encode'
            world.sleep(world.server.processing_s)
        return summarize(records, wall, mode, **kwargs)

    monkeypatch.setattr(lg, "summarize", slow_summarize)
    monkeypatch.setattr(lg, "subprocess", types.SimpleNamespace(run=world.subprocess_run, PIPE=subprocess.PIPE))
    monkeypatch.setattr(lg, "_children_cpu_s", lambda: world._cpu_time)
    monkeypatch.setattr(lg, "find_vegeta", lambda path=None: "vegeta")
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr("platform.node", lambda: "dss-host")
    monkeypatch.setattr("os.cpu_count", lambda: 8)
    monkeypatch.setattr(bc, "tcp_retransmits", lambda: None)
    real_plot = matplotlib.axes.Axes.plot

    def plot(ax, *args, **kwargs):
        if len(args) >= 2:
            world.plots.append((list(args[0]), list(args[1])))
        return real_plot(ax, *args, **kwargs)
    monkeypatch.setattr(matplotlib.axes.Axes, "plot", plot)
    # drawing the pictures is covered elsewhere and would dominate the run time
    monkeypatch.setattr(matplotlib.figure.Figure, "savefig", lambda self, buf, **kw: buf.write(b"png"))

    macro = runnable.MyRunnable.__new__(runnable.MyRunnable)
    macro.config, macro.project_key = cfg, None
    macro._build_collectors = lambda _: [SimCollector(world)] if world.mode != "none" else []
    caplog.set_level(logging.INFO)
    caplog.clear()
    html = macro.run(lambda *_: None)

    repeats = int(cfg.get("repeat_runs") or 1) if cfg["load_generator"] == "vegeta" else 1
    main = world.loads[-repeats:]
    ramp = world.loads[1:-repeats] if cfg.get("infer_utilization", True) else []   # the first load is the warm-up
    return Run(html, caplog.text, cfg, world, main, ramp)
