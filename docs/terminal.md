# Terminal-Bench 2.0 file workflows

Cawl passed the log aggregation task on a development rerun. **It passed 0 of 3 fresh tasks.** The new file loop is useful for a narrow class of jobs. These small, selected subsets cannot estimate performance on the full benchmark.

## What ran

We reused the [original three-task pilot](diagnostics.md) for development. Before reading the other three instructions we selected tasks with small Python container setups and locally installable grader dependencies. Their names and environment metadata were visible during selection. We froze the workflow at `b476c57` for the first attempt, then inspected failures and changed input parsing at `8c73505`. Every row below represents one trial per task. Keep the first transfer attempt separate from subsequent development runs.

| Run in [results](../benchmarks/terminal-results.json) | Subset | Agent | Tasks passed | Checks passed |
|---|---|---|---:|---:|
| `cawl-2` | Original pilot | One-call baseline | 0/3 | 0/10 |
| `cawl-work-1` | Exposed pilot | Workflow `b476c57` | 1/3 | 2/10 |
| `cawl-transfer-1` | Fresh first attempt | Workflow `b476c57` | 0/3 | 0/10 |
| `cawl-work-2` | Pilot rerun | Workflow `8c73505` | 1/3 | 2/10 |
| `cawl-transfer-2` | Exposed transfer rerun | Workflow `8c73505` | 0/3 | 0/10 |

All jobs completed with zero Harbor exceptions and zero retries. Every check ran. The two log runs passed both existence and structure/count checks. The [reporter](../tools/terminal_results.py) compares task checksums across runs and rejects missing, skipped or inconsistent grades. The first online setup failure described in the baseline is excluded.

| Task | Calls on first workflow run → rerun | What happened |
|---|---:|---|
| `log-summary-date-ranges` | 16 → 16 | Read 164 files in 12 batches, scanned 94,547 nonblank lines and matched 89,553 requested events. Created a CSV, read it back and earned reward 1. |
| `cancel-async-tasks` | 1 → 1 | Inspected the directory. Existing Python rules lacked bounded concurrency and cancellation. |
| `code-from-image` | 2 → 2 | Obtained 199 OCR characters. Could not interpret the computation in the image. |
| `count-dataset-tokens` | 0 → 1 | A formatting modifier and an example obscured the output. After repair the agent identified the file but lacked dataset retrieval and tokenizer tools. |
| `large-scale-text-editing` | 1 → 0 | Initially listed the directory. The rerun rejected the unsupported Vim script format before accessing any files. |
| `regex-chess` | 0 → 0 | Initially misread a qualification as a prohibition. The rerun recognized the destination but misclassified a mentioned Python checker as input. No chess or regex synthesis rule exists. |

Agent wall time for the log task was 13.18 s and 9.42 s respectively. These measurements include Docker calls, exclude setup and grading, and come from two runs alongside other tasks. They give a rough range only.

## What the result establishes

The new [counting rule](../src/file_reports.py) was designed with the pilot prompt in view. It takes categories, windows, column order, date and output path from the request. It counts actual events and fills holes in an example table. We did not fetch reference solutions. Synthetic checks used 32 pairs of generated reports with the same instruction on each side. Adding one event changed the required counts. All 64 outputs matched an independent calculation across varied categories, date boundaries, windows, columns, filenames and delimiters. These [engineering tests](../tests/test_file_workflow.py) exercise the rule within its intended family. The fresh results give no evidence of broad transfer.

The [workflow](../src/file_workflow.py) is opt-in. A JSON Lines request such as `{"terminal":"Convert input.csv to JSON and save to out.json"}` yields a typed tool call. Return its matching ID with `role` set to `tool` and exactly one of `content` or `error`. Continue until `status` is `stopped` or `verified`. Verification means the new file matched its readback. Only the external grader decides task success.

* The solver proposes operations. The [Harbor adapter](../tools/terminal_agent.py) runs a fixed [file helper](../tools/terminal_io.py) inside the task container. The workflow cannot issue arbitrary shell commands. The separate baseline can.
* Workspaces use `/app` as the working directory. The helper rejects traversal, hidden paths, symlinks and overwrites. Each job has 32 calls, each text read allows 64 files and 512 KiB combined, and one new file can be at most 32 KiB. Listing is limited to 1,024 visible entries.
* Optional image transcription uses host Tesseract on PNGs up to 1 MiB. No OCR text or generated code is executed by the agent. Use trusted tasks, disposable containers and no sensitive mounts or credentials.

## Reproduce

Use Python 3.12, Docker with Compose, and Tesseract with English data. These runs used Harbor 0.32.0 and Tesseract 5.5.0. The [downloader](../tools/terminal_pilot.py) pins the [Hugging Face revision](https://huggingface.co/datasets/harborframework/terminal-bench-2.0/tree/f2e8c75e23add71613117eecc9498f53bcd7e04e). Start in a fresh checkout. Network access is needed for initial downloads and container builds. Local wheels replace the online grader installation. The chess environment also installs the same pinned chess wheel locally. Python tests and reward logic are unchanged.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install harbor==0.32.0
.venv/bin/python -m pip download --only-binary=:all: --python-version 3.13 \
  --dest data/wheels pytest==8.4.1 pytest-json-ctrf==0.3.5
python3 tools/terminal_pilot.py data/pilot --wheels data/wheels
.venv/bin/python -m pip wheel --wheel-dir data/wheels chess==1.11.2
python3 tools/terminal_pilot.py data/transfer --transfer --wheels data/wheels
export PYTHONPATH="$PWD"
for split in pilot transfer
do
  .venv/bin/harbor run --path "$PWD/data/$split" -a tools.terminal_agent:WorkflowAgent \
    --jobs-dir "$PWD/data/jobs" --job-name "$split" --force-build -n 3
done
python3 -BS tools/terminal_results.py data/jobs/pilot data/jobs/transfer
python3 -BS -m unittest discover -s tests
```

These commands reproduce the current workflow. For the first version, run Harbor from commit `b476c57` with a new jobs directory and use the reporter from the current checkout. The [baseline instructions](diagnostics.md) use `CawlAgent`. Future evaluation should reserve new tasks before changing any rules and report all attempts.
