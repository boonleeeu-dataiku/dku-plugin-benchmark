"""Pure-Python asyncio load generator (no external binary needed), plus the vegeta and Apache Bench runners.

The Python generator is closed loop only: `concurrency` workers, each sends its next request as soon as the
previous one completes (same model as Apache Bench). Open loop (a fixed request rate) is vegeta only.

aiohttp is imported lazily so the statistics helpers can be unit-tested without it.
"""
import asyncio
import base64
import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime

import benchmark_format as bf

# Generator is considered saturated above this share of its CPU budget (one core for the single-threaded
# python generator, all cores for vegeta) or when its event loop wakes up this late. The lag limit is generous on
# purpose: a few ms of lag is ordinary OS scheduling jitter on a busy host and says nothing about saturation.
GENERATOR_CPU_WARN_PCT = 80.0
LOOP_LAG_WARN_MS = 20.0
LOOP_PROBE_INTERVAL_S = 0.005


# --------------------------------------------------------------------------
# Pure statistics (unit-tested)
# --------------------------------------------------------------------------

ERROR_BODY_LIMIT = 500
ERROR_LABEL_LIMIT = 100   # characters of an error's name
ERROR_KINDS_KEPT = 10     # a result keeps this many kinds of error, the most frequent; the rest are counted together


def percentile(sorted_values, p):
    """Linear-interpolated percentile (0-100) of an already sorted list."""
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (k - lo)


def generator_load(cpu_s, wall_s, cpu_budget_cores=1.0, loop_lag_p99_ms=None):
    """Was the load generator itself too busy? cpu_s: CPU seconds it used while wall_s elapsed.

    Returns dict(generator_cpu_pct = % of its CPU budget used, loop_lag_p99_ms, generator_bound).
    """
    pct = (100.0 * cpu_s / (wall_s * cpu_budget_cores)) if wall_s and wall_s > 0 and cpu_budget_cores else None
    bound = bool((pct is not None and pct > GENERATOR_CPU_WARN_PCT)
                 or (loop_lag_p99_ms is not None and loop_lag_p99_ms > LOOP_LAG_WARN_MS))
    return {"generator_cpu_pct": pct, "loop_lag_p99_ms": loop_lag_p99_ms, "generator_bound": bound}


def summarize(records, wall_s, mode, concurrency=None, target_rate=None, generator="python", gen_load=None):
    """records: list of dicts(latency_ms, ok, error[, body]).

    Latency stats use successful requests only; failures are counted separately.
    """
    total = len(records)
    ok = [r for r in records if r["ok"]]
    errors = {}
    error_samples = {}  # first response body seen for each error label
    for r in records:
        if not r["ok"]:
            errors[r["error"]] = errors.get(r["error"], 0) + 1
            if r.get("body") and r["error"] not in error_samples:
                error_samples[r["error"]] = r["body"]
    errors = _keep_frequent(errors)
    error_samples = {k: v for k, v in error_samples.items() if k in errors}
    lat = sorted(r["latency_ms"] for r in ok)
    out = {
        "generator": generator,
        "mode": mode,
        "total": total,
        "failed": total - len(ok),
        "errors": errors,
        "error_samples": error_samples,
        "wall_s": wall_s,
        "rps": (total / wall_s) if wall_s > 0 else None,
        "concurrency": concurrency,
        "target_rate": target_rate,
        "latency_ms": (sum(lat) / len(lat)) if lat else None,
        "min_ms": lat[0] if lat else None,
        "max_ms": lat[-1] if lat else None,
        "percentiles_ms": {p: percentile(lat, p) for p in (50, 75, 90, 95, 99, 99.9)},
        "sorted_latencies_ms": lat,
    }
    out.update(gen_load or {"generator_cpu_pct": None, "loop_lag_p99_ms": None, "generator_bound": False})
    return out


def _keep_frequent(errors, keep=ERROR_KINDS_KEPT):
    """{label: count} -> the `keep` most frequent labels, and the others counted together under one label (F28: an
    error named after its connection made one kind per connection, and a report of tens of thousands of lines)."""
    if len(errors) <= keep + 1:
        return errors
    ranked = sorted(errors.items(), key=lambda kv: (-kv[1], str(kv[0])))
    rest = ranked[keep:]
    out = dict(ranked[:keep])
    out["%s other kinds of error" % bf.count(len(rest))] = sum(v for _, v in rest)
    return out


# --------------------------------------------------------------------------
# Load generation
# --------------------------------------------------------------------------

def _body_snippet(raw, limit=ERROR_BODY_LIMIT):
    """Response body (bytes) -> short printable text for error reports."""
    if not raw:
        return None
    text = raw.decode("utf-8", errors="replace").strip()
    return (text[:limit] + "...") if len(text) > limit else (text or None)


async def _one_request(session, url, body, headers, records):
    start = time.perf_counter()
    ok, error, err_body = True, None, None
    try:
        async with session.post(url, data=body, headers=headers) as resp:
            raw = await resp.read()
            if resp.status >= 300:
                ok, error = False, "HTTP %d" % resp.status
                err_body = _body_snippet(raw)
    except asyncio.TimeoutError:
        ok, error = False, "timeout"
    except Exception as e:  # connection reset, refused, ...
        ok, error = False, type(e).__name__
    end = time.perf_counter()
    records.append({"latency_ms": (end - start) * 1000.0,
                    "ok": ok, "error": error, "body": err_body, "end": end})


async def _run(url, body, n, concurrency, api_key, timeout_s, keep_alive, duration_s=None, verify_ssl=True, abort=None,
               min_duration_s=None):
    import aiohttp

    headers = {"Content-Type": "application/json"}
    if api_key:  # same as ab -A key: (API key as basic-auth user, empty password)
        headers["Authorization"] = "Basic " + base64.b64encode((api_key + ":").encode("utf-8")).decode("ascii")
    limit = max(1, int(concurrency))
    # ssl=False skips certificate verification (self-signed / internal CA); None keeps aiohttp's default (verify)
    connector = aiohttp.TCPConnector(limit=limit, force_close=not keep_alive, ssl=None if verify_ssl else False)
    timeout = aiohttp.ClientTimeout(total=timeout_s)
    records = []
    lags = []

    async def probe():  # how late does the event loop wake a tiny periodic task? (client-side overload)
        while True:
            t = time.perf_counter()
            await asyncio.sleep(LOOP_PROBE_INTERVAL_S)
            lags.append((time.perf_counter() - t - LOOP_PROBE_INTERVAL_S) * 1000.0)

    probe_task = asyncio.ensure_future(probe())
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        t_start = time.perf_counter()
        counter = {"next": 0}
        last_start = {"t": None}   # fixed-count run: when the last request was started
        deadline = (t_start + duration_s) if duration_s else None
        keep_until = (t_start + min_duration_s) if (min_duration_s and not duration_s) else None

        def more():
            if abort is not None and abort.is_set():   # the macro stops the run (a requested collector failed)
                return False
            if deadline:
                return time.perf_counter() < deadline
            return counter["next"] < n or (keep_until is not None and time.perf_counter() < keep_until)

        async def worker():
            # duration_s: keep sending until the time is up (n ignored); otherwise send exactly n requests, or with
            # min_duration_s at least n requests and for at least that long
            while more():
                counter["next"] += 1
                if not deadline and counter["next"] == n:
                    last_start["t"] = time.perf_counter()
                await _one_request(session, url, body, headers, records)

        await asyncio.gather(*[worker() for _ in range(max(1, int(concurrency)))])
        wall = time.perf_counter() - t_start
    # Timed run: the workers stop sending at the deadline but wait for their last requests, so wall time includes a
    # drain. Throughput is the requests that finished inside the window divided by the window, which does not
    # understate the rate when a few slow requests drag the drain out.
    window = (sum(1 for r in records if r["end"] <= deadline), duration_s) if deadline else None
    extended = keep_until is not None and counter["next"] > n   # the minimum duration, not the count, ended the run
    if extended:
        window = (sum(1 for r in records if r["end"] <= keep_until), min_duration_s)
    # Fixed-count run: the same idea. After the last request starts, the other workers go idle as they finish, and one
    # straggler (for example a connection that needed SYN retries) can stretch the wall time by tens of seconds.
    # Throughput is the requests that finished before the last one started divided by that time.
    if not deadline and not extended and last_start["t"] is not None and last_start["t"] > t_start:
        done = sum(1 for r in records if r["end"] <= last_start["t"])
        if done:
            window = (done, last_start["t"] - t_start)
    probe_task.cancel()
    return records, wall, sorted(lags), window


def run_load(url, body, n, concurrency, api_key=None, timeout_s=60, keep_alive=False, duration_s=None,
             verify_ssl=True, abort=None, min_duration_s=None):
    """Run the closed-loop load and return the summarize() dict.

    duration_s: run for this many seconds instead of n requests.
    min_duration_s: send n requests, and keep sending until this many seconds have passed.
    abort: optional threading.Event; when set, the workers stop sending (the caller then discards the result).

    keep_alive False (default): a new TCP connection for every request.
    """
    loop = asyncio.new_event_loop()
    cpu0, t0 = time.process_time(), time.perf_counter()
    try:
        records, wall, lags, window = loop.run_until_complete(
            _run(url, body, int(n), concurrency, api_key, timeout_s, keep_alive, duration_s, verify_ssl, abort,
                 min_duration_s))
        load_end = time.time()   # processing the results below takes seconds for a large run
    finally:
        loop.close()
    # process_time covers all threads of this process (a background collector adds a little).
    gen = generator_load(time.process_time() - cpu0, time.perf_counter() - t0, 1.0,
                         percentile(lags, 99) if lags else None)
    out = summarize(records, wall, "closed", concurrency=int(concurrency), gen_load=gen)
    out["load_end"] = load_end
    # A timed run in which not every worker finished a request inside the window measured no throughput there (a
    # server slower than the run, F24): its throughput is every request over the time they took, and it says so.
    timed = bool(duration_s or min_duration_s)
    if timed and window and window[0] < max(1, int(concurrency)):
        out["slower_than_run"] = True
    elif window and window[1] > 0:
        out["rps"] = window[0] / float(window[1])
    return out


# --------------------------------------------------------------------------
# vegeta (external binary, https://github.com/tsenart/vegeta)
# --------------------------------------------------------------------------

def _children_cpu_s():
    """CPU seconds used so far by finished child processes (None where unsupported, e.g. Windows)."""
    try:
        import resource
        u = resource.getrusage(resource.RUSAGE_CHILDREN)
        return u.ru_utime + u.ru_stime
    except ImportError:
        return None


def _ab_failure_message(returncode, stdout, stderr, max_chars=800):
    """Readable error for a failed ab run: exit status plus the tail of what ab printed (stderr first)."""
    shown = (stderr or b"").decode("utf-8", errors="replace").strip()
    if not shown:
        shown = (stdout or b"").decode("utf-8", errors="replace").strip()
    if len(shown) > max_chars:
        shown = "..." + shown[-max_chars:]
    return "Apache Bench (ab) failed with exit status %s.%s" % (
        returncode, (" It reported: " + shown) if shown else " It printed nothing.")


def run_ab(args):
    """Run an Apache Bench command line and return (output text, generator load).

    Generator load is generator_load() of the CPU ab used against one core (ab is single-threaded), or None
    where the CPU of child processes is not available (e.g. Windows). If ab exits with an error, raises
    RuntimeError carrying its exit status and what it printed (ab explains connection and URL problems there).
    """
    cpu0, t0 = _children_cpu_s(), time.perf_counter()
    proc = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    cpu1 = _children_cpu_s()
    if proc.returncode != 0:
        raise RuntimeError(_ab_failure_message(proc.returncode, proc.stdout, proc.stderr))
    text = proc.stdout.decode("utf-8", errors="replace")
    wall = time.perf_counter() - t0
    gen = generator_load(cpu1 - cpu0, wall, 1.0) if (cpu0 is not None and cpu1 is not None) else None
    return text, gen


def find_vegeta(path=None):
    """Return the vegeta executable (explicit path, else PATH) or raise with install hints."""
    found = path or shutil.which("vegeta")
    if found and not (os.path.isfile(found) and os.access(found, os.X_OK)):
        found = None
    if not found:
        raise Exception("vegeta is not installed or not found%s. Install it on the DSS host, e.g. 'brew install vegeta' "
                        "(macOS) or download the single binary from https://github.com/tsenart/vegeta/releases and put "
                        "it on the PATH (or set the 'vegeta path' parameter)." % (
                            " at '%s'" % path if path else " on the PATH of the DSS host"))
    return found


def build_vegeta_attack_args(vegeta, body_path, rate, duration_s, timeout_s, api_key=None, max_workers=None,
                             keep_alive=False, verify_ssl=True):
    """Argument list for 'vegeta attack' (targets are read from stdin).

    rate 0 with max_workers = as fast as `max_workers` connections allow (closed loop).
    """
    args = [vegeta, "attack", "-rate=%s" % (("%g" % rate) if rate else "0"),   # format: command arguments
            "-duration=%.3fs" % duration_s, "-timeout=%ss" % int(timeout_s),   # format: command arguments
            "-body=" + body_path, "-header=Content-Type: application/json"]
    if not keep_alive:
        args.append("-keepalive=false")  # new TCP connection per request
    if not verify_ssl:
        args.append("-insecure")  # skip TLS certificate verification
    if api_key:
        token = base64.b64encode((api_key + ":").encode("utf-8")).decode("ascii")
        args.append("-header=Authorization: Basic " + token)
    if max_workers:
        args.append("-max-workers=%d" % int(max_workers))
        args.append("-workers=%d" % int(max_workers))
    return args


def _parse_ts(ts):
    """RFC3339 with nanoseconds (as emitted by vegeta) -> epoch seconds (float)."""
    ts = ts.replace("Z", "+00:00")
    ts = re.sub(r"(\.\d{1,9})", lambda m: (m.group(1) + "000000")[:7], ts, count=1)
    return datetime.fromisoformat(ts).timestamp()


_GO_URL_PREFIX = re.compile(r'^[A-Za-z]+ "[^"]*": ')   # Go's url.Error: method, quoted URL
# Go's net.OpError: operation, network, [local address->]remote address, then the error, often 'syscall: reason'
_GO_NET_OP = re.compile(r'^(\w+) (?:tcp|udp|ip)[46]? (?:\S+->)?\S+:\d+: (?:(\w+): )?')


def vegeta_error_label(err):
    """vegeta's error text -> a short name that is the same for every request that failed the same way.

    Go starts it with 'Post "<URL>": ' (F15) and names the connection by its addresses, the local port different for
    each one: 'read tcp 10.0.0.1:40123->10.0.0.2:13000: read: connection reset by peer' becomes
    'read: connection reset by peer' (F28). Cut between words to ERROR_LABEL_LIMIT characters."""
    label = _GO_URL_PREFIX.sub("", err, count=1) or err or "error"
    m = _GO_NET_OP.match(label)
    if m:
        op, call = m.group(1), m.group(2)
        label = "%s: %s%s" % (op, "%s: " % call if call and call != op else "", label[m.end():])
    if len(label) > ERROR_LABEL_LIMIT:
        cut = label[:ERROR_LABEL_LIMIT]
        label = (cut.rsplit(" ", 1)[0] if " " in cut else cut).rstrip(" ,:;(") + "..."
    return label


def parse_vegeta_json(text):
    """'vegeta encode --to json' output (one JSON object per line) -> (records, wall_s)."""
    records, first, last = [], None, None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        code, err = r.get("code", 0), (r.get("error") or "")
        ok = (not err) and 200 <= code < 300
        lat_ms = r.get("latency", 0) / 1e6
        if ok:
            label = None
        elif code >= 300:
            label = "HTTP %d" % code
        else:
            label = vegeta_error_label(err)
        body = None
        if not ok and r.get("body"):
            try:
                body = _body_snippet(base64.b64decode(r["body"]))
            except Exception:
                body = None
        rec = {"latency_ms": lat_ms, "ok": ok, "error": label, "body": body}
        records.append(rec)
        if r.get("timestamp"):
            t = _parse_ts(r["timestamp"])
            first = t if first is None else min(first, t)
            end = t + lat_ms / 1000.0
            rec["start"], rec["end"] = t, end   # epoch seconds: which requests finished inside the attack (F8)
            last = end if last is None else max(last, end)
    wall = (last - first) if (first is not None and last is not None) else 0.0
    return records, wall


def run_vegeta(url, body, n, concurrency, rate=None, api_key=None, timeout_s=60, workdir=".",
               vegeta_path=None, ramp_seconds=None, keep_alive=False, verify_ssl=True):
    """Run vegeta and return the summarize() dict.

    rate set    -> open loop at `rate` req/s for `ramp_seconds` (default n/rate seconds, about n requests).
    rate falsy  -> closed loop: `concurrency` workers for `ramp_seconds` (default 3).
    """
    vegeta = find_vegeta(vegeta_path)
    body_path = os.path.join(workdir, "vegeta_body.json")
    result_path = os.path.join(workdir, "vegeta_results.bin")
    with open(body_path, "w") as f:
        f.write(body)
    rate = float(rate) if rate else None
    duration = float(ramp_seconds) if ramp_seconds else ((int(n) / rate) if rate else 3.0)
    attack = build_vegeta_attack_args(vegeta, body_path, rate, duration, timeout_s, api_key,
                                      None if rate else concurrency, keep_alive, verify_ssl)
    cpu0, t0 = _children_cpu_s(), time.perf_counter()
    subprocess.run(attack + ["-output=" + result_path], input=("POST %s\n" % url).encode("utf-8"),
                   check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    load_end = time.time()   # decoding and parsing the results below takes seconds for a large run
    cpu1 = _children_cpu_s()
    cpu_s = (cpu1 - cpu0) if (cpu0 is not None and cpu1 is not None) else None
    attack_wall = time.perf_counter() - t0
    out = subprocess.run([vegeta, "encode", "--to", "json", result_path],
                         check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode("utf-8")
    records, wall = parse_vegeta_json(out)
    # vegeta stops sending at the end of the attack but waits for the responses still on their way, so its wall time
    # includes that wait (F8). As for the Python generator's timed run, throughput is the requests that finished
    # within the attack's duration divided by the duration, and the load ends there. wall_s stays the whole time, as
    # for Python. When not every worker finished a request inside the window (a server slower than the attack), the
    # window measures nothing: then it is every request over the time they took, as before.
    window = vegeta_window(records, duration)
    # the CPU share over the time vegeta was busy, at least the attack's duration and at most its whole wall time: the
    # wait for the last responses costs no CPU, and would hide a saturated generator (F8)
    busy = min(attack_wall, max(duration, window["busy_s"])) if window else attack_wall
    gen = generator_load(cpu_s, busy, float(os.cpu_count() or 1)) if cpu_s is not None else None
    out = summarize(records, wall, "open" if rate else "closed", concurrency=None if rate else int(concurrency),
                    target_rate=rate, generator="vegeta", gen_load=gen)
    # served: the successful responses per second, counted as throughput is. For an open loop above what the node
    # can take, throughput is mostly quick rejections, so it says little about what the node served (F29)
    out["served_rps"] = ((out["total"] - out["failed"]) / wall) if wall > 0 else None
    if window and window["done"] >= (1 if rate else max(1, int(concurrency))):
        out["rps"] = window["done"] / duration
        out["served_rps"] = window["ok_done"] / duration
        load_end = min(load_end, window["deadline"])
    elif window:
        out["slower_than_run"] = True   # as for the Python generator (F24)
    out["load_end"] = load_end
    return out


VEGETA_END_SLACK_S = 0.001
VEGETA_BUSY_SHARE = 0.95   # the generator's CPU share is taken over the time until this share of requests was back


def vegeta_window(records, duration):
    """The attack's window from vegeta's own timestamps: dict(deadline = first request + duration (epoch seconds),
    done = requests that finished by then, ok_done = those of them that succeeded), or None without timestamps or
    duration."""
    starts = [r["start"] for r in records if r.get("start") is not None]
    if not starts or not duration or duration <= 0:
        return None
    first = min(starts)
    deadline = first + duration
    ends = sorted(r["end"] for r in records if r.get("end") is not None)
    # vegeta's timestamps are rounded to the microsecond: a request that ends at the deadline is inside it
    done = sum(1 for e in ends if e <= deadline + VEGETA_END_SLACK_S)
    ok_done = sum(1 for r in records if r["ok"] and r.get("end") is not None
                  and r["end"] <= deadline + VEGETA_END_SLACK_S)
    # how long the generator was busy: until most requests were back, not through the wait for the last ones (F8)
    busy_until = ends[min(len(ends) - 1, int(VEGETA_BUSY_SHARE * len(ends)))] if ends else deadline
    return {"deadline": deadline, "done": done, "ok_done": ok_done, "busy_s": busy_until - first}
