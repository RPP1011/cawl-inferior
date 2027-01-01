"""Cross-language probes through the public world interface, with no source execution."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from solve import Session
from source_world import RELATIONS


UPDATE_PY = """def twice(x):
    return x * 2
def update(buf, x):
    alias = buf
    if x > 0:
        alias.append(twice(x))
    return alias
"""
UPDATE_JS = """const twice = (x) => x * 2;
function update(buf, x) {
    const alias = buf;
    if (x > 0) {
        /* ℃ */ alias.push(twice(x));
    }
    return alias;
}
"""
PAIRS = {
    'alias':(UPDATE_PY,UPDATE_JS),
    'allocation':(UPDATE_PY.replace('alias = buf','alias = []'),
                  UPDATE_JS.replace('alias = buf','alias = []')),
    'write':("""def put(buf, i, n):
    buf[i] = n + 3
    return buf[i]
""","""function put(buf, i, n) {
    buf[i] = n + 3;
    return buf[i];
}"""),
    'branch':("""def choose(a, b, n):
    dest = a
    if n <= 2:
        dest = b
    else:
        dest = a
    dest.append(1)
    return dest
""","""function choose(a, b, n) {
    let dest = a;
    if (n <= 2) { dest = b; } else { dest = a; }
    dest.push(1);
    return dest;
}"""),
    'numeric':("""def affine(x, b):
    return -(x + b) * 3 - b
""","""const affine = (x, b) => -(x + b) * 3 - b;"""),
    'forward':("""def total(values):
    return add(values[0], values[1])
def add(a, b):
    return a + b
""","""function total(values) { return add(values[0], values[1]); }
function add(a, b) { return a + b; }"""),
}


def observe(suffix, text, focus=''):
    session = Session()
    session.submit({'world':{'source':{'path':'lib/ops.'+suffix,'text':text,'focus':focus}}})
    return session


def normalized(session):
    """Only discard locations. Preserve identity equality and all relationship fields."""
    identities = {}
    def clean(row):
        out = {k:v for k,v in row.items() if k not in ('line','end','column','start','stop')}
        if identity := out.get('identity'):
            out['identity'] = identities.setdefault(identity,len(identities)+1)
        return out
    return {name:[clean(row) for row in session.world.tables[name].rows] for name in RELATIONS}


class JavaScriptSourceTests(unittest.TestCase):
    def test_shared_records(self):
        for name,(py,js) in PAIRS.items():
            with self.subTest(name):
                expected = normalized(observe('py',py))
                self.assertTrue(expected['symbols'] and expected['flows'])
                self.assertEqual(expected, normalized(observe('js',js)))

    def test_queries_and_original_offsets(self):
        session = observe('js',UPDATE_JS,'update')
        found = session.submit({'text':'Select subject in constraints where kind = input'})
        self.assertEqual(found['answer'],['buf'])
        self.assertIn('/source/lib/ops.js#L5:18',found['evidence'])
        table = session.world.tables['constraints']
        self.assertEqual(table.origin,'javascript/lib/ops.js')
        row, = table.rows
        self.assertEqual(UPDATE_JS.encode()[row['start']:row['stop']],b'alias.push(twice(x))')
        self.assertEqual(session.submit({'text':'Count symbols'})['answer'],1)
        self.assertEqual(session.submit({'text':'Select callee in calls'})['answer'],
                         ['alias.append','twice'])

    def test_different_programs_remain_different(self):
        alias = normalized(observe('js',PAIRS['alias'][1]))
        fresh = normalized(observe('js',PAIRS['allocation'][1]))
        self.assertNotEqual(alias,fresh)
        self.assertEqual(alias['constraints'][0]['subject'],'buf')
        self.assertEqual(fresh['constraints'],[])
        self.assertTrue(any(row['kind']=='mutate' for row in fresh['flows']))
        # Rebinding on only one path must not prove a unique identity after the join.
        branch = normalized(observe('js',PAIRS['branch'][1]))
        mutation, = [row for row in branch['flows'] if row['kind']=='mutate']
        self.assertEqual(mutation['identity'],'')
        self.assertEqual(normalized(observe('js',PAIRS['write'][1]))['constraints'][0]['subject'],'buf')

    def test_unsupported_semantics_fail_atomically(self):
        session = observe('js',UPDATE_JS)
        before = normalized(session)
        for stmt in ('return a.push(1);', 'return a[-1];', 'a.push(1,2);', 'if (a) { return 1; }',
                     'return a == 1;', 'return a === 1;', 'return\n a;', 'let a = 3;',
                     'const v = a; v = 2;', 'return a++;', 'return g(a,a);',
                     'return f();', 'return a[0] + [];', 'return 9007199254740992;',
                     'return '+ '+'.join(['a']*2000)+';', 'return ' + '('*1200+'a'+')'*1200+';'):
            # Direct external calls are syntax only. Here g is local, with one argument.
            text = 'function g(x) { return x; } function f(a) { '+stmt+' }'
            with self.subTest(stmt=stmt[:30]), self.assertRaises(ValueError):
                session.submit({'world':{'source':{'path':'ops.js','text':text}}})
        for path in ('../outside.js','dir/tests/n.js','lib/thing_test.js','/bad.js'):
            with self.assertRaises(ValueError):
                session.submit({'world':{'source':{'path':path,'text':UPDATE_JS}}})
        self.assertEqual(normalized(session),before)

    def test_no_python_protocol_assumptions(self):
        js = 'function __repr__(value) { return value; }'
        self.assertFalse(normalized(observe('js',js))['constraints'])
        js = 'function mutate(self) { self.push(2); }'
        self.assertEqual(normalized(observe('js',js))['constraints'][0]['subject'],'self')
        with self.assertRaisesRegex(ValueError,'requires Python'):
            Session().submit({'world':{'source':{'path':'ops.js','text':js},'library':{}}})
