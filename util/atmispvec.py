import os
import sys
import json
import hashlib
import argparse
import tempfile
import textwrap
from concurrent.futures import ThreadPoolExecutor

from . import atmisp, root_dir


# The vendor software's name for each operation of tests/atmisp/vectors.json (those are
# fuseconv's names).
VENDOR_OPERATION = {'identify': 'bypass', 'read': 'load'}

vectors_path = os.path.join(root_dir, 'tests', 'atmisp', 'vectors.json')


def body(data):
    """An SVF file without the two lines that differ from one writer and one run to the next:
    the first line that names the writer and the first that has the date."""
    lines, markers = [], [b'SVF file written by', b'//  Created on: ']
    for line in data.splitlines(keepends=True):
        marker = next((marker for marker in markers if marker in line), None)
        if marker is not None:
            markers.remove(marker)
            continue
        lines.append(line)
    return b''.join(lines)


def run(case):
    """What the vendor software does with a case: ('writes', digest), ('refuses', messages)."""
    operation = VENDOR_OPERATION.get(case['operation'], case['operation'])
    if case.get('secure'):
        operation += '-secure'
    jed = os.path.join(os.path.dirname(vectors_path), case['jed']) if 'jed' in case else None
    with tempfile.TemporaryDirectory() as work:
        svf = os.path.join(work, 'out.svf')
        ok, transcript = atmisp.convert(case['part'], operation, jed, svf)
        if not ok:
            return 'refuses', [line for line in transcript.splitlines()
                               if line.startswith(('MSGBOX', 'ERROR'))]
        with open(svf, 'rb') as f:
            return 'writes', hashlib.sha256(body(f.read())).hexdigest()


def arg_parser():
    parser = argparse.ArgumentParser(description=textwrap.dedent("""
    Have the vendor programming software (Atmel ATMISP 7.3, through util.atmisp) write the SVF
    file of every case of tests/atmisp/vectors.json and compare it with the case: the digest of
    the file (without its first line, which names the writer, and its second, which has the
    date) where the case says the software writes one, a refusal where it says it refuses. The
    files are not kept. This is how the digests that util/test_fuseconv_vendor.py holds
    fuseconv to were made, and how to make them again.
    """))
    parser.add_argument(
        '--update', action='store_true',
        help='write what the vendor software did into vectors.json')
    parser.add_argument(
        '-j', '--jobs', metavar='N', type=int, default=1,
        help='run N cases at a time, in containers (default: %(default)s)')
    parser.add_argument(
        'name', metavar='NAME', type=str, nargs='*',
        help='the cases to run (default: all)')
    return parser


def main():
    args = arg_parser().parse_args()
    with open(vectors_path) as f:
        cases = json.load(f)
    unknown = set(args.name) - {case['name'] for case in cases}
    if unknown:
        raise SystemExit(f"no such case: {', '.join(sorted(unknown))}")
    chosen = [case for case in cases if not args.name or case['name'] in args.name]

    differ = 0
    with ThreadPoolExecutor(max(1, args.jobs)) as executor:
        for case, (did, what) in zip(chosen, executor.map(run, chosen)):
            if case['vendor'] == 'garbage':
                # it takes the file, and what it writes is not the same from run to run
                same = did == 'writes'
            elif case['vendor'] == 'writes':
                same = (did, what) == ('writes', case['sha256'])
            else:
                same = did == 'refuses'
            print(f"{case['name']}: {'same' if same else 'DIFFERS'}: {did}" +
                  (f" {what}" if did == 'writes' else ''.join(f"\n  {m}" for m in what)),
                  flush=True)
            differ += not same
            if args.update and not same:
                case['vendor'] = did
                case.pop('sha256', None)
                if did == 'writes':
                    case['sha256'] = what
    if args.update and differ:
        with open(vectors_path, 'w') as f:
            f.write('[\n' + ',\n'.join('  ' + json.dumps(case) for case in cases) + '\n]\n')
    print(f"{len(chosen) - differ} of {len(chosen)} as recorded")
    raise SystemExit(1 if differ and not args.update else 0)


if __name__ == '__main__':
    main()
