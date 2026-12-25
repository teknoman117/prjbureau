# The values of the global output enable muxes that are the feedback of a macrocell of a JTAG
# pin: MC112_FB and MC32_FB on GOE1, MC48_FB and MC96_FB on GOE6. The database has them from
# a chip (its `measured` node): tests/bscan/goe_survey gave those four macrocells a code and
# saw the outputs follow it. A case of this directory does not touch those macrocells (their
# product terms are the fitter's, and no design of the cases changes them), so it cannot move
# the feedback: it sets the value by name and reads that the output is then always enabled,
# which is what the feedback of such a macrocell as the fitter leaves it gives (constantly 1:
# xor_a_mux VCC_pt2, xor_b_mux VCC_pt12, xor_invert on). That is in keeping with the name and
# does not show it; the survey does. goe_jtag_fb1 and goe_jtag_fb2 differ in the line
# `SOURCES = ...` only.
#
# Outputs on pins 63 (GOE1) and 80 (GOE6); pin 68, enabled by GOE2 at GND0, is the control that
# an output on a network without a signal is not enabled, pin 64 (its own PT5 = pin 44) the
# control that the reading moves at all.

from util.bscancase import Case

ROUNDS = {1: {'GOE1': 'MC112_FB', 'GOE6': 'MC48_FB'}, 2: {'GOE1': 'MC32_FB', 'GOE6': 'MC96_FB'}}
SOURCES = ROUNDS[1]
OUTPUT = {'GOE1': 63, 'GOE6': 80}
A, CONTROL, GROUND = 44, 64, 68


def design(d):
    for network, signal in SOURCES.items():
        assert signal in d.device['measured']['globals'][network]['mux']
        d.glob(network, mux=signal, invert='off')
        d.macrocell(OUTPUT[network], oe_mux=network)
    d.glob('GOE2', mux='GND0', invert='off')
    d.macrocell(GROUND, oe_mux='GOE2')
    d.macrocell(CONTROL, pt5_func='oe')
    d.term(CONTROL, 'PT5', d.net(A))


CASES = [
    Case(f"{network.lower()}_{signal.lower()}_untouched",
         f"{network} with its mux at {signal}, that macrocell left as the fitter left it: is an "
         f"output that the network enables enabled?",
         A="always: the feedback of such a macrocell is 1", B="never",
         steps=[
             ('drive', {A: 0}), ('check', {CONTROL: 0, GROUND: 0}, 'enable'),
             ('read', {OUTPUT[network]: {'A': 1, 'B': 0}}, 'enable'),
             ('drive', {A: 1}), ('check', {CONTROL: 1, GROUND: 0}, 'enable'),
             ('read', {OUTPUT[network]: {'A': 1, 'B': 0}}, 'enable'),
             ('drive', {A: 0}),
         ])
    for network, signal in SOURCES.items()
]
