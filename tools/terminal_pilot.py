"""Fetch only the three pinned Terminal-Bench 2.0 pilot tasks, without solutions."""
import argparse
from pathlib import Path
import shutil
from urllib.request import urlopen

REVISION = "f2e8c75e23add71613117eecc9498f53bcd7e04e"
BASE = f"https://huggingface.co/datasets/harborframework/terminal-bench-2.0/resolve/{REVISION}/"
TASKS = {"code-from-image": "environment/code.png",
         "cancel-async-tasks": "tests/test.py",
         "log-summary-date-ranges": "environment/log_generator_deterministic.py"}


def prepare(folder, wheels=None):
    for task, extra in TASKS.items():
        for name in ("task.toml", "instruction.md", "environment/Dockerfile",
                     "tests/test_outputs.py", "tests/test.sh", extra):
            file = folder / task / name
            file.parent.mkdir(parents=True, exist_ok=True)
            if not file.is_file():
                with urlopen(BASE + task + "/" + name, timeout=60) as src:
                    data = src.read()
                file.write_bytes(data)
        if wheels:
            # Supply the two upstream pins offline. Keep test files and reward logic intact.
            tests = folder / task / "tests"
            shutil.copytree(wheels, tests / "wheels", dirs_exist_ok=True)
            path = tests / "test.sh"
            script = path.read_text()
            if "# Install curl" in script:
                pip = ("python3 -m pip install --no-index --find-links=/tests/wheels "
                       "pytest==8.4.1 pytest-json-ctrf==0.3.5 || exit 2\n\n")
                script = script[:script.index("# Install curl")] + pip + script[script.index("# Check if"):]
                script = script[:script.index("uvx ")] + "python3 -m " + script[script.index("pytest --ctrf"):]
                path.write_text(script)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Use a fresh directory for each setup.")
    parser.add_argument("--wheels", type=Path)
    args = parser.parse_args()
    prepare(args.folder, args.wheels)
