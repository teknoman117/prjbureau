# Question 1, the clock enable: a flip-flop on a global clock (GCLK2, from the pin 2, which the
# bridge from pin 55 drives) with PT4 as its clock enable (pin 46). Does it keep its state while
# the enable is 0?

from util.bscancase import Case

A, E, CLOCK, FF = 44, 46, 55, 41


def design(d):
    d.glob('GCLK2', mux='C2_PAD', invert='off')
    d.macrocell(FF, o_mux='sync', pt4_func='ce', gclk_mux='GCLK2')
    d.term(FF, 'PT1', '!' + d.net(A))
    d.term(FF, 'PT4', d.net(E))


CASES = [
    Case('clock_enable', "Does a flip-flop load while its clock enable is 0?",
         A="no: it keeps its state", B="yes",
         bridges=[2],
         steps=[
             ('drive', {A: 1, E: 1, CLOCK: 0}), ('pulse', CLOCK), ('check', {FF: 1}),
             ('drive', {A: 0}), ('pulse', CLOCK), ('check', {FF: 0}),
             ('drive', {A: 1, E: 0}), ('pulse', CLOCK), ('read', {FF: {'A': 0, 'B': 1}}),
             ('drive', {E: 1}), ('pulse', CLOCK), ('check', {FF: 1}),
         ]),
]
