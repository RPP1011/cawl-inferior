"""Fetch a pinned Terminal-Bench 2.0 subset, without solutions."""
import argparse
from pathlib import Path
import re
import shutil
from urllib.request import urlopen

REVISION = "f2e8c75e23add71613117eecc9498f53bcd7e04e"
BASE = f"https://huggingface.co/datasets/harborframework/terminal-bench-2.0/resolve/{REVISION}/"
TASKS = {"code-from-image": ("environment/code.png",),
         "cancel-async-tasks": ("tests/test.py",),
         "log-summary-date-ranges": ("environment/log_generator_deterministic.py",)}
TRANSFER = {"count-dataset-tokens": (),
            "large-scale-text-editing": ("environment/gen_large_csv.py", "tests/gen_large_csv.py",
                                         "environment/tests/gen_large_csv.py", "environment/tests/test_outputs.py"),
            "regex-chess": ("environment/check.py",)}


def prepare(folder, wheels=None, transfer=False):
    for task, extras in (TRANSFER if transfer else TASKS).items():
        for name in ("task.toml", "instruction.md", "environment/Dockerfile",
                     "tests/test_outputs.py", "tests/test.sh", *extras):
            file = folder / task / name
            file.parent.mkdir(parents=True, exist_ok=True)
            if not file.is_file():
                with urlopen(BASE + task + "/" + name, timeout=60) as src:
                    data = src.read()
                file.write_bytes(data)
        if wheels:
            # Supply the upstream pins offline. Keep test files and reward logic intact.
            tests = folder / task / "tests"
            shutil.copytree(wheels, tests / "wheels", dirs_exist_ok=True)
            path = tests / "test.sh"
            script = path.read_text()
            if "# Install curl" in script:
                packages = re.findall(r"-w ([a-zA-Z0-9_-]+==[0-9.]+)", script)
                if not packages:
                    raise ValueError("Missing upstream verifier requirements.")
                pip = ("python3 -m pip install --no-index --find-links=/tests/wheels "
                       + " ".join(packages) + " || exit 2\n\n")
                script = script[:script.index("# Install curl")] + pip + script[script.index("# Check if"):]
                script = script[:script.index("uvx ")] + "python3 -m " + script[script.index("pytest --ctrf"):]
                path.write_text(script)
            if task == "regex-chess":
                # The build and verifier need the same library in separate stages.
                wheel, = wheels.glob("chess-1.11.2-*.whl")
                build = folder / task / "environment"
                shutil.copy2(wheel, build / wheel.name)
                dockerfile = build / "Dockerfile"
                dockerfile.write_text(dockerfile.read_text().replace(
                    "RUN pip install chess",
                    f"COPY {wheel.name} /tmp/\nRUN pip install --no-index /tmp/{wheel.name}"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Use a fresh directory for each setup.")
    parser.add_argument("--wheels", type=Path)
    parser.add_argument("--transfer", action="store_true")
    args = parser.parse_args()
    prepare(args.folder, args.wheels, args.transfer)
