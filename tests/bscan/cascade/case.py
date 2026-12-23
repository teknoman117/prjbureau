# Question 5: the cascade. A macrocell with cas_mux at `sum` hands its sum to a neighbour.
#
# The fitter's combinatorial macrocell shows the complement of its sum, so a macrocell that
# receives a cascade and has no term of its own shows the complement of what it receives, and 1
# if it receives nothing. A macrocell without a pin is shown by a second one that has its
# feedback as its only term: that shows the complement of the first, the sum itself.
#
#   which neighbour   MC38 (pin 29) hands on pin 44. MC37 (pin 30) is the one before it;
#                     MC39, the one after it, is shown on pin 28 (MC40).
#   how far           MC5 (pin 11) hands on pin 44 to MC6 (pin 10), which has pin 45 as its own
#                     term and hands on too; MC7 is shown on pin 9 (MC8).
#   8 into 9          MC24 (pin 18), the eighth macrocell of block B, hands on pin 44; MC25
#                     (pin 17) is the ninth.

from util.bscancase import Case

A, B = 44, 45


def design(d):
    d.macrocell('MC38', xor_a_mux='VCC_pt2', oe_mux='GND')      # cas_mux sum: the same fuse
    d.term('MC38', 'PT1', d.net(A))
    d.macrocell('MC37')
    d.macrocell('MC39')
    d.macrocell('MC40')
    d.term('MC40', 'PT1', d.fb('MC39'))

    d.macrocell('MC5', xor_a_mux='VCC_pt2', oe_mux='GND')
    d.term('MC5', 'PT1', d.net(A))
    d.macrocell('MC6', xor_a_mux='VCC_pt2', oe_mux='GND')
    d.term('MC6', 'PT1', d.net(B))
    d.macrocell('MC7')
    d.macrocell('MC8')
    d.term('MC8', 'PT1', d.fb('MC7'))

    d.macrocell('MC24', xor_a_mux='VCC_pt2', oe_mux='GND')
    d.term('MC24', 'PT1', d.net(A))
    d.macrocell('MC25')


CASES = [
    Case('cascade_neighbour', "Which neighbour receives a macrocell's cascade: the next one "
         "(MC39 from MC38) or the one before (MC37)?",
         A="the next one", B="the one before",
         steps=[
             ('drive', {A: 0, B: 0}), ('check', {30: 1, 28: 0}),
             ('drive', {A: 1}), ('read', {30: {'A': 1, 'B': 0}, 28: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}),
         ]),
    Case('cascade_chain', "Does a macrocell that hands its sum on hand on what it receives as "
         "well (MC5 into MC6 into MC7)?",
         A="yes: the third has the sums of both", B="no: only that of the second",
         steps=[
             ('drive', {A: 0, B: 0}), ('check', {9: 0}),
             ('drive', {B: 1}), ('check', {9: 1}),
             ('drive', {A: 1, B: 0}), ('read', {9: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}),
         ]),
    Case('cascade_8_to_9', "Does the eighth macrocell of a logic block hand its sum to the ninth "
         "(MC24 into MC25)?",
         A="no", B="yes",
         steps=[
             ('drive', {A: 0, B: 0}), ('check', {17: 1}),
             ('drive', {A: 1}), ('read', {17: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}),
         ]),
]
