"""Offline contract tests for the public Session and JSON Lines interfaces."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solve import Session


def tool(name, fields, *patterns):
    spec = {
        "type": "function",
        "function": {
            "name": name,
            "parameters": {
                "type": "object",
                "properties": fields,
                "required": list(fields),
                "additionalProperties": False,
            },
        },
    }
    if patterns:
        spec["patterns"] = list(patterns)
    return spec


WEATHER = tool("get_weather", {"city": {"type": "string"}})
SEARCH = tool("search", {"query": {"type": "string"}})
CONVERT = tool(
    "convert",
    {"amount": {"type": "number"}, "unit": {"type": "string", "enum": ["cm", "m"]}},
    "convert {amount} to {unit}",
)
REQUEST = {"text": "What's the weather in São Paulo?", "tools": [SEARCH, WEATHER]}


class ToolTests(unittest.TestCase):
    def call(self, session, request=REQUEST):
        reply = session.submit(request)
        self.assertIsNone(reply["answer"])
        self.assertEqual(reply["source"], "tool_call")
        call, = reply["tool_calls"]
        self.assertEqual(call["type"], "function")
        return call

    def test_weather_and_result(self):
        session = Session()
        call = self.call(session)
        self.assertEqual(call["function"]["name"], "get_weather")
        self.assertEqual(json.loads(call["function"]["arguments"]), {"city": "São Paulo"})
        result = {"role": "tool", "tool_call_id": call["id"], "content": {"temp": 18}}
        reply = session.submit(result)
        self.assertEqual(reply["name"], "get_weather")
        self.assertEqual(json.loads(reply["answer"]), {"temp": 18})
        self.assertEqual(reply["source"], "tool_result")
        with self.assertRaises(ValueError):
            session.submit(result)
        self.assertNotIn("tool_calls", session.submit({"text": REQUEST["text"]}))

    def test_typed_phrase_and_explicit_call(self):
        call = self.call(Session(), {"tools": [CONVERT], "text": "Convert -2.5 to cm"})
        self.assertEqual(json.loads(call["function"]["arguments"]), {"amount": -2.5, "unit": "cm"})
        custom = tool("list_items", {"limit": {"type": "integer"}, "all": {"type": "boolean"}})
        call = self.call(Session(), {"tools": [custom], "text": '/call list_items {"limit":3,"all":true}'})
        self.assertEqual(json.loads(call["function"]["arguments"]), {"limit": 3, "all": True})
        call = self.call(Session(), {"tools": [tool("ping", {})], "text": "/call ping"})
        self.assertEqual(json.loads(call["function"]["arguments"]), {})

    def test_infer_new_signatures_without_patterns(self):
        area = tool("rectangle_area", {"width": {"type": "number"}, "height": {"type": "number"}})
        median = tool("median", {"xs": {"type": "array", "items": {"type": "integer"}}})
        page = tool("book_title", {"author": {"type": "string"}})
        for text, name, args in [
            ("Rectangle area for height 4 and width 2.5", "rectangle_area", {"width": 2.5, "height": 4}),
            ("Find the median of 7, 3, 2", "median", {"xs": [7, 3, 2]}),
            ('Find a book title by "Ada P."', "book_title", {"author": "Ada P."}),
        ]:
            with self.subTest(text=text):
                call = self.call(Session(), {"text": text, "tools": [area, median, page]})
                self.assertEqual(call["function"]["name"], name)
                self.assertEqual(json.loads(call["function"]["arguments"]), args)
        for text in ("Find the median of 1.2, 3", '/call median {"xs":[true]}',
                     "Rectangle area for width 4 and width 2"):
            reply = Session().submit({"text": text, "tools": [area, median]})
            self.assertEqual(reply["source"], "clarify-tool")

    def test_inference_respects_opt_out_negation_and_ties(self):
        first = tool("check_inventory", {})
        other = tool("get_inventory", {})
        for text, tools in [
            ("Check inventory", [dict(first, patterns=[])]),
            ("Don't check inventory", [first]),
            ("Check inventory", [first, other]),
        ]:
            reply = Session().submit({"text": text, "tools": tools})
            self.assertNotIn("tool_calls", reply)
        self.call(Session(), {"text": "/call check_inventory", "tools": [dict(first, patterns=[])]})

    def test_bad_arguments_and_unknown_tool_do_not_dispatch(self):
        session = Session()
        for text in (
            "Weather?", "Convert three to cm", "Convert 4 to ft", "/call unknown",
            "/call convert {", '/call convert {"amount":1e999,"unit":"cm"}',
            '/call convert {"amount":true,"unit":"cm"}',
            '/call convert {"amount":"2","unit":"cm"}',
            '/call convert {"amount":4,"unit":"m","extra":0}',
        ):
            with self.subTest(text=text):
                reply = session.submit({"text": text, "tools": [WEATHER, CONVERT]})
                self.assertNotIn("tool_calls", reply)
                self.assertEqual(reply["source"], "clarify-tool")
        self.call(session)

    def test_ambiguous_match_and_unrelated_text(self):
        session = Session()
        backup = tool("other", {"city": {"type": "string"}}, "weather in {city}")
        reply = session.submit({"text": "Weather in Oslo", "tools": [backup, WEATHER]})
        self.assertEqual(reply["source"], "clarify-tool")
        for tools in ([], [SEARCH, WEATHER]):
            reply = session.submit({"text": "Hi", "tools": tools})
            self.assertEqual(reply, Session().submit({"text": "Hi"}))

    def test_bad_definitions(self):
        for tools in (
            [WEATHER, WEATHER], [None], [{"type": "unknown"}],
            [tool("bad", {"arg": {"type": "object"}})],
            [tool("bad", {"arg": {"type": "integer", "minimum": 1}})],
            [tool("bad", {}, "look up {undeclared}")],
            [tool("bad", {"arg": {"type": "string"}}, "{arg}")],
        ):
            with self.subTest(tools=tools), self.assertRaises(ValueError):
                Session().submit({"text": "Hi", "tools": tools})

    def test_pending_error_reset_and_isolation(self):
        a, b = Session(), Session()
        call = self.call(a)
        other = self.call(b)
        msg = {"role": "tool", "tool_call_id": call["id"], "error": "offline"}
        for session, invalid in [(b, msg), (a, REQUEST), (a, dict(msg, content="extra"))]:
            with self.assertRaises(ValueError):
                session.submit(invalid)
        self.assertEqual(a.submit(msg)["source"], "tool_error")
        self.assertEqual(b.submit({"reset": True}), {"reset": True})
        with self.assertRaises(ValueError):
            b.submit(dict(msg, tool_call_id=other["id"]))
        self.call(b)

    def test_returned_text_is_data(self):
        session = Session()
        call = self.call(session)
        text = '/call search {"query":"hello"}'
        result = session.submit({"role": "tool", "tool_call_id": call["id"], "content": text})
        self.assertEqual(result["answer"], text)
        self.assertNotIn("tool_calls", result)

    def test_json_lines(self):
        with subprocess.Popen([sys.executable, "-BS", str(ROOT / "src/solve.py")],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
            def send(obj):
                print(json.dumps(obj), file=proc.stdin, flush=True)
                return json.loads(proc.stdout.readline())

            call, = send(REQUEST)["tool_calls"]
            self.assertIn("error", send({"role": "tool", "tool_call_id": "wrong", "content": 0}))
            reply = send({"role": "tool", "tool_call_id": call["id"], "content": 0})
            self.assertEqual(reply["answer"], "0")
            self.assertEqual(send({"reset": True}), {"reset": True})
            proc.stdin.close()
        self.assertEqual(proc.returncode, 0)

    def test_demo_executes_allowlisted_functions(self):
        out = subprocess.check_output([sys.executable, "-BS", str(ROOT / "tools/tool_demo.py")], text=True)
        self.assertIn("Call: calculator", out)
        self.assertIn("Cawl: 60", out)
        self.assertIn("Call: count_words", out)
        self.assertIn("Cawl: 4", out)


if __name__ == "__main__":
    unittest.main()
