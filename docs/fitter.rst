Using the vendor fitter
#######################

Until an open-source place & route tool exists, fuse maps are produced by the vendor fitters ``fit1502.exe``, ``fit1504.exe`` and ``fit1508.exe`` (run under Wine on non-Windows hosts). ``v2svf.sh`` and ``util.toolchain`` use them with EDIF input, through ``util.runner``. This page collects practical notes on running them.

Fitter versions
===============

The fitters are distributed with two vendor packages, and the two builds are not interchangeable. ``vendor/README.txt`` lists the files of both, and :doc:`util.vendor <tools/vendor>` says which build is in ``vendor/``:

* **ProChip Designer** includes the builds the database was first made with, together with ``aprim.lib``, the primitive library needed to read EDIF. Their versions were not recorded.
* **WinCUPL** (5.30.4) includes builds that report version 1.8.7.8 (dated 02-05-03). They accept ``-i design.tt2`` (the PLA files written by CUPL), and also ``-ifmt EQN``/``TT``/``EDIF``, but ship *without* ``aprim.lib``. With these, EDIF input fails with ``Error - File not found : aprim.lib``.

Running the fitter
==================

* The fitter locates ``atmel.std`` (and ``aprim.lib``) and writes its temporary files (``*.tmp``, ``*.ren``) in the directory named by the ``FITTERDIR`` environment variable, which must therefore be writable. (The WinCUPL installer sets ``FITTERDIR`` in the registry of its own Wine prefix.) If ``FITTERDIR`` is unset, the root of the current drive is used. The temporary files have fixed names, so two fitters running at once must not share the directory. :doc:`util.runner <tools/runner>`, which ``util.toolchain`` and ``v2svf.sh`` run the fitter through, gives each run a ``FITTERDIR`` of its own (links to the files of ``vendor/``).
* The fitter runs without a display; only ``wine`` (32-bit) is needed, so it works in a container (``util.runner`` with ``PRJBUREAU_RUNNER=podman`` or ``docker``, which also runs several at once).

Input formats
=============

TT2 (Berkeley PLA with CUPL extensions) is the most capable input format. As noted in the fuzzers, some features cannot be obtained from EDIF at all: foldback nodes (``fuzzers/024-foldback``) and buried nodes used as global output enables (``fuzzers/021-goe_mux``). A TT2 file lists the pins and buried nodes (``#$ PINS``, ``#$ NODES``, each optionally with a pin or node number), the PLA inputs (``.ilb``: pins, ``NAME.Q`` register feedback, ``NAME.PIN`` pin feedback of bidirectional pins, buried combinational nodes) and the PLA outputs (``.ob``: combinational outputs and nodes, ``NAME.REG``/``NAME.T``/``NAME.L`` storage inputs, ``NAME.C``, ``NAME.CE``, ``NAME.AR``, ``NAME.AP``, ``NAME.LE``, ``NAME.OE``), followed by one product term per line.

Two things that the fitter does with TT2 input matter to the fuzzers. An output whose ``NAME.OE`` function has no product term (never enabled) is fitted as an output that is always enabled; ``fuzzers/022-oe_mux`` therefore takes the choice of an output that is never enabled from a pad that is only an input. And the fitter accepts a pad as the driver of a global output enable network only in some designs, and a buried node only with the ``OE_node`` property (``fuzzers/021-goe_mux``, ``022-oe_mux``).

With the WinCUPL builds every fuzzer runs on the ATF1502AS, the ATF1504AS and the ATF1508AS, and finds every macrocell option; what it does not find is some of the networks that the interconnect and global output enable muxes of the ATF1508AS can select (:doc:`schema`, "Completeness").

A sum-of-products netlist produced by Yosys (``synth``; ``dfflegalize`` to D flip-flops with optional clock enable and asynchronous reset or set, and to latches; ``abc -sop``) maps directly onto this format, which provides a synthesis flow from Verilog that works with both fitter builds.
