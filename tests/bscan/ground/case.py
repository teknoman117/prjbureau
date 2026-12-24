# The two values of an interconnect mux that select no signal, and the one of a global output
# enable mux: is the line low?
#
#   GND1   every fuse of the mux at 1, as in an erased device: nothing is selected.
#   GND0   the one fuse at 0 that the fitter never uses for any signal (13 lines of each logic
#          block have such a fuse).
#
# Interconnect. In every logic block, three lines at GND0 (the 24 chosen so that each of the 13
# lines that have a GND0 is among them) and one line at GND1. Each is read by a macrocell of
# its block with two terms, (not the line) and pin 44, the line and pin 45, which shows the
# complement of its sum on its pad: 1 while both pins are 0, the line itself while pin 44 is 1,
# its complement while pin 45 is 1. This is read with every other pin that the case may drive
# at 0, and again with all of them at 1 (OTHERS: the I/O pins but the pads read here, the
# board's LED, the bridges' pins and the JTAG pins): a line that had a pad's signal after all
# would follow. Every macrocell that the design does not otherwise use has pin 48 as its only
# term (Design.fill), so its feedback is the complement of pin 48, which is among those pins:
# a line that had a feedback would follow too. (MC78, shown on pin 79 by MC125, is one of them:
# the control of that.)
#
# A term whose only input is such a line, in block D: of a line at GND1, MC57 (pin 36) has the
# line and MC59 (pin 35) its complement; of a line at GND0, MC61 (pin 34) and MC50 (shown on
# pin 80).
#
# Global output enables. The ATF1508AS's entry has GND1 for these muxes and no GND0. GOE2 and
# GOE3 are left at GND1, GOE2 with its polarity option off and GOE3 with it on; MC105 (pin 68)
# is enabled by GOE2 and MC107 (pin 69) by GOE3. MC109 (pin 70), enabled by GOE1 from pin 18,
# is the control. What is read is the control cell of each pin: the device's own enable.
#
# The feedback of a macrocell that the fitter left unused (MC113, left as it is), read by MC123
# (pin 77). Such a macrocell has xor_a_mux sum, xor_b_mux VCC_pt12, xor_invert on and no term
# that is powered: docs/options/logic.rst gives its combinatorial function as 0.

from util.bscancase import Case

P, N, X = 44, 45, 48        # pin 44 lets the complement of the line through, pin 45 the line;
                            # pin 48 is the term of the macrocells not otherwise used
GND0_LINES = {'ABCD': [2, 3, 14, 15, 16, 17, 25, 28, 29, 32, 33, 34, 35],
              'EFGH': [2, 3, 14, 15, 16, 17, 24, 28, 29, 32, 33, 34, 35]}
GND1_LINE = dict(zip('ABCDEFGH', [5, 8, 11, 19, 22, 27, 30, 31]))
PADS = {'A': [16, 27, 25, 46], 'B': [22, 21, 20, 17], 'C': [31, 30, 29, 28],
        'D': [41, 40, 39, 37], 'E': [49, 50, 51, 52], 'F': [57, 58, 60, 61],
        'G': [63, 64, 65, 67], 'H': [73, 74, 75, 76]}
ONLY = {'GND1': (36, 35), 'GND0': (34, 80)}
# A macrocell that reads a line has to be of the line's block. Where the block has no pin left
# that a design may drive on this bench (all eight of block A go to its Pico, and one of block
# D), the reader is a macrocell without one, and a macrocell of another block shows it
# (Design.show): {the pin that shows: the reader}
BURIED = {16: 'MC1', 27: 'MC2', 25: 'MC3', 46: 'MC4', 80: 'MC50'}
GOE_OFF, GOE_ON, GOE_CONTROL, GOE_DRIVER = 68, 69, 70, 18
UNUSED, UNUSED_SHOWN = 'MC113', 77
FILLED, FILLED_SHOWN = 'MC78', 79

# the I/O pins that a case may drive on the bench of 2026-12-23 (twelve more went to its Pico)
IO = [22, 21, 20, 18, 17, 16, 31, 30, 29, 28, 27, 25,
      41, 40, 39, 37, 36, 35, 34, 44, 45, 46, 48, 49, 50, 51, 52, 57, 58, 60, 61,
      63, 64, 65, 67, 68, 69, 70, 73, 74, 75, 76, 77, 79, 80]
READ = {pin for pins in PADS.values() for pin in pins} | set(ONLY['GND1']) | set(ONLY['GND0']) \
    | {GOE_OFF, GOE_ON, GOE_CONTROL, UNUSED_SHOWN, FILLED_SHOWN}
OTHERS = [pin for pin in IO if pin not in READ and pin not in (P, N)]


def gnd0_lines(block):
    """The three lines of a block that are put at GND0."""
    index = 'ABCDEFGH'.index(block)
    lines = next(found for blocks, found in GND0_LINES.items() if block in blocks)
    return [lines[(3 * index + n) % len(lines)] for n in range(3)]


def reader_of(d, pad):
    """Make the macrocell that reads a line and is shown on `pad`; its name."""
    if pad not in BURIED:
        return d.macrocell(pad)
    reader = BURIED[pad]
    d.macrocell(reader, **({'oe_mux': 'GND'} if 'oe_mux' in d.device['macrocells'][reader]
                           else {}))
    d.show(reader, pad)
    return reader


def design(d):
    # every line first, so that no signal is routed onto one of them
    lines = {}
    for block in PADS:
        lines[block] = [d.line(block, line, 'GND0') for line in gnd0_lines(block)]
        lines[block].append(d.line(block, GND1_LINE[block], 'GND1'))
    for block, pads in PADS.items():
        for pad, line in zip(pads, lines[block]):
            reader = reader_of(d, pad)
            d.term(reader, 'PT1', '!' + line, d.net(P))
            d.term(reader, 'PT2', line, d.net(N))
    for (straight, complement), line in ((ONLY['GND0'], lines['D'][0]),
                                         (ONLY['GND1'], lines['D'][3])):
        d.term(reader_of(d, straight), 'PT1', line)
        d.term(reader_of(d, complement), 'PT1', '!' + line)

    d.glob('GOE1', mux='M24_PAD', invert='off')
    d.glob('GOE2', mux='GND1', invert='off')
    d.glob('GOE3', mux='GND1', invert='on')
    d.macrocell(GOE_CONTROL, oe_mux='GOE1')
    d.macrocell(GOE_OFF, oe_mux='GOE2')
    d.macrocell(GOE_ON, oe_mux='GOE3')

    options = d._options(UNUSED)
    assert (options['xor_a_mux'], options['xor_b_mux'], options['xor_invert'],
            options['pt_power'], options['fb_mux']) == ('sum', 'VCC_pt12', 'on', 'off', 'comb')
    d.macrocell(UNUSED_SHOWN)
    d.term(UNUSED_SHOWN, 'PT1', d.fb(UNUSED))
    d.macrocell(FILLED_SHOWN)
    d.term(FILLED_SHOWN, 'PT1', d.fb(FILLED))
    assert FILLED in d.fill(d.net(X), keep=(UNUSED,))


def line_steps(pads):
    """The readings of pads that read a line: outcome A is the line low, B the line high."""
    out = []
    for level in (0, 1):
        out += [
            ('drive', {P: 0, N: 0, **{pin: level for pin in OTHERS}}),
            ('check', {FILLED_SHOWN: level, **{pad: 1 for pad in pads}}),
            ('drive', {P: 1}), ('read', {pad: {'A': 0, 'B': 1} for pad in pads}),
            ('drive', {P: 0, N: 1}), ('read', {pad: {'A': 1, 'B': 0} for pad in pads}),
        ]
    out.append(('drive', {P: 0, N: 0, **{pin: 0 for pin in OTHERS}}))
    return out


def only_steps(straight, complement):
    out = []
    for level in (0, 1):
        out += [('drive', {P: level, N: level, **{pin: level for pin in OTHERS}}),
                ('check', {FILLED_SHOWN: level}),
                ('read', {straight: {'A': 1, 'B': 0}, complement: {'A': 0, 'B': 1}})]
    out.append(('drive', {P: 0, N: 0, **{pin: 0 for pin in OTHERS}}))
    return out


CASES = [
    Case(f"gnd0_block_{block.lower()}",
         f"Block {block}, lines {', '.join(map(str, gnd0_lines(block)))} at GND0: is each line "
         f"low, whatever the pins are?",
         A="yes", B="no: high",
         steps=line_steps(PADS[block][:3]))
    for block in PADS
] + [
    Case(f"gnd1_block_{block.lower()}",
         f"Block {block}, line {GND1_LINE[block]} at GND1: is the line low, whatever the pins "
         f"are?",
         A="yes", B="no: high",
         steps=line_steps(PADS[block][3:]))
    for block in PADS
] + [
    Case(f"{value.lower()}_only_input",
         f"A product term whose only input is a line at {value}, and one whose only input is "
         f"the complement of that line (block D)",
         A="the first is 0 and the second 1: the line is low",
         B="the first is 1 and the second 0: the line is high",
         steps=only_steps(*ONLY[value]))
    for value in ('GND1', 'GND0')
] + [
    Case('goe_gnd1_off', "A global output enable whose mux is at GND1, polarity option off "
         "(GOE2): is an output that it enables ever enabled?",
         A="no", B="yes: always",
         steps=[('drive', {GOE_DRIVER: 0}), ('check', {GOE_CONTROL: 0}, 'enable'),
                ('read', {GOE_OFF: {'A': 0, 'B': 1}}, 'enable'),
                ('drive', {GOE_DRIVER: 1}), ('check', {GOE_CONTROL: 1}, 'enable'),
                ('read', {GOE_OFF: {'A': 0, 'B': 1}}, 'enable'),
                ('drive', {GOE_DRIVER: 0})]),
    Case('goe_gnd1_on', "A global output enable whose mux is at GND1, polarity option on "
         "(GOE3): is an output that it enables always enabled?",
         A="yes", B="no: never",
         steps=[('drive', {GOE_DRIVER: 0}), ('check', {GOE_CONTROL: 0}, 'enable'),
                ('read', {GOE_ON: {'A': 1, 'B': 0}}, 'enable'),
                ('drive', {GOE_DRIVER: 1}), ('check', {GOE_CONTROL: 1}, 'enable'),
                ('read', {GOE_ON: {'A': 1, 'B': 0}}, 'enable'),
                ('drive', {GOE_DRIVER: 0})]),
    Case('unused_feedback', f"The feedback of a macrocell that the fitter left unused "
         f"({UNUSED}): 0 or 1?",
         A="0, as docs/options/logic.rst gives it for the options of such a macrocell",
         B="1",
         steps=[('drive', {P: 0, N: 0, X: 0}), ('check', {FILLED_SHOWN: 0}),
                ('read', {UNUSED_SHOWN: {'A': 1, 'B': 0}}),
                ('drive', {X: 1}), ('check', {FILLED_SHOWN: 1}),
                ('read', {UNUSED_SHOWN: {'A': 1, 'B': 0}}),
                ('drive', {X: 0})]),
]
