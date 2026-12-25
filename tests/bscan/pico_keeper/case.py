# The pin keeper, and what a pad does without it: this directory and pico_highz are the same
# cases under the two values of the device's `termination` option, bus_keeper here (what every
# other design of tests/bscan has) and high_z there. The I/O supply is 3.3 V.
#
# Pin 15 is a pad that the design does not use, wired to the Pico and to nothing else. The Pico
# drives it and lets go (its own pin then an input without a pull), and the level is read five
# seconds later, by the Pico and by SAMPLE. A pad with nothing on it but the two inputs keeps
# its level only as long as their leakage lets its few picofarads; a keeper holds it.
#
# pico_pins has the other half for bus_keeper: the level half a second after, and the RP2040's
# pull-down and pull-up against it.

from util.bscancase import Case

KEPT = 15
TERMINATION = 'bus_keeper'
NAME = 'keeper'


def design(d):
    d.config(termination=TERMINATION)


def keeps(level):
    return Case(f"{NAME}_keeps_{level}", f"With termination {TERMINATION}: a pad driven to "
                f"{level} and then let go by everything: does it still read {level} five "
                f"seconds later?",
                A="yes", B=f"no: it reads {1 - level}",
                steps=[
                    ('release',),
                    ('pico_drive', {KEPT: level}), ('pico_check', {KEPT: level}),
                    ('pico_drive', {KEPT: None}), ('wait', 5),
                    ('pico_read', {KEPT: {'A': level, 'B': 1 - level}}),
                    ('read', {KEPT: {'A': level, 'B': 1 - level}}, 'pad'),
                ])


CASES = [keeps(1), keeps(0)]
