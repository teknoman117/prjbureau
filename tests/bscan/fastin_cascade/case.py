# A macrocell whose register loads its pad (d_mux fast, dfast_mux pad: a fast input register)
# has its five product terms free. Can it hand their sum to the next macrocell (cas_mux sum),
# at the start of a chain and in the middle of one? And what if it is in a chain and does not
# hand on?
#
#   block C, first chain   MC37 (pin 30) hands on pin 44. MC38 (pin 29) is the input register:
#                          it has pin 45 as its own term and hands on. MC39 receives, shown on
#                          pin 28 (MC40, whose only term is MC39's feedback: the complement of
#                          the complement of what MC39 received). The register of MC38 is
#                          clocked by PT4 = pin 50; its complement is on pin 31 (MC35, whose
#                          only term is MC38's feedback, fb_mux sync).
#   block C, second chain  MC45 (pin 25) hands on pin 44. MC46 (pin 24) is an input register
#                          that does not hand on (cas_mux GND), with pin 45 as its own term;
#                          its combinatorial function goes to its feedback, shown on pin 41
#                          (MC49: the complement of the complement of its sum). MC47 would
#                          receive, shown on pin 27 (MC43).
#   block D, second chain  three macrocells that hand on, the one in the middle without a pin:
#                          MC57 (pin 36) pin 44, MC58 pin 45, MC59 (pin 35) pin 46; MC60
#                          receives, shown on pin 34 (MC61).

from util.bscancase import Case

A, B, C, K = 44, 45, 46, 50
PAD = 29                    # the pad of the input register MC38


def design(d):
    lender = dict(xor_a_mux='VCC_pt2', oe_mux='GND')        # cas_mux sum: the same fuse
    register = dict(d_mux='fast', dfast_mux='pad', oe_mux='GND')

    d.macrocell('MC37', **lender)
    d.term('MC37', 'PT1', d.net(A))
    d.macrocell('MC38', xor_a_mux='VCC_pt2', fb_mux='sync', **register)
    d.term('MC38', 'PT1', d.net(B))
    d.term('MC38', 'PT4', d.net(K))
    d.macrocell('MC39')
    d.macrocell('MC40')
    d.term('MC40', 'PT1', d.fb('MC39'))
    d.macrocell('MC35')
    d.term('MC35', 'PT1', d.fb('MC38'))

    d.macrocell('MC45', **lender)
    d.term('MC45', 'PT1', d.net(A))
    d.macrocell('MC46', **register)
    d.term('MC46', 'PT1', d.net(B))
    d.term('MC46', 'PT4', d.net(K))
    d.macrocell('MC47')
    d.macrocell('MC43')
    d.term('MC43', 'PT1', d.fb('MC47'))
    d.macrocell('MC49')
    d.term('MC49', 'PT1', d.fb('MC46'))

    d.macrocell('MC57', **lender)
    d.term('MC57', 'PT1', d.net(A))
    d.macrocell('MC58', xor_a_mux='VCC_pt2')
    d.term('MC58', 'PT1', d.net(B))
    d.macrocell('MC59', **lender)
    d.term('MC59', 'PT1', d.net(C))
    d.macrocell('MC60')
    d.macrocell('MC61')
    d.term('MC61', 'PT1', d.fb('MC60'))


START = ('drive', {A: 0, B: 0, C: 0, K: 0, PAD: 0})

CASES = [
    Case('fastin_lends', "Does a macrocell whose register loads its pad hand the sum of its "
         "product terms to the next macrocell (MC38 into MC39)?",
         A="yes", B="no: the next one receives nothing",
         steps=[
             START, ('check', {28: 0}),
             ('drive', {B: 1}), ('read', {28: {'A': 1, 'B': 0}}),
             ('drive', {B: 0}),
         ]),
    Case('fastin_passes_on', "Does such a macrocell hand on what it receives as well (MC37 "
         "into MC38 into MC39)?",
         A="yes", B="no: only its own sum",
         steps=[
             START, ('check', {28: 0}),
             ('drive', {B: 1}), ('check', {28: 1}),
             ('drive', {B: 0, A: 1}), ('read', {28: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}),
         ]),
    Case('fastin_lender_register', "Does its register load its pad all the while, whatever "
         "its product terms are?",
         A="yes", B="no: the register does not follow the pad",
         steps=[
             START, ('drive', {PAD: 1}), ('pulse', K), ('read', {31: {'A': 0, 'B': 'ANY'}}),
             ('drive', {PAD: 0, A: 1, B: 1}), ('pulse', K), ('read', {31: {'A': 1, 'B': 'SAME'}}),
             ('drive', {PAD: 1}), ('pulse', K), ('read', {31: {'A': 0, 'B': 'SAME'}}),
             ('drive', {PAD: 0, A: 0, B: 0}), ('pulse', K), ('read', {31: {'A': 1, 'B': 'SAME'}}),
         ]),
    Case('fastin_not_lending_ends_chain', "An input register in a chain that does not hand "
         "on (MC46, cas_mux GND): does the next macrocell (MC47) receive anything?",
         A="no: neither its sum nor what it received", B="yes",
         steps=[
             START, ('check', {27: 0}),
             ('drive', {A: 1}), ('read', {27: {'A': 0, 'B': 1}}),
             ('drive', {A: 0, B: 1}), ('read', {27: {'A': 0, 'B': 1}}),
             ('drive', {B: 0}),
         ]),
    Case('fastin_not_lending_receives', "Does what such a macrocell receives (from MC45) go "
         "into its own combinatorial function?",
         A="yes", B="no: its function has its own terms only",
         steps=[
             START, ('check', {41: 0}),
             ('drive', {B: 1}), ('check', {41: 1}),
             ('drive', {B: 0, A: 1}), ('read', {41: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}),
         ]),
    Case('cascade_chain_of_three', "Three macrocells that hand on, the one in the middle "
         "without a pin (MC57, MC58, MC59): does the fourth (MC60) have the sums of all three?",
         A="yes", B="no: only that of the third",
         steps=[
             START, ('check', {34: 0}),
             ('drive', {C: 1}), ('check', {34: 1}),
             ('drive', {C: 0, B: 1}), ('read', {34: {'A': 1, 'B': 0}}),
             ('drive', {B: 0, A: 1}), ('read', {34: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}),
         ]),
]
