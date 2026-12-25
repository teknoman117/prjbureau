# The fuse map that every case starts from: tests/bscan/base.jed, the vendor fitter's fit of
#
#     OUT = A + B + C         (A, B, C on pins 44, 46, 48; OUT on pin 45; the JTAG pins kept)
#
# for the ATF1508AS in PLCC84, written by this repository's JED writer. A case changes the
# macrocells it uses (util/bscancase.py) and leaves the rest as the fitter left them: every other
# output off, every other product term off. The macrocell of OUT is also the pattern that the
# cases' macrocells are made from: what the fitter sets for a combinatorial output.
#
# To build it again (it needs the vendor fitter: docs/fitter.rst):
#
#     python3 tests/bscan/base.py

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

from util import toolchain
from util.fuseconv import write_jed


if __name__ == '__main__':
    fuses = toolchain.run(
        "module top(input A, B, C, output OUT); OR3 o(A, B, C, OUT); endmodule",
        {'A': '44', 'B': '46', 'C': '48', 'OUT': '45'},
        "ATF1508AS-PLCC84",
        strategy={'JTAG': 'on'})
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'base.jed'), 'w') as f:
        write_jed(f, fuses, comment="tests/bscan/base.py")
