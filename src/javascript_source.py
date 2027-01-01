"""Read a restricted JavaScript grammar directly into Cawl's shared source IR."""
import ast
from bisect import bisect_right
import re

from source_world import Source


TOKEN = re.compile(rb'[ \t\r\n]+|//[^\r\n]*|/\*.*?\*/|[a-zA-Z_]\w*|[0-9]+|'
                   rb'<=|>=|\+\+|--|=>|[+*<>=.,;(){}\[\]-]', re.S)
RESERVED = set("""arguments await break case catch class const continue debugger default
delete do else enum eval export extends false finally for function if implements import in
instanceof interface let new null package private protected public return static super
switch this throw true try typeof var void while with yield undefined""".split())
BINARY = {'<':(2,ast.Lt), '>':(2,ast.Gt),
          '<=':(2,ast.LtE), '>=':(2,ast.GtE), '+':(3,ast.Add), '-':(3,ast.Sub), '*':(4,ast.Mult)}
CONSTANTS = {'true':True, 'false':False, 'null':None}


class Parser:
    def __init__(self, text):
        raw = text.encode()
        if len(raw)>65536 or '\u2028' in text or '\u2029' in text or re.search(rb'\r(?!\n)',raw):
            raise ValueError("Expected at most 64 KiB of LF or CRLF JavaScript.")
        self.lines = [0]+[i+1 for i,b in enumerate(raw) if b==10]
        self.tokens = []
        i = 0
        while i<len(raw):
            token = TOKEN.match(raw,i)
            if not token:
                raise ValueError(f"Unsupported JavaScript token at byte {i}.")
            i = token.end()
            if not token[0].isspace() and not token[0].startswith(b'/'):
                self.tokens.append((token[0].decode('ascii'),token.start(),i))
        self.tokens.append(('',i,i))
        self.pos = 0
        self.depth = 0

    @property
    def word(self):
        return self.tokens[self.pos][0]

    def location(self, byte):
        line = bisect_right(self.lines,byte)
        return line,byte-self.lines[line-1]

    def node(self, start, n):
        n.lineno,n.col_offset = self.location(self.tokens[start][1])
        n.end_lineno,n.end_col_offset = self.location(self.tokens[self.pos-1][2])
        return n

    def check(self, condition):
        if not condition:
            row,col = self.location(self.tokens[self.pos][1])
            raise ValueError(f"Invalid or unsupported JavaScript at {row}:{col}.")

    def take(self, symbol):
        if self.word==symbol:
            self.pos += 1
            return True
        return False

    def need(self, symbol):
        self.check(self.take(symbol))

    def name(self):
        s = self.word
        self.check(s.isidentifier() and s not in RESERVED and len(s)<=128)
        self.pos += 1
        return s

    def module(self):
        functions = []
        names = set()
        while self.word:
            start = self.pos
            arrow = self.take('const')
            if not arrow:
                self.need('function')
            name = self.name()
            self.check(name not in names)
            names.add(name)
            if arrow:
                self.need('=')
            self.need('(')
            self.locals = {}
            args = []
            if not self.take(')'):
                while True:
                    i = self.pos
                    arg = self.name()
                    self.check(arg not in self.locals)
                    self.locals[arg] = True
                    args.append(self.node(i,ast.arg(arg)))
                    if self.take(')'):
                        break
                    self.need(',')
            if arrow:
                self.check(self.location(self.tokens[self.pos-1][1])[0] ==
                           self.location(self.tokens[self.pos][1])[0])
                self.need('=>')
            if arrow and self.word!='{':
                body = [self.node(self.pos,ast.Return(self.expression()))]
            else:
                body = self.block()
            functions.append(self.node(start,ast.FunctionDef(
                name=name,args=ast.arguments(posonlyargs=[],args=args,kwonlyargs=[],
                                              kw_defaults=[],defaults=[]),
                body=body,decorator_list=[],type_params=[])))
            if arrow:
                self.need(';')
        arity = {fn.name:len(fn.args.args) for fn in functions}
        for fn in functions:
            for n in ast.walk(fn):
                if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in arity:
                    self.check(len(n.args)==arity[n.func.id])
        return ast.Module(body=functions,type_ignores=[])

    def block(self):
        self.need('{')
        body = []
        self.depth += 1
        self.check(self.depth<=32)
        while not self.take('}'):
            body.append(self.statement())
        self.depth -= 1
        return body

    def statement(self):
        i = self.pos
        if self.take('if'):
            self.need('(')
            test = self.expression()
            # A container's truth value depends on the language.
            self.check(isinstance(test,ast.Compare))
            self.need(')')
            yes = self.block()
            no = self.block() if self.take('else') else []
            return self.node(i,ast.If(test,yes,no))
        if self.take('return'):
            # Never guess automatic semicolon insertion after a line break.
            self.check(self.location(self.tokens[i][1])[0]==self.location(self.tokens[self.pos][1])[0])
            stmt = ast.Return(None if self.word==';' else self.expression())
        elif self.word in ('const','let'):
            self.check(self.depth==1)
            mutable = self.take('let')
            if not mutable:
                self.need('const')
            j = self.pos
            name = self.name()
            self.check(name not in self.locals)
            dest = self.node(j,ast.Name(name,ast.Store()))
            self.need('=')
            stmt = ast.Assign([dest],self.expression())
            self.locals[name] = mutable
        else:
            expr = self.expression()
            if self.take('='):
                if isinstance(expr,ast.Name):
                    self.check(self.locals.get(expr.id))
                else:
                    self.check(isinstance(expr,ast.Subscript) and isinstance(expr.value,ast.Name)
                               and expr.value.id in self.locals)
                expr.ctx = ast.Store()
                stmt = ast.Assign([expr],self.expression())
            elif self.take('.'):
                # Only this statement discards push's distinct return value.
                self.check(isinstance(expr,ast.Name) and expr.id in self.locals)
                self.need('push')
                method = self.node(i,ast.Attribute(expr,'append',ast.Load()))
                self.need('(')
                arg = self.expression()
                self.need(')')
                stmt = ast.Expr(self.node(i,ast.Call(method,[arg],[])))
            else:
                self.check(isinstance(expr,ast.Call))
                stmt = ast.Expr(expr)
        self.need(';')
        return self.node(i,stmt)

    def sequence(self, end):
        values = []
        if not self.take(end):
            while True:
                values.append(self.expression())
                if self.take(end):
                    break
                self.need(',')
        return values

    def index(self):
        i = self.pos
        if self.word.isdecimal():
            node = self.expression(5)
        else:
            name = self.name()
            self.check(name in self.locals)
            node = self.node(i,ast.Name(name,ast.Load()))
        self.need(']')
        return node

    def numeric(self, node):
        self.check(not isinstance(node,(ast.List,ast.Compare)) and
                   (not isinstance(node,ast.Constant) or type(node.value) is int))
        return node

    def expression(self, precedence=0):
        i = self.pos
        token = self.word
        if self.take('('):
            value = self.expression()
            self.need(')')
        elif self.take('['):
            value = self.node(i,ast.List(self.sequence(']'),ast.Load()))
        elif self.take('-'):
            value = self.node(i,ast.UnaryOp(ast.USub(),self.numeric(self.expression(5))))
        elif token in CONSTANTS:
            self.pos += 1
            value = self.node(i,ast.Constant(CONSTANTS[token]))
        elif token.isdecimal():
            self.check(len(token)<=16 and (token=='0' or not token.startswith('0'))
                       and int(token)<2**53)
            self.pos += 1
            value = self.node(i,ast.Constant(int(token)))
        else:
            value = self.node(i,ast.Name(self.name(),ast.Load()))
            if self.take('('):
                self.check(value.id not in self.locals)
                value = self.node(i,ast.Call(value,self.sequence(')'),[]))
            else:
                self.check(value.id in self.locals)
                if self.take('['):
                    value = self.node(i,ast.Subscript(value,self.index(),ast.Load()))
        count = 0
        while self.word in BINARY:
            level,op = BINARY[self.word]
            if level<=precedence:
                break
            count += 1
            self.check(count<=64)
            self.pos += 1
            self.numeric(value)
            rhs = self.numeric(self.expression(level))
            if level<=2:
                value = self.node(i,ast.Compare(value,[op()],[rhs]))
            else:
                value = self.node(i,ast.BinOp(value,op(),rhs))
        return value


class JavaScriptSource(Source):
    language = 'javascript'
    suffix = '.js'

    @staticmethod
    def parse(text, *, filename):
        tree = Parser(text).module()
        # Keep the downstream recursive visitors within a conservative budget.
        pending = [(tree,0)]
        while pending:
            node,depth = pending.pop()
            if depth>96:
                raise ValueError("JavaScript expression is too deeply nested.")
            pending.extend((child,depth+1) for child in ast.iter_child_nodes(node))
        return tree
