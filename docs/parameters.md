[Docs index](README.md)

# Parameter reference

Parameters appear in the macro in this order. For which parameters take effect under each generator, test mode and loop type, see the [settings matrix](settings-matrix.md).

## Target

| Parameter | Description |
|---|---|
| URL and port | Base URL of the API node (use `127.0.0.1` for localhost). Default `http://127.0.0.1:11050` |
| Service ID | Service name as listed on the API node |
| Endpoint ID | Endpoint name as listed on the API node |
| Endpoint type | Prediction, code, query or dataset lookup endpoint |
| Use an API key | Default off. Tick if the endpoint is protected by Basic Auth; the API key box then appears |
| API key | Shown when "Use an API key" is ticked. Sent as the Basic auth user with an empty password |
| Trust all SSL certificates | Shown for https URLs with the Python or vegeta generator. **Default unticked**: the certificate is verified (Python uses aiohttp's default checks), so an untrusted one (self-signed, internal CA, expired) makes the requests fail, with a certificate error and a tip in the report. Tick it to accept any certificate without checking it (vegeta then uses `-insecure`). Not shown for Apache Bench, which never verifies certificates. The test conditions record whether the certificate was verified. Settings saved before this checkbox was renamed ("Verify SSL certificate", off by default) keep their old behaviour |
| JSON payload | Body POSTed to the endpoint |

## Load

| Parameter | Description |
|---|---|
| Load generator | Python (asyncio) (default), Apache Bench or vegeta. See [Load generators](load-generators.md). Apache Bench is not supported with the Kubernetes test mode (the form warns and the run is rejected) |
| Test mode | Black-box (default), SSH or Kubernetes. See [Test modes](test-modes.md). Selecting SSH or Kubernetes shows the connection fields directly below. The mode is required: if the SSH or Kubernetes connection cannot be made, the run stops with the reason instead of running as Black-box |
| Loop type | vegeta only (Python and Apache Bench are closed loop only). Closed loop (default): Concurrency workers send as fast as the server answers. Open loop: requests are sent at a fixed Target rate. Shown right below Test mode. Configs saved before this field existed use open loop when Target rate was above 0 |
| Reuse connections | All generators. Off (default): new TCP connection per request. On: keep-alive (Apache Bench may not get it; see [Load generators](load-generators.md)) |
| Requests | Python and Apache Bench only. Total number of requests to send (default 100). In Kubernetes mode with Python it is a minimum: the main run keeps sending until 60 s have passed. Hidden for vegeta, which runs for Run length |
| Concurrency | Number of simultaneous requests (default 10). Hidden in an open-loop run, where it is not used |
| Run length (s) | vegeta only. Length of the main run, closed or open loop. Empty means 30 s, or 60 s in Kubernetes mode, where less than 60 s is refused. Requests is not used with vegeta |
| Target rate | Open loop only. Requests per second, sent at that fixed rate (Concurrency is not used) for Run length seconds. An open-loop run with no rate is rejected |
| Repeat main run (times) | vegeta only, with or without the ramp. Runs the main run 1 to 10 times (default 1, 5 s pause between runs) and reports how many runs had failures. One clean run does not prove a rate is sustainable, because stalls on a node can be intermittent. The ramp runs once |

## Capacity test

| Parameter | Description |
|---|---|
| Run a concurrency ramp | Default on. Runs the ramp that produces the capacity summary (peak throughput, recommended concurrency), chart and table. Useful in every test mode; in black-box mode, with the CPU cores entered, it also estimates node CPU |
| Latency target (ms) | Optional. With the ramp, the summary reports the best tested concurrency and throughput that keep the chosen percentile under this target. Without the ramp, it says whether the main run met it |
| Latency target percentile | p50, p95 (default) or p99. Shown when a latency target is set |
| CPU cores of the API node | Optional. Shown when the ramp is on and the test mode is not SSH. Lets the report estimate node CPU from the ramp results; without it there is no CPU estimate. SSH reads the real core count from the node, and Kubernetes uses the pods' CPU limits or requests when set, so this value is only a fallback there |

## Advanced (tick "Show advanced settings")

| Parameter | Description |
|---|---|
| Request timeout (s) | Python and vegeta. Per-request timeout (default 60). Not used by Apache Bench |
| vegeta path | vegeta only. Optional full path to the binary if it is not on the DSS host's `PATH` |
| Ramp: maximum concurrency | Safety cap for the ramp (default 128). The ramp normally stops earlier |
| Ramp step duration (s) | Length of each ramp step, the same for every generator. Empty means 5 s, or 60 s in Kubernetes mode, where less than 45 s is refused |

## Test mode connection fields

| Test mode | Fields |
|---|---|
| SSH | Host(s) (comma-separated), port (default 22), user, authentication (private key or password), key file path or pasted key, passphrase, password |
| Kubernetes | Namespace (default `default`), pod label selector, kubeconfig path (optional), kubeconfig context (optional) |
