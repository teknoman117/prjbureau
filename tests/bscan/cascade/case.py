# Question 5: the cascade. A macrocell with cas_mux at `sum` hands its sum to a neighbour.
#
# The fitter's combinatorial macrocell shows the complement of its sum, so a macrocell that
# receives a cascade and has no term of its own shows the complement of what it receives, and 1
# if it receives nothing. A macrocell without a pin is shown by a second one that has its
# feedback as its only term: that shows the complement of the first, the sum itself.
#
#   which neighbour   MC38 (pin 29) hands on pin 44. MC37 (pin 30) is the one before it;
#                     MC39, the one after it, is shown on pin 28 (MC40).
#   how far           MC101 (pin 65) hands on pin 44 to MC102, which has pin 45 as its own
#                     term and hands on too; MC103 is shown on pin 67 (MC104). (In block A,
#                     MC5 to MC8, until 2026-12-23: its pins go to the bench's Pico now.)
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

    d.macrocell('MC101', xor_a_mux='VCC_pt2', oe_mux='GND')
    d.term('MC101', 'PT1', d.net(A))
    d.macrocell('MC102', xor_a_mux='VCC_pt2', oe_mux='GND')
    d.term('MC102', 'PT1', d.net(B))
    d.macrocell('MC103')
    d.macrocell('MC104')
    d.term('MC104', 'PT1', d.fb('MC103'))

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
         "well (MC101 into MC102 into MC103)?",
         A="yes: the third has the sums of both", B="no: only that of the second",
         steps=[
             ('drive', {A: 0, B: 0}), ('check', {67: 0}),
             ('drive', {B: 1}), ('check', {67: 1}),
             ('drive', {A: 1, B: 0}), ('read', {67: {'A': 1, 'B': 0}}),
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
