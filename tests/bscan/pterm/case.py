# Question 10: the constant that a product term is with every fuse at 0 (as the fitter leaves a
# term it does not use), with every fuse at 1 (as an erased device has it), and in a macrocell
# whose pt_power is off.
#
# Four macrocells whose sum is PT1 alone, each showing the complement of its sum:
#   pin 41  PT1 with every fuse at 0        pin 40  PT1 with every fuse at 1
#   pin 39  PT1 = pin 44, pt_power off      pin 37  PT1 = pin 44: the control

from util.bscancase import Case

A = 44


def design(d):
    d.macrocell(41)
    d.macrocell(40)
    d.term(40, 'PT1')
    d.macrocell(39, pt_power='off')
    d.term(39, 'PT1', d.net(A))
    d.macrocell(37)
    d.term(37, 'PT1', d.net(A))


CONTROL = [('drive', {A: 0}), ('check', {37: 1}), ('drive', {A: 1}), ('check', {37: 0})]

CASES = [
    Case('pterm_all_0', "A product term with every fuse at 0: is it constantly 0?",
         A="yes", B="no: constantly 1",
         steps=CONTROL + [('read', {41: {'A': 1, 'B': 0}}),
                          ('drive', {A: 0}), ('read', {41: {'A': 1, 'B': 0}})]),
    Case('pterm_all_1', "A product term with every fuse at 1: is it constantly 1?",
         A="yes", B="no: constantly 0",
         steps=CONTROL + [('read', {40: {'A': 0, 'B': 1}}),
                          ('drive', {A: 0}), ('read', {40: {'A': 0, 'B': 1}})]),
    Case('pterm_power_off', "A product term of a macrocell whose pt_power is off: is it "
         "constantly 0, whatever its inputs are?",
         A="yes", B="no: it is constantly 1",
         steps=CONTROL + [('read', {39: {'A': 1, 'B': 0}}),
                          ('drive', {A: 0}), ('read', {39: {'A': 1, 'B': 0}})]),
]
