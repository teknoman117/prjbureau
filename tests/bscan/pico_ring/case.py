# Ring oscillators, counted by the bench's Pico: the first look at a delay of this chip, and the
# first check of timing.json against one. Each ring is an odd number of inverting stages of one
# kind in a loop, so its period is twice the number of stages times the delay of a stage. A
# stage of each kind is, in the parameters of the datasheet's timing model (docs/timing.rst):
#
#   feedback    a macrocell's feedback through the interconnect and one product term into the
#               next macrocell (three stages, and five in a second ring):
#                                              tUIM + tLAD + tCOMB
#   cascade     the same, the product term in a macrocell that hands its sum to the next one:
#                                              tUIM + tLAD + tPEXP + tCOMB
#   foldback    the same through a foldback term and then a product term:
#                                              tUIM + tSEXP + tLAD + tCOMB
#   pin         out of an output buffer, into the same pin's pad, and through a product term to
#               the next output, slew_rate fast:
#                                              tIO + tUIM + tLAD + tCOMB + tOD2
#   pin_slow    the same with slew_rate slow, as the fitter's outputs have it:
#                                              tIO + tUIM + tLAD + tCOMB + tOD3
#
# Pin 6, driven by the Pico, lets every ring run (it is in one product term of each); at 0 they
# stand still, each stage the complement of the one before, which the boundary register reads
# (every stage's output is on a macrocell that has a pin): the control of each case. A ring is
# too fast for the Pico's counter, so each clocks four T flip-flops in a row (each the clock of
# the next, PT4), and the last is on a pin of the Pico: a sixteenth of the ring. The Pico
# counts its edges in 100 ms.
#
# The two outcomes: A, the ring runs, at least as fast as the datasheet's maximum delays for
# this part's speed grade allow (the ATF1508AS-10 of the bench; timing.json) and at most ten
# times that; B, it does not run. What is recorded is the count: docs/timing.rst has the
# periods that follow, beside the table's.
#
# The ring of five stages is there for the dividers: if the first T flip-flop lost edges of a
# ring of three, the two feedback rings would not be 5 to 3.

from util import timing
from util.bscancase import Case

RUN = 6
WINDOW = 100_000
DIVIDED = 16
# the datasheet whose table the outcomes were written from (timing.json has a later revision of
# it since, with other numbers for the output buffer at this grade: docs/timing.rst)
PART, GRADE, REVISION = 'ATF1508AS', '-10', '0784P'
RINGS = {
    # name: (the parameters of one stage, the macrocells or pins whose outputs are the stages,
    #        the Pico's pin, the three dividers before that pin)
    'feedback': (['tUIM', 'tLAD', 'tCOMB'], [63, 64, 65], 5, ['MC18', 'MC20', 'MC22']),
    'feedback_five': (['tUIM', 'tLAD', 'tCOMB'], [73, 74, 75, 76, 77], 8,
                      ['MC23', 'MC26', 'MC28']),
    'cascade': (['tUIM', 'tLAD', 'tPEXP', 'tCOMB'], [46, 50, 51], 9, ['MC30', 'MC31', 'MC81']),
    'foldback': (['tUIM', 'tSEXP', 'tLAD', 'tCOMB'], [31, 30, 29], 10, ['MC82', 'MC84', 'MC87']),
    'pin': (['tIO', 'tUIM', 'tLAD', 'tCOMB', 'tOD2'], [41, 40, 39], 11, ['MC89', 'MC90', 'MC92']),
    'pin_slow': (['tIO', 'tUIM', 'tLAD', 'tCOMB', 'tOD3'], [37, 36, 35], 12,
                 ['MC95', 'MC1', 'MC2']),
}
# what hands its sum to each stage of the cascade ring, and what folds back to each stage of
# the foldback ring
LENDERS = ['MC68', 'MC74', 'MC76']
HOSTS = ['MC33', 'MC34', 'MC36']


def rings(d, gate=lambda name: []):
    """The six rings; {name: the signal of each ring's last stage}. `gate(name)`: signals
    that a ring needs at 1 to run, besides pin 6."""
    run = d.net(RUN)

    for name in ('feedback', 'feedback_five'):
        stages = RINGS[name][1]

        def first(index):
            return [run] + gate(name) if index == 0 else []

        for index, pin in enumerate(stages):
            d.macrocell(pin, oe_mux='GND')
            d.term(pin, 'PT1', d.fb(stages[index - 1]), *first(index))

    # a macrocell that hands its one term to the next one, which complements it
    stages = RINGS['cascade'][1]

    def first(index):
        return [run] + gate('cascade') if index == 0 else []

    for index, (lender, pin) in enumerate(zip(LENDERS, stages)):
        assert int(lender[2:]) + 1 == int(d.mc(pin)[2:])
        d.macrocell(lender, xor_a_mux='VCC_pt2')
        d.term(lender, 'PT1', d.fb(stages[index - 1]), *first(index))
        d.macrocell(pin, oe_mux='GND')

    # a foldback (the complement of its term) and a macrocell that passes it on
    stages = RINGS['foldback'][1]

    def first(index):
        return [run] + gate('foldback') if index == 0 else []

    for index, (host, pin) in enumerate(zip(HOSTS, stages)):
        d.macrocell(host, pt1_mux='flb')
        d.term(host, 'PT1', d.fb(stages[index - 1]), *first(index))
        d.macrocell(pin, xor_invert='on', oe_mux='GND')
        d.term(pin, 'PT1', host + '_FLB')

    # outputs, each the complement of the pad of the one before
    for name, slew in (('pin', 'fast'), ('pin_slow', 'slow')):
        stages = RINGS[name][1]

        def first(index):
            return [run] + gate(name) if index == 0 else []

        for index, pin in enumerate(stages):
            d.macrocell(pin, slew_rate=slew)
            d.term(pin, 'PT1', d.net(stages[index - 1]), *first(index))

    return {name: d.net(stages[-1]) if name.startswith('pin') else d.fb(stages[-1])
            for name, (_, stages, _, _) in RINGS.items()}


TOGGLE = dict(xor_b_mux='ff_qn', xor_invert='on', fb_mux='sync')


def divided(d, clock, dividers):
    """T flip-flops in a row, each clocked by the one before; the signal of the last."""
    for divider in dividers:
        d.macrocell(divider, **TOGGLE)
        d.term(divider, 'PT1')
        d.term(divider, 'PT4', clock)
        clock = d.fb(divider)
    return clock


def still(name):
    """What the boundary register reads of a ring that stands: {stage: level}, and in which
    cell."""
    stages = RINGS[name][1]
    return ({stage: (index + 1) % 2 for index, stage in enumerate(stages)},
            'pad' if name.startswith('pin') else 'core')


def design(d):
    nodes = rings(d)
    # a sixteenth of each, on a pin of the Pico
    for name, (_, stages, pin, dividers) in RINGS.items():
        clock = divided(d, nodes[name], dividers)
        d.macrocell(pin, o_mux='sync', **TOGGLE)
        d.term(pin, 'PT1')
        d.term(pin, 'PT4', clock)


def stage_ns(parameters):
    """The delay of one stage as the datasheet's table has it for this part and grade."""
    entry = timing.document(timing.load(), PART, revision=REVISION)
    return sum(timing.number(entry, parameter, GRADE) for parameter in parameters)


def period_ns(name):
    """The period of a ring at the table's delays."""
    parameters, stages, _, _ = RINGS[name]
    return 2 * len(stages) * stage_ns(parameters)


def case(name, divided=DIVIDED, prefix='ring'):
    _, stages, pin, _ = RINGS[name]
    slowest = int(WINDOW * 1000 / period_ns(name) / divided)    # edges at the table's delays
    levels, kind = still(name)
    what = 'its sixteenth' if divided == DIVIDED else 'the ring itself'
    return Case(f"{prefix}_{name}", f"A ring of {len(stages)} stages ({name}): does it run, and at "
                f"least as fast as the datasheet's maximum delays give (a period of "
                f"{period_ns(name):g} ns: {slowest} edges of {what} in 100 ms)?",
                A="yes", B="no: it does not run",
                steps=[
                    ('release',), ('pico_drive', {RUN: 0}),
                    ('check', levels, kind),
                    ('pico_count_check', pin, WINDOW, (0, 0)),
                    ('pico_drive', {RUN: 1}),
                    ('pico_count', pin, WINDOW, {'A': (slowest, 10 * slowest), 'B': (0, 0)}),
                    ('pico_drive', {RUN: 0}),
                    ('check', levels, kind),
                    ('pico_count_check', pin, WINDOW, (0, 0)),
                ])


CASES = [case(name) for name in RINGS]
