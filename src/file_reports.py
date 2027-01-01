"""Compile a partially filled delimited table into streaming event-count reductions."""
from collections import Counter
from datetime import date, timedelta
from pathlib import PurePosixPath
import re

import workbench
from world_data import Table
from world_program import Execution, Plan


ISO = r"\d{4}-\d{2}-\d{2}"
REFERENCE = re.compile(r"\b(?:(?:current|reference|end) date|today|as of)"
                       r"\s*(?:is|=|:)?\s*(" + ISO + r")\b", re.I)
HOLE = re.compile(r"<(?:count|number|n)>|\{(?:count|n)\}|\?", re.I)


def bounds(label, ref):
    """Inclusive calendar intervals. A None endpoint denotes an unbounded side."""
    period = re.sub("[-_ ]+", " ", label.lower())
    if period in ("all", "total", "all time", "overall"):
        return None, None
    if re.fullmatch(ISO, label):
        day = date.fromisoformat(label)
        return day, day
    if ref is None:
        raise ValueError("Calendar windows need an explicit reference date.")
    if period == "today":
        return ref, ref
    if period == "yesterday":
        day = ref-timedelta(days=1)
        return day, day
    if m := re.fullmatch(r"(?:last|past) ([1-9]\d{0,3}) days?", period):
        return ref-timedelta(days=int(m[1])-1), ref
    if period in ("month to date", "this month", "mtd"):
        return ref.replace(day=1), ref
    if period in ("week to date", "this week", "wtd"):
        return ref-timedelta(days=ref.weekday()), ref
    if period in ("year to date", "this year", "ytd"):
        return ref.replace(month=1, day=1), ref
    raise ValueError("Unknown period in report template.")


def extract_table(text):
    """Find one delimited example with placeholders. Reject competing templates."""
    candidates = []
    for sep in (",", "\t"):
        rows = []
        for line in [*text.splitlines(), ""]:
            row = [cell.strip() for cell in line.split(sep)]
            if rows and (len(row) != len(rows[0]) or not any(HOLE.fullmatch(x) for x in row)):
                if len(rows) > 1:
                    candidates.append(rows)
                rows = []
            if rows or (len(row) in (2, 3) and all(re.fullmatch(r"[\w -]+", x) for x in row)):
                rows.append(row)
    if len(candidates) > 1:
        raise ValueError("Ambiguous report template.")
    return candidates[0] if candidates else None


class CountReport:
    def __init__(self, text, table):
        self.columns, *self.rows = table
        if len(self.rows) > 512:
            raise ValueError("Report template too large.")
        holes = [[i for i, cell in enumerate(row) if HOLE.fullmatch(cell)] for row in self.rows]
        if len(holes[0]) != 1 or any(h != holes[0] for h in holes):
            raise ValueError("Expected one count placeholder per row.")
        self.value = holes[0][0]
        dimensions = [i for i in range(len(self.columns)) if i != self.value]
        self.windows = {}
        self.period = None
        if len(dimensions) == 2:
            periods = [i for i in dimensions if re.fullmatch(
                r"period|date|window|(?:date|time)[ _-]?range|interval", self.columns[i], re.I)]
            if len(periods) != 1:
                raise ValueError("Expected one calendar dimension.")
            self.period = periods[0]
            dimensions.remove(self.period)
            dates = set(REFERENCE.findall(text))
            if len(dates) > 1:
                raise ValueError("Conflicting reference dates.")
            ref = date.fromisoformat(dates.pop()) if dates else None
            self.windows = {row[self.period]: bounds(row[self.period], ref) for row in self.rows}
        self.group = dimensions[0]
        self.labels = {row[self.group] for row in self.rows}
        if not all(re.fullmatch(r"[\w-]{1,64}", label) for label in self.labels):
            raise ValueError("Expected single-token category labels.")
        self.totals = Counter()
        self.lines = 0
        self.matches = 0

    def add(self, path, data):
        # Prefer a category explicitly enclosed in brackets over message words.
        day = None
        if self.windows and (found := re.search(ISO, PurePosixPath(path).name)):
            day = date.fromisoformat(found[0])
        for line in data.splitlines():
            if not line.strip():
                continue
            self.lines += 1
            labels = self.labels.intersection(re.findall(r"\[([\w-]+)\]", line))
            if not labels:
                labels = self.labels.intersection(re.findall(r"[\w-]+", line))
            if len(labels) > 1:
                raise ValueError("Ambiguous category in event line.")
            if not labels:
                continue
            category = labels.pop()
            event_date = day
            if self.windows and event_date is None:
                found = re.search(ISO, line)
                if not found:
                    raise ValueError("Missing date on a matching event.")
                event_date = date.fromisoformat(found[0])
            self.totals[event_date, category] += 1
            self.matches += 1

    def render(self, fmt):
        # Retain the sufficient statistics, not individual lines or file contents.
        self.buckets = [dict(day=day.isoformat() if day else None, category=category, count=n)
                        for (day, category), n in self.totals.items()]
        table = Table("events", tuple(self.buckets), ())
        self.plans = []
        rows = []
        for template in self.rows:
            row = template.copy()
            lo, hi = self.windows[row[self.period]] if self.windows else (None, None)
            filters = [("category", "=", row[self.group])]
            if lo is not None:
                filters.append(("day", ">=", lo.isoformat()))
            if hi is not None:
                filters.append(("day", "<=", hi.isoformat()))
            plan = Plan("buckets", tuple(filters), "sum", "count")
            row[self.value] = Execution(None, plan).run(table)
            self.plans.append(plan.spec())
            rows.append(row)
        return workbench.encode_table(self.columns, rows, fmt) + "\n"
