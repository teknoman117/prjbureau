# Predictions of util.layout (notes/layout.txt), put to the chip. NOT part of the default
# session: these designs set fuses that the database does not name, at places that a regularity
# of the named ones suggests. They are run by name (python3 -m util.bscancase run predicted).
#
#   d_mux / dfast_mux of a macrocell without a pin (MC2). Its register is clocked by PT4 =
#       pin 50; its sum is empty, so its combinatorial function is constantly 1 (the complement
#       of an empty sum). The predicted d_mux fuse is set to the value that is `fast` in every
#       other macrocell and the predicted dfast_mux fuse to `pt2`, with PT2 = pin 45: if the
#       prediction holds the register loads pin 45, if not it loads 1. Its feedback (fb_mux
#       sync) is shown, complemented, on pin 12 (MC3). MC5 (pin 11, shown on pin 10 by MC6) is
#       the same with the known fuses of a macrocell that has a pin: the control.
#   MC88_FB at the one unnamed position 6 of block A (line 24). MC88's feedback is pin 44's
#       level (its own output is off); MC11 (pin 8) has that line as its only term and shows
#       its complement.
#   An unnamed position that the analysis takes for one without a signal (block A, line 36,
#       position 3), and for comparison a GND0 position (line 2, position 3): MC13 (pin 6) and
#       MC8 (pin 9) each show the complement of their line. A line that carries nothing is low
#       (as GND0 is said to be): the pad then reads 1 whatever the inputs are.
#
# low_power of a macrocell without a pin has no effect that a boundary scan can see.

from util.bscancase import Case
from util.layout import macrocell_layout

DEFAULT = False
B, K, A = 45, 50, 44


def line(d, block, index, position):
    """Select `position` on line `index` of a block; the name of the switch."""
    name = d.device['blocks'][block]['switches'][index]
    fuses = d.device['switches'][name]['mux']['fuses']
    for n, fuse in enumerate(fuses):
        d.fuses[fuse] = 0 if n == position else 1
    d.switches.setdefault(block, {})[f"({index}, {position})"] = name      # in use
    return name


def term_of_line(d, macrocell, pterm, block, switch):
    first, last = d.device['macrocells'][macrocell]['pterm_ranges'][pterm]
    d.fuses[first:last] = 1
    d.fuses[first + d.device['blocks'][block]['pterm_points'][f"{switch}_P"]] = 0


def design(d):
    predicted = macrocell_layout(d.device)['predicted']
    known = d.device['macrocells']['MC5']
    # the three lines first, so that no other signal is put on them
    mc88, unnamed, gnd0 = line(d, 'A', 24, 6), line(d, 'A', 36, 3), line(d, 'A', 2, 3)

    d.macrocell('MC2', fb_mux='sync')
    d.term('MC2', 'PT2', d.net(B))
    d.term('MC2', 'PT4', d.net(K))
    d.fuses[predicted['MC2', 'd_mux'][0]] = known['d_mux']['values']['fast']
    d.fuses[predicted['MC2', 'dfast_mux'][0]] = known['dfast_mux']['values']['pt2']
    d.macrocell('MC3')
    d.term('MC3', 'PT1', d.fb('MC2'))

    d.macrocell('MC5', fb_mux='sync', d_mux='fast', dfast_mux='pt2', oe_mux='GND')
    d.term('MC5', 'PT2', d.net(B))
    d.term('MC5', 'PT4', d.net(K))
    d.macrocell('MC6')
    d.term('MC6', 'PT1', d.fb('MC5'))

    d.macrocell('MC88', oe_mux='GND')
    d.term('MC88', 'PT1', '!' + d.net(A))
    d.macrocell('MC11')
    term_of_line(d, 'MC11', 'PT1', 'A', mc88)

    d.macrocell('MC13')
    term_of_line(d, 'MC13', 'PT1', 'A', unnamed)
    d.macrocell('MC8')
    term_of_line(d, 'MC8', 'PT1', 'A', gnd0)


CASES = [
    Case('predicted_d_mux', "Are the fuses that the layout rule gives for d_mux and dfast_mux of "
         "a macrocell without a pin (MC2) those options?",
         A="yes: its register loads PT2", B="no: it loads its combinatorial function, 1",
         steps=[
             ('drive', {B: 0, K: 0, A: 0}), ('pulse', K), ('check', {10: 1}),
             ('read', {12: {'A': 1, 'B': 0}}),
             ('drive', {B: 1}), ('pulse', K), ('check', {10: 0}),
             ('read', {12: {'A': 0, 'B': 0}}),
             ('drive', {B: 0}), ('pulse', K), ('check', {10: 1}),
             ('read', {12: {'A': 1, 'B': 0}}),
         ]),
    Case('predicted_mc88_fb', "Is the unnamed position 6 of line 24 of block A the feedback of "
         "MC88?",
         A="yes: the line follows it", B="no: the line does not change",
         steps=[
             ('drive', {A: 0, B: 0, K: 0}), ('read', {8: {'A': 1, 'B': 'ANY'}}),
             ('drive', {A: 1}), ('read', {8: {'A': 0, 'B': 'SAME'}}),
             ('drive', {A: 0}), ('read', {8: {'A': 1, 'B': 'SAME'}}),
         ]),
    Case('predicted_spare', "Does the unnamed position 3 of line 36 of block A carry nothing, "
         "as a GND0 position does (the line low)?",
         A="yes: both lines are low", B="no: the unnamed one is not low",
         steps=[
             ('drive', {A: 0, B: 0, K: 0}), ('check', {9: 1}), ('read', {6: {'A': 1, 'B': 0}}),
             ('drive', {A: 1, B: 1}), ('check', {9: 1}), ('read', {6: {'A': 1, 'B': 0}}),
             ('drive', {A: 0, B: 0}),
         ]),
]
