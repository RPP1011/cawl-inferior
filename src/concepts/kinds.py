"""Syntactic role evidence independent of each pair's scene counts."""
from induce import *
from collections import Counter
def learn():
    stats=defaultdict(Counter)
    for group in corpus():
        for text in group:
            seq=words(text)
            for i,t in enumerate(seq[:-1]):
                if t in FILL or len(t)<2:continue
                nxt=seq[i+1]
                active=nxt.endswith('ing') or nxt in ('is','are','was','were','who','has','wears','holds')
                if i<=3 and active:stats[t]['subject']+=1
                if i>2 and any(w in FILL or w.endswith('ing') for w in seq[i-2:i]):stats[t]['object']+=1
    links=json.loads((store/'links.json').read_text())
    rates={}
    for t,d in links.items():
        S=stats[t]['subject'];O=stats[t]['object']
        p=(S+1)/(S+O+4)
        anchor=max([d[x][1] for x in ('person','people') if x in d and d[x][2]>=7] or [0])
        rates[t]=[round(p,3),anchor,S,O]
    dump('slots',rates)
    print({k:rates.get(k) for k in 'bike bicycle cyclist bicyclist skateboard skateboarder man woman dog skier skis board'.split()})
if __name__=='__main__':learn()
