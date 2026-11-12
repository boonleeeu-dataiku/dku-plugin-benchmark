# Benchmark (Dataiku DSS plugin)

A Dataiku DSS plugin that measures the speed and success rate of a Dataiku API node endpoint using [Apache Bench](https://httpd.apache.org/docs/2.4/programs/ab.html) (`ab`).

## What it does

The plugin provides one macro (Python runnable), **Benchmarking**. It sends a configurable load of POST requests to an API endpoint and returns an HTML report containing:

- the exact `ab` command that was run,
- Apache Bench's text output (requests per second, latency percentiles, failed requests, and so on),
- a scatter plot of response time against the percentage of requests served.

## Parameters

| Parameter | Description |
|---|---|
| URL and port | Base URL of the API node (use `127.0.0.1` for localhost). Default `http://127.0.0.1:11050` |
| Service ID | Service name as listed on the API node |
| Endpoint ID | Endpoint name as listed on the API node |
| Endpoint type | Prediction, code, query or dataset lookup endpoint |
| JSON payload | Body POSTed to the endpoint |
| Requests | Total number of requests to send (default 100) |
| Concurrency | Number of simultaneous requests (default 10) |
| API key | Optional. Only needed if the endpoint is protected by Basic Auth |

## Requirements

- Apache Bench (`ab`) must be installed on the machine running DSS and available on its `PATH`.
- A plugin code environment with `matplotlib`. pandas comes from DSS's core packages.

## Building

`./build.sh` writes the plugin bundle to `dist/dss-plugin-<id>-<version>.zip`, ready to install in DSS.
