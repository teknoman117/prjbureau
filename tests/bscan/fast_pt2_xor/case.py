# d_mux at fast and dfast_mux at pt2 together with pt2_mux at xor: PT2 is asked for twice, as
# the register's input and as the XOR term's second input. What does each get?
#
# MC49 (pin 41): PT1 = pin 44 (the sum), PT2 = pin 45, clocked by PT4 = pin 50, xor_a_mux sum,
# xor_b_mux VCC_pt12, xor_invert off: its pad shows the sum xor y2. Its register is shown,
# complemented, on pin 40 (MC51, whose only term is the feedback of MC49, fb_mux sync).

from util.bscancase import Case

A, B, K, PAD, Q = 44, 45, 50, 41, 40


def design(d):
    d.macrocell(PAD, d_mux='fast', dfast_mux='pt2', pt2_mux='xor', fb_mux='sync')
    d.term(PAD, 'PT1', d.net(A))
    d.term(PAD, 'PT2', d.net(B))
    d.term(PAD, 'PT4', d.net(K))
    d.macrocell(Q)
    d.term(Q, 'PT1', d.fb(PAD))


CASES = [
    Case('fast_pt2_xor_term', "With PT2 the register's fast input and pt2_mux at xor: is the "
         "XOR term's second input PT2, or constantly 1 as it is with pt2_mux at sum?",
         A="PT2: the pad is the sum xor PT2", B="constantly 1: the pad is the complement of the sum",
         steps=[
             ('drive', {A: 0, B: 0, K: 0}), ('read', {PAD: {'A': 0, 'B': 1}}),
             ('drive', {A: 1}), ('read', {PAD: {'A': 1, 'B': 0}}),
             ('drive', {B: 1}), ('read', {PAD: {'A': 0, 'B': 0}}),
             ('drive', {A: 0}), ('read', {PAD: {'A': 1, 'B': 1}}),
             ('drive', {B: 0}),
         ]),
    Case('fast_pt2_xor_register', "With PT2 the register's fast input and pt2_mux at xor: does "
         "the register load PT2?",
         A="yes", B="no",
         steps=[
             ('drive', {A: 1, B: 1, K: 0}), ('pulse', K), ('read', {Q: {'A': 0, 'B': 1}}),
             ('drive', {B: 0}), ('pulse', K), ('read', {Q: {'A': 1, 'B': 'ANY'}}),
             ('drive', {A: 0}),
         ]),
]
