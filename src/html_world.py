"""Inert HTML fragments as source observations. Layout always comes from a scene."""
from collections import defaultdict
from html.parser import HTMLParser

from scene import key
from world_data import Table


VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
SKIP = frozenset("head script style template noscript iframe object svg canvas textarea".split())
ROLES = dict(button="button", img="img", select="combobox", nav="navigation",
             main="main", table="table", tr="row", td="cell", th="columnheader",
             li="listitem", ol="list", ul="list", form="form",
             **{f"h{i}":"heading" for i in range(1,7)})
INPUTS = dict(button="button", submit="button", reset="button", text="textbox",
              search="searchbox", checkbox="checkbox", radio="radio", number="spinbutton")


def role(tag, attrs):
    if "role" in attrs:
        return attrs["role"]
    if tag=="input":
        return INPUTS.get(attrs.get("type","text").lower())
    if tag=="a" and "href" in attrs:
        return "link"
    return ROLES.get(tag)


class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.nodes = []
        self.starts = 0

    def handle_starttag(self, tag, attributes):
        self.starts += 1
        if self.starts>512 or len(self.stack)>=32 or len(attributes)>64:
            raise ValueError("HTML element, nesting or attribute limit exceeded.")
        attrs = {k:v or "" for k,v in attributes}
        if len(attrs)!=len(attributes):
            raise ValueError("Duplicate HTML attribute.")
        hidden = (tag in SKIP or "hidden" in attrs or attrs.get("aria-hidden","").lower()=="true"
                  or (tag=="input" and attrs.get("type","").lower()=="hidden")
                  or (self.stack and self.stack[-1][1] is None))
        node = None
        if not hidden:
            number = len(self.nodes)
            parent = self.stack[-1][1] if self.stack else None
            line, col = self.getpos()
            node = (dict(index=number, tag=tag, role=role(tag,attrs) or "generic", id=attrs.get("id",""),
                         parent=parent[0]["index"] if parent else None), attrs, [],
                    f"/html/{number}#L{line}:{col}")
            self.nodes.append(node)
            if tag=="br":
                self.handle_data(" ")
        if tag not in VOID:
            self.stack.append((tag,node))

    def handle_startendtag(self, tag, attrs):
        if tag not in VOID:
            raise ValueError("Use explicit HTML end tags.")
        self.handle_starttag(tag,attrs)

    def handle_data(self, text):
        if self.stack and self.stack[-1][1] is not None:
            for _,node in self.stack:
                node[2].append(text)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop()[0]!=tag:
            raise ValueError("Mismatched HTML end tag.")

    def table(self):
        if self.stack:
            raise ValueError("Supply a balanced HTML fragment.")
        ids, labels = {}, defaultdict(list)
        for row,attrs,chunks,path in self.nodes:
            row["text"] = " ".join("".join(chunks).split())
            if row["id"]:
                if row["id"] in ids:
                    raise ValueError("Ambiguous HTML id.")
                ids[row["id"]] = row["index"]
            if row["tag"]=="label" and attrs.get("for"):
                labels[attrs["for"]].append(row["index"])
        rows,proof = [],[]
        for row,attrs,_,path in self.nodes:
            refs = []
            if links := attrs.get("aria-labelledby","").split():
                if len(links)>8 or any(i not in ids for i in links):
                    raise ValueError("Need one to eight resolvable label references.")
                refs = [ids[i] for i in links]
                source = "aria-labelledby"
            elif attrs.get("aria-label","").strip():
                source = "aria-label"
            elif row["tag"] in ("input","button","select") and row["id"] in labels:
                refs = labels[row["id"]]
                source = "label"
            elif row["tag"]=="img":
                source = "alt"
            else:
                source = "text"
            name = (" ".join(self.nodes[i][0]["text"] for i in refs) if refs else
                    row["text"] if source=="text" else attrs.get(source,""))
            row.update(label=" ".join(name.split()) or None, label_source=source)
            rows.append(row)
            proof.append((path,*(self.nodes[i][3] for i in refs)))
        checked = Table.observe("html_nodes",rows,"html")
        return Table(checked.origin,checked.rows,tuple(proof))


def observe(text):
    if not isinstance(text,str) or len(text.encode())>65536:
        raise ValueError("Supply at most 64 KiB of HTML.")
    reader = Reader()
    try:
        reader.feed(text)
        reader.close()
    except AssertionError as exc:
        raise ValueError("Malformed HTML declaration.") from exc
    return reader.table()


def bind(world, name):
    """Associate one explicit label with one text detection in the current scene."""
    table = world.tables["html_nodes"]
    matches = [(r,p) for r,p in zip(table.rows,table.proof)
               if r["label_source"]!="text" and r["label"] and key(r["label"])==name]
    if not matches:
        return False,None
    if len(matches)!=1:
        return True,None
    row,paths = matches[0]
    token = key(row["text"])
    # A wrapper and its sole child may contain the same text. A separate
    # occurrence elsewhere has no reliable correspondence with this control.
    def above(ancestor,descendant):
        parent = descendant["parent"]
        while parent is not None:
            if parent==ancestor["index"]:
                return True
            parent = table.rows[parent]["parent"]
        return False
    if not token or any(other is not row and key(other["text"])==token
                        and not (above(row,other) or above(other,row)) for other in table.rows):
        return True,None
    candidates = [obj for obj in world.objects.values() if obj["name"]==token]
    if len(candidates)!=1:
        return True,None
    obj, = candidates
    world.steps.append(dict(query=("html_label",name,token),answer=obj["id"],
                            proof=(*paths,obj["path"])))
    return True,obj["id"]
