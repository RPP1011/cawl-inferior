"""Compare Cawl with LFM2-VL-3B in paired or published-only mode."""
import argparse
import json
from pathlib import Path
import re
from statistics import mean


MANIFEST = Path(__file__).resolve().parents[1]/'benchmarks/lfm2-vl/targets.json'


def targets(manifest):
    for group in ('vision', 'language'):
        for name, details in manifest[group].items():
            yield name, {'source': 'table9', 'unit': 'percent', 'maximum': 100, **details}
    for name, group in manifest['translated'].items():
        children = []
        for lang, value in group['languages'].items():
            key = f'{name}_{lang}'
            children.append(key)
            yield key, dict(source='table16', unit='percent', maximum=100,
                            split=group.get('split'), published=value)
        yield name+'_mean', dict(source='table9', published=group['mean'], unit='percent',
                                 children=children)


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def compare(name, target, entry, published_only):
    if entry is None:
        return dict(status='missing')
    if not isinstance(entry, dict) or entry.get('unit') != target['unit']:
        raise ValueError(f'{name} requires {target["unit"]}.')
    expected = entry.get('expected')
    if type(expected) is not int or expected <= 0:
        raise ValueError(f'{name} requires a positive full split size.')
    scores = {}
    protocols = []
    for model in (('cawl',) if published_only else ('cawl', 'lfm')):
        if model not in entry:
            continue
        run = entry[model]
        if not isinstance(run, dict) or not filled(run.get('evidence')):
            raise ValueError(f'Missing {name} {model} evidence reference.')
        score, count = run.get('score'), run.get('scored')
        if type(score) not in (int, float) or not 0 <= score <= target['maximum']:
            raise ValueError(f'Invalid {name} {model} score.')
        if type(count) is not int or not 0 < count <= expected:
            raise ValueError(f'Invalid {name} {model} sample count.')
        protocol = run.get('protocol_sha256')
        if not isinstance(protocol, str) or not re.fullmatch('[0-9a-f]{64}', protocol):
            raise ValueError(f'Missing {name} {model} protocol hash.')
        protocols.append(protocol)
        scores[model] = score
    if published_only and 'cawl' not in scores:
        raise ValueError(f'Missing {name} Cawl measurement.')
    if (not filled(entry.get('split')) or target.get('split') and entry['split'] != target['split']
            or len(set(protocols)) > 1):
        return dict(status='unmatched', **scores)
    if entry.get('full_split') is not True or any(entry[m]['scored'] != expected for m in scores):
        return dict(status='partial', **scores)
    if published_only:
        return dict(status='published' if entry.get('matches_published') is True else 'diagnostic',
                    **scores)
    if len(scores) != 2:
        return dict(status='unpaired', **scores)
    return dict(status='paired', **scores)


def scorecard(data=None, *, published_only=False):
    manifest = json.loads(MANIFEST.read_text())
    specs = dict(targets(manifest))
    entries = {}
    eligible = 'published' if published_only else 'paired'
    models = ('cawl',) if published_only else ('cawl', 'lfm')
    if data is not None:
        if (not isinstance(data, dict) or data.get('baseline') != manifest['model']
                or not all(filled(data.get(m+'_revision')) for m in models)
                or not isinstance(data.get('results'), list)):
            raise ValueError('Supply the exact baseline, required revisions and a results list.')
        for entry in data['results']:
            name = entry.get('id') if isinstance(entry, dict) else None
            if not filled(name) or name not in specs or 'children' in specs[name] or name in entries:
                raise ValueError(f'Unknown, derived or repeated target {name!r}.')
            entries[name] = entry
    rows = {}
    for name, target in specs.items():
        if 'children' in target:
            children = [rows[k] for k in target['children']]
            result = dict(status='incomplete')
            if all(c['status'] == eligible for c in children):
                result = dict(status=eligible, **{k: mean(c[k] for c in children) for k in models})
        else:
            result = compare(name, target, entries.get(name), published_only)
        if result['status'] in ('paired', 'unpaired', 'published') and 'cawl' in result:
            result['over_published'] = result['cawl'] > target['published']
        if result['status'] == 'paired':
            result['over_paired'] = result['cawl'] > result['lfm']
        result['win'] = (result['status'] == eligible and result['over_published']
                         and (published_only or result['over_paired']))
        rows[name] = dict(target, **result)
    wins = sum(row['win'] for row in rows.values())
    return dict(baseline=manifest['model'], mode=eligible, wins=wins, required=len(rows), passed=wins == len(rows),
                cawl_revision=data['cawl_revision'] if data else None,
                lfm_revision=data['lfm_revision'] if data and not published_only else None,
                sources=manifest['sources'], rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', nargs='?', type=Path)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--published-only', action='store_true',
                        help='Use only published thresholds for protocol-matched Cawl runs.')
    parser.add_argument('--require-all', action='store_true', help='Exit 1 unless every check passes.')
    args = parser.parse_args()
    try:
        report = scorecard(json.loads(args.results.read_text()) if args.results else None,
                           published_only=args.published_only)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f'Comparison mode: {report["mode"]}')
        columns = {'published': 'Published', 'lfm': 'LFM run', 'cawl': 'Cawl'}
        if args.published_only:
            columns.pop('lfm')
        print(f'{"Target":18} ' + ' '.join(f'{v:>10}' for v in columns.values()) + '  Status')
        for name, row in report['rows'].items():
            scores = ' '.join(f'{row[k]:10.3f}' if k in row else ' '*9+'-' for k in columns)
            print(f'{name:18} {scores}  {"win" if row["win"] else row["status"]}')
        print(f'{report["wins"]}/{report["required"]} checks passed (including two derived means)')
    return int(args.require_all and not report['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
