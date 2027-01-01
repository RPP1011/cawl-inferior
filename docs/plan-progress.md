# Where did we leave off?

A named plan keeps a goal, completed actions, a current action, and the rest of
the proposed route in Cawl's shared world. Ask about it between turns or reopen
a local SQLite checkpoint. Creating, starting, or reopening a plan never calls
a tool. A host or a person carries out the work and supplies evidence.

## Try it

From the repository root, run the following commands on a POSIX host.

```sh
python3 -BS tools/plan_demo.py
mkdir -p data
python3 -BS src/solve.py --plans data/review.sqlite
```

The [demo](../tools/plan_demo.py) uses a temporary directory. It converts a real
CSV to JSON, verifies the new file by reading it back, and saves the completed step.
It reopens the plan in a new session and asks where it left off. It then converts
the JSON back to CSV, checks the second readback, and compares the restored records
with the originals. The host permits just these two jobs.
[See the run and both checks](../benchmarks/language/demo.json).

The second command starts a JSON Lines session. Send each request on its own line
using a new checkpoint for the first run.

```jsonl
{"plan":{"name":"review","create":{"instructions":"Check the form. Do not release the record until approval arrives.","checks":{"approval arrives":{"program":{"from":"approval","op":"count","where":[["ok","=",true]]},"equals":1}}}}}
{"plan":{"name":"review","begin":"Check the form"}}
```

Copy the returned `attempt` value into the next request in place of `ATTEMPT`.
For this example the reviewer's reference is a manual report.

```jsonl
{"plan":{"name":"review","complete":"ATTEMPT","evidence":"Review log 42"}}
{"text":"Where did we leave off?"}
```

Cawl reports one of two steps complete. The next action, `Release the record`,
is blocked by the missing fact `approval arrives`. You can exit and reopen
`python3 -BS src/solve.py --plans data/review.sqlite` here. The following
observation stands in for an approval record from a trusted source.

```jsonl
{"text":"What have we done on review?"}
{"world":{"observe":{"approval":[{"ok":true}]}}}
{"text":"What's next for review?"}
{"plan":"review"}
{"plan":{"name":"review","history":true}}
```

The action is now ready. It has yet to be started or completed. To inspect
progress with the same query operators used for files or scenes, try these
requests.

```jsonl
{"text":"Select action in plan_steps where name = review and status = done"}
{"world":{"collection":"plans"}}
{"world":{"collection":"plan_dependencies"}}
{"world":{"collection":"plan_events"}}
```

`plan_dependencies` holds the edges inferred from English or a catalog.
For formal actions, prerequisites and effects are defined directly in
[the procedure](procedures.md). Use `history` for full verification details.
With multiple plans, include the name in a question such as “What's left for review?”

## State transitions

Use one command at a time inside `{"plan":{"name":"review", ...}}`.

| Command | Effect |
|---|---|
| `"create":spec` | Accept a short instruction string, an instruction object, or a formal procedure without `replay`. The returned `remaining` includes the current action. |
| `"begin":"Check the form"` | Match the exact current action and test prerequisites. Open a single attempt and return its ID. |
| `"complete":"ID"` | Check the ID, prerequisites and evidence, apply the action's effects, then advance. |
| `"fail":"ID","evidence":"Form missing"` | Close this attempt without advancing. A retry uses `begin` and receives a different ID. |
| `"pause":true`, `"resume":true` | Stop or resume between attempts. |
| `"replan":true` | Find a new route from confirmed facts and current checks. Preserve completed actions and prior events. The total may change. |
| `"cancel":true` | Stop permanently and preserve the record. |

Resolve an active attempt before pausing, cancelling or replanning. A delayed
or repeated completion cannot advance a second step. A route may anticipate
a future check, but the check must pass at both start and completion. If the
check fails mid-attempt, the plan is blocked and the attempt stays open.
A result of `budget` or `unreachable` means there is no usable route, even if
`remaining` is empty. Check `status` for completion.

### What counts as evidence?

By default a completion requires a nonempty `evidence` note of up to 320
characters. Its basis is `reported`. To require a measured outcome instead,
give `verify` alongside `create`, keyed by exact action name.

```jsonl
{"plan":{"name":"packing","create":"Scan label. Then seal box.","verify":{"Scan label":{"program":{"from":"scans","op":"count","where":[["parcel","=","P17"],["valid","=",true]]},"equals":1}}}}
{"plan":{"name":"packing","begin":"Scan label"}}
{"world":{"observe":{"scans":[{"parcel":"P17","valid":true}]}}}
{"plan":{"name":"packing","complete":"ATTEMPT"}}
```

Replace `ATTEMPT` with the ID from `begin`. An `observed` completion requires
a fresh, passing table observation after the attempt starts. A note cannot
override it. The event retains the measured value, origin and evidence paths.
Freshness means the table was observed again. The host must ensure the source
is trustworthy and corresponds to this job. Use identifying fields in filters.
Reopening an active attempt requires checking what happened externally before
retrying. Cawl cannot guarantee exactly-once execution by an outside service.

## Instructions and their limits

For learned wording, parameterized actions, and questions with alternative
outcomes, see [the grammar and incomplete information guide](learned-actions.md).
The following describes the original reader when no actions are registered.

Use `{"procedure":"Before you sign it, review the file. Archive it after you sign it."}`
to simulate a route. Use `plan.create` to track actual progress. Lists, explicit
order and a small set of condition phrases are supported. Declare conditions
by name in `checks` or `initial`. Plain instructions get one completion fact
per action. To represent effects such as consuming stock or invalidating an
approval, supply explicit actions and facts. Give repeated actions distinct
names. The reader accepts at most 8,000 characters and 32 distinct actions.

An optional `catalog` under `create` or `procedure` supplies names, descriptions
and input/output type lists. Cawl proposes matches and dependencies. Inspect
`reading.nodes`, `reading.links`, `reading.guards` and `reading.unmatched`
before adopting a route. It can omit steps, conflate repeated tools and pick
the wrong tool. It does not fill arguments. Use structured steps for measured
gates with catalog actions. [Read the held-out evaluation](language-trial.md).

## Storage

Plans are in memory unless you specify `--plans` or `Session(plan_db=path)`.
Use a dedicated trusted local database outside any tool's working directory.
The file stores plaintext specifications, attempt IDs, evidence and history.
Keep secrets out of notes. A session accepts up to 16 named plans, including
finished ones. Use a fresh file for a separate batch.

Each change writes a versioned checkpoint before returning. If another writer
has advanced the same plan, reload it before continuing. `{"reset":true}`
starts a new session and reloads saved plans if configured. Without a database
it discards them. `{"world":{"clear":true}}` keeps plans and clears world
observations. Neither the checkpoint nor a reset preserves live tool calls,
file handles, or the contents of observation tables. Supply fresh observations
after reopening. The event version gives the order within a plan across sessions.
