# See patgen.py for the concept.

import os
import math
import argparse

from .fuseconv import DEVICES, read_svf


def match(patterns, zero=None, one=None):
    """Recover the fuse behind every SVF bit.

    `patterns[n]` is the SVF word map (row -> bitarray) of pattern n; `zero` and `one`, if given,
    those of the all-0 and all-1 bitstreams. Returns `(svf_to_jed, constant)`: `svf_to_jed` maps
    (row, bit) to a fuse index for every bit that copies a fuse, `constant` maps (row, bit) to 0
    or 1 for every bit that copies none (empty without `zero` and `one`: such bits then decode to
    an index like any other, 2**N - 1 for a constant 1).
    """
    n_patterns = len(patterns)
    svf_to_jed = {}
    constant = {}
    for n_block, block in patterns[0].items():
        for n_bit in range(len(block)):
            if zero is not None and one is not None:
                v0, v1 = zero[n_block][n_bit], one[n_block][n_bit]
                if v0 == v1:
                    constant[(n_block, n_bit)] = v0
                    continue
                if (v0, v1) != (0, 1):
                    raise ValueError(f"SVF bit {n_block},{n_bit} is the complement of a fuse")
            index = sum(patterns[n_pattern][n_block][n_bit] << n_pattern
                        for n_pattern in range(n_patterns))
            svf_to_jed[(n_block, n_bit)] = index
    return svf_to_jed, constant


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        'count', metavar='COUNT', type=int,
        help='match patterns for COUNT fuses')
    parser.add_argument(
        'basename', metavar='BASENAME', type=str,
        help='read patterns from BASENAME_N.svf where N is 0..log2(COUNT); also BASENAME_zero.svf '
             'and BASENAME_one.svf if both exist (see patgen.py --constants)')
    parser.add_argument(
        'jed_to_svf', metavar='JED2SVF', type=argparse.FileType('w'),
        help='write JED to SVF mapping to a CSV file JED2SVF')
    parser.add_argument(
        'svf_to_jed', metavar='SVF2JED', type=argparse.FileType('w'),
        help='write SVF to JED mapping to a CSV file SVF2JED')
    parser.add_argument(
        '-d', '--device', metavar='DEVICE', choices=tuple(DEVICES), default=None,
        help='read the SVF files with the programming protocol of DEVICE (default: AS series)')
    args = parser.parse_args()
    device = DEVICES[args.device] if args.device else None

    def read(suffix):
        with open("{}_{}.svf".format(args.basename, suffix)) as f:
            svf_bits, _ = read_svf(f, device)
        print('.', end='', flush=True)
        return svf_bits

    n_patterns = math.ceil(math.log2(args.count))
    print('reading', end='')
    patterns = [read(n_pattern) for n_pattern in range(n_patterns)]
    zero = one = None
    if all(os.path.exists("{}_{}.svf".format(args.basename, s)) for s in ('zero', 'one')):
        zero, one = read('zero'), read('one')
    print()

    svf_to_jed, constant = match(patterns, zero, one)
    jed_to_svf = {}
    for svf_index, jed_index in svf_to_jed.items():
        jed_to_svf.setdefault(jed_index, []).append(svf_index)

    args.svf_to_jed.write("SVF ROW,SVF COL,JED\n")
    for svf_index, jed_index in sorted(svf_to_jed.items()):
        args.svf_to_jed.write("{},{},{}\n".format(*svf_index, jed_index))

    args.jed_to_svf.write("JED,SVF ROW,SVF COL\n")
    for jed_index, svf_indexes in sorted(jed_to_svf.items()):
        for svf_index in svf_indexes:
            args.jed_to_svf.write("{},{},{}\n".format(jed_index, *svf_index))

    out_of_range = sum(1 for i in jed_to_svf if i >= args.count)
    print("{} SVF bits copy a fuse, {} are constant{}; {} fuses in no bit, {} in more than one{}"
          .format(len(svf_to_jed), len(constant),
                  "" if zero is not None else " (not checked: no BASENAME_zero/one)",
                  sum(1 for i in range(args.count) if i not in jed_to_svf),
                  sum(1 for i, v in jed_to_svf.items() if len(v) > 1 and i < args.count),
                  "; {} indexes beyond COUNT".format(out_of_range) if out_of_range else ""))


if __name__ == "__main__":
    main()
