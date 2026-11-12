"""Pure-Python asyncio load generator (no external binary needed).

Two modes:
  * closed loop  - `concurrency` workers, each sends its next request as soon as
                   the previous one completes (same model as Apache Bench).
  * open loop    - requests are scheduled at a fixed `rate` (req/s) regardless of
                   how fast the server answers. Latency is measured from the
                   *intended* send time, so a slow server cannot hide queueing
                   delay (this corrects "coordinated omission").

aiohttp is imported lazily so the statistics helpers can be unit-tested without it.
"""
import asyncio
import base64
import time

# Client-side scheduling lag above this (ms, p99) means the load generator itself
# could not keep up, so latencies include client delay.
CLIENT_LAG_WARN_MS = 5.0
MAX_OPEN_LOOP_CONNECTIONS = 1000


# --------------------------------------------------------------------------
# Pure statistics (unit-tested)
# --------------------------------------------------------------------------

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


def summarize(records, wall_s, mode, concurrency=None, target_rate=None):
    """records: list of dicts(latency_ms, service_ms, lag_ms, ok, error).

    Latency stats use successful requests only; failures are counted separately.
    """
    total = len(records)
    ok = [r for r in records if r["ok"]]
    errors = {}
    for r in records:
        if not r["ok"]:
            errors[r["error"]] = errors.get(r["error"], 0) + 1
    lat = sorted(r["latency_ms"] for r in ok)
    svc = sorted(r["service_ms"] for r in ok)
    lag = sorted(r["lag_ms"] for r in records)
    out = {
        "mode": mode,
        "total": total,
        "failed": total - len(ok),
        "errors": errors,
        "wall_s": wall_s,
        "rps": (total / wall_s) if wall_s > 0 else None,
        "concurrency": concurrency,
        "target_rate": target_rate,
        "latency_ms": (sum(lat) / len(lat)) if lat else None,
        "min_ms": lat[0] if lat else None,
        "max_ms": lat[-1] if lat else None,
        "percentiles_ms": {p: percentile(lat, p) for p in (50, 75, 90, 95, 99, 99.9)},
        "service_percentiles_ms": {p: percentile(svc, p) for p in (50, 95, 99)},
        "lag_p99_ms": percentile(lag, 99) if lag else None,
        "lag_max_ms": lag[-1] if lag else None,
        "sorted_latencies_ms": lat,
    }
    out["client_saturated"] = bool(out["lag_p99_ms"] is not None and out["lag_p99_ms"] > CLIENT_LAG_WARN_MS)
    return out


# --------------------------------------------------------------------------
# Load generation
# --------------------------------------------------------------------------

async def _one_request(session, url, body, headers, intended, records):
    start = time.perf_counter()
    ok, error = True, None
    try:
        async with session.post(url, data=body, headers=headers) as resp:
            await resp.read()
            if resp.status >= 300:
                ok, error = False, "HTTP %d" % resp.status
    except asyncio.TimeoutError:
        ok, error = False, "timeout"
    except Exception as e:  # connection reset, refused, ...
        ok, error = False, type(e).__name__
    end = time.perf_counter()
    records.append({"latency_ms": (end - intended) * 1000.0,
                    "service_ms": (end - start) * 1000.0,
                    "lag_ms": (start - intended) * 1000.0,
                    "ok": ok, "error": error})


async def _run(url, body, n, concurrency, rate, api_key, timeout_s):
    import aiohttp

    headers = {"Content-Type": "application/json"}
    if api_key:  # same as ab -A key: (API key as basic-auth user, empty password)
        headers["Authorization"] = "Basic " + base64.b64encode((api_key + ":").encode("utf-8")).decode("ascii")
    limit = MAX_OPEN_LOOP_CONNECTIONS if rate else max(1, int(concurrency))
    connector = aiohttp.TCPConnector(limit=limit)
    timeout = aiohttp.ClientTimeout(total=timeout_s)
    records = []
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        t_start = time.perf_counter()
        if rate:
            tasks = []
            for i in range(n):
                intended = t_start + i / float(rate)
                delay = intended - time.perf_counter()
                if delay > 0:
                    await asyncio.sleep(delay)
                tasks.append(asyncio.ensure_future(
                    _one_request(session, url, body, headers, intended, records)))
            await asyncio.gather(*tasks)
        else:
            counter = {"next": 0}

            async def worker():
                while counter["next"] < n:
                    counter["next"] += 1
                    now = time.perf_counter()
                    await _one_request(session, url, body, headers, now, records)

            await asyncio.gather(*[worker() for _ in range(max(1, int(concurrency)))])
        wall = time.perf_counter() - t_start
    return records, wall


def run_load(url, body, n, concurrency, rate=None, api_key=None, timeout_s=60):
    """Run the load and return the summarize() dict. rate falsy/0 -> closed loop."""
    rate = float(rate) if rate else None
    loop = asyncio.new_event_loop()
    try:
        records, wall = loop.run_until_complete(
            _run(url, body, int(n), concurrency, rate, api_key, timeout_s))
    finally:
        loop.close()
    return summarize(records, wall, "open" if rate else "closed",
                     concurrency=None if rate else int(concurrency), target_rate=rate)
