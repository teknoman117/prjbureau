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

.. _bscan-data:

The cases and the readings as data
==================================

A case is Python (``tests/bscan/<directory>/case.py``) and what the chip read is text (``tests/bscan/results.txt``). For a reader that runs neither, in particular a simulator that replays the cases against the fuse maps beside them, ``python3 -m util.bscancase data`` writes both as data (``util/bscandata.py``):

``tests/bscan/cases.json``
   ``directories``, in the tool's order: for each its ``directory``, whether the session runs it (``in_session``; the two that are run by name and the self-test's are not), its ``design`` (the fuse map's path) with ``design_sha256``, and its ``cases``. A case has its ``name``, ``question``, the two ``outcomes`` in words, ``tells_apart`` (false where both outcomes read the same and the case asks whether the readings are those at all), the ``bridges`` it needs (the dedicated pins), ``uses_pico``, and its ``steps``: one object a step, with its ``kind`` and what the kind takes. Pins are pin numbers of the package, as strings.

   The kinds are those of ``util.bscancase``: ``drive`` (``pins``: pin to level, ``null`` to stop driving one), ``pulse`` (``pin``), ``release``, ``check`` and ``read`` (``cell``, ``mode``, ``pins``: pin to the value, or for a ``read`` to the value of each outcome: 0, 1, ``ANY`` or ``SAME``), ``pico_drive`` and ``pico_pull`` (``pins``), ``pico_pulses`` (``pin``, ``count``, ``hz``), ``pico_clock`` (``pin``, ``hz``), ``pico_release``, ``pico_check`` and ``pico_read`` (``pins``), ``pico_count`` (``pin``, ``microseconds``, ``outcomes``: for each a ``low`` and a ``high``), ``pico_count_check`` (``pin``, ``microseconds``, ``low``, ``high``), ``pico_count_ratio`` (``pin``, ``other``, ``microseconds``, ``outcomes``) and ``wait`` (``seconds``). The file's own ``steps`` says what each does and its ``about`` when a case passes, so that the file can be read without this page.

   ``cell`` is which of a pin's boundary cells a reading is of: ``output`` (what the design would drive: ``core`` in ``util.bscan``), ``input`` (the level on the pin: ``pad``) or ``control`` (the device's own enable of the pin: ``enable``). ``mode`` is ``extest`` where the boundary register has the pins at that step and ``sample`` where the device runs; it follows from the steps before (a ``drive`` or ``pulse`` takes the pins, a ``release`` gives them back) and is written out so that a reader need not track it.

``tests/bscan/results.json``
   What the record has of the chip, reading by reading. ``results`` has one entry for each case of the last session: ``verdict`` and ``outcome`` as recorded, the ``run`` that read it (``runs`` describes each run: its date and the bench it was on), ``recorded`` (the run under which the values stand in the record, and the line: the record lists a case again in a later session only where it reads differently, and says of the rest that they read the same), ``of`` (the digests of the design and the steps that were read) and ``readings``: for each pin of each step that reads, in step order, the ``step`` (its index in the case's ``steps``), the ``pin``, the ``cell`` (``output``, ``input``, ``control``; ``pico`` for the Pico's reading of the pin; ``edges`` for its count) and the ``value``. A ratio is the count on the pin with the count on the other pin beside it (``over``).

   The readings are taken from the record's lines and never from what a case expects. A line of the record has, for each pin and cell, the values in the order they were read; the case's steps say which reading each is of; a line that does not have exactly the readings that the steps take is refused. For the 287 cases of the last session the result was held, once, against the session's own output, reading for reading (2426 readings), and was the same.

``tests/bscan/read.json``
   Which cases were read as they are now: for each, the run and the digests of its design and of its steps then. It is what keeps a reading with the case it is of: ``results.json`` has readings only for a case whose design and steps are still those, and lists every other case under ``not_given`` with the reason. After a bench run has been written into the record, ``python3 -m util.bscancase data --read RUN DIRECTORY...`` notes its cases as read.

   Not given now: the 27 cases of ``predicted`` and ``predicted_uim``. Both directories were rearranged when the Pico came to the bench, and were read only before; the record's lines for them are of the earlier arrangement. They need a bench run.

``tests/bscan/bench.json``
   The bench: the device, the package and the part's marking with its speed grade; the supplies; the oscillator on pin 83 (``oscillator``: 66.6 MHz, where that number is from, that it always runs, and that a step of a case is tens of thousands of its periods long); the LED's pin; the Pico's pins; the bridges; the pins that are not to be driven.

``util/test_bscandata.py`` holds the files together: every step of ``cases.json`` turned back into a tuple is the step of the ``case.py`` (the test has its own conversion, the other way round from the tool's); the readings of a case, put back together by pin and cell, are the values of its line in the record; judged as the runner judges, they give the verdict and outcome recorded; a case whose digests are not those of ``read.json`` gets no readings; and the files are what the tool writes. ``python3 -m util.bscancase check`` says the last without the tests.

.. _bscan-open:

Open: what still needs a chip
=============================

Four things about a device that the cases do not settle. A model of the device has no value for them. A replay of the cases does not need the first, the third and the fourth; of the second it has four readings of one pin (``pico_highz``), which it can hold as recorded and cannot derive.

* **Whether a dedicated input pad has a keeper.** The keeper was asked of an I/O pad (:ref:`termination <termination>`). The four pads that are no macrocell's (the global clear, the first output enable, the first and second global clock: pins 1, 84, 83 and 2 of the PLCC84) were not: on the bench three of them are bridged to I/O pins, whose keepers would answer for them, and the fourth has the oscillator. A dedicated pin with nothing on it, driven once and read later, would settle it.
* **What a pad without a keeper reads.** With :fuse:`termination <device-termination>` at ``high_z``, one pad (with an input of the Pico on it) read 0 five seconds after it was left at 1, and 0 after 0. What such a pad reads sooner, on another pin, or with nothing else on it is not known: it is the leakage of whatever is connected, and a model has to call it unknown. (Its giving way to the Pico's pull is no question: nothing holds it.)
* **What the logic sees of a JTAG pad or a power-down pad while the option gives the pin away** (:fuse:`jtag_pin_func` at ``jtag``, :fuse:`pd1_pin_func` or :fuse:`pd2_pin_func` at ``pd``). The pad of such a macrocell is still a signal of the interconnect; whether a product term that has it reads the pin, a constant or something else was not asked. (The cases ``goe_jtag_fb*`` asked the *feedback* of the JTAG pins' macrocells, not their pads.) A design that shows such a pad on another pin, read while the JTAG pin moves, would settle the first; the power-down pads need a design with the option at ``pd``, which no case has.
* **The state after a cold power-up.** Every case reads a device that was programmed in system just before; the storage elements are then 0 (:ref:`the storage element <storage>`). What they are after the supply has been off is not known from a chip: the bench has nothing that switches the chip's supply.

