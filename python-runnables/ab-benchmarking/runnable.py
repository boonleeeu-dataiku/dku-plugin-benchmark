# This file is the actual code for the Python runnable ab-benchmarking
from dataiku.runnables import Runnable

K8S_POST_RUN_WAIT_S = 20   # keep collecting after a Kubernetes run (metrics-server lags by up to ~15 s)
DEFAULT_RAMP_STEP_S = 5   # seconds per black-box ramp step
DEFAULT_RAMP_MAX_C = 128   # safety cap for the adaptive ramp (it normally stops earlier)
DEFAULT_VEGETA_RUN_S = 30   # vegeta main run length (closed or open loop) when 'Run length' is empty
REPEAT_PAUSE_S = 5          # pause between repeated main runs so one run's backlog does not leak into the next
SSH_READING_SPAN_S = 1.2    # an SSH CPU reading averages about the last second, so one just after a pause is part idle
K8S_READING_SPAN_S = 20     # a metrics-server reading averages about 15 s, and has shown a pause up to 16 s after it
MAX_REPEATS = 10
RAMP_WARMUP_S = 2          # discarded warm-up before the first ramp step
# Kubernetes: a metrics-server reading averages about 15 s and a new one appears every 13-20 s, so short runs give no
# usable CPU figure. Shorter settings are refused before any traffic; empty fields get the values below.
K8S_MIN_RAMP_STEP_S = 45
K8S_RAMP_STEP_S = 60
K8S_MIN_MAIN_RUN_S = 60


def ramp_step_seconds(config):
    """Length of each ramp step: the value entered, or the default for the test mode."""
    default = K8S_RAMP_STEP_S if config.get('collector') == 'kubernetes' else DEFAULT_RAMP_STEP_S
    return max(1, int(config.get('ramp_step_seconds') or default))


def vegeta_run_seconds(config):
    """Length of the vegeta main run: the value entered, or the default for the test mode."""
    default = K8S_MIN_MAIN_RUN_S if config.get('collector') == 'kubernetes' else DEFAULT_VEGETA_RUN_S
    return max(1, int(config.get('run_seconds') or default))


def check_k8s_durations(config):
    """Refuse a Kubernetes run whose ramp steps or vegeta run are too short to measure the pod's CPU."""
    if config.get('collector') != 'kubernetes':
        return
    problems = []
    if config.get('infer_utilization', True) and ramp_step_seconds(config) < K8S_MIN_RAMP_STEP_S:
        problems.append("Ramp step duration is %d s but needs at least %d s (under 'Show advanced settings'); leave it "
                        "empty for %d s." % (ramp_step_seconds(config), K8S_MIN_RAMP_STEP_S, K8S_RAMP_STEP_S))
    if config.get('load_generator') == 'vegeta' and vegeta_run_seconds(config) < K8S_MIN_MAIN_RUN_S:
        problems.append("Run length is %d s but needs at least %d s; leave it empty for %d s." % (
            vegeta_run_seconds(config), K8S_MIN_MAIN_RUN_S, K8S_MIN_MAIN_RUN_S))
    if problems:
        raise Exception("Kubernetes test mode: nothing was sent, because the run is too short to measure the pod's CPU. "
                        + " ".join(problems))


def trust_all_ssl(config):
    """True when certificate verification is switched off. Settings saved before the checkbox was renamed only have
    the old 'verify_ssl' (verification off by default), so they keep their behaviour."""
    if config.get('trust_all_ssl') is not None:
        return bool(config.get('trust_all_ssl'))
    return not bool(config.get('verify_ssl', False))


class MyRunnable(Runnable):
    """The base interface for a Python runnable"""

    def __init__(self, project_key, config, plugin_config):
        """
        :param project_key: the project in which the runnable executes
        :param config: the dict of the configuration of the object
        :param plugin_config: contains the plugin settings
        """
        self.project_key = project_key
        self.config = config
        self.plugin_config = plugin_config
        
    def get_progress_target(self):
        """
        If the runnable will return some progress info, have this function return a tuple of 
        (target, unit) where unit is one of: SIZE, FILES, RECORDS, NONE
        """
        return None

    def run(self, progress_callback):
        # -*- coding: utf-8 -*-
        import json
        import io
        import os
        import base64
        import shutil
        import time
        import threading
        import benchmark_collectors as bc
        import benchmark_loadgen as lg
        import benchmark_report as br
        import pandas as pd
        import logging
        import platform
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        # DSS runs macros with root logging at DEBUG; matplotlib font lookups and asyncio selector messages
        # would flood (and truncate) the macro log.
        for noisy in ('matplotlib', 'asyncio', 'PIL'):
            logging.getLogger(noisy).setLevel(logging.WARNING)
        logger = logging.getLogger(__name__)
        logger.info("SETTINGS RECEIVED (plugin %s): load_generator=%r infer_utilization=%r show_advanced=%r "
                    "ramp_max_concurrency=%r ramp_step_seconds=%r latency_target_ms=%r concurrency=%r num_requests=%r "
                    "run_seconds=%r target_rate=%r repeat_runs=%r",
                    self._plugin_version(), self.config.get('load_generator'), self.config.get('infer_utilization'),
                    self.config.get('show_advanced'), self.config.get('ramp_max_concurrency'),
                    self.config.get('ramp_step_seconds'), self.config.get('latency_target_ms'),
                    self.config.get('concurrency'), self.config.get('num_requests'),
                    self.config.get('run_seconds'), self.config.get('target_rate'), self.config.get('repeat_runs'))

        generator = self.config.get('load_generator', 'python')
        use_python = generator in ('python', 'vegeta')  # generators returning a lg.summarize() dict

        if generator == 'ab' and self.config.get('collector') == 'kubernetes':
            raise Exception("Apache Bench (ab) is not supported with Kubernetes test mode: it stops a timed ramp step after "
                            "50,000 requests, so fast steps end early and get too few metrics-server CPU readings. Choose the Python (asyncio) generator with Reuse connections, or vegeta, as the load generator.")

        if self.config.get('collector') == 'ssh' and not [h for h in (self.config.get('ssh_hosts') or '').split(',') if h.strip()]:
            raise Exception("Test mode is SSH but no SSH host is set. Enter the API node host name or IP in 'SSH host(s)' "
                            "(and the SSH user and key), or set Test mode to Black-box.")

        check_k8s_durations(self.config)

        # Prerequisites: apache bench installed on your machine (only for the ab generator)
        if generator == 'ab' and shutil.which("ab") is None:
            raise Exception("Apache Bench (ab) is not installed or not on the PATH of the DSS host. "
                            "Install it first, e.g. 'apt install apache2-utils' (Debian/Ubuntu), "
                            "'yum install httpd-tools' (RHEL/CentOS) or 'brew install httpd' (macOS).")

        vegeta_path = self.config.get('vegeta_path') or None
        if generator == 'vegeta':
            lg.find_vegeta(vegeta_path)  # fail early with install hints

        # Required variables

        url            = self.config.get('url'           )
        service        = self.config.get('service'       )
        endpoint       = self.config.get('endpoint'      )
        endpoint_type  = self.config.get('endpoint_type' )
        post_variables = self.config.get('post_variables')
        num_requests   = self.config.get('num_requests'  )
        concurrency    = self.config.get('concurrency'   )
        # The key is used only when "Use an API key" is ticked; configs saved before that checkbox existed
        # (no value) keep using a key that was filled in.
        api_key        = self.config.get('api_key'       ) or None
        if not self.config.get('use_api_key', bool(api_key)):
            api_key = None

        ## endpoint types:
        endpoints = {"prediction"     : "predict", 
                     "code"           : "run"    , 
                     "sql_query"      : "query"  , 
                     "dataset_lookup" : "lookup" }

        # Define data
        data = json.loads(post_variables)
        
        # Work with absolute paths in the current working directory
        cwd         = os.getcwd()
        data_path   = os.path.join(cwd, 'data.json')
        output_path = os.path.join(cwd, 'output.csv')

        # ab reads the payload from a file; the other generators take it as a string
        if generator == 'ab':
            with open(data_path, 'w') as outfile:
                json.dump(data, outfile)

        # Build request URL
        req_url = url + "/public/api/v1/" + service + "/" + endpoint + "/" + endpoints[endpoint_type]

        keep_alive = bool(self.config.get('keep_alive', False))
        is_https = req_url.lower().startswith('https')
        verify_ssl = not trust_all_ssl(self.config)
        if is_https and not verify_ssl and generator != 'ab':   # ab never verifies, whatever the setting
            logger.info("SSL certificate verification is off for this test (Trust all SSL certificates is ticked; generator: %s)",
                        generator)

        def build_ab_args(n, c, csv_path=None, duration=None):
            # Argument list (no shell, so config values cannot inject commands)
            args = ["ab"]
            if csv_path:
                args += ["-e", csv_path]
            if api_key:
                args += ["-A", api_key + ":"]
            if keep_alive:
                args.append("-k")
            # duration: ab -t runs for that many seconds (ab caps it at 50000 requests); otherwise exactly n requests
            args += (["-t", str(duration)] if duration else ["-n", str(n)])
            args += ["-c", str(c), "-l",
                     "-p", data_path, "-T", "application/json", req_url]
            return args

        ab_args = build_ab_args(num_requests, concurrency, output_path) if generator == 'ab' else None
        # vegeta only: open loop (Loop type = Open, with Target rate) and a timed run (Run length). Python and ab always run closed loop.
        # Loop type is explicit. Configs saved before it existed have no loop_type: Target rate > 0 meant open loop.
        loop_type = self.config.get('loop_type') or ('open' if (self.config.get('target_rate') or 0) > 0 else 'closed')
        target_rate = None
        if generator == 'vegeta' and loop_type == 'open':
            target_rate = self.config.get('target_rate') or None
            if not target_rate or target_rate <= 0:
                raise Exception("Loop type is Open loop but Target rate is not set. Enter the requests per second to send, "
                                "or set Loop type to Closed loop.")
        run_s = vegeta_run_seconds(self.config)
        # Python generator in Kubernetes mode: Requests is a minimum, and the main run lasts long enough for CPU readings
        min_run_s = K8S_MIN_MAIN_RUN_S if generator == 'python' and self.config.get('collector') == 'kubernetes' else None
        repeats = min(MAX_REPEATS, max(1, int(self.config.get('repeat_runs') or 1))) if generator == 'vegeta' else 1
        timeout_s = self.config.get('request_timeout') or 60
        if use_python:
            name = "vegeta" if generator == 'vegeta' else "Python asyncio"
            if target_rate:
                call_desc = "%s, open loop at %s req/s for %s s" % (name, target_rate, run_s)
            elif generator == 'vegeta':
                call_desc = "%s, closed loop, concurrency %s for %s s (Requests is not used)" % (
                    name, concurrency, run_s)
            else:
                call_desc = "%s, closed loop, %s requests, concurrency %s" % (name, num_requests, concurrency)
                if min_run_s:
                    call_desc += " (Kubernetes: keeps sending until at least %d s have passed)" % min_run_s
            if repeats > 1:
                call_desc += ", repeated %d times" % repeats
            call_desc += ", %s" % ("reused (keep-alive) connections" if keep_alive else "a new TCP connection per request")
            call_desc += "\nPOST " + req_url
        else:
            call_desc = " ".join(ab_args)

        abort = threading.Event()   # set when a collector fails; the Python generator then stops sending

        def run_generator(n, c, rate, duration_s=None, min_duration_s=None):
            if generator == 'vegeta':
                return lg.run_vegeta(req_url, json.dumps(data), n, c, rate, api_key, timeout_s, cwd, vegeta_path,
                                      ramp_seconds=duration_s or 3, keep_alive=keep_alive, verify_ssl=verify_ssl)
            extra = {"min_duration_s": min_duration_s} if min_duration_s else {}
            return lg.run_load(req_url, json.dumps(data), n, c, api_key, timeout_s, keep_alive, duration_s, verify_ssl, abort,
                               **extra)

        # Start the agentless collectors (if any) before the ramp, so they cover the ramp steps and the main run
        collectors = self._build_collectors(bc)
        t0 = time.time()
        for col in collectors:
            col.on_fail = lambda reason: abort.set()
            col.start(t0)

        def check_collectors():
            """The test mode was chosen on purpose, so a collector that cannot start or stops delivering readings stops
            the run (no silent black-box run, no report that claims measurements it does not have)."""
            failed = [col.failed for col in collectors if col.failed]
            if failed:
                for col in collectors:
                    col.stop()
                raise Exception("Test mode is %s but its collector failed: %s. The run was stopped and no report was "
                                "produced. Fix the connection and run again, or set Test mode to Black-box."
                                % (self.config.get('collector'), "; ".join(failed)))

        check_collectors()   # fails fast: nothing has been sent yet
        baseline = 3 if collectors else 0
        time.sleep(baseline)
        check_collectors()

        def ramp_step(c, seconds):
            """One ramp step, stamped with its start and end (seconds since t0) so node CPU can be averaged per step."""
            check_collectors()
            t_start = time.time() - t0
            step = ramp_step_inner(c, seconds)
            end = step.pop('load_end', None)   # not after the results were processed: the node is idle by then
            step['t_start'], step['t_end'] = t_start, (end or time.time()) - t0
            check_collectors()   # a step cut short by a failed collector is discarded with the run
            return step

        def ramp_step_inner(c, seconds):
            """One fixed-duration closed-loop run (same duration for every generator) -> dict(rps, latency_ms, failed)."""
            if use_python:
                r = run_generator(0, c, None, seconds)
                return {'rps': r['rps'], 'latency_ms': r['latency_ms'], 'failed': r['failed'], 'total': r['total'],
                        'p50': r['percentiles_ms'][50], 'p95': r['percentiles_ms'][95], 'p99': r['percentiles_ms'][99],
                        'gen_cpu_pct': r['generator_cpu_pct'], 'gen_bound': r['generator_bound'],
                        'errors': r.get('errors'), 'error_samples': r.get('error_samples'), 'load_end': r.get('load_end')}
            text, gen = lg.run_ab(build_ab_args(0, c, duration=seconds))
            step = bc.parse_ab_text(text)
            step.update(bc.parse_ab_details(text))
            if gen:   # ab is single-threaded: its budget is one core
                step['gen_cpu_pct'], step['gen_bound'] = gen['generator_cpu_pct'], gen['generator_bound']
            return step

        # Optional ramp (black-box inference): fixed-duration runs at concurrency 1, 2, 4, ... after a warm-up,
        # until the throughput knee is confirmed (or a safety stop / the maximum is reached)
        ramp, ramp_stop = [], None
        cpu_window_s = bc.K8S_METRICS_WINDOW_S if self.config.get('collector') == 'kubernetes' else 0
        retrans0 = bc.tcp_retransmits()   # TCP retransmits on this host during the whole run (Linux only)
        if self.config.get('infer_utilization', True):
            step_s = ramp_step_seconds(self.config)
            max_c = int(self.config.get('ramp_max_concurrency') or DEFAULT_RAMP_MAX_C)
            ramp_step(min(2, max_c), RAMP_WARMUP_S)  # discarded: warms server caches/workers and our client
            def mark_stalled_live(steps):
                # Stalled steps (throughput collapsed, node CPU low) must not count towards the knee, so the ramp
                # needs them flagged while it runs. Needs measured CPU, so only with SSH or Kubernetes.
                for st in steps:
                    st.pop('stalled', None)
                    if st.get('t_end') is not None:   # recomputed each time: readings for a step keep arriving
                        cpu = bc.step_node_cpu([x for col in collectors for x in col.samples], st.get('t_start'),
                                               st.get('t_end'), cpu_window_s)
                        if cpu:
                            st['node_cpu_avg'], st['node_cpu_peak'], st['node_cpu_samples'] = cpu['avg'], cpu['peak'], cpu['samples']
                            st['node_cpu_settled'] = cpu['settled']
                bc.mark_stalled_steps(steps)

            ramp, ramp_stop = bc.adaptive_ramp(lambda c: ramp_step(c, step_s), max_c, mark_stalled=mark_stalled_live)
            logger.info("Ramp stopped at concurrency %d: %s", ramp[-1]['concurrency'], bc.RAMP_STOP_TEXT[ramp_stop])
        target_ms = self.config.get('latency_target_ms') or None
        target_pct = int(str(self.config.get('latency_target_percentile') or 'p95').lstrip('p'))
        cap = bc.analyze_capacity(ramp, target_ms, target_pct) if ramp else None

        ab_start = time.time() - t0

        # Run the main load
        py_result, runs, ab_gen = None, [], None
        pauses = []   # (start, end) of the idle gaps between repeated main runs
        try:
            if use_python:
                for i in range(repeats):
                    if i:
                        pause_start = (runs[-1].get('load_end') or time.time()) - t0
                        time.sleep(REPEAT_PAUSE_S)
                        pauses.append((pause_start, time.time() - t0))
                    runs.append(run_generator(num_requests, concurrency, target_rate,
                                              run_s if generator == 'vegeta' else None, min_run_s))
                    if repeats > 1:
                        logger.info("MAIN RUN %d of %d: %s", i + 1, repeats, self._python_summary_text(runs[-1], [], None))
                # the details show the worst run: most failures, then highest p99
                py_result = max(runs, key=lambda r: (br.run_stats(r)['failed'] / max(1, r['total']),
                                                     br.run_stats(r)['p99'] or 0))
            else:
                text_output, ab_gen = lg.run_ab(ab_args)
        finally:
            ab_end = ((runs[-1].get('load_end') if runs else None) or time.time()) - t0
            # metrics-server publishes a reading up to about 15 s after the window it covers, so keep collecting a little
            # longer for Kubernetes or the last window of the run is never seen
            if not abort.is_set():
                time.sleep(K8S_POST_RUN_WAIT_S if self.config.get('collector') == 'kubernetes' else baseline)
            for col in collectors:
                col.stop()
        check_collectors()   # a collector that failed during the main run
        retrans = bc.retransmit_delta(retrans0, bc.tcp_retransmits())

        node_cpu_by_c = {}
        for step in ramp:
            cpu = bc.step_node_cpu([x for col in collectors for x in col.samples], step.get('t_start'), step.get('t_end'),
                                   cpu_window_s)
            if cpu:
                step['node_cpu_avg'], step['node_cpu_peak'], step['node_cpu_samples'] = cpu['avg'], cpu['peak'], cpu['samples']
                step['node_cpu_settled'] = cpu['settled']
                node_cpu_by_c[step['concurrency']] = cpu
        for st in ramp:
            st.pop('stalled', None)
        stalled_steps = bc.mark_stalled_steps(ramp)
        if stalled_steps and ramp_stop == 'knee_confirmed' and not bc.knee_confirmed_without_stalled(ramp):
            ramp_stop = 'knee_unconfirmed'   # CPU readings for the last steps arrived late: the knee rests on stalled steps
        if stalled_steps:
            cap = bc.analyze_capacity(ramp, target_ms, target_pct)   # without the stalled steps
            logger.info("STALLED RAMP STEPS (throughput collapsed while node CPU was low, excluded from the capacity result): "
                        + "; ".join("c=%d %.0f req/s at %.0f%% CPU" % (st['concurrency'], st['rps'], st['node_cpu_avg'])
                                    for st in stalled_steps))
        if node_cpu_by_c:
            logger.info("NODE CPU PER RAMP STEP (measured): " + "; ".join(
                "c=%d avg %.0f%% peak %.0f%%" % (c, v['avg'], v['peak']) for c, v in sorted(node_cpu_by_c.items())))

        if use_python:
            rates = sorted(r['rps'] for r in runs if r.get('rps'))
            main_rps = rates[len(rates) // 2] if rates else py_result['rps']   # median over the repeats
            repeat = ({"runs": [br.run_stats(r) for r in runs], "run_s": run_s, "rate": target_rate,
                       "concurrency": concurrency} if repeats > 1 else None)
            main_failed = py_result['failed']
            logger.info(("WORST OF %d RUNS (shown in the report details): " % repeats if repeats > 1 else "")
                        + self._python_summary_text(py_result, ramp, ramp_stop))
            report_html = self._python_report_html(py_result, call_desc)
        else:
            repeat = None
            # Generate plot and save it
            results = pd.read_csv(output_path)
            scat  = results.plot.scatter('Percentage served', 'Time in ms')
            scat.set_xlabel('Requests ranked from fastest to slowest (% of all requests)'); scat.set_ylabel('Response time (ms)')
            scat.set_title('How long each request took, fastest to slowest'); scat.set_yscale('log')
            scat.set_ylabel('Response time (ms, log scale)')
            import benchmark_report as br
            br.label_ms_log_axis(scat)
            fig = scat.get_figure()
            buf = io.BytesIO()
            fig.savefig(buf, format='png')
            plt.close(fig)

            # Turn plot into html
            data_uri = base64.b64encode(buf.getvalue()).decode('ascii')
            img_tag = '<img alt="Main run: response time of each request, ranked from fastest to slowest" src="data:image/png;base64,{0}">'.format(data_uri)
            ab_main = bc.parse_ab_text(text_output)
            main_rps = ab_main.get('rps')
            main_failed = ab_main.get('failed')
            report_html = ("<pre> APACHE BENCH CALL: \n" + call_desc + "\n </pre>" + "<h3>Main run: Apache Bench output</h3><pre>"
                           + text_output + "</pre>")
            if ab_main.get('failed'):
                report_html += ("<p><b>Warning:</b> %d requests failed or returned an HTTP error (%d non-2xx "
                                "responses, which ab does not count under \"Failed requests\"). Throughput and "
                                "latency include them. Apache Bench does not say which status codes; the Python "
                                "load generator reports them and shows the first error response.</p>" % (
                                    ab_main['failed'], ab_main.get('non_2xx') or 0))
            ka = bc.parse_ab_keepalive(text_output) if keep_alive else None
            if ka and ka[0] < ka[1] * 0.9:
                report_html += ("<p><b>Warning: connections were not reused.</b> Keep-alive was on (ab -k), but ab reported %d "
                                "keep-alive requests out of %d, so %s requests opened a new connection. ab speaks HTTP/1.0, "
                                "which a server can only keep open when its response has a Content-Length; a chunked or "
                                "streamed response is closed after each request. Results include connection setup. "
                                "Use the Python load generator, which speaks HTTP/1.1, to measure with reused "
                                "connections.</p>" % (ka[0], ka[1], "all" if ka[0] == 0 else "most"))
            if ab_gen and ab_gen['generator_bound']:
                report_html += ("<p><b>Warning: generator-bound.</b> Apache Bench used %.0f%% of one core (it is "
                                "single-threaded), so throughput may be capped by ab and latencies include client-side "
                                "delay. The server's real capacity is likely higher than measured. Lower the concurrency, "
                                "run from a less loaded host, or use vegeta, which uses all cores.</p>" % ab_gen['generator_cpu_pct'])
            report_html += "<h3>Main run: response time of each request, ranked from fastest to slowest</h3>" + img_tag
            ab_det = bc.parse_ab_details(text_output)
            logger.info("BENCHMARK SUMMARY (ab): total=%s failed=%s (non-2xx=%s) rps=%s mean=%sms p50=%s p95=%s p99=%s",
                        ab_det.get('total'), ab_main.get('failed'), ab_main.get('non_2xx'), ab_main.get('rps'),
                        ab_main.get('latency_ms'), ab_det.get('p50'), ab_det.get('p95'), ab_det.get('p99'))
            if ab_gen:
                logger.info("Generator CPU (ab): %.0f%% of one core, generator_bound=%s",
                            ab_gen['generator_cpu_pct'], ab_gen['generator_bound'])

        # Node CPU readings for the main run, without those covering idle or earlier load: the pauses between repeats
        # and, for SSH, the first reading (Kubernetes start-of-run readings are dropped separately).
        all_samples = [x for col in collectors for x in col.samples]
        pause_lag = SSH_READING_SPAN_S
        if self.config.get('collector') == 'ssh':
            pauses = bc.main_run_gaps(all_samples, ab_start, ab_end, pauses, pause_lag)
        elif self.config.get('collector') == 'kubernetes':
            pause_lag = K8S_READING_SPAN_S
            pauses = bc.pauses_to_leave_out(all_samples, ab_start + bc.K8S_METRICS_WINDOW_S, ab_end, pauses, pause_lag)
        main_samples = bc.without_pauses(all_samples, pauses, pause_lag)

        # Black-box inference and capacity summary
        cores = next((col.cores for col in collectors if col.cores), None) or self.config.get('cpu_cores') or None
        # In an open-loop run the load is the rate, not the Concurrency field, so concurrency-based notes do not apply
        open_loop = bool(target_rate)
        main_c = None if open_loop else concurrency
        # Whole-run verdict: did a share of the requests lose seconds while the node was not busy? Then nothing in this
        # run can size the node, and the report says so instead of giving capacity figures.
        if use_python:
            main_stats = {'latency_ms': py_result['latency_ms'], 'p50': py_result['percentiles_ms'][50],
                          'p99': py_result['percentiles_ms'][99]}
        else:
            main_stats = dict(ab_main, **bc.parse_ab_details(text_output))
        main_cpu_readings = [x['cpu_pct'] for x in bc.readings_in_run(
            main_samples, ab_start, ab_end,
            bc.K8S_METRICS_WINDOW_S if self.config.get('collector') == 'kubernetes' else 0.0)[0]]
        main_node_cpu = (sum(main_cpu_readings) / len(main_cpu_readings)) if main_cpu_readings else None
        verdict = bc.inconclusive_verdict(ramp, main_stats, main_node_cpu, retrans)
        if verdict:
            verdict['keep_alive'] = keep_alive
            logger.info(br.inconclusive_summary_text(verdict))
        inferred = bc.infer_utilization([st for st in ramp if not st.get('stalled')], main_rps, cores, main_c) if ramp and not verdict else None
        if inferred:
            measured = [x['cpu_pct'] for x in main_samples if ab_start <= x['t'] <= ab_end]
            logger.info(self._inference_summary_text(inferred, measured))
        summary_html = ""
        if verdict:
            summary_html = br.inconclusive_summary_html(verdict)
        elif cap:
            ctx = {"tested": [st['concurrency'] for st in ramp], "step_seconds": step_s,
                   "ramp_stop_text": bc.RAMP_STOP_TEXT.get(ramp_stop),
                   "gen_bound": any(st.get('gen_bound') for st in ramp), "failed_step": ramp_stop == 'errors',
                   "generator_limited": ramp_stop == 'generator_bound', "ramp_stop": ramp_stop,
                   "collector": self.config.get('collector'), "keep_alive": keep_alive,
                   "pod_cpu_limit": any(getattr(col, 'has_cpu_limit', False) for col in collectors)}
            ctx["repeat"] = repeat
            ctx["stalled"] = [{"concurrency": st['concurrency'], "rps": st['rps'], "cpu": st['node_cpu_avg']}
                              for st in stalled_steps]
            if not use_python and ab_main.get('failed'):
                ctx["main_errors"] = {"failed": ab_main['failed'], "non_2xx": ab_main.get('non_2xx') or 0}
            ctx["node_cpu_by_c"] = node_cpu_by_c
            ctx["cores"] = cores if self.config.get('collector') == 'ssh' else None
            if open_loop and py_result:
                pc = py_result['percentiles_ms']
                ctx["open_loop"] = {"rate": target_rate, "rps": py_result['rps'], "p95": pc[95], "p99": pc[99],
                                    "failed": py_result['failed'], "total": py_result['total'],
                                    "errors": py_result.get('errors')}
            summary_html = br.capacity_summary_html(cap, inferred, ctx)
            logger.info(br.capacity_summary_text(cap, inferred, ctx))
        else:
            if use_python:
                pc = py_result['percentiles_ms']
                main = {"rps": py_result['rps'], "p50": pc[50], "p95": pc[95], "p99": pc[99],
                        "failed": py_result['failed'], "total": py_result['total'],
                        "errors": py_result.get('errors')}
            else:
                main = dict(bc.parse_ab_text(text_output), **bc.parse_ab_details(text_output))
            node_cpu = None
            skip = bc.K8S_METRICS_WINDOW_S if self.config.get('collector') == 'kubernetes' else 0.0
            cpu = [x['cpu_pct'] for x in bc.readings_in_run(main_samples, ab_start, ab_end, skip)[0]]
            if len(cpu) >= 2:   # one reading is not representative of a short run (same rule as the utilization table)
                node_cpu = {"avg": sum(cpu) / len(cpu), "peak": max(cpu),
                            "nodes": len(set(x['node'] for x in main_samples))}
            lines = br.single_run_lines(main, target_ms, target_pct, concurrency, bool(target_rate), target_rate, repeat,
                                        node_cpu)
            summary_html = br.single_run_summary_html(lines)
            logger.info(br.single_run_summary_text(lines))

        conditions = [
            ("Date (UTC)", time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())),
            ("Plugin version", self._plugin_version()),
            ("Target", req_url),
            ("Test mode", self._test_mode_text()),
            ("Load generator", {"python": "Python (asyncio)", "vegeta": "vegeta", "ab": "Apache Bench"}.get(generator, generator)),
            ("Load generator host", "%s (%s CPU cores)" % (platform.node(), os.cpu_count())),
            ("Load generator usage (main run)", self._generator_usage_text(
                py_result or (dict(ab_gen, generator='ab') if ab_gen else None))),
            ("Connections", self._connections_text(keep_alive, generator, text_output if generator == 'ab' else None)),
            ("SSL certificate", None if not is_https else (
                "not checked by Apache Bench (ab never verifies it)" if generator == 'ab' else
                "verified" if verify_ssl else "NOT verified (Trust all SSL certificates is ticked)")),
            ("Request payload", "%d bytes" % len(json.dumps(data))),
            ("Request timeout", "%s s" % timeout_s if generator != 'ab' else None),
            ("Main run repeats", "%d runs, %d s pause between runs (details show the worst run)" % (repeats, REPEAT_PAUSE_S)
                                 if repeats > 1 else None),
            ("Main run", ("%s s at %s req/s (open loop)" % (run_s, target_rate)) if target_rate
                         else ("concurrency %s for %s s (closed loop; Requests is not used)" % (concurrency, run_s)
                               if generator == 'vegeta' else
                               ("%d requests, concurrency %s (closed loop; %s set, extended to run %d s)" % (
                                   py_result['total'], concurrency, num_requests, min_run_s))
                               if min_run_s and py_result['total'] > int(num_requests) else
                               "%s requests, concurrency %s (closed loop)" % (num_requests, concurrency))),
            ("Ramp", ("%s s per step after a %s s warm-up, up to concurrency %s; stopped: %s" % (
                step_s, RAMP_WARMUP_S, max_c, bc.RAMP_STOP_TEXT[ramp_stop])) if ramp else "disabled ('Run a concurrency ramp' is off)"),
            ("Latency target", ("p%d <= %g ms" % (target_pct, float(target_ms))) if target_ms else None),
            ("API node CPU cores (entered)", self.config.get('cpu_cores') or None),
            ("Pod resources (detected)", next((t for t in (getattr(col, 'limits_text', lambda: None)() for col in collectors) if t), None)),
        ]

        # Utilization / ramp sections
        if use_python and py_result:
            main_p50, main_gen_cpu = py_result['percentiles_ms'][50], py_result.get('generator_cpu_pct')
        else:
            main_p50 = None if use_python else bc.parse_ab_details(text_output).get('p50')
            main_gen_cpu = (ab_gen or {}).get('generator_cpu_pct')
        util = self._utilization_html(bc, collectors, ramp, ramp_stop, None if verdict else cap, inferred, cores, ab_start, ab_end, main_c,
                                      main_rps, generator != 'vegeta', main_p50, main_gen_cpu,
                                      self._new_connections(keep_alive, generator, text_output if generator == 'ab' else None),
                                      parts=True, pauses=pauses, pause_lag_s=pause_lag)
        main_desc = conditions[[k for k, _ in conditions].index("Main run")][1]
        ramp_desc = ("%s s steps at concurrency %s" % (step_s, ", ".join(str(st['concurrency']) for st in ramp))) if ramp else ""

        # Return HTML: answer first, then the details
        repeat_html = br.repeat_table_html(repeat["runs"], target_rate, concurrency) if repeat else ""
        # Three labelled blocks, none mixed with another: the ramp (answers the capacity question), the main run
        # (one run at the configured load) and the node's CPU and memory over the whole test.
        ramp_block = br.section_html("Concurrency ramp: %s" % ramp_desc, util["ramp"]) if ramp else ""
        timeline_block = br.section_html(br.timeline_title(bool(ramp)), util["timeline"])
        warnings = util["warnings"]
        if verdict:   # figures stay as evidence, greyed, with no derived notes (peak comparison, "no peak" hints)
            main_block = br.section_html("Main run: %s" % main_desc, report_html + repeat_html + util["main"])
            return (summary_html + br.reference_only_open_html() + ramp_block + main_block + timeline_block + warnings + "</div>"
                    + br.legend_html(open_loop) + br.conditions_html(conditions))
        main_note = (((br.main_rate_note_html(cap, target_rate, main_failed) if open_loop else br.main_run_note_html(cap, main_c, main_rps, bool(ramp) and any(st.get('node_cpu_avg') is not None for st in ramp))) if cap else br.no_peak_note_html(repeats)))
        main_block = br.section_html("Main run: %s" % main_desc, report_html + repeat_html + util["main"] + main_note)
        return (summary_html + ramp_block + main_block + timeline_block + warnings
                + br.legend_html(open_loop) + br.conditions_html(conditions))

    @staticmethod
    def _connections_text(keep_alive, generator, ab_text):
        """What the report says about connections: for Apache Bench with keep-alive, what ab actually achieved."""
        if not keep_alive:
            return "new TCP connection per request"
        ka = MyRunnable._ab_keepalive(generator, ab_text)
        if ka is None:
            return "reused (keep-alive)"
        reused, total = ka
        if reused == 0:
            return "keep-alive requested, but ab reported 0 keep-alive requests, so every request used a new connection"
        if reused < total * 0.9:
            return "keep-alive requested; ab reused connections for %d of %d requests" % (reused, total)
        return "reused (keep-alive)"

    @staticmethod
    def _new_connections(keep_alive, generator, ab_text):
        """True when the generator itself closes a connection per request (the Python generator without keep-alive), so
        its ports sit in TIME_WAIT and can run out. Not for ab: it sends HTTP/1.0 and the server closes first (a 170,000
        request ab run with no connection reuse ran at a steady rate), and vegeta is untested."""
        return generator == 'python' and not keep_alive

    @staticmethod
    def _ab_keepalive(generator, ab_text):
        import benchmark_collectors as bc
        return bc.parse_ab_keepalive(ab_text) if generator == 'ab' and ab_text else None

    def _test_mode_text(self):
        mode = self.config.get('collector', 'none')
        if mode == 'ssh':
            return "SSH (API node CPU and memory read from %s)" % (self.config.get('ssh_hosts') or "the configured hosts")
        if mode == 'kubernetes':
            return "Kubernetes (pod CPU and memory from metrics-server; namespace %s, selector %s)" % (
                self.config.get('k8s_namespace') or 'default', self.config.get('k8s_selector') or '(none)')
        return "Black-box (no access to the API node)"

    @staticmethod
    def _plugin_version():
        """Version from plugin.json. DSS may not expose __file__ for runnables, so also try the plugin's
        python-lib folder on sys.path and the working directory. Returns None (and logs) if not found."""
        import json
        import os
        import sys
        roots = []
        try:
            roots.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
        except NameError:
            pass
        roots += [os.path.join(p, '..') for p in sys.path if p.rstrip('/').endswith('python-lib')]
        roots += [os.getcwd(), os.path.join(os.getcwd(), '..', '..')]
        for root in roots:
            try:
                with open(os.path.join(root, 'plugin.json')) as f:
                    version = json.load(f).get('version')
                if version:
                    return version
            except Exception:
                continue
        import logging
        logging.getLogger(__name__).warning("Could not read the plugin version from plugin.json (looked in %s)",
                       [os.path.abspath(r) for r in roots])
        return None

    # ------------------------------------------------------------------
    @staticmethod
    def _python_summary_text(r, ramp, ramp_stop=None):
        """Plain-text digest of the run for the macro log (survives truncation of the HTML result)."""
        def f(v):
            return "n/a" if v is None else "%.2f" % v
        lines = ["BENCHMARK SUMMARY (%s): total=%d failed=%d wall=%.2fs rps=%s mean=%sms min=%sms max=%sms" % (
            r['generator'], r['total'], r['failed'], r['wall_s'], f(r['rps']), f(r['latency_ms']),
            f(r['min_ms']), f(r['max_ms']))]
        lines.append("Percentiles (ms): " + ", ".join("p%s=%s" % (p, f(v)) for p, v in r['percentiles_ms'].items()))
        if r.get('generator_cpu_pct') is not None:
            lines.append("Generator CPU: %.0f%%, loop lag p99: %s, generator_bound=%s" % (
                r['generator_cpu_pct'], "n/a" if r.get('loop_lag_p99_ms') is None else "%.2fms" % r['loop_lag_p99_ms'], r.get('generator_bound')))
        if r['errors']:
            lines.append("Errors: " + ", ".join("%s x%d" % kv for kv in r['errors'].items()))
            for k, v in (r.get('error_samples') or {}).items():
                lines.append("First %s response body: %s" % (k, v))
        for step in ramp or []:
            lines.append("Ramp c=%s: rps=%s latency=%sms failed=%s gen_cpu=%s%% gen_bound=%s" % (
                step.get('concurrency'), f(step.get('rps')), f(step.get('latency_ms')), step.get('failed'),
                f(step.get('gen_cpu_pct')), step.get('gen_bound')))
        if ramp_stop:
            lines.append("Ramp stopped: %s" % ramp_stop)
        return "\n".join(lines)

    @staticmethod
    def _inference_summary_text(inf, measured=None):
        """Plain-text digest of the black-box inference for the macro log."""
        parts = ["BLACK-BOX INFERENCE: single_request_mean=%.1fms max_rps=%.1f knee=%s%s" % (
            inf['service_time_ms'], inf['max_rps'], inf['saturation_concurrency'],
            "" if inf['saturation_confirmed'] else " (tentative)")]
        pk = inf.get('past_knee')
        if pk and pk['collapsed']:
            parts.append("collapse: %.0f req/s at c=%d (%.0f%% below peak)%s" % (
                pk['worst_rps'], pk['worst_concurrency'], pk['drop_pct'], ", erratic" if pk['erratic'] else ""))
        if measured:
            parts.append("measured_node_cpu_main_run=%.0f%% avg, %.0f%% peak (from the collector; the timing-based "
                         "estimates are omitted)" % (sum(measured) / len(measured), max(measured)))
        else:
            if 'cpu_pct_at_peak' in inf:
                parts.append("est_cpu_at_peak=%.0f%% (cores=%s, from timings%s)" % (
                    inf['cpu_pct_at_peak'], inf['cores'], "; above 100% so only an upper bound" if inf['cpu_pct_at_peak'] > 100 else ""))
            if 'cpu_pct_estimate' in inf:
                parts.append("est_cpu_main_run=%.0f%%%s" % (inf['cpu_pct_estimate'],
                                                           " (main run beyond knee)" if inf['main_beyond_knee'] else ""))
        if 'implied_cpu_ms_per_request' in inf:
            parts.append("implied_cpu_ms_per_request=%.1f" % inf['implied_cpu_ms_per_request'])
        return "; ".join(parts)

    @staticmethod
    def _generator_usage_text(r):
        """How busy the load generator was during the main run (shown in the test conditions)."""
        import os
        if not r or r.get('generator_cpu_pct') is None:
            return None
        unit = "of all %d cores" % (os.cpu_count() or 1) if r['generator'] == 'vegeta' else "of one core"
        text = "CPU %.0f%% %s" % (r['generator_cpu_pct'], unit)
        if r.get('loop_lag_p99_ms') is not None:
            text += "; event-loop lag p99 %.1f ms" % r['loop_lag_p99_ms']
        return text + (" (saturated, see warning)" if r.get('generator_bound') else " (not a limiting factor)")

    def _python_report_html(self, r, call_desc):
        import base64
        import io
        from html import escape as html_escape
        import matplotlib.pyplot as plt

        def fmt(v):
            return "n/a" if v is None else "%.2f" % v

        html = "<pre> " + ("VEGETA" if r['generator'] == 'vegeta' else "PYTHON LOAD GENERATOR") + ": \n" + call_desc + "\n </pre>"
        html += "<h3>Main run: result</h3>"
        html += "<table border='1' cellpadding='4'><tr><th>Requests</th><th>Failed</th><th>Wall time (s)</th>" \
                "<th>Requests/s</th><th>Mean (ms)</th><th>Min (ms)</th><th>Max (ms)</th></tr>"
        html += "<tr><td>%d</td><td>%d</td><td>%.2f</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr></table>" % (
            r['total'], r['failed'], r['wall_s'], fmt(r['rps']), fmt(r['latency_ms']),
            fmt(r['min_ms']), fmt(r['max_ms']))
        html += "<h3>Main run: latency percentiles (successful requests)</h3><table border='1' cellpadding='4'><tr>"
        html += "".join("<th>p%s</th>" % p for p in r['percentiles_ms'])
        html += "</tr><tr>" + "".join("<td>%s ms</td>" % fmt(v) for v in r['percentiles_ms'].values()) + "</tr></table>"
        if r['errors']:
            html += "<h3>Errors</h3><pre>" + "\n".join(
                "%s: %d" % (html_escape(str(k)), v) for k, v in r['errors'].items()) + "</pre>"
            if any(("ertificate" in k or "SSL" in k) for k in list(r['errors']) + list((r.get('error_samples') or {}).values())):
                html += ("<p><b>Tip:</b> these look like SSL certificate errors. If the endpoint uses a self-signed or "
                         "internal certificate, tick <b>Trust all SSL certificates</b> and run again.</p>")
            samples = r.get('error_samples') or {}
            if samples:
                html += "<h3>First error response body</h3><pre>" + "\n".join(
                    "%s: %s" % (html_escape(str(k)), html_escape(v)) for k, v in samples.items()) + "</pre>"
        if r['failed'] == r['total']:
            html += "<p><b>Warning:</b> every request failed, so the latency and requests/s figures are not meaningful.</p>"
        if r.get('generator_bound'):
            html += ("<p><b>Warning: generator-bound.</b> The load generator was close to saturated, so throughput may be "
                     "capped by the generator and latencies include client-side delay. The server's real capacity is "
                     "likely higher than measured. Lower the rate/concurrency, run from a less loaded host, or use "
                     "vegeta.</p>")
        lat = r['sorted_latencies_ms']
        if lat:
            fig, ax = plt.subplots(figsize=(6, 4))
            ax.plot([100.0 * (i + 1) / len(lat) for i in range(len(lat))], lat)
            ax.set_xlabel('Requests ranked from fastest to slowest (% of all requests)'); ax.set_ylabel('Response time (ms)')
            ax.set_title('How long each request took, fastest to slowest'); ax.set_yscale('log')
            ax.set_ylabel('Response time (ms, log scale)')
            import benchmark_report as br
            br.label_ms_log_axis(ax)
            buf = io.BytesIO()
            fig.savefig(buf, format='png'); plt.close(fig)
            data_uri = base64.b64encode(buf.getvalue()).decode('ascii')
            html += "<h3>Main run: response time of each request, ranked from fastest to slowest</h3>"
            html += '<img alt="Main run: response time of each request, ranked from fastest to slowest" src="data:image/png;base64,{0}">'.format(data_uri)
        return html

    # ------------------------------------------------------------------
    def _build_collectors(self, bc):
        mode = self.config.get('collector', 'none')
        if mode == 'ssh':
            hosts = [h.strip() for h in (self.config.get('ssh_hosts') or '').split(',') if h.strip()]
            return [bc.SSHCollector(h, self.config.get('ssh_port') or 22, self.config.get('ssh_user'),
                                    self.config.get('ssh_auth', 'private_key'),
                                    password=self.config.get('ssh_password'),
                                    key_path=self.config.get('ssh_key_path'),
                                    key_text=self.config.get('ssh_key_text'),
                                    passphrase=self.config.get('ssh_passphrase'))
                    for h in hosts]
        if mode == 'kubernetes':
            return [bc.K8sCollector(self.config.get('k8s_namespace') or 'default',
                                    self.config.get('k8s_selector'),
                                    self.config.get('k8s_kubeconfig'),
                                    self.config.get('k8s_context'))]
        return []

    def _utilization_html(self, bc, collectors, ramp, ramp_stop, cap, inferred, cores, ab_start, ab_end, main_c=None,
                          main_rps=None, by_requests=True, main_p50=None, main_gen_cpu=None, new_conn=False, parts=False, pauses=(),
                          pause_lag_s=SSH_READING_SPAN_S):
        """The node-utilization and ramp HTML. parts=False: one string. parts=True: a dict with the pieces, so the caller
        can place each under its own heading: main (node use during the main run), timeline (CPU and memory over the
        whole test), ramp (ramp chart, table and notes) and warnings."""
        import io
        import os
        import base64
        import pandas as pd
        import matplotlib.pyplot as plt

        html = ""
        cut_t0 = cut_t1 = None   # where the whole-test CPU/memory chart starts and ends in html
        errors = [e for col in collectors for e in col.errors]
        samples = [s for col in collectors for s in col.samples]
        if collectors and not errors and not samples:
            import benchmark_report as br
            html += br.no_utilization_note_html(self.config.get('collector'), ab_end - ab_start, main_rps, main_c, by_requests, main_p50, main_gen_cpu,
                                                0, new_conn, ramp)
        if samples:
            df = pd.DataFrame(samples)
            window = df[(df.t >= ab_start) & (df.t <= ab_end)]
            for start, end in pauses:   # the start of the run and the idle gaps between repeated main runs are not part of the run
                window = window[~((window.t > start) & (window.t <= end + pause_lag_s))]
            readings = int(window.groupby('node').size().max()) if not window.empty else 0
            in_run = readings >= 2   # one reading averages a window longer than a short run, so it is not usable
            if not in_run:
                import benchmark_report as br
                html += br.no_utilization_note_html(self.config.get('collector'), ab_end - ab_start, main_rps, main_c, by_requests,
                                                    main_p50, main_gen_cpu, readings, new_conn, ramp)
            if in_run:
                kube = self.config.get('collector') == 'kubernetes'
                skipped = 0
                if kube:   # leave out readings whose window began before the run, if enough readings remain
                    steady = window[window.t >= ab_start + bc.K8S_METRICS_WINDOW_S]
                    if len(steady) < len(window) and int(steady.groupby('node').size().max() or 0) >= 2:
                        skipped, window = len(window) - len(steady), steady
                summary = window.groupby('node').agg(avg_cpu=('cpu_pct', 'mean'), peak_cpu=('cpu_pct', 'max'),
                                                     avg_mem_mb=('mem_used_mb', 'mean'), peak_mem_mb=('mem_used_mb', 'max'),
                                                     samples=('t', 'count')).round(1)
                summary.columns = ["Avg CPU (%)", "Peak CPU (%)", "Avg memory (MiB)", "Peak memory (MiB)", "Samples"]
                summary.index.name = "Pod" if kube else "Host"
                html += "<h3>API node utilization during the main run (measured: %s)</h3>" % self.config.get('collector')
                html += summary.to_html()
                notes = []
                if int(summary["Samples"].min()) < 3:
                    notes.append("Some rows rest on fewer than 3 samples, so average and peak are not meaningful (a Kubernetes "
                                 "sample appears only about every 15 s). Use a longer run.")
                if kube:
                    cores_k = next((col.cores for col in collectors if getattr(col, 'cores', None)), None)
                    notes.append("CPU is a share of the pod's CPU limit (or request): 100%% = %g core%s." % (cores_k, "" if cores_k == 1 else "s")
                                 if cores_k else
                                 "The measured pods have no CPU limit or request, so CPU is cores used x 100 (100% = one core), "
                                 "not a share of a limit.")
                    if skipped:
                        notes.append("Average and peak leave out %s of the run: each reading averages usage over "
                                     "metrics-server's window (about 15 s), so one near the start also covers %s."
                                     % ("the first reading" if skipped == 1 else "the first %d readings" % skipped,
                                        "the end of the ramp" if ramp else "idle time before the load"))
                    elif int((window.t < ab_start + bc.K8S_METRICS_WINDOW_S).sum()):
                        early = int(window[window.t < ab_start + bc.K8S_METRICS_WINDOW_S].groupby('node').size().max())
                        notes.append("<b>%d of the %d reading%s per pod cover%s time before the main run began</b> (%s), and "
                                     "%s kept because too few readings would remain without %s. So the average %s; the peak is "
                                     "the better figure. A main run of at least 60 s avoids this." % (
                                         early, readings, "" if readings == 1 else "s", "s" if early == 1 else "",
                                         "the end of the ramp" if ramp else "idle time",
                                         "is" if early == 1 else "are", "it" if early == 1 else "them",
                                         "may not reflect the main run" if ramp else "is understated"))
                    else:   # no reading's window reaches back before the run
                        notes.append("Each reading averages pod usage over about the previous 15 s (metrics-server's window); "
                                     "all those used here were taken at least that long after the main run began.")
                left_out = []
                if any(start < ab_start for start, _ in pauses):
                    left_out.append("the first second of the run (its reading mostly shows the time before it)")
                if any(start >= ab_start for start, _ in pauses):
                    left_out.append("the idle pauses between the repeated runs")
                if left_out:
                    notes.append("Average, peak and Samples leave out %s." % " and ".join(left_out))
                for n in notes:
                    html += "<p><i>%s</i></p>" % n
            if in_run or ramp:   # a chart with no reading in the run (and no ramp steps) would be empty
                cut_t0 = len(html)
                fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(8, 6))
                for node, g in df.groupby('node'):
                    marker = 'o' if len(g) <= 30 else None   # few readings (metrics-server): show where each one is
                    ax1.plot(g.t, g.cpu_pct, label=node, marker=marker, markersize=4)
                    ax2.plot(g.t, g.mem_used_mb, label=node, marker=marker, markersize=4)
                for ax in (ax1, ax2):
                    ax.axvspan(ab_start, ab_end, color='grey', alpha=0.15)
                for i, st in enumerate(ramp or []):   # light bands mark the ramp steps
                    if st.get('t_start') is None:
                        continue
                    for ax in (ax1, ax2):
                        ax.axvspan(st['t_start'], st['t_end'], color='tab:blue' if i % 2 == 0 else 'tab:orange', alpha=0.08)
                    ax1.text((st['t_start'] + st['t_end']) / 2, 1.01 if i % 2 == 0 else 1.07, "c=%d" % st['concurrency'], fontsize=7, ha='center',
                             transform=ax1.get_xaxis_transform())
                ax1.set_ylabel('API node CPU use (%)'); ax2.set_ylabel('API node memory in use (MiB)'); ax2.set_xlabel('Time since the test started (seconds)')
                ax1.legend(fontsize=7)
                # Memory axis runs from 0 to the node's total (or limit) so a few MiB of noise does not look like a spike and the
                # headroom is visible; the dashed line marks that total. Without a known total, fall back to 0..1.15 x peak.
                totals = df['mem_total_mb'].dropna() if 'mem_total_mb' in df else []
                total = float(totals.max()) if len(totals) else None
                if total:
                    ax2.axhline(total, color='grey', linestyle='--', linewidth=1)
                    ax2.text(0.99, 0.94, "total %.0f MiB" % total, transform=ax2.transAxes, fontsize=7, ha='right', va='top')
                ax2.set_ylim(0, (total or float(df.mem_used_mb.max())) * 1.1)
                buf = io.BytesIO()
                fig.savefig(buf, format='png'); plt.close(fig)
                html += '<img alt="API node CPU and memory over time, with the main run{1} marked" src="data:image/png;base64,{0}">'.format(base64.b64encode(buf.getvalue()).decode('utf-8'), " and ramp steps" if ramp else "")
                caption = "Grey area = main run"
                if ramp:
                    caption += "; blue and orange bands = ramp steps (c = concurrent requests)"
                caption += ". " + ("Kubernetes: pod usage from metrics-server (coarse resolution, CPU % relative to the pod limit/request, "
                                   "or cores used x 100 when the pod has no limit or request)."
                                   if self.config.get('collector') == 'kubernetes' else
                                   "SSH: whole-host CPU/memory (MemTotal-MemAvailable).")
                html += "<p><i>%s</i></p>" % caption
                cut_t1 = len(html)

        cut_r0 = len(html)
        if ramp:
            import benchmark_report as br
            t = (cap or {}).get('target')
            chart = br.ramp_chart_html(ramp, cap, t['ms'] if t else None, t['percentile'] if t else 95)
            if chart:
                html += "<h3>Ramp: throughput and response time by concurrency (measured from outside the node)</h3>" + chart
            html += "<h3>Ramp: results per concurrency level (measured from outside the node)</h3>"
            html += br.ramp_table_html(ramp, cap, "of all %d cores" % (os.cpu_count() or 1) if self.config.get('load_generator') == "vegeta" else "of one core")
            html += br.ramp_failures_html(ramp)
            if self.config.get('collector') == 'kubernetes':
                html += br.ramp_cpu_lag_note_html(ramp, ramp_step_seconds(self.config))
                html += br.ramp_no_cpu_note_html([st['concurrency'] for st in ramp if st.get('node_cpu_avg') is None],
                                                 ramp_step_seconds(self.config))
            if ramp_stop:
                html += "<p>Ramp stopped at concurrency %d because %s.%s</p>" % (
                    ramp[-1]['concurrency'], bc.RAMP_STOP_TEXT[ramp_stop],
                    " Steps marked stalled were not counted towards the knee." if cap and any(st.get('stalled') for st in ramp) else "")
            if any(step.get('gen_bound') for step in ramp):
                html += ("<p><b>Warning:</b> the load generator was near saturation in some ramp steps (see the load generator "
                         "CPU column), so those results may reflect the generator, not the node.</p>")
            if samples:   # measured CPU replaces the timing-based estimate, which can contradict it
                if self.config.get('collector') == 'ssh':
                    html += br.measured_cpu_details_html(ramp, cores)
            else:
                html += br.cpu_details_html(inferred, cores, main_c)

        cut_r1 = len(html)
        if errors:
            html += "<h3>Collector warnings</h3><pre>" + "\n".join(errors) + "</pre>"
        if cut_t0 is None:
            cut_t0 = cut_t1 = cut_r0
        if not parts:
            return html
        return {"main": html[:cut_t0] + html[cut_t1:cut_r0], "timeline": html[cut_t0:cut_t1],
                "ramp": html[cut_r0:cut_r1], "warnings": html[cut_r1:]}
