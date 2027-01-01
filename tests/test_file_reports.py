"""Non-benchmark data for streaming counts and calendar boundaries."""
from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from file_reports import CountReport, bounds, extract_table


class CountTests(unittest.TestCase):
    def test_rollover_and_reordered_columns(self):
        task = ("As of 2024-03-01, return these counts.\n"
                "status,count,window\nopen,<n>,last_2_days\nopen,<n>,mtd\n"
                "open,<n>,yesterday\nclosed,<n>,total\nclosed,<n>,today")
        plan = CountReport(task, extract_table(task))
        plan.add("2024-02-28.data", "[open] item 1")
        plan.add("2024-02-29.data", "[open] previously closed\n[open] item 2")
        plan.add("stream.txt", "2024-03-01 open\n2024-03-02 closed\n2024-03-01 other")
        self.assertEqual(plan.render("csv"), "status,count,window\nopen,3,last_2_days\n"
                         "open,1,mtd\nopen,2,yesterday\nclosed,1,total\nclosed,0,today\n")
        self.assertEqual((plan.lines, plan.matches), (6, 5))

    def test_category_only(self):
        text = "count\tkind\n{count}\tpear\n{count}\tapple"
        plan = CountReport(text, extract_table(text))
        plan.add("items.txt", "apple\npear\napple")
        self.assertEqual(plan.render("tsv"), "count\tkind\n1\tpear\n2\tapple\n")

    def test_calendar_reference(self):
        ref = date(2026, 1, 2)
        self.assertEqual(bounds("this week", ref)[0], date(2025, 12, 29))
        self.assertEqual(bounds("last_1_day", ref), (ref, ref))
        with self.assertRaises(ValueError):
            bounds("last 30 days", None)
        with self.assertRaises(ValueError):
            bounds("last 0 days", ref)

    def test_reject_ambiguous_entries(self):
        text = "state,count\none,?\ntwo,?"
        plan = CountReport(text, extract_table(text))
        with self.assertRaises(ValueError):
            plan.add("events", "one two")
        with self.assertRaises(ValueError):
            extract_table(text+"\n\n"+text)
