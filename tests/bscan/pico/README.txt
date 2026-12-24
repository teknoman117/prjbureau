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

NOT YET ON THE BOARD (2026-12-23): it builds and its protocol is tested, but it
has not been flashed, so nothing of it has run on the Pico, and no case uses it
yet. Until it has, the twelve pins stay in bench.json's `do_not_drive`.

What it does
------------

At power-up and after every reset GPIO8 to GPIO19 are inputs without a pull
(made so before the clocks are started; in the RP2040's own reset state, and in
its boot ROM, the pads have their weak pull-downs). They return to that on
`release`, when the host closes the port (DTR), and when it has sent nothing
for ten seconds. So whenever the runner is not using the Pico, it drives
nothing, and the boundary register and the designs have the pins.

One line a command, one line an answer (`ok`, with a value where there is one,
or `err` and the reason). Only GPIO8 to GPIO19 are accepted.

    id                      ok prjbureau-bench-pico 1
    in GPIO                 the pin an input without a pull
    out GPIO LEVEL          the pin drives 0 or 1
    read                    ok and twelve digits: the levels of GPIO8 .. GPIO19
    clock GPIO HZ           a clock on the pin until it is released; ok and
                            the frequency it has (954 Hz to 62.5 MHz: 125 MHz
                            through a divider of 1 to 65536 in steps of 1/256,
                            two cycles a period)
    pulses GPIO COUNT HZ    exactly COUNT pulses, the pin driven low before and
                            after (477 Hz to 31.25 MHz; at most a second)
    count GPIO MICROSECONDS ok and the rising edges on the pin in that time (at
                            most a second; the window is closed by the
                            processor, to a few microseconds; a PIO state
                            machine counts, three of its 8 ns cycles an edge
                            at least: some 40 MHz at most, not measured)
    release                 every pin an input, nothing running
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

The runner's side
-----------------

util/benchpico.py: `find()` opens the serial ports in turn and takes the one
that answers `id` as above (anything else is refused); `Pico.drive`, `read`,
`clock`, `pulses`, `count`, `release` take the CPLD's pin numbers. The Pico
drives a pin only after `attach(design, chip)` and only if the design cannot
enable that pin's output and the boundary register is not driving it.
`StandIn` is the firmware's behaviour without a board, for the tests
(util/test_benchpico.py).

The cases proposed for it (none written yet)
--------------------------------------------

Each asks something that the boundary register and the three bridges cannot:

  1. A flip-flop and a counter clocked at speed. GCLK3 from pin 81 with
     `pulses`: N edges at 1 MHz, 10 MHz, 30 MHz have to count N. Boundary scan
     gives one edge per scan; whether the macrocell counts at speed it cannot
     ask.
  2. The same on GCLK3 as the 16 global clock cases that wait now (pin 81 is in
     every one): the Pico holds or pulses pin 81 where the boundary register
     did.
  3. The six values of the output enable muxes whose pad is a Pico pin
     (goe_sel6, goe_sel7): the Pico drives the pad.
  4. A running design's pins, seen from outside: outputs that drive and
     release while the design, not the boundary register, has the pins
     (the boundary register's readings are of its own cells; this is the pin).
  5. A level put on a released pad from outside while the design runs: the
     disabled-output case and the fast input register in normal mode, with a
     real setup before a real clock edge.
  6. Ring oscillators through a feedback, through a cascade, through a
     foldback and through a pin, counted with `count`: periods to hold against
     the sums of timing.json (tPD, tLAD, tSEXP, tPEXP), which nothing has
     checked on a chip. The counter's own limit has to be measured first, with
     a `clock` of the Pico looped to `count`.
  7. The pin keepers at 3.3 V: a pad driven, released by everything, and read
     again later by the Pico (which has no pull) and by SAMPLE.
  8. Open collector at speed and slew rate: an edge of an output timed by
     `count` windows is too coarse; left out unless a use is found.

A cold power-up of the chip is not among them: the Pico can take the I/O
supply away only by losing its own power, and it does not switch the chip's
core supply.
