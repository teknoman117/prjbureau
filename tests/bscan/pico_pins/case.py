# A running design's pins, from outside. In every other case the boundary register has the pins
# (EXTEST) or reads its own cells; here the device runs, the bench's Pico drives its inputs and
# reads its outputs, and the boundary register does nothing but SAMPLE where it is asked.
#
#   pin 5   an output enabled by its PT5 = pin 6 (oe_mux VCC_pt5, pt5_func oe), showing the
#           complement of pin 8. The Pico drives pins 6 and 8 and reads pin 5.
#   pin 10  shows the complement of the pad input of pin 9, whose own output is off: a level put
#           on a released pad from outside.
#   pin 11  an input register (d_mux fast, dfast_mux pad; its output off), clocked by the third
#           global clock, pin 81; pin 12 shows the complement of the register. The Pico sets the
#           pad, then sends one clock pulse: a real setup before a real edge.
#           (The setup is a real one in that the level is on the pad, from outside, before
#           the edge; it is milliseconds long, two commands apart, and says nothing of tFSU.)
#   pin 15  a pad that the design does not use, with the I/O supply at 3.3 V: driven by the
#           Pico, let go by everything, and read again half a second later by the Pico (whose
#           pin then has no pull) and by SAMPLE. A pin with nothing on it keeps its level by
#           its capacitance alone, so that says little; the pin keeper is asked by a load: the
#           RP2040's own pull-down, or pull-up (50 to 80 kilohms in its datasheet: 41 to 66 uA
#           at 3.3 V), put on the pin against the level it was left at.

from util.bscancase import Case

ENABLE, DATA, OUT = 6, 8, 5
PAD, PAD_SHOWN = 9, 10
REGISTER, REGISTER_SHOWN, CLOCK = 11, 12, 81
KEPT = 15


def design(d):
    d.glob('GCLK3', mux='M128_PAD', invert='off')
    d.macrocell(OUT, pt5_func='oe')
    d.term(OUT, 'PT1', d.net(DATA))
    d.term(OUT, 'PT5', d.net(ENABLE))
    d.macrocell(PAD_SHOWN)
    d.term(PAD_SHOWN, 'PT1', d.net(PAD))
    d.macrocell(REGISTER, d_mux='fast', dfast_mux='pad', fb_mux='sync', oe_mux='GND',
                pt4_func='ce', gclk_mux='GCLK3')
    d.term(REGISTER, 'PT4')
    d.macrocell(REGISTER_SHOWN)
    d.term(REGISTER_SHOWN, 'PT1', d.fb(REGISTER))


START = [('release',), ('pico_drive', {ENABLE: 0, DATA: 0, PAD: 0, REGISTER: 0, CLOCK: 0})]

CASES = [
    Case('pico_output_from_outside', "A running design's output, read on the pin by the Pico: "
         "does it follow the design's function while the design enables it?",
         A="yes", B="no: the pin does not change",
         steps=START + [
             ('pico_drive', {ENABLE: 1}), ('pico_read', {OUT: {'A': 1, 'B': 'ANY'}}),
             ('pico_drive', {DATA: 1}), ('pico_read', {OUT: {'A': 0, 'B': 'SAME'}}),
             ('pico_drive', {DATA: 0}), ('pico_read', {OUT: {'A': 1, 'B': 'SAME'}}),
         ]),
    Case('pico_output_released', "The same output when the design takes its enable away: is the "
         "pin let go (it then keeps its level, whatever the function becomes)?",
         A="yes: it keeps the level it had", B="no: it still follows the function",
         steps=START + [
             ('pico_drive', {ENABLE: 1}), ('pico_check', {OUT: 1}),
             ('pico_drive', {ENABLE: 0}), ('pico_drive', {DATA: 1}),
             ('pico_read', {OUT: {'A': 1, 'B': 0}}),
             ('pico_drive', {ENABLE: 1}), ('pico_check', {OUT: 0}),
             ('pico_drive', {ENABLE: 0}), ('pico_drive', {DATA: 0}),
             ('pico_read', {OUT: {'A': 0, 'B': 1}}),
         ]),
    Case('pico_pad_input_running', "A level put from outside on a pad whose output is off, the "
         "design running: does the design's logic have it?",
         A="yes", B="no: the logic does not change",
         steps=START + [
             ('pico_read', {PAD_SHOWN: {'A': 1, 'B': 'ANY'}}),
             ('pico_drive', {PAD: 1}), ('pico_read', {PAD_SHOWN: {'A': 0, 'B': 'SAME'}}),
             ('pico_drive', {PAD: 0}), ('pico_read', {PAD_SHOWN: {'A': 1, 'B': 'SAME'}}),
         ]),
    Case('pico_input_register_running', "An input register, the design running: does it load "
         "the level that was put on its pad before the clock's edge, and keep it until the "
         "next?",
         A="yes", B="no: it does not load the pad",
         steps=START + [
             ('pico_pulses', CLOCK, 1, 1_000_000), ('pico_check', {REGISTER_SHOWN: 1}),
             ('pico_drive', {REGISTER: 1}), ('pico_check', {REGISTER_SHOWN: 1}),
             ('pico_pulses', CLOCK, 1, 1_000_000),
             ('pico_read', {REGISTER_SHOWN: {'A': 0, 'B': 1}}),
             ('pico_drive', {REGISTER: 0}), ('pico_read', {REGISTER_SHOWN: {'A': 0, 'B': 1}}),
             ('pico_pulses', CLOCK, 1, 1_000_000),
             ('pico_read', {REGISTER_SHOWN: {'A': 1, 'B': 1}}),
         ]),
    Case('pico_pad_let_go', "A pad that nothing drives any more and that has no load, the I/O "
         "supply at 3.3 V: does it read the level it was last driven to, half a second later?",
         A="yes: 1 after a 1 and 0 after a 0", B="no: it goes to 0",
         steps=[
             ('release',),
             ('pico_drive', {KEPT: 1}), ('pico_drive', {KEPT: None}), ('wait', 0.5),
             ('pico_read', {KEPT: {'A': 1, 'B': 0}}), ('read', {KEPT: {'A': 1, 'B': 0}}, 'pad'),
             ('pico_drive', {KEPT: 0}), ('pico_drive', {KEPT: None}), ('wait', 0.5),
             ('pico_read', {KEPT: {'A': 0, 'B': 0}}), ('read', {KEPT: {'A': 0, 'B': 0}}, 'pad'),
         ]),
    Case('pico_keeper_high', "A pad left at 1, then loaded by the Pico's pull-down: does the "
         "pin keeper hold the 1 against it?",
         A="yes: it still reads 1", B="no: the pull-down brings it to 0",
         steps=[
             ('release',),
             ('pico_drive', {KEPT: 1}), ('pico_drive', {KEPT: None}),
             ('pico_check', {KEPT: 1}),
             ('pico_pull', {KEPT: 'down'}), ('wait', 0.5),
             ('pico_read', {KEPT: {'A': 1, 'B': 0}}), ('read', {KEPT: {'A': 1, 'B': 0}}, 'pad'),
             ('pico_pull', {KEPT: None}),
         ]),
    Case('pico_keeper_low', "A pad left at 0, then loaded by the Pico's pull-up: does the pin "
         "keeper hold the 0 against it?",
         A="yes: it still reads 0", B="no: the pull-up brings it to 1",
         steps=[
             ('release',),
             ('pico_drive', {KEPT: 0}), ('pico_drive', {KEPT: None}),
             ('pico_check', {KEPT: 0}),
             ('pico_pull', {KEPT: 'up'}), ('wait', 0.5),
             ('pico_read', {KEPT: {'A': 0, 'B': 1}}), ('read', {KEPT: {'A': 0, 'B': 1}}, 'pad'),
             ('pico_pull', {KEPT: None}),
         ]),
]
