# What util.layout says of places that the fitter never used (notes/layout.txt), put to the
# chip. NOT part of the default session: the designs set interconnect fuses that the database
# does not name, at places that a regularity of the named ones suggests. They are run by name
# (python3 -m util.bscancase run predicted).
#
#   d_mux / dfast_mux of a macrocell without a pin. The database has these options from the
#       layout rule, not from a fit (fuzzers/037-layout; the device's `derived` node), and
#       this design sets them by name. One macrocell of each class of the rule: MC2 (odd index
#       in its block, first half of the device), MC7 (even, first half), MC82 (odd, second
#       half), MC87 (even, second half). The register of each is clocked by PT4 = pin 50; its
#       sum is empty, so its combinatorial function is constantly 1 (the complement of an
#       empty sum). d_mux is `fast` and dfast_mux `pt2`, with PT2 = pin 45: if the fuses are
#       those options the register loads pin 45, if not it loads 1. Its feedback (fb_mux sync)
#       is shown, complemented, on a pin: MC2 on pin 16 (MC27), MC7 on pin 60 (MC93), MC82 on
#       pin 61 (MC94), MC87 on pin 58 (MC91). MC5 (shown on pin 18 by MC24) is the same
#       with the fuses that the fitter gave for a macrocell that has a pin: the control.
#       Until 2026-12-23 the design set the fuses of MC2 by number, from the rule; with the
#       names the fuse map of that design was the same, fuse for fuse.
#       In all of these the dfast_mux fuse has the value that the fitter left there (`pt2` is
#       the value of an unused macrocell's fuse): they show the d_mux fuse. For the dfast_mux
#       fuse, MC10 (odd index, first half; shown on pin 17 by MC25) and MC95 (even, second
#       half; shown on pin 63 by MC97) are the same with dfast_mux `pad`: if the fuse is that
#       option, the register no longer loads PT2 (what it loads from a pad that has no pin,
#       the case does not say); if not, it loads PT2 as before. MC17 (pin 22, shown on pin 21
#       by MC19) is the control: a macrocell with a pin and the same options loads its pin.
#   MC88_FB at the one unnamed position 6 of block A (line 24). MC88's feedback is pin 44's
#       level (its own output is off); MC11 (shown on pin 20) has that line as its only term and shows
#       its complement.
#   An unnamed position that the analysis takes for one without a signal (block A, line 36,
#       position 3), and for comparison a GND0 position (line 2, position 3): MC13 (shown on pin 27) and
#       MC8 (shown on pin 25) each show the complement of their line. A line that carries nothing is low
#       (as GND0 is said to be): the pad then reads 1 whatever the inputs are.
#
# low_power of a macrocell without a pin has no effect that a boundary scan can see.

from util.bscancase import Case

DEFAULT = False
B, K, A = 45, 50, 44
PINLESS = {'MC2': 16, 'MC7': 60, 'MC82': 61, 'MC87': 58}     # macrocell: the pin that shows it
FROM_PAD = {'MC10': 17, 'MC95': 63}          # the same with dfast_mux `pad`
PAD, PAD_SHOWN = 22, 21                     # the control of those: MC17, shown by MC19
# Until 2026-12-23 the pins of block A showed these: 12, 10, 5, 8, 6, 9. They go to the bench's
# Pico now, and macrocells of blocks B and C show them instead.
CONTROL_SHOWN = 18                          # MC5, the control of d_mux
LINE_MC88, LINE_UNNAMED, LINE_GND0 = 20, 27, 25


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
    # the three lines first, so that no other signal is put on them
    mc88, unnamed, gnd0 = line(d, 'A', 24, 6), line(d, 'A', 36, 3), line(d, 'A', 2, 3)

    for macrocell, shown in PINLESS.items():
        assert macrocell in d.device['derived']['macrocells']
        d.macrocell(macrocell, fb_mux='sync', d_mux='fast', dfast_mux='pt2')
        d.term(macrocell, 'PT2', d.net(B))
        d.term(macrocell, 'PT4', d.net(K))
        d.macrocell(shown)
        d.term(shown, 'PT1', d.fb(macrocell))

    for macrocell, shown in FROM_PAD.items():
        assert macrocell in d.device['derived']['macrocells']
        d.macrocell(macrocell, fb_mux='sync', d_mux='fast', dfast_mux='pad')
        d.term(macrocell, 'PT2', d.net(B))
        d.term(macrocell, 'PT4', d.net(K))
        d.macrocell(shown)
        d.term(shown, 'PT1', d.fb(macrocell))
    d.macrocell(PAD, fb_mux='sync', d_mux='fast', dfast_mux='pad', oe_mux='GND')
    d.term(PAD, 'PT2', d.net(B))
    d.term(PAD, 'PT4', d.net(K))
    d.macrocell(PAD_SHOWN)
    d.term(PAD_SHOWN, 'PT1', d.fb(d.mc(PAD)))

    d.macrocell('MC5', fb_mux='sync', d_mux='fast', dfast_mux='pt2', oe_mux='GND')
    d.term('MC5', 'PT2', d.net(B))
    d.term('MC5', 'PT4', d.net(K))
    d.macrocell(CONTROL_SHOWN)
    d.term(CONTROL_SHOWN, 'PT1', d.fb('MC5'))

    d.macrocell('MC88', oe_mux='GND')
    d.term('MC88', 'PT1', '!' + d.net(A))
    # block A has no pin that a design may drive on this bench: the macrocells that read its
    # lines are shown by macrocells of block B and C (Design.show)
    for reader, shown, switch in (('MC11', LINE_MC88, mc88), ('MC13', LINE_UNNAMED, unnamed),
                                  ('MC8', LINE_GND0, gnd0)):
        d.macrocell(reader, oe_mux='GND')
        term_of_line(d, reader, 'PT1', 'A', switch)
        d.show(reader, shown)


def d_mux(name, macrocell, of_class):
    pin = PINLESS[macrocell]
    return Case(name, "Are the fuses that the layout rule gives for d_mux and dfast_mux of "
                f"a macrocell without a pin ({macrocell}{of_class}) those options?",
                A="yes: its register loads PT2", B="no: it loads its combinatorial function, 1",
                steps=[
                    ('drive', {B: 0, K: 0, A: 0}), ('pulse', K), ('check', {CONTROL_SHOWN: 1}),
                    ('read', {pin: {'A': 1, 'B': 0}}),
                    ('drive', {B: 1}), ('pulse', K), ('check', {CONTROL_SHOWN: 0}),
                    ('read', {pin: {'A': 0, 'B': 0}}),
                    ('drive', {B: 0}), ('pulse', K), ('check', {CONTROL_SHOWN: 1}),
                    ('read', {pin: {'A': 1, 'B': 0}}),
                ])


def dfast_mux(name, macrocell, of_class):
    pin = FROM_PAD[macrocell]
    return Case(name, "Is the fuse that the layout rule gives for dfast_mux of a macrocell "
                f"without a pin ({macrocell}: {of_class}) that option?",
                A="yes: with `pad` its register no longer loads PT2",
                B="no: it loads PT2 as with `pt2`",
                steps=[
                    ('drive', {B: 0, K: 0, A: 0, PAD: 1}), ('pulse', K),
                    ('check', {PAD_SHOWN: 0}), ('read', {pin: {'A': 'ANY', 'B': 1}}),
                    ('drive', {B: 1, PAD: 0}), ('pulse', K),
                    ('check', {PAD_SHOWN: 1}), ('read', {pin: {'A': 'SAME', 'B': 0}}),
                    ('drive', {B: 0, PAD: 1}), ('pulse', K),
                    ('check', {PAD_SHOWN: 0}), ('read', {pin: {'A': 'SAME', 'B': 1}}),
                ])


CASES = [
    d_mux('predicted_d_mux', 'MC2', ''),
    d_mux('predicted_d_mux_mc7', 'MC7', ': even index in its block, first half'),
    d_mux('predicted_d_mux_mc82', 'MC82', ': odd index in its block, second half'),
    d_mux('predicted_d_mux_mc87', 'MC87', ': even index in its block, second half'),
    dfast_mux('predicted_dfast_mux_mc10', 'MC10', 'odd index in its block, first half'),
    dfast_mux('predicted_dfast_mux_mc95', 'MC95', 'even index in its block, second half'),
    Case('predicted_mc88_fb', "Is the unnamed position 6 of line 24 of block A the feedback of "
         "MC88?",
         A="yes: the line follows it", B="no: the line does not change",
         steps=[
             ('drive', {A: 0, B: 0, K: 0}), ('read', {LINE_MC88: {'A': 1, 'B': 'ANY'}}),
             ('drive', {A: 1}), ('read', {LINE_MC88: {'A': 0, 'B': 'SAME'}}),
             ('drive', {A: 0}), ('read', {LINE_MC88: {'A': 1, 'B': 'SAME'}}),
         ]),
    Case('predicted_spare', "Does the unnamed position 3 of line 36 of block A carry nothing, "
         "as a GND0 position does (the line low)?",
         A="yes: both lines are low", B="no: the unnamed one is not low",
         steps=[
             ('drive', {A: 0, B: 0, K: 0}), ('check', {LINE_GND0: 1}), ('read', {LINE_UNNAMED: {'A': 1, 'B': 0}}),
             ('drive', {A: 1, B: 1}), ('check', {LINE_GND0: 1}), ('read', {LINE_UNNAMED: {'A': 1, 'B': 0}}),
             ('drive', {A: 0, B: 0}),
         ]),
]
