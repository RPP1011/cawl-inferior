"""The requested language is applied only after the world selects one plan."""
import ast
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.flow.render import render
from rulelab.relational.algebra import NUMBER,seq
from rulelab.flow.binder import compile_flow
from solve import Session


class RenderTests(unittest.TestCase):
    def query(self,language,values=(2,-1,-4),intent='Is any running total negative?'):
        return Session().submit({'world':{'observe':{'data':[{'x':x} for x in values]},
            'relation':{'from':'data','fields':['x'],'goal':'flag','intent':intent,'render':language}}})

    def test_shared_selection(self):
        py,js = [self.query(name) for name in ('python','javascript')]
        self.assertIs(py['answer'],True)
        for k in ('answer','states','chosen','obligations'):
            self.assertEqual(py[k],js[k])
        ast.parse(py['python'])
        self.assertIn('itertools.accumulate',py['python'])
        self.assertIn('safe(prev + x)',js['javascript'])
        self.assertNotIn('javascript',py)
        with self.assertRaises(ValueError):
            self.query('other')
        self.assertIn('render_error',self.query('javascript',[1.5,-2]))

    def test_scope(self):
        f = compile_flow('Product of values with more than one digit from the last n items.',
                         (seq(NUMBER),NUMBER),NUMBER,('data','n'))
        js = render(f,'javascript')
        self.assertIn('n ? values.slice(-n) : []',js)
        self.assertIn('String(Math.abs(x)).length > 1',js)
        self.assertIn('safe(a * b)',js)
        ast.parse(render(f,'python'))
