"""Rebuild the chip database: run the fuzzers of this checkout in order."""

import os
import sys
import time
import argparse
import textwrap
import subprocess

from . import root_dir


def arg_parser():
    parser = argparse.ArgumentParser(description=textwrap.dedent("""
    Rebuild database.json: run the fuzzers (fuzzers/NNN-NAME/fuzzer.py) in order, from
    000-init, which starts the database afresh. The vendor fitters run through util.runner
    (PRJBUREAU_RUNNER, PRJBUREAU_JOBS); its results are kept in cache/ when that directory
    exists, so that a rerun fits only what changed.
    """))
    parser.add_argument(
        '--from', dest='first', metavar='FUZZER',
        help='start at FUZZER (e.g. 021-goe_mux), on the database as it is')
    parser.add_argument(
        'devices', metavar='DEVICE', nargs='*',
        help='rebuild only these devices (e.g. ATF1502AS); the others stay as they are')
    return parser


def main():
    args = arg_parser().parse_args()
    fuzzers_dir = os.path.join(root_dir, 'fuzzers')
    if not os.path.isdir(fuzzers_dir):
        raise SystemExit("the fuzzers are in a checkout of prjbureau, not in the installed "
                         "package")
    names = sorted(name for name in os.listdir(fuzzers_dir)
                   if os.path.exists(os.path.join(fuzzers_dir, name, 'fuzzer.py')))
    if args.first is not None:
        if args.first not in names:
            raise SystemExit(f"no fuzzer {args.first}: {', '.join(names)}")
        names = names[names.index(args.first):]

    from . import database
    known = list(database.load())
    unknown = [device for device in args.devices if device not in known]
    if unknown:
        raise SystemExit(f"no device {', '.join(unknown)} in the database: {', '.join(known)}")

    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join(
        path for path in (root_dir, os.environ.get('PYTHONPATH')) if path)
    if args.devices:
        env['PRJBUREAU_DEVICES'] = ','.join(args.devices)
    for name in names:
        print(f"== {name} {time.strftime('%H:%M:%S')}", file=sys.stderr, flush=True)
        result = subprocess.run([sys.executable, os.path.join(fuzzers_dir, name, 'fuzzer.py')],
                                cwd=root_dir, env=env)
        if result.returncode != 0:
            raise SystemExit(f"{name} failed (status {result.returncode})")


if __name__ == '__main__':
    main()
