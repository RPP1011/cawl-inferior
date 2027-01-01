"""Session-local bindings between a visual scene and Cawl's event interpreter."""
from copy import copy, deepcopy
import re

import language
import map_queries
import world_data
import world_learning
from rulelab.notebook import Notebook
from world_program import Execution, Plan, parse_question, render
from scene import Frame, World, key
from spatial import Grounding, _name

LEGEND = re.compile(r"(.+?) (?:represents|marks|stands for|denotes) (.+)")
TRAVEL = re.compile(r"(?:in )?(?:which|what) direction should (.+?) "
                    r"(?:travel|move|go|head) (?:to reach|to get to|towards?|to) (.+)")
FROM = re.compile(r"(?:in )?(?:which|what) direction is (.+?) (?:from|relative to) (.+)")


def clauses(text):
    if not isinstance(text, str) or len(text) > 12000:
        raise ValueError("Supply a short string of declarative facts.")
    parts = language.clauses(text)
    if not parts or any(len(s) > 320 for s in parts):
        raise ValueError("Expected nonempty facts of at most 320 characters each.")
    return tuple(parts)


class SharedWorld(Grounding):
    """One current observation, a named legend, and an ordered text history."""

    def __init__(self, scene=None, facts=(), *, notebook=None):
        if len(facts) > 128:
            raise ValueError("Clear the world before exceeding 128 facts.")
        self.scene = {} if scene is None else deepcopy(scene)
        super().__init__(self.scene)
        self.origin = _name(self.scene.get("origin", "provided")) if self.scene else None
        self.facts = facts
        self.story = World()
        self.notebook = notebook if notebook is not None else Notebook()
        self.legend = {}
        self.revision = 0
        self.tables = {}
        self.programs = {}
        self.searches = {}
        self.last = None
        self.terminal = None
        self.plans = {}
        self.actions = {}
        self.transitions = {}
        self.models = {}
        self.watches = {}
        self.raw_batch = None
        self.operator_policy = None
        self.constructions = None
        self.plan_fences = {}
        self._interpret()

    def stage(self, *, scene=None, facts=None, tables=None):
        """Construct a new revision only after validation. Stored records are immutable by convention."""
        state = (copy(self) if scene is None and facts is None else
                 SharedWorld(self.scene if scene is None else scene,
                             self.facts if facts is None else facts, notebook=self.notebook))
        state.steps = []
        state.revision = self.revision + 1
        state.programs = self.programs.copy()
        state.searches = self.searches.copy()
        state.terminal = self.terminal
        state.plans = self.plans.copy()
        state.actions = self.actions
        state.transitions = self.transitions
        state.models = self.models
        state.watches = self.watches
        state.raw_batch = self.raw_batch
        state.operator_policy = self.operator_policy
        state.constructions = self.constructions
        state.plan_fences = self.plan_fences.copy()
        state.tables = self.tables.copy()
        state.last = None
        for stale in world_data.PROCEDURE:
            state.tables.pop(stale, None)
        if tables and "symbols" in tables:
            for stale in world_data.TRIAL | world_data.LIBRARY | world_data.REPAIR | {"causal_sites","causal_checks"}:
                state.tables.pop(stale, None)
        for name, table in (tables or {}).items():
            if table is None:
                state.tables.pop(name, None)
            else:
                state.tables[name] = table
        if len(state.tables.keys() - world_data.RESERVED) > world_data.MAX_TABLES:
            raise ValueError("Too many named collections.")
        return state

    def observe_tool(self, name, result, content):
        """Only a named, matched tool reply can replace a user table."""
        rows = content if isinstance(content, list) else [content]
        rows = [v if isinstance(v, dict) else {"value": v} for v in rows]
        table = world_data.Table.observe(world_data.user_name(name), rows,
                                         "tool/" + result["name"] + "/" + result["tool_call_id"])
        return self.stage(tables={name: table})

    def dialogue(self, text):
        """Use existing evidence for short questions. Ordinary chat stays stateless here."""
        if not isinstance(text, str) or not 1 <= len(text) <= 1200:
            return None
        if self.plans:
            from plan_progress import progress_question
            if reply := progress_question(self,text):
                return reply
        try:
            plan = parse_question(text)
        except ValueError:
            return None
        if plan and (plan.source in self.tables or plan.source in world_data.RESERVED):
            return self.compute(plan)
        if (self.facts or self.scene) and text.rstrip().endswith("?"):
            result = self.respond(self.notebook, question=text)
            if result["answer"] is not None:
                return result

    def _interpret(self):
        lines, paths = [], []
        for i, fact in enumerate(self.facts):
            path = f"/facts/{i}"
            text = language.clean(fact)
            match = LEGEND.fullmatch(text)
            if match:
                marker, place = map(_name, match.groups())
                if place in self.legend and self.legend[place][0] != marker:
                    raise ValueError(f"Conflicting symbols for {place}.")
                self.legend[place] = (marker, path)
            else:
                lines.append(re.sub(r"\b(is|was) (?:currently|now) ", r"\1 ", text))
                paths.append(path)

        # Remap the parser's one-based line numbers after removing the legend.
        events, missed = language.parse(lines)
        if missed:
            raise ValueError(f"Unrecognized world fact at {paths[missed[0]-1]}.")
        for event in events:
            if event.op not in {"at", "take", "give", "inside", "put"}:
                raise ValueError(f"Unsupported world event at {paths[event.line-1]}.")
            proof = tuple(paths[i-1] for i in event.origins)
            self.story.apply(Frame(event.line, event.op, event.args, proof))
        if self.legend.keys() & self.story.parent.keys():
            raise ValueError("A named landmark cannot also be a moving object.")

        # Rebind descriptions when observations change. A missing or ambiguous
        # symbol stays unresolved, even if it was unique in an earlier image.
        self.bindings = {}
        for place, (marker, path) in self.legend.items():
            self.steps = []
            node = super().bind(marker)
            if node:
                self.bindings[place] = (node, self.steps + [
                    dict(query=("represents", marker, place), answer=node,
                         proof=(path, self.objects[node]["path"]))])
        self.steps = []

    def bind(self, noun):
        """Follow movement and custody, then join the current place to its mark."""
        name = key(noun)
        visited = set()
        while name in self.story.parent:
            if name in visited:
                return None
            visited.add(name)
            parent, relation, proof = self.story.parent[name]
            self.steps.append(dict(query=(relation, name), answer=parent, proof=proof))
            name = parent
        if name in self.legend:
            if name not in self.bindings:
                return None
            node, evidence = self.bindings[name]
            self.steps.extend(evidence)
            return node
        if "html_nodes" in self.tables and name not in self.objects:
            from html_world import bind
            found,node = bind(self,name)
            if found:
                direct = self.matches(name)
                if direct and (len(direct)!=1 or direct[0]["id"]!=node):
                    return None
                return node
        return super().bind(name)

    def landmark(self, node):
        """Reverse a unique legend binding for navigation and neighbor queries."""
        if node is None:
            return None
        names = [place for place, (found, _) in self.bindings.items() if found == node]
        if not names:
            return node
        if len(names) == 1:
            self.steps.extend(self.bindings[names[0]][1])
            return names[0]

    def bearing(self, destination, origin):
        source, target = self.bind(origin), self.bind(destination)
        if not source or not target or source == target:
            return None
        x, y = self.objects[source]["position"]
        u, v = self.objects[target]["position"]
        if (x, y) == (u, v):
            return None
        parts = []
        for a, b, positive, negative in ((y, v, "north", "south"), (x, u, "east", "west")):
            if a == b:
                continue
            result = self.direction(source, target, positive)
            if result is None:
                return None
            parts.append(positive if result == "yes" else negative)
        return "".join(parts).capitalize()

    def ask(self, question, options=()):
        text = key(question)
        if match := map_queries.REGION.fullmatch(text):
            return map_queries.region(self, *match.groups(), options)
        if match := map_queries.TURNS.fullmatch(text):
            return map_queries.turns(self, *match.groups())
        if ("directly" in text or " top " in text or " bottom " in text) and (
                match := map_queries.ALIGNED.fullmatch(text)):
            value = self.bearing(map_queries.abbreviation(match[1]), map_queries.abbreviation(match[3]))
            if value:
                return "yes" if value.lower() == map_queries.COMPASS[match[2]] else "no"
            return None
        if match := TRAVEL.fullmatch(text):
            return self.bearing(match[2], match[1])
        if match := FROM.fullmatch(text):
            return self.bearing(match[1], match[2])
        parsed = language.query(text)
        if parsed:
            op, *args = parsed
            if op == "where" and " relative to " in args[0]:
                return self.bearing(*args[0].split(" relative to ", 1))
            if op in {"where", "owner", "container", "transfer", "when", "present"}:
                return self.resolve(self.story, op, *args)
            if op == "neighbour":
                return self.landmark(self.walk(args[0], [args[1]]))
            if op == "attribute" and args[0] in self.story.parent:
                # The color of a location's marker says nothing about its occupants.
                return None
        return super().ask(text)

    def compute(self, plan, *, save=None, expect=None, python=False):
        if isinstance(plan, str):
            plan = self.programs.get(world_data.identifier(plan))
            if plan is None:
                raise ValueError("Unknown saved program.")
        if not isinstance(plan, Plan):
            plan = Plan.parse(plan)
        if save is not None:
            if world_data.identifier(save) in self.searches:
                raise ValueError("That name belongs to a search.")
            if save not in self.programs and len(self.programs.keys() | self.searches.keys()) >= 32:
                raise ValueError("Too many saved programs.")
        if expect is not None and (not world_data.scalar(expect) or type(expect) not in (int, float)
                                   or plan.op == "select"):
            raise ValueError("Use a numeric constraint on a numeric result.")
        response = Execution(self, plan).result(expected=expect)
        if python:
            response["python"] = render(plan)
        if save is not None:
            self.programs[save] = plan.spec()
            response["saved"] = save
        self.last = deepcopy(response)
        return response

    def relation_grammar(self,*,grouping=False):
        # The grouping language predates numeric stream predicates. Importing
        # those readings here can turn a type noun into an extra operation.
        if grouping:
            from relations.grammar import trained
            return trained().for_session(self.notebook)
        from flow.binder import vocabulary
        return vocabulary().for_session(self.notebook)

    def relation_plans(self, intent, inputs, goal, *, requirements=None, audit=False):
        """The same typed semantic search serves table queries and synthesis."""
        from relations.search import candidates
        return candidates(intent,inputs,goal,self.relation_grammar(),requirements=requirements,audit=audit,
                          constructions=self.constructions)

    def relate(self, spec):
        """Evaluate a relation directly over columns in a world collection."""
        import json
        from relations.algebra import Type, shape
        from relations.goals import read_goal
        if (not isinstance(spec,dict) or set(spec)-{'render'}!={'from','fields','intent','goal'}
                or spec.get('render','python') not in ('python','javascript')
                or not isinstance(spec['intent'],str) or not 1<=len(spec['intent'])<=1200
                or spec['goal'] not in ('number','flag','text','sequence','mapping','record','unknown')):
            raise ValueError('Supply a relation source, fields, intent and goal type.')
        fields = spec['fields']
        if (not isinstance(fields,list) or not 1<=len(fields)<=16
                or any(not isinstance(f,str) or not 1<=len(f)<=80 for f in fields)):
            raise ValueError('Use one to sixteen field names.')
        name = world_data.identifier(spec['from'])
        rows = world_data.view(self,name).rows
        response = dict(source='world-relation',collection=name,fields=fields,
                        goal=spec['goal'],revision=self.revision,answer=None)
        if any(row.get(f) is None for row in rows for f in fields):
            return dict(response,reason='Missing field value.')
        columns = [[r[f] for r in rows] for f in fields]
        types = tuple(map(shape,columns))
        target = Type(spec['goal'])
        requirements = read_goal(spec['intent'],types,target,self.relation_grammar(grouping=True),
                                 constructions=self.constructions)
        if requirements:
            response['requirements'] = requirements.describe()
            if requirements.bindings:
                response['grounding'] = requirements.trace()
        else:
            from flow.binder import compile_flow
            flow = compile_flow(spec['intent'],types,target,grammar=self.relation_grammar())
            if flow:
                states = []
                response.update(obligations=flow.obligations(),states=states)
                try:
                    result = flow.run(*columns,history=states)
                except (ValueError,TypeError,IndexError,ArithmeticError):
                    return dict(response,reason='Flow undefined on these observations.')
                if not target.accepts(shape(result)):
                    return dict(response,reason='Result conflicts with the requested type.')
                chosen = dict(steps=' / '.join(flow.labels))
                if 'render' in spec:
                    from flow.render import render
                    language = spec['render']
                    if language=='javascript' and any(type(x) is not int for x in columns[0]):
                        return dict(response,answer=result,chosen=chosen,trace=[chosen],
                                    render_error='JavaScript rendering requires integer observations.')
                    try:
                        response[language] = render(flow,language)
                    except ValueError as exc:
                        response['render_error'] = str(exc)
                return dict(response,answer=result,chosen=chosen,trace=[chosen])
        if 'render' in spec:
            response['render_error'] = 'Only numeric flows can be rendered here.'
        options = self.relation_plans(spec['intent'],types,target,requirements=requirements,audit=True)
        response['trace'] = [c.describe() for c in options]
        options = [c for c in options if not c.missing]
        if not options or (len(options)>1 and options[0].support==options[1].support):
            return dict(response,reason='No unique interpretation.')
        try:
            value = options[0].program.run(*columns)
            if not Type(spec['goal']).accepts(shape(value)):
                return dict(response,reason='Observed result has incompatible type.')
            json.dumps(value,allow_nan=False)
        except (ValueError,TypeError,IndexError,ArithmeticError):
            return dict(response,reason='Operation undefined on observed data.')
        return dict(response,answer=value,chosen=options[0].describe())

    def respond(self, notebook, *, question=None, run=None, start=None, options=()):
        self.steps = []
        grammar = notebook.predict(run) if run is not None else None
        if grammar:
            if not grammar["known"]:
                return grammar
            question = grammar["answer"]
        if start is None and not options:
            plan = parse_question(question)
            if plan and (plan.source in self.tables or plan.source in world_data.RESERVED):
                response = self.compute(plan)
                if grammar:
                    response["grammar"] = grammar
                return response
        value = (self.ask(question, options) if start is None
                 else self.landmark(self.walk(start, question.split())))
        used = {path for step in self.steps for path in step["proof"]}
        evidence = {f"/facts/{i}": fact for i, fact in enumerate(self.facts) if f"/facts/{i}" in used}
        evidence.update({obj["path"]: obj for obj in self.objects.values() if obj["path"] in used})
        if html := self.tables.get("html_nodes"):
            evidence.update({paths[0]:dict(row) for row,paths in zip(html.rows,html.proof)
                             if paths[0] in used})
        result = dict(source="world", origin=self.origin, answer=value,
                      steps=deepcopy(self.steps), evidence=deepcopy(evidence))
        if grammar:
            result["grammar"] = grammar
        if value is None:
            result["reason"] = "Unsupported question, ambiguous reference or missing evidence."
        return result

    def snapshot(self):
        return dict(source="world", origin=self.origin, facts=self.facts,
                    revision=self.revision, collections=world_data.collections(self),
                    programs=deepcopy(self.programs), last=deepcopy(self.last), terminal=deepcopy(self.terminal),
                    searches={name: dict(remaining=len(s.plans), feedback=deepcopy(s.feedback))
                              for name, s in self.searches.items()},
                    objects=deepcopy(list(self.objects.values())),
                    bindings={name: self.bindings[name][0] if name in self.bindings else None
                              for name in self.legend}, state=self.story.snapshot())


def request(session, data):
    """Stage updates until both host validation and interpretation succeed."""
    from spatial import inspect_asset

    if not isinstance(data, dict) or not data or data.keys() - {
            "clear", "scene", "facts", "question", "run", "start", "inspect", "options",
            "observe", "collection", "program", "save", "expect", "python", "learn", "source", "knowledge", "library",
            "actions","transitions","action_model","action_scope","hypotheses","predict_action","watch","raw",
            "interventions","broadcasts","relation","contrasts","html","vocabulary","phrases"}:
        raise ValueError("Unsupported world request.")
    if ("run" in data and "question" in data) or ("start" in data and "run" not in data):
        raise ValueError("Use a question or a learned command with an optional start.")
    for field in ("clear", "inspect", "python"):
        if field in data and data[field] is not True:
            raise ValueError(f"Use true for {field}.")
    command = {k: data[k] for k in ("question", "run", "start") if k in data}
    if any(not isinstance(v, str) or not v.strip() or len(v) > 1200 for v in command.values()):
        raise ValueError("Use short nonempty world commands.")
    if "options" in data:
        options = data["options"]
        if "question" not in command or not isinstance(options, list) or not 2 <= len(options) <= 36:
            raise ValueError("Supply 2 to 36 choices with a question.")
        command["options"] = tuple(_name(o) for o in options)
    if sum((bool(command), "inspect" in data, "collection" in data, "program" in data, "relation" in data,
            "learn" in data, "action_model" in data, "action_scope" in data, "vocabulary" in data,
            "phrases" in data,
            "hypotheses" in data, "predict_action" in data)) > 1:
        raise ValueError("Use one world query at a time.")
    controls = {k: data[k] for k in ("save", "expect", "python") if k in data}
    if controls and (not ("program" in data or ("learn" in data and "python" not in data))
                     or any(v is None for v in controls.values())):
        raise ValueError("Supply program controls with a program.")
    old = SharedWorld(notebook=session.notebook) if data.get("clear") else session.world
    if data.get("clear"):
        old.plans = session.world.plans.copy()
    facts = old.facts + (clauses(data["facts"]) if "facts" in data else ())
    scene = data.get("scene", old.scene)
    if isinstance(scene, str):
        return inspect_asset(session, scene, {"world": deepcopy(data)})
    if not isinstance(scene, dict):
        raise ValueError("Expected scene geometry or an asset ID.")
    tables = {}
    if "html" in data:
        from html_world import observe as read_html
        tables["html_nodes"] = read_html(data["html"])
    if "contrasts" in data:
        from relations.constructions import learned
        constructions = (old.constructions or learned()).extend(data['contrasts'])
        tables.update(constructions.tables())
    if "broadcasts" in data:
        from array_world import observe as observe_shapes
        tables["broadcasts"]=observe_shapes(data["broadcasts"])
    if "interventions" in data:
        from causal_edits import fit
        tables.update({key:None for key in world_data.REPAIR})
        tables.update(fit(data["interventions"]))
        tables.update(causal_sites=None,causal_checks=None)
    if "raw" in data:
        from raw_observations import observe as observe_raw
        batch,raw_tables=observe_raw(data["raw"],old.raw_batch)
        tables.update(raw_tables)
    if "actions" in data:
        from world_actions import register
        actions, tables["action_rules"] = register(data["actions"])
        if any(s.get("scope")=="learned" and any(s.get(k) for k in ("requires","adds","removes"))
               for s in actions.values()):
            raise ValueError("Learn scope from observations on a signature without authored rules.")
        tables.update(action_models=None,action_evidence=None)
    if "source" in data:
        from source_world import observe
        tables.update(observe(data["source"]))
    if "library" in data:
        from world_library import observe
        tables.update(observe(data["library"],data.get("source")))
    if "knowledge" in data:
        from wiki_facts import observe
        tables.update(observe(data["knowledge"]))
    if "observe" in data:
        observations = data["observe"]
        if not isinstance(observations, dict) or not 1 <= len(observations) <= world_data.MAX_TABLES:
            raise ValueError("Observe a mapping from names to record lists.")
        for name, rows in observations.items():
            tables[world_data.user_name(name)] = world_data.Table.observe(name, rows, "user")
    state = old.stage(scene=data.get("scene"), facts=facts if "facts" in data else None,
                      tables=tables) if tables or data.keys() & {"scene","facts","transitions","watch"} else old
    if "contrasts" in data:
        state.constructions = constructions
    if "raw" in data:
        state.raw_batch=batch
    if "actions" in data:
        state.actions = actions
        state.models, state.transitions, state.watches = {}, {}, {}
    if "watch" in data:
        from passive import configure
        configure(state,data["watch"])
    if "transitions" in data:
        from action_semantics import update
        update(state,data["transitions"])
    if command:
        response = state.respond(session.notebook, **command)
    elif "learn" in data:
        response = world_learning.learn(state, data["learn"], data.get("save"), data.get("expect"))
    elif "program" in data:
        response = state.compute(data["program"], **controls)
    elif "relation" in data:
        response = state.relate(data["relation"])
    elif "vocabulary" in data or "phrases" in data:
        from world_vocabulary import request as vocabulary_request
        key = 'phrases' if 'phrases' in data else 'vocabulary'
        state,response = vocabulary_request(state,data[key],by_phrase=key=='phrases')
    elif "collection" in data:
        response = world_data.inspect_table(state, data["collection"])
    elif "hypotheses" in data:
        from action_context import hypotheses
        response=hypotheses(state,data["hypotheses"])
    elif "predict_action" in data:
        from action_context import predict
        response=predict(state,data["predict_action"])
    elif "action_scope" in data:
        from action_scope import describe
        response=describe(state,data["action_scope"])
    elif "action_model" in data:
        action=world_data.identifier(data["action_model"])
        if action not in state.models:
            raise ValueError("No transition evidence for this action.")
        response=dict(source="action_model",action=action,**deepcopy(state.models[action]))
    elif data.get("inspect"):
        response = state.snapshot()
    else:
        response = dict(source="world", updated=True, facts=len(facts), objects=len(state.objects),
                        revision=state.revision)
        if "transitions" in data:
            response["models"]={name:model["status"] for name,model in state.models.items()}
    session.world = state
    return response
