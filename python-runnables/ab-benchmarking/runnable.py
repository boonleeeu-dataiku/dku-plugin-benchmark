# This file is the actual code for the Python runnable ab-benchmarking
from dataiku.runnables import Runnable
from dataiku.customrecipe import *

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
        import subprocess
        import time
        import benchmark_collectors as bc
        import pandas as pd
        import matplotlib
        matplotlib.use('Agg')

        # Prerequisites: apache bench installed on your machine


        if shutil.which("ab") is None:
            raise Exception("Apache Bench (ab) is not installed or not on the PATH of the DSS host. "
                            "Install it first, e.g. 'apt install apache2-utils' (Debian/Ubuntu), "
                            "'yum install httpd-tools' (RHEL/CentOS) or 'brew install httpd' (macOS).")

        # Required variables

        url            = self.config.get('url'           )
        service        = self.config.get('service'       )
        endpoint       = self.config.get('endpoint'      )
        endpoint_type  = self.config.get('endpoint_type' )
        post_variables = self.config.get('post_variables')
        num_requests   = self.config.get('num_requests'  )
        concurrency    = self.config.get('concurrency'   )
        api_key        = self.config.get('api_key'       )

        ## endpoint types:
        endpoints = {"prediction"     : "predict", 
                     "code"           : "run"    , 
                     "sql_query"      : "query"  , 
                     "dataset_lookup" : "lookup" }

        # Make it work for Python 2+3 and with Unicode
        try:
            to_unicode = unicode
        except NameError:
            to_unicode = str

        # Define data
        data = json.loads(post_variables)
        
        # Work with absolute paths in the current working directory
        cwd         = os.getcwd()
        data_path   = os.path.join(cwd, 'data.json')
        output_path = os.path.join(cwd, 'output.csv')
        figure_path = os.path.join(cwd, 'figure.png')

        # Write JSON file
        with open(data_path, 'w') as outfile:
            json.dump(data, outfile)

        # Build request URL
        req_url = url + "/public/api/v1/" + service + "/" + endpoint + "/" + endpoints[endpoint_type]

        def build_ab_args(n, c, csv_path=None):
            # Argument list (no shell, so config values cannot inject commands)
            args = ["ab"]
            if csv_path:
                args += ["-e", csv_path]
            if api_key:
                args += ["-A", api_key + ":"]
            args += ["-n", str(n), "-c", str(c), "-l",
                     "-p", data_path, "-T", "application/json", req_url]
            return args

        ab_args = build_ab_args(num_requests, concurrency, output_path)
        ab_call = " ".join(ab_args)

        # Optional ramp (black-box inference): short runs at increasing concurrency
        ramp = []
        if self.config.get('infer_utilization', True):
            ramp_n = min(int(num_requests), 200)
            c = 1
            while c <= int(concurrency):
                out = subprocess.check_output(build_ab_args(ramp_n, c)).decode('utf-8')
                step = bc.parse_ab_text(out)
                step['concurrency'] = c
                ramp.append(step)
                if c == int(concurrency):
                    break
                c = min(c * 2, int(concurrency))

        # Start the agentless collectors (if any) around the main run
        collectors = self._build_collectors(bc)
        t0 = time.time()
        for col in collectors:
            col.start(t0)
        baseline = 3 if collectors else 0
        time.sleep(baseline)
        ab_start = time.time() - t0

        # Make call and get text output of Apache Bench Call
        try:
            text_output = subprocess.check_output(ab_args)
        finally:
            ab_end = time.time() - t0
            time.sleep(baseline)
            for col in collectors:
                col.stop()

        # Generate plot and save it
        results = pd.read_csv(output_path)
        scat  = results.plot.scatter('Percentage served', 'Time in ms')
        fig = scat.get_figure()
        fig.savefig(figure_path)

        # Turn plot into html
        data_uri = base64.b64encode(open(figure_path, 'rb').read()).decode('utf-8').replace('\n', '')
        img_tag = '<img src="data:image/png;base64,{0}">'.format(data_uri)

        # Utilization section
        main_rps = bc.parse_ab_text(text_output.decode('utf-8')).get('rps')
        util_html = self._utilization_html(bc, collectors, ramp, main_rps, ab_start, ab_end)

        # Return HTML
        return "<pre> APACHE BENCH CALL: \n" + ab_call + "\n </pre>" + "<pre>" + text_output.decode('utf-8') + "</pre>" + img_tag + util_html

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

    def _utilization_html(self, bc, collectors, ramp, main_rps, ab_start, ab_end):
        import io
        import base64
        import pandas as pd
        import matplotlib.pyplot as plt

        html = ""
        errors = [e for col in collectors for e in col.errors]
        samples = [s for col in collectors for s in col.samples]
        cores = next((col.cores for col in collectors if col.cores), None) or self.config.get('cpu_cores') or None

        if samples:
            df = pd.DataFrame(samples)
            window = df[(df.t >= ab_start) & (df.t <= ab_end)]
            if window.empty:
                window = df
                errors.append("No samples inside the benchmark window (sampling interval longer than the run?); "
                              "summary uses the full collection period.")
            summary = window.groupby('node').agg(avg_cpu=('cpu_pct', 'mean'), peak_cpu=('cpu_pct', 'max'),
                                                 avg_mem_mb=('mem_used_mb', 'mean'), peak_mem_mb=('mem_used_mb', 'max'),
                                                 samples=('t', 'count')).round(1)
            html += "<h3>API node utilization (measured: %s)</h3>" % self.config.get('collector')
            html += summary.to_html()
            fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(8, 6))
            for node, g in df.groupby('node'):
                ax1.plot(g.t, g.cpu_pct, label=node)
                ax2.plot(g.t, g.mem_used_mb, label=node)
            for ax in (ax1, ax2):
                ax.axvspan(ab_start, ab_end, color='grey', alpha=0.15)
            ax1.set_ylabel('CPU %'); ax2.set_ylabel('Memory used (MiB)'); ax2.set_xlabel('seconds')
            ax1.legend(fontsize=7)
            buf = io.BytesIO()
            fig.savefig(buf, format='png'); plt.close(fig)
            html += '<img src="data:image/png;base64,{0}">'.format(base64.b64encode(buf.getvalue()).decode('utf-8'))
            html += "<p><i>Shaded area = benchmark run. SSH: whole-host CPU/memory (MemTotal-MemAvailable). " \
                    "Kubernetes: pod usage from metrics-server (coarse resolution, CPU % relative to the pod limit/request).</i></p>"

        inferred = bc.infer_utilization(ramp, main_rps, cores) if ramp else None
        if ramp:
            html += "<h3>Black-box inference (no node access)</h3>"
            html += pd.DataFrame(ramp)[['concurrency', 'rps', 'latency_ms', 'failed']].to_html(index=False)
            if inferred:
                html += "<p>Service time at concurrency 1: %.1f ms. Max throughput observed: %.1f req/s. " % (
                    inferred['service_time_ms'], inferred['max_rps'])
                if inferred['saturation_concurrency']:
                    html += "Throughput stops scaling after concurrency %d (likely CPU saturation). " % inferred['saturation_concurrency']
                if 'cpu_pct_estimate' in inferred:
                    html += "Estimated CPU utilization during the main run (U = X x S / %s cores): ~%.0f%%. " % (
                        cores, inferred['cpu_pct_estimate'])
                else:
                    html += "Set 'CPU cores of the API node' to get a CPU estimate. "
                html += "This is an approximation that assumes no other workload and ignores network time in S.</p>"

        if errors:
            html += "<h3>Collector warnings</h3><pre>" + "\n".join(errors) + "</pre>"
        return html
