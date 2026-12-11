"""Rules every report must pass, checked against the truth of a simulated run (see simulator.py).

check(run) returns a list of "rule: what is wrong" strings; an empty list means the report is consistent.
"""
import re
from html.parser import HTMLParser

CPU_MARGIN = 3.0   # percentage points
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
def html_rules(run, rep):
    out = ["html: " + b for b in rep.broken]
    for word in re.findall(r"\b(None|nan|NaN)\b", rep.text):
        out.append("text: the report prints %r" % word)
    for a in re.findall(r"(\d+(?:\.\d+)?%) to \1(?!\d)", rep.text):
        out.append("text: a range from %s to %s" % (a, a))
    if "n/a" in rep.summary:
        out.append("text: the summary contains n/a")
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
            out.append("counts: main-run requests/s %s, true %.1f" % (row.get("Requests/s"), worst.rps))
        pcts = (rep.table("Main run: latency percentiles") or [{}])[0]
        for p, true in (("p50", worst.p50), ("p95", worst.p95), ("p99", worst.p99)):
            if not _close(number(pcts.get(p)), true):
                out.append("counts: main-run %s %s, true %.1f ms" % (p, pcts.get(p), true))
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
        if [number(r.get("Concurrent requests")) for r in rows] != [l.concurrency for l in run.ramp]:
            out.append("counts: ramp table levels differ from the levels run")
        for row, load in zip(rows, run.ramp):
            if not _close(number(row.get("Requests/s")), load.rps) or number(row.get("Failed")) != load.failed:
                out.append("counts: ramp c=%d shows %s req/s, %s failed; true %.1f, %d" % (
                    load.concurrency, row.get("Requests/s"), row.get("Failed"), load.rps, load.failed))
        drawn = [(x, y) for x, y in run.world.plots if x == [l.concurrency for l in run.ramp]]
        if not drawn or any(not _close(y, l.rps) for y, l in zip(drawn[0][1], run.ramp)):
            out.append("counts: the ramp chart does not plot the measured throughput")
    return out


def conclusion_rules(run, rep):
    """Verdicts and advice are justified by what happened."""
    out = []
    failed = sum(l.failed for l in run.main)
    if failed:
        if re.search(r"(?i)no failures|looks sustainable", rep.summary):
            out.append("conclusion: the summary says there were no failures, but %d requests failed" % failed)
        if not re.search(r"(?i)fail|rejected", rep.summary):
            out.append("conclusion: %d requests failed and the summary does not mention it" % failed)

    clean = [l for l in run.ramp if not l.failed]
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

    if run.world.mode == "none":
        return out
    main_cpu = _worst(run.main).cpu
    if "The node was not the limit" in rep.text:
        peak_cpu = max((l.cpu for l in run.ramp), default=main_cpu)
        if peak_cpu >= 70:
            out.append("conclusion: 'the node was not the limit' while it reached %.0f%% CPU" % peak_cpu)
    if "The API node was saturated" in rep.text and main_cpu < 90 - CPU_MARGIN:
        out.append("conclusion: 'saturated' while the main run used %.0f%% CPU" % main_cpu)
    if not run.ramp and main_cpu >= 95 and rep.table("API node utilization during") \
            and "The API node was saturated" not in rep.summary:
        out.append("conclusion: the node was at %.0f%% CPU and the summary does not say it was saturated" % main_cpu)
    for m in re.finditer(r"(?:pod is at its CPU limit|already at) \(?about (\d+)%", rep.summary):
        if float(m.group(1)) > max(l.cpu for l in run.ramp + run.main) + CPU_MARGIN:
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
    true = _worst(run.main).cpu
    rows = rep.table("API node utilization during")
    admitted = re.search(r"\d+ of the \d+ readings? per (pod|host) covers? time before the main run began", rep.text)
    contaminated = False
    if rows:
        row = rows[0]
        shown = {k: number(row.get(k)) for k in ("Avg CPU (%)", "Peak CPU (%)", "Samples")}
        contaminated = shown["Samples"] > len(_clean_main_readings(run))
        if not admitted:
            if contaminated:
                out.append("cpu: the table uses %d readings but only %d cover the main run alone, and no note says so"
                           % (shown["Samples"], len(_clean_main_readings(run))))
            for key in ("Avg CPU (%)", "Peak CPU (%)"):
                if abs(shown[key] - true) > CPU_MARGIN:
                    out.append("cpu: main-run %s %.1f, true %.1f" % (key, shown[key], true))
        summary = re.search(r"CPU averaged (\d+)% \(peak (\d+)%\) during this run", rep.summary)
        if summary and abs(float(summary.group(1)) - shown["Avg CPU (%)"]) > 1:
            out.append("cpu: summary says %s%% but the table says %.1f%%" % (summary.group(1), shown["Avg CPU (%)"]))
    elif "no utilization is shown" not in rep.text and "not enough to show utilization" not in rep.text:
        out.append("cpu: no utilization table and no explanation")

    lagging_steps = 0
    for row, load in zip(rep.table("Ramp: results per concurrency level"), run.ramp):
        cell = row.get("API node CPU (measured)")
        if cell is None or cell == "n/a":
            continue
        if "lagging" in cell:
            lagging_steps += 1
        elif run.world.mode == "kubernetes" and abs(number(cell) - load.cpu) > CPU_MARGIN:
            out.append("cpu: ramp c=%d shows %s, true %.1f%%" % (load.concurrency, cell, load.cpu))
        elif run.world.mode == "ssh" and abs(number(cell) - load.cpu) > CPU_MARGIN:
            out.append("ssh-ramp-cpu: ramp c=%d shows %s, true %.1f%%" % (load.concurrency, cell, load.cpu))

    # warnings about earlier or idle load only when such readings were used
    kept = " ".join(s for s in re.split(r"(?<=\.)\s+", rep.body) if "leave out" not in s)   # not about left-out readings
    warning = re.search(r"(?i)includes? (the load|idle time|lighter load)|covers? time before|can be understated", kept)
    if warning and not contaminated and not lagging_steps:
        out.append("notes: warns about earlier or idle load though none was used: %r" % warning.group(0))
    for sentence in re.split(r"(?<=\.)\s+", rep.body):
        if run.ramp and re.search(r"(?i)of the run|main run", sentence) and re.search(r"(?i)\bidle (time )?before|mostly shows idle", sentence):
            out.append("notes: says the readings before the main run were idle, but the ramp came before it")
    if not run.ramp and "end of the ramp" in rep.body:
        out.append("notes: mentions the end of the ramp with the ramp off")
    return out


def check(run):
    rep = Report(run.html)
    return [v for rule in (html_rules, label_rules, count_rules, conclusion_rules, cpu_rules) for v in rule(run, rep)]
