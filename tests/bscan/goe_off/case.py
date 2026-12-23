# Question 9: the global output enable networks, with their polarity option at `off`.
#
# Six outputs (pins 63, 64, 65, 67, 68, 69), each enabled by one of GOE1 to GOE6; each network
# selects one pad that the boundary register drives:
#   GOE1  M24 (pin 18)   GOE2  M13 (pin 6)    GOE3  M11 (pin 8)
#   GOE4  M64 (pin 33)   GOE5  M59 (pin 35)   GOE6  M8  (pin 9)
# What is read is each output's control cell while the pins are taken over. That this is the
# device's own enable is what the self-test of util.bscan has to show first.

from util.bscancase import Case

INVERT = 'off'
NETWORKS = [('GOE1', 'M24_PAD', 18, 63), ('GOE2', 'M13_PAD', 6, 64), ('GOE3', 'M11_PAD', 8, 65),
            ('GOE4', 'M64_PAD', 33, 67), ('GOE5', 'M59_PAD', 35, 68), ('GOE6', 'M8_PAD', 9, 69)]


def design(d):
    for network, pad, _, output in NETWORKS:
        d.glob(network, mux=pad, invert=INVERT)
        d.macrocell(output, oe_mux=network)


def steps(index):
    network, _, driver, output = NETWORKS[index]
    others = {other: 0 for _, _, other, _ in NETWORKS}
    idle = {out: {'A': 0, 'B': 1} for _, _, _, out in NETWORKS if out != output}
    return [
        ('drive', others),
        ('read', {output: {'A': 0, 'B': 1}}, 'enable'),
        ('drive', {driver: 1}),
        ('read', {output: {'A': 1, 'B': 0}, **idle}, 'enable'),     # this one, and no other
        ('drive', {driver: 0}),
    ]


CASES = [
    Case(f"{network.lower()}_{INVERT}",
         f"{network} with its polarity option at {INVERT}, selecting {pad}: is the output "
         f"enabled while the pad is 1 or while it is 0?",
         A="while it is 1", B="while it is 0",
         steps=steps(index))
    for index, (network, pad, _, _) in enumerate(NETWORKS)
]
