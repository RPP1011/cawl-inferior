"""Example host. CLI paths come from the operator, never from a model response."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from solve import Session


EXAMPLE = {"structure": {"panels": [
    {"position": [48, 64], "size": [60, 48]},
    {"position": [128, 128], "size": [44, 32]},
    {"position": [208, 192], "size": [24, 20]},
]}}


def inspect(args):
    if args.scene:
        return json.loads(args.scene.read_text())
    if not args.image:
        return EXAMPLE
    from vision import Photos, panels, decode
    if args.model:
        reader = Photos(args.model)
    else:
        sys.path.insert(0, str(args.latent_programs.resolve()))
        reader = panels
    return reader(decode(args.image.read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--scene", type=Path)
    source.add_argument("--image", type=Path)
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument("--latent-programs", type=Path)
    backend.add_argument("--model", type=Path, help="OpenCV Zoo NanoDet ONNX file")
    command = parser.add_mutually_exclusive_group()
    command.add_argument("--question")
    command.add_argument("--walk", help="Example learned command, e.g. 'zup twice'")
    parser.add_argument("--start", default="panel_1")
    args = parser.parse_args()
    if bool(args.image) != bool(args.model or args.latent_programs):
        parser.error("--image requires --latent-programs or --model and vice versa")
    session = Session()
    if args.walk:
        session.submit({"teach": [["dax", "left"], ["zup", "right"], ["dax twice", "left left"],
                                  ["dax then zup", "left right"]]})
        query = dict(run=args.walk, start=args.start)
    else:
        query = dict(question=args.question or "Is the largest panel left of the smallest one?")
    call, = session.submit(dict(scene="demo", **query))["tool_calls"]
    assert call["function"]["name"] == "inspect_scene"
    assert json.loads(call["function"]["arguments"]) == {"asset_id": "demo"}
    result = session.submit(dict(role="tool", tool_call_id=call["id"], content=inspect(args)))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
