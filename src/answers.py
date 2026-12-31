"""Offline reference lookup, short plans and formatting under explicit output constraints."""
import re,math,itertools,json
from reason import words,bag,db,lookup
from logic import NUM
def has(p,s):return re.search(p,s,re.I)
def cn(t):return has('[一-鿿]',t)
# Editable suggestions, each describes an action or a distinction.
CARDS=[
('video game genres|types of video games','A puzzle game gives you a problem to untangle at your own pace. Try a platformer for timing and movement, a strategy game for planning, or a role-playing game for a story you can influence. A co-op game is a good place to start with a friend.'),
('musical instruments?|instrument to learn','A kalimba is a small wooden soundboard with a row of flexible metal keys. Hold it in both hands and pluck the keys with your thumbs. A longer key vibrates more slowly and sounds a lower note.'),
('recommend.*books?|non.?fiction books?|books? to read','For an absorbing true story, try Endurance by Alfred Lansing, about the crew stranded in Antarctic ice. For science told through everyday things, try The Disappearing Spoon by Sam Kean. For fiction, A Wizard of Earthsea by Ursula K. Le Guin is short and beautifully paced.'),
('museums?.*paris|paris.*museums?', 'For Impressionist paintings, pick the Musée d’Orsay. For antiquities and Renaissance art, pick the Louvre. For a shorter visit, the Musée de l’Orangerie has two oval rooms built around Monet’s Water Lilies. Pick one museum for the morning and leave the afternoon free for a walk by the Seine.'),
('cultural (?:experience|destination)|destination.*cultur','Try Kyoto. Start with the wooden lanes of Higashiyama early in the morning, visit a temple garden, and spend the afternoon at a small pottery workshop. Leave a second day for the market and a walk along the Kamo River.'),
('things to do.*(?:free time|weekend)|hobbies|new hobby|fun activities','If you’d like to make something, pick a simple recipe or sketch one object on your desk. To get outside, take a photo walk with a theme like reflections. For company, try a local board game night or join a walking group.'),
('work.life balance|disconnect.*work|burnout|overwhelmed.*work','Try a five-minute closing routine. Write down the first thing you’ll do tomorrow, tell colleagues when you’ll be back, then turn off work notifications. A short walk can give the day a clear ending, especially if you work from home.'),
('time management|procrastinat|more productive|stay focused|improve.*focus','Choose one result you want by lunchtime. Put the first action on your calendar for 20 minutes and silence notifications until the timer rings. At the end, write the next action down. It makes restarting easier.'),
('new language|learn.*language|practice.*english','Pick one daily situation, such as ordering lunch. Listen to a short dialogue, repeat it aloud, then change the order and try again from memory. Use the same phrases in a conversation this week.'),
('learn.*(?:programming|coding)|start.*(?:programming|coding)','Try Python and build a tiny expense tracker. Start with a list of prices and print the total. Next, group them by category. Finally, read the prices from a CSV file and test the result against a total you calculated by hand.'),
('study tips|study more effectively|better at studying|prepare.*exam','Close your notes and write down what you remember. Check the gaps, turn them into questions, then answer those questions tomorrow and again in three days. Use one timed practice paper to decide what to review last.'),
('easy vegetables|vegetable garden|beginner.*gardening','Start with radishes and leaf lettuce in a pot with drainage holes. Sow a short row every two weeks so the plants mature at different times. If you have a sunny spot and a deep pot, add a cherry tomato with a stake.'),
('online grocery|grocery.*online','A saved shopping list speeds up repeat orders and makes it easy to compare unit prices. You also skip the trip and the checkout line. Check delivery fees and set substitutions before paying, especially for fresh produce.'),
('breakfast (?:idea|option)|healthy breakfast','Try plain yogurt with oats, fruit and a handful of nuts. For something warm, try scrambled eggs and whole-grain toast with tomatoes. Overnight oats work well if you have to leave early.'),
('what.*(?:cook|make).*dinner|dinner ideas|quick meals','For a quick dinner, cook pasta with frozen peas, drain, then toss with lemon, olive oil and grated cheese. For a pantry option, simmer canned chickpeas in tomatoes with cumin and serve over rice.'),
('vegetarian protein|sources? of protein|protein.*options','Try lentils or chickpeas for a stew, tofu for a stir-fry, or eggs for a quick meal. If you eat meat or fish, chicken and salmon work well with roasted vegetables.'),
('bond.*pet|activities.*pet','Try a short game of hide-and-seek with a favorite toy. Let your pet sniff it, hide it somewhere easy, then reward the search. For a dog, try a walk where it chooses the pace. For a cat, move a wand toy along the ground and let it catch it.'),
('public speaking|presentation tips','Rehearse your first two sentences aloud and decide what you want the audience to remember. Build the middle around one example, then finish by repeating the takeaway. Record a short run and listen for where you rush.'),
('lighting.*concert|concert.*lighting','The lights can make a chorus feel huge. I like the moment when the whole stage goes dark for a beat and the lights come back in with the drums. Was there a moment like that?'),
('save.*energy|energy.*home|electricity bill','Start with heating and cooling. Seal obvious drafts, clean filters and use a timer so you heat or cool rooms when you actually use them. Check the kWh on your next bill to see whether usage changed.'),
('reduce.*waste|eco.friendly|sustainable living|environmentally friendly','Pick one thing you throw away most often. If it’s food, plan two meals around the same vegetables and freeze extra portions. If it’s packaging, try a refill or a reusable container on your next shopping trip.'),
('save money|start saving|monthly budget','List take-home pay and fixed bills first. Set aside a small amount for irregular costs such as repairs, then divide the rest by the weeks left until payday. Track one week of actual spending and adjust from there.'),
('relax.*(?:day|work)|relaxation techniques|wind down','Try a short walk without your phone, then make a warm drink and put on something familiar. If work keeps coming back to mind, jot down the first thing you’ll handle tomorrow and leave the note on your desk.'),
('weather.*(?:today|tomorrow)|(?:rain|snow).*(?:today|tomorrow)|forecast','Which city are you in? For a local forecast, check the hourly precipitation probability and temperature for the hours you’ll be outside.'),
('new word|vocabulary.*word','“Serendipity” means finding something good by chance. For example, “It was serendipity that I found my favorite café while looking for the post office.”'),
('modernize.*recipe|traditional recipe.*twist','Keep the seasoning that makes the dish familiar and change one element. Try roasting a vegetable you usually boil, adding fresh herbs at the end, or serving a rich stew with a crisp pickled garnish. Make a half batch first so you can compare it with the original.'),
]
def card(t):
    if len(t)>270 or cn(t):return
    for patt,reply in CARDS:
        if has(patt,t):return reply
EXCLUDE=set('interested learning looking help today trying recently school class information heard please explain simple popular types kinds main examples suggest suggestions tips advice share tell learn understand really wondering just know some useful could can understand tell information idea best list want typical favorite planning able would interested recommend ideas good suggestions curious currently someone class homework example background started right ways recently thinking day need different help little bit read guide basic better tips learn going things did looking quick current often available information definition benefits types'.split())
def clauses(t):
    parts=list(filter(None,re.split(r'[.!?]\s+|\n+',t)))
    return [a for a in parts if len(a)>10]
def topic(t):
    q=clauses(t);last=q[-1] if q else t
    def pick(s):return [w for w in words(s) if w not in EXCLUDE and w.isalpha() and len(w)>2]
    focus=pick(last)
    allwords=pick(t)
    return list(dict.fromkeys(focus+allwords))[:8]
def passages(t):
    keys=topic(t)
    if not keys:return []
    pool=[];seen=set()
    for n in [4,3,2,1]:
        for i in range(len(keys)-n+1):
            k=' '.join(keys[i:i+n])
            if k not in t.lower() and n>=2:continue
            for v in (k,k[:-1] if k.endswith('s') else k):
                if v in seen:continue
                seen.add(v)
                for title,body,url in lookup(v):
                    if not body or 'may refer to:' in body[:90]:continue
                    if url=='WordNet':body=title.capitalize()+' means '+body.rstrip('.')+'.'
                    pool.append((n*2-i*.32-(url=='WordNet')*2,title,body,url))
    if len(keys)>1:
        for select in (keys[:5],keys[:3],keys[:2]):
            query=' AND '.join('"'+s+'"' for s in select)
            rows=list(db().execute('select title,body,src from docs where rowid in (select rowid from inv where inv match ? order by rank limit 6)',(query,)))
            for title,body,url in rows:
                if url!='WordNet' and not 'may refer to:' in body[:90]:pool.append((.6,title,body,url))
            if rows:break
    return pool
def retrieve(t):
    if cn(t):return
    keys=topic(t);req=bag(' '.join(keys));best=None
    for prior,title,body,url in passages(t):
        if not req:continue
        a=bag(title);b=bag(body[:500]);coverage=len(req&b)/len(req)
        score=prior+len(a&req)*1.8+coverage*4-(len(a-req)*1.35)
        if not a&req and len(req&b)<2:continue
        if has(r'\bborn\b|is (?:an? )?(?:American|British|German|French|Italian|Canadian)',body[:125]) and not a<=req:score-=4
        if re.search(r'\b(?:was|is) (?:an? )?(?:movie|film|song|album|band|book|TV series|town|city|county)\b',body[:120]) and not a<=req:score-=3
        if not best or score>best[0]:
            best=score,title,body,url
    if not best or best[0]<4.2:return
    score,title,body,url=best
    sentences=[s.strip() for s in re.split(r'(?<=[.!?])\s+|\n',body) if len(s)>18 and s[-1] in '.?!' and not s.startswith(('Other websites','Related pages'))]
    if not sentences:return
    take=sentences[:2]
    if len(sentences)>2:
        relevant=max(sentences[2:],key=lambda s:len(bag(s)&req))
        if len(bag(relevant)&req)>1 and len(relevant)<270:take.append(relevant)
    return ' '.join(take),url,score
def format_request(t):
    return bool(has(r'\b(?:json|lowercase|uppercase|capital letters|bullet points?|paragraphs|sentences?|commas?|a title|postscrip[t]|all caps|quotation marks|double quotes|word for word|less than \d+ words|at most \d+ words|highlight|at least \d+|placeholders|ends? (?:your|the|with)|response must|answer must|format your|repeat (?:the|my)|in \d+ words)\b',t))
def render(t,body):
    """Apply declared formatting only to an actual answer."""
    if not body or not format_request(t):return body
    def integer(x):return NUM.index(x) if x in NUM else int(x)
    num=r'(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)'
    fragments=[s for s in re.split(r'(?<=[.!?])\s+|\n+',body) if s]
    if a:=has(num+r'\s+(?:short |separate )?sentences?',t):
        n=integer(a[1].lower())
        if has(r'fewer than|less than',t):n-=1
        if not has('at least|more than',t):body=' '.join(fragments[:max(1,n)])
    if a:=has(r'(?:under|at most|less than|fewer than|maximum of|no more than|limit of)\s+'+num+r'\s+words',t):
        n=integer(a[1].lower())-int(bool(has('under|less than|fewer than',t)))
        if len(body.split())>n:body=' '.join(body.split()[:n]).rstrip('.,;:')+'.'
    if has('bullet',t):
        m=has(num+r'\s+(?:separate |different )?bullet',t);n=integer(m[1].lower()) if m else len(fragments)
        ls=fragments
        if len(ls)<n:ls=[s.strip() for s in re.split(r'; |, (?:and |or )?|(?<=[.!?]) ',body) if s]
        body='\n'.join('* '+s for s in ls[:n])
    if has('paragraph',t) and (m:=has(num+r'\s+(?:different |separate )?paragraphs?',t)):
        n=integer(m[1].lower())
        if 1<=n<=len(fragments):
            sep='\n***\n' if '***' in t else '\n\n'
            body=sep.join(' '.join(fragments[i*len(fragments)//n:(i+1)*len(fragments)//n]) for i in range(n))
    if has(r'highlight|emphasize',t) and (m:=has(num+r' (?:different )?(?:words|phrases|sections)',t)):
        for k in topic(t)[:integer(m[1].lower())]:
            body=re.sub(r'\b'+k+r'\b',lambda x:'*'+x[0]+'*',body,count=1,flags=re.I)
    if has('title',t) and ('<<' in t or 'double angular' in t):body='<<'+' '.join(topic(t)[:4]).title()+'>>\n'+body
    if has(r'postscript|p\.s\.|ps:',t) and len(fragments)>1:
        body=body.replace(fragments[-1],'').rstrip()+'\n\n'+('P.S. ' if has(r'p\.s\.',t) else 'PS: ')+fragments[-1]
    if has(r'no comma|without (?:using )?(?:any )?comma|(?:not|n.t|never) (?:include|use|contain) (?:any |a |the )?comma|avoid (?:using )?comma',t):body=body.replace(',','')
    if has(r'lowercase|lower case',t) and not has('no lowercase',t):body=body.lower()
    if has(r'uppercase|upper case|all caps|all (?:in )?capital|all letters capital|no lowercase',t):body=body.upper()
    if a:=has(r'(?:end|finish|conclude)[^\n.]{0,80}?[“"]([^”"]+)[”"]',t):body=body.rstrip()+' '+a[1]
    if has('double quot|quotation marks|enclos.*quotes',t):body='"'+body.strip('"')+'"'
    if has('json',t):body=json.dumps({'answer':body},ensure_ascii=False)
    if has(r'repeat (?:the|my|this) (?:request|prompt|question).*word for word',t):body=re.split(r'(?i)(?:first )?repeat (?:the|my|this)',t)[0].strip()+'\n'+body
    return body
