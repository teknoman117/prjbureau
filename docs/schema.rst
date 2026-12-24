Database schema
###############

The ATF15xx chip database is the ultimate artefact produced by Project Bureau. Most importantly, it assigns a symbolic name to each known fuse or group of fuses and a symbolic value to each known pattern these fuses can take. Aside from that, it establishes relationships between basic elements: macrocells and logic blocks, macrocells and pins, pads and special functions.

The canonical form of the chip database distributed by the project is its `JSON serialization <database/database.json.gz>`_. A machine-readable `JSON schema <database/schema.json>`_ that describes the chip database structure is also available. The rest of this document contains a human-readable description of the chip database format.

General structure
=================

The chip database contains two kinds of entries: nodes and leaves. A *node* is a container (object or array) that may include other nodes and leaves. A *leaf* is an arbitrary data structure describing a feature of the device, e.g. the location of a fuse in a JED file plus its symbolic description. The chip database only uses a small amount of different leaf structures, which are described below.

.. _leaf-reference:

Reference leaf
--------------

Example: ``"M0"``.

The reference leaf links a single node to the node it's in. It is a string containing the name of the linked node.

Sequence leaf
-------------

Example: ``["MC1", "MC2"]``.

The sequence leaf links an ordered set of nodes to the node it's in. It is an array of :ref:`references <leaf-reference>`.

Mapping leaf
------------

Example: ``{"M1": "42", "M2": "43"}``.

The mapping leaf describes a one-to-one correspondence between nodes. It is an object containing :ref:`references <leaf-reference>` where the keys are also :ref:`references <leaf-reference>`.

Range leaf
----------

Example: ``[100, 200]``.

The range leaf describes a contiguous sequence of fuse indexes. It is an array containing two integers: the inclusive lower bound and the exclusive upper bound.

Xpoints leaf
------------

Example: ``{"UIM2_P": 16, "UIM2_N": 17}``.

The crosspoints leaf describes a one-to-one correspondence between networks and fuse offsets. It is an object containing integer fuse offsets where the keys are network names. (This leaf is only used once, to describe product term layout.)

Option leaf
-----------

Example: ``{"fuses": [123, 124], "values": {"high_z": 3, "pull_up": 2, "pull_down": 0}}``.

The option leaf assigns symbolic names to combinations of fuse values, and describes a configurable device feature. It is an object with two keys, ``fuses`` and ``values``.

The ``fuses`` key is an array of fuse indexes that unambiguously maps fuse combinations to integers--the value of first specified fuse is the least significant bit in the binary notation.

The ``values`` key is an object containing symbolic names for known fuse combinations. All names point to unique fuse combiantions, though not every possible fuse combination may have a name assigned to it.

Node ``database``
=================

The root node is a map from device names (e.g. ``ATF1502AS``) to device specifications. The rest of this page is written in the context of a single device specification.

For ``device_name, device`` in ``database``:

Node ``device['pins']``
=======================

This node is a map from packages (e.g. ``TQFP44``) to pinouts.

For ``package, pinout`` in ``device['pins']``:

Mapping ``pinout``
------------------

This mapping relates pads (e.g. ``C2``, ``M1``) to package pins (e.g. ``40``, ``42``).

Mapping ``device['specials']``
==============================

This mapping relates special functions (e.g. ``CLK1``, ``TMS``) to pads (e.g. ``C1``, ``M9``).

Node ``device['blocks']``
=========================

This node is a map from block names (e.g. ``A``) to block specifications.

For ``block_name, block`` in ``device['blocks']``:

Sequence ``block['macrocells']``
--------------------------------

This sequence contains the names of macrocells in the logic block.

Sequence ``block['switches']``
------------------------------

This sequence contains the names of interconnect switches in the logic block.

Xpoints ``block['pterm_points']``
---------------------------------

This leaf relates block-local networks to product term fuse offsets. All macrocells in this block share an identical layout of product term fuses. To find a fuse that would include a specific network in a product term, add the index of the first fuse in the product term to the offset corresponding to the network in this leaf.

The networks are ``UIMn_P`` and ``UIMn_N``, the signal that the interconnect switch ``UIMn`` of the block selects and its complement, and ``MCn_FLB``, the :ref:`foldback signal <n-flb>` of a macrocell of the block. A fuse at ``0`` puts its network into the product term; a fuse at ``1`` leaves it out.

How this is known: ``fuzzers/025-uim_mux`` fits a flip-flop whose input is one signal and requires that exactly one fuse of ``PT1`` and exactly one fuse of the interconnect muxes are ``0``; it calls the crosspoint it finds ``_P`` when the input is the signal and ``_N`` when it is its complement (through an inverter). ``fuzzers/016-pt1`` to ``020-pt5`` find the range of a product term as the fuses that are ``1`` when the term has one input in one design and another in a second. ``fuzzers/024-foldback`` finds the ``MCn_FLB`` crosspoints. A product term with every fuse at ``0`` (as the fitter leaves a term it does not use) is constantly 0, one with every fuse at ``1`` (as in an erased device) is constantly 1, and a term of a macrocell whose :fuse:`pt_power` is ``off`` is constantly 0 whatever its inputs are: the cases ``pterm_all_0``, ``pterm_all_1`` and ``pterm_power_off`` of ``tests/bscan/``, on an ATF1508AS, 2026-12-22.

Node ``device['macrocells']``
=============================

This node is a map from macrocell names (e.g. ``MC1``) to macrocell specifications.

For ``macrocell_name, macrocell`` in ``device['macrocells']``:

The options below are found by fitting designs that use the macrocell, most of them through its pad. A macrocell whose pad has a pin in no package (32 of the 128 of the ATF1508AS) gets from the fits only the options that can be found with a flip-flop node placed in it, which are all but ``oe_mux``, ``o_mux``, ``d_mux``, ``dfast_mux``, ``output_driver``, ``slew_rate`` and ``low_power``: the first six are about the pad or are found through it, and the fitter takes a request for low power for one signal only if the signal is on a pin. Of these seven such a macrocell has ``d_mux``, ``dfast_mux`` and ``low_power``, which are not about the pad, and it has them **from a rule of the fuse layout, not from a fit**: :ref:`device['derived'] <schema-derived>` lists these leaves and says what vouches for them. It has none of the four options of the output buffer (``oe_mux``, ``o_mux``, ``output_driver``, ``slew_rate``). What each value of an option means is in :ref:`the table at the end of this section <schema-mc-values>`.

Reference ``macrocell['block']``
--------------------------------

This reference links the macrocell to the block that contains the macrocell.

Reference ``macrocell['pad']``
------------------------------

This reference links the macrocell to the name of the pad connected to the macrocell. The pad connected to a macrocell ``MCx`` is always called ``Mx``; this leaf is provided for convenience.

Node ``macrocell['pterm_ranges']``
----------------------------------

This node is a map from product term names (which are always ``PT1``, ``PT2``, ``PT3``, ``PT4``, ``PT5``) to product term fuse ranges.

For ``pterm_name, pterm_range`` in ``macrocell['pterm_ranges']``:

Range ``pterm_range``
~~~~~~~~~~~~~~~~~~~~~

This range contains the product term fuses. The functions of the individual fuses are specified in the block that contains the macrocell.

.. fuse:: pt1_mux

Option ``macrocell['pt1_mux']``
-------------------------------

This option :ref:`configures <pt1_mux>` whether the ``PT1`` product term feeds the sum term or the special function (logic foldback node, and in rare cases XOR term).

.. fuse:: pt2_mux

Option ``macrocell['pt2_mux']``
-------------------------------

This option :ref:`configures <pt2_mux>` whether the ``PT2`` product term feeds the sum term or the special function (XOR term).

.. fuse:: pt3_mux

Option ``macrocell['pt3_mux']``
-------------------------------

This option :ref:`configures <pt3_mux>` whether the ``PT3`` product term feeds the sum term or the special function (asynchronous reset).

.. fuse:: gclr_mux

Option ``macrocell['gclr_mux']``
--------------------------------

This option :ref:`configures <gclr_mux>` whether the ``GCLR`` global network will reset the storage element of the macrocell.

.. fuse:: pt4_mux

Option ``macrocell['pt4_mux']``
-------------------------------

This option :ref:`configures <pt4_mux>` whether the ``PT4`` product term feeds the sum term or the special function (clock or clock enable).

.. fuse:: pt4_func

Option ``macrocell['pt4_func']``
--------------------------------

This option :ref:`configures <pt4_func>` whether, if it drives a special function, the ``PT4`` product term clocks the storage element of the macrocell, or enables the storage element driven by a global clock network.

.. fuse:: gclk_mux

Option ``macrocell['gclk_mux']``
--------------------------------

This option :ref:`configures <gclk_mux>` which ``GCLKx`` global network will clock of the storage element of the macrocell when the macrocell is clocked by a global network.

.. fuse:: pt5_mux

Option ``macrocell['pt5_mux']``
-------------------------------

This option :ref:`configures <pt5_mux>` whether the ``PT5`` product term feeds the sum term or the special function (asynchronous set or output enable).

.. fuse:: pt5_func

Option ``macrocell['pt5_func']``
--------------------------------

This option :ref:`configures <pt5_func>` whether, if it drives a special function, the ``PT5`` product term presets the storage element of the macrocell, or enables the output buffer.

.. fuse:: xor_a_mux

Option ``macrocell['xor_a_mux']``
---------------------------------

This option :ref:`configures <xor_a_mux>` whether the 1st input of the XOR term is driven by the sum term or the ``PT2`` product term.

.. warning::

   This option and :fuse:`cas_mux` cannot be simultaneously set to arbitrary values because they share a fuse.

.. fuse:: xor_b_mux

Option ``macrocell['xor_b_mux']``
---------------------------------

This option :ref:`configures <xor_b_mux>` the 2nd input of the XOR term. It has two values. With ``ff_qn`` that input is the complement of the output of the storage element. With ``VCC_pt12`` it is a constant, or one of the ``PT1`` and ``PT2`` product terms: which of the three depends on :fuse:`xor_invert`, :fuse:`xor_a_mux`, :fuse:`pt1_mux` and :fuse:`pt2_mux`, as the :ref:`routing table <xor_b_mux>` has it.

.. fuse:: cas_mux

Option ``macrocell['cas_mux']``
-------------------------------

This option :ref:`configures <cas_mux>` whether the sum term feeds the XOR term or the cascade output of the macrocell.

.. warning::

   This option and :fuse:`xor_a_mux` cannot be simultaneously set to arbitrary values because they share a fuse.

.. fuse:: xor_invert

Option ``macrocell['xor_invert']``
----------------------------------

This option :ref:`configures <xor_invert>` whether the output of the XOR term is inverted.

.. warning::

   This option and :fuse:`reset` cannot be simultaneously set to arbitrary values because they share a fuse.

.. fuse:: d_mux

Option ``macrocell['d_mux']``
-----------------------------

This option :ref:`configures <d_mux>` whether the storage element samples the combinatorial function or the fast input.

.. admonition:: Completeness

   For a macrocell without a pin this leaf is named by the layout rule, not found in a fit: :ref:`device['derived'] <schema-derived>`.

.. fuse:: dfast_mux

Option ``macrocell['dfast_mux']``
---------------------------------

This option :ref:`configures <dfast_mux>` whether the pad or the ``PT2`` product term is selected as the fast input.

.. admonition:: Completeness

   For a macrocell without a pin this leaf is named by the layout rule, not found in a fit: :ref:`device['derived'] <schema-derived>`. Such a macrocell has no ``o_mux``, so there this option shares its fuse with nothing.

.. warning::

   This option and :fuse:`o_mux` cannot be simultaneously set to arbitrary values because they share a fuse.

.. fuse:: storage

Option ``macrocell['storage']``
-------------------------------

This option :ref:`configures <storage>` whether the storage element functions as a D-flip-flop or a D-latch. On BE-series devices with 64 macrocells or more, it can also configure the storage element as a T-flip-flop.

.. fuse:: reset

Option ``macrocell['reset']``
-------------------------------

This option :ref:`configures <reset>` the power-on reset value of the storage element.

.. warning::

   This option and :fuse:`xor_invert` cannot be simultaneously set to arbitrary values because they share a fuse.

.. fuse:: fb_mux

Option ``macrocell['fb_mux']``
------------------------------

This option :ref:`configures <fb_mux>` whether the feedback signal ``MCx_FB`` is driven by the combinatorial function or the storage element.

.. fuse:: o_mux

Option ``macrocell['o_mux']``
-----------------------------

This option :ref:`configures <o_mux>` whether the output buffer is driven by the combinatorial function or the storage element.

.. warning::

   This option and :fuse:`dfast_mux` cannot be simultaneously set to arbitrary values because they share a fuse.

.. fuse:: oe_mux

Option ``macrocell['oe_mux']``
------------------------------

This option :ref:`configures <oe_mux>` whether the output buffer is enabled by one of the ``GOEx`` global networks, by the ``PT5`` product term, or is always disabled.

.. fuse:: slew_rate

Option ``macrocell['slew_rate']``
-----------------------------------

This option :ref:`configures <slew_rate>` the slew rate of the output buffer of the macrocell.

.. fuse:: output_driver

Option ``macrocell['output_driver']``
--------------------------------------

This option :ref:`configures <output_driver>` the output buffer of the macrocell as push-pull or open-collector.

.. fuse:: pt_power

Option ``macrocell['pt_power']``
--------------------------------

.. admonition:: Portability

   This option is present only in AS-series devices.

This option :ref:`configures <pt_power>` whether the macrocell's product terms are active or disabled to save power.

.. fuse:: low_power

Option ``macrocell['low_power']``
---------------------------------

.. admonition:: Portability

   This option is present only in AS-series devices.

This option :ref:`configures <low_power>` whether the macrocell operates at reduced power and reduced switching speed.

.. admonition:: Completeness

   For a macrocell without a pin this leaf is named by the layout rule, not found in a fit: :ref:`device['derived'] <schema-derived>`. Its effect has not been observed on a chip, and a boundary scan cannot observe it.

.. fuse:: macrocell-termination

Option ``macrocell['termination']``
-----------------------------------

.. admonition:: Portability

   This option is present only in BE-series devices.

This option configures the :ref:`termination <termination>` of the macrocell pin.

.. fuse:: macrocell-hysteresis

Option ``macrocell['hysteresis']``
---------------------------------------

.. admonition:: Portability

   This option is present only in BE-series devices.

This option configures whether the input buffer of the macrocell has :ref:`hysteresis <hysteresis>`.

.. fuse:: io_standard

Option ``macrocell['io_standard']``
-----------------------------------

.. admonition:: Portability

   This option is present only in BE-series devices with 64 macrocells or more.
   This option is absent on :pin:`VREFx` pins.

This option :ref:`configures <io_standard>` whether the input buffer of the macrocell follows the LVCMOS or SSTL signaling standard.

.. _schema-mc-values:

Values of the macrocell options
-------------------------------

What a value means is given here in the names of the :doc:`routing tables <options/logic>`, where the signals are defined. The source of every row is the routing table of its option, unless another is given.

.. list-table::
   :header-rows: 1
   :widths: auto

   * - Option
     - Value
     - Meaning
   * - ``pt1_mux``
     - ``sum``
     - ``PT1`` is an input of the sum term.
   * - 
     - ``flb``
     - ``PT1`` is not; it is the signal that the foldback (and in one case the XOR term) is made of.
   * - ``pt2_mux``
     - ``sum``
     - ``PT2`` is an input of the sum term.
   * - 
     - ``xor``
     - ``PT2`` is not; it is available to the XOR term.
   * - ``pt3_mux``
     - ``sum``
     - ``PT3`` is an input of the sum term.
   * - 
     - ``ar``
     - ``PT3`` is the asynchronous reset of the storage element.
   * - ``gclr_mux``
     - ``GCLR``
     - The ``GCLR`` network resets the storage element (as well as ``PT3``, if that does).
   * - 
     - ``GND``
     - It does not.
   * - ``pt4_mux``
     - ``sum``
     - ``PT4`` is an input of the sum term.
   * - 
     - ``clk_ce``
     - ``PT4`` is the clock or the clock enable of the storage element, as ``pt4_func`` says.
   * - ``pt4_func``
     - ``clk``
     - ``PT4`` is the clock; the clock enable is constantly high.
   * - 
     - ``ce``
     - ``PT4`` is the clock enable; the clock is the global clock network that ``gclk_mux`` names.
   * - ``gclk_mux``
     - ``GCLK1``, ``GCLK2``, ``GCLK3``
     - That global clock network.
   * - ``pt5_mux``
     - ``sum``
     - ``PT5`` is an input of the sum term.
   * - 
     - ``as_oe``
     - ``PT5`` is the asynchronous set or the output enable, as ``pt5_func`` says.
   * - ``pt5_func``
     - ``as``
     - ``PT5`` is the asynchronous set of the storage element.
   * - 
     - ``oe``
     - ``PT5`` is the output enable (with ``oe_mux`` at ``VCC_pt5``).
   * - ``xor_a_mux``
     - ``sum``
     - The 1st input of the XOR term is the sum term.
   * - 
     - ``VCC_pt2``
     - It is ``PT2`` if ``pt2_mux`` is ``xor``, and constantly high otherwise.
   * - ``xor_b_mux``
     - ``ff_qn``
     - The 2nd input of the XOR term is the complement of the output of the storage element.
   * - 
     - ``VCC_pt12``
     - It is constantly high, or ``PT2``, or ``PT1``: see the routing table.
   * - ``cas_mux``
     - ``GND``
     - The cascade output of the macrocell is low.
   * - 
     - ``sum``
     - It is the sum term (which then is not an input of the XOR term: the fuse is ``xor_a_mux``'s).
   * - ``xor_invert``
     - ``off``, ``on``
     - ``fuzzers/015-o_invert``: ``off`` is what the fitter sets for the output ``A + B + C``, ``on`` what it sets for the complement of that. It fits both with the one product term of the three complements (``tests/bscan/base.jed`` is its fit of the first): so the fitter has the output as the complement of the sum term with ``off``, and as the sum term with ``on``. Where in the macrocell the inversion is: the routing table, and :ref:`what it leaves open <logic-open>`.
   * - ``reset``
     - ``GND``, ``VCC``
     - The level of the storage element after power-on reset. It is the fuse of ``xor_invert``: ``GND`` with ``on``, ``VCC`` with ``off`` (``fuzzers/015-o_invert``, which cites the datasheet for it; ``notes/xor.txt`` reports it seen on a device).
   * - ``d_mux``
     - ``comb``
     - The storage element samples the XOR term.
   * - 
     - ``fast``
     - It samples the fast input that ``dfast_mux`` selects.
   * - ``dfast_mux``
     - ``pad``
     - The fast input is the signal on the pad.
   * - 
     - ``pt2``
     - It is ``PT2``.
   * - ``o_mux``
     - ``comb``
     - The output buffer is driven by the XOR term.
   * - 
     - ``sync``
     - It is driven by the storage element. (The fuse is ``dfast_mux``'s: ``comb`` with ``pt2``, ``sync`` with ``pad``.)
   * - ``fb_mux``
     - ``comb``
     - The feedback signal ``MCx_FB`` is the XOR term.
   * - 
     - ``sync``
     - It is the output of the storage element.
   * - ``oe_mux``
     - ``GND``
     - The output buffer is never enabled (``fuzzers/022-oe_mux``: the state of a pad that is only an input).
   * - 
     - ``GOE1`` … ``GOE6``
     - It is enabled by that global output enable network.
   * - 
     - ``VCC_pt5``
     - It is enabled by ``PT5`` if ``pt5_mux`` is ``as_oe`` and ``pt5_func`` is ``oe``, and always otherwise.
   * - ``storage``
     - ``dff``
     - The storage element is a D flip-flop.
   * - 
     - ``latch``
     - It is a D latch (``fuzzers/003-ff_type``).
   * - ``slew_rate``
     - ``fast``, ``slow``
     - ``fuzzers/001-io_config``: what the fitter sets with its option ``output_fast`` for the pin, and without it.
   * - ``output_driver``
     - ``push_pull``, ``open_drain``
     - ``fuzzers/001-io_config``: without and with the fitter's option ``open_collector`` for the pin.
   * - ``pt_power``
     - ``on``, ``off``
     - ``fuzzers/002-pt_power``; see :ref:`pt_power`.
   * - ``low_power``
     - ``off``, ``on``
     - ``fuzzers/001-io_config``: without and with the fitter's option ``MC_power`` for the pin. (A macrocell without a pin has the leaf from the layout rule: :ref:`device['derived'] <schema-derived>`.)

Node ``device['switches']``
===========================

This node is a map from switch names (e.g. ``UIM1``) to switch specifications.

For ``switch_name, switch`` in ``device['switches']``:

Reference ``switch['block']``
-----------------------------

This reference links the switch to the block that contains the switch.

Option ``switch['mux']``
------------------------

This option configures the network selected by the switch.

The mux has one fuse for each network it can select. Every named value has at most one fuse at ``0``: the one of the network it names (a :ref:`feedback signal <n-fb>` ``MCx_FB`` or an :ref:`input signal <n-pad>` ``Px_PAD``). Two values name no network:

* ``GND1`` is the value with every fuse at ``1``, as in an erased device: the switch selects nothing, and its output is low.
* ``GND0`` is the value with the one fuse at ``0`` that the fitter never uses for any network, in the muxes that have such a fuse. Its output is low as well.

What is shown, and what is assumed:

* The fuzzers show that the fitter leaves a mux at ``GND1`` when it does not use it, and never produces ``GND0``. They do not show a level.
* Shown on a chip (an ATF1508AS; the cases of ``tests/bscan/ground``, 2026-12-23): a line at ``GND1`` is low, read on one line of every logic block; a line at ``GND0`` is low, read on three lines of every logic block, 24 in all, among them each of the 13 lines of a block that have a ``GND0``. Low means: a product term with the line and a pin was 0 and one with the line's complement and a pin followed the pin, both while every pad that a case may drive was 0 and while all were 1, with the feedback of every macrocell that the design does not otherwise use at 1 and at 0. A term whose only input is such a line is 0, and one whose only input is the line's complement is 1 (``gnd1_only_input``, ``gnd0_only_input``).
* Shown for the global output enable muxes: with the mux at ``GND1`` an output enabled by the network is never enabled with the polarity option ``off`` and always with ``on`` (``goe_gnd1_off``, ``goe_gnd1_on``: ``GOE2`` and ``GOE3`` of the ATF1508AS).
* Still assumed, on the statement of ``fuzzers/027-uim_mux`` and ``021-goe_mux`` (which refer to hardware tests that are not recorded here): the other 80 of the ATF1508AS's 104 ``GND0`` positions, which differ from the 24 read in the block only; ``GND1`` on the lines and the networks that were not read; ``GND0`` on a global output enable mux, which the ATF1508AS's entry does not have; and all of it on the ATF1502AS and the ATF1504AS, which were not on the bench. What the cases could not change while they read was the four dedicated inputs and the pads they may not drive (the JTAG pins, and on that bench the pins of the LED and of three wires). In the explorer and in ``util.fusecli`` the two values are told apart only by their fuses.

.. admonition:: Completeness

   On the ATF1502AS and the ATF1504AS every fuse of every mux has a named value (five and nine fuses a mux). On the ATF1508AS 280 of the 320 muxes have (27 fuses a mux); the other 40, five in every logic block, have 2, 5 or 6 fuses that no value names (192 in all, with no ``GND0``): the fitter never produced a design that uses them (``fuzzers/027-uim_mux`` gives up after eight rounds without a new choice). Every feedback signal and the input signal of every pad that has a pin is named in 32 or 40 muxes. The unnamed fuses are not the pads of the 32 macrocells without a pin (there are too few of them); ``notes/layout.txt`` has where they are, and what that suggests they are: one a feedback that the fitter did not use there, the others without a signal. A chip (an ATF1508AS; cases of ``tests/bscan/predicted`` and ``tests/bscan/predicted_uim``, 2026-12-22 and 2026-12-23) read as that suggests wherever it was asked: at the one position of blocks A, B, C, E, F and G the line followed the feedback of ``MC88`` (blocks D and H were not asked), and at fifteen others (seven different positions of the first half's blocks, seven of the second half's) the line was low whatever the pads and the feedbacks were. None of these fuses has a name in the database.

Node ``device['globals']``
==========================

This node is a map from global network names (e.g. ``GCLR``, ``GCLK1``) to global network specifications.

For ``switch_name, switch`` in ``device['globals']``:

Option ``switch['mux']``
------------------------

.. note::
   This option is absent for the ``GCLR`` global network.

This option configures the network selected by the switch.

The muxes of the global output enable networks ``GOE1`` to ``GOE6`` are like those of the interconnect switches: one fuse for each network, and the values ``GND1`` and ``GND0`` as there. The muxes of the global clock networks ``GCLK1`` to ``GCLK3`` have two fuses and three named values (the two dedicated clock pads and the pad with the special function :pin:`CLK3`); their fourth combination is not named. On an ATF1508AS it made the pad with :pin:`CLK3` the clock of ``GCLK2``, as the value named for that pad does, and neither of the dedicated pins (the cases ``gclk_fourth_*`` of ``tests/bscan/``, 2026-12-23).

.. admonition:: Completeness

   On the ATF1502AS and the ATF1504AS every fuse of the ``GOEx`` muxes has a named value. On the ATF1508AS, whose entry was made with a fitter build that only reads TT2 (see :doc:`fitter`), 5 of the 27 fuses of ``GOE1`` to ``GOE5`` and 2 of ``GOE6`` have one, and there is no ``GND0``: with that input the fitter takes a pad as the driver of only one of the muxes it could drive, and a macrocell's feedback hardly ever (``fuzzers/021-goe_mux``). What the other positions select was read on a chip: :ref:`below <schema-goe-survey>`; 57 of them have their name from that, and the database says so in :ref:`device['measured'] <schema-measured>`, where the 78 fuses of these muxes that the device does not have are listed too.

.. _schema-goe-survey:

.. rubric:: The ATF1508AS's global output enable muxes, read on a chip

The 135 positions that the fitter's runs do not name were asked of an ATF1508AS (``python3 -m util.goesurvey``; method, controls and what was expected beforehand in ``tests/bscan/goe_survey/README.txt``; readings in ``readings.json`` there, and ``results.txt`` computed from them; 2026-12-23). A design puts each network at one position and reads the device's own enable of an output on each network from the boundary register, while every macrocell's feedback answers to one 7-bit code on seven pads (but those of the four macrocells of the JTAG pins, which are left as the fitter left them) and every other pad that the bench may drive is moved by itself: 176 states, read twice, in two rounds with different code pads, outputs and codes. A position's source is the one of 124 feedbacks and 53 pads whose pattern over the states is exactly what was read.

The controls came first: of the 27 positions that the database names, the 22 that the bench can move were found as named, in both rounds (19 pads, ``E1_PAD`` and ``C2_PAD`` through wires from two I/O pins, ``MC16_FB``); the five it cannot move (the pads of the JTAG pins and of the board's LED) read constantly 0 or 1; a run with a wrong expectation failed. Then all 162 positions were read in both rounds. No reading was unstable, none fitted no source, and the rounds agree at every position.

.. list-table:: What each position of the ATF1508AS's global output enable muxes selects, as a chip read it (``*``: the fitter's runs have this name; —: the fuse does not program)
   :header-rows: 1

   * - Position
     - ``GOE1``
     - ``GOE2``
     - ``GOE3``
     - ``GOE4``
     - ``GOE5``
     - ``GOE6``
   * - 0
     - ``MC112_FB``
     - ``MC19_FB``
     - —
     - —
     - ``MC19_FB``
     - —
   * - 1
     - ``MC123_FB``
     - ``MC8_FB``
     - ``GND0``
     - ``MC3_FB``
     - ``MC5_FB``
     - —
   * - 2
     - —
     - ``GND0``
     - ``MC3_FB``
     - ``MC21_FB``
     - ``GND0``
     - ``MC128_FB``
   * - 3
     - —
     - ``MC120_FB``
     - —
     - —
     - ``M128_PAD`` *
     - ``GND0``
   * - 4
     - ``MC11_FB``
     - ``M125_PAD`` *
     - —
     - —
     - ``MC117_FB``
     - —
   * - 5
     - ``GND0``
     - ``MC99_FB``
     - —
     - —
     - ``M16_PAD`` * (never)
     - —
   * - 6
     - ``MC32_FB``
     - ``M13_PAD`` *
     - ``MC35_FB``
     - ``MC35_FB``
     - ``MC99_FB``
     - —
   * - 7
     - ``MC43_FB``
     - ``MC88_FB``
     - —
     - —
     - ``MC85_FB``
     - —
   * - 8
     - ``M24_PAD`` *
     - ``MC67_FB``
     - —
     - —
     - ``M96_PAD`` * (always)
     - —
   * - 9
     - ``MC64_FB``
     - ``M93_PAD`` *
     - —
     - —
     - ``MC67_FB``
     - —
   * - 10
     - ``M56_PAD`` *
     - —
     - —
     - —
     - ``MC51_FB``
     - —
   * - 11
     - ``MC80_FB``
     - ``MC51_FB``
     - —
     - —
     - ``M59_PAD`` *
     - —
   * - 12
     - ``M72_PAD`` *
     - ``MC40_FB``
     - —
     - —
     - ``M48_PAD`` * (never)
     - —
   * - 13
     - ``MC91_FB``
     - ``M45_PAD`` *
     - —
     - —
     - ``MC37_FB``
     - —
   * - 14
     - ``M104_PAD`` *
     - ``M27_PAD`` *
     - —
     - —
     - —
     - —
   * - 15
     - —
     - —
     - ``MC115_FB``
     - ``C2_PAD`` *
     - —
     - ``MC16_FB`` *
   * - 16
     - —
     - —
     - ``MC104_FB``
     - ``MC115_FB``
     - —
     - ``M8_PAD`` *
   * - 17
     - —
     - —
     - ``M11_PAD`` *
     - ``GND0``
     - —
     - ``M120_PAD``
   * - 18
     - —
     - —
     - ``MC83_FB``
     - ``MC101_FB``
     - —
     - ``MC27_FB``
   * - 19
     - —
     - —
     - ``M109_PAD`` *
     - ``M112_PAD`` * (always)
     - —
     - ``MC48_FB``
   * - 20
     - —
     - —
     - ``MC72_FB``
     - ``MC83_FB``
     - —
     - ``M40_PAD``
   * - 21
     - —
     - —
     - ``MC56_FB``
     - ``M80_PAD`` *
     - —
     - ``MC59_FB``
   * - 22
     - —
     - —
     - ``M77_PAD`` *
     - ``MC69_FB``
     - —
     - ``MC75_FB``
   * - 23
     - —
     - —
     - ``M29_PAD`` *
     - ``M64_PAD`` *
     - —
     - ``M88_PAD``
   * - 24
     - —
     - —
     - ``M61_PAD`` *
     - ``MC53_FB``
     - —
     - ``MC96_FB``
   * - 25
     - —
     - —
     - ``MC24_FB``
     - ``M32_PAD`` * (never)
     - —
     - ``M99_PAD``
   * - 26
     - ``E1_PAD`` *
     - —
     - —
     - —
     - —
     - ``MC107_FB``

* **78 fuses do not program.** Written 0, they read back 1, in both rounds (the survey then leaves that mux alone). Every mux has 13 of them: of its 27 positions 14 are there. That makes a mux of the ATF1508AS 13 signals and one position without, beside 8 and one on the ATF1504AS and 4 and one on the ATF1502AS.
* **44 positions are a feedback** (43 of them without a name from the fitter's runs) and **23 a pad** (4 new: ``M40_PAD``, ``M88_PAD``, ``M99_PAD``, ``M120_PAD``). These 47 are in the database as values measured on a chip (:ref:`device['measured'] <schema-measured>`), and the cases ``goe_src1`` to ``goe_src9`` of ``tests/bscan/`` set each by its name (run on the chip, 2026-12-23: each enables its output when its source is 1, and no other network's). Further, two are the dedicated pins, where the reading cannot tell the pin from the pad of the I/O pin that the wire starts at (``M86_PAD`` or ``E1_PAD``; ``M85_PAD`` or ``C2_PAD``). Each position was read at least twice, with different codes: 2 times if the fitter's runs have no name for it, 4 or 5 times if they have.
* **9 never enable**: the three named pads that the bench cannot move and that read 0 (``M16_PAD``, ``M32_PAD``, ``M48_PAD``), and one position of each network (``GOE1`` 5, ``GOE2`` 2, ``GOE3`` 1, ``GOE4`` 17, ``GOE5`` 2, ``GOE6`` 3). **6 always enable**: the two named pads that read 1 (``M112_PAD``, ``M96_PAD``: TDO and TCK), and positions 0 and 6 of ``GOE1`` and 19 and 24 of ``GOE6``. These ten were read in all 176 states of both rounds; what they are was not found there, since nothing that those rounds move moves them. They were settled afterwards, on the same chip, by designs made for them: see below. What was not tried at all: the pads that have no pin in this package; nothing suggests that a position selects one.

The pattern is regular. Every network has two groups of four feedbacks and one group of four pads, each group of one place in the logic block (the 3rd, 5th, 8th, 11th, 13th or 16th macrocell) and of the blocks A, C, F, H or B, D, E, G, and with them a fifth pad or a dedicated pin:

.. list-table::
   :header-rows: 1

   * - Network
     - Feedbacks
     - Feedbacks
     - Pads
     - And
   * - ``GOE1``
     - macrocell 11 of A C F H
     - macrocell 16 of B D E G (D, E read; two always)
     - macrocell 8 of B D E G
     - ``E1_PAD``
   * - ``GOE2``
     - macrocell 3 of B D E G
     - macrocell 8 of A C F H
     - macrocell 13 of A C F H
     - ``M27_PAD``
   * - ``GOE3``
     - macrocell 3 of A C F H
     - macrocell 8 of B D E G
     - macrocell 13 of B D E G
     - ``M11_PAD``
   * - ``GOE4``
     - macrocell 3 of A C F H
     - macrocell 5 of B D E G
     - macrocell 16 of B D E G
     - ``C2_PAD``
   * - ``GOE5``
     - macrocell 3 of B D E G
     - macrocell 5 of A C F H
     - macrocell 16 of A C F H
     - ``M59_PAD``
   * - ``GOE6``
     - macrocell 11 of B D E G
     - macrocell 16 of A C F H (A, H read; two always)
     - macrocell 8 of A C F H
     - ``M99_PAD``

The smaller devices, whose muxes the database names in full, are built the same way with smaller groups: on the ATF1504AS a group is mostly two macrocells of one place in the block, of the blocks A and D or B and C (a few are alone), on the ATF1502AS it is the two of blocks A and B, and there too two of the muxes have a dedicated pin and every mux one ``GND0``. A feedback or a pad is on more than one network only on the larger two: the eight macrocells that are the third of their block are each on two networks of the ATF1508AS. And all 74 feedbacks and pads of the ATF1508AS's muxes are at a position at which a line of the interconnect has the same signal (61) or next to one (13); for the names of the ATF1504AS that is 36 and 11 of 48, for the ATF1502AS 19 and 5 of 24.

.. admonition:: Predicted, then read

   The two regularities leave one reading for the ten positions that the first two rounds did not identify. The groups of ``GOE1`` and ``GOE6`` that have only two feedbacks lack exactly the macrocells of the JTAG pins (``MC32`` and ``MC112``; ``MC48`` and ``MC96``), whose feedback is constant in the survey's designs, and those networks have two positions each that always enable; the interconnect has ``MC112_FB`` at position 0, ``MC32_FB`` at 6, ``MC48_FB`` at 20 and ``MC96_FB`` at 24 and 25. So ``GOE1`` 0 would be ``MC112_FB``, ``GOE1`` 6 ``MC32_FB``, ``GOE6`` 19 ``MC48_FB`` and ``GOE6`` 24 ``MC96_FB``, and the one position of each network that never enables would be its ``GND0``. That was written before any reading showed it. The readings came on 2026-12-23 (the designs that ``tests/bscan/goe_survey/README.txt`` describes; by then the bench had its Pico, and the rounds for it leave twelve pins alone): with a code for the macrocells of the JTAG pins, in two rounds, the four positions are those four feedbacks, each at the predicted position; with the polarity option on, in two rounds, an output on a network at its never-position is always enabled. The table above has them, and so has the database.

Option ``switch['invert']``
---------------------------

This option configures the output buffer of the switch as inverting or non-inverting.

``GCLR`` has no mux: it is driven by the pad ``R``, the pin with the special function :pin:`CLR` (``device['specials']``). That is how the vendor's pinout has it, and the cases ``gclr_off`` and ``gclr_on`` of ``tests/bscan/`` reset a storage element by driving that pin (pin 1 of the PLCC84).

With ``off``, an output enabled by a ``GOEx`` network is enabled while the network's source is 1, a storage element on ``GCLR`` is reset while the pin is 1, and a flip-flop on a ``GCLKx`` network loads on the rising edge of the pin; with ``on``, while it is 0 and on the falling edge. Each named value of a ``GCLKx`` mux makes that pin the network's clock, and 19 of the 24 named pad values of the ``GOEx`` muxes of the ATF1508AS (the other five are the JTAG pads and the pad of the bench's LED), the two dedicated pins and ``MC16_FB`` select that signal (the cases ``goe*``, ``gclr_*`` and ``gclk*`` of ``tests/bscan/``, on an ATF1508AS, 2026-12-22; the cases that drive pin 81 or another pin that the bench's Pico is wired to were read again on 2026-12-23, the I/O supply then 3.3 V, with the same outcomes).

Node ``device['config']['pins']``
=================================

This node is a map from special pins (e.g. ``CLR``, ``TMS``) to I/O buffer options.

For ``special, config`` in ``device['config']['pins']``:

.. fuse:: standby_wakeup

Option ``config['standby_wakeup']``
-----------------------------------

.. admonition:: Portability

   This option is present only in AS-series devices for the ``CLKx`` pins.

This option :ref:`configures <standby_wakeup>` whether transitions on a ``CLKx`` pin will wake up the device from a low-power standby mode.

.. fuse:: special-termination

Option ``config['termination']``
--------------------------------

.. admonition:: Portability

   On AS-series devices, this option is present only for the JTAG ``TMS`` and ``TDI`` pins.

This option configures the :ref:`termination <termination>` of the special pin.

.. fuse:: special-hysteresis

Option ``config['hysteresis']``
------------------------------------

.. admonition:: Portability

   This option is present only in BE-series devices for the ``CLK1``, ``CLK2``, ``OE1``, and ``CLR`` pins.

This option configures whether the input buffer of the special pin has :ref:`hysteresis <hysteresis>`.

Node ``device['config']``
=========================

This node enumerates device-wide options.

Let ``config`` be ``device['config']``:

.. fuse:: arming_switch

Option ``config['arming_switch']``
----------------------------------

This option configures the :ref:`arming switch <arming_switch>`.

.. fuse:: read_protection

Option ``config['read_protection']``
------------------------------------

This option configures the :ref:`read protection <read_protection>`.

.. fuse:: jtag_pin_func

Option ``config['jtag_pin_func']``
----------------------------------

This option configures the :ref:`special function of JTAG pins <jtag_pin_func>`.

.. fuse:: pd1_pin_func

Option ``config['pd1_pin_func']``
---------------------------------

This option configures the :ref:`special function of the PD1 pin <pd1_pin_func>`.

.. fuse:: pd2_pin_func

Option ``config['pd2_pin_func']``
---------------------------------

This option configures the :ref:`special function of the PD2 pin <pd2_pin_func>`.

.. fuse:: device-termination

Option ``config['termination']``
--------------------------------

.. admonition:: Portability

   This option is present only in AS-series devices.

This option configures the :ref:`termination <termination>` of every macrocell pin.

.. fuse:: reset_hysteresis

Option ``config['reset_hysteresis']``
-------------------------------------

.. admonition:: Portability

   This option is present only in AS-series devices.

This option :ref:`configures <reset_hysteresis>` the behavior of the power-on reset circuitry when V\ :sub:`CC` is close to V\ :sub:`RST`.

.. _schema-derived:

Node ``device['derived']``
==========================

This node lists the leaves of the device that no fit showed and that are in the database all the same, so that a reader can tell them from the rest. It is present only where there are such leaves: in the ATF1508AS. Everything that it does not list was found by the fuzzers in the fitter's output.

``derived['macrocells']`` maps a macrocell name to the names of its options that are named this way. In the ATF1508AS that is ``d_mux``, ``dfast_mux`` and ``low_power`` of the 32 macrocells whose pad has a pin in no package (``MC2``, ``MC7``, ``MC10`` and ``MC15`` of block A, and the macrocells at the same four places of every other block): 96 leaves.

They are written by ``fuzzers/037-layout``, the last step of the database's build, from the leaves that the fuzzers before it found, by this rule (``util/layout.py``, ``notes/layout.txt``): the fuses of a macrocell's options are in six rows and four columns of the macrocell range that are the macrocell's own, and the place of an option's fuse among them depends on the option, on whether the macrocell's index in its block is even or odd, and on the half of the device its block is in, and on nothing else. The fuse of such a leaf is the one at the place that its option has in the macrocells of the same parity and half; its values are the values that those macrocells have for the option (in every one of them ``d_mux``: ``comb`` 1, ``fast`` 0; ``dfast_mux``: ``pad`` 0, ``pt2`` 1; ``low_power``: ``off`` 0, ``on`` 1).

What vouches for them:

* The step's own checks, without which it writes nothing. The rule gives the place of every option fuse that the fuzzers found (2848 leaves of the ATF1508AS), without exception. The macrocells that lack options are exactly the 32 without a pin, and all lack the same seven. The 256 fuses that the rule places for those are named by nothing else in the device, and with the 2816 named fuses and the 768 of the 16 columns that no macrocell has, they are the 3840 fuses of the macrocell range exactly. ``dfast_mux`` is placed on the fuse on which ``o_mux`` is placed, as the two are one fuse in every macrocell that has them. All macrocells of a parity and half have the same values for an option.
* For ``low_power``, two fits of one design: asked for low power for the whole design (the property ``MC_power = on``), the fitter changes 128 fuses, which are the 96 ``low_power`` fuses that the fuzzers found and the 32 that the rule places, and no other. So the 32 fuses are the fitter's, as a set; that each is the fuse of the macrocell in whose rows and columns it is, is the rule's.
* For ``d_mux``, a chip: in one macrocell of each parity and half (``MC2``, ``MC7``, ``MC82``, ``MC87``) the register loaded ``PT2`` with ``d_mux`` at ``fast`` (and ``dfast_mux`` at ``pt2``, which is the value that the fitter leaves in that fuse), where it would have loaded the combinatorial function otherwise: the cases ``predicted_d_mux`` and ``predicted_d_mux_mc7``, ``_mc82``, ``_mc87`` of ``tests/bscan/``, on an ATF1508AS, 2026-12-23 (``MC2`` also 2026-12-22).
* For ``dfast_mux``, a chip: in ``MC10`` and ``MC95`` (odd index in the first half, even index in the second) with ``dfast_mux`` at ``pad`` (and ``d_mux`` at ``fast``) the register no longer loaded ``PT2``. It read 0 throughout: not ``PT2``, and not the combinatorial function, which is constantly 1 in that design. 0 is also what a register holds after programming, so the cases show that the fuse takes ``PT2`` away, and are in keeping with a pad that reads 0, without showing it (``predicted_dfast_mux_mc10``, ``_mc95``, same date).

What nothing vouches for but the rule: ``d_mux`` and ``dfast_mux`` of the macrocells that the cases did not use, and the effect of ``low_power`` in a macrocell without a pin, which **has not been observed on a chip and cannot be by boundary scan** (it changes a macrocell's speed and current, not its function).

The rule also places the four options of the output buffer for these macrocells (``o_mux`` on the fuse of ``dfast_mux``); they are not in the database.

.. _schema-measured:

Node ``device['measured']``
===========================

This node lists what is in the database because a chip was asked, and not because a fit showed it or the layout rule gives it. It is present only where there is such a thing: in the ATF1508AS, for its global output enable muxes. Everything that neither this node nor :ref:`device['derived'] <schema-derived>` lists was found by the fuzzers in the fitter's output.

``measured['globals']`` maps the name of a global network to ``{'mux': {...}}``, and that maps a value's name of the network's mux (``device['globals'][network]['mux']['values']``) to what read it: the directory of ``tests/bscan/`` that has the method and the recorded readings. In the ATF1508AS these are 57 values, 47 feedbacks, 4 pads and ``GND0`` on each of ``GOE1`` to ``GOE6`` (9, 9, 9, 9, 9 and 12), all from ``tests/bscan/goe_survey``. With the 27 values of the fitter's runs every mux has 14 positions named, and its other 13 fuses are the absent ones.

``measured['absent']`` maps such a directory to a sorted list of fuses that are **not there**: fuses of the fuse map that the device does not have. In the ATF1508AS these are 78 fuses of the global output enable muxes, 13 of the 27 of every mux. How it is known: written 0, such a fuse read back 1, in every programming that tried, at least two (two rounds of the survey); no value of the database has such a fuse at 0. A fuse map with one of them at 0 does not verify. It is known for one chip.

Both are written by ``fuzzers/038-goe_survey``, the last step of the database's build, which computes them from the recorded readings alone and writes nothing unless the readings are consistent: every position that the fitter's runs name, and that the bench could move, was found as named in every reading of it (the controls); every position of every mux was read in two rounds, and no two readings of a position contradict each other; no name is given twice. What vouches for a value:

* a feedback was named by two rounds, in which its macrocell answered to different codes on different pads, read through different outputs;
* a pad was named by every round that could drive it: two rounds for each of the four (``M99_PAD`` on ``GOE6`` by the first round and by a round made for it, the second round having one of its outputs on that pad);
* the four feedbacks of the macrocells of the JTAG pins (``MC112_FB`` and ``MC32_FB`` on ``GOE1``, ``MC48_FB`` and ``MC96_FB`` on ``GOE6``) were named by two rounds that give those macrocells a code as well, which the survey's first two rounds do not (their product terms get power, the XOR term takes the sum, ``PT1`` is the code; nothing else of them is changed, as the vendor's fitter itself has them when it puts logic there with the JTAG pins kept). Before that, those four positions read "always enabled";
* ``GND0`` is a network's one position that never enabled an output with the polarity option off, in two rounds, and always did with the option on, in two rounds: the two readings that the name stands for on the smaller devices;
* the survey, read in the same two rounds, found all 22 values of the fitter's runs that the bench can move, as named.

One chip was read, an ATF1508AS in PLCC84, on 2026-12-23; :ref:`the survey <schema-goe-survey>` has the method and the table.

Nothing is in the database on the strength of a pattern alone. The pattern of the first 47 predicted the last ten (the four feedbacks, with their positions, and the six grounds); the step added them when the readings that show them were recorded, on 2026-12-23, and not before.

Node ``device['idcodes']``
==========================

This node maps the name of every part of this density that a BSDL file is for (e.g. ``ATF1504AS``, ``ATF1504ASL``, ``ATF1504ASV`` and ``ATF1504ASVL``) to the IDCODE it reports: ``value`` and ``mask``, eight hexadecimal digits each; a bit that is 0 in ``mask`` may read either way. It is read from the vendor's BSDL files (``bsdl/``) by ``fuzzers/035-idcode``, which takes the parts each file is for from the vendor's readmes (``bsdl/*_readme.txt``; a file named for the AS part is also for the ASL part), and is absent for densities without one.

.. _schema-jtag:

Node ``device['jtag']``
=======================

This node is what a programmer has to know about the device: the JTAG instructions, the words of the Flash memory, where each fuse of a fuse map is in them, and what is done to them in which order. :doc:`fuseconv <tools/fuseconv>` reads all of it from here. It is present for AS-series devices, and holds for every part of the density (``jtag['parts']``).

Every value of it is derived by ``fuzzers/036-jtag`` from the SVF files that the vendor programming software (Atmel ATMISP 7.3) writes for inputs the fuzzer makes; nothing in it is entered by hand. :ref:`Below <schema-jtag-derived>` is, key by key, what is derived from that run, what is read from the vendor's BSDL files, and what is a naming convention; :ref:`how the run is analysed <jtagas-determined>` is on the AS-series programming page.

Every number in this node is an integer (not a string of hexadecimal digits). Bit 0 of a register is the first bit shifted in (and out), the bit nearest TDO.

Let ``jtag`` be ``device['jtag']``:

``jtag['ir_length']``
---------------------

The length of the instruction register, in bits.

``jtag['instructions']``
------------------------

A map from the names of the :ref:`JTAG instructions <jtagas-instrs>` to their codes.

``jtag['key_length']``, ``jtag['enable_key']``, ``jtag['disable_key']``
-----------------------------------------------------------------------

The length of the data register that ``ISC_CONFIG`` selects, and the values shifted into it to :ref:`enter <flowas-enable>` and to :ref:`leave <flowas-disable>` programming mode.

``jtag['address_length']``
--------------------------

The length of the data register that ``ISC_ADDRESS`` selects, which takes the address of a word.

Sequence ``jtag['parts']``
--------------------------

The names of the parts that this node describes, e.g. ``ATF1504AS``, ``ATF1504ASL``, ``ATF1504ASV`` and ``ATF1504ASVL``. The IDCODE of a part is in ``device['idcodes']``. The ATF1502ASVL has none there: the vendor publishes no BSDL file for it.

``jtag['words']``
-----------------

The :ref:`words of the Flash memory <jtagas-layout>`: an array of objects, in the order of their addresses, each for a run of words that are alike:

* ``addresses``: a range of word addresses (the lower bound inclusive, the upper exclusive);
* ``width``: the length of each of these words, in bits, which is the length of the data register when one of them is addressed;
* ``instruction``: the code of the instruction that selects that data register (``ISC_DATA`` plus the address divided by 256).

No other address has a word.

``jtag['packing']``
-------------------

The :ref:`packing <jtagas-fusemap>` of the fuses of a fuse map into the words: an array of runs, in the order of their fuses. A run is an object:

* ``fuses``: a range of fuse indexes;
* ``address``, ``bit``: the cell of the first fuse of the run: the address of its word and the bit in it;
* ``period``: after how many fuses the run moves one step along its other axis;
* ``along``: ``"address"`` or ``"bit"``.

For the fuse ``fuses[0] + k`` of a run, let ``q = k div period`` and ``r = k mod period``. Then its cell is

* word ``address + r``, bit ``bit - q``, if ``along`` is ``"address"``;
* word ``address + q``, bit ``bit - r``, if ``along`` is ``"bit"``.

Every cell belongs to at most one fuse. The value of a word for a fuse map has, in each bit that a fuse has, the state of the fuse, and a 1 in every other bit. A fuse in no run (those of ``ranges['reserved']``) is not programmed. An erased device reads 1 in every bit.

Example (ATF1502AS): the run ``{"fuses": [0, 7680], "address": 12, "bit": 79, "period": 96, "along": "address"}`` puts fuse 0 into bit 79 of word 12, fuse 1 into bit 79 of word 13, fuse 95 into bit 79 of word 107 and fuse 96 into bit 78 of word 12.

Node ``jtag['flow']``
---------------------

The operations of a programmer, as the vendor programming software (Atmel ATMISP 7.3) performs them on a chain of this one device. Let ``flow`` be ``jtag['flow']``:

``flow['waits']``
~~~~~~~~~~~~~~~~~

A map from names to times in microseconds. They are the vendor software's: each a round number of milliseconds and one microsecond, and ``start`` and ``end`` another 20 µs.

``flow['order']``
~~~~~~~~~~~~~~~~~

An array of ranges of word addresses: the order in which the words are gone through. Every word is in exactly one range.

``flow['status_length']``
~~~~~~~~~~~~~~~~~~~~~~~~~

The number of bits of the ``dr_status`` step.

``flow['operations']``
~~~~~~~~~~~~~~~~~~~~~~

A map from names to arrays of steps. An operation is what a programmer does from beginning to end (``program``, ``program_secure``, ``verify``, ``erase``, ``blank_check``, ``secure``, ``verify_secure``, ``read_ues``, ``read``, ``identify``; :ref:`what each is <jtagas-vendor>`). Each has all of its steps: there are no shared parts that operations refer to.

An operation takes the part (for its IDCODE) and, where it has a step that uses them, the fuses of a fuse map and its security field (the ``G`` field of a JED file, 0 if it has none). Some steps are done on *the current word*, which the ``each_word`` and ``word`` steps set for the steps inside them: an address and a value of the word's width.

A step is an array. Its first element says what it does:

.. table::
   :widths: auto

   ========================================== ==========================================================================================
   Step                                       What it does
   ========================================== ==========================================================================================
   ``["ir", NAME]``                           Shift the instruction ``jtag['instructions'][NAME]`` into IR.
   ``["ir_data"]``                            Shift the ``instruction`` of the current word (``jtag['words']``) into IR.
   ``["dr_key", "enable"]``                   Shift ``jtag['enable_key']`` into DR (``jtag['key_length']`` bits).
   ``["dr_key", "disable"]``                  Shift ``jtag['disable_key']`` into DR.
   ``["dr_address"]``                         Shift the address of the current word into DR (``jtag['address_length']`` bits).
   ``["dr_word"]``                            Shift the value of the current word into DR.
   ``["dr_word_expect", "mask"]``             Shift the value of the current word into DR and expect the same value out of it, every bit
                                              compared.
   ``["dr_word_expect", "nomask"]``           The same. (In an SVF file: without a ``MASK``, where the other has one of all ones.)
   ``["dr_status"]``                          Shift ``flow['status_length']`` zeros into DR; what comes out is not compared. It needs
                                              no current word: the register is the one that the instruction shifted last selects.
                                              (Here that is always the ``ir_data`` of the ``word`` step before it, so the data
                                              register of that word, which is one bit shorter.)
   ``["dr_idcode", "exact"]``                 Shift 32 ones into DR and expect the IDCODE of the part (``device['idcodes'][part]``),
                                              every bit compared, those that its ``mask`` leaves open as 0. For a part without an
                                              IDCODE there: shift a single 1 and expect a 1 (the bit that every IDCODE begins with).
   ``["idle"]``                               Go to Run-Test/Idle.
   ``["reset"]``                              Go to Test-Logic-Reset.
   ``["wait", NAME]``                         Stay in Run-Test/Idle (going there first) for ``flow['waits'][NAME]`` microseconds.
   ``["each_word", SOURCE, STEPS, AFTER]``    For each range of ``flow['order']`` in turn: for each address in it, ascending, do
                                              ``STEPS`` with the word at that address as the current word; then do ``AFTER`` once.
                                              ``SOURCE`` gives the values: ``"fuses"``, those of the fuse map; ``"blank"``, all ones.
   ``["word", ADDRESS, SOURCE, STEPS]``       Do ``STEPS`` with the word at ``ADDRESS`` as the current word. ``SOURCE`` is ``"fuses"``,
                                              ``"blank"`` or an integer, the value itself: bit ``i`` of the word is bit ``i`` of the
                                              integer (the one worth 2\ :sup:`i`), for every bit of the word's ``width``; the integer
                                              is less than 2\ :sup:`width`. E.g. ``7`` for a word of 4 bits: bits 0 to 2 are 1, bit 3
                                              is 0.
   ``["if_security", STEPS]``                 Do ``STEPS`` if the security field of the fuse map is 1. ``STEPS`` are steps of the
                                              place where the ``if_security`` stands, with its current word if it has one.
   ========================================== ==========================================================================================

Every shift ends in Run-Test/Idle. An ``idle`` step after one therefore moves nothing; the steps have it where the vendor software's files say so, so that a file written from the steps is the vendor's.

What the steps of an operation may not do:

An operation's steps stand in one of three places: at the top level of the operation, in the ``STEPS`` of an ``each_word`` or a ``word`` step (there is a current word), or in the ``AFTER`` of an ``each_word``. An ``if_security`` step may stand in any of the three, also inside another, and its ``STEPS`` stand in the same place as it does. So:

* The steps ``ir_data``, ``dr_address``, ``dr_word`` and ``dr_word_expect`` need a current word. They occur only in the ``STEPS`` of an ``each_word`` or a ``word`` step, directly or in an ``if_security`` there. The top level and the ``AFTER`` of an ``each_word`` have no current word. Every other step needs none and may stand in any place; that includes ``dr_status``.
* An ``each_word`` or a ``word`` step occurs only at the top level, directly or in an ``if_security`` there (as the security step of ``program`` is): the two do not nest, and neither occurs in an ``AFTER``.
* The last instruction before a ``dr_status`` step, in the order the steps are done, is an ``ir_data``.
* Every instruction of an ``ir`` and every wait of a ``wait`` exists.
* The ``ADDRESS`` of a ``word`` step is the address of a word (``jtag['words']``).

Which operations take a fuse map: those that have, at any depth, an ``each_word`` or a ``word`` step whose ``SOURCE`` is ``"fuses"``. In this database they are ``program``, ``program_secure`` and ``verify``; every other operation needs only the part. An ``if_security`` step does not make an operation take a fuse map: the security field belongs to the fuse map of an operation that takes one, and is 0 for one that takes none.

``util/test_fuseconv_vendor.py`` checks all of this for the database.

.. _schema-jtag-derived:

Where each value comes from
~~~~~~~~~~~~~~~~~~~~~~~~~~~

*Run* means: derived by ``fuzzers/036-jtag`` from the vendor software's SVF files (:ref:`how <jtagas-determined>`). *Convention* means: a name or a grouping that the files do not give and a fixed rule does; a second run gives the same.

.. table::
   :widths: auto                   

   ================================ ================================================================================================
   Key                              Where it comes from
   ================================ ================================================================================================
   ``ir_length``                    Run: the one length of every instruction scan. The BSDL files say the same (checked).
   ``instructions``                 ``EXTEST``, ``BYPASS``, ``SAMPLE``, ``IDCODE``: names and codes from the BSDL files. The others:
                                    the codes from the run, the names a convention, each for what the files show of the instruction.
   ``key_length``                   Run: the length of the scan after ``ISC_CONFIG``.
   ``enable_key``, ``disable_key``  Run: what is scanned after the first and after the last ``ISC_CONFIG`` of every file.
   ``address_length``               Run: the length of the scan that comes before each word.
   ``parts``                        Run: of the names tried (the entry's name, and with ``L``, ``V`` and ``VL`` added), those that the
                                    vendor software writes a file for.
   ``words``                        Run: the addresses scanned before, the lengths of, and the instructions before the scans that differ
                                    between two fuse maps. Convention: consecutive words that are alike are one entry.
   ``packing``                      Run: the cell in which the programming of pattern fuse maps spells each fuse's number. Convention:
                                    the folding of that map into runs (each run as long as it can be, from the lowest fuse up).
   ``flow['waits']``                Run: the times. Convention: the names, each for what the wait follows.
   ``flow['order']``                Run: the addresses in the order the files go through them, as ranges.
   ``flow['status_length']``        Run: the length of the one scan through a word's register that is not as long as the word.
   ``flow['operations']``           Run: the steps, from each operation's files for every part. Convention: the names of the operations
                                    (the vendor software's, but ``read`` for its *Load* and ``identify`` for its *Bypass*), and the
                                    gathering of the steps on words into ``each_word`` and ``word`` steps.
   ================================ ================================================================================================

What the vendor software expects of a part when it identifies it is not stored in this node: the run checks that it is what the step ``["dr_idcode", "exact"]`` says with ``device['idcodes']`` (the BSDL files' IDCODEs), for every part.

Not in the node, because no file of the vendor software shows it: which cells the register of ``ISC_READ_UES`` holds (the step is written as a ``word`` step at the address of the one word that is as long as that register, which says nothing about it), what a device shifts out during ``dr_status``, and anything about what a device does.

Node ``device['user']``
=======================

This node is an array of user signature byte specifications.

For ``user_byte`` in ``device['user']``:

Option ``user_byte``
--------------------

This option provides one byte (out of two) in the "user electronic signature" register accessible via JTAG (:ref:`ATF1502AS <flowas-read-ues>`, :ref:`ATF1502BE <flowbe-read-ues>`). Unlike with every other option, the values ``bit0``..\ ``bit7`` form a bit field rather than being mutually exclusive.

In each of the two options the eight fuses are in ascending order, and ``bit0`` to ``bit7`` are the bits of the byte from the least significant up: ``bit7`` is the first fuse, ``bit0`` the last, and a fuse at ``1`` is a bit at ``1``. The first option is the first byte of the signature that the fitter is given (its option ``ues``), the second option the second byte. This is what ``fuzzers/032-user`` finds, by giving the fitter signatures of one bit each. The same sixteen fuses are the word at address ``300`` of the Flash memory (:ref:`device['jtag']['packing'] <schema-jtag>`).

Node ``device['ranges']``
=========================

In ATF15xx fuse maps, fuses are mostly grouped into contiguous ranges based on their function. This node enumerates the known fuse ranges. These ranges are primarily useful to the fuzzing machinery itself.

Let ``ranges`` be ``device['ranges']``:

Range ``ranges['pterms']``
--------------------------

This range is occupied by product term fuses. It is only useful to the fuzzing machinery itself.

Range ``ranges['macrocells']``
------------------------------

This range is occupied by macrocell options. It is only useful to the fuzzing machinery itself.

The range is rows of 80 fuses, six rows for every logic block. In a row, the last 64 fuses are four for each of the 16 macrocells of the block (a macrocell has 24 option fuses); the first 16 are named by no option. In every fit that the fuzzers made they are ``1`` (checked on the more than 300,000 fits of all three devices that the fitter cache of the fuzzers' runs held). Whether a device does anything with them is not known.

Range ``ranges['uim_muxes']``
-----------------------------

This range is occupied by interconnect muxes. It is only useful to the fuzzing machinery itself.

Range ``ranges['goe_muxes']``
-----------------------------

This range is occupied by global output enable muxes. It is only useful to the fuzzing machinery itself.

Range ``ranges['config']``
--------------------------

This range is occupied by global clock muxes, global network inverters, special function options, pin termination options, and other device-wide configuration options. It is only useful to the fuzzing machinery itself.

Eight of its 36 fuses are named by no option: the last six of the 32 that are the Flash word at address ``100``, and the last two of the four that are the word at ``200``. They, too, are ``1`` in every fit that the fuzzers made, and nothing more is known of them.

Range ``ranges['user']``
------------------------

This range is occupied by user signature fuses. It is only useful to the fuzzing machinery itself.

Range ``ranges['reserved']``
----------------------------

This range is reserved. All fuses in this range must be set to ``0``. They are in no word of the Flash memory (:ref:`device['jtag']['packing'] <schema-jtag>`).
