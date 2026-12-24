-m util.bscan, -m util.bscancase
################################

.. argparse::
   :ref: util.bscan.arg_parser
   :prog: python3 -m util.bscan

.. argparse::
   :ref: util.bscancase.arg_parser
   :prog: python3 -m util.bscancase

How it works
============

``util.bscan`` reads and drives the pins of a device through its boundary register. The register (its length, the order and kind of its cells, the pin of each) and the instructions come from the vendor's BSDL file for the part and the package (``bsdl/``); nothing about a device is written into the tool. It reaches the JTAG adapter through `OpenOCD <https://openocd.org/>`_, a separate program that it starts and talks to over its Tcl port.

``sample()`` reads every pin with the device running (the ``SAMPLE`` instruction). ``drive()`` takes the pins over (``EXTEST``): the pins named are driven, every other pin is released; ``read()`` then reads the register, and ``release()`` gives the pins back. A reading of a pin has up to three parts, named for the cell they come from: ``pad`` (the input cell), ``core`` (the output cell) and ``enable`` (the control cell).

What the cells do was read from an ATF1508AS on 2026-12-22 with ``python3 -m util.bscan selftest``, which programs a design made for the question (``tests/bscan/selftest``): an input cell reads the level on its pin, and what is driven on a pin that the register drives; an output cell reads what the design would drive, also while the pins are taken over, and a level driven onto another pin reaches the design then; a control cell reads the device's own enable of its pin; and while the pins are taken over the design's outputs do not reach them.

The tool programs a fuse map only after ``util.bscan.checked_fuse_map`` has passed it: it has to be a file of ``tests/bscan/``, for the device of the bench, with the JTAG pins kept as JTAG pins (:fuse:`jtag_pin_func`), and it may not drive a pin that the bench says is not to be driven. Nothing is sent before that. Programming is ``util.fuseconv``'s vendor flow, played by OpenOCD.

``util.bscancase`` runs the cases of ``tests/bscan/``: questions about what a device does, each with two outcomes and the readings that tell them apart; ``tests/bscan/README.txt`` has the list, the wires that the bench needs, and the session to run; ``tests/bscan/results.txt`` has what every case read on a chip. A pin that the bench says is not to be driven (``do_not_drive`` of ``tests/bscan/bench.json``: pin 4, where the board's LED is) is refused twice: no fuse map that enables its output is programmed, and the boundary register does not drive it.

Since 2026-12-23 a Raspberry Pi Pico is wired to twelve pins of the bench's chip (its regulator is also the chip's 3.3 V I/O supply), as an outside driver for the questions that need one: a clock at speed, an exact number of pulses, a level on a pad while the design runs, an edge count. Its firmware is ``tests/bscan/pico`` (commands over its USB serial port; idle, it drives nothing and pulls nothing; ``tests/bscan/pico/README.txt`` has what was measured of it on the board), and ``util.benchpico`` is the runner's side of it. The twelve pins have two sides, and each keeps off while the other has them. The Pico drives or pulls a pin only where the design that the chip holds cannot enable an output and the boundary register is not driving. The boundary register drives one of these pins only while the Pico is released, which is asked of the firmware each time; a design that can drive one is programmed only then; and the runner releases the Pico before every programming and every case. Without the Pico, the cases that need it wait, and so do those in which the boundary register drives one of its pins: they are listed and reported as waiting, not run. ``python3 -m util.benchpico check`` asks the board itself: the wiring pin by pin in both directions, the idle rule, and every command of the firmware against a counter in the chip.

``util.goesurvey`` is a survey rather than a set of cases: it asks a chip what each position of the ATF1508AS's global output enable muxes selects (``tests/bscan/goe_survey/``; :ref:`the result <schema-goe-survey>`).
