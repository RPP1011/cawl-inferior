"""The installed and source commands share one line protocol."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]


class AgentCLI(unittest.TestCase):
    def test_trace_plan_preserves_replies_and_session(self):
        payload = '\n'.join([
            '{"teach":[["dax","R"],["zup","B"],["dax twice","R R"]]}',
            '{"run":"zup twice"}',
            'malformed',
            '{"run":"dax twice"}',
            '{"text":"4 + 5"}',
        ])

        def run(*args):
            with tempfile.TemporaryDirectory() as tmp:
                proc = subprocess.run([sys.executable, '-BS', str(ROOT/'src/solve.py'), *args],
                                      cwd=tmp, input=payload, text=True, capture_output=True, check=True)
            return [json.loads(line) for line in proc.stdout.splitlines()]

        trace = run('--trace-plan')
        self.assertEqual([row['response'] for row in trace], run())
        self.assertEqual(trace[1]['response']['answer'], 'B B')
        self.assertIn('error', trace[2]['response'])
        self.assertEqual(trace[2]['plan'], [])
        self.assertEqual(trace[3]['response']['answer'], 'R R')
        self.assertEqual([step['op'] for step in trace[4]['plan']], ['bind', 'resolve'])

    def test_wheel_covers_runtime_packages_and_lesson_files(self):
        metadata = tomllib.loads((ROOT/'pyproject.toml').read_text())
        config = metadata['tool']['setuptools']
        root = ROOT/'src'
        for folder in {p.parent for p in root.rglob('__init__.py')}:
            package = '.'.join(('cawl._runtime', *folder.relative_to(root).parts))
            self.assertIn(package, config['packages'])
        self.assertFalse(config['include-package-data'])
        self.assertIn('*.json', config['package-data']['*'])
        self.assertIn('catalog_words.tsv', config['package-data']['cawl._runtime'])
