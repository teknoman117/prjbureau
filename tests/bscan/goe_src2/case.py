# What the values of the global output enable muxes select that a chip showed and the fitter's
# runs did not (the database's `measured` node; tests/bscan/goe_survey read them, with fuses
# set by number): here by name, one value of each network in a design, nine designs
# (goe_src1 to goe_src9, which differ in the line `NETWORKS = ROUNDS[n]` only).
#
# An output for each network (pins 63, 68, 70, 75, 79, 80, for GOE1 to GOE6), enabled by it
# alone; the networks' polarity option is off. What is read is each output's control cell.
# A feedback is made the level of a pin that the boundary register drives: its macrocell has
# the complement of that pin as its only term and shows the complement of its sum (its own
# output is off). A pad is driven itself.

from util.bscancase import Case

ROUNDS = {
    1: [("GOE1", "MC123_FB", 44), ("GOE2", "MC19_FB", 49), ("GOE3", "MC3_FB", 51), ("GOE4", "MC101_FB", 46), ("GOE5", "MC85_FB", 48), ("GOE6", "MC128_FB", 52)],
    2: [("GOE1", "MC11_FB", 44), ("GOE2", "MC8_FB", 49), ("GOE3", "MC35_FB", 51), ("GOE4", "MC83_FB", 46), ("GOE5", "MC67_FB", 48), ("GOE6", "M120_PAD", 76)],
    3: [("GOE1", "MC43_FB", 44), ("GOE2", "MC120_FB", 49), ("GOE3", "MC115_FB", 51), ("GOE4", "MC69_FB", 46), ("GOE5", "MC51_FB", 48), ("GOE6", "MC27_FB", 52)],
    4: [("GOE1", "MC64_FB", 44), ("GOE2", "MC99_FB", 49), ("GOE3", "MC104_FB", 51), ("GOE4", "MC53_FB", 46), ("GOE5", "MC37_FB", 48), ("GOE6", "M40_PAD", 28)],
    5: [("GOE1", "MC80_FB", 44), ("GOE2", "MC88_FB", 49), ("GOE3", "MC83_FB", 51), ("GOE4", "MC3_FB", 46), ("GOE5", "MC19_FB", 48), ("GOE6", "MC59_FB", 52)],
    6: [("GOE1", "MC91_FB", 44), ("GOE2", "MC67_FB", 49), ("GOE3", "MC72_FB", 51), ("GOE4", "MC21_FB", 46), ("GOE5", "MC5_FB", 48), ("GOE6", "MC75_FB", 52)],
    7: [("GOE2", "MC51_FB", 49), ("GOE3", "MC56_FB", 51), ("GOE4", "MC35_FB", 46), ("GOE5", "MC117_FB", 48), ("GOE6", "M88_PAD", 57)],
    8: [("GOE2", "MC40_FB", 49), ("GOE3", "MC24_FB", 51), ("GOE4", "MC115_FB", 46), ("GOE5", "MC99_FB", 48), ("GOE6", "M99_PAD", 64)],
    9: [("GOE6", "MC107_FB", 52)],
}
OUTPUT = {'GOE1': 63, 'GOE2': 68, 'GOE3': 70, 'GOE4': 75, 'GOE5': 79, 'GOE6': 80}
NETWORKS = ROUNDS[2]


def design(d):
    measured = d.device['measured']['globals']
    for network, signal, driver in NETWORKS:
        assert signal in measured[network]['mux'], (network, signal)
        d.glob(network, mux=signal, invert='off')
        d.macrocell(OUTPUT[network], oe_mux=network)
        if signal.endswith('_FB'):
            source = signal[:-3]
            options = {'oe_mux': 'GND'} if 'oe_mux' in d.device['macrocells'][source] else {}
            d.macrocell(source, **options)
            d.term(source, 'PT1', '!' + d.net(driver))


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
         f"{' (pin ' + str(pin) + ')' if signal.endswith('_PAD') else ' (made the level of pin ' + str(pin) + ')'}?",
         A="yes: the output is enabled while it is 1", B="no",
         steps=steps(index))
    for index, (network, signal, pin) in enumerate(NETWORKS)
]
