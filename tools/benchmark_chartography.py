"""Evaluate Surge AI's two public Chartography examples locally. No judge calls."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen

from benchmark_vision import ROOT, Session
from diagram_readers import labels
from vision import decode, panels


REV = "af22460580c2e04317a5c0050893d80d4078b936"
URL = f"https://huggingface.co/datasets/surgeai/Chartography-v1.1/resolve/{REV}/tasks/"
TASKS = [
    ("healthcare_20b800b0",
     "4e765a03-f960-48fc-91af-bf9cf113b97d_3eee2e19-18b3-49a7-bcc3-04bd35ef8786_00c17774-11d4-48b1-a6fa-82c05fb4945a.png",
     "bcc42a85a29426c67ce3be31df8e1353aa9e27748ed85e435d8a96af64b64710",
     "43456713233342e854cd8304a7d927cfa273dcd8676e9ca15cf9abb57183e9cb"),
    ("stem_civil_environmental_engineering_379cb4d1",
     "129b64c6-b3a7-499e-b616-0103bf89fc18_6f2945b8-3404-4ade-a4a0-39f60b34b814_e9a808e4-ca1d-45e7-9cda-2d60f3eb705e.png",
     "27c61544803e26bdefa5f3cd69ce97c176031005782dd31e752c7c11580d16e0",
     "75e767d9246450df47062cf4cee026917176043e4cb571e6b6cfe0a9a4abd74d"),
]


def load(name, digest, download):
    path = ROOT / "data" / "chartography" / "tasks" / name
    if download and not path.exists():
        with urlopen(URL + name, timeout=60) as stream:
            raw = stream.read()
        if sha256(raw).hexdigest() != digest:
            raise ValueError("Download failed verification")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Unexpected file {name}")
    return raw


def evaluate(download, readers):
    outcomes = []
    for task, image, prompt_hash, image_hash in TASKS:
        prompt = load(task+"/instruction.md", prompt_hash, download).decode().split("---")[0].strip()
        rgb = decode(load(task+"/environment/initial_workspace/"+image, image_hash, download))
        for name, reader in readers.items():
            session = Session()
            call, = session.submit({"world": {"scene": "chart", "question": prompt}})["tool_calls"]
            observation = reader(rgb)
            result = session.submit({"role": "tool", "tool_call_id": call["id"], "content": observation})
            outcomes.append(dict(task=task, reader=name, answer=result["answer"],
                                 objects=len(session.world.objects), truncated=observation.get("truncated", False),
                                 reason=result.get("reason")))
    return dict(revision=REV, tasks=len(TASKS), official_judge=False, outcomes=outcomes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--latent-programs", type=Path)
    args = parser.parse_args()
    readers = {"ocr": labels}
    if args.latent_programs:
        sys.path.insert(0, str(args.latent_programs.resolve()))
        readers["panels"] = panels
    print(json.dumps(evaluate(args.download, readers), indent=2))
