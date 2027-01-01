"""Attach a local image to a Cawl session. Run with no arguments for a small worked example."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solve import Session


SAMPLE = {"origin": "authored", "instances": [
    {"concept": "red circle", "position": [40, 80]},
    {"concept": "blue square", "position": [160, 120]},
    {"concept": "green star", "position": [200, 30]}]}
STORY = ("The red circle represents a warehouse. The blue square represents a hospital. "
         "The green star marks a station. A truck is currently at the warehouse.")
QUESTION = "Which direction should the truck travel to reach the hospital?"


def read_image(file, name):
    from vision import decode
    if name == "symbols":
        from benchmark_vision import train_marks, checked
        reader = train_marks(checked(ROOT/"data", "maps-train.parquet", False))
    else:
        import diagram_readers
        reader = getattr(diagram_readers, name)
    return reader(decode(file.read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path)
    parser.add_argument("--reader", choices=["markers", "blocks", "labels", "symbols"], default="markers")
    parser.add_argument("--facts")
    parser.add_argument("--question")
    parser.add_argument("--jsonl", action="store_true", help="Accept further requests on stdin")
    args = parser.parse_args()
    session = Session()
    call, = session.submit({"world": {"scene": "view"}})["tool_calls"]
    scene = read_image(args.image, args.reader) if args.image else SAMPLE
    session.submit({"role": "tool", "tool_call_id": call["id"], "content": scene})
    facts = args.facts or (STORY if not args.image else None)
    if facts:
        session.submit({"world": {"facts": facts}})
    if args.question or not args.jsonl:
        job = {"question": args.question or QUESTION} if args.question or not args.image else {"inspect": True}
        print(json.dumps(session.submit({"world": job}), indent=None if args.jsonl else 2))
    if args.jsonl:
        for line in sys.stdin:
            try:
                data = json.loads(line)
                if isinstance(data, dict) and ("world" in data and isinstance(data["world"], dict)
                                              and isinstance(data["world"].get("scene"), str)):
                    raise ValueError("This demo host loads one image from the command line.")
                print(json.dumps(session.submit(data), allow_nan=False), flush=True)
            except (ValueError, KeyError, AttributeError, TypeError, IndexError, ArithmeticError, RecursionError) as exc:
                print(json.dumps(dict(error=str(exc))), flush=True)


if __name__ == "__main__":
    main()
