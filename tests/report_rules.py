"""Rules every report must pass, checked against the truth of a simulated run (see simulator.py).

check(run) returns a list of "rule: what is wrong" strings; an empty list means the report is consistent.
"""
import re
from html.parser import HTMLParser

from simulator import node_cpu

CPU_MARGIN = 3.0   # percentage points

# Rules that currently fail because of a fault in the plugin (see TEST_PLAN.md). The scenario tests ignore these;
# test_known_faults.py expects each one to fail, so a fix is noticed. Remove an entry when its fault is fixed.
KNOWN_FAULT_RULES = (
    "failed-capacity",  # F1
    "node-saturation",  # F2
    "cores-note",       # F3
    "advice-step",      # F4
    "advice-ssh",       # F5
    "rate-zero",        # F6
    "overload",         # F7 and F11
    "vegeta-drain",     # F8
    "log-cpu",          # F9
    "ssh-ramp-cpu",     # F10
    "slow-server",      # F12
    "short-run-note",   # F13
)
VOID_TAGS = {"img", "br", "hr", "meta", "input"}


class Report(HTMLParser):
    """The parts of a report the rules look at: headings, tables, pictures and the text."""

    def __init__(self, html):
        HTMLParser.__init__(self)
        self.headings, self.tables, self.images, self.broken = [], [], [], []
        self.parts = []          # visible text
        self.summary = []        # text of the first box
        self._stack, self._divs = [], []
        self._heading = None
        self._table = self._cell = None
        self._details = 0
        self.body = []           # text outside the collapsed "how to read" and "test conditions" blocks
        self.feed(html)
        self.close()
        self.broken += ["<%s> never closed" % t for t in self._stack]
        clean = lambda parts: re.sub(r"\s+([.,;:)])", r"\1", " ".join(" ".join(parts).split()))
        self.text, self.summary, self.body = clean(self.parts), clean(self.summary), clean(self.body)

    def section(self):
        return next((d for d in reversed(self._divs) if d), "")

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.images.append((self.section(), dict(attrs).get("alt", "")))
        if tag in VOID_TAGS:
            return
        self._stack.append(tag)
        if tag == "div":
            self._divs.append("")
        elif tag in ("h2", "h3"):
            self._heading = [tag, []]
        elif tag == "details":
            self._details += 1
        elif tag == "table":
            heading = self.headings[-1][2] if self.headings else ""
            self._table = {"section": self.section(), "heading": heading, "rows": []}
            self.tables.append(self._table)
        elif tag == "tr" and self._table is not None:
            self._table["rows"].append([])
        elif tag in ("td", "th") and self._table is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if not self._stack or self._stack[-1] != tag:
            self.broken.append("</%s> without a matching opening tag" % tag)
            return
        self._stack.pop()
        if tag == "div":
            self._divs.pop()
        elif tag == "details":
            self._details -= 1
        elif tag in ("h2", "h3") and self._heading:
            text = " ".join("".join(self._heading[1]).split())
            if tag == "h2" and self._divs:
                self._divs[-1] = text
            self.headings.append((tag, self.section(), text))
            self._heading = None
        elif tag == "table":
            self._table = None
        elif tag in ("td", "th") and self._table is not None:
            self._table["rows"][-1].append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data):
        self.parts.append(data)
        if self.section() in ("Capacity summary", "Run summary", "Results not conclusive") and len(self._divs) == 1:
            self.summary.append(data)
        if not self._details:
            self.body.append(data)
        if self._heading:
            self._heading[1].append(data)
        if self._cell is not None:
            self._cell.append(data)

    def table(self, heading_start):
        """Rows of the first table under a heading that starts like this, as dicts keyed by the header row."""
        for t in self.tables:
            if t["heading"].startswith(heading_start) and t["rows"]:
                head = t["rows"][0]
                return [dict(zip(head, row)) for row in t["rows"][1:]
                        if len(row) == len(head) and any(row[1:])]   # pandas adds a row holding only the index name
        return []


def number(text):
    m = re.search(r"-?\d+(\.\d+)?", text or "")
    return float(m.group(0)) if m else None


def _close(shown, true, slack=0.02):
    return shown is not None and abs(shown - true) <= max(1.0, slack * true)


def _worst(loads):
    return max(loads, key=lambda l: (l.failed / float(l.total), l.p99 or 0))


# ---------------------------------------------------------------------------
def _mostly_failed(load):
    return load.failed > 0.01 * load.total


def _unusable(run):
    """Agreed rule: with more than 1% failures at every ramp level (or in a single closed-loop run) there is no
    capacity to report."""
    if run.ramp:
        return all(map(_mostly_failed, run.ramp))
    return run.config.get("loop_type") != "open" and _mostly_failed(_worst(run.main))


def html_rules(run, rep):
    out = ["html: " + b for b in rep.broken]
    for word in re.findall(r"\b(None|nan|NaN)\b", rep.text):
        out.append("text: the report prints %r" % word)
    for a in re.findall(r"(\d+(?:\.\d+)?%) to \1(?!\d)", rep.text):
        out.append("text: a range from %s to %s" % (a, a))
    if "n/a" in rep.summary:
        out.append("%s: the summary contains n/a" % ("failed-capacity" if _unusable(run) else "text"))
    if "<script" in run.html:
        out.append("html: text from the server is not escaped")
    if any(l.failed for l in run.world.loads) and re.search(r"(?<![\d.])0\.0%", rep.body):
        out.append("rate-zero: failed requests shown as 0.0%")
    return out


def label_rules(run, rep):
    out = []
    ramp_on = bool(run.ramp)
    titles = [s for tag, s, _ in rep.headings if tag == "h2"]
    if not any(t.startswith("Main run:") for t in titles):
        out.append("labels: no block titled 'Main run: ...'")
    if ramp_on != any(t.startswith("Concurrency ramp:") for t in titles):
        out.append("labels: the ramp block %s" % ("is missing" if ramp_on else "appears with the ramp off"))
    unlabelled_ok = r"Errors|First error response body|API node utilization \(\w+\)|Collector warnings"
    for tag, section, title in rep.headings:
        if tag != "h3":
            continue
        if not re.search(r"(?i)main (\S+[- ])?run|\bramp\b", title) and not re.fullmatch(unlabelled_ok, title):
            out.append("labels: heading says neither main run nor ramp: %r" % title)
        if section.startswith("Concurrency ramp") and re.search(r"(?i)main run", title):
            out.append("labels: main-run heading inside the ramp block: %r" % title)
        if section.startswith("Main run") and title.startswith("Ramp"):
            out.append("labels: ramp heading inside the main-run block: %r" % title)
    if not ramp_on:
        # advice to switch the ramp on is fine; anything else that mentions a ramp is not
        texts = [s for s in re.split(r"(?<=\.)\s+", rep.body) if "concurrency ramp" not in s]
        texts += [t for _, _, t in rep.headings] + [alt for _, alt in rep.images]
        for t in texts:
            if re.search(r"(?i)\bramp\b", t):
                out.append("labels: ramp mentioned with the ramp off: %r" % t[:90])
    return out


def _slower_than_a_step(run):
    return any(l.end - l.start > (run.config.get("ramp_step_seconds") or 5) + 1 for l in run.ramp) \
        and run.world.mode != "kubernetes"


def _throughput_rule(run):
    drain = run.config["load_generator"] == "vegeta" and (run.world.server.tail or run.world.server.straggler_s)
    return "vegeta-drain" if drain else "counts"


def count_rules(run, rep):
    """Requests, failures and throughput equal the server's, wherever they appear."""
    out = []
    worst = _worst(run.main)
    generator = run.config["load_generator"]
    if generator != "ab":
        row = (rep.table("Main run: result") or [{}])[0]
        if number(row.get("Requests")) != worst.total or number(row.get("Failed")) != worst.failed:
            out.append("counts: main-run table says %s requests, %s failed; sent %d, %d failed"
                       % (row.get("Requests"), row.get("Failed"), worst.total, worst.failed))
        if not _close(number(row.get("Requests/s")), worst.rps):
            out.append("%s: main-run requests/s %s, true %.1f" % (_throughput_rule(run), row.get("Requests/s"), worst.rps))
        pcts = (rep.table("Main run: latency percentiles") or [{}])[0]
        for p, true in (("p50", worst.p50), ("p95", worst.p95), ("p99", worst.p99)):
            shown_right = number(pcts.get(p)) is None if true is None else _close(number(pcts.get(p)), true)
            if not shown_right:
                out.append("counts: main-run %s %s, true %s ms" % (p, pcts.get(p), true))
        if "total=%d failed=%d" % (worst.total, worst.failed) not in run.log:
            out.append("counts: the log does not report total=%d failed=%d" % (worst.total, worst.failed))
    elif "Complete requests:      %d" % worst.total not in rep.text.replace("  ", " ") \
            and "Complete requests: %d" % worst.total not in rep.text:
        out.append("counts: ab output with %d requests is missing" % worst.total)

    if len(run.main) > 1:
        rows = rep.table("Main open-loop run") or rep.table("Main closed-loop run")
        if len(rows) != len(run.main):
            out.append("counts: repeat table has %d rows for %d runs" % (len(rows), len(run.main)))
        for row, load in zip(rows, run.main):
            if number(row.get("Failed")) != load.failed or not _close(number(row.get("Requests/s")), load.rps):
                out.append("counts: repeat row %s shows %s failed at %s req/s; true %d at %.1f" % (
                    row.get("Run"), row.get("Failed"), row.get("Requests/s"), load.failed, load.rps))

    if run.ramp:
        rows = rep.table("Ramp: results per concurrency level")
        rule = _throughput_rule(run)
        if [number(r.get("Concurrent requests")) for r in rows] != [l.concurrency for l in run.ramp]:
            out.append("counts: ramp table levels differ from the levels run")
        for row, load in zip(rows, run.ramp):
            if not _close(number(row.get("Requests/s")), load.rps) or number(row.get("Failed")) != load.failed:
                out.append("%s: ramp c=%d shows %s req/s, %s failed; true %.1f, %d" % (
                    rule, load.concurrency, row.get("Requests/s"), row.get("Failed"), load.rps, load.failed))
        drawn = [(x, y) for x, y in run.world.plots if x == [l.concurrency for l in run.ramp]]
        if len(run.ramp) >= 2 and not _slower_than_a_step(run) and (
                not drawn or any(not _close(y, l.rps) for y, l in zip(drawn[0][1], run.ramp))):
            out.append("%s: the ramp chart does not plot the measured throughput" % rule)
    return out


CAPACITY_FIGURES = r"Peak throughput: about|Recommended concurrency:|Safe ceiling \(tested\)"


def conclusion_rules(run, rep):
    """Verdicts and advice are justified by what happened."""
    out = []
    unusable = _unusable(run)
    if unusable and (re.search(CAPACITY_FIGURES, rep.summary) or not re.search(r"(?i)not usable|not conclusive", rep.summary)):
        out.append("failed-capacity: almost no level succeeded, but the summary does not say the results are unusable")
    for m in re.finditer(r"(?:Recommended concurrency: |Safe ceiling \(tested\): )(\d+)", rep.summary):
        level = [l for l in run.ramp if l.concurrency == int(m.group(1))]
        if not level:
            out.append("conclusion: concurrency %s is advised but was not tested" % m.group(1))
        elif level[0].failed and not all(l.failed for l in run.ramp):
            out.append("conclusion: concurrency %s is advised although its requests failed" % m.group(1))
    if run.ramp and "Tick Run a concurrency ramp" in rep.summary:
        out.append("slow-server: the ramp ran, but the summary says to switch it on")
    if re.search(r"about 0 requests/s", rep.summary) and any(l.total > l.failed for l in run.main):
        out.append("slow-server: says about 0 requests/s although requests were answered")
    if run.world.server.generator_cpu > 0.8:
        if re.search(CAPACITY_FIGURES, rep.summary) or "limited by the load generator" not in rep.summary:
            out.append("conclusion: the load generator was saturated but the summary reports node capacity")
    best, stalled = 0.0, []
    for l in run.ramp:
        if l.rps < 0.8 * best and l.cpu < 30 and run.world.mode != "none":
            stalled.append(l.concurrency)
        else:
            best = max(best, l.rps)
    if stalled and re.search(CAPACITY_FIGURES, rep.summary):
        out.append("conclusion: steps %s stalled but the summary still gives capacity figures" % stalled)
    failed = sum(l.failed for l in run.main)
    if failed:
        if re.search(r"(?i)no failures|looks sustainable", rep.summary):
            out.append("conclusion: the summary says there were no failures, but %d requests failed" % failed)
        if not re.search(r"(?i)fail|rejected", rep.summary):
            out.append("conclusion: %d requests failed and the summary does not mention it" % failed)

    clean = [l for l in run.ramp if not l.failed and l.concurrency not in stalled]
    m = re.search(r"Peak throughput: about (\d+) requests/s, reached with (\d+) concurrent", rep.summary)
    if run.ramp and clean:
        peak = max(l.rps for l in clean)
        if m and not _close(float(m.group(1)), peak):
            out.append("conclusion: summary peak %s req/s, true %.0f" % (m.group(1), peak))
        r = re.search(r"Recommended concurrency: (\d+)", rep.summary)
        if r:
            want = min(l.concurrency for l in clean if l.rps >= 0.9 * peak)
            if int(r.group(1)) != want:
                out.append("conclusion: recommended concurrency %s, expected %d" % (r.group(1), want))

    overloaded_ok = failed or (run.world.mode != "none" and _worst(run.main).cpu >= 85)
    if "overloaded" in rep.body and not overloaded_ok:
        out.append("overload: says the node was overloaded without failures or a CPU reading showing it")

    if run.world.mode == "none":
        return out
    busiest = max(run.world.server.nodes)
    main_cpu = node_cpu(_worst(run.main).cpu, busiest)
    if "The node was not the limit" in rep.text:
        peak = max((l.rps for l in clean), default=None)
        peak_cpu = next((node_cpu(l.cpu, busiest) for l in clean if l.rps == peak), main_cpu)
        if peak_cpu >= 70:
            out.append("%s: 'the node was not the limit' while it reached %.0f%% CPU"
                       % ("failed-capacity" if unusable else "conclusion", peak_cpu))
    if "The API node was saturated" in rep.text and main_cpu < 90 - CPU_MARGIN:
        out.append("conclusion: 'saturated' while the main run used %.0f%% CPU" % main_cpu)
    if not run.ramp and main_cpu >= 95 and rep.table("API node utilization during") \
            and "The API node was saturated" not in rep.summary:
        rule = "node-saturation" if len(run.world.server.nodes) > 1 else "conclusion"
        out.append("%s: a node was at %.0f%% CPU and the summary does not say it was saturated" % (rule, main_cpu))
    for m in re.finditer(r"(?:pod is at its CPU limit|already at) \(?about (\d+)%", rep.summary):
        if float(m.group(1)) > node_cpu(max(l.cpu for l in run.ramp + run.main), busiest) + CPU_MARGIN:
            out.append("conclusion: CPU limit claim of %s%% is above anything the node used" % m.group(1))
    return out


# ---------------------------------------------------------------------------
def _clean_main_readings(run):
    """Readings inside the main run whose whole span was spent under the main run's load (no ramp, pause or idle)."""
    start, end = run.main[0].start, run.main[-1].end
    return [(t, span) for t, span in run.world.readings(end + 60)   # late ones too: the macro waits for them
            if start <= t <= end and any(l.start - 0.05 <= t - span and t <= l.end + 0.05 for l in run.main)]


def cpu_rules(run, rep):
    """Measured CPU is right, and the notes about which readings were used are true."""
    if run.world.mode == "none":
        return []
    out = []
    factors = {"%s-%d" % ("pod" if run.world.mode == "kubernetes" else "node", i + 1): f
               for i, f in enumerate(run.world.server.nodes)}
    rows = rep.table("API node utilization during")
    admitted = re.search(r"\d+ of the \d+ readings? per (pod|host) covers? time before the main run began", rep.text)
    contaminated = False
    if rows:
        if len(rows) != len(factors):
            out.append("cpu: %d rows in the table for %d nodes" % (len(rows), len(factors)))
        for row in rows:
            name = next((v for v in row.values() if v in factors), None)
            true = node_cpu(_worst(run.main).cpu, factors.get(name, 1.0))
            shown = {k: number(row.get(k)) for k in ("Avg CPU (%)", "Peak CPU (%)", "Samples")}
            contaminated = shown["Samples"] > len(_clean_main_readings(run))
            if not admitted:
                if contaminated:
                    out.append("cpu: the table uses %d readings but only %d cover the main run alone, and no note says so"
                               % (shown["Samples"], len(_clean_main_readings(run))))
                for key in ("Avg CPU (%)", "Peak CPU (%)"):
                    if abs(shown[key] - true) > CPU_MARGIN:
                        out.append("cpu: main-run %s %.1f, true %.1f" % (key, shown[key], true))
        if len(rows) == 1:
            average, highest = number(rows[0].get("Avg CPU (%)")), number(rows[0].get("Peak CPU (%)"))
            summary = re.search(r"CPU averaged (\d+)% \(peak (\d+)%\) during this run", rep.summary)
            if summary and abs(float(summary.group(1)) - average) > 1:
                out.append("cpu: summary says %s%% but the table says %.1f%%" % (summary.group(1), average))
            logged = re.search(r"measured_node_cpu_main_run=(\d+)% avg, (\d+)% peak", run.log)
            if logged and (abs(float(logged.group(1)) - average) > 1 or abs(float(logged.group(2)) - highest) > 1):
                out.append("log-cpu: the log says %s%% avg, %s%% peak; the report %.1f, %.1f"
                           % (logged.group(1), logged.group(2), average, highest))
        limit = re.search(r"100% = (\d+(?:\.\d+)?) cores?", rep.body)
        if limit and float(limit.group(1)) != 2:
            out.append("cores-note: says 100%% = %s cores, but each pod's limit is 2" % limit.group(1))
    elif "no utilization is shown" not in rep.text and "not enough to show utilization" not in rep.text:
        out.append("cpu: no utilization table and no explanation")

    lagging_steps = 0
    for row, load in zip(rep.table("Ramp: results per concurrency level"), run.ramp):
        cell = row.get("API node CPU (measured)")
        if cell is None or cell == "n/a":
            continue
        true = node_cpu(load.cpu, max(factors.values()))
        if "lagging" in cell:
            lagging_steps += 1
        elif run.world.mode == "kubernetes" and abs(number(cell) - true) > CPU_MARGIN:
            out.append("cpu: ramp c=%d shows %s, true %.1f%%" % (load.concurrency, cell, true))
        elif run.world.mode == "ssh" and abs(number(cell) - true) > CPU_MARGIN:
            out.append("ssh-ramp-cpu: ramp c=%d shows %s, true %.1f%%" % (load.concurrency, cell, true))

    # warnings about earlier or idle load only when such readings were used
    kept = " ".join(s for s in re.split(r"(?<=\.)\s+", rep.body) if "leave out" not in s)   # not about left-out readings
    warning = re.search(r"(?i)includes? (the load|idle time|lighter load)|covers? time before|can be understated", kept)
    if warning and not contaminated and not lagging_steps:
        out.append("notes: warns about earlier or idle load though none was used: %r" % warning.group(0))
    for sentence in re.split(r"(?<=\.)\s+", rep.body):
        if "a single reading covers a longer window than the run" in sentence:
            idle = "idle time before the load" in sentence and run.ramp
            longer = run.main[0].end - run.main[0].start > 15
            if idle or longer:
                out.append("short-run-note: wrong explanation of why one reading is not enough: %r" % sentence[:80])
            continue
        if run.ramp and re.search(r"(?i)of the run|main run", sentence) and re.search(r"(?i)\bidle (time )?before|mostly shows idle", sentence):
            out.append("notes: says the readings before the main run were idle, but the ramp came before it")
    if not run.ramp and "end of the ramp" in rep.body:
        out.append("notes: mentions the end of the ramp with the ramp off")
    return out


def advice_rules(run, rep):
    """Minimum durations and sampling intervals quoted in the report are the real ones."""
    out = []
    for m in re.finditer(r"Ramp step duration of at least (\d+) s", rep.body):
        if run.world.mode == "kubernetes" and int(m.group(1)) < 45:
            out.append("advice-step: asks for steps of at least %s s; under 45 s the run is refused" % m.group(1))
    for m in re.finditer(r"SSH collector samples every (\d+) s", rep.body):
        if int(m.group(1)) != 1:
            out.append("advice-ssh: says SSH samples every %s s; it samples every second" % m.group(1))
    return out


def unexplained(run):
    """The problems of a report, leaving out the known faults."""
    return [p for p in check(run) if not p.startswith(KNOWN_FAULT_RULES)]


def check(run):
    rep = Report(run.html)
    return [v for rule in (html_rules, label_rules, count_rules, conclusion_rules, cpu_rules, advice_rules) for v in rule(run, rep)]
