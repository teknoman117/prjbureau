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

.. warning::

   What these cells capture and drive on a chip has not been established yet: in particular, whether a level driven onto a pin reaches the design while the pins are taken over, and whether an output cell then reads what the design would drive. ``python3 -m util.bscan selftest`` programs a design made for the question (``tests/bscan/selftest``) and prints what it reads; it has not been run on a device.

The tool programs a fuse map only after ``util.bscan.checked_fuse_map`` has passed it: it has to be a file of ``tests/bscan/``, for the device of the bench, with the JTAG pins kept as JTAG pins (:fuse:`jtag_pin_func`), and it may not drive a pin that the bench says is not to be driven. Nothing is sent before that. Programming is ``util.fuseconv``'s vendor flow, played by OpenOCD.

``util.bscancase`` runs the cases of ``tests/bscan/``: questions about what a device does, each with two outcomes and the readings that tell them apart; ``tests/bscan/README.txt`` has the list, the wires that the bench needs, and the session to run. No case has been run on a chip yet.
