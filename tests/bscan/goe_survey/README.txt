What do the positions of the ATF1508AS's global output enable muxes select?
============================================================================

Each of the six global output enable networks (GOE1 to GOE6) has a mux of 27
fuses, one fuse a source: a value that the database names has exactly one fuse
at 0. The database names 27 of the 162 positions (24 I/O pads, the two
dedicated enable pins, one feedback), because the fitter, with the input that
prjbureau gives it for this device, takes only those. This directory asks a
chip for the others. It is a survey, not a set of cases: there is no pair of
outcomes written beforehand for a position; the method and its controls are
fixed here beforehand, and then the readings are recorded.

It is not part of the session of util.bscancase: its designs set fuses that the
database does not name. It is run by name (python3 -m util.goesurvey), on the
bench of ../bench.json, with the three bridges.


The method
----------

A design puts each of the six networks at one position of its mux (polarity
option off) and has six outputs, each enabled by one network. What is read is
the control cell of each output's pin in the boundary register: the device's
own enable (the self-test of util.bscan shows that it is).

So that a source can be recognised, every macrocell answers to a number:

  * Seven pads, driven by the boundary register, carry a 7-bit code. Every
    macrocell has one product term, the code that is its own, and xor_invert
    on, so that its feedback is that term: for any code exactly one macrocell's
    feedback is 1. This includes the macrocells without a pin, the one of the
    board's LED and those of the bridges (outputs off), and the six outputs
    themselves.
  * The four macrocells of the JTAG pins are left exactly as the fitter left
    them: no term, no option of theirs is touched (the survey checks that
    their fuses are those of ../base.jed, on top of the guard of util.bscan).
    They answer to nothing; one of their four codes is code 0. Their feedback
    is constant: a position that selects one cannot be recognised here.

The stimulus, 176 states, each read twice in a row (two passes):

  code 0 .. code 127   the code on the code pads, every other pad that may be
                       driven at 0
  pin P                at code 0: pad P at 1 by itself (the 46 pads that may
                       be driven and are no code pad)
  rest 0, rest 1       at code 0: all of those pads at 0, all at 1

The pads that may be driven are the I/O pins of the package but the board's
LED (pin 4), the six outputs, and the JTAG pins (which the boundary register
does not have). Pins 54, 55 and 56 start the bridges: driving one drives the
dedicated pin at its other end too (1: GCLR, 2: GCLK2/OE2, 84: OE1).

What a position selects is found by comparison: for every source that the
stimulus moves (124 feedbacks, 53 pads) and for a source that it does not move
(never 1, always 1), the enable that it would give in the 176 states is
computed; no two of these 179 are alike. A position's finding is the one
source whose pattern is exactly what was read, both passes; "unstable" if the
passes differ; "unknown" if no pattern fits (the states that read 1 are then
kept).

Two rounds, with different code pads, different outputs and different codes
for the macrocells, so that a pad that one round cannot drive (an output's own
pad) is driven in the other, and every finding of a feedback is made twice
with different codes:

  round 1   code pads 41 40 39 31 30 29 28; outputs 12 11 10 22 21 20;
            a macrocell's code is its number less 32 (modulo 128)
  round 2   code pads 44 45 46 49 50 58 61; outputs 73 74 75 63 64 65;
            a macrocell's code is its number less 48 (modulo 128), its seven
            bits reversed

A round has 27 designs: position p on all six networks, p = 0 to 26.


The controls, first
-------------------

Before the survey, five designs that have the networks at the positions that
the database names (python3 -m util.goesurvey controls): the method has to
find exactly the database's name for every one that the bench can move, and
nothing for the ones it cannot (the pads of the JTAG pins and of the LED; then
the reading is never, always, unstable or unknown, and says nothing):

  GOE1  8 M24_PAD   10 M56_PAD   12 M72_PAD   14 M104_PAD  26 E1_PAD
  GOE2  4 M125_PAD   6 M13_PAD    9 M93_PAD   13 M45_PAD   14 M27_PAD
  GOE3 17 M11_PAD   19 M109_PAD  22 M77_PAD   23 M29_PAD   24 M61_PAD
  GOE4 15 C2_PAD    19 M112_PAD  21 M80_PAD   23 M64_PAD   25 M32_PAD
  GOE5  3 M128_PAD   5 M16_PAD    8 M96_PAD   11 M59_PAD   12 M48_PAD
  GOE6 15 MC16_FB   16 M8_PAD    (then every fuse at 1: has to read never)

  not movable: M112_PAD (TDO), M32_PAD (TDI), M96_PAD (TCK), M48_PAD (TMS),
  M16_PAD (the LED's pin). E1_PAD and C2_PAD are moved through the bridges
  from pins 56 and 55, whose own pads (M86, M85) move with them: such a
  finding reads "M86_PAD or E1_PAD".

And one run with an expectation that is wrong on purpose has to FAIL:
python3 -m util.goesurvey controls 4 --expect GOE1:26=MC3_FB


What is expected, written before the survey was run
---------------------------------------------------

Not much can be predicted, and nothing position by position.

  * On the ATF1502AS and the ATF1504AS, where the fitter's input reaches every
    position, each mux has one position without a signal (GND0), at most one
    dedicated enable pin, and for the rest pads and macrocell feedbacks, about
    half and half (ATF1504AS: 21 pads, 25 feedbacks, 2 dedicated, 6 GND0 in 54
    positions). The ATF1508AS is expected to be like that: many of the 135
    unnamed positions feedbacks, six or so without a signal.
  * The pads named so far are those of the 8th, 11th, 13th and 16th macrocell
    of a logic block (but M59), 24 of the 32 there are. More pads, if there are
    any, are expected among the other eight (M40, M43, M75, M88, M91, M107,
    M120, M123) rather than anywhere else.
  * A source of a mux is often at a position number at which an interconnect
    line of a block has the same signal, or next to it (ATF1502AS: 19 of 24;
    ATF1504AS: 36 of 48; ATF1508AS, the 27 named: 22). Expected to hold for
    most of what is found, not for all.
  * Positions that cannot be identified on this package are expected: a pad
    that has no pin here (32 pads have one only in larger packages, 32 in
    none) cannot be driven, and neither can the JTAG pads, the LED's, and the
    oscillator's pin; a position that selects one reads never or always, or
    unstable for the oscillator.

What the chip read is in results.txt, written after the runs; the readings
themselves are in readings.json, and python3 -m util.goesurvey table computes
the table from them.


After the survey: three kinds of design that its readings call for
-------------------------------------------------------------------

Added on 2026-12-23, after rounds 1 and 2 had been read. The designs are
computed from the readings of those rounds (python3 -m util.goesurvey check
builds them). They were run later that day, on the bench with its Pico, in
rounds 6 to 9 (below); results.txt has what they read.

jtag (rounds 3 and 4; 8 and 9 on the bench with the Pico). Two positions of GOE1 and two of GOE6 always enable.
The pattern of the other sources says that they are the feedbacks of the four
macrocells of the JTAG pins, which rounds 1 and 2 leave untouched. Rounds 3
and 4 are rounds 1 and 2 with a code for those four macrocells as well, for
two designs each: the k-th such position of GOE1 and of GOE6, the other four
networks at a position that the database names, as a control inside the
design. What changes in a macrocell of a JTAG pin, and nothing else:

    pt_power    off -> on            its product terms get power
    xor_a_mux   VCC_pt2 -> sum       (the fuse of cas_mux: sum -> GND)
    PT1                              the macrocell's code

Its output enable stays off (oe_mux GND, and PT5 as the fitter leaves it for a
macrocell that is no output: it goes nowhere), xor_invert is on already, and
jtag_pin_func is not touched. The survey's guard refuses a design of these
rounds in which those macrocells differ from ../base.jed in anything else, and
such a round runs no other kind of design; a programming that does not verify
ends the run there (no second try).

  Why this is taken to be safe: the vendor's fitter does it. Asked on
  2026-12-23 with the JTAG pins kept (python3 -m util.goesurvey evidence, which
  needs the fitter): it places a flip-flop in the macrocell of TDI, of TMS, of
  TCK and of TDO when given the node number, and it uses all four by itself
  for 126 buried flip-flops (there are 124 other macrocells). In every one of
  those fits jtag_pin_func stays jtag, the macrocell's oe_mux is GND with PT5
  as above, and it has pt_power on, xor_a_mux sum and xor_invert on: the
  options of rounds 3 and 4. The fits that prjbureau had kept before say
  nothing either way: of some 339,000, 26 keep the JTAG pins, and none of
  those has logic in such a macrocell.

ground (rounds 1 and 2, or 6 and 7; polarity option on). One position of each network
never enables. One design has every network at that position; with the
polarity option on an output that such a network enables has to be enabled
always, if the source is constantly 0 as that of a position without a signal
is. Read with the option off already (the survey itself).

extra (round 5, or 7). The source of GOE6 position 25, M99_PAD, is the pad of an
output in round 2, so only round 1 named it. Round 5 is round 2 with that
output elsewhere; one design.

Since 2026-12-23 twelve pins of the board go to a Raspberry Pi Pico and are not
to be driven (../README.txt). Rounds 1 to 5 drive some of them (as outputs, or
in the states that move one pad at a time): they stay what the recorded
readings were read with, and are not run again. Rounds 6 and 7 are rounds 1 and
2 for the bench as it is (outputs on pins 22 21 20 17 36 68, and 73 74 75 63 77
65; 165 states, the twelve pins not moved), rounds 8 and 9 those two with a
code for the macrocells of the JTAG pins. Round 7 has no output on pin 64, so it
serves for `extra` as well.

The session that these designs are run in, in this order (about 20 minutes; run
on 2026-12-23, every step as written):

  1. python3 -m util.bscan sample ; python3 -m util.bscan bridges
     (read-only: the adapter, the chain, the three bridges)
  2. python3 -m util.goesurvey run 8 0 --kind jtag
     one design that changes the macrocells of the JTAG pins; it ends with
     base.jed programmed and verified. Then python3 -m util.bscan sample: the
     chain has to answer with its IDCODE. Only then:
  3. python3 -m util.goesurvey run 8 1 --kind jtag
     python3 -m util.goesurvey run 9 --kind jtag
  4. python3 -m util.goesurvey run 6 --kind ground --invert on
     python3 -m util.goesurvey run 7 --kind ground --invert on
  5. python3 -m util.goesurvey run 7 --kind extra
  6. python3 -m util.goesurvey table --write
     python3 -m util.fuzz --from 038-goe_survey     (no chip: the database gets
     what the new readings show, and nothing that they do not)
  7. python3 -m util.bscancase session               (about 11 minutes)
