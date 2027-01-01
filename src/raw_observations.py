"""Induce two-place constructions from repeated observations, without executing text."""
from collections import defaultdict
import csv
from pathlib import PurePosixPath
import re

from rulelab.rewrite import Grammar
from world_data import Table

# Lexical boundaries only. Relation names are supplied by the observations.
TOKEN=re.compile(r"(?:[\w./-]+|[^\s])")


def constructions(records):
    """Find common context with two varying slots, then learn its projection.

    Group by token position and anchor, never by a list of known predicates.
    Duplicates do not count as independent examples. Reject ambiguous spans.
    """
    groups=defaultdict(dict)
    for tokens,origin,line in records:
        if not 3<=len(tokens)<=7 or any(len(t)>120 for t in tokens):
            continue
        for i,word in enumerate(tokens):
            if any(c.isalpha() for c in word):
                groups[len(tokens),i,word].setdefault(tokens,(origin,line))
    seen=set()
    for rows in groups.values():
        if len(rows)<2:
            continue
        columns=list(zip(*rows))
        varying=[i for i,c in enumerate(columns) if len(set(c))>1]
        if len(varying)!=2:
            continue
        a,b=varying
        head=next(iter(rows))
        literals=[t for i,t in enumerate(head) if i not in varying]
        identity={t for i in varying for t in columns[i]}
        if identity.intersection(literals) or any(not any(ch.isalnum() for ch in t) for t in identity):
            continue
        template=tuple("$1" if i==a else "$2" if i==b else t for i,t in enumerate(head))
        if template in seen:
            continue
        seen.add(template)
        name=" ".join(t for t in literals if any(c.isalpha() for c in t))
        if not name or len(name)>100 or len(" ".join(template))>240:
            continue
        # Collapse the constant context to one operator, retaining its
        # position with respect to both arguments. Keep one witness out
        # when possible and check its projection with unseen variables.
        index=next(i for i in range(len(head)) if i not in varying)
        def phrase(x):
            return tuple(name if i==index else x[i] for i in sorted((index,a,b)))
        examples=[(phrase(x),(x[a],x[b])) for x in rows]
        fit=examples[:-1] if len(examples)>2 else examples
        grammar=Grammar(fit,identity={t for _,pair in fit for t in pair})
        if any(grammar.predict(x,variables=y)!=y for x,y in examples):
            continue
        yield template,name,[(tokens,origin,line,grammar.predict(phrase(tokens),variables=identity))
                             for tokens,(origin,line) in rows.items()]


def table(name, rows, proof):
    """Cap public views by both row count and encoded size without cutting a row."""
    import json
    size=2
    for i,row in enumerate(rows):
        size+=len(json.dumps(row,ensure_ascii=False).encode())+2
        if i>=512 or size>65536:
            rows=rows[:i]
            break
    checked=Table.observe(name,rows,"raw")
    return Table("raw",checked.rows,tuple(proof[:len(rows)]))


class Graph:
    def __init__(self):
        self.links=[]
        self.templates=[]
        self.records=[]
        self.paths=set()
        self.skipped_lines=0

    def add(self,subject,relation,obj,origin,line,kind,support=1):
        if not all(isinstance(t,str) and 0<len(t)<=512 for t in (subject,relation,obj,origin)):
            return
        self.links.append(dict(subject=subject,relation=relation,object=obj,
                               origin=origin,line=line,kind=kind,support=support))

    def file(self,path,origin,line):
        if path not in self.paths:
            self.paths.add(path)
            p=PurePosixPath(path)
            self.add(str(p.parent),"contains",path,origin,line,"path")
            if p.suffix:
                self.add(path,"extension",p.suffix,origin,line,"path")

    def text(self,text,origin):
        lines=text.splitlines()
        self.skipped_lines+=max(0,len(lines)-4096)+sum(len(s)>1024 for s in lines[:4096])
        lines=lines[:4096]
        # A repeated sequence of named fields can describe records without
        # a table header. Require the same complete schema on every record.
        blocks=defaultdict(list)
        for n,line in enumerate(lines,1):
            if len(line)>1024:
                continue
            for sep in (":","="):
                key,mark,value=line.partition(sep)
                if mark and key.strip().replace("-","_").isidentifier() and value.strip():
                    blocks[sep].append((key.strip(),value.strip(),n))
                    break
        for block in blocks.values():
            locations=defaultdict(list)
            for i,(key,_,_) in enumerate(block):
                locations[key].append(i)
            for indices in locations.values():
                if len(indices)<2:
                    continue
                width=indices[1]-indices[0]
                if not 2<=width<=24 or any(b-a!=width for a,b in zip(indices,indices[1:])):
                    continue
                entries=[block[i:i+width] for i in indices]
                schema=[k for k,_,_ in entries[0]]
                if (len(set(schema))!=width or any([k for k,_,_ in row]!=schema for row in entries)):
                    continue
                index=next((j for j in range(width) if len({r[j][1] for r in entries})==len(entries)),None)
                if index is None:
                    continue
                for row in entries:
                    for j,(key,value,line) in enumerate(row):
                        if j!=index:
                            self.add(row[index][1],key,value,origin,line,"record",len(entries))
                break
        for n,line in enumerate(lines,1):
            if not line.strip() or len(line)>1024:
                continue
            path=line.strip()
            if path.startswith(("/","./")) and not any(c.isspace() for c in path):
                self.file(path,origin,n)
            tokens=tuple(TOKEN.findall(line))
            self.records.append((tokens,origin,n))
        # Repeated rectangular records with a distinct header. The choice
        # of key requires a unique, nonempty value in every observed row.
        for delim in ("\t",",","|",";"):
            if len(lines)<3 or delim not in lines[0]:
                continue
            try:
                data=list(csv.reader(lines,delimiter=delim,strict=True))
            except csv.Error:
                continue
            fields=[x.strip() for x in data[0]]
            rows=[r for r in data[1:] if r]
            if (not 2<=len(fields)<=24 or len(set(fields))!=len(fields) or len(rows)<2 or
                    not all(f.isidentifier() for f in fields) or any(len(r)!=len(fields) for r in rows)):
                continue
            key=next((i for i in range(len(fields)) if all(r[i] for r in rows)
                      and len({r[i] for r in rows})==len(rows)),None)
            if key is None:
                continue
            for n,row in enumerate(data[1:],2):
                if row:
                    for i,f in enumerate(fields):
                        if i!=key:
                            self.add(row[key],f,row[i],origin,n,"column",len(rows))
            break

    def learn(self):
        matched=defaultdict(list)
        for template,name,rows in constructions(self.records):
            self.templates.append(dict(pattern=" ".join(template),relation=name,support=len(rows)))
            for tokens,origin,line,(a,b) in rows:
                matched[origin,line,tokens].append((a,name,b,len(rows)))
        for (origin,line,_),choices in matched.items():
            if len(choices)==1:
                a,name,b,support=choices[0]
                self.add(a,name,b,origin,line,"induced",support)

    def tables(self):
        def cite(row):
            return f"/raw/{row['origin']}#L{row['line']}"
        entities={}
        links=self.links
        for r in links:
            for k in ("subject","object"):
                entities.setdefault(r[k],cite(r))
        templates=self.templates
        result={
            "raw_entities":table("raw_entities",[dict(name=e) for e in entities],[(p,) for p in entities.values()]),
            "raw_relations":table("raw_relations",links,[(cite(r),) for r in links]),
            "raw_patterns":table("raw_patterns",templates,[(f"/raw/pattern/{i}",) for i in range(len(templates))])}
        summaries=[]
        for name,observed in (("raw_entities",len(entities)),("raw_relations",len(links)),
                              ("raw_patterns",len(templates))):
            shown=len(result[name].rows)
            summaries.append(dict(collection=name,observed=observed,shown=shown,
                                  truncated=shown<observed,skipped_lines=self.skipped_lines))
        result["raw_summary"]=Table.observe("raw_summary",summaries,"raw")
        return result


def prepare(data,previous=None):
    if not isinstance(data,dict) or data.keys()-{"terminal","files","extend"}:
        raise ValueError("Supply a terminal transcript and/or a mapping of paths to text.")
    terminal=data.get("terminal","")
    files=data.get("files",{})
    if (not isinstance(terminal,str) or not isinstance(files,dict) or not (terminal or files)
            or type(data.get("extend",False)) is not bool
            or any(not isinstance(k,str) or not k or len(k)>400 or not isinstance(t,str)
                   for k,t in files.items())):
        raise ValueError("Use nonempty raw observations and text files.")
    if data.get("extend") and previous:
        terminal="\n".join(filter(None,(previous["terminal"],terminal)))
        files={**previous["files"],**files}
    if len(terminal.encode())>262144 or len(files)>32 or sum(len(t.encode()) for t in files.values())>4_000_000:
        raise ValueError("Raw observation budget exceeded.")
    return dict(terminal=terminal,files=dict(files))


def observe(data,previous=None):
    from raw_source import connect
    batch=prepare(data,previous)
    graph=Graph()
    graph.text(batch["terminal"],"terminal")
    source={}
    for path,content in batch["files"].items():
        graph.file(path,path,1)
        if path.endswith(".py"):
            source[path]=content
        else:
            graph.text(content,path)
    connect(graph,batch["terminal"],source)
    graph.learn()
    return batch,graph.tables()
