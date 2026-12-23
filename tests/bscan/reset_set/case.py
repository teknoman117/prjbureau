# Question 2: asynchronous reset (PT3, pin 48) and set (PT5, pin 49) both active: which wins?
# Question 3: the state of a register after programming, for both values of the fuse that
# xor_invert and reset share (pins 41 and 40; nothing is driven before the first reading).

from util.bscancase import Case

R, S, OFF, ON = 48, 49, 41, 40


def design(d):
    for pin, invert in ((OFF, 'off'), (ON, 'on')):
        d.macrocell(pin, o_mux='sync', xor_invert=invert)
        d.term(pin, 'PT3', d.net(R))
        d.term(pin, 'PT5', d.net(S))


CASES = [
    # First written with the outcomes "1 where the fuse says VCC, 0 where it says GND" and "the
    # other way round". The chip read 0 for both (2026-12-22, ATF1508AS): neither. The second
    # outcome is now what it read then, so that the case says what was found.
    Case('reset_option', "What is a register after programming: the level that the reset option "
         "names (VCC where xor_invert is off, GND where it is on)?",
         A="yes: 1 where the fuse says VCC, 0 where it says GND",
         B="no: 0 for both values of the fuse",
         steps=[
             ('drive', {}),
             ('read', {OFF: {'A': 1, 'B': 0}, ON: {'A': 0, 'B': 0}}),
             ('pulse', S), ('check', {OFF: 1, ON: 1}),      # the pads show the registers
             ('pulse', R), ('check', {OFF: 0, ON: 0}),
         ]),
    Case('reset_and_set', "Reset and set both active: which wins?",
         A="the reset: the register is 0", B="the set: the register is 1",
         steps=[
             ('drive', {R: 0, S: 0}),
             ('pulse', S), ('check', {OFF: 1}),
             ('pulse', R), ('check', {OFF: 0}),
             ('drive', {S: 1}), ('check', {OFF: 1}),
             ('drive', {R: 1}), ('read', {OFF: {'A': 0, 'B': 1}}),
             ('drive', {S: 0}), ('drive', {R: 0}),
         ]),
]
