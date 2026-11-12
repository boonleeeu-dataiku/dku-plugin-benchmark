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

        # Build AB call as an argument list (no shell, so config values cannot inject commands)
        ab_args = ["ab", "-e", output_path]
        if api_key:
            ab_args += ["-A", api_key + ":"]
        ab_args += ["-n", str(num_requests), "-c", str(concurrency), "-l",
                    "-p", data_path, "-T", "application/json", req_url]
        ab_call = " ".join(ab_args)

        # Make call and get text output of Apache Bench Call
        text_output = subprocess.check_output(ab_args)

        # Generate plot and save it
        results = pd.read_csv(output_path)
        scat  = results.plot.scatter('Percentage served', 'Time in ms')
        fig = scat.get_figure()
        fig.savefig(figure_path)

        # Turn plot into html
        data_uri = base64.b64encode(open(figure_path, 'rb').read()).decode('utf-8').replace('\n', '')
        img_tag = '<img src="data:image/png;base64,{0}">'.format(data_uri)

        # Return HTML
        return "<pre> APACHE BENCH CALL: \n" + ab_call + "\n </pre>"+ "<pre>" + text_output.decode('utf-8') + "</pre>"+ img_tag
        
