"""Rules every report must pass, checked against the truth of a simulated run (see simulator.py).

check(run) returns a list of "rule: what is wrong" strings; an empty list means the report is consistent. Each is a
Problem, which also names the finding code it is about (None when it is about a figure or the page).

Verdict rules compare the BENCHMARK VERDICT line of the log with the truth (expected.py); rendering rules check that the
report shows exactly the verdict's findings; the other rules read the report's figures and the advice quoted in it.
"""
import json
import re
from html.parser import HTMLParser

import benchmark_verdict as bv
from expected import CAPACITY, NODE_CPU, expected, share_failed, unusable, worst
from simulator import node_cpu

CPU_MARGIN = 3.0   # percentage points

# What currently fails because of a fault in the plugin (see TEST_PLAN.md). The scenario tests ignore these;
# test_known_faults.py expects each one to fail, so a fix is noticed. Remove an entry when its fault is fixed.
# fault, rule, the finding codes it shows under (None: a figure or the page rather than a finding)
KNOWN_FAULTS = (
    ("F1", "failed-capacity", CAPACITY + NODE_CPU + ("RESULTS_UNUSABLE", None)),
    ("F2", "node-saturation", ("NODE_SATURATED", "CPU_SINGLE_RUN", None)),
    ("F3", "cores-note", (None,)),
    ("F4", "advice-step", (None,)),
    ("F5", "advice-ssh", (None,)),
    ("F6", "rate-zero", (None,)),
    ("F7", "overload", ("OPEN_LOOP_ABOVE_PEAK",)),
    ("F8", "vegeta-drain", (None, "PEAK", "RECOMMENDED", "SAFE_CEILING")),
    ("F9", "log-cpu", (None,)),
    ("F10", "ssh-ramp-cpu", (None,)),
    ("F11", "overload", ("MAIN_ABOVE_SAFE",)),
    ("F12", "slow-server", (None, "NO_PEAK_SINGLE_RUN")),
    ("F13", "short-run-note", (None,)),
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
        self.findings = []       # (data-finding code, title of the block it is in)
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
        if dict(attrs).get("data-finding"):
            self.findings.append((dict(attrs)["data-finding"], self.section()))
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


class Problem(str):
    """"rule: what is wrong", with the rule's name and the finding code it is about."""

    def __new__(cls, rule, message, code=None):
        self = str.__new__(cls, "%s: %s" % (rule, message))
        self.rule, self.code = rule, code
        return self


# ---------------------------------------------------------------------------
def html_rules(run, rep):
    out = ["html: " + b for b in rep.broken]
    for word in re.findall(r"\b(None|nan|NaN)\b", rep.text):
        out.append("text: the report prints %r" % word)
    for a in re.findall(r"(\d+(?:\.\d+)?%) to \1(?!\d)", rep.text):
        out.append("text: a range from %s to %s" % (a, a))
    if "n/a" in rep.summary:
        out.append("%s: the summary contains n/a" % ("failed-capacity" if unusable(run) else "text"))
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
    shown_run = worst(run.main)
    generator = run.config["load_generator"]
    if generator != "ab":
        row = (rep.table("Main run: result") or [{}])[0]
        if number(row.get("Requests")) != shown_run.total or number(row.get("Failed")) != shown_run.failed:
            out.append("counts: main-run table says %s requests, %s failed; sent %d, %d failed"
                       % (row.get("Requests"), row.get("Failed"), shown_run.total, shown_run.failed))
        if not _close(number(row.get("Requests/s")), shown_run.rps):
            out.append("%s: main-run requests/s %s, true %.1f" % (_throughput_rule(run), row.get("Requests/s"), shown_run.rps))
        pcts = (rep.table("Main run: latency percentiles") or [{}])[0]
        for p, true in (("p50", shown_run.p50), ("p95", shown_run.p95), ("p99", shown_run.p99)):
            shown_right = number(pcts.get(p)) is None if true is None else _close(number(pcts.get(p)), true)
            if not shown_right:
                out.append("counts: main-run %s %s, true %s ms" % (p, pcts.get(p), true))
        if "total=%d failed=%d" % (shown_run.total, shown_run.failed) not in run.log:
            out.append("counts: the log does not report total=%d failed=%d" % (shown_run.total, shown_run.failed))
    elif "Complete requests:      %d" % shown_run.total not in rep.text.replace("  ", " ") \
            and "Complete requests: %d" % shown_run.total not in rep.text:
        out.append("counts: ab output with %d requests is missing" % shown_run.total)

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


def verdict_of(run):
    """The verdict the macro logged."""
    lines = [line for line in run.log.splitlines() if "BENCHMARK VERDICT " in line]
    assert len(lines) == 1, "%d BENCHMARK VERDICT lines in the log" % len(lines)
    return json.loads(lines[0].split("BENCHMARK VERDICT ", 1)[1])


def _rule(code, run):
    """The name under which a wrong or missing finding is reported (known faults are listed by rule and code)."""
    if unusable(run) and code in CAPACITY + NODE_CPU + ("RESULTS_UNUSABLE",):
        return "failed-capacity"
    if code in ("NODE_SATURATED", "CPU_SINGLE_RUN") and len(run.world.server.nodes) > 1:
        return "node-saturation"
    return "verdict"


def _numbers(run, verdict, exp):
    """The capacity figures are those of the levels the truth says they are."""
    out = []
    codes = {f["code"] for f in verdict["findings"]}
    for name, code in (("peak", "PEAK"), ("recommended", "RECOMMENDED"), ("degraded_at", "SAFE_CEILING"),
                       ("safe_ceiling", "SAFE_CEILING")):
        if name not in exp.numbers or "PEAK" not in codes:
            continue
        load, shown = exp.numbers[name], verdict["numbers"][name]
        if (load is None) != (shown is None) or load and (
                shown["concurrency"] != load.concurrency or not _close(shown["rps"], load.rps)):
            out.append(Problem(_throughput_rule(run) if load and shown else "verdict", "%s is %s, true %s" % (
                name, shown and (shown["concurrency"], shown["rps"]),
                load and (load.concurrency, round(load.rps, 1))), code))
    return out


def verdict_rules(run, rep):
    """The verdict's kind, findings and figures are justified by what happened."""
    verdict, exp = verdict_of(run), expected(run)
    found = {f["code"]: f for f in verdict["findings"]}
    out = []
    if exp.kind and verdict["kind"] != exp.kind:
        out.append(Problem("failed-capacity" if exp.kind == "unusable" else "verdict",
                           "the verdict is %s, expected %s" % (verdict["kind"], exp.kind)))
    for code, want in sorted(exp.codes.items()):
        if want is True and code not in found:
            out.append(Problem(_rule(code, run), "%s is missing" % code, code))
        elif want is False and code in found:
            out.append(Problem(_rule(code, run), "%s is given without grounds" % code, code))
    out += _numbers(run, verdict, exp)

    for code, key in (("RECOMMENDED", "recommended"), ("SAFE_CEILING", "safe")):
        if code not in found:
            continue
        data = found[code]["data"]
        c = data[key]["concurrency"] if key == "recommended" else data[key]
        if c is None:
            continue
        level = [l for l in run.ramp if l.concurrency == c]
        if not level:
            out.append(Problem("verdict", "concurrency %s is advised but was not tested" % c, code))
        elif level[0].failed and not all(l.failed for l in run.ramp):
            out.append(Problem("verdict", "concurrency %s is advised although its requests failed" % c, code))

    main = worst(run.main)
    logged = verdict["numbers"]["main"]
    if logged.get("total") != main.total or (logged.get("failed") or 0) != main.failed:
        out.append(Problem("counts", "the verdict has %s requests, %s failed; sent %d, %d failed"
                           % (logged.get("total"), logged.get("failed"), main.total, main.failed)))

    busiest = max(run.world.server.nodes)
    measured = run.world.mode != "none"
    failed = sum(l.failed for l in run.main)
    hot = measured and node_cpu(main.cpu, busiest) >= 85
    claims = [c for c, f in found.items() if c == "OPEN_LOOP_ABOVE_PEAK"
              or c == "MAIN_ABOVE_SAFE" and f["data"]["variant"] == "cpu_measured"]
    for code in claims:   # both say the node was overloaded
        if not failed and not hot:
            out.append(Problem("overload", "%s says the node was overloaded without failures or a CPU reading showing it"
                               % code, code))
    if failed:
        for code in ("OPEN_LOOP_RATE", "REPEATS_SPREAD"):
            if code in found and found[code]["data"]["variant"] in ("ok", "repeats_ok"):
                out.append(Problem("verdict", "%s says there were no failures, but %d requests failed" % (code, failed),
                                   code))
        telling = ("MAIN_FAILURES", "OPEN_LOOP_RATE", "REPEATS_SPREAD", "RAMP_STEP_FAILED", "CONNECTION_DELAYS",
                   "QUEUE_FULL", "FAILED_PEAK")
        if not any("summary" in found[c]["where"] for c in telling if c in found):
            out.append(Problem("failures-unmentioned", "%d requests failed and the summary does not mention it" % failed,
                               "MAIN_FAILURES"))

    if "NO_PEAK_SINGLE_RUN" in found and run.ramp:
        out.append(Problem("slow-server", "the ramp ran, but the summary says to switch it on", "NO_PEAK_SINGLE_RUN"))
    top = max((node_cpu(l.cpu, busiest) for l in run.ramp + run.main), default=0)
    for code in ("POD_AT_CPU_LIMIT", "NODE_AT_CPU_LIMIT"):
        if code in found and found[code]["data"]["avg"] > top + CPU_MARGIN:
            out.append(Problem("verdict", "%s gives %.0f%% CPU, above anything the node used"
                               % (code, found[code]["data"]["avg"]), code))
    for code, others in bv.CONFLICTS:
        for other in others:
            if code in found and other in found:
                out.append(Problem("slow-server" if code == "NO_PEAK_SINGLE_RUN" else "conflict",
                                   "%s and %s are both given" % (code, other), code))
    return out


SUMMARY_TITLES = ("Capacity summary", "Run summary", "Results not conclusive")


def _place(title):
    if title in SUMMARY_TITLES:
        return "summary"
    if title.startswith("Main run:"):
        return "main"
    return "ramp" if title.startswith("Concurrency ramp:") else "warnings" if not title else title


def rendering_rules(run, rep):
    """The report shows each finding of the verdict where the verdict says, and no other."""
    want = {(f["code"], place) for f in verdict_of(run)["findings"] for place in f["where"]}
    shown = {(code, _place(title)) for code, title in rep.findings}
    shown.discard(("CONNECTION_DELAYS", "warnings"))   # the "Reference only" line above the greyed figures
    return [Problem("rendering", "%s is in the verdict for the %s but not shown there" % (c, p), c)
            for c, p in sorted(want - shown)] + \
           [Problem("rendering", "%s is shown in the %s without being in the verdict there" % (c, p), c)
            for c, p in sorted(shown - want)]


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
            true = node_cpu(worst(run.main).cpu, factors.get(name, 1.0))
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


def known(problem):
    return any(problem.rule == rule and problem.code in codes for _, rule, codes in KNOWN_FAULTS)


def unexplained(run):
    """The problems of a report, leaving out the known faults."""
    return [p for p in check(run) if not known(p)]


def check(run):
    rep = Report(run.html)
    rules = (html_rules, label_rules, count_rules, verdict_rules, rendering_rules, cpu_rules, advice_rules)
    return [v if isinstance(v, Problem) else Problem(*v.split(": ", 1)) for rule in rules for v in rule(run, rep)]
