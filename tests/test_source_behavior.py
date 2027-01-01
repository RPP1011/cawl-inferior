import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session


class BehaviorTests(unittest.TestCase):
    def repair(self, code, issue, expected):
        session = Session()
        request = {"repair":{"issue":issue,"files":{"logic.py":code}}}
        result = session.submit(request)
        json.dumps(result)
        if expected is None:
            self.assertIsNone(result["answer"])
            return
        self.assertEqual(result["trace"]["route"],"constraint_"+expected, result["trace"])
        self.assertTrue(result["trace"]["bindings"]["rechecked"])
        self.assertIn("constraints",{q["plan"]["from"] for q in result["trace"]["queries"]})
        return result["answer"]

    def test_preserve_false_values(self):
        code = "def wrap(data, width=None):\n    return width or 40\n"
        issue = "wrap mishandles width set to 0. Only None should be missing."
        patch = self.repair(code,issue,"presence")
        self.assertIn("width if width is not None else 40",patch)
        self.repair(code.replace("=None","=40"),issue,None)
        self.repair(code,"wrap has a problem with width.",None)

    def test_isolate_input_before_alias(self):
        code = "def arrange(items):\n    tmp = items\n    tmp.sort()\n    return tmp\n"
        issue = "arrange should leave items unchanged."
        self.assertIn("+    items = items.copy()",self.repair(code,issue,"input"))
        self.repair(code.replace("tmp = items","tmp = items.copy()"),issue,None)

    def test_fallback_requires_trace(self):
        code = "def read(x):\n    try:\n        return int(x)\n    except ValueError:\n        return 0\n"
        issue = 'File "project/logic.py", line 3, in read\nTypeError: bad input'
        self.assertIn("except (ValueError, TypeError):",self.repair(code,issue,"fallback"))
        self.repair(code,issue.replace("line 3","line 4"),None)
        self.repair(code,issue.replace("TypeError","ValueError"),None)

    def test_copy_option_through_inheritance(self):
        code = """class Upper:
    def run(self, data, limit=None):
        return data[:limit]
class Inner(Upper):
    def run(self, data, limit=None):
        return super().run(data)
"""
        issue = "Inner.run ignores limit"
        self.assertIn("super().run(data, limit=limit)", self.repair(code,issue,"forward"))
        self.repair(code.replace("run(data)","run(data, limit)"),issue,None)

    def test_protocols(self):
        code = """class Item:
    def __str__(self):
        return self.x
    def __eq__(self, other):
        return self.x == other.x
"""
        self.assertIn("return str(self.x)", self.repair(code,"Item __str__ returned non-string","string"))
        self.assertIn("return NotImplemented", self.repair(
            code,"Item comparison raises AttributeError on other types","comparison"))
        self.repair(code,"Item equality",None)
        code = "class Base:\n    def __hash__(self):\n        return hash(self.x)\n"+code.replace("Item:", "Item(Base):")
        self.assertIn("__hash__ = Base.__hash__",self.repair(code,"unhashable type: Item","hash"))
