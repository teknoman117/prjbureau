# Suppose we have N fuses. Let's write log2(N) JED bitstreams that look like, in N=8 case:
#
#   01010101
#   00110011
#   00001111
#
# If we look at it in "time domain" (top to bottom) then one could imagine every bit transmitting
# its own position in the bitstream in straight binary. If, then, we rearrange the bits using
# an unknown but fixed permutation and put them in the SVF file, we can determine the position of
# every bit by once again looking at it in "time domain".
#
# A bit of the SVF file that does not copy any fuse looks the same in every pattern. With
# --constants two more bitstreams are written, all 0 (BASENAME_zero) and all 1 (BASENAME_one),
# which tell such a constant bit from one that copies fuse 0 or fuse 2**N - 1.

import math
import argparse
from bitarray import bitarray

from .fuseconv import write_jed


def patterns(count):
    """Yield (suffix, fuses) for every pattern bitstream of COUNT fuses."""
    n_patterns = math.ceil(math.log2(count))
    for n_pattern in range(n_patterns):
        fuses = bitarray(count)
        for n_fuse in range(count):
            fuses[n_fuse] = (n_fuse >> n_pattern) & 1
        yield str(n_pattern), fuses


def constants(count):
    """Yield (suffix, fuses) for the all-0 and all-1 bitstreams."""
    for suffix, value in (('zero', 0), ('one', 1)):
        fuses = bitarray(count)
        fuses.setall(value)
        yield suffix, fuses


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        'count', metavar='COUNT', type=int,
        help='generate patterns for COUNT fuses')
    parser.add_argument(
        'basename', metavar='BASENAME', type=str,
        help='write patterns to BASENAME_N.jed where N is 0..log2(COUNT)')
    parser.add_argument(
        '--constants', action='store_true',
        help='also write BASENAME_zero.jed and BASENAME_one.jed')
    args = parser.parse_args()

    streams = list(patterns(args.count))
    if args.constants:
        streams += list(constants(args.count))
    for suffix, fuses in streams:
        with open("{}_{}.jed".format(args.basename, suffix), "w") as f:
            write_jed(f, fuses, comment="")


if __name__ == "__main__":
    main()
