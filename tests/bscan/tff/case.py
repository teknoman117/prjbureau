# Question 4, the register: a flip-flop whose input is the XOR of its sum and its own output
# (xor_b_mux at ff_qn): is it a T flip-flop, and for which value of xor_invert?
#
# Two macrocells with PT1 = pin 44 in the sum, clocked by PT4 = pin 50, reset by PT3 = pin 48,
# each showing its register: pin 41 with xor_invert on, pin 40 with it off.

from util.bscancase import Case

T, K, R, ON, OFF = 44, 50, 48, 41, 40


def design(d):
    for pin, invert in ((ON, 'on'), (OFF, 'off')):
        d.macrocell(pin, o_mux='sync', xor_b_mux='ff_qn', xor_invert=invert)
        d.term(pin, 'PT1', d.net(T))
        d.term(pin, 'PT4', d.net(K))
        d.term(pin, 'PT3', d.net(R))


CASES = [
    Case('tff', "With xor_b_mux at ff_qn, which value of xor_invert makes the register toggle "
         "while the sum is 1 and keep its state while it is 0 (a T flip-flop)?",
         A="on (notes/xor.txt: the input is then the complement of sum xor not-Q); with off "
           "it toggles while the sum is 0",
         B="neither: with on it toggles while the sum is 0 as well (docs/options/logic.rst as "
           "it reads)",
         steps=[
             ('drive', {T: 0, K: 0, R: 0}), ('pulse', R), ('check', {ON: 0, OFF: 0}),
             ('drive', {T: 1}), ('pulse', K), ('read', {ON: {'A': 1, 'B': 0}}), ('check', {OFF: 0}),
             ('pulse', K), ('read', {ON: {'A': 0, 'B': 0}}), ('check', {OFF: 0}),
             ('pulse', K), ('read', {ON: {'A': 1, 'B': 0}}), ('check', {OFF: 0}),
             ('drive', {T: 0}), ('pulse', K), ('read', {ON: {'A': 1, 'B': 1}}), ('check', {OFF: 1}),
         ]),
]
