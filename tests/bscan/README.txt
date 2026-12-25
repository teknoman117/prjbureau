Questions put to a chip over boundary scan (util/bscan.py, util/bscancase.py;
docs/tools/bscan.rst).

Without a chip, two things are checked: every design builds from its case.py to
the design.jed beside it, keeps the JTAG pins, and its cases drive only pins
they may (python3 -m util.bscancase check); and every case tells its two
outcomes apart when a stand-in for OpenOCD reads back what each outcome says
(python3 -m unittest util.test_bscan util.test_bscancases). Neither says anything
about a device: that is what a bench session is for. What every case read on a
chip is in results.txt, with the device and the date.

The same as data, for a reader that does not run Python (a simulator that
replays the cases against the fuse maps): python3 -m util.bscancase data writes

  cases.json    every case.py step by step: for each directory its design.jed
                (with a digest) and whether it is in the session; for each case
                its question, its two outcomes, the bridges it needs and its
                steps, one object a step, pins as pin numbers of the package.
                A reading names its cell: output (what the design would drive),
                input (the level on the pin) or control (the device's own
                enable), and whether the boundary register has the pins then
                (extest) or the device runs (sample). The file's `about` and
                `steps` say what each kind of step does and when a case
                passes.
  results.json  what results.txt records of the chip, reading by reading: for
                each case of the last session its verdict and outcome and one
                entry for each pin of each step that reads (the step's index,
                the pin, the cell, the value). Taken from the record's lines,
                never from what a case expects.
  read.json     which cases were read as they are now: a digest of each one's
                design and steps at the time. A case that has changed since, or
                was never read in its present form, has no readings in
                results.json and is listed there under `not_given`. After a
                bench run is written into results.txt:
                python3 -m util.bscancase data --read pico DIRECTORY ...

One file each, not one a directory: a replay reads the whole set, and a change
of a case shows as one diff beside the case.py. util/test_bscandata.py holds the
data to the Python (every step of cases.json is the case.py's, and the other way
round) and to the record (the readings of a case, put back together, are its
line in results.txt), and python3 -m util.bscancase check says if a file is not
what the tool writes.

Not in results.json: the 27 cases of predicted and predicted_uim. Both
directories were rearranged when the Pico came (its pins taken out of them), and
were read only before that; their lines in results.txt are of the earlier
arrangement.

The bench (bench.json): an ATF1508AS in PLCC84 on a breakout board, and an
FT232H as the JTAG adapter (OpenOCD, interface/ftdi/um232h.cfg, 400 kHz). What
the board itself has on the chip's pins:

  pin 83  its oscillator (66.6 MHz; bench.json `oscillator` has where the number
          is from): the first global clock pin is always clocked
  pin 84  its jumper for 12 V (to recover a device without JTAG pins), in its
          normal position
  pin 4   its LED: no design drives this pin and the boundary register does not

Since 2026-12-23 a Raspberry Pi Pico is wired to the board (the owner's wiring):

  GPIO8  pin 4     GPIO9  pin 5     GPIO10 pin 6     GPIO11 pin 8
  GPIO12 pin 9     GPIO13 pin 10    GPIO14 pin 11    GPIO15 pin 12
  GPIO16 pin 24    GPIO17 pin 15    GPIO18 pin 81 (the third global clock)
  GPIO19 pin 33

  Its regulator is the chip's I/O supply: VCCIO is 3.3 V, and there is none
  while the Pico has no power. The sessions before that date ran on the bench
  as it was then (results.txt says which readings are of which bench).

  The Pico has this repository's firmware (pico/README.txt: what it does, how
  it is built and flashed, what was measured of it on the board), and
  util/benchpico.py commands it: an outside driver for those pins, which a
  case uses where its question needs one. The pins have two sides, and each
  keeps off while the other has them:
    * the Pico drives or pulls a pin only where the design that the chip holds
      cannot enable an output and the boundary register is not driving
      (util.benchpico.Pico refuses otherwise);
    * the boundary register drives one of these pins only while the Pico is
      released (every one of its pins an input without a pull, by its
      firmware's own word, asked each time), and a design that can drive one
      is programmed only then; the runner releases the Pico before every
      programming and every case (util.bscan.Chip, util.bscan.program);
    * without the Pico (not plugged in, another firmware, or --no-pico) the
      cases that need it, and those in which the boundary register drives one
      of its pins, WAIT: listed and reported as waiting, not run;
    * pin 4 keeps the board's LED and stays in bench.json's `do_not_drive`:
      the chip's side never drives it.
  Until the firmware was on the board and checked there (2026-12-23), all
  twelve were in `do_not_drive`, and 22 cases waited (the global clocks, which
  all have pin 81 in them, and the six values of the global output enable
  muxes whose pad is such a pin). The cases that only happened to use one of
  the twelve were moved to other pins then (cascade, cascade_ends, oe, pt5_oe,
  pt5_oe_goe, goe_off, goe_on, xor_sum, xor_flb, tff_all, ground, predicted,
  predicted_uim, goe_src1 to goe_src9), and stay there. All eight pins of
  logic block A are among the twelve: a macrocell of block A is shown by a
  macrocell of another block that has its feedback as its only term
  (Design.show).
  python3 -m util.bscan ... knows no Pico, so it drives none of these pins;
  util.bscan.pin_probe drives one pin for one scan at each level, to see
  whether something else drives it at that moment (it is how pin 4 can be
  asked).

Bridges. The dedicated inputs have no boundary cell that drives them, so three
wires on the breakout bring a driven I/O pin to each (fitted once, for all
cases):

  from pin  to pin  for                        cases that need it
  54        1       global clear (GCLR)        gclr_off, gclr_on
  55        2       GCLK2 / OE2                clock_enable, latch_ce, goe_pins,
                                               gclk_*
  56        84      OE1                        goe_pins

  * The I/O end (54, 55, 56) is driven by the boundary register only. No
    design enables the output of its macrocell (MC83, MC85, MC86):
    util.bscan refuses to program a fuse map that does, and a case may drive
    such a pin only if it names the bridge.
  * While nothing drives an I/O end, its bus keeper holds it and the dedicated
    pin with it at the last level.
  * `python3 -m util.bscan bridges` checks one bridge at a time: it drives the
    I/O end to 0, 1, 0 and reads both ends each time. At the first reading
    that is not the level driven (a missing or wrong wire, or something else
    driving the node) it releases the pin and reports the bridge. Every case
    without a bridge runs without them (--no-bridges).

A directory with a case.py is one design and the questions asked of it; see
util/bscancase.py for what a case is. base.jed is the fuse map every design
starts from (base.py builds it with the vendor fitter); a design.jed is made
from it with the names of the database alone, by `python3 -m util.bscancase
build`.

  selftest      what the boundary cells capture and drive (no case; util.bscan)
  ff            flip-flop edge, latch level
  clock_enable  the clock enable (bridge to pin 2)
  reset_set     the register after programming; reset and set together
  xor_sum       the XOR term, 16 combinations, pt1_mux sum
  xor_flb       the same, pt1_mux flb
  tff           the register in the XOR term: a T flip-flop
  cascade       which neighbour, how far, the eighth into the ninth
  fast_pt2      PT2 as the fast input and in the sum
  oe            VCC_pt5 with PT5 in the sum; a disabled output's pad input;
                open collector
  goe_off/_on   the six global output enables from I/O pads, both polarities
  goe_pins      OE1 and OE2 into GOE1 and GOE4 (bridges to pins 84 and 2)
  gclr_off/_on  the global clear, both polarities (bridge to pin 1)
  pterm         a product term with every fuse 0, every fuse 1, pt_power off
  goe_sel2..5   more values of the global output enable muxes (every one that the
                database names and the register can drive in this package)
  gclk_sel1..3  which pin feeds each global clock network (bridge to pin 2)
  gclk_off/_on  the global clocks' polarity (bridge to pin 2)
  pt5_oe        PT5 with pt5_mux as_oe and pt5_func oe where oe_mux is GND or a
                global output enable
  fast_pt2_xor  PT2 as the fast input with pt2_mux at xor
  latch_ce      a latch with its clock enable at 0 (bridge to pin 2)
  clk_vcc       a flip-flop and a latch whose clock is constantly 1
  cascade_ends  the last macrocell of a block into the first of the next and of
                its own
  gclk_fourth   the unnamed combination of a global clock mux (bridge to pin 2)
  fastin_cascade  a macrocell whose register loads its pad, handing its product
                terms on, at the start and in the middle of a chain, and not
                handing on; three lenders in a row
  foldback      the foldback: one level, two levels, of an input register, of a
                macrocell that hands its sum on
  tff_all       the register with xor_b_mux ff_qn under all sixteen settings of
                pt1_mux, pt2_mux, xor_a_mux and xor_invert
  pt5_oe_goe    pt5_oe for GOE2 to GOE6
  ground        lines at GND0 (three in every block, all 13 that have one) and at
                GND1 (one in every block), read while the pads and the feedbacks
                change; a term with such a line as its only input; a global
                output enable at GND1; the feedback of an unused macrocell
  predicted     NOT in the session: what util.layout says of places that the fitter
                never used (notes/layout.txt), run by name:
                python3 -m util.bscancase run predicted
                d_mux and dfast_mux of macrocells without a pin, which the
                database has from the layout rule and not from a fit (its
                `derived` node), set by name; and two interconnect positions
                that the database does not name, set by number
  predicted_uim NOT in the session: MC88_FB at its predicted position in five
                more blocks, and fourteen more of the unnamed positions, run by
                name: python3 -m util.bscancase run predicted_uim
  goe_survey    NOT in the session, and not cases: a survey of what every position
                of the six global output enable muxes selects (its own
                README.txt, readings and results; python3 -m util.goesurvey)
  goe_src1..9   the 47 values of those muxes that the survey found and that the
                database has from it (its `measured` node), set by name, one
                of each network in a design
  goe_gnd0_off/_on  GND0 of those muxes, by name, both polarities
  goe_jtag_fb1/2  the four values that are the feedback of a macrocell of a JTAG
                pin, by name, with that macrocell untouched (always enabled)
  goe_sel6/7    the six values of those muxes whose pad is a pin of the
                bench's Pico (the boundary register drives the pad, the Pico
                released)
  pico_clock    with the Pico: a counter and a flip-flop on the third global
                clock with exact numbers of pulses at up to 31.25 MHz; the clock,
                its half and its sixteenth counted as they come out of the
                running design
  pico_pins     with the Pico, the design running and the boundary register only
                sampling: an output that drives and lets go; a level on a pad
                whose output is off; an input register with the level there
                before the edge; a pad that nothing drives, without a load and
                against the Pico's pull-down and pull-up (the pin keeper)
  pico_keeper   with the Pico, termination bus_keeper (as every other design):
                a pad driven and let go, read five seconds later
  pico_highz    with the Pico, termination high_z: the same, and the Pico's
                pull-down and pull-up against the level the pad was left at
  pico_ring     with the Pico: ring oscillators through a feedback (three and
                five stages), a cascade, a foldback, a pin with slew_rate fast
                and one with slow, a sixteenth of each counted; each against the
                period that timing.json gives (docs/timing.rst)
  pico_ring_direct  with the Pico: the same rings counted edge by edge, without
                the chip's dividers: sixteen times the count of pico_ring has to
                be the count here
  pico_ring_single  with the Pico: the same rings one at a time (pins 15, 24, 33
                choose), each with the ring itself and its sixteenth on two pins
                at once: does it run alone, and is the one count sixteen times
                the other

The bench session (about fifteen minutes):

  1. Before it starts: the chip powered, and the Pico (its I/O supply) with its
     firmware (python3 -m util.benchpico answers prjbureau-bench-pico 3); the
     adapter on USB; no other OpenOCD running; the three bridges fitted (or use
     --no-bridges in step 3). After any change to the Pico's wiring or
     firmware: python3 -m util.benchpico check.
  2. python3 -m util.bscancase check          # no chip: must print no problem
  3. python3 -m util.bscancase session        # bridges, self-test, every case
     It stops if a bridge is missing. It prints the self-test's readings, then
     PASS or FAIL for each case with its readings, and a summary. At the end
     the chip holds base.jed and OpenOCD has ended.
  4. To see a case fail: python3 -m util.bscancase run ff --expect ff_edge=B
     (the outcome it does not have).

Only the fuse maps of this directory are ever programmed, and only if they keep
the JTAG pins as JTAG pins: util.bscan.checked_fuse_map.
