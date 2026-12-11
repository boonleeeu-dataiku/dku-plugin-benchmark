[Docs index](README.md)

# Load generators

Three load generators are available. All send the same POST payload and feed the same optional CPU/memory sections.

## Comparison

| | Python (asyncio) | Apache Bench | vegeta |
|---|---|---|---|
| Install | Nothing (`aiohttp` from the code env) | `ab` on the DSS host's `PATH` | Single binary on the DSS host (`PATH` or "vegeta path") |
| Load model | Closed loop | Closed loop | Closed loop (default) or open loop at a fixed rate, both timed (Run length, default 30 s; 60 s in Kubernetes mode) |
| Latency resolution | Sub-millisecond, p50 to p99.9 | Integer milliseconds, coarse percentile table | Nanosecond-level, p50 to p99.9 |
| Latency basis in open loop | n/a (closed loop only) | n/a | From the actual send time. Workers scale up as needed, so client-side queueing is small |
| Connections | New connection per request by default; reused when "Reuse connections" is ticked | `-k` when reuse is ticked. ab speaks HTTP/1.0 and some servers then do not keep its connections open; the report says how many were reused | Same as Python |
| Client efficiency | Single Python process (one core, GIL) | Single-threaded C | Multi-core Go, the most efficient of the three |
| Run length | Exactly `Requests` (Kubernetes: at least `Requests` and at least 60 s) | Exactly `Requests` | Timed: Run length seconds (default 30; Kubernetes 60), `Requests` not used |
| Generator CPU and overload warning | Yes: CPU of one core plus event-loop lag | Yes: CPU of one core (ab is single-threaded). Not available on Windows | Yes: CPU of all cores. Not available on Windows |

## Strengths

- **Python (asyncio):** nothing to install, so it works everywhere the plugin's code env does. Closed loop only. Warns when the generator itself is the bottleneck.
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
| The CPU inference ramp without installing anything | Python (asyncio) |

Rule of thumb: start with Python (asyncio) because it needs no setup. Switch to vegeta when you need high rates or the cleanest numbers. Use Apache Bench if you already have it and want a quick check. Whichever you pick, compare runs only against earlier runs made with the same generator and the same connection setting.

## Notes

- **Closed vs open loop.** In a closed loop each connection waits for its response before sending again, so a slow server slows the sender and hides overload. In an open loop requests are sent on a fixed schedule whatever the server does, so overload shows up as growing latency and failures.
- **Failures.** Python and vegeta count timeouts, connection errors and HTTP status 300 and above as failures and exclude them from the latency statistics.
- **Generator limits.** Python runs in one process and Apache Bench is single-threaded, so each can saturate a single core; vegeta uses all cores. A "generator-bound" warning means the load generator, not the API node, is the bottleneck: lower the concurrency, run from a less loaded host, or switch to vegeta.
- **vegeta specifics.** The macro runs `vegeta attack` then `vegeta encode --to json` and computes the statistics itself. Without a target rate the main run is closed loop (`-rate=0 -max-workers=<Concurrency>`); with a rate it is open loop. Both last Run length seconds (default 30; 60 in Kubernetes mode). The concurrency ramp (CPU inference) runs each step for "Ramp step duration" seconds (default 5; 60 in Kubernetes mode) with `-rate=0 -max-workers=<concurrency>`, which needs a recent vegeta 12.x. The vegeta integration has been unit-tested with a stub binary; check it against your installed version on first use.
- **Connections.** By default every request opens a new TCP connection, for all three generators, so their results are comparable. Tick "Reuse connections (keep-alive)" to reuse connections instead (`ab -k`, a pooled Python session, vegeta's default). Match it to your real clients: new connections suit many independent or short-lived callers, or when you want the TCP (and TLS) setup cost included; reuse suits a service calling the node through a connection pool. At high rates, new connections can exhaust the load generator's ephemeral ports (TIME_WAIT), and the failures then come from the client, not the API node; tick reuse or lower the rate. vegeta's `-keepalive=false` flag has not been checked against the real binary.
- **Placement.** Run the load generator from a host other than the API node when you can, so the two do not compete for CPU.
- **Checking connection behaviour with new connections.** With Reuse connections off, each request opens a new TCP connection, so two limits can matter: the generator host's ephemeral ports, and connection tracking or limits along the path (conntrack on a node, a proxy's connection limits).
  - **Check the generator host:** run `ss -s` during or just after a run and read the `timewait` count. A count close to the requests sent means the generator closes first and holds the ports (about 28,000 ports, each held for about 60 s). A low count means the server side closes first.
  - **What the check covers:** only the connection between the generator host and the next hop. If the generator talks to the API node directly, that is the whole path. If a load balancer or reverse proxy sits in between (ALB, nginx, an ingress), it makes separate connections to the API node, with its own ports, timeouts and limits, and those do not appear on the generator host. A low `timewait` there does not show that they are healthy.
  - **If throughput collapses and `timewait` is low:** look at the next hop and the node: the proxy's connection and worker limits, `conntrack -C` against `nf_conntrack_max` on the node, and the API server's own connection limits. Or tick Reuse connections, which avoids new-connection costs on every hop.
- **Apache Bench and Kubernetes.** Apache Bench is not supported with the Kubernetes test mode: it stops a timed ramp step after 50,000 requests, so fast steps end early and get too few metrics-server CPU readings. The form shows a warning and the run is rejected before it starts. Use the Python generator (with Reuse connections) or vegeta.
- **Timed steps.** In a ramp step, throughput is the requests that finished inside the step divided by the step length, so a few slow requests at the end of a step do not understate the rate.
