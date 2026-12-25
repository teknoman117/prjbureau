# The value GND0 of the global output enable muxes, with the networks' polarity option at
# `INVERT`. The database has the value from a chip (its `measured` node: tests/bscan/goe_survey
# read each network's one position that never enables, with the option off and on); here it is
# set by name. goe_gnd0_off and goe_gnd0_on differ in the line `INVERT = ...` only.
#
# An output for each network (pins 63, 68, 70, 75, 79, 80, for GOE1 to GOE6), enabled by it
# alone. What is read is each output's control cell, with pin 44 at 0 and at 1 (it is in no
# term: nothing should change). The control is pin 64, enabled by its own PT5 = pin 44.

from util.bscancase import Case

INVERT = 'off'
OUTPUT = {'GOE1': 63, 'GOE2': 68, 'GOE3': 70, 'GOE4': 75, 'GOE5': 79, 'GOE6': 80}
A, CONTROL = 44, 64


def design(d):
    for network, pin in OUTPUT.items():
        assert 'GND0' in d.device['measured']['globals'][network]['mux']
        d.glob(network, mux='GND0', invert=INVERT)
        d.macrocell(pin, oe_mux=network)
    d.macrocell(CONTROL, pt5_func='oe')
    d.term(CONTROL, 'PT5', d.net(A))


ENABLED = 1 if INVERT == 'on' else 0

CASES = [
    Case(f"{network.lower()}_gnd0_{INVERT}",
         f"{network} with its mux at GND0 and its polarity option {INVERT}: is an output that it "
         f"enables enabled?",
         A="always" if ENABLED else "never", B="never" if ENABLED else "always",
         steps=[
             ('drive', {A: 0}), ('check', {CONTROL: 0}, 'enable'),
             ('read', {pin: {'A': ENABLED, 'B': 1 - ENABLED}}, 'enable'),
             ('drive', {A: 1}), ('check', {CONTROL: 1}, 'enable'),
             ('read', {pin: {'A': ENABLED, 'B': 1 - ENABLED}}, 'enable'),
             ('drive', {A: 0}),
         ])
    for network, pin in OUTPUT.items()
]
