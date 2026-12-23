# Question 6: d_mux at `fast` and dfast_mux at `pt2`: the register is loaded from PT2, and the
# pad has the combinatorial function. Is PT2 still a part of the sum (pt2_mux at `sum`)?
#
# MC49 (pin 41): PT1 = pin 44, PT2 = pin 45, clocked by PT4 = pin 50; its pad shows the
# complement of its sum. Its register is shown on pin 40 (MC51, whose only term is the feedback
# of MC49, with fb_mux at sync: the complement of the register).

from util.bscancase import Case

A, B, K, PAD, Q = 44, 45, 50, 41, 40


def design(d):
    d.macrocell(PAD, d_mux='fast', dfast_mux='pt2', fb_mux='sync')
    d.term(PAD, 'PT1', d.net(A))
    d.term(PAD, 'PT2', d.net(B))
    d.term(PAD, 'PT4', d.net(K))
    d.macrocell(Q)
    d.term(Q, 'PT1', d.fb(PAD))


CASES = [
    Case('fast_pt2_sum', "With the register loaded from PT2 (d_mux fast, dfast_mux pt2), is PT2 "
         "still in the sum?",
         A="yes", B="no",
         steps=[
             ('drive', {A: 0, B: 0, K: 0}), ('check', {PAD: 1}),
             ('drive', {A: 1}), ('check', {PAD: 0}),
             ('drive', {A: 0, B: 1}), ('read', {PAD: {'A': 0, 'B': 1}}),
             ('pulse', K), ('check', {Q: 0}),            # the register has PT2
             ('drive', {B: 0}), ('pulse', K), ('check', {Q: 1}),
         ]),
]
