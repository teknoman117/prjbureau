# The cascade at the ends of a logic block: MC16, the last macrocell of block A, hands on pin 44
# (cas_mux sum; its own output is off: its pad has the board's LED). Does MC17, the first of
# block B (pin 22), receive it? Does MC1, the first of its own block (shown on pin 12 by MC3,
# which has MC1's feedback as its only term), receive it? MC5 into MC6 (pin 10) is the control:
# a macrocell that receives shows the complement of what it receives.

from util.bscancase import Case

A = 44


def design(d):
    for lender in ('MC16', 'MC5'):
        d.macrocell(lender, xor_a_mux='VCC_pt2', oe_mux='GND')
        d.term(lender, 'PT1', d.net(A))
    d.macrocell('MC17')
    d.macrocell('MC6')
    d.macrocell('MC1')
    d.macrocell('MC3')
    d.term('MC3', 'PT1', d.fb('MC1'))


CASES = [
    Case('cascade_16_to_next_block', "Does the last macrocell of a logic block hand its sum to "
         "the first of the next block (MC16 into MC17)?",
         A="no", B="yes",
         steps=[
             ('drive', {A: 0}), ('check', {10: 1, 22: 1}),
             ('drive', {A: 1}), ('check', {10: 0}), ('read', {22: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}),
         ]),
    Case('cascade_16_to_first', "Does the last macrocell of a logic block hand its sum to the "
         "first of its own block (MC16 into MC1)?",
         A="no", B="yes",
         steps=[
             ('drive', {A: 0}), ('check', {10: 1, 12: 0}),
             ('drive', {A: 1}), ('check', {10: 0}), ('read', {12: {'A': 0, 'B': 1}}),
             ('drive', {A: 0}),
         ]),
]
