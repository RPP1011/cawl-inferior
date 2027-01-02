"""Shared vocabulary and the standalone calculator for the host tool demo."""
import ast, operator as op, re
from fractions import Fraction
NUM='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split()
ORDER='first second third fourth fifth sixth seventh eighth ninth tenth'.split()
nums={**{k:i for i,k in enumerate(NUM)},'a':1,'an':1,'dozen':12}
def num(s):return nums.get(s) if s in nums else int(s)
def calc(text):
    ops={ast.Add:op.add,ast.Sub:op.sub,ast.Mult:op.mul,ast.Div:op.truediv,ast.Pow:op.pow,ast.FloorDiv:op.floordiv,ast.Mod:op.mod,ast.UAdd:op.pos,ast.USub:op.neg,ast.Not:op.not_,ast.And:all,ast.Or:any}
    def walk(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,bool,float):
            return n.value if type(n.value)==bool else Fraction(str(n.value))
        if isinstance(n,ast.BoolOp):return ops[type(n.op)]([walk(x) for x in n.values])
        if isinstance(n,ast.UnaryOp):return ops[type(n.op)](walk(n.operand))
        if isinstance(n,ast.BinOp):
            l,r=walk(n.left),walk(n.right)
            if isinstance(n.op,ast.Pow) and (abs(r)>16 or r.denominator!=1):raise ValueError
            z=ops[type(n.op)](l,r)
            if isinstance(z,Fraction) and max(z.numerator.bit_length(),z.denominator.bit_length())>1024:raise ValueError
            return z
        raise ValueError
    if len(text)>600:return None
    v=walk(ast.parse(text.replace('^','**').replace('×','*').replace('÷','/').replace('−','-'),mode='eval').body)
    if isinstance(v,Fraction) and v.denominator>1 and 10**9%v.denominator==0:return f'{float(v):.12g}'
    return str(v)
def normalize(s):
    return re.sub(r'^(the|a|an) ','',s.lower().strip(' .,:?!\n'))
COLORS='red pink orange yellow brown grey gray white black silver gold burgundy fuchsia mauve magenta turquoise green blue purple teal violet tan cyan maroon beige navy'.split()
