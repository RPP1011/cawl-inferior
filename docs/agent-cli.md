# Running Cawl from an agent

Cawl accepts one JSON object per line and flushes one JSON reply per line. Reuse a process for a conversation. Send `{"reset":true}` to start another, or close stdin to exit. Use a separate process per concurrent conversation. A tool call is a request to the host. See the [tool protocol](tools.md) before authorizing actions.

## Start from source

Python 3.11 or newer is sufficient for the offline interpreter. Run this from the repository root.

```sh
printf '%s\n' '{"text":"4 + 5"}' | python3 -BS src/solve.py --trace-plan
```

## Install the command

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e .
cawl --help
printf '%s\n' '{"text":"4 + 5"}' | python3 -m cawl --trace-plan
```

An editable install sees changes to the checkout and its [optional resources](resources.md) after a restart. To work offline with setuptools 77+ and wheel already installed, add `--no-build-isolation --no-index` to the install command. To distribute a standalone CLI, build a wheel with `python3 -m pip wheel --no-deps . -w dist` and install it in a separate environment with `python3 -m pip install --no-index dist/cawl_inferior-*.whl`.

The wheel includes the Python runtime, grammar lessons, catalog words and stop list. It excludes downloaded databases, image readers, benchmark data and developer tooling. The launcher starts the same [solver](../src/solve.py) with site packages and Python environment overrides disabled. Its private modules stay out of the host's import namespace. Keep using the checkout for resource builds and evaluation.

## Read replies

* By default the solver returns the original response. With `--trace-plan`, each line has a `plan` array of ordered operations and the original `response`. Invalid input yields an empty plan and a response containing `error`. The process continues.
* An answer of `null` can indicate insufficient evidence. Inspect `status`, `reason` and any requested clarification. Preserve the distinction between an abstention and a negative answer.
* Use `--plans PATH` for a dedicated SQLite store for named plans. Ordinary dialogue state lives only in the process.
* For demonstrations, rejected readings and the effect of withholding a rule, use [world.explain](rule-audit.md). The [session examples](usage.md) cover teaching and reset. [RuleLab's execution notes](rulelab-plan.md) explain how to inspect planner calls in a source checkout.
