# pt4_mux at sum with pt4_func at clk: the clock of the storage element is then constantly 1
# (docs/options/logic.rst). Every macrocell that the fitter does not use is in this state, as a
# latch. What does a flip-flop do then, and what a latch?
#
# Pin 41 a flip-flop, pin 40 a latch; both with pin 44 as their data, reset by PT3 = pin 48 and
# set by PT5 = pin 49, PT4 in the sum with every fuse at 0 (constantly 0: case pterm_all_0).

from util.bscancase import Case

A, R, S, FF, LATCH = 44, 48, 49, 41, 40


def design(d):
    for pin, storage in ((FF, 'dff'), (LATCH, 'latch')):
        d.macrocell(pin, storage=storage, o_mux='sync', pt4_mux='sum', pt4_func='clk')
        d.term(pin, 'PT1', '!' + d.net(A))
        d.term(pin, 'PT3', d.net(R))
        d.term(pin, 'PT5', d.net(S))


CASES = [
    Case('clk_vcc_ff', "A flip-flop whose clock is constantly 1: does it ever load its data?",
         A="no: it keeps what reset and set make it", B="yes: it follows its data",
         steps=[
             ('drive', {A: 0, R: 0, S: 0}), ('pulse', R),
             ('drive', {A: 1}), ('read', {FF: {'A': 0, 'B': 1}}),
             ('pulse', S),
             ('drive', {A: 0}), ('read', {FF: {'A': 1, 'B': 0}}),
         ]),
    Case('clk_vcc_latch', "A latch whose clock is constantly 1: is it transparent?",
         A="yes: it follows its data", B="no: it keeps what reset and set make it",
         steps=[
             ('drive', {A: 0, R: 0, S: 0}), ('pulse', R),
             ('drive', {A: 1}), ('read', {LATCH: {'A': 1, 'B': 0}}),
             ('pulse', S),
             ('drive', {A: 0}), ('read', {LATCH: {'A': 0, 'B': 1}}),
         ]),
]
