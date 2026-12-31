"""Small, deterministic text and table workbench for a chat turn.

The parser separates instructions from the user's data. Each operation works on
typed values and can feed the next one. An unrecognized request falls through
to the calling assistant. Inputs never enter a shell or an interpreter.
"""
from __future__ import annotations

import ast
import csv
import io
import json
import math
import re
import statistics
from collections import Counter
from typing import Any


def hit(pattern, text):
    return re.search(pattern, text, re.I)


NUM = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
EMAIL = r"[A-Za-z0-9_+%'-]+(?:\.[A-Za-z0-9_+%'-]+)*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"
WORD = r"[^\W_]+(?:['’\-][^\W_]+)*"
ACTION = (
    r'\b(?:csv|jsonl?|tsv|markdown|extract|pull|return|give|find|list|sort|order|arrange|ascending|descending|'
    r'filter|convert|format|remove|keep|select|drop|dedup\w*|unique|count|how many|how often|frequen\w*|'
    r'average|sum|median|total|mean|reverse|uppercase|lowercase|capitalize|alphabeti\w*|join|split|replace|'
    r'longest|shortest|most common|top \d+|statistics)\b|'
    r'提取|抽取|找出|取出|列出|获取|整理|输出|导出|转换|转成|转为|改成|改为|统计|多少|计数|次数|'
    r'去重|去掉|删[掉除]|移除|重复项|保留|排序|升序|降序|从小到大|从大到小|筛[出选]|过滤|'
    r'平均|最大|最小|中位数|总[和数额]|求和|合计|汇总|最[长短]|倒序|反转|颠倒|翻转|倒过来|'
    r'大写|小写|分隔|分开|分割|合并|拼接|替换|词频|出现|前\s*\d+\s*[条项名个]'
)
UNIQUE = r"\b(?:unique|distinct|dedup\w*|de-dup\w*|remove duplicates?|no duplicates?|without duplicates?|drop duplicates?)\b|去重|去掉重复|删除重复|不重复|不同的|唯一"
SORT = r'\b(?:sort\w*|order by|ordered by|alphabet\w*|ascending|descending|arrange\w*|smallest to largest|largest to smallest)\b|排序|排列|升序|降序|从大到小|从小到大|按字母'
DESC = r'\bdesc(?:ending)?\b|\b(?:largest|highest|biggest|longest|most) (?:first|to|common)|\bhigh to low|降序|从大到小|从高到低|从长到短|由大到小|从多到少|最多'
REVERSE = r'\breverse\b|倒序|反转|颠倒|翻转|倒过来'
COUNT = r'\b(?:count|number of|how many|how often|how much|length of)\b|统计|计数|数量|多少|几[个次行]|几次|长度|总数'
FREQ = r'\b(?:frequenc\w*|most common|counts? (?:of |for )?(?:each|every)|occurrences? of each|histogram)\b|词频|频[率次]|各[自有]|每.{0,8}(?:几次|数量|次数|多少次)|出现最多|出现次数'
QUOTES = r"""[“‘「『"'\x60]([^\n“”‘’「」『』"'\x60]+)[”’」』"'\x60]"""
BLOCK = r'\x60{3}(?:python|py|jsonl?|tsv|csv|markdown|text|txt|sql|md)?[ \t]*\n?([\s\S]*?)\x60{3}'
FORMATS = r'(?<![A-Za-z])(JSONL?|CSV|TSV|Markdown(?: table)?|MD table|表格|逗号分[割隔]|每行一个|一行一个|one per line|comma[- ]separated)(?![A-Za-z])'


def split_task(text, history):
    """Extract pasted data while retaining trailing constraints."""
    text = text.strip()
    m = hit(BLOCK, text)
    if m:
        return text[:m.start()] + ' ' + text[m.end():], m[1].strip()
    parts = text.splitlines()
    if len(parts) > 1:
        before, after = [], []
        while len(parts) > 1 and (not parts[0].strip() or hit(ACTION + r'|如下|如下所示|如下数据|以下是|here (?:is|are)', parts[0])):
            before.append(parts.pop(0))
        while len(parts) > 1 and (not parts[-1].strip() or hit(ACTION, parts[-1])):
            after.insert(0, parts.pop())
        if before or after:
            return ' '.join(before + after), '\n'.join(parts).strip()
    if text.startswith(('[', '{')):
        try:
            obj, end = json.JSONDecoder().raw_decode(text)
            if hit(ACTION, text[end:]):
                return text[end:], text[:end]
        except ValueError:
            pass
    # A single JSON object / array can be embedded anywhere.
    m = re.search(r'\[([^\[\]]+)\]|\{[^{}]*\}', text)
    if m and not (text[:m.start()].rstrip().endswith('[') or len(re.findall(r'[\[\{]', text)) > 1):
        return text[:m.start()] + ' ' + text[m.end():], m[0]
    m = re.search(r'[:：]\s*(?=\S)', text)
    if m and hit(ACTION, text[:m.start()]):
        body = text[m.end():].strip()
        suffix = hit(r'[。；;]\s*(?=(?:请|再|然后|并|只|then |and |please )?.{0,6}(?:' + ACTION + '))', body)
        if suffix:
            return text[:m.start()] + ' ' + body[suffix.end():], body[:suffix.start()]
        return text[:m.start()], body
    quotes = list(re.finditer(QUOTES, text))
    if quotes:
        longest = max(quotes, key=lambda m: len(m[1]))
        if len(quotes) == 1 or (len(longest[1]) > 1 and len({len(q[1]) for q in quotes}) > 1):
            return text[:longest.start()] + ' ' + text[longest.end():], longest[1]
    if history and hit(r'\b(?:now|it|that|them|these|those|again|previous|same|instead|the result|above)\b|刚才|上[面一]|这些|它们?|再|改成|改为|换成|刚刚|同样|继续|只留|只要', text):
        last_user, last_answer = history[-1]
        if hit(ACTION, last_user) or hit(r'表格|数据|列表|[,:，：]\s*\d', last_user):
            block = hit(BLOCK, last_answer)
            return text, (block[1] if block else last_answer).strip()
    return text, ''


def scalar(s):
    if not isinstance(s, str):
        return s
    s = s.strip()
    if re.fullmatch(NUM, s) and len(s) < 40 and not re.match(r'^[+-]?0\d', s):
        if re.fullmatch(r'[+-]?\d+', s):
            return int(s)
        num = float(s)
        if math.isfinite(num):
            return num
    return s


def number(v):
    if isinstance(v, str):
        v = scalar(re.sub(r'^[$€￥¥£]|[%元]$', '', v.strip()))
    return type(v) in (int, float) and math.isfinite(v)


def numeric(v):
    return float(re.sub(r'^[$€￥¥£]|[%元]$', '', str(v).strip()))


def show(v):
    if v is None:
        return ''
    if type(v) == float and v.is_integer():
        return str(int(v))
    return str(v)


def order_key(v):
    return (0, numeric(v)) if number(v) else (1, str(v).casefold())


def literal(s):
    """Read simple data literals only. Neither AST calls nor operators are evaluated."""
    if not s or s[0] not in '[{(' or len(s) > 32000:
        return None
    try:
        return json.loads(s)
    except ValueError:
        pass
    try:
        tree = ast.parse(s, mode='eval')
        valid = (ast.Expression, ast.Dict, ast.List, ast.Tuple, ast.Constant, ast.USub, ast.UAdd, ast.UnaryOp, ast.Load)
        if any(not isinstance(n, valid) for n in ast.walk(tree)):
            return None
        return ast.literal_eval(tree)
    except (SyntaxError, ValueError, TypeError, RecursionError):
        return None


def rows_for(data, request):
    """Return a rectangular dataset or decline it, leaving plain lists to the caller."""
    obj = literal(data)
    if isinstance(obj, dict):
        obj = [obj]
    if isinstance(obj, (tuple, list)) and obj:
        if all(isinstance(x, dict) for x in obj):
            keys = list(dict.fromkeys(str(k) for row in obj for k in row))
            return keys, [[row.get(k) for k in keys] for row in obj]
        if all(isinstance(x, (tuple, list)) and len(obj[0]) == len(x) for x in obj):
            return list(map(str, obj[0])), list(map(list, obj[1:]))
        return None
    lines = [s.strip().strip('|').strip() for s in data.strip().splitlines() if s.strip()]
    if len(lines) == 1 and hit(r'[;；]', data):
        lines = re.split(r'\s*[;；]\s*', data.strip())
    if len(lines) >= 2 and all(s.startswith('{') and s.endswith('}') for s in lines):
        return rows_for('[' + ','.join(lines) + ']', request)
    if len(lines) > 1:
        for sep in ('|', '\t', ',', '，', ';', '；', ' '):
            if sep not in lines[0]:
                continue
            parsed = list(csv.reader(lines, delimiter=sep, skipinitialspace=True))
            parsed = [[item.strip() for item in row] for row in parsed if row and not all(re.fullmatch(r':?-{2,}:?', item.strip()) for item in row)]
            if len(parsed) < 2 or len(parsed[0]) < 2 or not all(len(row) == len(parsed[0]) for row in parsed):
                continue
            keys = parsed[0]
            if len(set(keys)) != len(keys) or any(not k or number(k) or '=' in k or ':' in k or '：' in k for k in keys):
                continue
            if sep == ' ' and not hit(r'table|json|csv|表格|列|行|字段', request) and not any(number(k) for k in parsed[1]):
                continue
            return keys, [[scalar(v) for v in row] for row in parsed[1:]]
    # Repeating key=value or key: value pairs.
    groups, row = [], {}
    for k, val in re.findall(r'([\w.-]+)\s*[:=：]\s*([^,，;；\n|。]+)', data):
        if k in row:
            groups.append(row)
            row = {}
        row[k] = scalar(val.strip().strip('"‘’“”'))
    if row:
        groups.append(row)
    if groups and (len(groups[0]) > 1 or len(groups) > 1) and hit(r'json|csv|表格|table|tsv|字段', request):
        keys = list(groups[0])
        if all(set(g) == set(keys) for g in groups):
            return keys, [[row[k] for k in keys] for row in groups]
    return None


def target(q):
    matches = list(re.finditer(FORMATS, q, re.I))
    if not matches:
        return ''
    if len(matches) == 1 and hit(r'(?:from|given|this|following|read|in|with)\s+(?:the\s+)?$|从(?:下面|以下|这个)?(?:的)?$', q[:matches[0].start()]) and hit(SORT + '|' + COUNT, q):
        return ''
    for m in reversed(matches):
        if hit(r'(?:into|as|in|to|output|return|give me)\s+(?:an? )?$|(?:成|为|用|输出|返回)\s*$', q[:m.start()]):
            return m[1].casefold()
    return matches[-1][1].casefold()


def encode_table(keys, rows, fmt):
    if fmt in ('json', 'jsonl'):
        records = [dict(zip(keys, row)) for row in rows]
        if fmt == 'jsonl':
            return '\n'.join(json.dumps(r, ensure_ascii=False, allow_nan=False) for r in records)
        return json.dumps(records, ensure_ascii=False, indent=2, allow_nan=False)
    if fmt in ('csv', 'tsv'):
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=',' if fmt == 'csv' else '\t', lineterminator='\n')
        writer.writerow(keys)
        writer.writerows(rows)
        return buf.getvalue().rstrip('\n')
    def line(row):
        return '| ' + ' | '.join(show(x).replace('|', r'\|').replace('\n', '<br>') for x in row) + ' |'
    return '\n'.join(line(row) for row in [keys, ['---'] * len(keys), *rows])


def agg_type(q):
    for name, pattern in (
        ('mean', r'\b(?:average|mean|avg)\b|平均'),
        ('median', r'\bmedian\b|中位数'),
        ('sum', r'\b(?:sum|total|add up)\b|合计|求和|总和|总额|总计|加起来'),
        ('max', r'\b(?:max(?:imum)?|largest|highest)\b|最大值?|最高'),
        ('min', r'\b(?:min(?:imum)?|smallest|lowest)\b|最小值?|最低'),
        ('count', COUNT),
    ):
        if hit(pattern, q):
            return name
    return None


def aggregate(vals, how):
    if how == 'count':
        return len(vals)
    if not vals or not all(number(v) for v in vals):
        return None
    nums = [numeric(v) for v in vals]
    res = {'mean': statistics.mean, 'median': statistics.median, 'sum': math.fsum, 'max': max, 'min': min}[how](nums)
    return int(res) if res.is_integer() else round(res, 10)


def cap(q):
    m = hit(r'(?:\b(?:top|first|last|bottom|keep only|limit(?: to)?)\s*|前|最后|只[留取]|后)\s*(\d{1,5})', q)
    return int(m[1]) if m else None


def distinct(items, key):
    seen = set()
    for v in items:
        k = key(v)
        if k not in seen:
            yield v
            seen.add(k)


def key_pattern(name):
    name = re.escape(name)
    return rf'(?<![A-Za-z0-9_]){name}(?![A-Za-z0-9_])'


def key_after(pattern, q, keys):
    for i, key in sorted(enumerate(keys), key=lambda p: -len(p[1])):
        if hit(r'(?:' + pattern + r')\s*(?:the\s+)?[\x60"“‘]?' + key_pattern(key), q):
            return i
    return None


def process_table(keys, rows, q, fmt):
    if not keys or len(keys) > 100 or len(rows) > 10000:
        return None
    for i, key in enumerate(keys):
        m = hit(key_pattern(key) + r'[\x60”"]?\s*(?:is |为|值)?\s*(>=|<=|!=|==|=|>|<|≥|≤|大于等于|小于等于|超过|高于|低于|大于|小于|至少|不低于|不超过|等于|at least|at most|over|under|greater than|less than|above|below|equals?)\s*[\x60"“‘]?(' + NUM + r'|[\w-]+)', q)
        if m:
            op, val = m[1].lower(), order_key(m[2])
            def keep(row):
                v = order_key(row[i])
                if v[0] != val[0]:
                    return False
                if op in ('>', '大于', '超过', '高于', 'over', 'greater than', 'above'):
                    return v > val
                if op in ('<', '小于', '低于', 'under', 'less than', 'below'):
                    return v < val
                if op in ('<=', '≤', '小于等于', '不超过', 'at most'):
                    return v <= val
                if op in ('>=', '≥', '大于等于', '至少', '不低于', 'at least'):
                    return v >= val
                return v != val if op == '!=' else v == val
            rows = list(filter(keep, rows))
    if hit(UNIQUE, q):
        idx = key_after(r'dedu\w*\s+(?:on|by)|unique|按|根据', q, keys)
        rows = list(distinct(rows, lambda r: str(r[idx] if idx is not None else r)))
    how = agg_type(q)
    if how == 'count' and hit(r'统计', q) and not hit('数量|个数|次数|行数', q):
        how = None
    if how and not (hit(SORT, q) and how in ('min', 'max')):
        group = key_after(r'(?:group(?:ed)?\s+)?by|per|for each|each|按|每个|各|以|分组依据', q, keys)
        num_cols = [i for i, k in enumerate(keys) if i != group and rows and all(number(r[i]) for r in rows)]
        selected = next((i for i in num_cols if hit(key_pattern(keys[i]), q)), None)
        if selected is None and len(num_cols) == 1:
            selected = num_cols[0]
        if how != 'count' and selected is None:
            return None
        if group is None:
            return show(aggregate([r[selected or 0] for r in rows], how)) if rows or how == 'count' else None
        groups = {}
        for row in rows:
            groups.setdefault(row[group], []).append(row[selected or 0])
        keys = [keys[group], how if how == 'count' else how + '_' + keys[selected]]
        rows = [[g, aggregate(v, how)] for g, v in groups.items()]
    if hit(SORT + r'|\b(?:top|bottom)\s+\d+|从高到低|从低到高', q):
        idx = key_after(r'order by|sort by|by|按|根据|依据|以', q, keys)
        if idx is None:
            idx = next((i for i, k in enumerate(keys) if hit(key_pattern(k), q)), None)
        if idx is None:
            idx = len(keys) - 1 if hit(DESC + r'|top|bottom', q) else 0
        rows.sort(key=lambda r: order_key(r[idx]), reverse=bool(hit(DESC + r'|\btop\b', q)))
    elif hit(REVERSE, q):
        rows.reverse()
    if cap(q) is not None:
        n = cap(q)
        rows = rows[len(rows)-n:] if hit(r'\blast\b|最后', q) else rows[:n]
    columns = hit(r'(?:only (?:show|keep|return|include)|(?:return|show|select|extract|keep|include) (?:only )?|只[要留取]|仅?(?:保留|提取|返回|输出))\s*([^。；;\n]+)', q)
    if columns:
        clause = re.split(r'\b(?:as|in|ordered|sorted|where|from|by)\b|并|然后|按|，', columns[1], flags=re.I)[0]
        idxs = sorted((m.start(), i) for i, k in enumerate(keys) if (m := hit(key_pattern(k), clause)))
        if idxs:
            keys = [keys[i] for _, i in idxs]
            rows = [[r[i] for _, i in idxs] for r in rows]
            if len(keys) == 1 and not fmt:
                return '\n'.join(show(r[0]) for r in rows)
    return encode_table(keys, rows, fmt)

def inline_list(text):
    # Recover comma lists from "sort x, y, z alphabetically" without swallowing prose.
    m = hit(r'(?<![a-zA-Z0-9_.])' + NUM + r'(?:\s*[,，、;；]\s*' + NUM + r'){1,}(?![a-zA-Z0-9_.])', text)
    if m:
        return text[:m.start()] + ' ' + text[m.end():], m[0]
    m = hit(r'((?:[a-zA-Z0-9_-]+)(?:\s*[,，、;；]\s*(?:[a-zA-Z0-9_-]+)){2,})', text)
    if m:
        return text[:m.start()] + ' ' + text[m.end():], m[1]
    return text, ''


def list_values(data):
    obj = literal(data)
    if isinstance(obj, (tuple, list)):
        return list(obj)
    if data.startswith('[') and data.endswith(']'):
        data = data[1:-1]
    if re.search(r'[,，、;；\n\t|]', data):
        parts = re.split(r'[,，、;；\n\t|]+', data)
    else:
        parts = data.split()
    parts = [re.sub(r'^(?:[-*•]\s+|\d+[.)]\s+)', '', p.strip()).strip(' \x60"“”‘’\'') for p in parts]
    return [scalar(p) for p in parts if p]


def render_list(values, q, fmt, was_json=False):
    if fmt == 'json' or (not fmt and was_json):
        return json.dumps(values, ensure_ascii=False, allow_nan=False)
    if fmt.startswith(('markdown', 'md ', '表格')):
        return encode_table(['值' if hit('[一-鿿]', q) else 'Value'], [[v] for v in values], fmt)
    if fmt == 'csv':
        buf = io.StringIO()
        csv.writer(buf).writerow(values)
        return buf.getvalue().rstrip('\r\n')
    sep = '、' if hit('[一-鿿]', q) else ', '
    if hit(r'\b(?:one per line|one on each line|newline|lines?|line breaks?)\b|每行|一行一个|换行|分行', q):
        sep = '\n'
    elif hit(r'逗号|comma|, separated', q):
        sep = ',' if hit(r'英文逗号|不要空格|不含空格|without spaces|no spaces', q) else ', '
    elif hit(r'空格|space[- ]separated', q):
        sep = ' '
    elif hit(r'分号|semicolon', q):
        sep = '; '
    elif fmt == 'tsv':
        sep = '\t'
    elif m := hit(r'(?:join (?:them )?with|separated by|用|以)\s*[\x60"“‘\']([^a-zA-Z0-9]{1,6})[\x60"”’\']', q):
        sep = m[1]
    if hit(r'\b(?:bullets?|bulleted)\b|项目符号|无序列表', q):
        return '\n'.join('- ' + show(x) for x in values)
    if hit(r'\bnumbered\b|编号|有序列表', q):
        return '\n'.join(f'{i}. {show(x)}' for i, x in enumerate(values, 1))
    return sep.join(map(show, values))


def character_question(text):
    # A quoted literal may be the target letter or the string being searched.
    if not hit(COUNT + r'|occurrences?|how many times|出现', text):
        return None
    no_case = not hit(r'case[- ]sensitive|(?<!不)区分大小写', text)
    candidates = (
        r"""(?:how many|count(?: the)?(?: number of)?(?: occurrences of)?)\s+(?:times (?:does |is )?)?(?:the )?(?:letter |character |substring |word )?["'\x60“‘]?([a-z0-9])["'\x60”’]?(?:['’]?s)?\s*(?:letters? )?(?:are there |are |appear |occur |appears |occurs )?(?:in|within)\s+(?:the (?:word|string|text) )?["'\x60“‘]?([a-z0-9_-]+)""",
        r"""(?:统计|计算|数一数|数数)?(?:字符串|单词)?\s*["'\x60“‘]?([\w-]+?)["'\x60”’]?\s*(?:里面|中|里)\s*(?:出现了?|包含|有|共有)?(?:多少个?|几个?)?(?:字母|字符)?\s*["'\x60“‘]?([a-z0-9])["'\x60”’]?(?:的?个数|的?次数|出现|有|的?数量|[？?，。]|$)""",
    )
    for i, pattern in enumerate(candidates):
        m = hit(pattern, text)
        if m:
            letter, word = (m[2], m[1]) if i else (m[1], m[2])
            if len(word) < 2:
                continue
            if no_case:
                letter, word = letter.casefold(), word.casefold()
            return str(word.count(letter))
    return None


def text_operation(data, q, fmt):
    if not data.strip():
        return None
    zh = bool(hit('[一-鿿]', q))
    extractors = (
        (r'e[- ]?mails?\b|邮箱|邮件地址|电邮', EMAIL, 0),
        (r'\b(?:urls?|links?|web addresses?)\b|网址|链接', r'(?:https?://|www\.)[^\s<>：，。；、“”「」]+', re.I),
        (r'\b(?:phone|mobile|telephone)\s*(?:numbers?)?\b|手机[号码]*|电话号码|联系电话', r'(?<!\d)(?:\+?\d{1,3}[- .]?)?(?:\(?\d{2,4}\)?[- .]?)?\d{3,4}[- .]?\d{4}(?!\d)', 0),
        (r'\bhashtags?\b|话题标签', r'(?<!\w)#[\w]+', 0),
        (r'\b(?:dates?|calendar days?)\b|日期', r'(?:\d{4}[-/.年])?\d{1,2}[-/.月]\d{1,2}(?:日|[-/.]\d{2,4})?', 0),
        (r'(?:(?:extract|find|pull|list)\s+(?:all )?(?:the )?(?:numbers?|integers?)|提取(?:所有|全部|其中的|里面的|出|中的)*数[字值]|找出所有数字)', NUM, 0),
    )
    kind, items = '', []
    for kindcue, pattern, flag in extractors:
        if hit(kindcue, q) and hit(r'extract|find|pull|list|format|only|return|only|count|sort|unique|keep|dedup|how many|提[取出]|分[开离]|找出|列出|保留|只[留要取]|去重|返回|输出|多少|统计|排序|整理', q):
            items = re.findall(pattern, data, flag)
            kind = 'extracted'
            if pattern == EMAIL:
                kind = 'email'
            elif pattern.startswith('(?:https'):
                items = [url.rstrip(').,!?;:\'"）]') for url in items]
                if hit(r'domain|域名', q):
                    items = [re.sub(r'^(?:https?://)?(?:www\.)?([^/?#]+).*', r'\1', url) for url in items]
            elif pattern == NUM:
                items = [scalar(v) for v in items]
            if not items:
                return None
            break
    if not kind:
        if hit(r'\breverse (?:this |the )?word\b', q):
            return data[::-1]
        if hit(r'\b(?:word count|words?|tokens?|word frequency)\b|单词|词频|词数|词语|几个词', q):
            items = re.findall(WORD, data)
            kind = 'word'
        elif hit(r'\b(?:chars?|characters?|letters?)\b|字符|字母|汉字|多少字|几个字', q):
            kind = 'char'
            items = list(data)
            if hit(r'\bletters?\b|字母', q):
                items = [c for c in items if c.isalpha()]
            if hit(r'汉字', q):
                items = [c for c in items if '\u4e00' <= c <= '\u9fff']
            if hit(r'without (?:the )?spaces?|exclude spaces?|ignoring spaces?|不计空[格白]|忽略空[格白]|不[含算]空格|去掉空格', q):
                items = [c for c in items if not c.isspace()]
        elif hit(r'\blines?\b|多少行|几行|行数|按行|每一行|逐行|去除空行', q) and '\n' in data:
            items = [s.strip() for s in data.splitlines() if s.strip()]
            kind = 'line'
        elif hit(r'\b(?:sentences?)\b|句[子数]', q) and hit(COUNT, q):
            items = [v.strip() for v in re.split(r'[.!?。！？]+', data) if v.strip()]
            kind = 'sentence'
        elif hit(r'\b(?:reverse|flip)\s+(?:this |the |a )?(?:string|text|word)|倒[过着]来|反转(?:这个|以下|下面的)?(?:文字|文本|字符串)|倒序输出字符串', q):
            return data[::-1]
        elif hit(r'\b(?:replace|substitute)\b|替换|换成', q):
            m = hit(r"""(?:replace|substitute|将|把|将所有|把所有)?\s*["'\x60“‘]([^"'\x60“”‘’]+)["'\x60”’]\s*(?:with|by|替换[成为]?|换成|改成)\s*["'\x60“‘]([^"'\x60“”‘’]*)["'\x60”’]""", q)
            if m:
                return data.replace(m[1], m[2])
        elif hit(r'\b(?:uppercase|lowercase|upper case|lower case|title case|capitalize|trim)\b|小写|大写|去掉空格|去除首尾空[白格]', q) and not hit(UNIQUE + '|' + SORT, q):
            if hit(r'title case|首字母大写', q):
                return data.title()
            if hit('uppercase|upper case|大写', q):
                return data.upper()
            if hit('lowercase|lower case|小写', q):
                return data.lower()
            if hit('去掉空格', q):
                return re.sub(r'\s+', '', data)
            if hit(r'\btrim\b|去除首尾', q):
                return data.strip()
        if not kind:
            items = list_values(data)
            kind = 'list'
            if len(items) < 2 and not (data.startswith('[') and items):
                return None
            if not hit(UNIQUE + '|' + SORT + '|' + REVERSE + '|' + FREQ + r'|join|split|format|列[出表]|分[隔开割]|拼接|合并|odd|even|奇数|偶数|最[长短]|longest|shortest', q) and not fmt:
                how = agg_type(q)
                if not how or (how != 'count' and not all(number(v) for v in items)):
                    return None
    if not items:
        return None
    lower = hit(r'\blower ?case\b|小写', q)
    upper = hit(r'\bupper ?case\b|大写', q)
    if lower or upper:
        items = [(v.lower() if lower else v.upper()) if isinstance(v, str) else v for v in items]
    no_case = hit(r'case[- ]insensitive|ignor\w* case|忽略大小写|不区分大小写', q) or (kind in ('word', 'email') and not hit(r'case[- ]sensitive|(?<!不)区分大小写', q))
    def canonical(v):
        return show(v).casefold() if no_case else show(v)
    if hit(UNIQUE, q) and not hit(FREQ, q):
        items = list(distinct(items, canonical))
    if kind == 'list' and all(type(v) == int for v in items):
        if hit(r'\bodd\b|奇数', q):
            items = [v for v in items if v % 2]
        elif hit(r'\beven\b|偶数', q):
            items = [v for v in items if v % 2 == 0]
        if m := hit(r'(>=|<=|>|<|大于等于|小于等于|大于|小于|at least|at most|greater than|less than)\s*(' + NUM + ')', q):
            t = float(m[2])
            op = m[1].lower()
            if op in ('>', '大于', 'greater than'):
                items = [v for v in items if v > t]
            elif op in ('<', '小于', 'less than'):
                items = [v for v in items if v < t]
            elif op in ('>=', '大于等于', 'at least'):
                items = [v for v in items if v >= t]
            else:
                items = [v for v in items if v <= t]
    if hit(FREQ, q):
        counts = Counter(map(canonical, items)).most_common(cap(q))
        if fmt == 'json':
            return json.dumps(dict(counts), ensure_ascii=False)
        if fmt:
            return encode_table(['项', '次数'] if zh else ['item', 'count'], counts, fmt)
        return '\n'.join(f'{item}: {n}' for item, n in counts)
    how = agg_type(q)
    if how and not hit(SORT, q) and (how == 'count' or kind in ('list', 'extracted')):
        res = aggregate(items, how)
        if res is not None:
            return show(res)
    if hit(r'\blongest\b|最长', q):
        return show(max(items, key=lambda x: len(show(x))))
    if hit(r'\bshortest\b|最短', q):
        return show(min(items, key=lambda x: len(show(x))))
    if hit(SORT + r'|\btop\s+\d+', q):
        key = (lambda x: len(show(x))) if hit(r'\blength\b|长度|长短', q) else order_key
        items.sort(key=key, reverse=bool(hit(DESC + r'|\btop\s+\d+', q)))
    elif hit(REVERSE, q):
        items.reverse()
    n = cap(q)
    if n is not None:
        items = items[len(items)-n:] if hit(r'\blast\b|最后', q) else items[:n]
    if kind == 'char' and not fmt:
        return ''.join(items)
    if kind == 'word' and hit(REVERSE, q) and not fmt:
        return ' '.join(items)
    if kind == 'line' and not fmt:
        return '\n'.join(items)
    return render_list(items, q, fmt, data.startswith('['))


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


def python_task(text, history):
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
    imports, why = '', ''
    if hit(r'fibonacci|斐波那契|菲波那契', q):
        if hit(r'first|sequence|list|数列|前|一组', q) and not hit(r'nth|第\s*n', q):
            fn, arg, body = 'fibonacci', 'n', 'a, b = 0, 1\nresult = []\nfor _ in range(n):\n    result.append(a)\n    a, b = b, a + b\nreturn result'
        else:
            fn, arg, body = 'fibonacci', 'n', 'if n < 0:\n    raise ValueError("n must be nonnegative")\na, b = 0, 1\nfor _ in range(n):\n    a, b = b, a + b\nreturn a'
        why = '从F(0)=0、F(1)=1开始，每次向前推一项。' if zh else 'Starting at F(0) = 0 and F(1) = 1, each iteration advances one position.'
    elif hit(r'palindrome|回文', q):
        fn, arg, body = 'is_palindrome', 's', 'clean = "".join(c for c in str(s).casefold() if c.isalnum())\nreturn clean == clean[::-1]'
        if hit(r'case[- ]sensitive|(?<!不)区分大小写|exact match', q):
            body = 'return s == s[::-1]'
    elif hit(r'\bprime\b|素数|质数', q) and not hit(r'primes|以内|所有|所有的', q):
        imports = 'from math import isqrt\n\n'
        fn, arg, body = 'is_prime', 'n', 'if n < 2:\n    return False\nfor i in range(2, isqrt(n) + 1):\n    if n % i == 0:\n        return False\nreturn True'
        why = '合数至少有一个因子小于等于它的平方根，所以只需检查到平方根。' if zh else 'A composite number has a factor no larger than its square root.'
    elif hit(r'\bfactorial\b|阶乘', q):
        fn, arg, body = 'factorial', 'n', 'if n < 0:\n    raise ValueError("n must be nonnegative")\nresult = 1\nfor i in range(2, n + 1):\n    result *= i\nreturn result'
    elif hit(r'\btwo[- ]sum\b|两数之和|two (?:numbers|elements).*target|两个数.*目标', q):
        fn, arg, body = 'two_sum', 'nums, target', 'seen = {}\nfor i, x in enumerate(nums):\n    if target - x in seen:\n        return [seen[target - x], i]\n    seen[x] = i\nreturn None'
    elif hit(r'flatten|展平|扁平', q):
        fn, arg = 'flatten', 'items'
        if hit(r'recurs|arbitrar|nested|任意|多层|嵌套|递归', q):
            body = 'result = []\nfor x in items:\n    if isinstance(x, (list, tuple)):\n        result.extend(flatten(x))\n    else:\n        result.append(x)\nreturn result'
        else:
            body = 'return [x for row in items for x in row]'
    elif hit(r'\b(?:frequency|frequencies|counter|occurrences|most common|word count)\b|频率|统计.*(?:词|次数|频)|词频|出现次数|出现最多', q):
        imports = 'from collections import Counter\n'
        if hit(r'words?|词', q):
            imports += 'import re\n'
            fn, arg, body = 'word_counts', 'text', 'counts = Counter(re.findall(r"\\w+", text.casefold()))'
        else:
            fn, arg, body = 'frequencies', 'items', 'counts = Counter(items)'
        imports += '\n'
        body += f'\nreturn counts.most_common({cap(q) or 1})' if hit(r'most common|top|出现最多|最高频|前\s*\d+', q) else '\nreturn dict(counts)'
    elif hit(r'\b(?:vowels?)\b|元音', q) and hit(COUNT, q):
        fn, arg, body = 'count_vowels', 'text', 'return sum(c in "aeiou" for c in text.lower())'
    elif hit(r'extract|find all|提取|找出', q) and hit('email|e-mail|邮箱', q):
        imports = 'import re\n\n'
        fn, arg, body = 'extract_emails', 'text', 'return re.findall(' + repr(EMAIL) + ', text)'
    elif hit(r'binary search|二分查找|二分搜索', q):
        fn, arg, body = 'binary_search', 'nums, target', 'lo, hi = 0, len(nums) - 1\nwhile lo <= hi:\n    mid = (lo + hi) // 2\n    if nums[mid] == target:\n        return mid\n    if nums[mid] < target:\n        lo = mid + 1\n    else:\n        hi = mid - 1\nreturn -1'
        why = '输入按升序排列，每次把剩余区间缩小一半。' if zh else 'For an ascending list, each comparison halves the search interval.'
    elif hit(r'(?:second|2nd)[ -](?:largest|highest)|第二[大小]', q):
        fn, arg, body = 'second_largest', 'nums', 'values = sorted(set(nums), reverse=True)\nreturn values[1] if len(values) > 1 else None'
    elif hit(r'duplicates?|重复元素|重复项', q) and not hit(UNIQUE, q):
        imports = 'from collections import Counter\n\n'
        fn, arg, body = 'duplicates', 'items', 'return [x for x, n in Counter(items).items() if n > 1]'
    elif hit(UNIQUE + '|' + SORT + '|' + REVERSE + r'|奇数|偶数|\beven numbers?\b|\bodd numbers?\b', q):
        string = hit(r'\bstring\b|字符串', q)
        fn, arg = 'transform', 's' if string else 'items'
        body, result = '', arg
        if hit(r'奇数|偶数|\beven\b|\bodd\b', q):
            bit = int(bool(hit(r'奇数|\bodd\b', q)))
            fn, result = ('odd_numbers' if bit else 'even_numbers'), f'[x for x in {arg} if x % 2 == {bit}]'
        if hit(UNIQUE, q):
            fn = 'deduplicate'
            if hit(r'without (?:a )?(?:set|dict)|unhashable|不用|不可哈希', q):
                body = f'result = []\nfor x in {result}:\n    if x not in result:\n        result.append(x)\n'
                result = 'result'
            else:
                result = f'list(dict.fromkeys({result}))'
                why = '字典保留键的插入顺序，每个可哈希元素只保留第一次出现的位置。' if zh else 'Dictionary keys preserve insertion order, so each hashable item keeps its first position.'
        if hit(SORT, q):
            fn = 'sort_items'
            key = hit(r"""(?:by |按|根据)\s*[\x60“"']?([a-zA-Z_]\w*)""", q)
            opts = ', key=len' if hit(r'\blength\b|长度', q) else ''
            if key and hit(r'dict|records|字典|记录', q):
                opts = f', key=lambda x: x[{key[1]!r}]'
            opts += ', reverse=True' if hit(DESC, q) else ''
            result = f'sorted({result}{opts})'
        elif hit(REVERSE, q):
            fn, result = 'reverse', result + '[::-1]'
        if string and not result.startswith('s['):
            result = f'"".join({result})'
        if hit(r'\b(?:sum|add up)\b|求和|之和|总和', q):
            result = f'sum({result})'
        body += 'return ' + result
    else:
        return None
    if name and name[1].isidentifier():
        body = re.sub(r'\b' + fn + r'\(', name[1] + '(', body)
        fn = name[1]
    if inputs and ',' not in arg and inputs[1].isidentifier():
        body = re.sub(r'\b' + arg + r'\b', inputs[1], body)
        arg = inputs[1]
    code = imports + f'def {fn}({arg}):\n    ' + body.replace('\n', '\n    ')
    if hit(r'one[- ]liner|一行', q) and not imports and '\n' not in body and body.startswith('return '):
        code = f'def {fn}({arg}): ' + body
    ast.parse(code)
    return code_block(code, q, why)


def solve(text: str, history: list[tuple[str, str]]) -> str | None:
    """Answer explicit data and Python requests. Return None on weak evidence."""
    if not text or len(text) > 48000:
        return None
    try:
        programming = python_task(text, history)
        if programming:
            return programming
        if not hit(ACTION + r'|几次|几个|多少|多少个|出现|长度|how often|occurrences?', text):
            return None
        if hit(r'\b(?:python|javascript|java|sql|regex|regular expression|bash|typescript|function|pandas|excel|spreadsheet formula)\b|正则表达式|离散数学|编程|代码|公式|函数', text) and not hit(BLOCK, text):
            return None
        ans = character_question(text)
        if ans:
            return ans
        q, data = split_task(text, history)
        if not data:
            q, data = inline_list(text)
        if not data:
            return None
        if not hit(ACTION + r'|几次|几个|多少|长度|how often|occurrences?', q):
            return None
        if hit(r'翻译|总结|摘要|润色|纠正|改写|解释|\b(?:summarize|translate|rewrite|explain|draft|compose|story)\b', q):
            return None
        fmt = target(q)
        if hit(r'table|json|csv|tsv|markdown|表格|列|行|按|每|各|group|rows?|columns?|sum|average|filter|sort|统计|求和|合计|筛选|排序|平均', q):
            table = rows_for(data, q)
            if table:
                return process_table(*table, q, fmt)
        return text_operation(data.strip(), q, fmt)
    except (ArithmeticError, TypeError, ValueError, IndexError, KeyError, csv.Error, SyntaxError, RecursionError):
        return None
