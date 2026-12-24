# The PT5 routing group with pt5_mux at as_oe and pt5_func at oe, where oe_mux is not VCC_pt5:
# with oe_mux at GND, and at a global output enable (GOE1, from pin 18). The fitter leaves
# macrocells in the first of these states. Three questions for each: is the output enabled by
# PT5, does PT5 set the register, and is PT5 in the sum?
#
# For each value of oe_mux, two macrocells with PT5 = pin 49:
#   one shows its register (reset by PT3 = pin 48) through its feedback, on the pad of a
#   second macrocell that has that feedback as its only term (the complement of the register);
#   its own control cell is read for the enable;
#   one has nothing but PT5, and its combinatorial function is shown the same way (the
#   complement of the complement of its sum: the sum).

from util.bscancase import Case

R, S, G = 48, 49, 18
CONFIGS = [('gnd', 'GND', 41, 40, 39, 37), ('goe', 'GOE1', 36, 35, 34, 31)]


def design(d):
    d.glob('GOE1', mux='M24_PAD', invert='off')
    for _, oe_mux, register, register_shown, plain, plain_shown in CONFIGS:
        d.macrocell(register, pt5_mux='as_oe', pt5_func='oe', oe_mux=oe_mux,
                    o_mux='sync', fb_mux='sync')
        d.term(register, 'PT3', d.net(R))
        d.term(register, 'PT5', d.net(S))
        d.macrocell(register_shown)
        d.term(register_shown, 'PT1', d.fb(register))
        d.macrocell(plain, pt5_mux='as_oe', pt5_func='oe', oe_mux=oe_mux)
        d.term(plain, 'PT5', d.net(S))
        d.macrocell(plain_shown)
        d.term(plain_shown, 'PT1', d.fb(plain))


def cases(name, oe_mux, register, register_shown, plain, plain_shown):
    start = ('drive', {R: 0, S: 0, G: 0})
    if oe_mux == 'GND':
        enable = Case(f"pt5_oe_{name}_enable",
                      "pt5_mux as_oe, pt5_func oe, oe_mux GND: is the output enabled by PT5?",
                      A="no: it is never enabled", B="yes: while PT5 is 1",
                      steps=[start, ('read', {register: {'A': 0, 'B': 0}}, 'enable'),
                             ('drive', {S: 1}), ('read', {register: {'A': 0, 'B': 1}}, 'enable'),
                             ('drive', {S: 0})])
    else:
        enable = Case(f"pt5_oe_{name}_enable",
                      f"pt5_mux as_oe, pt5_func oe, oe_mux {oe_mux}: is the output enabled by "
                      f"the global network alone, or by PT5 as well?",
                      A="by the global network alone", B="by PT5 as well",
                      steps=[start, ('check', {register: 0}, 'enable'),
                             ('drive', {G: 1}), ('check', {register: 1}, 'enable'),
                             ('drive', {G: 0, S: 1}),
                             ('read', {register: {'A': 0, 'B': 1}}, 'enable'),
                             ('drive', {S: 0})])
    return [
        enable,
        Case(f"pt5_oe_{name}_set", f"pt5_mux as_oe, pt5_func oe, oe_mux {oe_mux}: does PT5 set "
             f"the register?",
             A="no", B="yes",
             steps=[start, ('pulse', R), ('check', {register_shown: 1}),
                    ('drive', {S: 1}), ('read', {register_shown: {'A': 1, 'B': 0}}),
                    ('drive', {S: 0})]),
        Case(f"pt5_oe_{name}_sum", f"pt5_mux as_oe, pt5_func oe, oe_mux {oe_mux}: is PT5 in the "
             f"sum?",
             A="no", B="yes",
             steps=[start, ('check', {plain_shown: 0}),
                    ('drive', {S: 1}), ('read', {plain_shown: {'A': 0, 'B': 1}}),
                    ('drive', {S: 0})]),
    ]


CASES = [case for config in CONFIGS for case in cases(*config)]
