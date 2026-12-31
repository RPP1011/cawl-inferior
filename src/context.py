"""Domain-independent slots and compositional lookup. All mutable state is per dialogue."""
from pathlib import Path
import ast,re,functools,datetime,unicodedata,collections,math
from fractions import Fraction
from logic import calc
from reason import words,bag,entries,lookup,db
HERE=Path(__file__).resolve().parent
@functools.cache
def travel_tables():
    loc=HERE.parent/'vendor/pybot/bot/knowledge/travel.py'
    if not loc.is_file():
        return {}, {}, {}
    d={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(loc.read_text()).body if isinstance(n,ast.Assign) and getattr(n.targets[0],'id','') in ['CAPITALS','CITIES','WHERE_TO_GO']}
    return d['CAPITALS'],d['CITIES'],d['WHERE_TO_GO']
def first_city(s):
    return re.split(r'[,.:(]',s)[0].lower().strip()
ZH={'法国':('france','巴黎','沿塞纳河走到西岱岛，再去玛黑区。留半天给卢浮宫或奥赛博物馆。'),'意大利':('italy','罗马','上午去斗兽场，下午看万神殿，傍晚去台伯河西岸的特拉斯提弗列吃饭。'),'德国':('germany','柏林','东边画廊、博物馆岛和克罗伊茨贝格适合串成一天。'),'日本':('japan','东京','上午逛浅草寺，下午去上野，晚上从涩谷走到原宿。'),'英国':('uk','伦敦','上午看大英博物馆，下午沿泰晤士河南岸散步。'),'中国':('china','北京','上午逛故宫，下午上景山，傍晚从鼓楼走到什刹海。'),'西班牙':('spain','马德里','上午参观普拉多博物馆，下午去丽池公园，晚上到主广场附近吃小吃。'),'葡萄牙':('portugal','里斯本','逛阿尔法玛老城，到贝伦看塔、吃蛋挞。'),'泰国':('thailand','曼谷','大皇宫和卧佛寺可以放在同一上午，傍晚坐船过河看郑王庙。'),'美国':('usa','华盛顿','从林肯纪念堂沿国家广场散步，挑一家史密森尼博物馆慢慢看。')}
class Travel:
    def __init__(self):
        self.recent=[];self.action=None;self.last=None;self.focus=None
    def turn(self,text):
        if len(text)>340:return
        q=text.lower()
        zh=any('\u4e00'<=c<='\u9fff' for c in q)
        capitals,city,guide=travel_tables()
        if not capitals:
            return
        mentions=[(m.start(),m[0]) for m in re.finditer(r'(?<!\w)(?:'+'|'.join(map(re.escape,sorted(capitals,key=len,reverse=True)))+r')(?!\w)',q)]
        mentions+=[(q.index(k),v[0]) for k,v in ZH.items() if k in q]
        mention=[v for _,v in sorted(mentions)]
        seat=bool(re.search(r'\bcapital\b|seat of|government|political (?:cent|heart)|administrative|governed|runs? the country|parliament|首都|国都',q))
        see=bool(re.search(r'visiting|visit|sights?|things to do|what (?:can|could|should|would) (?:we|i|you) do|landmarks?|walking|check out|backpack|vacation|holiday|recommend|sightseeing|detour|in town|stopover|outing|must.see|week|afternoon|recommendation|highlights|top spots|weekend|worth|not to miss|itinerar|what to do|suggest|trip|excursion|go to|explore|tour|fun|ideas|govern.*do there|day in|enjoy|experiences|activities|see\b|sights?|sightsee|explor|recommend|holiday|highlights?|destination|landmarks?|worth|see\b|spend|tour|places|journey|guide|go\b|stop[s ]|how to fill|miss|weekend|itinerary|advice|travell?|trip|vacation|attractions?|do there|activities|a day|hours|stay|museum|看|玩|逛|景点|去哪里|一日|旅行|攻略',q))
        if re.search(r'currency|languages?|population|flight|weather|temperature|visa|how (?:far|much)|cost|money|airport|time zone|货币|人口|语言|天气',q):return
        repeat=bool(self.action and (len(q)<38 or re.search('instead|switch|same|repeat|actually|meant|change|correction|that for|换成|改成|about|move on|answer|question|how would|my pick|asked|substitute|replace|what if|also|likewise|too|apply|try|now|turn|focus|correction|different|next|another|same|change',q)))
        if not (seat or see or repeat):return
        named=next((c for c in city if re.search(r'\b'+re.escape(c)+r'\b',q)),None) if see else None
        if named and not mention and not seat:
            self.focus=named
            return named.title()+': '+city[named]
        if not mention and not self.recent:return
        if not mention and not re.search(r'country|place|nation|\bit\b|there|\bits\b|city|first|previous|last|that|capital|current|那里|最初|之前|首都|它|第一个|现在',q):return
        if mention:keys=mention
        elif re.search(r'\b(?:first|initial|original|earliest) (?:country|destination|nation|place)\b|最初|第一个',q):keys=self.recent[:1]
        elif re.search(r'previous|before (?:my|the) correction|prior|corrected|改口前|上一个|之前',q):keys=self.recent[-2:-1]
        elif re.search(r'current|latest|最近|现在',q):keys=self.recent[-1:]
        else:keys=[self.last]
        if not keys:return
        if repeat and not seat and re.search('(?:same|previous|repeat|last (?:question|one)|asked|substitute|instead|likewise)',q):
            act=self.action
        elif see:
            same_city=not mention and self.action in ('capital','city','both') and re.search(r'\bthere\b|that city|那里|city itself',q)
            explicit_name=re.search(r"what(?:'s| is) (?:the |its )?capital|name (?:the|its)|capital(?:'s)? name|both|which city|what city|called|identify|name\b|capital.*\b(?:and|plus|also|then)\b|tell me the capital|as well as|叫什么|是哪|首都和|首都是",q)
            act=('both' if explicit_name else 'city') if (seat or same_city) else 'country'
        elif seat:act='capital'
        elif repeat:act=self.action
        else:return
        ans=[]
        for k in keys:
            z=next((row for row in ZH.values() if k==row[0]),None)
            if zh and z:
                if act=='country':return
                ans.append(z[1]+'。'+(z[2] if act!='capital' else ''));continue
            if act=='country':
                if k not in guide:return
                a=guide[k][1]
            else:
                if k not in capitals:return
                a=capitals[k];c=first_city(a)
                if act in ('city','both'):
                    if c not in city:return
                    a=(a+' ' if act=='both' else c.title()+': ')+city[c]
            ans.append((k.title()+': ' if len(keys)>1 else '')+a)
        self.action=act;self.last=keys[-1]
        if mention:self.recent.extend(mention)
        return '\n'.join(ans)
class Notebook:
    def __init__(self):
        self.facts=collections.defaultdict(list);self.links={};self.moves=[]
    def turn(self,t):
        if len(t)>400:return
        zh=bool(re.search('[一-鿿]',t));q=t.strip()
        if re.search(r'\bforget\b|忘掉|忘记',q,re.I):
            for k in list(self.facts):
                if k in q.lower():del self.facts[k];return '已忘记。' if zh else 'Cleared.'
        if m:=re.fullmatch(r'(?:please |请)?(?:remember(?: that)? |记住[，,:：]?)?(?:my |我的)([\w ]{1,28}?)(?: is |是|叫|为)([^，,.。?？!！]{1,42})[.!。！]?',q,re.I):
            k=m[1].strip().lower();v=m[2].strip()
            if k not in ('problem','friend','question','plan','goal','issue','phone','computer','car'):
                self.facts[k].append(v)
                return f'记住了，{k}是{v}。' if zh else f'Got it. Your {k} is {v}.'
        if m:=re.match(r'(?:我的名字叫|我叫|请叫我|call me |my name.s )([\w-]{1,20})(?:[，。!,.]|$)',q,re.I):
            self.facts['name'].append(m[1]);return f'你好，{m[1]}！' if zh else f'Hi, {m[1]}!'
        if self.facts:
            for k in list(self.facts)[::-1]:
                if k in q.lower() or k=='name' and re.search('名字|我叫|称呼',q):
                    if m:=re.search(r'(?:改成|改为|换成|更正为|改叫|change (?:it|my .+?) to |is now )([^,，.。?？!！]+)',q,re.I):
                        self.facts[k].append(m[1]);return ('已改为' if zh else 'Updated to ')+m[1]
                    if re.search(r'what|recall|remember|which|tell|叫|什么|还记得|多少|哪|[?？]',q,re.I):
                        return self.facts[k][0 if re.search(r'first|original|最初|第一次',q,re.I) else -1]
        if re.fullmatch(r'(?:你好|哈[啰喽]|嗨|早上好|晚上好)[！!。 ]*',q):return q.rstrip('！!。 ')+'！'
        if re.fullmatch(r'(?:谢谢|多谢|谢啦|感谢你)[！!。 ]*',q):return '不客气！'
        if re.fullmatch(r'(?:thanks|thank you|cheers)[!. ]*',q,re.I):return "You're welcome!"
        # Transitive relations. Keep edges per subject, not per sentence.
        if re.search('taller|older|shorter|younger|faster|slower|更高|更大|比',t,re.I):
            for a,rel,b in re.findall(r'\b(\w+) is (taller|older|faster|shorter|younger|slower) than (\w+)',t,re.I):
                if rel in ('shorter','younger','slower'):a,b=b,a
                self.links[a]=b
            for a,b,rel in re.findall(r'([一-鿿A-Za-z]{1,5})比([一-鿿A-Za-z]{1,5})(高|大|快|矮|小|慢)',t):
                if rel in '矮小慢':a,b=b,a
                self.links[a]=b
        if self.links and re.search('tallest|oldest|shortest|youngest|fastest|slowest|谁最|哪个最',t,re.I):
            a,b=set(self.links),set(self.links.values())
            chosen=b-a if re.search('shortest|youngest|slowest|最矮|最小|最慢',t,re.I) else a-b
            if len(chosen)==1:return chosen.pop()
def numeric(q):
    t=q.lower().strip()
    if len(t)>250:return
    if m:=re.search(r'([-+]?\d*\.?\d+)\s*%\s*(?:of|×|\*)\s*([0-9.,]+)',t):
        return f'{float(m[1])*float(m[2].rstrip(".").replace(",",""))/100:.10g}'
    if m:=re.fullmatch(r'.*?(\d+(?:\.\d+)?)\s*(?:元|块)?(?:打|按)(\d(?:\.\d+)?)(?:折).*',t):return f'{float(m[1])*float(m[2])/10:.10g}元'
    if m:=re.search(r'(\d+(?:\.\d+)?)\s*(?:的|乘以)(\d+(?:\.\d+)?)%',t):return f'{float(m[1])*float(m[2])/100:.10g}'
    if m:=re.search(r'(\d+(?:\.\d+)?)\s*(?:°\s*)?(celsius|fahrenheit|摄氏度?|华氏度?|[cf])\s*(?:to|in|is|into|等于|换算成|转|是|为)\s*(?:多少)?(?:°\s*)?(celsius|fahrenheit|摄氏度?|华氏度?|[cf])\b',t):
        return f'{float(m[1])*1.8+32:.10g} °F' if m[2][0] in 'c摄' else f'{(float(m[1])-32)/1.8:.10g} °C'
    for units in [dict(km=1000,m=1,cm=.01,mm=.001,miles=1609.344,mile=1609.344,feet=.3048,ft=.3048,inches=.0254,公里=1000,千米=1000,米=1,厘米=.01,毫米=.001,英里=1609.344),dict(kg=1000,g=1,lb=453.59237,lbs=453.59237,pounds=453.59237,千克=1000,克=1,公斤=1000,斤=500),dict(hours=3600,minutes=60,seconds=1,天=86400,小时=3600,分钟=60,秒=1)]:
        u='|'.join(sorted(units,key=len,reverse=True))
        if m:=re.search(r'(\d+(?:\.\d+)?)\s*('+u+r')\s*(?:in|to|into|等于|换算成|转|是|为)\s*(?:多少)?('+u+r')\b',t):return f'{float(m[1])*units[m[2]]/units[m[3]]:.10g} {m[3]}'
    if m:=re.search(r'(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})',t):
        d=datetime.date(*map(int,m.groups()))
        if v:=re.search(r'(\d+)\s*(天|days?)\s*(后|前|later|before)?',t):
            d+=datetime.timedelta(days=int(v[1])*(-1 if re.search('前|before|earlier',t) else 1))
        day='星期'+'一二三四五六日'[d.weekday()] if re.search('[一-鿿]',t) else d.strftime('%A')
        return f'{d.isoformat()} {day}'
