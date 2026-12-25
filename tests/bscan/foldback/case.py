# The foldback: a macrocell with pt1_mux at `flb` gives the complement of its PT1 to the product
# terms of its logic block (MCn_FLB), and PT1 is then not in its sum. No case had one.
#
# All in block G. A macrocell that reads a foldback has it as its only term and shows the
# complement of its sum on its pad: the complement of the foldback.
#
#   one level        MC98 (no pin): PT1 = pin 44. MC97 (pin 63) reads its foldback.
#   two levels       MC100: PT1 = the foldback of MC98 and pin 45. MC99 (pin 64) reads the
#                    foldback of MC100: not (not pin 44 and pin 45).
#   input register   MC101 (pin 65) loads its pad into its register (d_mux fast, dfast_mux pad;
#                    clocked by PT4 = pin 50) and has PT1 = pin 44 as a foldback. MC104 (pin 67)
#                    reads the foldback; MC105 (pin 68) shows the complement of the register.
#   a lender         a macrocell that hands its sum on (xor_a_mux VCC_pt2, the fuse of cas_mux
#                    sum) with xor_b_mux at VCC_pt12: docs/options/logic.rst has its foldback as
#                    the complement of PT1 with xor_invert on, and as constantly 1 with
#                    xor_invert off, where PT1 is an input of the XOR term instead. MC102
#                    (off), read by MC107 (pin 69); MC110 (on), read by MC109 (pin 70).

from util.bscancase import Case

A, B, K = 44, 45, 50
PAD = 65


def design(d):
    d.macrocell('MC98', pt1_mux='flb')
    d.term('MC98', 'PT1', d.net(A))
    d.macrocell(63)
    d.term(63, 'PT1', 'MC98_FLB')

    d.macrocell('MC100', pt1_mux='flb', oe_mux='GND')
    d.term('MC100', 'PT1', 'MC98_FLB', d.net(B))
    d.macrocell(64)
    d.term(64, 'PT1', 'MC100_FLB')

    d.macrocell(PAD, pt1_mux='flb', d_mux='fast', dfast_mux='pad', fb_mux='sync', oe_mux='GND')
    d.term(PAD, 'PT1', d.net(A))
    d.term(PAD, 'PT4', d.net(K))
    d.macrocell(67)
    d.term(67, 'PT1', 'MC101_FLB')
    d.macrocell(68)
    d.term(68, 'PT1', d.fb(PAD))

    for host, reader, invert in (('MC102', 69, 'off'), ('MC110', 70, 'on')):
        d.macrocell(host, pt1_mux='flb', xor_a_mux='VCC_pt2', xor_invert=invert, oe_mux='GND')
        d.term(host, 'PT1', d.net(A))
        d.macrocell(reader)
        d.term(reader, 'PT1', host + '_FLB')


START = ('drive', {A: 0, B: 0, K: 0, PAD: 0})

CASES = [
    Case('foldback', "Is the foldback of a macrocell the complement of its PT1 (MC98, read by "
         "MC97)?",
         A="yes", B="no: it is PT1",
         steps=[
             START, ('read', {63: {'A': 0, 'B': 1}}),
             ('drive', {A: 1}), ('read', {63: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}), ('read', {63: {'A': 0, 'B': 1}}),
         ]),
    Case('foldback_two_levels', "Can the term of a foldback have another foldback as an input "
         "(MC100: the foldback of MC98 and pin 45)?",
         A="yes: it is the complement of (not pin 44 and pin 45)",
         B="no: the foldback reads as 1 there, and it is the complement of pin 45",
         steps=[
             START, ('read', {64: {'A': 0, 'B': 0}}),
             ('drive', {B: 1}), ('read', {64: {'A': 1, 'B': 1}}),
             ('drive', {A: 1}), ('read', {64: {'A': 0, 'B': 1}}),
             ('drive', {B: 0}), ('read', {64: {'A': 0, 'B': 0}}),
             ('drive', {A: 0}),
         ]),
    Case('foldback_of_input_register', "Does a macrocell whose register loads its pad give a "
         "foldback (MC101)?",
         A="yes: the complement of its PT1", B="no: it is constant",
         steps=[
             START, ('read', {67: {'A': 0, 'B': 'ANY'}}),
             ('drive', {A: 1}), ('read', {67: {'A': 1, 'B': 'SAME'}}),
             ('drive', {A: 0}), ('read', {67: {'A': 0, 'B': 'SAME'}}),
         ]),
    Case('foldback_input_register_loads', "Does that register load its pad all the while?",
         A="yes", B="no: the register does not follow the pad",
         steps=[
             START, ('drive', {PAD: 1}), ('pulse', K), ('read', {68: {'A': 0, 'B': 'ANY'}}),
             ('drive', {PAD: 0, A: 1}), ('pulse', K), ('read', {68: {'A': 1, 'B': 'SAME'}}),
             ('drive', {PAD: 1}), ('pulse', K), ('read', {68: {'A': 0, 'B': 'SAME'}}),
             ('drive', {PAD: 0, A: 0}), ('pulse', K), ('read', {68: {'A': 1, 'B': 'SAME'}}),
         ]),
    Case('foldback_of_lender_invert_off', "The foldback of a macrocell that hands its sum on, "
         "with xor_b_mux VCC_pt12 and xor_invert off (MC102)",
         A="constantly 1, as docs/options/logic.rst has it",
         B="the complement of PT1, as in the other rows of its table",
         steps=[
             START, ('read', {69: {'A': 0, 'B': 0}}),
             ('drive', {A: 1}), ('read', {69: {'A': 0, 'B': 1}}),
             ('drive', {A: 0}), ('read', {69: {'A': 0, 'B': 0}}),
         ]),
    Case('foldback_of_lender_invert_on', "The foldback of a macrocell that hands its sum on, "
         "with xor_b_mux VCC_pt12 and xor_invert on (MC110)",
         A="the complement of PT1, as docs/options/logic.rst has it",
         B="constantly 1",
         steps=[
             START, ('read', {70: {'A': 0, 'B': 0}}),
             ('drive', {A: 1}), ('read', {70: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}), ('read', {70: {'A': 0, 'B': 0}}),
         ]),
]
