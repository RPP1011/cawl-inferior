"""Show which programs a word rule changes, without saving it.

Read one rule or a list of rules as JSON from a file or standard input. A rule
with an existing id replaces it. Use --remove to withhold rules, and --text to
inspect sentences beyond the stored demonstrations.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rulelab.language.word_rules import difference, lexicon


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('rules',nargs='?',help='JSON file, or - for standard input.')
    parser.add_argument('--remove',action='append',default=[],metavar='ID')
    parser.add_argument('--text',action='append',default=[])
    args = parser.parse_args()
    if not args.rules and not args.remove:
        parser.error('Supply rules or --remove.')
    data = [] if not args.rules else json.loads(sys.stdin.read() if args.rules=='-' else Path(args.rules).read_text())
    try:
        report = difference(lexicon(),lexicon().revise(data if isinstance(data,list) else [data],args.remove),args.text)
    except (ValueError,KeyError,TypeError) as exc:
        parser.error(f'Invalid rule: {exc}')
    for row in report['changed']:
        print(row['text'])
        for mark,key in (('-','lost'),('+','gained'),('=','kept')):
            for program in row[key]:
                print(f'  {mark} {program}')
    for row in report['broken']:
        print(f"broken {row['rule']}: {row['text']}")
    print(f"{len(report['changed'])} texts changed, {len(report['broken'])} demonstrations broken")
    sys.exit(bool(report['broken']))
