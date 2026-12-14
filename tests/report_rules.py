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
from expected import CODES, CAPACITY, NODE_CPU, expected, share_failed, unusable, worst
from simulator import node_cpu

CPU_MARGIN = 3.0   # percentage points
ONE_REQUEST_BUSY_CPU = 85.0   # node CPU at concurrency 1 that says CPU is not following load (F26)
TWO_GROUPS = 0.9   # a mean below this share of the median: response times in two groups (F27)
MAX_TEXT = 20000   # characters of a report's text: about three times the longest; F28's report had 2.8 million
MAX_KINDS = 20     # kinds of error in any count the log's verdict or capture keeps

# What currently fails because of a fault in the plugin (see TEST_PLAN.md). The scenario tests ignore these;
# test_known_faults.py expects each one to fail, so a fix is noticed. Remove an entry when its fault is fixed.
# fault, rule, the finding codes it shows under (None: a figure or the page rather than a finding)
# findings that a vegeta attack's wall time, or an average over uneven nodes, can get wrong
DRAIN_CODES = ("RAMP_MISSED_PEAK", "MAIN_ABOVE_SAFE", "OPEN_LOOP_ABOVE_PEAK", "GENERATOR_LIMITED", "GENERATOR_NEAR_SATURATION", "FLATTENED", "NO_SLOWDOWN",
               "CPU_AT_RECOMMENDED", "LOW_HEADROOM", "MAIN_GENERATOR_BOUND", "AB_GENERATOR_BOUND", "NODE_NOT_LIMIT", "PEAK", "RECOMMENDED", "SAFE_CEILING",
               "OVERLOADED")  # beside a wrong "the node was not the limit", OVERLOADED is not said
GENERATOR_CODES = ("GENERATOR_LIMITED", "PEAK", "RECOMMENDED", "SAFE_CEILING", "FLATTENED", "NO_SLOWDOWN",
                   "CPU_AT_RECOMMENDED", "LOW_HEADROOM", "POD_AT_CPU_LIMIT", "NODE_AT_CPU_LIMIT", "NODE_NOT_LIMIT")
KNOWN_FAULTS = (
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
        self.capacity_items = []  # the capacity summary's list in order: ("title", text) or ("finding", code)
        self._title = None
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
        if tag == "li" and self.section() == "Capacity summary" and len(self._divs) == 1:
            if dict(attrs).get("data-finding"):
                self.capacity_items.append(("finding", dict(attrs)["data-finding"]))
            else:
                self._title = []   # a part's title (it shows no finding)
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
        elif tag == "li" and self._title is not None:
            self.capacity_items.append(("title", " ".join("".join(self._title).split())))
            self._title = None
        elif tag == "table":
            self._table = None
        elif tag in ("td", "th") and self._table is not None:
            self._table["rows"][-1].append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data):
        self.parts.append(data)
        if self.section() in SUMMARY_TITLES and len(self._divs) == 1:
            self.summary.append(data)
        if not self._details:
            self.body.append(data)
        if self._heading:
            self._heading[1].append(data)
        if self._cell is not None:
            self._cell.append(data)
        if self._title is not None:
            self._title.append(data)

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
def _most_error_kinds(value):
    """The most keys of any 'errors' dict inside a JSON value."""
    if isinstance(value, dict):
        own = len(value["errors"]) if isinstance(value.get("errors"), dict) else 0
        return max([own] + [_most_error_kinds(v) for v in value.values()])
    if isinstance(value, list):
        return max([_most_error_kinds(v) for v in value], default=0)
    return 0


def html_rules(run, rep):
    out = ["html: " + b for b in rep.broken]
    for count in re.findall(r"(?<![\d.,] )(?<![\d.,])\b(\d*1) concurrent request\b", rep.text):
        if count != "1":
            out.append("plural: %s concurrent request" % count)
    if re.search(r"(?<![\d.,] )(?<![\d.,])\b1 concurrent requests\b", rep.text):
        out.append("plural: 1 concurrent requests")
    for word in re.findall(r"\b(None|nan|NaN)\b", rep.text):
        out.append("text: the report prints %r" % word)
    for a in re.findall(r"(\d+(?:\.\d+)?%) to \1(?!\d)", rep.text):
        out.append("text: a range from %s to %s" % (a, a))
    if "n/a" in rep.summary:
        dead = worst(run.main).failed == worst(run.main).total   # an open-loop run that failed entirely (F23)
        out.append("%s: the summary contains n/a"
                   % ("failed-capacity" if unusable(run) else "dead-repeat" if dead else "text"))
    if "<script" in run.html:
        out.append("html: text from the server is not escaped")
    if len(rep.text) > MAX_TEXT:   # one error kind per connection made a report no one can read (F28)
        out.append("length: the report's text runs to %d characters" % len(rep.text))
    for tag in ("BENCHMARK VERDICT ", "BENCHMARK CAPTURE "):
        line = next((l for l in run.log.splitlines() if tag in l), None)
        most = _most_error_kinds(json.loads(line.split(tag, 1)[1])) if line else 0
        if most > MAX_KINDS:
            out.append("length: the log's %s line counts %d kinds of error" % (tag.split()[1].lower(), most))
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


def _step_seconds(run):
    return run.config.get("ramp_step_seconds") or (60 if run.world.mode == "kubernetes" else 5)


def _step_slack(run, load):
    """How far a ramp step's throughput may be from the true rate. A timed step counts the requests that finished inside
    it (F8): when the slow tail's requests outlast the step, those never do, so the count falls short by about the
    tail's share."""
    tail = run.world.server.tail
    if tail and (load.p99 or 0) / 1000.0 > _step_seconds(run):
        return 0.02 + 1.5 * tail[0]
    return 0.02


def _slower_than_a_step(run):
    return any(l.end - l.start > (run.config.get("ramp_step_seconds") or 5) + 1 for l in run.ramp) \
        and run.world.mode != "kubernetes"


def _throughput_rule(run, load=None):
    if load is not None and load in run.ramp and _slow_step(run, load):
        return "slow-server"   # no request can finish inside its step
    # the last response ends a vegeta attack: in a short step even an ordinary one shows
    long_tail = load is not None and run.config["load_generator"] == "vegeta" \
        and (load.p99 or 0) / 1000.0 > 0.02 * (load.end - load.start)
    return "vegeta-drain" if _drain(run) or long_tail else "counts"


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
        # an open loop shows what the node served, a closed loop every answer (F29)
        col, true = ("Served/s", shown_run.served) if shown_run.rate else ("Requests/s", shown_run.rps)
        if not _close(number(row.get(col)), true):
            out.append("%s: main-run %s %s, true %.1f"
                       % (_throughput_rule(run, shown_run), col, row.get(col), true))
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
            col, true = ("Served/s", load.served) if load.rate else ("Requests/s", load.rps)
            if number(row.get("Failed")) != load.failed or not _close(number(row.get(col)), true):
                out.append("%s: repeat row %s shows %s failed at %s %s; true %d at %.1f" % (
                    _throughput_rule(run), row.get("Run"), row.get("Failed"), row.get(col), col, load.failed, true))

    if run.ramp:
        rows = rep.table("Ramp: results per concurrency level")
        if [number(r.get("Concurrent requests")) for r in rows] != [l.concurrency for l in run.ramp]:
            out.append("counts: ramp table levels differ from the levels run")
        # a step the plugin marks as having requests longer than the step measured no throughput inside it, and says
        # so (F24): its figure is every request over the time they took, which is not the true rate
        marked = [l for row, l in zip(rows, run.ramp) if "requests longer than the step" in (row.get("Note") or "")]
        for load in marked:
            if not _slow_step(run, load):
                out.append("counts: ramp c=%d is marked as having requests longer than the step; true mean %.0f ms"
                           % (load.concurrency, load.latency_ms or 0))
        for row, load in zip(rows, run.ramp):
            if load in marked and number(row.get("Failed")) == load.failed:
                continue
            if not _close(number(row.get("Requests/s")), load.rps, _step_slack(run, load)) \
                    or number(row.get("Failed")) != load.failed:
                out.append("%s: ramp c=%d shows %s req/s, %s failed; true %.1f, %d" % (
                    _throughput_rule(run, load), load.concurrency, row.get("Requests/s"), row.get("Failed"), load.rps,
                    load.failed))
        drawn = [(x, y) for x, y in run.world.plots if x == [l.concurrency for l in run.ramp]]
        if len(run.ramp) >= 2 and not _slower_than_a_step(run) and (
                not drawn or any(not _close(y, l.rps, _step_slack(run, l)) for y, l in zip(drawn[0][1], run.ramp) if l not in marked)):
            slow = any(_slow_step(run, l) for l in run.ramp)
            late = any(_throughput_rule(run, l) == "vegeta-drain" for l in run.ramp)
            out.append("%s: the ramp chart does not plot the measured throughput"
                       % ("slow-server" if slow else "vegeta-drain" if late else "counts"))
    return out


def verdict_of(run):
    """The verdict the macro logged."""
    lines = [line for line in run.log.splitlines() if "BENCHMARK VERDICT " in line]
    assert len(lines) == 1, "%d BENCHMARK VERDICT lines in the log" % len(lines)
    return json.loads(lines[0].split("BENCHMARK VERDICT ", 1)[1])


def _rule(code, run):
    """The name under which a wrong or missing finding is reported. Known faults are listed by rule and code, and a
    rule is only given their name in a run that has what the fault needs; so a fault hides nothing elsewhere."""
    server, generator = run.world.server, run.config["load_generator"]
    if unusable(run) and code in CAPACITY + NODE_CPU + ("RESULTS_UNUSABLE",):
        return "failed-capacity"
    if code == "NODE_NOT_LIMIT" and _limit_reached_with_failures(run):
        return "limit-and-not-limit"
    if _generator_and_errors(run) and code in GENERATOR_CODES:
        return "generator-and-errors"
    # a CPU figure that is too low also turns a busy node's slow requests into "connection delays", and with them
    # the whole verdict: in a run with a slow tail every code follows
    if _short_ssh(run) and (server.tail or code in (None, "CONNECTION_DELAYS", "NODE_SATURATED", "CPU_SINGLE_RUN",
                                                    "NO_PEAK_SINGLE_RUN")):
        return "ssh-short-run"
    if _paused_readings(run) and code in (None, "NODE_SATURATED", "CPU_SINGLE_RUN"):
        return "pause-readings"
    if _early_readings_kept(run) and code in (None, "NODE_SATURATED", "CPU_SINGLE_RUN"):
        return "k8s-early-readings"
    if generator == "ab" and code == "CONNECTION_DELAYS" and any(l.latency_ms > 1000 for l in run.ramp):
        return "ab-delays"
    if _drain(run) and code in DRAIN_CODES:
        return "vegeta-drain"
    return "verdict"


def _drain(run):
    """vegeta's wall time takes in the wait for the last responses, which shows when that wait is long (F8)."""
    server = run.world.server
    return run.config["load_generator"] == "vegeta" and bool(server.tail or server.straggler_s)


def _generator_and_errors(run):
    """The ramp stopped at a step that had failures and a saturated generator (F22)."""
    return bool(run.ramp) and run.ramp[-1].failed > 0 and run.world.server.generator_cpu > 0.8


def _slow_step(run, load):
    """A ramp step that took longer than the step, because a request outlasted it (F12), or whose requests take more
    than half the step, so that no worker finishes two of them inside it (F24)."""
    return load.end - load.start > _step_seconds(run) + 1e-3 or (load.latency_ms or 0) / 1000.0 > _step_seconds(run) / 2


def _long_windows(run):
    """metrics-server readings that average longer than the 15 s the plugin assumes (F14)."""
    return run.world.mode == "kubernetes" and bool(run.world.server.window)


def _early_readings_kept(run):
    """Kubernetes: fewer than 2 readings of the main run began inside it, so the plugin keeps those that began before
    it (F25)."""
    if run.world.mode != "kubernetes":
        return False
    start, end = run.main[0].start, run.main[-1].end
    inside = [(t, span) for t, span in run.world.readings(end + 60) if start <= t <= end]
    return len(inside) >= 2 and len([t for t, span in inside if t - span >= start]) < 2


def _paused_readings(run):
    """Repeated main runs on a metrics-server too slow to give two readings clear of the pauses between them (F21)."""
    return run.world.mode == "kubernetes" and len(run.main) > 1 and run.world.server.metrics_every[0] > 30


def _short_ssh(run):
    """An SSH main run of so few readings that one begun before it moves the average (F16)."""
    return run.world.mode == "ssh" and run.main[-1].end - run.main[0].start < 5


def _limit_reached_with_failures(run):
    """A pod at its CPU limit only in a ramp step whose requests failed (F19)."""
    server = run.world.server
    return run.world.mode == "kubernetes" and server.cpu_limit and any(
        l.failed and node_cpu(l.cpu, max(server.nodes)) >= 88 for l in run.ramp)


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
            out.append(Problem(_throughput_rule(run) if load and shown else _rule(code, run), "%s is %s, true %s" % (
                name, shown and (shown["concurrency"], shown["rps"]),
                load and (load.concurrency, round(load.rps, 1))), code))
    return out


def verdict_rules(run, rep):
    """The verdict's kind, findings and figures are justified by what happened."""
    verdict, exp = verdict_of(run), expected(run)
    found = {f["code"]: f for f in verdict["findings"]}
    out = []
    if exp.kind and verdict["kind"] != exp.kind:
        out.append(Problem("failed-capacity" if exp.kind == "unusable" else _rule(None, run),
                           "the verdict is %s, expected %s" % (verdict["kind"], exp.kind)))
    for code, want in sorted(exp.codes.items()):
        if want is True and code not in found:
            out.append(Problem(_rule(code, run), "%s is missing" % code, code))
        elif want is False and code in found:
            out.append(Problem(_rule(code, run), "%s is given without grounds" % code, code))
    if "SINGLE_RUN" in found:   # "every request failed" in its first line only when that is so (F23, phase 7 Q8)
        main = worst(run.main)
        dead = run.config.get("loop_type") == "open" and bool(main.total) and main.failed == main.total
        variant = found["SINGLE_RUN"]["data"]["variant"]
        if (variant == "open_dead") != dead:
            out.append(Problem(_rule("SINGLE_RUN", run), "the single run's first line is %s, but %s" % (
                variant, "every request failed" if dead else "not every request failed"), "SINGLE_RUN"))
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
            out.append(Problem("slow-server" if any(_slow_step(run, l) for l in run.ramp) else "verdict",
                               "concurrency %s is advised although its requests failed" % c, code))

    main = worst(run.main)
    logged = verdict["numbers"]["main"]
    if logged.get("total") != main.total or (logged.get("failed") or 0) != main.failed:
        out.append(Problem("counts", "the verdict has %s requests, %s failed; sent %d, %d failed"
                           % (logged.get("total"), logged.get("failed"), main.total, main.failed)))

    busiest = max(run.world.server.nodes)
    measured = run.world.mode != "none"
    failed = sum(l.failed for l in run.main)
    hot = measured and node_cpu(main.cpu, busiest) >= 90 - CPU_MARGIN
    claims = [c for c in found if c == "OVERLOADED"]
    for code in claims:
        if not failed and not hot:
            out.append(Problem("overload", "%s says the node was overloaded without failures or a CPU reading showing it"
                               % code, code))
    if failed:
        for code in ("OPEN_LOOP_RATE", "REPEATS_SPREAD"):
            if code in found and found[code]["data"]["variant"] in ("ok", "repeats_ok"):
                out.append(Problem("verdict", "%s says there were no failures, but %d requests failed" % (code, failed),
                                   code))
        telling = ("RESULTS_UNUSABLE", "MAIN_FAILURES", "OPEN_LOOP_RATE", "REPEATS_SPREAD", "RAMP_STEP_FAILED", "CONNECTION_DELAYS",
                   "QUEUE_FULL", "FAILED_PEAK")
        if not any("summary" in found[c]["where"] for c in telling if c in found):
            # F17: beside a ramp that had no failures of its own, a closed-loop main run's go unsaid
            quiet = run.ramp and not any(l.failed for l in run.ramp) and len(run.main) == 1 \
                and run.config["load_generator"] != "ab" and run.config.get("loop_type") != "open"
            out.append(Problem("main-failures-unmentioned" if quiet else "failures-unmentioned", "%d requests failed and the summary does not mention it" % failed,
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
                rule = "slow-server" if code == "NO_PEAK_SINGLE_RUN" else "conflict"
                if (code, other) == ("NODE_NOT_LIMIT", "POD_AT_CPU_LIMIT") and _limit_reached_with_failures(run):
                    rule = "limit-and-not-limit"
                out.append(Problem(rule, "%s and %s are both given" % (code, other), code))
    return out


SUMMARY_TITLES = ("Capacity summary", "Run summary", "Results not conclusive", "Results not usable")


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
    for code in ("CONNECTION_DELAYS", "RESULTS_UNUSABLE"):
        shown.discard((code, "warnings"))   # the "Reference only" line above the greyed figures
    return [Problem("rendering", "%s is in the verdict for the %s but not shown there" % (c, p), c)
            for c, p in sorted(want - shown)] + \
           [Problem("rendering", "%s is shown in the %s without being in the verdict there" % (c, p), c)
            for c, p in sorted(shown - want)]


# The run each capacity-summary finding is drawn from, decided here from what the finding says rather than taken from
# the report: the main run (the load that was asked for), the bottom line (the main run weighed against the ramp's
# peak), or the ramp. Every code the capacity summary can show is listed, so a new one needs a decision here.
MAIN_SOURCED = ("OPEN_LOOP_RATE", "REPEATS_SPREAD", "MAIN_FAILURES", "MAIN_CPU")
BOTTOM_LINE_SOURCED = ("MAIN_HEADROOM",)
RAMP_SOURCED = ("PEAK", "RECOMMENDED", "FAILED_PEAK", "SAFE_CEILING", "FLATTENED", "NO_SLOWDOWN", "GENERATOR_LIMITED",
                "STALLED_STEPS", "CPU_UNSETTLED", "CPU_AT_RECOMMENDED", "LOW_HEADROOM", "POD_AT_CPU_LIMIT",
                "NODE_NOT_LIMIT", "NODE_AT_CPU_LIMIT", "CPU_HIGH_DURING_COLLAPSE", "TARGET_UNAVAILABLE", "TARGET_NONE",
                "TARGET_ALL", "TARGET_BEST_LEVEL", "IDLE_LATENCY", "ERRATIC_PAST_PEAK", "GENERATOR_NEAR_SATURATION",
                "RAMP_STEP_FAILED", "CONNECTION_DELAYS", "RETRANSMITS", "QUEUE_FULL")
SOURCE_TITLES = (("ramp", "What the node can do (ramp"), ("main", "Your load (main run"), ("bottom line", "Bottom line"))


def _source(code):
    return "main" if code in MAIN_SOURCED else "bottom line" if code in BOTTOM_LINE_SOURCED else \
        "ramp" if code in RAMP_SOURCED else None


def summary_source_rules(run, rep):
    """Each line of the capacity summary sits under the title of the run it is drawn from, so that a claim about the
    ramp never reads as one about the main run (phase 9: "the pod is at its CPU limit", F7, F11, F17, F19). With one
    source only, the summary may have no titles."""
    out, under = [], None
    sources = {_source(code) for kind, code in rep.capacity_items if kind == "finding"}
    for kind, value in rep.capacity_items:
        if kind == "title":
            under = next((s for s, start in SOURCE_TITLES if value.startswith(start)), None)
            if under is None:
                out.append(Problem("summary-source", "a capacity summary title names no run: %r" % value[:80]))
            continue
        source = _source(value)
        if source is None:
            out.append(Problem("summary-source", "%s is in the capacity summary, but report_rules does not say which "
                               "run it is drawn from" % value, value))
        elif under is None and len(sources) > 1:
            out.append(Problem("summary-source", "%s (from the %s) is in a capacity summary that mixes %s, with no "
                               "title above it" % (value, source, " and ".join(sorted(map(str, sources)))), value))
        elif under is not None and under != source:
            out.append(Problem("summary-source", "%s (from the %s) is shown under the %s's title"
                               % (value, source, under), value))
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
            true = node_cpu(worst(run.main).cpu, factors.get(name, 1.0))
            shown = {k: number(row.get(k)) for k in ("Avg CPU (%)", "Peak CPU (%)", "Samples")}
            contaminated = shown["Samples"] > len(_clean_main_readings(run))
            if not admitted:
                # F16; and a run that waits for a late last response averages the idle node into its CPU (F8)
                rule = "k8s-window" if _long_windows(run) else "ssh-short-run" if contaminated and _short_ssh(run) else \
                    "pause-readings" if _paused_readings(run) else "vegeta-drain" if _drain(run) else "cpu"
                if contaminated:
                    out.append("%s: the table uses %d readings but only %d cover the main run alone, and no note says so"
                               % (rule, shown["Samples"], len(_clean_main_readings(run))))
                for key in ("Avg CPU (%)", "Peak CPU (%)"):
                    if abs(shown[key] - true) > CPU_MARGIN:
                        out.append("%s: main-run %s %.1f, true %.1f" % (rule, key, shown[key], true))
        # the summary's figure is the busiest node's (F2, phase 7 Q3)
        busiest = max(rows, key=lambda row: number(row.get("Avg CPU (%)")))
        summary = re.search(r"CPU averaged (\d+)% \(peak (\d+)%\) during this run", rep.summary) or \
            re.search(r"during this run \(measured\): about (\d+)% on average, peak (\d+)%", rep.summary)
        if summary and abs(float(summary.group(1)) - number(busiest.get("Avg CPU (%)"))) > 1:
            out.append("cpu: summary says %s%% but the table's busiest node %.1f%%"
                       % (summary.group(1), number(busiest.get("Avg CPU (%)"))))
        if len(rows) == 1:
            average, highest = number(rows[0].get("Avg CPU (%)")), number(rows[0].get("Peak CPU (%)"))
            logged = re.search(r"measured_node_cpu_main_run=(\d+)% avg, (\d+)% peak", run.log)
            if logged and (abs(float(logged.group(1)) - average) > 1 or abs(float(logged.group(2)) - highest) > 1):
                # the log's own selection keeps the start-of-run readings, whatever their window (F9)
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
            out.append(("k8s-window" if _long_windows(run) else "vegeta-drain" if _drain(run) else "cpu") + ": ramp c=%d shows %s, true %.1f%%" % (load.concurrency, cell, true))
        elif run.world.mode == "ssh" and abs(number(cell) - true) > CPU_MARGIN:
            out.append("ssh-ramp-cpu: ramp c=%d shows %s, true %.1f%%" % (load.concurrency, cell, true))

    # warnings about earlier or idle load only when such readings were used
    kept = " ".join(s for s in re.split(r"(?<=\.)\s+", rep.body)
                    if "leave out" not in s and "not used" not in s)   # not about left-out readings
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
    step = run.config.get("ramp_step_seconds") or 60
    for m in re.finditer(r"Ramp step duration(?:\*\*)?,? (?:of at least )?(\d+) s", rep.body):
        if run.world.mode == "kubernetes" and (int(m.group(1)) < 45 or int(m.group(1)) <= step):
            out.append("advice-step: asks for steps of %s s; under 45 s the run is refused, and the steps were %d s"
                       % (m.group(1), step))
    if re.search(r"SSH collector samples every (\d+) s", rep.body):
        out.append("advice-ssh: gives an SSH sampling interval; it samples every second")
    run_s = run.main[0].end - run.main[0].start if run.main else 0
    for m in re.finditer(r"Make the main run last at least (\d+) s", rep.body):
        if int(m.group(1)) <= run_s:
            out.append("short-run-note: asks for a main run of at least %s s after one of %.0f s" % (m.group(1), run_s))
    return out


def real_node_rules(run, rep):
    """What real nodes showed in phase 9: CPU that does not follow load (F26), and response times in two groups (F27)."""
    out = []
    first = run.ramp[0] if run.ramp and run.ramp[0].concurrency == 1 else None
    if not first:
        return out
    shown = {code for code, _ in rep.findings}
    sentences = re.split(r"(?<=\.)\s+", rep.summary)
    # F26: near full CPU with one request at a time while throughput still grew: more cores is not the answer
    if run.world.mode != "none" and "LOW_HEADROOM" in shown:
        cpu = node_cpu(first.cpu, max(run.world.server.nodes))
        grew = max(l.rps for l in run.ramp) / first.rps if first.rps else 0
        said = any("CPU" in s and re.search(r"(?i)(?<!\d)1 concurrent request\b|concurrency 1\b|one request at a time", s)
                   for s in sentences)
        if cpu >= ONE_REQUEST_BUSY_CPU and grew >= 2 and not said:
            out.append(Problem("cpu-at-one", "the node used %.0f%% CPU at concurrency 1 while throughput grew %.1fx, but "
                               "the report says only that it needs more cores" % (cpu, grew), "LOW_HEADROOM"))
    # F27: at concurrency 1 the mean is well below the median: the median alone is not what a request typically takes
    if "IDLE_LATENCY" in shown and first.latency_ms and first.p50 and first.latency_ms < TWO_GROUPS * first.p50:
        line = next((s for s in sentences if "One request on its own" in s), "")
        if not re.search(r"(?i)two groups|\bmean\b|on average", line):
            out.append(Problem("idle-latency", "at concurrency 1 the mean is %.2f ms and the median %.2f ms, but the "
                               "summary gives the median alone: %r" % (first.latency_ms, first.p50, line[:80]),
                               "IDLE_LATENCY"))
    return out


def known(problem):
    return any(problem.rule == rule and problem.code in codes for _, rule, codes in KNOWN_FAULTS)


def unexplained(run):
    """The problems of a report, leaving out the known faults."""
    return [p for p in check(run) if not known(p)]


def check(run):
    rep = Report(run.html)
    rules = (html_rules, label_rules, count_rules, verdict_rules, rendering_rules, summary_source_rules, cpu_rules,
             advice_rules, real_node_rules)
    return [v if isinstance(v, Problem) else Problem(*v.split(": ", 1)) for rule in rules for v in rule(run, rep)]
