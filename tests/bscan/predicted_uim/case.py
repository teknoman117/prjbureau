# More of what util.layout says of the interconnect positions that the database does not name
# (notes/layout.txt), put to the chip. NOT part of the default session: the designs set fuses
# that the database does not name. Run by name: python3 -m util.bscancase run predicted_uim
#
# (tests/bscan/predicted has the first two: MC88_FB at position 6 of line 24 of block A, and
# position 3 of line 36 of block A as a position without a signal.)
#
#   MC88_FB   Every feedback is selectable on five lines of a block, MC88_FB on four; the
#             analysis takes the unnamed position 6 of line 24 (blocks A to D) and of line 25
#             (E to H) for the fifth. MC88's feedback is pin 44's level (its own output is off).
#             In blocks B, C, E, F and G a macrocell has that line as its only term and shows
#             its complement: pins 22, 31, 51, 58, 63. (In D and H line 24/25 is used for the
#             position below.)
#   spare     The other 23 unnamed positions of a block the analysis takes for positions
#             without a signal. Fourteen of them, in blocks B and D (first half) and G and H
#             (second half), each read by a macrocell of its block with two terms, (not the
#             line) and pin 45, the line and pin 46, which shows the complement of its sum:
#             1 while both pins are 0, the line itself while pin 45 is 1, its complement while
#             pin 46 is 1. Read with every other pin that the case may drive at 0, and again
#             with all of them at 1 (OTHERS; pin 44 with them, so MC88's feedback too): a line
#             that had a pad's signal or that feedback would follow. Every macrocell that
#             the design does not otherwise use has pin 48 as its only term (Design.fill), so
#             its feedback is the complement of pin 48, which is among those pins: a line
#             that had one of those feedbacks would follow as well. (MC78, shown on pin 79 by
#             MC125, is one of them: the control of that.)

from util.bscancase import Case

DEFAULT = False
A, N, P, X = 44, 45, 46, 48     # pin 45 lets the complement of a line through, pin 46 the
                                # line; pin 48 is the term of the macrocells not otherwise used
FILLED, FILLED_SHOWN = 'MC78', 79
MC88_FB = {'B': 22, 'C': 31, 'E': 51, 'F': 58, 'G': 63}             # block: the pin that shows it
SPARE = {('B', 36, 7): 21, ('B', 37, 10): 20, ('B', 38, 24): 17, ('B', 39, 14): 16,
         ('D', 24, 3): 41, ('D', 36, 3): 40, ('D', 37, 11): 39,
         ('G', 36, 11): 64, ('G', 37, 7): 65, ('G', 38, 10): 67, ('G', 39, 24): 68,
         ('H', 25, 3): 73, ('H', 36, 14): 74, ('H', 38, 3): 75}

# the I/O pins that a case may drive on the bench of 2026-12-23 (twelve more went to its Pico)
IO = [22, 21, 20, 18, 17, 16, 31, 30, 29, 28, 27, 25,
      41, 40, 39, 37, 36, 35, 34, 44, 45, 46, 48, 49, 50, 51, 52, 57, 58, 60, 61,
      63, 64, 65, 67, 68, 69, 70, 73, 74, 75, 76, 77, 79, 80]
READ = set(MC88_FB.values()) | set(SPARE.values()) | {FILLED_SHOWN}
OTHERS = [pin for pin in IO if pin not in READ and pin not in (N, P)]       # pin 44 among them


def design(d):
    # the lines first, so that no other signal is put on them
    lines = {(block, 24 if block in 'ABCD' else 25, 6): None for block in MC88_FB}
    lines.update({place: None for place in SPARE})
    for block, line, position in lines:
        # the analysis: no value of the mux names this position
        mux = d.device['switches'][d.device['blocks'][block]['switches'][line]]['mux']
        erased = (1 << len(mux['fuses'])) - 1
        assert all(value != erased ^ (1 << position) for value in mux['values'].values())
        lines[block, line, position] = d.line(block, line, position=position)

    d.macrocell('MC88', oe_mux='GND')
    d.term('MC88', 'PT1', '!' + d.net(A))
    for block, pin in MC88_FB.items():
        d.macrocell(pin)
        d.term(pin, 'PT1', lines[block, 24 if block in 'ABCD' else 25, 6])
    for place, pin in SPARE.items():
        d.macrocell(pin)
        d.term(pin, 'PT1', '!' + lines[place], d.net(N))
        d.term(pin, 'PT2', lines[place], d.net(P))
    d.macrocell(FILLED_SHOWN)
    d.term(FILLED_SHOWN, 'PT1', d.fb(FILLED))
    assert FILLED in d.fill(d.net(X))


def spare_steps(pin):
    out = []
    for level in (0, 1):
        out += [
            ('drive', {N: 0, P: 0, **{other: level for other in OTHERS}}),
            ('check', {FILLED_SHOWN: level, pin: 1}),
            ('drive', {N: 1}), ('read', {pin: {'A': 0, 'B': 1}}),
            ('drive', {N: 0, P: 1}), ('read', {pin: {'A': 1, 'B': 0}}),
        ]
    out.append(('drive', {N: 0, P: 0, **{other: 0 for other in OTHERS}}))
    return out


CASES = [
    Case(f"predicted_mc88_fb_block_{block.lower()}",
         f"Is the unnamed position 6 of line {24 if block in 'ABCD' else 25} of block {block} "
         f"the feedback of MC88?",
         A="yes: the line follows it", B="no: the line does not change",
         steps=[
             ('drive', {A: 0, N: 0, P: 0}), ('read', {pin: {'A': 1, 'B': 'ANY'}}),
             ('drive', {A: 1}), ('read', {pin: {'A': 0, 'B': 'SAME'}}),
             ('drive', {A: 0}), ('read', {pin: {'A': 1, 'B': 'SAME'}}),
         ])
    for block, pin in MC88_FB.items()
] + [
    Case(f"predicted_spare_{block.lower()}_{line}_{position}",
         f"Does the unnamed position {position} of line {line} of block {block} carry "
         f"nothing (the line low, whatever the pins are)?",
         A="yes: the line is low", B="no: the line is high",
         steps=spare_steps(pin))
    for (block, line, position), pin in SPARE.items()
]
