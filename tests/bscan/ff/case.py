# Question 1: when does a flip-flop load, when is a latch transparent?
#
# Two macrocells with the same input (pin 44) and the same clock, a product term (PT4) that is
# pin 50: a D flip-flop (pin 41) and a D latch (pin 40), each showing its storage element on its
# pad. The input goes through PT1 as its complement, and the fitter's combinatorial macrocell
# (xor_invert off) is the complement of its sum, so that the data input is the pin's level; the
# controls show that this is so.

from util.bscancase import Case

A, K, FF, LATCH = 44, 50, 41, 40


def design(d):
    for pin, storage in ((FF, 'dff'), (LATCH, 'latch')):
        d.macrocell(pin, storage=storage, o_mux='sync')
        d.term(pin, 'PT1', '!' + d.net(A))
        d.term(pin, 'PT4', d.net(K))


CASES = [
    Case('ff_edge', "Does a flip-flop load on the rising or on the falling edge of its clock?",
         A="on the rising edge", B="on the falling edge",
         steps=[
             ('drive', {A: 1, K: 0}), ('pulse', K), ('check', {FF: 1}),     # a whole pulse loads
             ('drive', {A: 0}), ('pulse', K), ('check', {FF: 0}),
             ('drive', {A: 1}), ('drive', {K: 1}), ('read', {FF: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}), ('read', {FF: {'A': 1, 'B': 0}}),
             ('drive', {K: 0}), ('read', {FF: {'A': 1, 'B': 0}}),
         ]),
    Case('latch_level', "Is a latch transparent while its enable is 1 or while it is 0?",
         A="while it is 1", B="while it is 0",
         steps=[
             ('drive', {A: 0, K: 0}), ('pulse', K), ('check', {LATCH: 0}),  # both levels seen
             ('drive', {A: 1}), ('read', {LATCH: {'A': 0, 'B': 1}}),
             ('drive', {K: 1}), ('check', {LATCH: 1}),
             ('drive', {A: 0}), ('read', {LATCH: {'A': 0, 'B': 1}}),
             ('drive', {K: 0}),
         ]),
]
