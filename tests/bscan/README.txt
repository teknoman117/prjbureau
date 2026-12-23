Questions put to a chip over boundary scan (util/bscan.py, util/bscancase.py;
docs/tools/bscan.rst).

STATE: NOT YET RUN ON A CHIP. Everything here was written and checked without
one: every design builds from its case.py to the design.jed beside it, keeps
the JTAG pins, and its cases drive only pins they may (python3 -m
util.bscancase check); and every case tells its two outcomes apart when a
stand-in for OpenOCD reads back what each outcome says (python3 -m unittest
util.test_bscan). No case has an answer yet, and nothing in docs/ rests on one.
What the boundary cells capture and drive on a chip is not established either:
the self-test below is the first thing a bench session does.

The bench (bench.json): an ATF1508AS in PLCC84 on a breakout, an FT232H as the
JTAG adapter (OpenOCD, interface/ftdi/um232h.cfg, 400 kHz). Pins 4, 5, 80 and 81
are wired to an Arduino and are never driven, by a design or by the boundary
register; pin 83 has the board's oscillator.

Bridges. The dedicated inputs have no boundary cell that drives them, so three
wires on the breakout bring a driven I/O pin to each (fitted once, for all
cases):

  from pin  to pin  for                        cases that need it
  54        1       global clear (GCLR)        gclr_off, gclr_on
  55        2       GCLK2 / OE2                clock_enable, goe_pins
  56        84      OE1                        goe_pins

  * The I/O end (54, 55, 56) is driven by the boundary register only. No
    design enables the output of its macrocell (MC83, MC85, MC86):
    util.bscan refuses to program a fuse map that does, and a case may drive
    such a pin only if it names the bridge.
  * Pins 1, 2 and 84 are also wired to the Arduino (D8, D9, A5). With the
    bridges fitted the Arduino has to be disconnected from them, or powered
    with its bench firmware idle (every line an input, as after its reset).
  * `python3 -m util.bscan bridges` drives each I/O end to 0, 1, 0 and reads
    the dedicated pin's own input cell: a missing or wrong wire is reported as
    such. Every case without a bridge runs without them (--no-bridges).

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
  predicted     NOT in the session: three predictions of util.layout (notes/layout.txt)
                about fuses that the database does not name, run by name:
                python3 -m util.bscancase run predicted

The bench session, once the adapter is attached (about a quarter of an hour:
18 programmings of about half a minute each, and the scans):

  1. Before it starts: the chip powered; the adapter on USB; no other OpenOCD
     running; the three bridges fitted (or use --no-bridges in step 3); the
     Arduino off pins 1, 2 and 84 or idle; nothing else connected to the
     breakout's I/O pins.
  2. python3 -m util.bscancase check          # no chip: must print no problem
  3. python3 -m util.bscancase session        # bridges, self-test, every case
     It stops if a bridge is missing. It prints the self-test's readings (read
     them first: the cases' readings mean what they say only if a driven pin's
     level reaches the design while the pins are taken over, and a pin's output
     cell then reads what the design would drive), then PASS or FAIL for each
     case with its readings, and a summary. At the end the chip holds base.jed
     and OpenOCD has ended.
  4. To see a case fail: python3 -m util.bscancase run ff --expect ff_edge=B
     (the outcome it does not have).

Only the fuse maps of this directory are ever programmed, and only if they keep
the JTAG pins as JTAG pins: util.bscan.checked_fuse_map.
