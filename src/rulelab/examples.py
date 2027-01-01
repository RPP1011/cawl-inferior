"""Python explanations and illustrative programs for requests without a signature."""
import ast
from collections import Counter
import math
import re

from rulelab.composition import apply, arguments, item, pipeline, primitive
from rulelab.discovery.support import limited, prime
from rulelab.flow.expression import Expr, Flow
from rulelab.python import function, slots
from rulelab.relational.algebra import FLAG, NUMBER, TEXT, UNKNOWN, seq
from workbench import BLOCK, COUNT, DESC, EMAIL, REVERSE, SORT, UNIQUE, cap, hit, number, scalar


def fixed(types,label,body,fn,output,params):
    spelling = slots(body,tuple(params.split(', ')))
    return primitive(label,arguments(types),spelling,fn,output,statements=True)


def fibonacci(n,series):
    a,b = 0,1
    result = []
    for _ in range(limited(n,1000)):
        result.append(a)
        a,b = b,a+b
    return result if series else a


def two_sum(nums,target):
    seen = {}
    for i,x in enumerate(nums):
        if target-x in seen:
            return [seen[target-x],i]
        seen[x] = i


def binary_search(nums,target):
    lo,hi = 0,len(nums)-1
    while lo<=hi:
        mid = (lo+hi)//2
        if nums[mid]==target:
            return mid
        if nums[mid]<target:
            lo = mid+1
        else:
            hi = mid-1
    return -1


def flatten(items):
    return [v for x in items for v in (flatten(x) if isinstance(x,(list,tuple)) else [x])]


def unique(items):
    return [v for i,v in enumerate(items) if v not in items[:i]]


def code_block(code, q, why='', language='python'):
    if hit(r'raw code|no (?:backticks?|markdown)|不要(?:代码框|反引号|markdown)|无代码框', q):
        return code
    fence = chr(96) * 3
    if hit(r'code only|only (?:the )?code|just (?:the )?code|只[给要](?:出)?代码|仅(?:输出|返回)代码|不要解释', q):
        why = ''
    return (why + '\n\n' if why else '') + fence + language + '\n' + code + '\n' + fence


def diagnose(source, q, zh):
    """Apply local syntax and API repairs. The AST is inspected, never run."""
    def msg(en, cn):
        return cn if zh else en
    if source and len(source) < 24000:
        lines = source.splitlines()
        try:
            tree = ast.parse(source)
        except (SyntaxError, ValueError) as err:
            i = (getattr(err, 'lineno', None) or 1) - 1
            if i >= len(lines):
                return None
            if re.match(r'\s*(?:if|elif|else|for|def|class|while|try|except|finally|with)\b[^#:]*$', lines[i]):
                lines[i] = lines[i].rstrip() + ':'
                return code_block('\n'.join(lines), q, msg(f'Line {i+1} needs a colon to start the block.', f'第{i+1}行末尾加冒号，下一行缩进。'))
            if hit(r'\b(?:if|elif|while)\b.*(?<![<>=!])=(?!=)', lines[i]):
                lines[i] = re.sub(r'(?<![<>=!])=(?!=)', '==', lines[i], count=1)
                return code_block('\n'.join(lines), q, msg('Use == to compare values. A single = assigns a value.', '条件判断用==比较两个值，单个=用来赋值。'))
            if isinstance(err, IndentationError) and i > 0 and lines[i-1].rstrip().endswith(':'):
                lines[i] = ' ' * (len(lines[i-1]) - len(lines[i-1].lstrip()) + 4) + lines[i].lstrip()
                return code_block('\n'.join(lines), q, msg('Indent the body of the block by four spaces.', '把代码块里的语句多缩进四个空格。'))
            tree = None
        if tree:
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.args.defaults:
                    args = node.args.args[-len(node.args.defaults):]
                    for arg, default in zip(args, node.args.defaults):
                        if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                            initial = ast.unparse(default)
                            node.args.defaults[node.args.defaults.index(default)] = ast.Constant(None)
                            check = ast.parse(f'if {arg.arg} is None:\n    {arg.arg} = {initial}').body[0]
                            node.body.insert(1 if ast.get_docstring(node) else 0, check)
                            return code_block(ast.unparse(tree), q, msg('Python creates the default object once when defining the function. Calls that omit the argument share mutations. Use None and create a fresh object inside the function.', 'Python在定义函数时只创建一次默认对象。省略参数的调用会共用它，之前的改动也会保留。用None做默认值，在函数内新建对象。'))
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute):
                    call = node.value.func
                    target, base = ast.unparse(node.targets[0]), ast.unparse(call.value)
                    if call.attr in ('sort', 'append', 'extend', 'reverse', 'insert', 'remove') and isinstance(call.value, ast.Name):
                        replacement = ast.unparse(node.value)
                        if target != base:
                            replacement += '\n' + target + ' = ' + base
                        fixed = source.replace(ast.get_source_segment(source, node), replacement)
                        return code_block(fixed, q, msg(f'{call.attr}() modifies the list in place and returns None. Keep the original list reference.', f'{call.attr}()会直接修改列表，返回值是None。调用后直接使用原列表。'))
                if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and isinstance(node.left, ast.Constant) and isinstance(node.right, ast.Constant):
                    a, b = node.left.value, node.right.value
                    if (type(a) == str) != (type(b) == str) and (type(a) in (int, float) or type(b) in (int, float)):
                        i = node.left if type(a) == str else node.right
                        j = node.right if type(a) == str else node.left
                        if number(i.value):
                            i.value = scalar(i.value)
                        else:
                            j.value = str(j.value)
                        return code_block(ast.unparse(tree), q, msg('The + operator needs two numbers for addition or two strings for concatenation. Convert one operand first.', '+做加法时两边都用数字，拼接时两边都用字符串。先统一类型。'))
            if hit(r'what (?:does|will)|output|explain|输出|解释|什么意思', q):
                for node in ast.walk(tree):
                    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
                        spec = ast.unparse(node.slice)
                        if spec == '::-1':
                            return msg('The slice [::-1] starts at the end and steps backward by one, returning a reversed copy. The original sequence stays unchanged.', '[::-1]从末尾开始，每次向前取一个元素，得到倒序副本。原序列保持不变。')
    if hit('IndexError|list index out of range', q + source):
        return msg('A list of length n has nonnegative indices 0 through n−1. Check the empty case first. Replace range(len(xs) + 1) with range(len(xs)), or use for x in xs. If you read xs[i+1], iterate over range(len(xs) - 1).', '长度为n的列表，非负下标从0到n−1。先检查空列表。遍历用for x in xs，按下标遍历用range(len(xs))。需要取xs[i+1]时，循环到range(len(xs)-1)。')
    if hit('KeyError', q + source):
        return msg('The key is absent from the dictionary. Inspect repr(key) and data.keys() for mismatched spelling or types. For optional values, use data.get(key, default). For required ones, check if key in data before indexing.', '当前字典里找不到这个键。打印repr(key)和data.keys()，核对拼写、空格与类型。可选字段用data.get(key, default)，必填字段先用if key in data检查。')
    if hit(r'ZeroDivisionError|division by zero', q + source):
        return code_block('def divide(a, b):\n    if b == 0:\n        return None\n    return a / b', q, msg('Check the denominator before dividing. Here None represents an undefined result.', '除法前先检查分母。这里用None表示结果无定义。'))
    if hit(r'NoneType.*(?:subscriptable|iterable)', q + source):
        return msg('The variable is None at the point where you index or iterate over it. Check for a missing return, and for assignments such as xs = xs.sort(). Use xs.sort() by itself or xs = sorted(xs).', '下标访问或遍历时，变量的值是None。检查函数是否漏写return，以及是否写了xs = xs.sort()。原地排序直接写xs.sort()，想保留副本用xs = sorted(xs)。')
    return None


def example(planner,text):
    explicit = hit(r'(?<![a-zA-Z])(?:python[23]?(?![a-zA-Z])|pythonic|TypeError|IndexError|ValueError|KeyError|ZeroDivisionError|SyntaxError|Traceback|NoneType|def \w+\s*\(|print\()|列表推导式', text)
    coding = hit(r'\b(?:write|implement|define|create|code|make|build|give me)\b.{0,45}\b(?:function|code|program|snippet|script|algorithm)\b|(?:写|实现|编写).{0,20}(?:函数|代码|程序|脚本)', text)
    if not explicit and not coding:
        return None
    if not explicit and hit(r'\b(?:JavaScript|TypeScript|Java|Go|Rust|C\+\+|SQL|Ruby|Excel|bash|shell|R language)\b', text):
        return None
    block = hit(BLOCK, text)
    q = (text[:block.start()] + text[block.end():]).strip() if block else text
    zh = bool(hit('[一-鿿]', q))
    source = block[1].strip() if block else ''
    if not source and hit(r'fix|bug|debug|why|explain|error|改错|报错|为什么|解释|修复|哪里|问题|输出|结果', text):
        source = next((match[1] for match in re.finditer(r'\x60([^\x60]+)\x60', text) if hit(r'[()=+\[\]:]', match[1])), '')
        if not source:
            m = hit(r'(?:[:：]\s*|\r\s*)((?:def |for |if |print\(|\w+\s*=).*)', text.replace('\n', '\r'))
            if m:
                source = m[1].replace('\r', '\n')
    if source or hit(r'error|exception|报错|错误', text):
        answer = diagnose(source, q, zh)
        if answer:
            return answer
        if not coding:
            return None
    if not coding and not hit(r'\b(?:how|write|example|code|function|implement|use|snippet|script|give|remove|sort|print|list)\b|怎么|如何|实现|代码|写|去重|排序|函数|示例|输出', q):
        return None
    name = hit(r'(?:\b(?:called|named|function|def)\s+|函数[名为叫]*\s*|名[为叫]\s*)[\x60“"]?([a-zA-Z_]\w*)\s*\(', q)
    inputs = hit(r'(?:\b(?:called|named|function|def)\s+|函数[名为叫]*\s*|名[为叫]\s*)[\x60“"]?[a-zA-Z_]\w*\s*\(\s*([a-zA-Z_]\w*)\s*\)', q)
    why = ''
    types = (NUMBER,)
    # Bind a supported example to its argument types. Functions with a
    # signature and examples go through the normal synthesis query instead.
    if hit(r'fibonacci|斐波那契|菲波那契', q):
        fn,arg = 'fibonacci','n'
        series = hit(r'first|sequence|list|数列|前|一组', q) and not hit(r'nth|第\s*n', q)
        if series:
            root = fixed(types,fn,'a, b = 0, 1\nresult = []\nfor _ in range(n):\n    result.append(a)\n    a, b = b, a + b\nreturn result',
                         lambda n:fibonacci(n,True),seq(NUMBER),arg)
        else:
            root = fixed(types,fn,'if n < 0:\n    raise ValueError("n must be nonnegative")\na, b = 0, 1\nfor _ in range(n):\n    a, b = b, a + b\nreturn a',
                         lambda n:fibonacci(n,False),NUMBER,arg)
        why = '从F(0)=0、F(1)=1开始，每次向前推一项。' if zh else 'Starting at F(0) = 0 and F(1) = 1, each iteration advances one position.'
    elif hit(r'palindrome|回文', q):
        fn,arg,types = 'is_palindrome','s',(TEXT,)
        source, = arguments(types)
        if not hit(r'case[- ]sensitive|(?<!不)区分大小写|exact match', q):
            source = primitive('normalize letters',(source,),
                '"".join(c for c in str(@0).casefold() if c.isalnum())',
                lambda s:''.join(c for c in str(s).casefold() if c.isalnum()),TEXT)
        root = Expr('==',(source,apply(source,'reverse')))
    elif hit(r'\bprime\b|素数|质数', q) and not hit(r'primes|以内|所有|所有的', q):
        fn,arg = 'is_prime','n'
        root = primitive('prime',arguments(types),
            '@0 >= 2 and all(@0 % d for d in range(2, math.isqrt(@0) + 1))',prime,FLAG)
        why = '合数至少有一个因子小于等于它的平方根，所以只需检查到平方根。' if zh else 'A composite number has a factor no larger than its square root.'
    elif hit(r'\bfactorial\b|阶乘', q):
        fn,arg = 'factorial','n'
        root = primitive('factorial',arguments(types),'math.factorial(@0)',
                         lambda n:math.factorial(limited(n,500)),NUMBER)
    elif hit(r'\btwo[- ]sum\b|两数之和|two (?:numbers|elements).*target|两个数.*目标', q):
        fn,arg,types = 'two_sum','nums, target',(seq(NUMBER),NUMBER)
        root = fixed(types,fn,'seen = {}\nfor i, x in enumerate(nums):\n    if target - x in seen:\n        return [seen[target - x], i]\n    seen[x] = i\nreturn None',
                     two_sum,UNKNOWN,arg)
    elif hit(r'flatten|展平|扁平', q):
        fn,arg,types = 'flatten','items',(seq(),)
        if hit(r'recurs|arbitrar|nested|任意|多层|嵌套|递归', q):
            fn = name[1] if name and name[1].isidentifier() else fn
            root = fixed(types,fn,'result = []\nfor x in items:\n    if isinstance(x, (list, tuple)):\n        result.extend('+fn+'(x))\n    else:\n        result.append(x)\nreturn result',
                         flatten,seq(),arg)
        else:
            root = apply(arguments(types)[0],'flatten')
    elif hit(r'\b(?:frequency|frequencies|counter|occurrences|most common|word count)\b|频率|统计.*(?:词|次数|频)|词频|出现次数|出现最多', q):
        if hit(r'words?|词', q):
            fn,arg,types = 'word_counts','text',(TEXT,)
            source = primitive('word tokens',arguments(types),r're.findall(r"\w+", @0.casefold())',
                               lambda s:re.findall(r'\w+',s.casefold()),seq(TEXT))
        else:
            fn,arg,types = 'frequencies','items',(seq(),)
            source, = arguments(types)
        root = apply(source,'groups')
        if hit(r'most common|top|出现最多|最高频|前\s*\d+', q):
            k = cap(q) or 1
            root = primitive('top counts',(root,),f'collections.Counter(@0).most_common({k})',
                             lambda counts:Counter(counts).most_common(k),seq())
    elif hit(r'\b(?:vowels?)\b|元音', q) and hit(COUNT, q):
        fn,arg,types = 'count_vowels','text',(TEXT,)
        source = apply(arguments(types)[0],'lower')
        vowel = primitive('vowel',(item(source),),'@0 in "aeiou"',lambda c:c in 'aeiou',FLAG)
        root = pipeline(source,predicate=vowel,finish='size')
    elif hit(r'extract|find all|提取|找出', q) and hit('email|e-mail|邮箱', q):
        fn,arg,types = 'extract_emails','text',(TEXT,)
        root = primitive('emails',arguments(types),'re.findall('+repr(EMAIL)+', @0)',
                         lambda text:re.findall(EMAIL,text),seq(TEXT))
    elif hit(r'binary search|二分查找|二分搜索', q):
        fn,arg,types = 'binary_search','nums, target',(seq(NUMBER),NUMBER)
        root = fixed(types,fn,'lo, hi = 0, len(nums) - 1\nwhile lo <= hi:\n    mid = (lo + hi) // 2\n    if nums[mid] == target:\n        return mid\n    if nums[mid] < target:\n        lo = mid + 1\n    else:\n        hi = mid - 1\nreturn -1',
                     binary_search,NUMBER,arg)
        why = '输入按升序排列，每次把剩余区间缩小一半。' if zh else 'For an ascending list, each comparison halves the search interval.'
    elif hit(r'(?:second|2nd)[ -](?:largest|highest)|第二[大小]', q):
        fn,arg,types = 'second_largest','nums',(seq(NUMBER),)
        ordered = apply(apply(arguments(types)[0],'unique'),'descending')
        root = primitive('second or missing',(ordered,),
                         'values = @0\nreturn values[1] if len(values) > 1 else None',
                         lambda v:v[1] if len(v)>1 else None,UNKNOWN,statements=True)
    elif hit(r'duplicates?|重复元素|重复项', q) and not hit(UNIQUE, q):
        fn,arg,types = 'duplicates','items',(seq(),)
        counts = apply(arguments(types)[0],'groups')
        root = primitive('repeated keys',(counts,),'[x for x, n in @0.items() if n > 1]',
                         lambda z:[x for x,n in z.items() if n>1],seq())
    elif hit(UNIQUE + '|' + SORT + '|' + REVERSE + r'|奇数|偶数|\beven numbers?\b|\bodd numbers?\b', q):
        string = hit(r'\bstring\b|字符串', q)
        fn,arg,types = 'transform','s' if string else 'items',(TEXT if string else seq(),)
        root, = arguments(types)
        if hit(r'奇数|偶数|\beven\b|\bodd\b', q):
            op = 'odd' if hit(r'奇数|\bodd\b', q) else 'even'
            fn,root = op+'_numbers',apply(root,op,'keep')
        if hit(UNIQUE, q):
            fn = 'deduplicate'
            if hit(r'without (?:a )?(?:set|dict)|unhashable|不用|不可哈希', q):
                root = primitive('unique by equality',(root,),
                    '[v for i,v in enumerate(@0) if v not in @0[:i]]',unique,seq())
            else:
                root = apply(root,'unique')
                why = '字典保留键的插入顺序，每个可哈希元素只保留第一次出现的位置。' if zh else 'Dictionary keys preserve insertion order, so each hashable item keeps its first position.'
        if hit(SORT, q):
            fn = 'sort_items'
            key = hit(r"""(?:by |按|根据)\s*[\x60“"']?([a-zA-Z_]\w*)""", q)
            order = 'descending' if hit(DESC, q) else 'ascending'
            if key and hit(r'dict|records|字典|记录', q):
                field = key[1]
                project = primitive('field '+field,(item(root),),f'@0[{field!r}]',lambda x:x[field])
                root = apply(root,project,'by '+order)
            elif hit(r'\blength\b|长度', q):
                root = apply(root,'size','by '+order)
            else:
                root = apply(root,order)
        elif hit(REVERSE, q):
            fn,root = 'reverse',apply(root,'reverse')
        if string and root.type!=TEXT:
            root = apply(root,'join')
        if hit(r'\b(?:sum|add up)\b|求和|之和|总和', q):
            root = apply(root,'sum')
    else:
        return None
    if name and name[1].isidentifier():
        fn = name[1]
    if inputs and ',' not in arg and inputs[1].isidentifier():
        arg = inputs[1]
    names = arg.split(', ')
    plan = Flow(root,types,(fn,))
    body = plan.body(names)
    code = function(fn,names,names,body,aliases=names)
    if hit(r'one[- ]liner|一行', q) and code.count('\n')==1 and body.startswith('return '):
        code = f'def {fn}({arg}): '+body
    planner.selected = plan
    return code_block(code,q,why)
