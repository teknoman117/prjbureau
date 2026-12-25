# The rings of pico_ring one at a time, each on two pins at once: the ring itself and its
# sixteenth.
#
# pico_ring counted a sixteenth of each ring and pico_ring_direct the rings themselves, all six
# running at once in both, and sixteen times the one was not the other: the direct counts were
# higher, by 3 % to 99 %, and all much alike (3.2 to 3.7 million in 100 ms), which the rings
# are not. Six outputs that switch at 17 to 30 MHz on six neighbouring wires to the Pico, each
# ring on its own time, are a likely reason for edges that are not the ring's; this design
# takes that away. Pins 15, 24 and 33 (the Pico) choose one ring, which alone runs while pin 6
# is 1; of the six pins, only the two of the chosen ring's pair then change, and they are not
# neighbours on the Pico (GPIO9 and 13, 11 and 14, 12 and 15).
#
# Two cases a ring. ring_single_*: does the ring run alone, at least as fast as the datasheet's
# maximum delays give (as in pico_ring: its sixteenth counted)? ring_ratio_*: is the count on
# the ring's own pin sixteen times the count of its sixteenth? If it is, the dividers take
# every edge of the ring and no other, and the Pico counts the ring edge by edge.

from util.bscancase import Case, load

ring, _ = load('pico_ring')

SELECT = [15, 24, 33]
# name: (the code on pins 15, 24, 33 (15 the lowest bit), the pin of the ring itself, the pin
#        of its sixteenth, the term of each that is this ring's, its four dividers)
SINGLE = {
    'feedback': (1, 5, 10, 'PT1', ['MC18', 'MC20', 'MC22', 'MC23']),
    'feedback_five': (2, 5, 10, 'PT2', ['MC26', 'MC28', 'MC30', 'MC31']),
    'cascade': (3, 8, 11, 'PT1', ['MC81', 'MC82', 'MC84', 'MC87']),
    'foldback': (4, 8, 11, 'PT2', ['MC89', 'MC90', 'MC92', 'MC95']),
    'pin': (5, 9, 12, 'PT1', ['MC1', 'MC2', 'MC4', 'MC7']),
    'pin_slow': (6, 9, 12, 'PT2', ['MC9', 'MC10', 'MC12', 'MC15']),
}


def chosen(d, name):
    """The signals that are all 1 when pins 15, 24 and 33 have the code of a ring."""
    code = SINGLE[name][0]
    return [('' if (code >> bit) & 1 else '!') + d.net(pin) for bit, pin in enumerate(SELECT)]


def design(d):
    nodes = ring.rings(d, gate=lambda name: chosen(d, name))
    for pin in sorted({pin for _, direct, sixteenth, _, _ in SINGLE.values()
                       for pin in (direct, sixteenth)}):
        d.macrocell(pin)
    for name, (_, direct, sixteenth, term, dividers) in SINGLE.items():
        d.term(direct, term, nodes[name], *chosen(d, name))
        d.term(sixteenth, term, ring.divided(d, nodes[name], dividers), *chosen(d, name))


def start(name):
    code, direct, sixteenth, _, _ = SINGLE[name]
    levels, kind = ring.still(name)
    return [
        ('release',),
        ('pico_drive', {ring.RUN: 0, **{pin: (code >> bit) & 1 for bit, pin in enumerate(SELECT)}}),
        ('check', levels, kind),
        ('pico_count_check', direct, ring.WINDOW, (0, 0)),
        ('pico_count_check', sixteenth, ring.WINDOW, (0, 0)),
        ('pico_drive', {ring.RUN: 1}),
    ]


def cases(name):
    _, direct, sixteenth, _, _ = SINGLE[name]
    stages = ring.RINGS[name][1]
    slowest = int(ring.WINDOW * 1000 / ring.period_ns(name) / ring.DIVIDED)
    stop = [('pico_drive', {ring.RUN: 0}), ('pico_count_check', sixteenth, ring.WINDOW, (0, 0))]
    return [
        Case(f"ring_single_{name}", f"A ring of {len(stages)} stages ({name}), the only one "
             f"that runs: does it run, and at least as fast as the datasheet's maximum delays "
             f"give (a period of {ring.period_ns(name):g} ns: {slowest} edges of its sixteenth "
             f"in 100 ms)?",
             A="yes", B="no: it does not run",
             steps=start(name) + [
                 ('pico_count', sixteenth, ring.WINDOW,
                  {'A': (slowest, 10 * slowest), 'B': (0, 0)}),
             ] + stop),
        Case(f"ring_ratio_{name}", f"The ring ({name}) on one pin and its sixteenth on another, "
             f"the only ring that runs: is the count on the ring's pin sixteen times the "
             f"other?",
             A="yes, to half a percent",
             B="no: more than that (edges on the ring's pin that the dividers do not take)",
             steps=start(name) + [
                 ('pico_count_check', sixteenth, ring.WINDOW, (slowest, 10 * slowest)),
                 ('pico_count_ratio', direct, sixteenth, ring.WINDOW,
                  {'A': (15.92, 16.08), 'B': (16.08, 1e9)}),
             ] + stop),
    ]


CASES = [case for name in SINGLE for case in cases(name)]
