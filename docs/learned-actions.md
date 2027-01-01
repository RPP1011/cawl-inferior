# From demonstrations to actions

Cawl now consults the **existing grammar notebook** for plain instructions,
catalog requests, progress questions and single-tool requests. A session
with registered action schemas requires a grounded interpretation.
The notebook learns words, the order of their outputs and which rule takes
precedence from demonstrations. The planner still uses explicit facts and
effects. A demonstration of the word “send” cannot prove that anything was
sent.

## Walk through an example

Run `python3 -BS src/solve.py` from the repository root. Paste the following
requests one line at a time. The invented word `zorf` lets us check whether
the order comes from examples. The lamp appears only in the inventory.

```jsonl
{"teach":[["review","inspect"],["send","dispatch"],["red","box"],["blue","crate"],["review red","inspect box"],["send blue","dispatch crate"],["send zorf review","inspect dispatch"],["review zorf send","dispatch inspect"],["send red zorf review","inspect dispatch box"],["send zorf review red","inspect box dispatch"]]}
{"world":{"observe":{"inventory":[{"id":"lamp"}]},"actions":{"inspect":{"parameters":[{"name":"item","from":"inventory","field":"id"}],"requires":["available $item"],"adds":["checked $item"],"tool":"scan"},"dispatch":{"parameters":[{"name":"item","from":"inventory","field":"id"}],"requires":["checked $item"],"adds":["sent $item"]}}}}
{"plan":{"name":"order","create":"send lamp zorf review lamp"}}
{"text":"What do we need to know for order?"}
```

1. The learned grammar emits `inspect lamp dispatch lamp`. Inspect
   `reading.grammar.trace` for the reductions. The last one emits the right
   operand before the left because the demonstrations taught that order.
2. Each verb consumes one item argument. The grounding step matches `lamp`
   to `/tables/inventory/0` in this revision. The plan needs `checked lamp`
   before dispatch. Inspection can establish that fact.
3. No step creates `available lamp` and no observation check supplies it.
   The named plan asks “Can you confirm ‘available lamp’?” The source record
   establishes the item's identity only. The route remains blocked.

```jsonl
{"plan":{"name":"order","answer":{"available lamp":true},"evidence":"Shelf audit 42"}}
{"world":{"collection":"action_rules"}}
{"world":{"collection":"plan_rules"}}
{"world":{"collection":"plan_questions"}}
{"plan":"order"}
```

The result proposes `scan` with arguments `{"item":"lamp"}`. No function runs.
The host still chooses whether to perform the action. Follow
[the progress protocol](plan-progress.md) to begin and record it. A manual
answer is a reported fact. To require an observation instead, explicitly bind
the question to a source when creating the plan.

## What the learner does

* [Notebook](../src/rulelab/notebook.py) and [Grammar](../src/rulelab/rewrite.py)
  supply the same learner used by `teach`, `run` and `world.run`. The action
  adapter temporarily adds known single-token identifiers from the declared
  fields. It leaves the taught grammar intact. It consumes the learner's output
  as ordered action IDs and arguments. There is no English pattern matching
  on this path.
* [The action adapter](../src/world_actions.py) uses declared schemas. Parameters
  have an ordered name, collection and field. A parameter must match one row.
  Reference it as a separate token such as `$item` inside a fact. Supply a
  tool name if needed. The author can declare `requires`, `adds`, `removes`
  or [let Cawl learn them from observed transitions](action-semantics.md).
  Inspect `action_rules`
  for the available definitions and `plan_rules` for their grounded facts.
* An unknown word, missing argument, duplicate item or undecidable rewrite
  returns `status: clarify` without creating a plan. Teach additional examples
  or supply a better observation and resubmit. The learner works best on
  short, consistently tokenized commands. It can still generalize incorrectly.
* Registering `world.actions` replaces the schema set and its transition
  evidence. `{"world":{"actions":{}}}` clears both. Providing a catalog in
  this mode requires that every learned action or its tool be offered.
  A formal `steps` array bypasses instruction reading altogether.
* Saving a named plan freezes its grounded actions and reading trace. A later
  grammar change cannot reinterpret work in progress. SQLite retains the
  plan and reported answers. It does not persist the session's teaching
  notebook, action registry or observation tables. A grounded identifier is
  historical evidence. Use live checks for conditions that can change.
  Plans based on learned effects require those models to be available.

## Without a registered action schema

Try the following in a fresh session.

```jsonl
{"teach":[["lo","scan"],["mi","issue"],["po","file"],["lo before mi","issue scan"],["mi before lo","scan issue"]]}
{"procedure":{"instructions":"po before lo","catalog":[{"name":"file"},{"name":"scan"}]}}
{"plan":{"name":"job","create":"po before lo"}}
{"teach":[["dax","remaining"],["zup","job"],["dax zup","remaining job"]]}
{"text":"dax zup"}
```

The examples deliberately reverse the usual meaning of “before”. The first
two requests for a route yield `scan` followed by `file`. The last question
asks what remains in `job`. A new teaching set replaces the old one unless
you specify `extend`. The existing plan keeps its original interpretation.

For a known notebook output, the plain reader treats each output token
as one step. The catalog reader requires a unique segmentation into offered
names. Supply schemas for parameterized actions. Without a full rewrite,
[the span reader](../src/action_grammar.py) can reuse learned order operators
on longer phrases. Built-in English examples cover sequencing, dependencies,
guards and progress queries. The same projection code used by the notebook
learns which parts to copy and in what order. Developers still supply the
examples and their intent labels. Clause boundaries and vetoes for unresolved
conditions remain explicit.

The catalog also fits term weights to the offered names and descriptions,
using [134 inherited lexical examples](../src/catalog_words.tsv) plus session
teachings. Lexical ranking and type compatibility remain heuristics. Inspect
the matches and omissions before adopting a workflow. These grammar changes
concern the planning and tool interfaces. They leave unrelated story, file
format and source-code readers alone.

## What happens when the answer could go either way?

Create this separate structured plan. One branch delivers, the other holds.
Neither is justified by the absence of payment information.

```jsonl
{"plan":{"name":"invoice","create":{"initial":["open"],"goal":["closed"],"questions":{"paid":{"ask":"Has the invoice been paid?","otherwise":"owed"}},"steps":["Check when open. Add checked.","Deliver when checked and paid. Add closed.","Hold when checked and owed. Add closed."]}}}
{"plan":{"name":"invoice","begin":"Check"}}
{"plan":{"name":"invoice","complete":"ATTEMPT","evidence":"Review 8"}}
{"text":"What's next for invoice?"}
{"plan":{"name":"invoice","answer":{"paid":false},"evidence":"Billing record 17"}}
{"plan":{"name":"invoice","answer":{"paid":null},"evidence":"Record withdrawn"}}
```

Replace `ATTEMPT` with the ID from `begin`. Cawl can check the invoice in
either case. It waits after that step. A false answer supplies `owed` and
selects `Hold`. Retracting the report with `null` reopens the question while
preserving the completed check. Only one answer is current for a reported
question. Earlier answers remain in history.

### Get evidence from an observation or a tool

Use the same plan protocol with a boolean field instead of a manual answer.
A filter identifies the record. Without `tool`, the current collection supplies
the evidence. Specifying `tool` requires a matched tool reply from that function.

```jsonl
{"plan":{"name":"lookup","create":{"questions":{"paid":{"ask":"Has invoice X been paid?","otherwise":"owed","from":"invoices","field":"paid","where":[["id","=","X"]],"tool":"lookup_invoice"}},"goal":["resolved"],"steps":["Deliver when paid. Add resolved.","Hold when owed. Add resolved."]}}}
{"plan":{"name":"lookup","gather":{"fact":"paid","tool":{"type":"function","function":{"name":"lookup_invoice","parameters":{"type":"object","properties":{"id":{"type":"string"}},"required":["id"]}}},"arguments":{"id":"X"}}}}
{"role":"tool","tool_call_id":"CALL_ID","content":{"id":"X","paid":false}}
{"plan":"lookup"}
```

Use the ID from the proposed call in place of `CALL_ID`. The example supplies
a simulated tool response. The host is responsible for execution and for
authenticating the source. Cawl checks the function name, arguments against
the supplied schema, reply ID and observation filter. The question reports
`yes`, `no`, `unknown` or `conflict`. No matches, missing values and non-boolean
fields are unknown. Disagreeing boolean records are conflicting. Neither
establishes a positive or negative fact. Replace the collection with a better
observation to resolve a conflict. A failed tool call supplies no new evidence.
The previous successful observation can remain in the world.

### How far to proceed

The [conditional planner](../src/plan_questions.py) first searches for a route
using established facts. If necessary it enumerates up to five relevant
unanswered yes/no inputs, giving at most 32 possible worlds. More inputs defer
the search until some are resolved. For each case it uses the existing bounded
planner. This costs up to one direct search plus one search per case.

`alternatives` lists conditional routes. `remaining` contains only their common
prefix that is executable without assumptions. `total` is null while the route
is conditional. A missing route in even one case prevents speculative progress.
This is conservative. Other feasible common steps could exist outside the
particular routes found. A change of evidence can switch the unstarted suffix.
An active attempt stays pinned and must be resolved before switching branches.

The two-way mechanism applies to named plans with questions. Only learned
named plans automatically turn unsupplied external prerequisites into questions.
An ordinary formal procedure keeps its existing closed set of facts. Declare
unknown inputs with `questions` when creating a named plan. Use `checks` for
aggregate conditions and `verify` for measured postconditions.

[See the paired planning and grammar trials](partial-trial.md).
