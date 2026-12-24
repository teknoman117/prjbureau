# A register whose input is the XOR term with its own output in it (xor_b_mux at ff_qn), under
# every setting of pt1_mux, pt2_mux, xor_a_mux (the fuse of cas_mux) and xor_invert: sixteen
# macrocells. The case `tff` has one of them.
#
# Each has PT1 = pin 44 and PT2 = pin 45, is clocked by PT4 = pin 50 and reset by PT3 = pin 48,
# and shows its register on its pad (o_mux sync). docs/options/logic.rst gives the register's
# input as XT.A xor not-Q, complemented where xor_invert is on, with XT.A the sum term
# (xor_a_mux sum) or y2 (VCC_pt2: PT2 where pt2_mux is xor, else 1). So the register toggles
# at a clock edge while XT.A is 1 with xor_invert on, and while XT.A is 0 with it off.
#
# The two outcomes: A, as that table gives it; B, the complement of it (the table as it read
# before the cases xor_sum and xor_flb: without the complement for xor_invert on, and so with
# the two values of xor_invert the other way round).

import itertools

from util.bscancase import Case

A, B, K, R = 44, 45, 50, 48
# (pins 22 and 21 where this had 33 and 24 until 2026-12-23: those two go to the bench's Pico)
PADS = [41, 40, 39, 37, 36, 35, 34, 22, 31, 30, 29, 28, 27, 25, 21, 63]
COMBINATIONS = list(itertools.product(('sum', 'flb'), ('sum', 'xor'), ('sum', 'VCC_pt2'),
                                      ('off', 'on')))
INPUTS = [(0, 0), (0, 0), (1, 0), (1, 0), (0, 1), (0, 1), (1, 1), (1, 1), (0, 0)]


def design(d):
    used = {d.mc(pin) for pin in PADS}
    for pin, (pt1_mux, pt2_mux, xor_a_mux, xor_invert) in zip(PADS, COMBINATIONS):
        name = d.macrocell(pin, o_mux='sync', pt1_mux=pt1_mux, pt2_mux=pt2_mux,
                           xor_a_mux=xor_a_mux, xor_b_mux='ff_qn', xor_invert=xor_invert)
        d.term(pin, 'PT1', d.net(A))
        d.term(pin, 'PT2', d.net(B))
        d.term(pin, 'PT4', d.net(K))
        d.term(pin, 'PT3', d.net(R))
        if xor_a_mux == 'VCC_pt2':
            # it hands its sum on (cas_mux sum): not into another of the sixteen
            macrocells = d.device['blocks'][d.device['macrocells'][name]['block']]['macrocells']
            index = macrocells.index(name)
            assert index % 8 == 7 or macrocells[index + 1] not in used, name


def xt_a(pt1_mux, pt2_mux, xor_a_mux, a, b):
    st = (a if pt1_mux == 'sum' else 0) | (b if pt2_mux == 'sum' else 0)
    y2 = b if pt2_mux == 'xor' else 1
    return st if xor_a_mux == 'sum' else y2


def next_state(combination, a, b, q):
    """The register's input as docs/options/logic.rst has it."""
    pt1_mux, pt2_mux, xor_a_mux, xor_invert = combination
    value = xt_a(pt1_mux, pt2_mux, xor_a_mux, a, b) ^ (1 - q)
    return value if xor_invert == 'off' else 1 - value


def what(combination):
    pt1_mux, pt2_mux, xor_a_mux, xor_invert = combination
    if xor_a_mux == 'VCC_pt2':
        term = "PT2" if pt2_mux == 'xor' else None
    else:
        terms = [name for name, mux in (("PT1", pt1_mux), ("PT2", pt2_mux)) if mux == 'sum']
        term = " or ".join(terms) if terms else 0
    if term is None or term == 0:
        constant = 1 if term is None else 0
        return "it toggles at every clock edge" if (constant == 1) == (xor_invert == 'on') \
            else "it keeps its state"
    return f"it toggles while {term} is {1 if xor_invert == 'on' else 0}"


def steps(pin, combination):
    out = [('drive', {A: 0, B: 0, K: 0, R: 0}), ('pulse', R), ('check', {pin: 0})]
    q_a = q_b = 0
    for a, b in INPUTS:
        q_a = next_state(combination, a, b, q_a)
        q_b = 1 - next_state(combination, a, b, q_b)
        out += [('drive', {A: a, B: b}), ('pulse', K), ('read', {pin: {'A': q_a, 'B': q_b}})]
    return out


CASES = [
    Case(f"tff_{'_'.join(combination)}",
         f"The register with xor_b_mux ff_qn, pt1_mux {combination[0]}, pt2_mux "
         f"{combination[1]}, xor_a_mux {combination[2]}, xor_invert {combination[3]}",
         A=f"as docs/options/logic.rst gives it: {what(combination)}",
         B="the complement of that at every clock edge",
         steps=steps(pin, combination))
    for pin, combination in zip(PADS, COMBINATIONS)
]
