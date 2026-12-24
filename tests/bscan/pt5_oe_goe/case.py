# The PT5 routing group with pt5_mux at as_oe and pt5_func at oe where oe_mux is a global output
# enable, for GOE2 to GOE6: the case pt5_oe has GND and GOE1. The same three questions for each
# network: is the output enabled by PT5 as well, does PT5 set the register, is PT5 in the sum?
#
# Each network selects a pad that the boundary register drives (as in goe_off):
#   GOE2  M93 (pin 60)   GOE3  M77 (pin 51)   GOE4  M80 (pin 52)   GOE5  M59 (pin 35)
#   GOE6  M120 (pin 76)
# (Until 2026-12-23 the pads were M13, M11, M64, M59 and M8; four of those pins go to the
# bench's Pico now. M120 is a value that the database has from a chip: its `measured` node.)
# For each, two macrocells with PT5 = pin 49:
#   one shows its register (reset by PT3 = pin 48) through its feedback, on the pad of a
#   second macrocell that has that feedback as its only term (the complement of the register);
#   its own control cell is read for the enable;
#   one has nothing but PT5, and its combinatorial function is shown the same way (the
#   complement of the complement of its sum: the sum).

from util.bscancase import Case

R, S = 48, 49
CONFIGS = [('GOE2', 'M93_PAD', 60, 41, 40, 39, 37), ('GOE3', 'M77_PAD', 51, 36, 34, 31, 30),
           ('GOE4', 'M80_PAD', 52, 29, 28, 27, 25), ('GOE5', 'M59_PAD', 35, 63, 22, 21, 20),
           ('GOE6', 'M120_PAD', 76, 18, 17, 16, 64)]
DRIVERS = {driver: 0 for _, _, driver, *_ in CONFIGS}


def design(d):
    for network, pad, _, register, register_shown, plain, plain_shown in CONFIGS:
        d.glob(network, mux=pad, invert='off')
        d.macrocell(register, pt5_mux='as_oe', pt5_func='oe', oe_mux=network,
                    o_mux='sync', fb_mux='sync')
        d.term(register, 'PT3', d.net(R))
        d.term(register, 'PT5', d.net(S))
        d.macrocell(register_shown)
        d.term(register_shown, 'PT1', d.fb(register))
        d.macrocell(plain, pt5_mux='as_oe', pt5_func='oe', oe_mux=network)
        d.term(plain, 'PT5', d.net(S))
        d.macrocell(plain_shown)
        d.term(plain_shown, 'PT1', d.fb(plain))


def cases(network, pad, driver, register, register_shown, plain, plain_shown):
    name = network.lower()
    start = ('drive', {R: 0, S: 0, **DRIVERS})
    return [
        Case(f"pt5_oe_{name}_enable",
             f"pt5_mux as_oe, pt5_func oe, oe_mux {network}: is the output enabled by "
             f"the global network alone, or by PT5 as well?",
             A="by the global network alone", B="by PT5 as well",
             steps=[start, ('check', {register: 0}, 'enable'),
                    ('drive', {driver: 1}), ('check', {register: 1}, 'enable'),
                    ('drive', {driver: 0, S: 1}),
                    ('read', {register: {'A': 0, 'B': 1}}, 'enable'),
                    ('drive', {S: 0})]),
        Case(f"pt5_oe_{name}_set", f"pt5_mux as_oe, pt5_func oe, oe_mux {network}: does PT5 set "
             f"the register?",
             A="no", B="yes",
             steps=[start, ('pulse', R), ('check', {register_shown: 1}),
                    ('drive', {S: 1}), ('read', {register_shown: {'A': 1, 'B': 0}}),
                    ('drive', {S: 0})]),
        Case(f"pt5_oe_{name}_sum", f"pt5_mux as_oe, pt5_func oe, oe_mux {network}: is PT5 in the "
             f"sum?",
             A="no", B="yes",
             steps=[start, ('check', {plain_shown: 0}),
                    ('drive', {S: 1}), ('read', {plain_shown: {'A': 0, 'B': 1}}),
                    ('drive', {S: 0})]),
    ]


CASES = [case for config in CONFIGS for case in cases(*config)]
