# The fourth combination of a global clock mux. The mux has two fuses and the database names
# three of their four combinations (C1_PAD, C2_PAD, M128_PAD). This design gives GCLK2 the
# fourth, which no name stands for, and puts a flip-flop on it (pin 40; pin 44 its data, reset
# by PT3 = pin 48, clock enable constantly 1). Which of the three pins clocks it, if any?

from util.bscancase import Case

A, R, Q = 44, 48, 40


def design(d):
    mux = d.device['globals']['GCLK2']['mux']
    unnamed, = set(range(1 << len(mux['fuses']))) - set(mux['values'].values())
    for n, fuse in enumerate(mux['fuses']):
        d.fuses[fuse] = (unnamed >> n) & 1
    d.glob('GCLK2', invert='off')
    d.macrocell(Q, o_mux='sync', pt4_func='ce', gclk_mux='GCLK2')
    d.term(Q, 'PT1', '!' + d.net(A))
    d.term(Q, 'PT4')
    d.term(Q, 'PT3', d.net(R))


START = [('drive', {A: 0, R: 0, 55: 0, 81: 0}), ('pulse', R), ('drive', {A: 1})]

CASES = [
    Case('gclk_fourth_oscillator', "The unnamed combination of the GCLK2 mux: is the network "
         "clocked by pin 83 (the board's oscillator)?",
         A="no", B="yes",
         bridges=[2],
         steps=START + [('read', {Q: {'A': 0, 'B': 1}}), ('drive', {A: 0})]),
    Case('gclk_fourth_pin2', "The unnamed combination of the GCLK2 mux: is the network clocked "
         "by pin 2?",
         A="no", B="yes",
         bridges=[2],
         steps=START + [('check', {Q: 0}), ('pulse', 55), ('read', {Q: {'A': 0, 'B': 1}}),
                        ('drive', {A: 0})]),
    Case('gclk_fourth_pin81', "The unnamed combination of the GCLK2 mux: is the network clocked "
         "by pin 81?",
         A="no", B="yes",
         bridges=[2],
         steps=START + [('check', {Q: 0}), ('pulse', 81), ('read', {Q: {'A': 0, 'B': 1}}),
                        ('drive', {A: 0})]),
]
