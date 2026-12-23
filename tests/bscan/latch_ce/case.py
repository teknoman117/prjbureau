# A latch with a clock enable: storage latch on a global clock (GCLK2, from pin 2, bridged
# from pin 55), with PT4 = pin 46 as its clock enable and pin 44 as its data. With the enable
# at 0, is the latch closed while its clock is 1?

from util.bscancase import Case

A, E, CLOCK, Q = 44, 46, 55, 41


def design(d):
    d.glob('GCLK2', mux='C2_PAD', invert='off')
    d.macrocell(Q, storage='latch', o_mux='sync', pt4_func='ce', gclk_mux='GCLK2')
    d.term(Q, 'PT1', '!' + d.net(A))
    d.term(Q, 'PT4', d.net(E))


CASES = [
    Case('latch_clock_enable', "A latch whose clock enable is 0: is it closed while its clock "
         "is 1?",
         A="yes: it keeps its state", B="no: it is transparent as with the enable at 1",
         bridges=[2],
         steps=[
             ('drive', {A: 0, E: 1, CLOCK: 0}), ('drive', {CLOCK: 1}),
             ('drive', {A: 1}), ('check', {Q: 1}),          # transparent with the enable at 1
             ('drive', {A: 0}), ('check', {Q: 0}),
             ('drive', {CLOCK: 0}), ('drive', {E: 0}), ('drive', {CLOCK: 1}),
             ('drive', {A: 1}), ('read', {Q: {'A': 0, 'B': 1}}),
             ('drive', {CLOCK: 0}), ('drive', {E: 1}), ('drive', {CLOCK: 1}), ('check', {Q: 1}),
             ('drive', {CLOCK: 0}),
         ]),
]
