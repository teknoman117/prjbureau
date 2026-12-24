# Question 9, the selector values: what a value of a global output enable mux selects. goe_off
# has one pad for each network; this is another choice for each (of those that the database
# names and the boundary register can drive in this package).
#
# An output for each network (pins 63, 64, 65, 68, 69, 73, for GOE1 to GOE6), enabled by it
# alone; the networks' polarity option is off. What is read is each output's control cell.
# Rounds 6 and 7 are the values whose pad is a pin that the bench's Pico is wired to since
# 2026-12-23 (M13, M11, M64, M8 from goe_off; M128 and M29 from rounds 2 and 3): their cases
# wait until something may drive those pins.
# MC16_FB is the feedback of MC16, which is made the level of pin 44 here (its own output is
# off: its pad, pin 4, has the board's LED).

from util.bscancase import Case

ROUNDS = {2: [("GOE1", "M104_PAD", 67), ("GOE2", "M125_PAD", 79), ("GOE3", "M109_PAD", 70), ("GOE4", "M80_PAD", 52), ("GOE6", "MC16_FB", 44)], 3: [("GOE1", "M56_PAD", 37), ("GOE2", "M27_PAD", 16)], 4: [("GOE1", "M72_PAD", 48), ("GOE2", "M45_PAD", 25), ("GOE3", "M61_PAD", 34)], 5: [("GOE2", "M93_PAD", 60), ("GOE3", "M77_PAD", 51)], 6: [("GOE2", "M13_PAD", 6), ("GOE3", "M11_PAD", 8), ("GOE4", "M64_PAD", 33), ("GOE5", "M128_PAD", 81), ("GOE6", "M8_PAD", 9)], 7: [("GOE3", "M29_PAD", 15)]}
OUTPUT = {'GOE1': 63, 'GOE2': 64, 'GOE3': 65, 'GOE4': 68, 'GOE5': 69, 'GOE6': 73}
NETWORKS = ROUNDS[7]


def design(d):
    for network, signal, _ in NETWORKS:
        d.glob(network, mux=signal, invert='off')
        d.macrocell(OUTPUT[network], oe_mux=network)
        if signal == 'MC16_FB':
            d.macrocell('MC16', oe_mux='GND')
            d.term('MC16', 'PT1', '!' + d.net(44))


def steps(index):
    network, _, driver, = NETWORKS[index]
    idle = {OUTPUT[other]: 0 for other, _, _ in NETWORKS if other != network}
    return [
        ('drive', {pin: 0 for _, _, pin in NETWORKS}),
        ('check', {OUTPUT[other]: 0 for other, _, _ in NETWORKS}, 'enable'),
        ('drive', {driver: 1}),
        ('read', {OUTPUT[network]: {'A': 1, 'B': 0}}, 'enable'),
        ('check', idle, 'enable'),                      # and no other network
        ('drive', {driver: 0}),
        ('read', {OUTPUT[network]: {'A': 0, 'B': 'ANY'}}, 'enable'),
    ]


CASES = [
    Case(f"{network.lower()}_{signal.lower()}",
         f"Does the value {signal} of the {network} mux select that signal"
         f"{' (pin ' + str(pin) + ')' if signal.endswith('_PAD') else ' (made the level of pin 44)'}?",
         A="yes: the output is enabled while it is 1", B="no",
         steps=steps(index))
    for index, (network, signal, pin) in enumerate(NETWORKS)
]
