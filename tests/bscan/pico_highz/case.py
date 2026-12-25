# A pad without the pin keeper: the cases of pico_keeper, and the two of pico_pins that put the
# RP2040's pull on the pad, with the device's `termination` option at high_z. See pico_keeper.

from util.bscancase import Case

KEPT = 15
TERMINATION = 'high_z'
NAME = 'highz'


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


def pulled(level, direction):
    return Case(f"{NAME}_pull_{direction}", f"With termination {TERMINATION}: a pad left at "
                f"{level}, then loaded by the Pico's pull-{direction}: does it still read "
                f"{level} half a second later?",
                A="yes", B=f"no: the pull brings it to {1 - level}",
                steps=[
                    ('release',),
                    ('pico_drive', {KEPT: level}), ('pico_drive', {KEPT: None}),
                    ('pico_check', {KEPT: level}),
                    ('pico_pull', {KEPT: direction}), ('wait', 0.5),
                    ('pico_read', {KEPT: {'A': level, 'B': 1 - level}}),
                    ('read', {KEPT: {'A': level, 'B': 1 - level}}, 'pad'),
                    ('pico_pull', {KEPT: None}),
                ])


CASES = [keeps(1), keeps(0), pulled(1, 'down'), pulled(0, 'up')]
