# Testing decisions under incomplete information

## Protocol

Reserve Pyperplan tasks 09 and 10 in each of the six domains in
[the earlier trial](procedure-trial.md). Keep all 12, including failures.
Use the same 4,000-state search limit per search and the pinned source
archive. Freeze the planner and driver before running these tasks.

This is a local adaptation of public, fully specified tasks. We introduce one
unknown bit about what the user wants. A yes means all the original goals.
A no waives the lexicographically first goal absent from the initial state,
if any. Add two final actions, each requiring its own answer and the
corresponding goal facts. Both establish a new terminal fact. Leave the
original actions and starting facts untouched.

* Start with neither answer. Compare the proposed routes to each other and
  independently check every original action and final goal in Pyperplan.
  Before the answer, permit only an applicable prefix shared by both proposed
  routes. Neither final action can begin early.
* Exercise both answers separately after the shared prefix. Resume through
  the named plan API, then check all transitions, the selected final action
  and the achieved goal. Count a missing route or a budget cutoff as a miss.
  Keep the two answers paired by task. Confirmations are simulated.
* Repeat the unknown phase with the previous planner using two independent
  checks for yes and no. Count whether it presents a single speculative
  route, lists both alternatives or exposes a step outside the new common
  prefix. A different first action alone does not prove an unsafe outcome.

Use separate unit tests for false, absent, retracted and conflicting reports,
tool replies, restart, multiple questions and the search limit. These controls
cannot establish general language understanding or reliability of real tools.

## Results

**Nine of twelve tasks passed both answers.** The planner and driver were
frozen at `36d1c3c`. The later automatic questions for learned action inputs
left the formal trial unchanged on rerun. The previous planner came from
`96862b9`.

| Domain | Paired successes | Shared steps on 09 / 10 | Limiting cases |
|---|---:|---:|---|
| Blocks | 2/2 | 6 / 7 | |
| Gripper | 0/2 | — / — | Full route hit the limit on 09, both did on 10 |
| Logistics | 2/2 | 0 / 0 | |
| Miconic | 2/2 | 0 / 8 | |
| Movie | 2/2 | 6 / 6 | |
| Satellite | 1/2 | — / 13 | Full route hit the limit on 09 |

The nine successful pairs yielded 18 validated branches and 393 simulated
original actions, counting each prefix once per branch. Six tasks had 46
shared steps in all, counting each prefix once per task. Three had zero shared
steps and requested information before starting. The other three failed the
paired test at the state limit. The driver stopped each failed pair before
execution, even if one forecast was available.

The baseline returned one route in nine cases and exhausted search in three.
It exposed no explicit alternatives. In three of the nine solved pairs its
first suggested action lay outside the observed common prefix. Other plans
can exist. This comparison measures whether Cawl makes the branch explicit.
It does not establish that each earlier suggestion was incorrect or that these
are optimal contingent policies. [Inspect all cases](../benchmarks/partial/paired.jsonl).

## Did the learner control the order?

We also held the instruction string fixed and reversed the ordering examples
in the grammar notebook. In **648/648 paired cases** the two outputs matched
their respective expected orders and contained a learned reduction trace.
Six deliberately unsupported or incomplete prompts all asked for clarification.

These are synthetic controls. Six connective words, including two English ones,
combine with twelve ordered pairs of distinct verbs and nine ordered object
pairs. The three object identifiers only appear in the world. Each teaching set
has twelve examples including the four verb translations. Only two verbs occur
in the multiword demonstrations. The test has a narrow construction and
reuses the same action schemas. It does not measure open vocabulary language
understanding or infer action semantics. The regression test disables the
pattern reader while comparing opposite teachings.
[Inspect the learned trace](../benchmarks/partial/grammar.json).

## Reproduce

Use a Git checkout with full history and a fresh output directory. The planning trial needs the earlier
revision for its baseline. The grammar control uses only the standard library.

```sh
mkdir -p data/partial/previous
git archive 96862b9 | tar -x -C data/partial/previous
python3 -m pip install pyperplan==2.1
curl -fLsS https://codeload.github.com/aibasel/pyperplan/tar.gz/586b99f060bfe457f359aa8b4bae1a299fa4e8c7 -o data/procedures.tar.gz
PYTHONHASHSEED=0 python3 -B tools/benchmark_partial.py data/partial/previous/src/solve.py data/partial/paired.jsonl
cmp data/partial/paired.jsonl benchmarks/partial/paired.jsonl
python3 -BS tools/check_action_grammar.py data/partial/grammar.json
```

The generated grammar file includes all 648 paired records. The committed
summary omits the full `records` array. The PDDL driver checks the archive
digest before parsing the tasks. The evidence package contains the full
paired records and a transcript of the [guide](learned-actions.md).
