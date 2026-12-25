# Which pin feeds a global clock network: the three values of each GCLK mux. Three flip-flops,
# one on each network (pins 41, 40, 39 for GCLK1, GCLK2, GCLK3), all with pin 44 as their data
# and reset by PT3 = pin 48; the clock enable is PT4 with every fuse at 1 (constantly 1: case
# pterm_all_1). In this design the networks select, in turn:
#
#   C1_PAD    pin 83, which has the board's oscillator: the flip-flop loads all the time
#   C2_PAD    pin 2, which the bridge from pin 55 drives
#   M128_PAD  pin 81, which the boundary register drives
#
# There are three such designs, so that every network has had every value.

from util.bscancase import Case

SOURCES = ['C1_PAD', 'C2_PAD', 'M128_PAD']
SHIFT = 3 - 1
A, R = 44, 48
PIN = {'C2_PAD': 55, 'M128_PAD': 81}
FF = {'GCLK1': 41, 'GCLK2': 40, 'GCLK3': 39}
NETWORKS = [(network, SOURCES[(index + SHIFT) % 3]) for index, network in enumerate(FF)]


def design(d):
    for network, source in NETWORKS:
        d.glob(network, mux=source, invert='off')
        d.macrocell(FF[network], o_mux='sync', pt4_func='ce', gclk_mux=network)
        d.term(FF[network], 'PT1', '!' + d.net(A))
        d.term(FF[network], 'PT4')
        d.term(FF[network], 'PT3', d.net(R))


def steps(network, source):
    q = FF[network]
    start = [('drive', {A: 0, R: 0, 55: 0, 81: 0})]
    if source == 'C1_PAD':
        return start + [
            ('read', {q: {'A': 0, 'B': 'ANY'}}),
            ('drive', {A: 1}), ('read', {q: {'A': 1, 'B': 'SAME'}}),
            ('drive', {A: 0}), ('read', {q: {'A': 0, 'B': 'SAME'}}),
        ]
    other = PIN['C2_PAD' if source == 'M128_PAD' else 'M128_PAD']
    return start + [
        ('pulse', R), ('check', {q: 0}),
        ('drive', {A: 1}),
        ('pulse', other), ('read', {q: {'A': 0, 'B': 'ANY'}}),
        ('pulse', PIN[source]), ('read', {q: {'A': 1, 'B': 'SAME'}}),
        ('drive', {A: 0}),
    ]


CASES = [
    Case(f"{network.lower()}_{source.lower()}",
         f"Does the value {source} of the {network} mux make that pin the network's clock?",
         A="yes: the flip-flop loads on that pin's clock and on no other", B="no",
         bridges=[2],
         steps=steps(network, source))
    for network, source in NETWORKS
]
