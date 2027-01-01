import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session
from source_world import Source

SAMPLE = '''class Bag(Parent):
    def add(self, n=2, *, label=None):
        if n > 0:
            self.size = helper(n, label=label)
        return self.size
'''


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.s = Session()
        self.s.submit({"world":{"source":{"path":"demo/bag.py", "text":SAMPLE}}})

    def test_relations_and_provenance(self):
        for q, target in (("Count symbols",2), ("Select base in bases",["Parent"]),
                          ("Select callee in calls where scope = Bag.add",["helper"]),
                          ("Select name in parameters where required = false",["n","label"]),
                          ("Select target in assignments",["self.size"]),
                          ("Select test in conditions",["n > 0"]),
                          ("Count references where name = label",1)):
            result = self.s.submit({"text":q})
            self.assertEqual(result["answer"],target)
            self.assertIn("/source/demo/bag.py#L",result["evidence"][0])
        self.assertIn("calls",self.s.submit({"world":{"facts":"Eva is at the park.","inspect":True}})["collections"])

    def test_atomic_replacement(self):
        w = lambda src: self.s.submit({"world":{"source":src}})
        for bad in ({"path":"../x.py","text":"x=2"}, {"path":"x.py","text":"def nope("},
                    {"path":"x.py","text":SAMPLE,"focus":"bad"}):
            with self.assertRaises(ValueError):
                w(bad)
            self.assertEqual(self.s.submit({"text":"Count symbols"})["answer"],2)
        w({"path":"x.py","text":"raise RuntimeError('never executed')"})
        self.assertEqual(self.s.submit({"text":"Count symbols"})["answer"],0)

    def test_select_separates_scan_from_matched_locations(self):
        result = self.s.submit({"text":"Select name in parameters where required = false"})
        self.assertEqual(result["graph"][0]["observed"], 3)
        self.assertEqual(len(result["evidence"]), 3)
        self.assertEqual(result["graph"][1]["matched"],
                         ["/source/demo/bag.py#L2:18", "/source/demo/bag.py#L2:26"])

    def test_scope_separation_and_utf8(self):
        source = Source("demo.py","def f():\n    é = 3; value = g(é)\n    def inner():\n        h()\n")
        code = source.one("f").body[1].value
        a,b = source.span(code)
        self.assertEqual(source.raw[a:b].decode(),"g(é)")
        self.assertEqual([x["scope"] for x in source.tables("f")["calls"].rows], ["f","f.inner"])
        json.dumps(self.s.submit({"world":{"inspect":True}}))

    def test_guard_uses_bound_parameter_and_rejects_ambiguity(self):
        issue = "Require a non-empty label for Tags. Raise ValueError on an empty label."
        files = {"tags.py":"class Tag:\n    def __init__(self, label):\n        self.label = label\n"}
        out = self.s.submit({"repair":{"issue":issue, "files":files}})
        self.assertIn("if not label:", out["answer"])
        self.assertEqual(self.s.submit({"text":"Count repairs"})["answer"], 1)
        self.assertIn("Tag.__init__", out["trace"]["scope"])
        for bad, count in [(dict(files, **{"other.py":files["tags.py"]}), 2),
                           ({"tags.py":files["tags.py"].replace("label","token")}, 0)]:
            result = self.s.submit({"repair":{"issue":issue,"files":bad}})
            self.assertIsNone(result["answer"])
            self.assertEqual(result["trace"]["rules"]["guard"]["proposals"], count)
            self.assertEqual(result["trace"]["candidates"], count)
            self.assertIsNone(self.s.submit({"text":"Count repairs"})["answer"])

    def repair(self, issue, body):
        result = self.s.submit({"repair":{"issue":issue, "files":{"library.py":body}}})
        return result["answer"]

    def test_inherited_constructor_keyword(self):
        body = '''class Parent:
    def __init__(self, config, verbose=False):
        self.verbose = verbose
class Child(Parent):
    def __init__(self, config):
        super().__init__(config=config)
'''
        issue = "Child got an unexpected keyword argument 'verbose'"
        out = self.s.submit({"repair":{"issue":issue,"files":{"library.py":body}}})
        patch = out["answer"]
        self.assertEqual(out["trace"]["bindings"]["keyword"], "verbose")
        self.assertEqual(out["trace"]["queries"][1]["matches"][0]["value"], 2)
        self.assertIn("+    def __init__(self, config, verbose=False)",patch)
        self.assertIn("config=config, verbose=verbose",patch)
        self.assertIsNone(self.repair(issue,body.replace("verbose=False","verbose")))
        self.assertIsNone(self.repair(issue,body.replace("Child(Parent)", "Child(Unrelated)")))

    def test_symmetric_assignment(self):
        body = '''def arrange(a, b):
    if isinstance(a, Marker):
        x = expand(a)
    else:
        x = buffer(a.shape)
        x[:a.height, :] = a
    if isinstance(b, Marker):
        y = expand(b)
    else:
        y = buffer(b.shape)
        y[-b.height:, :] = 0
    return glue(x, y)
'''
        issue = "Nested arrays lose a value in arrange."
        self.assertIn("+        y[-b.height:, :] = b", self.repair(issue,body))
        self.assertIsNone(self.repair(issue,body.replace("= a\n","= 1\n")))
        self.assertIsNone(self.repair(issue,body.replace("buffer(a", "other(a")))

    def test_keep_empty_initialization_separate_from_clear(self):
        body = '''class Cache:
    def reset(self):
        self.items = []
class Reader:
    def clear(self):
        self.cache.reset()
'''
        issue = "clear() should use the same list of items."
        out = self.s.submit({"repair":{"issue":issue, "files":{"library.py":body}}})
        patch = out["answer"]
        trace = out["trace"]
        self.assertEqual([q["matches"] for q in trace["queries"]],
                         [[{"at":"/source/library.py#L6:8", "value":6}],
                          [{"at":"/source/library.py#L3:8", "value":3}]])
        self.assertEqual(trace["changes"], self.s.submit({"world":{"collection":"repairs"}})["rows"])
        call, addition = trace["changes"]
        self.assertEqual((call["scope"], addition["scope"]), ("Reader.clear", "Cache.reset"))
        self.assertEqual(body.encode()[call["start"]:call["end"]], b"reset")
        self.assertEqual(trace["bindings"]["cue"], "same list")
        json.dumps(out)
        self.assertIn("+        self.items.clear()",patch)
        self.assertIn("+        self.cache.clear()",patch)
        self.assertNotIn("-        self.items = []",patch)
        self.assertIsNone(self.repair("clear() issue",body))

    def test_default_and_issue_suggestion(self):
        body = "def load(items, limit=5):\n    return items[:limit]\n"
        self.assertIn("limit=10",self.repair("Change the default for limit from 5 to 10",body))
        self.assertIsNone(self.repair("Change the default for limit from 20 to 10",body))
        prefix = "Suggestion\n-    return items[:limit]\n+    "
        self.assertIn("items[:limit+1]",self.repair(prefix+"return items[:limit+1]",body))
        self.assertIsNone(self.repair(prefix+"return external(items)",body))
        self.assertIsNone(self.repair(prefix+"return items[:limit+1]",body+body.replace("load","view")))
