The firmware of the bench's Raspberry Pi Pico
=============================================

Since 2026-12-23 a Raspberry Pi Pico (RP2040) is wired to twelve pins of the
bench's ATF1508AS (../README.txt, ../bench.json), and its 3.3 V regulator is the
chip's I/O supply. This directory is the firmware that makes the Pico an
instrument for the cases: an outside driver for those pins, commanded over its
USB serial port by util/benchpico.py. It is this repository's; nothing here is
a vendor's or a third party's binary, and no built image is kept.

    protocol/     the commands (parsing, the clock divider), without hardware:
                  tested on the host
    src/main.rs   the firmware: the pins, the PIO programs, USB

On the board since 2026-12-23 (flashed with picotool, as below), and checked
there before any case used it: `python3 -m util.benchpico check`, whose
readings are in ../results.txt and summed up under "Checked on the board".
The version that `id` answers is 3: the checks and the first case found a
defect in each of the two images before it (see there), and the runner takes
no board that answers with an older one.

What it does
------------

At power-up and after every reset GPIO8 to GPIO19 are inputs without a pull
(made so before the clocks are started; in the RP2040's own reset state, and in
its boot ROM, the pads have their weak pull-downs). They return to that on
`release`, when the host closes the port (it drops DTR: util/benchpico.py
opens the port with HUPCL, so that a close, and the end of the process, do),
and when the host has sent nothing for ten seconds. So whenever the runner is
not using the Pico, it drives nothing and pulls nothing, and the boundary
register and the designs have the pins.

One line a command, one line an answer (`ok`, with a value where there is one,
or `err` and the reason). Only GPIO8 to GPIO19 are accepted.

    id                      ok prjbureau-bench-pico 3
    in GPIO                 the pin an input without a pull
    pull GPIO up|down       the pin an input with the RP2040's pull-up or
                            pull-down (50 to 80 kilohms in its datasheet): a
                            load on the pin, not a driver
    out GPIO LEVEL          the pin drives 0 or 1
    read                    ok and twelve digits: the levels of GPIO8 .. GPIO19
    state                   ok and twelve letters, GPIO8 first: i an input
                            without a pull, u and d pulled up or down, o an
                            output, g a clock or pulses. All i: released.
    clock GPIO HZ           a clock on the pin until it is released; ok and
                            the frequency it has (954 Hz to 62.5 MHz: 125 MHz
                            through a divider of 1 to 65536 in steps of 1/256,
                            two cycles a period; a divider that is not a whole
                            number gives periods of unequal length)
    pulses GPIO COUNT HZ    exactly COUNT pulses, the pin driven low before and
                            after (477 Hz to 31.25 MHz; at most a second)
    count GPIO MICROSECONDS ok and the rising edges on the pin in that time (at
                            most a second; the window is closed by the
                            processor; a PIO state machine counts, three of
                            its 8 ns cycles an edge at least). Any of the
                            twelve pins, also one that the Pico drives.
    release                 every pin an input without a pull, nothing running
    bootsel                 release, then restart in the boot ROM (no answer):
                            to take new firmware without the button

The clock and the pulses are PIO programs, so an edge is where the divider puts
it and not where the processor gets to it. GPIO18 is on pin 81, the third
global clock: `clock 18 HZ` is a clock at speed for a design, `pulses 18 N HZ`
an exact number of edges.

Building
--------

Rust, since this machine and a stranger's can build it from the sources alone:
the crates are fetched by cargo and pinned by Cargo.lock (rp2040-hal 0.12.0,
usb-device 0.3, usbd-serial 0.2.2, pio 0.3.0, cortex-m-rt, rp2040-boot2). The C
SDK was the other choice; it is not on this machine, and it would be a second
tree to pin. Built here with rustc 1.99.0 and the target thumbv6m-none-eabi.

    rustup target add thumbv6m-none-eabi
    cd tests/bscan/pico
    cargo build --release             # target/thumbv6m-none-eabi/release/bench-pico
    cargo test -p bench-pico-protocol --target x86_64-unknown-linux-gnu
    cargo clippy --release -- -D warnings

Flashing
--------

An RP2040 takes firmware in its boot ROM (the board shows up on USB as
2e8a:0003 "RP2 Boot" and as a drive named RPI-RP2). It is there when BOOTSEL is
held while the board is plugged in, when the flash is empty, and after the
command `bootsel` of this firmware. With picotool (2.1.1 here), and no more
rights than read and write on the board's USB device node (on this machine the
group `usb` has them):

    picotool load -x target/thumbv6m-none-eabi/release/bench-pico -t elf

`-x` starts the firmware; the board then shows up as a serial port (16c0:27dd,
"prjbureau bench pico"), and python3 -m util.benchpico finds it. Without
picotool: picotool uf2 convert ... -t elf bench-pico.uf2 once, and the .uf2
copied onto the RPI-RP2 drive.

The Pico's regulator is the chip's I/O supply. Flashing and `bootsel` restart
the RP2040, not the regulator: VCCIO stays. Unplugging the Pico takes VCCIO
away: the chip's outputs and pin keepers lose their supply while its core
(the board's 5 V) and the JTAG adapter keep theirs. Never during a
programming; after it, sample the chain before going on.

Checked on the board
--------------------

`python3 -m util.benchpico check` (2026-12-23; the chip an ATF1508AS-10, its
I/O supply the Pico's 3.3 V), every command with its effect seen from the
chip's side. First with tests/bscan/base.jed, which drives none of the pins:

  * The wiring, pin by pin: each GPIO driven to 1 alone, SAMPLE reads 1 on the
    one pin that bench.json has for it and 0 on the eleven others, and 0 when
    it is driven to 0. GPIO8 to GPIO15 are pins 4, 5, 6, 8, 9, 10, 11, 12;
    GPIO16 pin 24, GPIO17 pin 15, GPIO18 pin 81, GPIO19 pin 33.
  * The other way: each pin but pin 4 driven by the boundary register for one
    scan at 0, 1, 0 reads that at its pad cell and at the Pico's `read`.
  * Idle: a pin that the Pico drives to 1 follows the boundary register again
    after `release`, after the port is closed, and after eleven seconds
    without a command; each time `state` says that nothing is held first.
  * Pin 4, where the board's LED is: driven by the Pico to 1 and to 0, the
    chip's pad cell and the Pico read that level, and still read it 0.3 s and
    5 s after the Pico has let go, as pin 5 does beside it. These are logic
    levels read by two inputs, not voltages: what the LED does to the voltage
    on the pin has not been measured, and with it the pin is no place to ask
    about the pin keeper. As a stimulus that the Pico drives, the readings say
    it would serve; no case uses it, and the chip's side still never drives
    it (bench.json's `do_not_drive`).

Then with the design of ../pico_clock (an eight-bit counter on pin 81, the
third global clock, reset and read by the boundary register; the complement of
pin 81 on pin 12, half of the clock on pin 24, a sixteenth on pin 15):

  * `pulses`: 1, 2, 3, 77, 255, 256, 1000, 100001, 200003, 500007 and 1000005
    pulses at 477 Hz to 31.25 MHz: the chip's counter holds the number, modulo
    256, every time. 476 Hz is refused.
  * No edge but those asked for: one pulse after a clock that was stopped
    where it was (twelve times, nine of them stopped high) counts 1; three
    pulses on a pin that was driven to 1 before, and driven to 0 after, count
    3.
  * `clock`: at 954 Hz, SAMPLE sees pin 81 at both levels and the counter
    moves; released at 0, neither. 953 Hz is refused. At 62.5 MHz the chip
    still divides: its sixteenth is counted right (390630 edges in 100 ms).
  * `count` against the Pico's own clock, on the clock's pin itself and
    through the chip on pin 12, 100 ms: every edge from 954 Hz to 41.67 MHz
    (125 MHz / 3), the count off by no more than 51 edges (at 41.67 MHz:
    1.2 us of the window). At 50 MHz and at 62.5 MHz it reads half: the
    counter's limit is between 41.67 MHz and 50 MHz. Windows of 1 ms, 10 ms
    and 1 s at 1 MHz: right to one edge. No clock: 0.

One more limit, found by the ring oscillator cases and not by the check: a
count is the pin's own only where the wires beside it are quiet. With six
outputs of the chip switching at 17 to 30 MHz on six of the Pico's pins at
once, each on its own time, the counts were up to twice what the signals
had (../pico_ring_direct against ../pico_ring_single, where one signal
changes at a time and the counts are right to 16.00 in 16; docs/timing.rst).
That the wires disturb each other is the likely reason and was not shown
(how the twelve wires run on the bench was not looked at); what was shown is
that the excess goes away with one signal at a time.

What the checks and the first case found, and what was changed for it:

  * The first image (version 1) answered every `pulses` with "the pulses did
    not end in time": it waited for a flag of the state machine that is not
    the one for a stall on the empty queue. Version 2 asks the right one.
    No case ran with version 1.
  * Version 2 could give the chip one edge too many. The PIO block keeps a
    level for every pin, which is what a pin drives from the moment it is
    handed to the block, and a clock that is stopped while high leaves a 1
    there: the next `pulses` on that pin began with the pin going high as it
    changed hands, was then made low, and sent its pulses. The first case to
    run with the Pico, pico_pulses_1, read 2 for one pulse (the firmware check
    before it had ended with a clock); a clock stopped high and then one
    pulse counted 2 eight times of eight, a clock stopped low 1 four times
    of four. Version 3 makes the block's level for the pin low before the
    pin changes hands, and puts an output's level into its latch before its
    driver is enabled; the check now asks for both. The cases that had run
    before with version 2 (the 22 in which only the boundary register
    drives) do not use `pulses` or `clock`.
  * Closing the port did not release the pins: util/benchpico.py had opened
    it without HUPCL, so DTR stayed up, and only the ten seconds would have
    released them. The first run of the check did not see that: it drove the
    pin from the chip's side for one scan to see whether the Pico had let
    go, the pin read 0, and it said "let go" while the Pico was still driving
    1 against it: a contention of some milliseconds on pin 5, and a wrong
    verdict. The check now asks the firmware (`state`) first and moves the
    pin only if the firmware says it holds nothing; that is how the second
    run found it.

The runner's side
-----------------

util/benchpico.py: `find()` takes the serial port that is the firmware's USB
device (16c0:27dd) and answers `id` as above (anything else is refused, and a
port that is another device is not written to); `Pico.drive`, `pull`, `read`,
`state`, `clock`, `pulses`, `count`, `release` take the CPLD's pin numbers.
`StandIn` is the firmware's behaviour without a board, for the tests
(util/test_benchpico.py).

The twelve pins have two sides, and the rule is the runner's
(bench.json: `pico`):

  * The Pico drives or pulls a pin only after `attach(design, chip)`, and only
    if the design that the chip holds cannot enable that pin's output and the
    boundary register is not driving it (util.benchpico.Pico).
  * The boundary register drives one of these pins only while the Pico is
    released: all twelve inputs without a pull, by the firmware's `state`,
    asked before every such drive (util.bscan.Chip). Without a Pico to ask,
    it does not drive them.
  * Before every programming the Pico is released and has to say so; a design
    that can enable an output on one of these pins is not programmed without
    a Pico to ask (util.bscan.program). The cases that need the Pico, and
    those in which the boundary register drives one of its pins, wait when
    it is not there (util.bscancase).
  * Pin 4 keeps its LED and stays in `do_not_drive`: the chip's side never
    drives it.

The cases that use it
---------------------

Steps of a case for the Pico are in util/bscancase.py (`pico_drive`,
`pico_pull`, `pico_pulses`, `pico_clock`, `pico_read`, `pico_count`, ...).
The directories:

    ../pico_clock   a counter and a flip-flop on the third global clock, with
                    exact numbers of pulses at up to 31.25 MHz, and the clock
                    seen coming back out of a running design
    ../pico_pins    a running design's pins from outside: an output that
                    drives and lets go, a level on a pad whose output is off,
                    an input register with the level there before the edge,
                    the pin keeper against a pull
    ../pico_keeper, ../pico_highz
                    a pad that nothing drives, with the keeper and without
    ../pico_ring, ../pico_ring_direct, ../pico_ring_single
                    ring oscillators through a feedback, a cascade, a foldback
                    and a pin, counted three ways, against timing.json

The cases that the boundary register can do alone stay its own: the global
clock cases and the output enable values on pins 81, 6, 8, 9, 15 and 33
waited while those pins were not to be driven at all; they run now with the
boundary register driving those pins and the Pico released.

Not done: open collector and slew rate as edges (a `count` window is too
coarse for an edge; the slew rate shows in the pin rings), and a setup or hold
time (two commands are milliseconds apart).

A cold power-up of the chip is not to be had from it: the Pico can take the I/O
supply away only by losing its own power, and it does not switch the chip's
core supply.
