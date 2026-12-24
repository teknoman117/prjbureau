# Question 9: the global output enable networks, with their polarity option at `off`.
#
# Six outputs (pins 63, 64, 65, 67, 68, 69), each enabled by one of GOE1 to GOE6; each network
# selects one pad that the boundary register drives:
#   GOE1  M24 (pin 18)   GOE2  M93 (pin 60)   GOE3  M77 (pin 51)
#   GOE4  M80 (pin 52)   GOE5  M59 (pin 35)   GOE6  M120 (pin 76)
# (Until 2026-12-23: M13, M11, M64 and M8 for GOE2, GOE3, GOE4 and GOE6. Those pins go to the
# bench's Pico now; goe_sel6 has those four values, waiting. M120_PAD is a value that the
# database has from a chip: its `measured` node.)
# What is read is each output's control cell while the pins are taken over. That this is the
# device's own enable is what the self-test of util.bscan has to show first.

from util.bscancase import Case

INVERT = 'off'
NETWORKS = [('GOE1', 'M24_PAD', 18, 63), ('GOE2', 'M93_PAD', 60, 64), ('GOE3', 'M77_PAD', 51, 65),
            ('GOE4', 'M80_PAD', 52, 67), ('GOE5', 'M59_PAD', 35, 68), ('GOE6', 'M120_PAD', 76, 69)]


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
