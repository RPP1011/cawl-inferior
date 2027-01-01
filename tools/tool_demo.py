"""Run two allowlisted, offline functions through Cawl's tool protocol."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from solve import Session
from logic import calc


def calculate(expression):
    try:
        value = calc(expression)
    except (ArithmeticError, KeyError, SyntaxError, TypeError, ValueError, RecursionError):
        value = None
    if value is None:
        raise ValueError("Use a short arithmetic expression.")
    return value


def count_words(text):
    return len(text.split())


HANDLERS = {"calculator": calculate, "count_words": count_words}
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "count_words",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
        "patterns": ["Count the words in {text}", "How many words are in {text}"],
    },
]


def run(session, text):
    print("You:", text)
    reply = session.submit({"text": text, "tools": TOOLS})
    if reply.get("tool_calls"):
        call, = reply["tool_calls"]
        fn = call["function"]
        print("Call:", fn["name"], fn["arguments"])
        result = {"role": "tool", "tool_call_id": call["id"]}
        try:
            handler = HANDLERS[fn["name"]]
            result["content"] = handler(**json.loads(fn["arguments"]))
        except ValueError as exc:
            result["error"] = str(exc)
        reply = session.submit(result)
    print("Error:" if reply["source"] == "tool_error" else "Cawl:", reply["answer"])


if __name__ == "__main__":
    prompts = [" ".join(sys.argv[1:])] if len(sys.argv) > 1 else [
        "Calculate (12 + 3) * 4",
        "How many words are in a small offline tool?",
    ]
    session = Session()
    for prompt in prompts:
        run(session, prompt)
