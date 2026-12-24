# Question 4: the XOR term, for every combination of pt2_mux, xor_a_mux (the fuse of cas_mux),
# xor_b_mux and xor_invert, with pt1_mux at `flb`.
#
# Sixteen macrocells, one for each combination, all with PT1 = pin 44, PT2 = pin 45 and
# PT4 = pin 46 (in the sum), their registers reset by PT3 = pin 48 and set by PT5 = pin 49 (for
# the combinations in which the register comes back into the XOR term), each showing its
# combinatorial function on its pad. Every pad is read for the eight input values, with the
# register at 0 and at 1.
#
# The two outcomes are the two descriptions that this repository has:
#   A  docs/options/logic.rst as it reads: the pad is XT.A xor XT.B, with the table's entries
#   B  notes/xor.txt, measured on an ATF1502AS in 2020: the same, but complemented where
#      xor_invert is on
# They say the same for xor_invert off.

import itertools

from util.bscancase import Case

PT1_MUX = 'flb'
A, B, C, R, S = 44, 45, 46, 48, 49
# (pins 22 and 21 where this had 33 and 24 until 2026-12-23: those two go to the bench's Pico)
PADS = [41, 40, 39, 37, 36, 35, 34, 22, 31, 30, 29, 28, 27, 25, 21, 63]
COMBINATIONS = list(itertools.product(('sum', 'xor'), ('sum', 'VCC_pt2'),
                                      ('VCC_pt12', 'ff_qn'), ('off', 'on')))


def design(d):
    for pin, (pt2_mux, xor_a_mux, xor_b_mux, xor_invert) in zip(PADS, COMBINATIONS):
        d.macrocell(pin, pt1_mux=PT1_MUX, pt2_mux=pt2_mux, pt4_mux='sum', xor_a_mux=xor_a_mux,
                    xor_b_mux=xor_b_mux, xor_invert=xor_invert)
        d.term(pin, 'PT1', d.net(A))
        d.term(pin, 'PT2', d.net(B))
        d.term(pin, 'PT4', d.net(C))
        d.term(pin, 'PT3', d.net(R))
        d.term(pin, 'PT5', d.net(S))


def table(pt2_mux, xor_a_mux, xor_b_mux, xor_invert, a, b, c, q):
    """The pad as docs/options/logic.rst has it."""
    st = (a if PT1_MUX == 'sum' else 0) | (b if pt2_mux == 'sum' else 0) | c
    y1 = a if PT1_MUX == 'flb' else 1
    y2 = b if pt2_mux == 'xor' else 1
    xt_a = st if xor_a_mux == 'sum' else y2
    if xor_b_mux == 'ff_qn':
        xt_b = 1 - q
    elif xor_invert == 'on':
        xt_b = 1
    else:
        xt_b = y2 if xor_a_mux == 'sum' else y1
    return xt_a ^ xt_b


def notes(pt2_mux, xor_a_mux, xor_b_mux, xor_invert, a, b, c, q):
    """The pad as notes/xor.txt has it."""
    value = table(pt2_mux, xor_a_mux, xor_b_mux, xor_invert, a, b, c, q)
    return value if xor_invert == 'off' else 1 - value


def steps(pin, combination):
    out = [('drive', {A: 0, B: 0, C: 0, R: 0, S: 0})]
    for q in (0, 1):
        out.append(('pulse', S if q else R))
        for a, b, c in itertools.product((0, 1), repeat=3):
            out.append(('drive', {A: a, B: b, C: c}))
            out.append(('read', {pin: {'A': table(*combination, a, b, c, q),
                                       'B': notes(*combination, a, b, c, q)}}))
    return out


CASES = [
    Case(f"xor_{PT1_MUX}_{'_'.join(combination)}",
         f"The XOR term with pt1_mux {PT1_MUX}, pt2_mux {combination[0]}, xor_a_mux "
         f"{combination[1]}, xor_b_mux {combination[2]}, xor_invert {combination[3]}",
         A="as the table of docs/options/logic.rst reads",
         B="as notes/xor.txt has it (complemented where xor_invert is on)",
         steps=steps(pin, combination))
    for pin, combination in zip(PADS, COMBINATIONS)
]
