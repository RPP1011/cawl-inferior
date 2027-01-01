import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from solve import Session
from world_search import choose
from world_induction import scores


def example(name="process", arg="items", count="limit"):
    return dict(source=dict(focus=name, path="demo.py",
                            text=f"def {name}({arg}, {count}=None):\n    {arg}.sort()\n    return {arg}\n"),
                cases=[dict(args=[[3,1,2],1],expect=[1]), dict(args=[[4,3,2],2],expect=[2,3]),
                       dict(args=[[2,1],0],expect=[]), dict(args=[[3,2]],expect=[2,3])],
                issue="Limit the number of results. Preserve the original list. Return a copy.")


class SearchTests(unittest.TestCase):
    def test_minimal_edits_and_ties(self):
        state = Session().world
        rows = [dict(id=1,cost=1,status="fit"),dict(id=2,cost=1,status="fit"),
                dict(id=3,cost=2,status="fit"),dict(id=4,cost=0,status="rejected")]
        self.assertEqual(choose(state,rows)[0], [1,2])
        self.assertEqual(choose(state,rows[1:])[0], [2])
        self.assertEqual(choose(state,rows[-1:])[0], [])

    def test_fail_closed(self):
        s = Session()
        old = s.world
        for task in (None, {}, dict(example(),budget=0), dict(example(),budget=81),
                     dict(example(),learn="yes"), dict(example(),cases=[]),
                     dict(example(),hidden_answers=[])):
            with self.assertRaises(ValueError):
                s.submit({"experiment":task})
        for name in ("cases","branches","checks","contracts","executions","patterns"):
            with self.assertRaises(ValueError):
                s.submit({"world":{"observe":{name:[{"x":1}]}}})
        with patch("world_search.Sandbox") as sandbox:
            sandbox.return_value.__enter__.return_value.call.side_effect = ValueError("transport")
            with self.assertRaises(ValueError):
                s.submit({"experiment":example()})
        self.assertIs(s.world, old)

    def test_no_repair_if_correct(self):
        s = Session()
        with patch("world_search.Sandbox") as sandbox:
            run = sandbox.return_value.__enter__.return_value.call
            task = dict(example(),issue="")
            run.side_effect = [dict(value=c["expect"], before={"items":c["args"]}) for c in task["cases"]]
            result = s.submit({"experiment":task})
            self.assertIsNone(result["answer"])
            self.assertEqual(result["trace"]["status"],"already_passes")
            self.assertEqual(run.call_count,4)

    @unittest.skipUnless(os.environ.get("CAWL_DOCKER_TESTS"), "opt-in Docker integration")
    def test_trace_transfer_and_invalidation(self):
        s = Session()
        s.submit({"world":{"facts":"Eva is at the park.","inspect":True}})
        first = s.submit({"experiment":dict(example(),learn=True)})
        self.assertIn("+    items = items.copy()",first["answer"])
        self.assertIn("+    return items[:limit]",first["answer"])
        self.assertEqual(s.submit({"text":"Select rule in branches where status = selected"})["answer"],
                         ["copy_then_prefix"])
        events = s.world.tables["executions"].rows
        self.assertEqual(events[2]["identity"],s.world.tables["identities"].rows[0]["identity"])
        self.assertTrue(any(c["failure"]=="unchanged(items)" for c in first["trace"]["checks"]))
        self.assertTrue(s.world.facts)
        self.assertGreater(scores(s.world)["sequence_with_unused_integer","copy_then_prefix"],0.5)
        second = s.submit({"experiment":example("ranked","values","size")})
        self.assertIn("return values[:size]",second["answer"])
        picked = second["trace"]["branches"][second["trace"]["selected"]]
        self.assertGreater(picked["prior"], 0.5)
        self.assertEqual(first["trace"]["branches"][first["trace"]["selected"]]["prior"],0.5)
        s.submit({"world":{"source":{"path":"next.py","text":"v=0"}}})
        self.assertNotIn("executions",s.world.tables)
        self.assertIn("patterns",s.world.tables)
        s.submit({"reset":True})
        self.assertNotIn("patterns",s.world.tables)

