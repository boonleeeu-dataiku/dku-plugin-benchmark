[Docs index](README.md)

# Load generators

Three load generators are available. All send the same POST payload and feed the same optional CPU/memory sections.

## Comparison

| | Python (asyncio) | Apache Bench | vegeta |
|---|---|---|---|
| Install ([how](#installing-apache-bench-and-vegeta)) | Nothing (`aiohttp` from the code env) | `ab` on the DSS host's `PATH` | Single binary on the DSS host (`PATH` or "vegeta path") |
| Load model | Closed loop | Closed loop | Closed loop (default) or open loop at a fixed rate, both timed |
| Latency resolution | Sub-millisecond, p50 to p99.9 | Integer milliseconds, coarse percentile table | Nanosecond-level, p50 to p99.9 |
| Latency basis in open loop | n/a (closed loop only) | n/a | From the actual send time. Workers scale up as needed, so client-side queueing is small |
| Connections | New connection per request by default; reused when "Reuse connections" is ticked | `-k` when reuse is ticked. ab speaks HTTP/1.0 and some servers then do not keep its connections open; the report says how many were reused | Same as Python |
| Client efficiency | Single Python process (one core, GIL) | Single-threaded C | Multi-core Go, the most efficient of the three |
| Run length | Exactly `Requests` (Kubernetes: at least `Requests` and at least 60 s) | Exactly `Requests` | Timed: Run length seconds (default 30; Kubernetes 60), `Requests` not used |
| Generator CPU shown | CPU of one core, plus event-loop lag | CPU of one core (ab is single-threaded). Not on Windows | CPU of all cores. Not on Windows |

## Installing Apache Bench and vegeta

The Python generator needs nothing installed. Apache Bench and vegeta run on the DSS host, as the user DSS runs as. The steps below are for RHEL 8 and 9 (on RHEL 7, use `yum` instead of `dnf`), run as root or with `sudo`.

### Apache Bench

`ab` comes in the `httpd-tools` package, which installs `/usr/bin/ab`:

```bash
sudo dnf install -y httpd-tools
```

```bash
ab -V
```

The macro looks for `ab` on the `PATH` of the DSS process. It has no path setting.

### vegeta

vegeta has no RHEL package: install the single Linux binary from the [vegeta releases](https://github.com/tsenart/vegeta/releases). The plugin is tested with 12.13.0, and a closed loop needs a recent 12.x. On an ARM host (`uname -m` prints `aarch64`), use `linux_arm64` instead of `linux_amd64`.

```bash
VEGETA_VERSION=12.13.0
curl -fsSL -o /tmp/vegeta.tar.gz "https://github.com/tsenart/vegeta/releases/download/v${VEGETA_VERSION}/vegeta_${VEGETA_VERSION}_linux_amd64.tar.gz"
sudo tar -xzf /tmp/vegeta.tar.gz -C /usr/local/bin vegeta
sudo chmod 755 /usr/local/bin/vegeta
```

```bash
vegeta -version
```

Without internet access on the DSS host, download the archive on another machine and copy it over. If `/usr/local/bin` is not on the `PATH` of the DSS process, set "vegeta path" to `/usr/local/bin/vegeta`.

### Check as the DSS user

Replace `dataiku` with the user DSS runs as:

```bash
sudo -u dataiku bash -lc 'command -v ab vegeta'
```

Each tool found prints its path. The DSS process's `PATH` can differ from a login shell's: if a run still says vegeta is not found, set "vegeta path". `ab` installs to `/usr/bin`.

## Strengths

- **Python (asyncio):** nothing to install, so it works everywhere the plugin's code env does. Closed loop only.
- **Apache Bench:** familiar, ubiquitous, and the baseline most teams already know. Exact request count. Good for a quick, rough "how many requests per second can it handle" check.
- **vegeta:** the most accurate and efficient client for fixed-rate tests, and the best choice for high rates because it uses all cores. Gives a full latency distribution at nanosecond resolution.

## When to use which

| If you need... | Use |
|---|---|
| A quick sanity check with a tool you may already have | Apache Bench |
| To run with nothing installed on the DSS host (locked-down or managed hosts) | Python (asyncio) |
| Tail latency (p99, p99.9) that is not distorted by a slow server | vegeta (open loop) |
| To answer "does the endpoint hold N requests/s?" | vegeta (open loop) |
| Throughput above what one Python core can send (roughly a few thousand requests/s) | vegeta |
| An exact number of requests | Apache Bench or Python (not Python in Kubernetes mode) |
| Maximum throughput with N concurrent clients (closed loop) | Apache Bench, Python or vegeta (Loop type = Closed) |
| The least client-side measurement noise | vegeta |

Rule of thumb: start with Python (asyncio) because it needs no setup. Switch to vegeta when you need high rates or the cleanest numbers. Use Apache Bench if you already have it and want a quick check. Whichever you pick, compare runs only against earlier runs made with the same generator and the same connection setting.

## Notes

- **Closed vs open loop.** In a closed loop each connection waits for its response before sending again, so it measures capacity, but a slow server slows the sender and hides overload. In an open loop requests are sent on a fixed schedule whatever the server does, so overload shows up as growing latency and failures. Only vegeta offers open loop; Python and Apache Bench are closed loop only, and the ramp is always closed loop.
- **Failures.** Python and vegeta count timeouts, connection errors and HTTP status 300 and above as failures and exclude them from the latency statistics.
- **Generator limits.** Python runs in one process and Apache Bench is single-threaded, so each is limited to one core; vegeta uses all cores. When the generator used more than 80% of its CPU (or Python's event loop lagged more than 20 ms), the ramp stops and a note says so. Lower the concurrency, run from a less loaded host, or switch to vegeta.
- **vegeta specifics.** The macro runs `vegeta attack` then `vegeta encode --to json` and computes the statistics itself. A closed-loop run uses `-rate=0 -max-workers=<Concurrency>`, which needs a recent vegeta 12.x; an open-loop run uses the Target rate. Ramp steps use the same closed-loop flags. Tested against vegeta 12.13.0.
- **Connections.** By default every request opens a new TCP connection, for all three generators, so their results are comparable. Tick "Reuse connections (keep-alive)" to reuse connections instead (`ab -k`, a pooled Python session, vegeta's default). Match it to your real clients: new connections suit many independent or short-lived callers, or when you want the TCP (and TLS) setup cost included; reuse suits a service calling the node through a connection pool. At high rates, new connections can exhaust the load generator's ephemeral ports (TIME_WAIT), and the failures then come from the client, not the API node; tick reuse or lower the rate.
- **Placement.** Run the load generator from a host other than the API node when you can, so the two do not compete for CPU.
- **Checking new connections.** With Reuse connections off, two limits can matter: the generator host's ephemeral ports, and connection tracking or limits along the path (conntrack on a node, a proxy's connection limits).
  - **Check the generator host:** run `ss -s` during or just after a run and read the `timewait` count. A count close to the requests sent means the generator closes first and holds the ports (about 28,000 ports, each held for about 60 s). A low count means the server side closes first.
  - **What the check covers:** only the connection between the generator host and the next hop. If the generator talks to the API node directly, that is the whole path. If a load balancer or reverse proxy sits in between (ALB, nginx, an ingress), it makes separate connections to the API node, with its own ports, timeouts and limits, and those do not appear on the generator host. A low `timewait` there does not show that they are healthy.
  - **If throughput collapses and `timewait` is low:** look at the next hop and the node: the proxy's connection and worker limits, `conntrack -C` against `nf_conntrack_max` on the node, and the API server's own connection limits. Or tick Reuse connections, which avoids new-connection costs on every hop.
- **Apache Bench and Kubernetes** are not supported together ([why](test-modes.md#kubernetes)).
- **Timed steps.** In a ramp step, throughput is the requests that finished inside the step divided by the step length, so a few slow requests at the end of a step do not understate the rate.
