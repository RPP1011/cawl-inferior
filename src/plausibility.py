"""Rule-based continuation ranking with optional local lexical evidence.

No learned parameters. All candidates share the same question and scoring
rules. An optional local FTS index provides document co-occurrence evidence.
"""
from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from functools import lru_cache
from pathlib import Path
from statistics import mean

STOP = set("""a about above after again against all am an and any are around as at away back be because been before being below between both but by can cannot could did do does doing down during each either else even ever every everyone everything few finally for from further get gets getting got had has have having he her here hers herself him himself his how i if in into is it its itself just know like may me might mine more most much must my myself need needs never no nor not now of off often on once one only or other others our ours ourselves out over own really same she should so some someone something such than that the their theirs them themselves then there these they thing things this those through time to too two under until up us use used using very was way we well were what when where which while who whom why will with would you your yours yourself yourselves s t m re d ll ve don didn isn won can person man men woman women boy girl child people someone somebody could also make makes made making take takes taking give gives go goes going went put puts seem want wants wanted likely happen happens happened result feel feels next previously afterwards thus therefore cause effect possible answer describe characteristic character words proper properly best right tell simply probably any many several another onto throughout become becoming always allow able may least still start starts see seen shown show shows showing continue continues various try trying go able order will need need would needed following final first second time new large small lot little say says said different should through look looking really see""".split())
IRREGULAR = dict(zip('saw seen brought broke broken fell fallen fought got gave given held slept lost found drove driven won heard sent cut spent met left paid bought went gone became ate eaten drunk ran wrote written threw caught felt kept drew thought took taken'.split(),
                     'see see bring break break fall fall fight get give give hold sleep lose find drive drive win hear send cut spend meet leave pay buy go go become eat eat drink run write write throw catch feel keep draw think take take'.split()))


def words(s):
    return re.findall(r"[a-z]+|\d+(?:\.\d+)?", s.lower())


@lru_cache(maxsize=24000)
def stem(w):
    if w in IRREGULAR:
        return IRREGULAR[w]
    if len(w) < 4 or w.endswith(('ss','us','is')):
        return w
    if w.endswith(('ies', 'ied')) and len(w) >= 5:
        return w[:-3] + 'y'
    if w.endswith(('ing', 'ed')) and len(w) >= 5:
        v = w[:-3] if w.endswith('ing') and len(w)>5 else w[:-2] if w.endswith('ed') else w
        if len(v)>2 and v[-1]==v[-2] and v[-1] in 'mntprbg':
            v=v[:-1]
        if v.endswith(('ak','iv','ov','av','us','at','op','ir','is','iz','urit','ur','os','od','ut','id','it','ud','ag','im','ol','al','in')) and v+'e' in SILENT:
            return v+'e'
        return v
    if w.endswith(('ches','shes','xes','sses','oes')):
        return w[:-2]
    if w.endswith('s'):
        return w[:-1]
    return w


SILENT = set('make take bake shake break give drive live arrive move love remove save have use close lose choose motivate operate celebrate donate hate create separate cut share care confuse invite continue ride write smile file hide wake hope provide receive raise apologize criticize organize realize argue refuse advise admire encourage change manage glue prepare leave surprise appreciate exercise practice notice achieve prove decide include graduate motivate hurt'.split())


def content(s):
    return [x for x in words(s) if x not in STOP and len(x)>1 and not x.isnumeric()]


def concepts(s):
    return {stem(v) for v in content(s)}


def lexical_set(s):
    return {stem(v) for v in words(s)}


@lru_cache(maxsize=1)
def db():
    path = Path(__file__).resolve().parent / 'kb' / 'library.db'
    if not path.is_file():
        return None
    try:
        return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, check_same_thread=False)
    except sqlite3.Error:
        return None


@lru_cache(maxsize=2100)
def postings(w):
    """Bounded postings. Ignore ubiquitous terms instead of truncating their hit list."""
    con = db()
    if con is None or not w.isalpha() or not 2 <= len(w) <= 32:
        return frozenset()
    try:
        hits = con.execute('select rowid from inv where inv match ? limit 1401', ('"'+w+'"',)).fetchall()
        return frozenset(r[0] for r in hits) if len(hits) <= 1400 else frozenset()
    except sqlite3.Error:
        return frozenset()


@lru_cache(maxsize=60000)
def affinity(x, y):
    """Saturating positive association between non-identical content words."""
    if stem(x) == stem(y):
        return 0.
    a, b = postings(x), postings(y)
    if not a or not b:
        return 0.
    shared = len(a & b)
    if not shared:
        return 0.
    expected = len(a)*len(b)/440000
    # Damp a single coincidence and cap the influence of rare proper names.
    return min(2.4, max(0., math.log((shared+.75)/(expected+.75))) * math.sqrt(shared/(shared+2)))


def association(context, option):
    """Reusable text relatedness. Use overlap separately from corpus evidence."""
    q = list(dict.fromkeys(content(context)))[:18]
    o = list(dict.fromkeys(content(option)))[:14]
    if not q or not o:
        return 0.
    best = sorted((max((affinity(x,y) for x in q), default=0.) for y in o), reverse=True)
    return sum(v / math.sqrt(i+1) for i, v in enumerate(best[:5])) / (len(o)**.18)


# Affordances pair an action, state or object with compatible means and materials.
# Members on each side are alternatives, not exact phrases or question templates.
def relations(s):
    rows=[]
    for line in s.strip().splitlines():
        if line.strip():
            left,right,*bad = line.split('|')
            rows.append((lexical_set(left), lexical_set(right), lexical_set(' '.join(bad))))
    return rows


TOOLS = relations("""
cut carve chop slice peel trim shred split saw sharpen bark|sharp knife blade razor saw scissor peeler edge axe cutter shear|dull blunt soft spoon
drill hole pierce puncture|sharp point pin needle drill bit screwdriver nail|blunt
fasten secure join attach repair fix bind stick hold adhere seal patch|tape glue adhesive nail screw clamp tie knot string rubber staple clip pin tighten band|loose loosen
hammer nail pound flatten crush grind mash break crack|hammer hard heavy rock mallet force press mortar stone roll hit|soft light
remove screw bolt nut loosen tighten|wrench plier screwdriver turn twist rotate grip
protect cover save prevent store preserve|container seal plastic wrap lid safe cover close dry airtight bag box case|expose open uncovered
pour liquid drink spill carry contain transport water soup oil|cup bowl pot jar container bottle bucket glass funnel pitcher lid can|hole plate flat leak
dry drain soak absorb spill damp moisture wet wipe|towel cloth paper sponge absorb dry cotton air heat fan warm sunlight|plastic wet damp soak
wash clean dirt stain scrub grease grime remove dust|soap water detergent brush sponge cloth vinegar baking wipe clean rinse alcohol soda|dirty grease oil
odor smell fresh deodorize|soda vinegar air lemon clean wash fresh baking
paint coat spread apply|brush roller spray thin even sponge
heat hot warm cook melt soften boil bake steam fry roast|heat hot oven stove fire pan microwave pot warm temperature burner|cold cool refrigerator ice
cool chill freeze frozen ice preserve fresh cold|cold ice water cool freezer refrigerator shade|heat hot warm sun oven
dissolve dilute mix solution stir liquid|water stir warm hot liquid shake spoon mix|dry solid
electric power plug battery charge light|switch wire outlet charger cable battery plug contact
disconnect disable unplug turn stop block prevent|off disconnect remove unplug close disable block|enable
see read magnify microscopic small tiny|light lens glass magnify microscope magnifying focus
lift raise reach high climb top|ladder step stool rope jack pull up tall|lower down
slide friction lubricate smooth stuck|oil grease lubricant soap wax smooth|rough sticky
grip slip traction|rubber dry rough sand friction tread|smooth slippery wet
measure length distance size mark straight|ruler tape measure pencil level edge
sew stitch fabric cloth thread|needle thread machine seam scissors
grow plant seed soil garden flower moist|soil water sun light dirt pot garden fertilizer seed|salt soda
start fire ignite burn flame light|match lighter dry paper wood fuel spark heat|wet water
extinguish putout smother flame|water sand cover extinguisher
sweet sweeten|sugar honey fruit syrup|salt sour
salt salty|sodium salt|sugar
food cake batter dough bread recipe ingredient chocolate bake|flour sugar milk egg butter water salt bowl mix oil oven baking
open bottle lid cap jar|turn twist grip opener pull counterclockwise rubber|tighten clockwise
filter sift drain separate strain|strainer sieve filter colander hole mesh pour
float buoyant swim|air light empty foam plastic buoyant|metal stone heavy
sink submerge weigh heavy|stone rock metal dense heavy weight|float air light
faster quick speed accelerate rapidly efficient|fast more increase higher quickly thin|slow slower less decrease
hide private secret password protect|lock closed hide private secure encrypted safe password|public open everyone share
write draw sketch erase mark|paper pencil pen marker ink eraser chalk
hair shave brush comb|comb razor shampoo brush conditioner scissors
teeth tooth mouth|brush floss toothpaste rinse dentist
move heavy furniture carry|wheel cart lift slide push roll help
bike bicycle tire wheel|pedal air pump chain tire spoke handle brake wheel
phone computer screen camera file save|button key press screen click open select tap save menu file computer device
tie knot rope string lace|loop pull wrap end knot tie
fold paper card envelope|crease edge half corner flat
separate apart remove detach|pull cut off open peel lift twist|attach together
empty drain remove drain|out pour bottom down discard|fill
fill add insert|inside into in top pour|empty discard
""")

# Directed event links: antecedent -> likely outcome, need or reaction.
EVENTS = relations("""
rain storm shower cloud|wet umbrella water flood shelter cancel slippery puddle
sun sunny daylight bright summer|warm hot light shadow shade sunglasses sweat shine
cold winter snow ice freeze|coat jacket blanket warm heat shiver slippery frozen
hot warm heat summer sweat|cool fan drink water air shade thirsty melt
wind breeze blow|fly move fall scatter flutter close
dark night sunset evening late|light sleep bed tired close lamp
morning wake alarm|breakfast early rise shower work
wet water ice slippery trip stumble bump|fall slip hurt accident drop
fall crash hit accident cut break injury hurt|pain injury cry bleed bruise damage hospital doctor repair
blood pain injury wound sick illness fever ill headache cough|doctor hospital nurse treatment medicine rest bed bandage
tired exhausted late work sleepy|sleep rest nap bed relax
hungry hunger meal dinner breakfast lunch|eat food cook order restaurant kitchen
thirsty dry spicy salty|water drink juice
eat dinner lunch meal delicious food|full satisfied wash dishes enjoy bill pay
empty runout lost need lack|find search buy replace borrow ask
fire burn smoke flame|hot water alarm damage escape firefighter extinguish
break broken damage fail stop|repair fix replace call help buy
mess dirty dust stain spill litter muddy clutter|clean wash wipe organize mop sweep remove trash
clean wash scrub wipe|dry clean remove gone clear
dark off blackout outage|light candle flashlight
noise loud sound hear ring|wake listen answer disturb complain cover
car trip travel drive traffic road|park arrive stop gas fuel late destination
speed law steal crime thief attack illegal|arrest police caught trouble punishment jail ticket
late miss delay slow|hurry run wait apologize upset
phone ring call message letter email invitation|answer reply read respond accept return
question ask request problem confused curious|answer explain learn help information find
study practice train prepare school homework course learn|test pass grade succeed improve skill exam ready
work job employment hire business|money salary pay earn promotion
save money rich earn receive pay|buy purchase spend afford bank
buy purchase shop order restaurant|pay money bill eat receive deliver
game play sport race compete match|win score lose finish cheer celebrate
win success prize award achievement graduate promotion pass|proud happy celebrate congratulations excited accomplished
fail lose lost defeat mistake forget unable miss wrong|sad disappointed upset frustrated angry regret sorry embarrassed
danger threat fear scary scared afraid sudden shock|scream nervous run hide escape protect
insult rude lie cheat betray yell fight argue blame accuse steal angry hit|angry hurt upset mad sad fight apologize leave
sad upset cry lonely grief hurt scared worry|comfort hug help sorry calm support
apologize sorry regret mistake|forgive accept understand reconcile
help kind gift support share favor rescue save care generous|thank grateful appreciate relieved happy friend glad
love friend visit date invite together family party birthday|happy enjoy fun smile celebrate gift talk hug
joke funny comedy humor|laugh smile happy
work finish complete end leave done|home rest return relax clean
open door arrive enter come|inside walk greet welcome
want desire decide plan hope|try start ask prepare work
lose forget missing find notice|look search check ask remember
interest curious attention|look listen read learn watch
bored free weekend|play watch read fun
sleep dream nap|wake rest rested
""")

POS = lexical_set("""good nice polite thank grateful happy joy enjoy pleasure pleased generous kind helpful caring love like favorite smile proud pass won success win gain gift compliment positive grateful thankful appreciate delighted relieved excited glad fun laugh great friend friendly delicious celebrate achievement promotion patient supportive respectful protect honest loyal smart clever thoughtful intelligent responsible careful organized motivated hardworking comfortable safe sweet warm helpful considerate sweet agree accept ready confident healthy strong better calm pay reward hope help invite beautiful best impressive satisfy satisfy glad amazing wonderful eager compassion compassionate accomplished interested confident caring support comfort""")
NEG = lexical_set("""bad rude negative ill sick angry upset frustrated sad unhappy disappoint disappointed scared anxious angry hurt mad guilty depressed sorry fail lose lost mistake broke break accident pain disgust annoyed nervous worry worried lonely embarrassing embarrassed horrible terrible tired exhausted afraid fear danger insult jealous ashamed cry fight scream yell hate dislike lie steal cheat unfair blame damage angry mean selfish careless lazy wrong trouble difficult bored boring poor suffer regret fear violent betrayed betray reject criticize refuse uncomfortable dead die death confused irritated suspicious mess dirty angry ignore surprised worse worst late unable anxious concerned stressful stressed upset cruel panic complain scared risky irresponsible dishonest impatient disrespectful hostile dangerous unkind abusive""")
FEEL = lexical_set("""feel angry sad mad happy satisfied relieved embarrassed excited glad helpless tired disappointed pleased afraid scared awful grateful anxious terrible annoyed guilty frustrated offended confused nervous proud ashamed hungry full thankful shocked worried enjoy overwhelmed stressed betrayed touched hurt appreciative emotional curious awkward surprise worried loved cared appreciated motivated important confident content safe comfortable interested excited good bad better sore lonely disappointed exhausted surprised devastated calm hopeful depressed disappointed relaxed upset great delighted lucky indebted loved loved welcome unwanted valued rejected irritated scared uncertain jealous afraid hopeful accepted miserable worried confident uncomfortable remorseful alarmed anxious bored impatient""")
TRAIT = lexical_set("""kind nice person people friend generous thoughtful helpful responsible caring loving compassionate intelligent smart hardworking polite rude good bad mean selfish honest loyal friendly careless considerate rude lazy funny careful patient organized diligent respectful talented considerate brave social athletic creative supportive dedicated selfless giving adventurous trustworthy curious outgoing affectionate loving sensitive welcoming ambitious appreciative prepared proud responsible willing proactive motivated anxious considerate compassionate intelligent independent enthusiastic forgetful unreliable irresponsible immature cautious dishonest resourceful""")
ACT = lexical_set("""get make take give go find look bring buy have want ask call tell see leave try do keep thank talk say start finish help put work use open play pay send come read eat sleep offer learn study prepare practice meet apologize move walk return rest buy enjoy stop know wait clean drive fix check invite spend watch think feel listen understand decide forgive hope attend show remember search plan visit receive sit choose share write speak smile hug celebrate continue cook pass pick collect set run wash head show gather reach stay provide arrange""")
POSITIVE_GOAL = lexical_set("""get find improve know feel help have want see show make give buy learn good happy better nice well fun enjoy need love keep win support ready create save happy safe understand please impress earn receive attention comfort friend prepare get avoid prevent""")


def polarity(text):
    tokens=words(text.replace("n't"," not"))
    value=0
    for i,x in enumerate(tokens):
        w=stem(x)
        s=(w in POS)-(w in NEG)
        if any(a in ('never','no','not','without','hardly','stop','prevent','avoid') for a in tokens[max(0,i-3):i]):
            s = -s
        value += s
    return max(-1,min(1,value))


def directed(left,right,table):
    value = 0.
    for ant,cons,opposite in table:
        if ant & left:
            value += bool(cons & right) - bool(opposite & right)
    return max(-2.,min(2.,value))


def normalized_overlap(a,b):
    return len(a & b) / max(1,len(b))**.55


def anomalies(s):
    w=words(s)
    if not w:
        return 2.
    duplicates = sum(x==y for x,y in zip(w,w[1:]) if x not in ('had','that','very','bye','so'))
    pairs = list(zip(w,w[1:]))
    repetition = len(pairs)-len(set(pairs))
    malformed = len(re.findall(r'\b(?:a a|an a|the an|an the|the a|to to|his a|your the|their the|some a|is are|are is|is was|be is|will be to|on and|some the)\b',s,re.I))
    return min(4,duplicates*1.3+max(0,repetition-1)*.4+malformed*1.1)


def coherence(question, options):
    """Context links plus coherence of the words that distinguish the alternatives."""
    q = list(dict.fromkeys(content(question)))[:16]
    opts = [list(dict.fromkeys(content(o)))[:28] for o in options]
    overlap=set.intersection(*(set(opt) for opt in opts))
    anchors=list(dict.fromkeys(q+sorted(overlap)))[:24]
    scores=[]
    for op in opts:
        unique=[w for w in op if w not in overlap]
        context=[]
        inside=[]
        for x in unique[:12]:
            links=sorted((affinity(x,y) for y in anchors),reverse=True)
            if links:
                context.append(links[0] + (.25*links[1] if len(links)>1 else 0))
            if len(unique)>1:
                inside.append(max((affinity(x,y) for y in unique[:12] if y!=x),default=0.))
        topical=sum(sorted(context,reverse=True)[:5]) / max(1,min(5,len(unique)))**.52
        local=sum(inside)/max(1,len(inside))
        scores.append((topical,local))
    return scores


def physical(q, opts):
    pairs = coherence(q,opts)
    qset=lexical_set(q)
    qs=concepts(q)
    goal_context = set.intersection(*(lexical_set(o) for o in opts))
    question=words(q)
    scores=[]
    for option,(topical,local) in zip(opts,pairs):
        tokens=words(option)
        unique=lexical_set(option)-goal_context
        match=directed(qset,unique,TOOLS)
        local_match=directed(goal_context-qset,unique,TOOLS)
        new=concepts(option)-goal_context
        repeat=normalized_overlap(qs,new)
        specificity=min(1.,len(new)/4)
        # Cap length and assess only new, non-shared steps.
        penalty=anomalies(option)
        if re.search(r"\b(?:nothing|ignore|don['’]t|do not|never|instead of)\b",option,re.I) and not re.search(r"\b(?:avoid|prevent|stop|not|without|don['’]t)\b",q,re.I):
            penalty+=.45
        if question and tokens and question[-1] in ('to','can','should','would','must','could','you') and tokens[0] in ('the','a','is','are','was','in'):
            penalty+=.25
        if 'water' in unique and qset & {'use','wash','clean','mix','pour','drink','add','water','cook','boil'}:
            match+=.3
        if re.search(r'\b(?:without|avoid|prevent)\b',q,re.I):
            forbidden=q.lower().split('without ')[-1] if 'without ' in q.lower() else ''
            if forbidden and concepts(forbidden)&new:
                penalty+=.45
        scores.append(1.05*topical+.38*local+.60*repeat+.88*match+.28*local_match+.13*specificity-penalty)
    return [v+w for v,w in zip(scores,procedure_clues(q,opts))]


def causal(q,opts):
    cause=bool(re.search(r'\bbecause\s*$|\bthe cause\??$',q,re.I))
    premise=re.sub(r'(?i)\s*(?:because|therefore|what was the (?:cause|effect)\??)\s*$','',q)
    ps, pc, pp = lexical_set(premise), concepts(premise), polarity(premise)
    common=set.intersection(*(lexical_set(o) for o in opts))
    physical_sense=bool(ps & lexical_set('cut use cook make wash heat cool break build repair clean fix protect move open need want dry wet stain close remove reach'))
    scores=[]
    for o,(topical,local) in zip(opts,coherence(premise,opts)):
        os=lexical_set(o)-common
        left,right=(os,ps) if cause else (ps,os)
        chain=directed(left,right,EVENTS) + .78 * directed(left,right,SCRIPTS)
        reverse=directed(right,left,EVENTS)
        if physical_sense:
            chain+=.42*directed(ps,os,TOOLS)
        emotional=pp*polarity(o)
        overlap=normalized_overlap(pc,concepts(o)-common)
        # A literal restatement gives little causal information.
        if concepts(o) and concepts(o)<=pc:
            overlap=-.5
        if cause and re.match(r'\s*(?:i|we)\b',premise,re.I) and re.match(r'\s*(?:i|we)\b',o,re.I):
            topical+=.1
        if 'want' in ps and os & lexical_set('want decide plan hope wish'):
            chain-=.25
        if not cause and re.search(r'\b(?:then|so|finally|afterward|as a result)\b', o,re.I):
            chain+=.3
        if not cause and re.search(r'\b(?:had|previously|earlier|before)\b', o,re.I):
            chain-=.16
        gloss=wordnet_overlap(pc,os)
        scores.append(1.1*chain-.12*reverse+.78*topical+.04*local+.16*overlap+.45*emotional-.65*anomalies(o)+.48*gloss)
    return scores


def social(q,opts):
    if '\n' in q:
        premise,query=q.rsplit('\n',1)
    else:
        parts=re.split(r'(?<=[.!?])\s+(?=(?:what|how|why|which)\b)',q,flags=re.I)
        premise, query=' '.join(parts[:-1]),parts[-1]
    wh=query.lower()
    mood=bool(re.search(r'\b(?:feel|feeling|reaction|react)\b',wh))
    character=bool(re.search(r'\b(?:describe|character|kind of person|type of person|trait)\b',wh))
    why=bool(re.search(r'\b(?:why|motive|motivation|reason)\b',wh))
    prior=bool(re.search(r'\b(?:before|prior|first|previously)\b',wh))
    intent=bool(re.search(r'\b(?:want|plan|need|do|next|why)\b',wh)) and not mood and not character
    prev=lexical_set(premise)
    prev_c=concepts(premise)
    polarity_context=polarity(premise)
    valence = polarity_context if polarity_context else (.55 if character or why else .15)
    if why or prior:
        valence=.7
    if re.search(r'\b(?:others|everyone else|the other)\b',wh) and prev & lexical_set('win beat defeat lose'):
        valence=-valence
    common=set.intersection(*(lexical_set(o) for o in opts))
    content_opts=[concepts(o) for o in opts]
    scores=[]
    for i,o in enumerate(opts):
        ws=words(o)
        raw=lexical_set(o)
        tokens=raw-common
        os=content_opts[i]-common
        first=next((stem(w) for w in ws if w not in ('to','then','would','could','should','really','is','very','quite','so','that','will','they','he','she','a','an','the')), '')
        verb=first in ACT
        feeling=bool(tokens & FEEL)
        trait=bool(tokens & TRAIT)
        stance=polarity(o)
        score=.22*wordnet_overlap(prev_c,os) - .45*anomalies(o)
        if mood:
            score+=1.15*feeling-.5*verb-.36*trait*(not feeling)+.92*stance*valence
            if re.search(r"\b(?:like|as if)\b",o,re.I):
                score+=.16
        elif character:
            score+=1.12*trait-.45*verb-.36*feeling*(not trait)+.75*valence*stance
            if re.search(r'\b(?:person|someone|friend|parent|mother|father|neighbor|neighbour)\b',o,re.I):
                score+=.48
        elif intent:
            score+=.65*verb-.25*(feeling and not verb)-.22*(trait and not verb)+.32*stance*valence
            if why:
                score+=.47*bool(tokens & POSITIVE_GOAL)
                if 'want' in tokens or 'to' in ws[:2]:
                    score+=.23
            if prior:
                score+=.42*bool(tokens & lexical_set('have buy get gather obtain prepare plan know decide find learn arrange first before'))
            if (prior or why) and re.search(r'\b(?:after|afterwards|next|later)\b',o,re.I):
                score-=.5
        else:
            score+=.48*valence*stance
        chain=directed(tokens,prev,EVENTS) if prior else directed(prev,tokens,EVENTS)
        score+=.63*chain
        if re.search(r'\b(?:never|not|no|nothing|avoid|refuse|ignore)\b',o,re.I) and polarity_context>=0:
            score-=.36
        if os:
            overlap=normalized_overlap(prev_c,os)
            score+=(.50 if prior or intent else .15)*overlap
        # When two choices are paraphrases they carry less discriminative evidence.
        if content_opts[i]:
            sibling=max([len(content_opts[i] & other)/max(1,len(content_opts[i] | other)) for j,other in enumerate(content_opts) if i!=j]+[0])
            score-=.65*sibling
        if len(ws)>1 and (ws[-1]=='before' or ws[-1]=='after'):
            score-=.3
        scores.append(score)
    return scores


def narrative(q,opts):
    topic,sep,body=q.partition(':')
    if not sep or len(topic)>95:
        body,topic=q,''
    manual=bool(re.search(r'\b(?:how to|you|your|should|you.ll|can be|avoid)\b',body,re.I))
    title=re.split(r'[.!?]',body,maxsplit=1)[0] if manual else topic
    intro=concepts(title)
    allctx=concepts(body)
    recent=concepts(' '.join(words(body)[-22:]))
    common=set.intersection(*(concepts(o) for o in opts))
    qwords=words(body)
    pronoun=qwords[-1] if qwords else ''
    scores=[]
    for o in opts:
        tokens=words(o)
        n=len(tokens)
        new=concepts(o)-common
        keep=normalized_overlap(allctx,new)
        focus=normalized_overlap(intro,new)
        nearby=normalized_overlap(recent,new)
        style=0.
        if not tokens:
            scores.append(-5.)
            continue
        if pronoun in ('he','she','it','man','woman','boy','girl','person') and tokens[0] in ('are','have','were','the','there','he','she','they'):
            style-=1.1
        if pronoun in ('they','men','women','people','girls','boys','we') and tokens[0] in ('is','was','has','a','an','the'):
            style-=1.1
        if pronoun in ('the','a','an') and tokens[0] in ('are','have','is','was','the','an','a','and','but','of'):
            style-=1.
        if not manual and (set(tokens)&{'you','your','my','our','yourself'} and not set(qwords)&{'you','your','my','our','yourself'}):
            style-=.8
        if manual:
            if set(tokens)&{'you','your','yourself','can','should','may'}:
                style+=.34
            if re.search(r'\b(?:for example|such as|especially|if you|make sure|for instance|will help|instead|you can|you may)\b',o,re.I):
                style+=.37
            if re.search(r'\b(?:as well as|etc|or something|some kind of|or so)\b',o,re.I):
                style-=.24
            if re.search(r'\b(?:i|he|she|my|him|her|they)\b',o,re.I) and not re.search(r'\b(?:i|he|she|my|him|her|they|person|people|someone)\b',body,re.I):
                style-=.18
        else:
            if re.search(r'\b(?:then|continues?|again|camera|shown|while|begins?|seen|still|back|next|finally)\b',o,re.I):
                style+=.26
            if re.search(r"\b(?:because|which|would|could|might|should|really|actually|probably|going to|couldn.t|isn.t|must)\b",o,re.I):
                style-=.31
        # Penalize unlikely fragments, implausibly long run-ons, and verbatim copying.
        if n<4:
            style-=.75
        if n>58 and len(re.findall(r'[.!?]',o))<=1:
            style-=.65
        if len(new)>=4 and new<=allctx:
            style-=.47
        if tokens and tokens[-1] in ('is','of','a','an','the','that','and','with','by','to','at','some','this','his','her','for','in','on'):
            style-=.4
        mismatched=sum(o.count(x)!=o.count(y) for x,y in [('(',')'),('[',']')])+o.count('"')%2
        style-=.28*mismatched
        style-=anomalies(o)
        # New material should elaborate the topic rather than simply repeat it.
        if manual:
            scores.append(.36*keep+.42*focus+.11*nearby+.67*style+manual_quality(o)+.18*wordnet_overlap(intro,new))
        else:
            scores.append(.78*keep+.72*focus+.21*nearby+style+.31*wordnet_overlap(intro,new))
    return scores


def _route(question: str, options: list[str]) -> list[float] | None:
    """Return higher-is-better scores for recognizable natural-language continuations."""
    q=question.strip()
    if not 2<=len(options)<=6 or '_' in q or not re.search('[A-Za-z]',q):
        return None
    if any(not x.strip() or len(x)>2200 for x in options) or len(q)>5000:
        return None
    if {x.casefold().strip('.') for x in options}<={'true','false','yes','no'}:
        return None
    if re.search(r'\b(?:because|therefore)\s*$|\bthe (?:cause|effect)\??$',q,re.I):
        return causal(q,options)
    if len(options)==3 and "\n" in q and "?" in q and re.match(r"(?:How|What|Why|Which)\b",q.rsplit("\n",1)[1],re.I):
        return social(q,options)
    if (re.search(r'(?:\n|[.!?]\s+)(?:how|why|what|which)\b.*\?',q,re.I)) and re.search(r'\b(?:feel|would|will|do next|need to|character|likely|before this|afterward|why did|describe|as a result)\b',q.split('\n')[-1],re.I):
        return social(q,options)
    if len(words(q))>=4 and (':' in q or not q.endswith('?')) and mean(len(words(x)) for x in options)>=5 and len(options)>=3 and '\n' not in q:
        return narrative(q,options)
    if len(options)==2 and '\n' not in q and mean(len(words(x)) for x in options)>=1:
        return physical(q,options)
    return None


@lru_cache(maxsize=12000)
def definitions(term):
    """Headwords in definitions, without using externally trained encoders."""
    conn=db()
    if conn is None or len(term)>48 or not term.isalpha():
        return frozenset()
    try:
        entries=conn.execute("select body from docs where title = ? and src='WordNet' limit 8",(term,))
        return frozenset(stem(token) for row in entries for token in content(row[0]))
    except sqlite3.Error:
        return frozenset()


def wordnet_overlap(left, right):
    """Symmetric one-hop gloss evidence between two sets of content stems."""
    a, b = sorted(left-right)[:16], sorted(right-left)[:14]
    if not a or not b:
        return 0.
    total=0.
    for x in a:
        first=definitions(x)
        total += min(2,len(first.intersection(b))) * 6/math.sqrt(36+len(first))
    for x in b:
        second=definitions(x)
        total += min(2,len(second.intersection(a))) * 6/math.sqrt(36+len(second))
    return total/(1+.05*len(a)+.1*len(b))


SCRIPTS=relations("""
travel trip vacation arrive luggage overseas flight airport|pack ticket passport book plane hotel drive destination arrive fly
catch plane train bus school appointment meeting|early leave hurry arrive ready
short money hungry poor expensive afford|cheap save work pay borrow cost
bill debt due tax charge expense receive purchase|pay money check account bank cash bill
pay check money cash credit card|receive buy purchase order afford
breakdown flat engine damage car accident collision injury crash|mechanic repair stop call tow replace fix hospital
speeding speed illegal violation law crime steal thief theft robbery murder arrest caught|fine ticket police jail court punishment officer prison tow
road crosswalk stop green pedestrian traffic red|cross wait walk brake stop slow
block obstacle heavy crowd traffic queue jam construction|wait slow delay late stop
fall asleep tired drunk careless slippery wet trip|crash break accident drop damage injury hurt
shout argue protest complain cry yell scream insult lie tease|upset angry fight mad hurt trouble leave
emergency fire smoke accident injured theft stolen robbery burglar|call911 phone help police hospital ambulance escape
invitation invite friends birthday wedding together celebrate|party guest cake wedding attend visit gift gather
goodbye end finish complete home stop leave night|rest clean return hang close depart sleep relax
gift give rescue comfort thank donation compliment favor offer|smile happy thank grateful appreciate pleased
refuse reject disagree angry deny disappoint threaten|upset leave cry sad anger angry
friend talk meet like interested attractive|invite date conversation together visit ask smile
misunderstand regret embarrassed hurt mistake offend guilty|sorry apologize explain forgive
work hard smart study learn train practice research discovery talented|success win test promotion prize recognition improve grade raise award achievement
competition race sport score game finish|win lose reward medal trophy celebrate
climb exercise walk run work heavy physical|tired sweat rest hungry thirsty sore
party drink alcohol drunk night late|headache hangover tired sleep sick
sick injure fever pain disease allergy stomach cough sneeze cold|doctor treatment hospital veterinarian medicine nurse rest tissue
diet exercise workout healthy training|fit weight lose strength improve
grocery recipe cook prepare bake kitchen ingredients food|meal dinner eat oven table buy serve ready
open door knock ring visit arrive bell|answer greet enter inside welcome
broken cracked faulty empty flat repair|replace fix refill buy maintenance
key door lock missing forget locked|find search enter open outside unlock
snow winter ice freezing cold|slip coat fireplace warm sweater glove jacket shiver heater
hot sun weather summer temperature heat fire|burn sweat shade pool water fan thirsty cool air
rain storm dark clouds flood hurricane wind|umbrellas umbrella wet lightning thunder damage power shelter
boss teacher parent rule authority caught late cheat naughty misbehave|discipline punish angry reprimand trouble ground detention
baby child dog hungry scared hurt sick|cry feed mother father help veterinarian comfort bark
happy excited pleased delight laugh mood fun joke comedy smile|laugh smile cheer clap dance sing celebrate
unhappy worry grief funeral death sad miss loss divorce hurt pain|cry tears comfort hug upset sad lonely
old age years elderly|retire sick weak grow
fall drop glass fragile smash crash floor|shatter break spill clean broken
clumsy spill dirty messy mud stain dirt dust|wash wipe clean scrub sweep bath
wind blow storm strong|blow away open close fall tree damage loose
important hurry emergency rush late|run quick fast speed
win accomplish succeed pass promotion accept award proud|celebrate smile congratulate happy cheer proud
review read see find watch notice hear realize|learn understand know notice discover
delivery order mail buy send letter package|receive arrive door open pay
speak whisper talk story question phone|listen answer respond hear conversation
hurt burn injury wound cut fall|treat bandage bleed pain heal medicine cry
""")

MATERIALS=relations("""
chop cut peel meat vegetable onion food fruit trim cutout|knife blade scissor sharp edge cutting peel slicer|dull fork spoon butter
water clean rinse wash dilute wet damp moist bath soak dissolve extinguish|water soap hose sink wash rinse warm|beer soda alcohol vodka oil juice
fire flame burn burning cook grill stove pan oven|water damp cool cover soak|oil alcohol dry
dry dryer laundry wet clothes|towel hang air heat fan sunshine warm dry|wet wash water damp
cold frozen melt chill ice frozen|freezer refrigerator cold ice low chill freeze|hot stove fire heat warm
keep preserve fresh store food seal|airtight refrigerator lid wrap seal plastic container cold jar|sun open hot expose
stick hold secure attach paper picture mount fix card repair bind join|tape glue adhesive staple string nail screw clip pin|water wet oil
fit enter insert through opening inside|small narrow thin fold|large wide big
write mark label note paper erase|pen ink pencil chalk marker eraser rubber|crayon
move turn lift carry reach support heavy transport|wheel handle cart rope arm hand grip|light weak
grow seed garden plant moist soil flower|water sun dirt fertilizer hole pot|alcohol soda salt sand
cover shade cool protect outside sun heat|shade cloth hat umbrella dark cool white|black hot metal
visible light dark see read night|lamp light sun bright bulb switch flashlight white|black dark
soft hard rough shape smooth sand paint surface|sandpaper file flat smooth fine brush
clog drain sink stuck remove fix open|plunger water vinegar hot soda brush oil|plug
tight close lock secure|twist press seal knot clockwise lock|loosen release
open loosen remove unlock|pull lift twist counterclockwise turn|tighten lock
fast quick time speed|increase fast high more less quick|slow wait
electric wire cord battery power connection computer|plug connect switch electric outlet charger cable|water wet
food ingredients cake dough bake|flour salt sugar butter milk egg water oven baking oil mix|soap plastic
wash dishes dishwasher stain remove grease|soap water detergent hot vinegar brush sponge|oil dirt sugar
drink eat food spill liquid bottle cup container store|bowl lid cup water container bottle spoon|paper plate hole
card box build make shape paper craft cutout|cardboard thick sturdy paper cardstock wood glue|tissue wet
metal heat hot flame boil cooking|metal pan pot steel glass water|plastic paper cardboard
screw fasten mount|drill driver screwdriver hammer nail wrench
bicycle wheel tire car|pump air pressure rubber wrench
sew tear fix cloth fabric hole|needle thread sew patch glue scissors
""")

# Frequency-neutral substitution check. In everyday instructions the altered
# word often changes an affordance or turns the surrounding phrase incoherent.
def procedure_clues(question, options):
    qset=lexical_set(question)
    qc=concepts(question)
    words_by=[content(o) for o in options]
    common=Counter(words_by[0])
    for li in words_by[1:]:
        common &= Counter(li)
    options_unique = [list((Counter(ws)-common).elements()) for ws in words_by]
    scores=[]
    for opt,ws,extra in zip(options,words_by,options_unique):
        distinctive=lexical_set(' '.join(extra))
        changed_context=[]
        for i,w in enumerate(ws[:50]):
            if w in extra:
                changed_context.extend(ws[max(0,i-3):i])
                changed_context.extend(ws[i+1:i+4])
        local=lexical_set(' '.join(changed_context))
        gross=directed(qset,distinctive,MATERIALS)
        within=directed(local-distinctive,distinctive,MATERIALS)
        gloss=wordnet_overlap(qc | (local-distinctive),distinctive)
        common_object = lexical_set('water salt sugar plastic wood paper tape rubber bowl knife cloth hot glass metal oil air string scissors soap cut cover glue wet dry clean use wash mix put add warm container bottle hand spoon brush white turn remove light') & distinctive
        # Downweight an abrupt off-topic substitute when the rest is identical.
        local_bonus = .24 if common_object and len(extra)<4 else 0.
        if re.search(r'\b(?:never|impossible|cannot|nothing|ignore|not at all|anywhere|throw away)\b',opt,re.I):
            local_bonus-=.25
        if re.search(r'\b(?:burning|fire|flame)\b',question,re.I) and re.search(r'\b(?:avoid|stop|prevent|keep|put out)\b',question,re.I):
            local_bonus+=1.35*bool(distinctive & lexical_set('water wet soak cover cold cool'))-1.15*bool(distinctive & lexical_set('fuel gas alcohol dry heat'))
        if 'save' in qset and 'time' in qset and 'wait' in distinctive:
            local_bonus-=.4
        scores.append(.46*gross+.24*within+.50*gloss+local_bonus)
    return scores


def manual_quality(s):
    """Prefer concrete explanations over circular, malformed or hedge-heavy text."""
    text=s.lower()
    ws=words(text)
    if not ws:
        return -3.
    value=0.
    if re.search(r'\b(?:this|these|that|those|it|they|its|their|such|also|however|for example|some|when|if)\b',text):
        value+=.23
    if re.search(r'\b(?:including|for example|for instance|especially|although|because|such as|in addition|instead of|if you|keep in mind|depending on|be sure|make sure|you may|you can|you will|you should|try to)\b',text):
        value+=.37
    if re.search(r'\b(?:properly|carefully|important|necessary|available|recommended|usually|often|typically|may|also|helpful|easy|easier|simply|specific|generally|common|purpose|different|particular)\b',text):
        value+=.16
    if re.search(r'\d|\$|%',text):
        value+=.33
    if re.search(r'\b(?:if you want to|anything|something|whatever|actually|really|kind of|some sort of|in order to|a lot of|some kind|some of the|a bit of|in terms of|going to|and so on|obviously|basically|just like|just make|seem to|as much as possible)\b',text):
        value-=.37
    if re.search(r'\b(?:never|always|every single|totally|completely|definitely|only way|everyone|nobody|everything|no one|all of the|extremely|literally)\b',text):
        value-=.17
    if re.search(r'\b(?:i am|i will|i can|my|i have|you know|he is|she is|they say|we are|this article)\b',text):
        value-=.42
    if re.search(r'\.{2,}|[;,]\s*\.|\.\s*,|[^.!?]\s+["\']\s+[,!?]',s):
        value-=.65
    if text.count(' and ')>=4 or text.count(' or ')>=4:
        value-=.26
    if re.search(r'[,?]\s*[a-z]+[.,;]\s*(?:the\s+)?(?:a|an|the)$',text):
        value-=.6
    sentences=[ss.strip() for ss in re.split(r'[!?]|\.(?:\s+|$)',text) if ss.strip()]
    if len(sentences)>1 and all(len(words(sentence))>=5 for sentence in sentences):
        value+=.18
    if any(len(words(sentence))>38 for sentence in sentences):
        value-=.29
    if len(ws)<8:
        value-=.23
    if len(ws)>12 and len(set(ws))/len(ws)<.66:
        value-=.5
    if len(ws)>14:
        c=content(text)
        if c:
            value+=min(.35,max(-.3,(mean(len(w) for w in c)-5.3)*.2))
    if len(set(words(s)) & {'with','and','but','if','to','then','because','or'})>=4:
        value+=.08
    return value


def gloss_bridge(question, option):
    """Shared concepts in dictionary definitions, for otherwise tied choices."""
    x, y = concepts(question), concepts(option)
    q = sorted(x-y)[:15]
    o = sorted(y-x)[:10]
    if not q or not o:
        return 0.
    weights=[]
    for w in o:
        target=definitions(w)
        if not target:
            continue
        weights.append(max((len(target & definitions(t)) / math.sqrt((len(target)+4)*(len(definitions(t))+4)) for t in q),default=0.))
    return sum(sorted(weights, reverse=True)[:3])


def rank(question: str, options: list[str]) -> list[float] | None:
    """Return scores in input order. Only meaningful for natural continuations."""
    scores=_route(question,options)
    if scores is None:
        return None
    top=max(scores)
    if scores.count(top)>1:
        # Preserve a real tie when neither candidate has lexical support.
        for i,opt in enumerate(options):
            if scores[i]==top:
                scores[i]+=min(.01,.01*gloss_bridge(question,opt))
    return scores
