# Improving Cawl one decision at a time

The useful question after a missed answer is which input or rule would have changed the outcome. Start with a reproducible failure, change one thing and keep the original result.

## Trace a request

Use the same JSON Lines requests as `src/solve.py`. The local tracer captures selected Python returns, their source lines and the final response. It restores the previous profiler even on exceptions. The output includes answers and may contain private input. Use the ordinary solver for timing.

```sh
python3 -BS tools/trace_request.py <<'EOF'
{"scene":{"instances":[{"concept":"cat","position":[10,20]},{"concept":"dog","position":[30,10]}]},"question":"Is the cat left of the dog?"}
EOF
```

[trace_request.py](../tools/trace_request.py) follows the tool router, selected chat fallbacks, learned grammar, question parser and spatial resolver. The scene response also carries the detected objects and proof paths. This records observed function returns. To test causality, replay the request with one controlled change.

| Question | Controlled check | What happened |
|---|---|---|
| Does a filename steer routing? | Change only `summary.csv` to `report.csv` in the log task and replay locally. | Neither request selected a command. The original fell through to `chat.gist`, whose summary keyword matched the filename. The renamed version reached `workbench.solve`. |
| Does the command tool work? | Give the same Harbor adapter a direct command that writes a known file in a separate Docker task. | The verifier found the file. This control is outside the benchmark. |
| Did the spatial grammar fail? | Replay the same detected positions with corrected object names. | All 26 missed map questions recovered. The [reader change and holdout check](spatial.md) target the visual cause. |

## Terminal-Bench 2.0 pilot

[Three tasks](https://huggingface.co/datasets/harborframework/terminal-bench-2.0/tree/f2e8c75e23add71613117eecc9498f53bcd7e04e) were chosen to cover three skills with small Python environments. Each received one attempt. Harbor 0.32.0 built the upstream task Dockerfiles. [CawlAgent](../tools/terminal_agent.py) sends the unmodified instruction and a single `run_command` function to a fresh Cawl session. A call runs inside the task environment. Cawl can receive its output once. It has no autonomous loop for inspecting files, revising plans or retrying. The image task requires deciding to open a file. This adapter presents the task instruction and a shell, with no automatic image extraction.

| Task | Cawl route | Shell calls | Grader checks passed | Reward |
|---|---|---:|---:|---:|
| `cancel-async-tasks` | Asked for the command | 0 | 0/6 | 0 |
| `code-from-image` | Asked for clarification | 0 | 0/2 | 0 |
| `log-summary-date-ranges` | Summarized the request | 0 | 0/2 | 0 |

**0/3 tasks passed.** All three required files were absent. This is a local pilot. The first attempt failed during the online verifier bootstrap because the container could not verify the download certificate. We discarded those rewards. The reported run used local wheels for the same two pinned test packages, keeping the original Python tests, working-directory check and reward logic. All ten checks ran. The control used the same adapter with an explicit `/call run_command` and earned 1/1 separately.

Run only on trusted fixtures in a disposable Docker environment. The agent can execute terminal commands in that environment. Keep credentials and sensitive mounts outside it. The pilot downloader only fetches the three selected tasks and omits reference solutions. Use fresh directories.

```sh
python3.12 -m venv .harbor
.harbor/bin/python -m pip install harbor==0.32.0
.harbor/bin/python -m pip download --only-binary=:all: --python-version 3.13 \
  --dest data/wheels pytest==8.4.1 pytest-json-ctrf==0.3.5
python3 tools/terminal_pilot.py data/terminal-offline --wheels data/wheels
PYTHONPATH="$PWD" .harbor/bin/harbor run --path "$PWD/data/terminal-offline" \
  -a tools.terminal_agent:CawlAgent --jobs-dir "$PWD/data/jobs" --force-build -n 3
```

For the upstream online installer, omit `--wheels` and prepare a different task directory. Inspect each trial's `agent/cawl.json`, `verifier/ctrf.json` and `verifier/reward.txt`. A reward without a completed test report can conceal an environment failure.

## Follow-up

The [file workflow and new trials](terminal.md) implement the bounded loop below. The original pilot remains the baseline.

## Evaluation practice

1. Measure first-action selection on original, unseen tasks in a disposable workspace. Compare equivalent requests with changed filenames, paraphrases, misleading words and ambiguous instructions. Record whether Cawl identifies the input, required output and first useful action. Keep ordinary summary requests as negative controls.
2. Offer narrow, typed operations for listing a directory and reading a file. Return observations to an explicit task state. Then test a bounded sequence of read, transform, write and verify. Track which operation failed, the evidence used and the stopping condition. Keep all side effects in the host.
3. Evaluate a proposed rule on held-out task families. Require the affected behavior to improve and check for new false actions, broader regressions and CPU costs. Preserve before-and-after results. Never teach benchmark solutions. Separate subsequent development reruns from first evaluations.
4. Keep one behavior change per commit with a regression or reproducible diagnostic. Run `python3 -BS -m unittest discover -s tests` at each checkpoint. Recheck the frozen core manifest, grammar transfer and tool-routing benchmarks before merging a general rule change.
