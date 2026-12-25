# Question 9: the global clear (pin 1, bridged from pin 54), with its polarity option at `off`.
# A register (pin 41) that the global clear resets (gclr_mux at GCLR) and PT5 = pin 49 sets.

from util.bscancase import Case

INVERT = 'off'
CLEAR, S, Q = 54, 49, 41


def design(d):
    d.glob('GCLR', invert=INVERT)
    d.macrocell(Q, o_mux='sync', gclr_mux='GCLR')
    d.term(Q, 'PT5', d.net(S))


CASES = [
    Case(f"gclr_{INVERT}",
         f"The global clear with its polarity option at {INVERT}: does it reset while its pin "
         f"is 1 or while it is 0?",
         A="while it is 1", B="while it is 0",
         bridges=[1],
         steps=[
             ('drive', {CLEAR: 0, S: 0}), ('pulse', S), ('read', {Q: {'A': 1, 'B': 0}}),
             ('drive', {CLEAR: 1}), ('pulse', S), ('read', {Q: {'A': 0, 'B': 1}}),
             ('drive', {CLEAR: 0}),
         ]),
]
