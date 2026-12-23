# Question 7: oe_mux at VCC_pt5 with PT5 in the sum (pt5_mux at `sum`): is the pin driven?
# Question 8: what do the pad input and the feedback of a macrocell read whose output is off?
# Question 11: what does an open-collector output do for a 1 and for a 0?
#
# Whether a pin is driven is seen in two ways. One is the reading of its control cell while the
# pins are taken over (if the self-test finds that it shows the device's own enable). The other
# needs nothing of that: the pins are given back to the device, and the pad is sampled; the
# fitter's default keeps every pad at its last level (bus keepers), so that the inputs stay
# where they were driven and a pad that is not driven does not change.
#
#   pin 41  PT5 = pin 44 in the sum, oe_mux VCC_pt5, pt5_func as (the fitter's combinatorial
#           output has pt5_mux at as_oe: this is the other value)
#   pin 33  the same with pt5_func oe, a combination that docs/options/logic.rst does not list
#   pin 40  the same with PT1: the control
#   pin 39  output off, its register set by PT5 = pin 49 and reset by PT3 = pin 48;
#           pin 37 shows the complement of its feedback (fb_mux sync), pin 36 the complement of
#           its pad input
#   pin 35  open collector, showing a register (set and reset as above); pin 34 the same,
#           push-pull

from util.bscancase import Case

A, R, S = 44, 48, 49


def design(d):
    d.macrocell(41, pt5_mux='sum', pt5_func='as', oe_mux='VCC_pt5')
    d.term(41, 'PT5', d.net(A))
    d.macrocell(33, pt5_mux='sum', pt5_func='oe', oe_mux='VCC_pt5')
    d.term(33, 'PT5', d.net(A))
    d.macrocell(40)
    d.term(40, 'PT1', d.net(A))

    d.macrocell(39, oe_mux='GND', o_mux='sync', fb_mux='sync')
    d.term(39, 'PT3', d.net(R))
    d.term(39, 'PT5', d.net(S))
    d.macrocell(37)
    d.term(37, 'PT1', d.fb(39))
    d.macrocell(36)
    d.term(36, 'PT1', d.net(39))

    for pin, driver in ((35, 'open_drain'), (34, 'push_pull')):
        d.macrocell(pin, o_mux='sync', output_driver=driver)
        d.term(pin, 'PT3', d.net(R))
        d.term(pin, 'PT5', d.net(S))


CASES = [
    # Asked a second time as "always driven, or enabled by PT5 (driven while PT5 is 1)?": the
    # chip read neither (2026-12-22, ATF1508AS: its own enable is 0 for PT5 at 0 and at 1).
    Case('oe_pt5_in_sum_func_oe', "oe_mux at VCC_pt5 while PT5 is in the sum, with pt5_func at "
         "oe: is the pin driven?",
         A="yes, always", B="no, never (not while PT5 is 1 either)",
         steps=[
             ('drive', {A: 0, R: 0, S: 0}), ('check', {40: 1}),
             ('read', {33: {'A': 1, 'B': 0}}, 'enable'),
             ('drive', {A: 1}), ('check', {40: 0}),
             ('read', {33: {'A': 1, 'B': 0}}, 'enable'),
             ('release',), ('check', {40: 0}, 'pad'), ('read', {33: {'A': 0, 'B': 'ANY'}}, 'pad'),
             ('drive', {A: 0}),
             ('release',), ('check', {40: 1}, 'pad'), ('read', {33: {'A': 1, 'B': 'SAME'}}, 'pad'),
         ]),
    Case('oe_pt5_in_sum', "oe_mux at VCC_pt5 while PT5 is in the sum, with pt5_func at as: is "
         "the pin driven?",
         A="yes, always", B="no",
         steps=[
             ('drive', {A: 0, R: 0, S: 0}), ('check', {41: 1, 40: 1}),     # PT5 is in the sum
             ('read', {41: {'A': 1, 'B': 0}}, 'enable'),
             ('drive', {A: 1}), ('check', {41: 0, 40: 0}),
             ('read', {41: {'A': 1, 'B': 0}}, 'enable'),
             ('release',), ('check', {40: 0}, 'pad'), ('read', {41: {'A': 0, 'B': 'ANY'}}, 'pad'),
             ('drive', {A: 0}),
             ('release',), ('check', {40: 1}, 'pad'), ('read', {41: {'A': 1, 'B': 'SAME'}}, 'pad'),
         ]),
    Case('disabled_output', "A macrocell whose output is off: does its pad input read the level "
         "on the pin, or its register?",
         A="the level on the pin", B="the register",
         steps=[
             ('drive', {R: 0, S: 0, 39: 0}),
             ('pulse', S), ('check', {37: 0}),          # the feedback is the register: 1
             ('read', {36: {'A': 1, 'B': 0}}),
             ('drive', {39: 1}), ('pulse', R), ('check', {37: 1}),
             ('read', {36: {'A': 0, 'B': 1}}),
             ('drive', {39: None}),
         ]),
    Case('open_collector', "An open-collector output: is the pin driven for a 1?",
         A="no: it is driven for a 0 only", B="yes",
         steps=[
             ('drive', {R: 0, S: 0}), ('pulse', R),
             ('release',), ('check', {34: 0, 35: 0}, 'pad'),
             ('drive', {R: 0, S: 0}), ('pulse', S),
             ('release',), ('check', {34: 1}, 'pad'), ('read', {35: {'A': 0, 'B': 1}}, 'pad'),
         ]),
]
