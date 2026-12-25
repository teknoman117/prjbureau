# The polarity option of the global clock networks, at `off`: on which edge of the pin does a
# flip-flop load? GCLK2 from pin 2 (bridged from pin 55) clocks the flip-flop of pin 40, GCLK3
# from pin 81 that of pin 39; both have pin 44 as their data (see gclk_sel1 for the rest).

from util.bscancase import Case

INVERT = 'off'
A = 44
NETWORKS = [('GCLK2', 'C2_PAD', 55, 40), ('GCLK3', 'M128_PAD', 81, 39)]


def design(d):
    for network, source, _, q in NETWORKS:
        d.glob(network, mux=source, invert=INVERT)
        d.macrocell(q, o_mux='sync', pt4_func='ce', gclk_mux=network)
        d.term(q, 'PT1', '!' + d.net(A))
        d.term(q, 'PT4')


CASES = [
    Case(f"{network.lower()}_{INVERT}_edge",
         f"{network} with its polarity option at {INVERT}: does a flip-flop load on the rising "
         f"or on the falling edge of the pin?",
         A="on the rising edge", B="on the falling edge",
         bridges=[2],
         steps=[
             ('drive', {A: 1, 55: 0, 81: 0}), ('pulse', pin), ('check', {q: 1}),
             ('drive', {A: 0}), ('pulse', pin), ('check', {q: 0}),
             ('drive', {A: 1}), ('drive', {pin: 1}), ('read', {q: {'A': 1, 'B': 0}}),
             ('drive', {A: 0}), ('read', {q: {'A': 1, 'B': 0}}),
             ('drive', {pin: 0}), ('read', {q: {'A': 1, 'B': 0}}),
         ])
    for network, source, pin, q in NETWORKS
]
