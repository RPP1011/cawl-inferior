"""Typed observations and live views of the current scene and event model."""
from copy import deepcopy
from dataclasses import dataclass
import json
import math
import re

NAME = re.compile(r"[a-z][a-z0-9_]{0,47}")
PROGRESS = ("plans", "plan_steps", "plan_events", "plan_dependencies", "plan_questions", "plan_rules")
NARRATIVE = ("perspectives", "events", "entities", "places")
UNREAD = ("fact_claims", "fact_residue")
VIEWS = (*NARRATIVE, "objects", "rules", "feedback", *UNREAD, *PROGRESS)
TRIAL = {"cases", "contracts", "executions", "checks", "branches"}
PROCEDURE = {"procedure_steps", "procedure_links", "procedure_inputs"}
LIBRARY = {"libraries", "imports", "apis", "api_calls", "dependencies"}
REPAIR = {"repair_frames","repair_cases","repair_links","repair_hypotheses","repair_checks","array_operations"}
RULE_AUDIT = ("rule_cases", "rule_catalog", "rule_examples", "rule_applications", "rule_effects")
RESERVED = {*VIEWS, *RULE_AUDIT, *TRIAL, *PROCEDURE, *LIBRARY, *REPAIR, "broadcasts", "action_rules","action_models","action_evidence",
            "synthesis_examples", "synthesis_plans", "synthesis_goals", "operator_history",
            "comparison_evidence", "comparison_rules", "grammar_evidence", "grammar_bindings",
            "synthesis_hypotheses", "synthesis_disagreements",
            "synthesis_obligations", "synthesis_states",
            "synthesis_rounds", "synthesis_votes",
            "synthesis_construction", "synthesis_derivation",
            "synthesis_intent", "synthesis_readings",
            "word_senses", "synthesis_senses", "synthesis_meanings",
            "synthesis_words", "word_coverage", "synthesis_phrases", "phrase_coverage",
            "raw_entities","raw_relations","raw_patterns","raw_summary",
            "causal_rules","causal_trials","causal_sites","causal_checks","causal_hypotheses",
            "patterns", "operations", "artifacts", "output", "goals", "buckets", "sources",
            "symbols", "parameters", "calls", "assignments", "references", "bases", "conditions", "repairs",
            "identities", "flows", "inheritance", "constraints", "wiki_facts", "html_nodes"}
MAX_TABLES = 16
MAX_ROWS = 512


class Unknown(ValueError):
    """Evidence is missing, as distinct from an observed empty set."""


def identifier(name):
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("Use a lowercase identifier of up to 48 characters.")
    return name


def user_name(name):
    if identifier(name) in RESERVED:
        raise ValueError("That name is a built-in world collection.")
    return name


def scalar(value):
    return (value is None or type(value) is bool or
            (type(value) in (float, int) and abs(value) <= 10**15 and math.isfinite(value))
            or (isinstance(value, str) and len(value) <= 512))


@dataclass(frozen=True)
class Table:
    origin: str
    rows: tuple
    proof: tuple

    @classmethod
    def observe(cls, name, rows, origin):
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise ValueError("Expected at most 512 records.")
        for row in rows:
            if (not isinstance(row, dict) or not 1 <= len(row) <= 24
                    or any(not isinstance(k, str) or not 1 <= len(k) <= 80
                           or not scalar(v) for k, v in row.items())):
                raise ValueError("Use flat records with bounded fields and scalar values.")
        if len(json.dumps(rows, ensure_ascii=False).encode()) > 65536:
            raise ValueError("Collection exceeds 64 KiB.")
        return cls(origin, tuple(dict(row) for row in rows),
                   tuple((f"/tables/{name}/{i}",) for i in range(len(rows))))

    def describe(self):
        return dict(origin=self.origin, rows=len(self.rows),
                    fields=sorted({k for row in self.rows for k in row}))


def view(world, name):
    """Derive rows on demand. A scene replacement cannot leave stale coordinates."""
    if name == "perspectives":
        from rulelab.language.perspective import collection
        if not world.reports:
            raise Unknown("No scoped observations.")
        return collection(world.reports)
    if name in UNREAD:
        return unread_view(world,name)
    if name in PROGRESS:
        from plan_progress import projection
        return projection(world,name)
    if name in RULE_AUDIT:
        if name not in world.rule_audit:
            raise Unknown("No explained questions in this revision.")
        return world.rule_audit[name]
    if name in world.tables:
        return world.tables[name]
    if name in ('grammar_evidence','grammar_bindings'):
        from rulelab.flow.binder import vocabulary
        from rulelab.relational.induction import tables, with_lessons
        return tables(with_lessons(vocabulary().retrieval,world.word_lessons))[name]
    if name in ('comparison_rules','comparison_evidence'):
        from rulelab.relational.constructions import learned
        return (world.constructions or learned()).tables()[name]
    if name not in VIEWS:
        raise Unknown(f"No observation for {name}.")
    if name == "objects" and not world.scene:
        raise Unknown("No scene observed.")
    if name not in ("objects", "rules", "feedback") and not world.facts:
        raise Unknown("No narrative observed.")
    rows, proof = [], []
    if name == "feedback":
        if not world.searches:
            raise Unknown("No searches.")
        for name, search in world.searches.items():
            for i, row in enumerate(search.feedback):
                rows.append(row)
                proof.append((f"/searches/{name}/feedback/{i}",))
        return Table("feedback", tuple(rows), tuple(proof))
    if name == "rules":
        if not world.notebook.examples:
            raise Unknown("No grammar examples.")
        for i, (x, y) in enumerate(world.notebook.examples):
            rows.append(dict(prompt=" ".join(x), translation=" ".join(y)))
            proof.append((f"/rules/{i}",))
        return Table("grammar", tuple(rows), tuple(proof))
    if name == "objects":
        for obj in world.objects.values():
            x, y = obj["position"]
            rows.append(dict(id=obj["id"], name=obj["name"], x=x, y=y,
                             color=obj.get("color"), area=obj.get("area"), score=obj.get("score")))
            proof.append((obj["path"],))
    elif name == "events":
        for i, event in enumerate(world.story.events):
            actor, target, *rest = event.args
            rows.append(dict(index=i, op=event.op, actor=actor, target=target,
                             destination=rest[0] if rest else None))
            proof.append(event.origins)
    elif name == "entities":
        for entity in sorted(world.story.parent):
            parent, relation, why = world.story.parent[entity]
            location, where = world.story.root(entity)
            holder, who = world.story.owner(entity)
            rows.append(dict(name=entity, relation=relation, parent=parent,
                             location=location, holder=holder))
            proof.append(tuple(sorted(set(why + where + who))))
    else:
        for place, (marker, path) in world.legend.items():
            node, steps = world.bindings.get(place, (None, []))
            rows.append(dict(name=place, marker=marker, id=node))
            proof.append(tuple(sorted({path} | {p for step in steps for p in step["proof"]})))
    return Table("vision" if name == "objects" else "grounding" if name == "places" else "text",
                 tuple(rows), tuple(proof))


def unread_view(world, name):
    """Facts the story did not apply: every claim read from them, or their literal text."""
    from rulelab.language.observe import escape
    from rulelab.language.word_rules import lexicon, show
    rows, proof = [], []
    for path, frames in world.unread:
        fact = world.fact(path)
        span = dict(fact=int(path.rsplit("/", 1)[1]), start=0, end=len(fact))
        programs = lexicon().read(fact)
        if name == "fact_residue":
            if not frames and not programs:
                rows.append(dict(span, text=escape(fact)))
                proof.append((path,))
            continue
        # Readings are rivals. Claims within one reading hold together.
        found = [("events", i, f.render()) for i, f in enumerate(frames)]
        found += [("words", i, show(c)) for i, p in enumerate(programs) for c in sorted(p.claims, key=show)]
        for reader, reading, claim in found:
            rows.append(dict(span, reader=reader, reading=reading, claim=claim))
            proof.append((path,))
    if not rows:
        raise Unknown("Every observed fact was applied.")
    return Table("text", tuple(rows), tuple(proof))


def collections(world):
    tables = {name: table.describe() for name, table in world.tables.items()}
    for name in (*VIEWS, *world.rule_audit):
        try:
            tables[name] = view(world, name).describe()
        except Unknown:
            pass
    return tables


def inspect_table(world, name):
    table = view(world, identifier(name))
    return dict(source="world", revision=world.revision, collection=name,
                origin=table.origin, rows=deepcopy(list(table.rows)), proof=table.proof)
