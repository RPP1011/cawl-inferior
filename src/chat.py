"""Run python3 chat.py. No neural runtime, no network calls."""
import random, sys
from context import Travel, Notebook
from answers import render
import teach

class Chat:
    def __init__(self,session=None):
        self._session = session
        self.learner=teach.Learner();self.history=[];self.travel=Travel();self.memo=Notebook();self.py={};self.trace=[]
    def answer(self,text):
        """The interactive console and JSONL interface share a single session."""
        from solve import Session
        if self._session is None:
            self._session = Session()
            self._session.chat = self
        result = self._session.submit({'text':text})
        return result.get('answer'),result.get('source','world')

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
        return 'I could not verify an implementation against the examples. Could you give one more input and its expected output?','clarify-code'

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
