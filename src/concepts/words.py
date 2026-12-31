from __future__ import annotations
import re,math
from pathlib import Path
from functools import lru_cache
D=Path(__file__).resolve().parent
STOP=set("""s t m i you we he she they me my your our his her its them us their mine ours yours himself herself him itself themselves everyone where when how which whose why who whom what does did do doing done the a an is are were was be been being am here there it this that these those no none nobody not nothing never non neither nor too very so than yes only also while although some another others other most such more many few aside of to for on as one and or if thus in at by had always have with from has may up down could still even can whereas both much all any after during over into out under before now about onto through between for around off next near on behind beside across front side will just would fact see shown seen known called used using person someone somebody people person thing things something quite usually its his another two three four five several little small big large white black red blue green yellow old young pair certain top lot last""".split())
FILL=set('a an the in to of for at from is are as with by on has be was been were and or his her their that this its there it he she they some'.split())
@lru_cache(150000)
def stem(t):
    if len(t)<4:return t
    if t.endswith('ies') and len(t)>4:return t[:-3]+'y'
    if t.endswith(('sses','ches','shes','xes','zes')):return t[:-2]
    if t.endswith('s') and not t.endswith(('us','ss','is','ous','ics','as')):return t[:-1]
    if len(t)>5 and t.endswith(('ing','ed')):
        v=t[:-3] if t.endswith('ing') else t[:-2]
        if len(v)>2 and v[-1]==v[-2] and v[-1] not in 'sl':return v[:-1]
        return v
    return t
def words(s):return re.findall("[a-z]+|[0-9]+",s.lower().replace('’',"'"))
def content(s):return [t for t in words(s) if t not in STOP and len(t)>1]
def same(a,b):
    if a==b or stem(a)==stem(b):return True
    a=stem(a);b=stem(b)
    return min(len(a),len(b))>=3 and (a+'e'==b or b+'e'==a)
