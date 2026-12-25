# Question 9: the dedicated pins as sources of the global output enable networks: OE1 (pin 84,
# bridged from pin 56) into GOE1, and OE2 (pin 2, bridged from pin 55) into GOE4. Outputs on
# pins 63 and 67; what is read is their control cells (see goe_off).

from util.bscancase import Case

NETWORKS = [('GOE1', 'E1_PAD', 56, 63, 84), ('GOE4', 'C2_PAD', 55, 67, 2)]


def design(d):
    for network, pad, _, output, _ in NETWORKS:
        d.glob(network, mux=pad, invert='off')
        d.macrocell(output, oe_mux=network)


CASES = [
    Case(f"{network.lower()}_pin",
         f"{network} selecting {pad} (pin {pin}): is the output enabled while the pin is 1?",
         A="yes", B="no: while it is 0",
         bridges=[84, 2],
         steps=[
             ('drive', {56: 0, 55: 0}),
             ('read', {output: {'A': 0, 'B': 1}}, 'enable'),
             ('drive', {driver: 1}),
             ('read', {output: {'A': 1, 'B': 0}}, 'enable'),
             ('drive', {driver: 0}),
         ])
    for network, pad, driver, output, pin in NETWORKS
]
