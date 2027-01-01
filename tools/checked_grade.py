"""Grade paired proposals from either the replay or the fresh manifest."""
import argparse
from pathlib import Path

from checked_data import tasks
from checked_run import pairs
from causal_grade import grade,FIELDS


def main(args):
    matches=[(p if args.arm=="prior" else q) for k,p,a,q,b in pairs(args.folder,args.demo,args.followup) if k==args.key]
    pred,=matches
    row,=[r for r in tasks(FIELDS,args.demo,args.followup) if r["instance_id"]==args.key]
    grade(args.folder.resolve(),args.harness.resolve(),args.key,args.arm,args.control,
          args.crane and args.crane.resolve(),submission=(pred,row))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("harness",type=Path)
    cli.add_argument("key")
    cli.add_argument("--demo",action="store_true")
    cli.add_argument("--control",action="store_true",help="Apply only the benchmark test patch")
    cli.add_argument("--followup",action="store_true")
    cli.add_argument("--arm",choices=["prior","checked"],default="checked")
    cli.add_argument("--crane",type=Path)
    main(cli.parse_args())
