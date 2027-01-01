"""Run python3 chat.py. No neural runtime, no network calls."""
import re,os,sys,json,random,time
from pathlib import Path
from context import Travel,Notebook,numeric
from answers import has,cn,card,retrieve,topic,render,format_request
from rulelab import unified
import teach, everyday, special, logic, reason, workbench, storymath
HERE=Path(__file__).resolve().parent
PYBOT = HERE.parent / 'vendor' / 'pybot'
HAS_PYBOT = (PYBOT / 'bot' / 'runtime.py').is_file()
if HAS_PYBOT:
    sys.path.insert(0, str(PYBOT))
re._MAXCACHE=131072
re._MAXCACHE2=32768
def options(t):
    q=t.split('\nGive only the final answer')[0].strip()
    parts=re.split(r'(?:^|\n)\s*(?:\([A-Z]\)|[A-Z][.):])\s*',q)
    if len(parts)>=3:
        stem=parts[0].split('\nOptions:')[0].strip()
        opts=[o.strip() for o in parts[1:]]
        return stem,opts
def multiple(q,opts):
    if len(opts)>36:return None
    if v:=special.decide(q,opts):return opts.index(v)
    from ranker import rank
    v,_,_=rank(q,opts)
    return reason.predict(q,opts,v)
def gist(t):
    if not has('summarize|summary|key points|概括|总结|提炼',t) or len(t)<90:return
    body=re.split(r'[：:]|\n',t,maxsplit=1)[-1].strip()
    s=[x for x in re.split(r'(?<=[。？！])|(?<=[.?!])\s+',body) if len(x)>7]
    if not s:return
    n=next((int(v) for v in re.findall(r'(\d+) (?:sentences|points|lines)',t)),2)
    words=[reason.bag(v) if not cn(v) else set(v[i:i+2] for i in range(len(v)-1)) for v in s]
    rest=list(range(len(s)));chosen=[];seen=set()
    for _ in range(min(n,len(s))):
        i=max(rest,key=lambda j:(j==0)*.8+sum(len((words[j]-seen)&b) for b in words)/max(1,len(words[j]))**.8)
        chosen.append(i);rest.remove(i);seen.update(words[i])
    return ('\n' if has('points|lines|要点',t) else ' ').join(s[i] for i in sorted(chosen))
def compact(t):
    if has(r'^(?:hi|hey|hello|good (?:morning|afternoon|evening))[!. ]*$',t):return 'Hi! What’s on your mind?'
    if cn(t):
        if has('心情不好|很累|好累|好烦|压力好大|好难过|崩溃|撑不住|很难过',t):
            return '听起来你今天真的很累。先歇一会儿吧。想说说今天最难熬的是哪一段吗？'
        if has('天气.*好|天气.*棒|阳光.*好',t):return '是啊，适合出去走走。'
        if has('睡不着|失眠',t):return '先把手机放远一点，调暗灯光。要是脑子里还在想明天的事，可以把它们写下来，留到早上再处理。'
        if has('你是谁|你能做什么|你会什么',t):return '我是一个用Python规则运行的聊天程序。可以试试算术、日期、整理表格、推理、写小函数，或者连续问我几个旅行问题。'
        if has('彩虹',t) and has('为什么|怎样|怎么',t):return '阳光进入水滴时发生折射，不同颜色的光偏折角度不同。光在水滴内反射，再从水滴出来时又折射一次。许多水滴把不同颜色的光送到你眼睛里，就形成了彩虹。'
        if has('天空|天为什么',t) and has('蓝',t):return '太阳光里有很多颜色。空气分子更容易把波长短的蓝光散射到各个方向，所以我们从天空的各个方向都能看到蓝光。'
        if has('光合作用',t):return '植物用叶绿素吸收光能，把水和二氧化碳转化为糖，并释放氧气。糖能为植物生长提供能量和原料。'
        if has('过拟合',t):return '模型把训练数据里的偶然细节也记住了，换到新数据就容易出错。典型迹象是训练误差持续下降，验证误差却开始上升。可以试试提前停止训练、正则化，或增加更多样的样本。'
        if has('递归',t):return '递归就是让一个函数去解规模更小的同类问题。比如求5的阶乘，可以先求4的阶乘，再乘5。一直算到0的阶乘等于1，这就是停止条件。'
        if has(r'鸽巢|抽屉原理',t):return '把多于n个物品放进n个盒子，至少一个盒子里会有两个或更多物品。比如13个人至少有两个人出生在同一个月份。'
def plain_answer(t):
    q=re.split(r'(?i)\n|\.\s+(?:your (?:response|answer)|make sure|please (?:include|use|write|format)|use (?:at least|only)|do not|you must|the (?:response|answer) must|format|first repeat)',t,maxsplit=1)[0]
    if len(q)<6:q=t[:360]
    return q
class Chat:
    def __init__(self):
        self.learner=teach.Learner();self.history=[];self.travel=Travel();self.memo=Notebook();self.py={};self.trace=[]
    def answer(self,text,*,planner=None):
        from rulelab.interpreter import python_request
        t=text.strip()
        if len(t)<=10000 and (request:=python_request(t)):
            self.trace=[]
            text,parsed = request
            from rulelab.planner import Planner
            planner = planner or Planner()
            answer = planner.solve_text(text,parsed)
            return self.record(t,*self.code_answer(text,answer,planner))
        return self.dialogue(t)

    def dialogue(self,text):
        t=text.strip()
        if not t:return '请发一句话。','empty'
        if len(t)>10000:return '请把要处理的内容分成每段一万字以内发送。','size'
        self.trace=[]
        return self.record(t,*self.select(t))

    def record(self,t,raw,src):
        if src not in ('code','logic','choice','numbers','arithmetic','data','recall','induction','understanding'):
            raw=render(t,raw)
        self.history.append((t,raw))
        if not src.startswith('PyBot'):
            self.py.setdefault('turns',[]).append({'user':t,'bot':raw,'module':'external'})
        return raw,src
    def code_answer(self,text,answer,planner):
        if answer:
            return answer,'code'
        if planner is not None and planner.trace:
            if planner.trace.get('variable'):
                probes = planner.trace.get('review',{}).get('disagreement')
                if probes:
                    args = probes[0]['inputs']
                    call = planner.trace['function']+(args[:-2]+')' if args.endswith(',)') else args)
                    message = f'Several interpretations fit. What should {call} return?'
                    goals = planner.world.tables.get('synthesis_goals')
                    if goals and goals.rows and 'signature' in goals.rows[0]:
                        message += f' Reply with `assert {call} == <expected value>`.'
                    return message, 'clarify-code'
            if planner.trace.get('rulelab',{}).get('taught'):
                return 'I could not verify the taught operation. Which example or rule should change?', 'clarify-code'
            return 'I could not identify a unique plan that fits the examples. Can you give another input and expected output?', 'clarify-code'
        if not planner.structured and (ans:=workbench.solve(text,self.history)):
            return ans,'data'
        return 'I could not verify an implementation against the examples. Could you give one more input and its expected output?','clarify-code'

    def select(self,t):
        if '->' in t or '→' in t or '=>' in t:
            if (response:=self.learner.turn(t)) is not None:
                self.trace.append(('program',self.learner.programs[:1]))
                return response,'induction'
        force=t.startswith('/读 ') or t.startswith('/understand ')
        if force or (not options(t) and len(t)<=1800 and re.search(r'(?i)(?:[。？！.!?]\s*[^。？！.!?]+[?？]$|^(before|之前)\s*[:：]|[\n。]\s*(?:who|what|which|where|how many|how much)\b|[。].*(?:在哪|哪儿|哪里|谁|几[个本元次]|多少|怎样))',t)):
            q=t.split(' ',1)[1] if force else t
            interpreted=unified.solve(q)
            if interpreted:
                self.trace.append(('understanding',interpreted))
                if interpreted.get('answer') is not None:return str(interpreted['answer']),'understanding'
                choices=next((e.get('possible',[]) for e in interpreted.get('choices',[]) if len(e.get('possible',[]))!=1),[])
                if choices:return ('你说的是'+'还是'.join(choices)+'？' if cn(t) else 'Which did you mean, '+' or '.join(choices)+'?'),'understanding'
            if force:return ('请补充对象和动作，或再给我一条示范。' if cn(t) else 'Could you give me the missing event or an example?'),'understanding'
        if ans:=logic.solve(t):return ans,'logic'
        if pair:=options(t):
            q,opts=pair;i=multiple(q,opts)
            if i is not None:
                pick='('+chr(i+65)+')'
                return pick if has('only the final|only the letter',t) else pick+' '+opts[i],'choice'
        if 'plausible' in t and (a:=special.sport(t)):return a,'sport'
        if 'valid or invalid' in t and (a:=special.syllogism(t)):return a,'inference'
        if has(r'Give only the final answer',t):
            query=t.split('\nGive only')[0]
            if has(r'\n- (?:yes|no)|plausible|typically|typical person',query):
                return ('No' if reason.polarity(query)<0 else 'Yes'),'binary'
            if has('valid or invalid',query):return 'invalid' if reason.polarity(query)<0 else 'valid','binary'
        for name,f in [('recall',self.memo.turn),('travel',self.travel.turn),('numbers',numeric),('summary',gist),('data',lambda q:workbench.solve(q,self.history)),('arithmetic',storymath.solve),('conversation',compact)]:
            try:
                if answer:=f(t):return str(answer),name
            except (ValueError,IndexError,TypeError,ArithmeticError,KeyError,AttributeError,RecursionError) as e:
                self.trace.append((name,type(e).__name__))
        if a:=everyday.reply(t):return a,'everyday'
        if cn(t):return '我还没读懂这句。可以把要处理的内容和希望得到的结果分两行写给我吗？','clarify-zh'
        if sum(s.isdigit() for s in t)>=2 and has(r'\b(?:how much|how many|how long|what percentage|what fraction)\b',t):
            return 'Which quantities should be combined, and which should be subtracted?','clarify-numbers'
        q=plain_answer(t) if format_request(t) else t
        if a:=card(q):return a,'guide'
        hit=retrieve(q[:550]) if (HERE/'kb/library.db').exists() else None
        if hit:self.trace.append(('reference',hit[1],round(hit[2],1)))
        fact=has(r'\b(?:what (?:is|are)|define|definition|means?|who (?:is|was)|explain|learn|heard of|tell me about|what.s|how does|difference between|types of|what makes|information about)\b',q)
        if hit and hit[2]>=6 and fact and not has(r'\b(?:tips|should i|recommend|how (?:can|do) i|suggestions|best|ways (?:to|of))\b',q):
            return hit[0],hit[1]
        if len(t)>400 or len(q.split())>20 or format_request(t):
            if hit:return hit[0],hit[1]
            return 'What is the main claim you would like me to address?','clarify-long'
        if not HAS_PYBOT:
            if hit:
                return hit[0], hit[1]
            return 'Could you give me an example or a more specific question?', 'clarify'
        from bot import runtime
        old=runtime.turn(q,self.py)
        a=old['reply']
        if hit and (old['module'] in ('greeting','fallback',None) or not reason.bag(a)&set(reason.bag(q)) and hit[2]>5.3 and len(q)>33):
            self.py['turns'][-1].update(bot=hit[0],module='external')
            return hit[0],hit[1]
        return a,'PyBot/'+str(old['module'])
if __name__=='__main__':
    random.seed(0)
    bot=Chat()
    if len(sys.argv)>1 and sys.argv[1]=='-p':print(bot.answer(' '.join(sys.argv[2:]))[0]);raise SystemExit
    if sys.stdin.isatty():print('Type /reset to start over, /trace for evidence or /exit to quit.')
    for line in sys.stdin:
        q=line.strip()
        if q=='/learn':
            batch=[]
            for item in sys.stdin:
                if not item.strip():break
                batch.append(item.rstrip('\r\n'))
            q='\n'.join(batch)
        if q=='/exit':break
        if q=='/reset':bot=Chat();continue
        if q=='/trace':print(bot.trace);continue
        if q:
            a,src=bot.answer(q.replace(chr(92)+'n','\n'));bot.trace.insert(0,src);print(a,flush=True)
