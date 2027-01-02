"""Bounded, source-backed paths through the existing word sense inventory."""
from collections import deque
from functools import lru_cache

import reason


@lru_cache(maxsize=4)
def indexed(db):
    return bool(db.execute("select 1 from sqlite_master where type='table' and name='wordnet_links'").fetchone())


def available():
    return reason.dictionary_available() and indexed(reason.db())


@lru_cache(maxsize=16384)
def neighbors(db,node):
    return tuple(db.execute('select relation,target from wordnet_links where source=?',(node,)))


@lru_cache(maxsize=16384)
def labels(db,node):
    return tuple(r[0].casefold() for r in db.execute(
        """select d.title from wordnet w join docs d on d.rowid=w.entry
           where w.part=? and w.offset=? order by w.entry""",node.split(':')))


def senses(term,part='noun'):
    return tuple(dict.fromkeys(part+':'+offset for _,pos,offset,_,_ in reason.senses(term)
                               if pos==part))


@lru_cache(maxsize=8192)
def paths(db,start,relations=('kind','instance'),depth=24):
    """One shortest path per reachable synset. Never promote a partial search to absence."""
    queue = deque([(start,)])
    seen = {start}
    result = []
    while queue:
        path = queue.popleft()
        result.append(path)
        if len(path)>depth:
            continue
        for relation,node in neighbors(db,path[-1]):
            if relation in relations and node not in seen:
                if len(seen)>=256:
                    raise ValueError('Too many related senses.')
                seen.add(node)
                queue.append((*path,node))
    return tuple(result)


def evidence(path):
    return dict(synsets=' > '.join(path),
                sense_path=' > '.join(labels(reason.db(),node)[0] for node in path))


def classifications(nodes,targets):
    """Keep the best witness per reading of the requested class."""
    matches = {}
    for rank,node in enumerate(nodes,1):
        for path in paths(reason.db(),node):
            if path[-1] in targets:
                matches.setdefault(path[-1],(rank,path))
    return matches


def adjective_neighbors(term):
    """Synonyms and direct adjective similarity, without transitive drift."""
    if available():
        db = reason.db()
        for start in senses(term,'adj'):
            for path in paths(db,start,('similar',),1):
                for word in labels(db,path[-1]):
                    if word!=term:
                        yield word,path
