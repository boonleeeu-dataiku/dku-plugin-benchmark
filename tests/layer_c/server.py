"""Layer C test server: answers the API node's predict URL and records every request in its own log.

Standard library only, so it runs unchanged in the SSH container and in the `kind` pod. Its log and its CPU counters
are the truth the Layer C checks compare the real generators and collectors with (tests/TEST_PLAN.md, phase 6).

Behaviour is set at run time with POST /_config (JSON, see DEFAULTS):
  cost_ms       CPU each request burns in a busy loop (thread CPU time, so it is the same whatever else runs)
  delay_ms      wall time each request then waits (sleep), on top of the CPU cost
  workers       requests processed at once; the others wait for a free worker
  queue         requests that may wait; one more is answered at once with 503 "Request queue is full".
                None: no limit
  stall_every   every Nth request (1 = all) also waits stall_ms ...
  stall_ms      ... so a generator's timeout can be checked
  http10        answer as HTTP/1.0 with no Content-Length and close the connection, as some servers do
  tag           copied into every log line, to tell the phases of a test apart

Admin endpoints (never logged, never queued):
  GET  /_log?after=N   log lines with seq > N, as JSON lines
  GET  /_stats         time, process CPU and the container's cgroup CPU counter
  POST /_config        merge the JSON body into the behaviour; returns the result
  POST /_burn          {"cores": k, "seconds": s}: k child processes each busy-loop one core for s seconds
  POST /_reset         clear the log

Run: python server.py --port 8080 [--tls-port 8443 --cert c.pem --key k.pem]
"""
import argparse
import json
import os
import resource
import socket
import ssl
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

DEFAULTS = {"cost_ms": 0.0, "delay_ms": 0.0, "workers": 64, "queue": None, "stall_every": 0, "stall_ms": 0.0,
            "http10": False, "tag": ""}
QUEUE_FULL_BODY = b'{"message": "Request queue is full"}'
PREDICT = json.dumps({"result": {"prediction": "1", "probas": {"0": 0.25, "1": 0.75}, "ignored": False},
                      "timing": {"preProcessing": 10, "wait": 0, "prediction": 120, "postProcessing": 5},
                      "apiContext": {"serviceId": "svc", "endpointId": "ep", "serviceGeneration": "v1"}}).encode()

_lock = threading.Lock()
_slots = threading.Condition(_lock)
_cfg = dict(DEFAULTS)
_log = []
_seq = [0]
_conn_seq = [0]
_inflight = [0]   # admitted: processing or waiting for a worker
_active = [0]     # processing


def _cgroup_usage_s():
    """CPU seconds used by this container's cgroup (v2, then v1), or None."""
    try:
        with open("/sys/fs/cgroup/cpu.stat") as f:
            for line in f:
                if line.startswith("usage_usec "):
                    return int(line.split()[1]) / 1e6
    except OSError:
        pass
    try:
        with open("/sys/fs/cgroup/cpuacct/cpuacct.usage") as f:
            return int(f.read()) / 1e9
    except OSError:
        return None


def _busy(cost_s):
    end = time.thread_time() + cost_s
    while time.thread_time() < end:
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"   # keeps connections open for HTTP/1.1, and for HTTP/1.0 with Connection: keep-alive

    def setup(self):
        BaseHTTPRequestHandler.setup(self)
        with _lock:
            _conn_seq[0] += 1
            self.conn_id = _conn_seq[0]
        self.conn_req = 0

    def log_message(self, fmt, *args):   # the JSON log is the record; keep stderr quiet
        pass

    def _send(self, status, body, ctype="application/json", http10=False):
        if http10:
            self.wfile.write(("HTTP/1.0 %d %s\r\nContent-Type: %s\r\n\r\n" % (
                status, self.responses.get(status, ("",))[0], ctype)).encode() + body)
            self.wfile.flush()
            self.close_connection = True
            return
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if not self.close_connection and self.request_version == "HTTP/1.0":
            self.send_header("Connection", "keep-alive")   # ab -k counts a keep-alive request only when it sees this
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    # -- admin ---------------------------------------------------------------
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/_log":
            after = int(parse_qs(u.query).get("after", ["0"])[0])
            with _lock:
                lines = [json.dumps(r) for r in _log if r["seq"] > after]
            return self._send(200, ("\n".join(lines) + ("\n" if lines else "")).encode(), "application/x-ndjson")
        if u.path == "/_stats":
            ch = resource.getrusage(resource.RUSAGE_CHILDREN)
            return self._send(200, json.dumps({
                "time": time.time(), "process_cpu_s": time.process_time(),
                "children_cpu_s": ch.ru_utime + ch.ru_stime, "cgroup_cpu_s": _cgroup_usage_s(),
                "cpus": os.cpu_count(), "seq": _seq[0], "inflight": _inflight[0], "config": _cfg}).encode())
        return self._predict_or_404(b"")

    def do_POST(self):
        u = urlparse(self.path)
        body = self._body()
        if u.path == "/_config":
            with _lock:
                _cfg.update(json.loads(body or b"{}"))
                _slots.notify_all()
                out = dict(_cfg)
            return self._send(200, json.dumps(out).encode())
        if u.path == "/_reset":
            with _lock:
                del _log[:]
                _cfg.clear()
                _cfg.update(DEFAULTS)
            return self._send(200, b"{}")
        if u.path == "/_burn":
            req = json.loads(body or b"{}")
            code = "import time\nend = time.time() + %f\nwhile time.time() < end: pass\n" % float(req["seconds"])
            procs = [subprocess.Popen([sys.executable, "-c", code]) for _ in range(int(req["cores"]))]
            threading.Thread(target=lambda: [p.wait() for p in procs], daemon=True).start()
            return self._send(200, json.dumps({"started": time.time(), "pids": [p.pid for p in procs]}).encode())
        return self._predict_or_404(body)

    # -- the API node ----------------------------------------------------------
    def _predict_or_404(self, body):
        t_start = time.time()
        self.conn_req += 1
        with _lock:
            cfg = dict(_cfg)
            _seq[0] += 1
            seq = _seq[0]
        rec = {"seq": seq, "tag": cfg["tag"], "conn": self.conn_id, "conn_req": self.conn_req,
               "method": self.command, "path": urlparse(self.path).path, "version": self.request_version,
               "auth": self.headers.get("Authorization"), "conn_hdr": self.headers.get("Connection"),
               "body_len": len(body), "t_start": t_start}
        if not self.path.startswith("/public/api/v1/"):
            status, out = 404, b'{"message": "not found"}'
        else:
            with _lock:
                full = cfg["queue"] is not None and _inflight[0] >= int(cfg["workers"]) + int(cfg["queue"])
                if not full:
                    _inflight[0] += 1
                    while _active[0] >= int(_cfg["workers"]):
                        _slots.wait()
                    _active[0] += 1
            if full:
                status, out = 503, QUEUE_FULL_BODY
            else:
                try:
                    rec["t_work"] = time.time()
                    _busy(float(cfg["cost_ms"]) / 1000.0)
                    wait = float(cfg["delay_ms"])
                    if cfg["stall_every"] and seq % int(cfg["stall_every"]) == 0:
                        wait += float(cfg["stall_ms"])
                        rec["stalled"] = True
                    if wait:
                        time.sleep(wait / 1000.0)
                finally:
                    with _lock:
                        _active[0] -= 1
                        _inflight[0] -= 1
                        _slots.notify()
                status, out = 200, PREDICT
        rec["status"] = status
        rec["t_done"] = time.time()
        try:
            self._send(status, out, http10=bool(cfg["http10"]))
            rec["sent"] = True
        except (BrokenPipeError, ConnectionResetError, socket.timeout, ssl.SSLError) as e:
            rec["sent"] = False   # the client gave up (its timeout) before the answer
            rec["send_error"] = type(e).__name__
            self.close_connection = True
        rec["keepalive"] = not self.close_connection
        rec["t_end"] = time.time()
        with _lock:
            _log.append(rec)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 1024   # listen backlog: queueing is the server's own business, not the kernel's


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--tls-port", type=int)
    p.add_argument("--cert")
    p.add_argument("--key")
    a = p.parse_args()
    servers = [Server(("0.0.0.0", a.port), Handler)]
    if a.tls_port:
        tls = Server(("0.0.0.0", a.tls_port), Handler)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(a.cert, a.key)
        tls.socket = ctx.wrap_socket(tls.socket, server_side=True)
        servers.append(tls)
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print("layer-c server on %s" % ", ".join(str(s.server_address[1]) for s in servers), flush=True)
    servers[0].serve_forever()


if __name__ == "__main__":
    main()
