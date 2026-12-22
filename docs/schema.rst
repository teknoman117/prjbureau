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

Node ``device['macrocells']``
=============================

This node is a map from macrocell names (e.g. ``MC1``) to macrocell specifications.

For ``macrocell_name, macrocell`` in ``device['macrocells']``:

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

This option :ref:`configures <xor_b_mux>` whether the 2nd input of the XOR term is driven by the output of the storage element, the inverse of the ``PT1`` product term, the inverse of the ``PT2`` product term, or a constant low.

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

.. fuse:: dfast_mux

Option ``macrocell['dfast_mux']``
---------------------------------

This option :ref:`configures <dfast_mux>` whether the pad or the ``PT2`` product term is selected as the fast input.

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

Node ``device['globals']``
==========================

This node is a map from global network names (e.g. ``GCLR``, ``GCLK1``) to global network specifications.

For ``switch_name, switch`` in ``device['globals']``:

Option ``switch['mux']``
------------------------

.. note::
   This option is absent for the ``GCLR`` global network.

This option configures the network selected by the switch.

Option ``switch['invert']``
---------------------------

This option configures the output buffer of the switch as inverting or non-inverting.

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

Node ``device['idcodes']``
==========================

This node maps the name of every part of this density that a BSDL file is for (e.g. ``ATF1504AS``, ``ATF1504ASL``, ``ATF1504ASV`` and ``ATF1504ASVL``) to the IDCODE it reports: ``value`` and ``mask``, eight hexadecimal digits each; a bit that is 0 in ``mask`` may read either way. It is read from the vendor's BSDL files (``bsdl/``) by ``fuzzers/035-idcode``, which takes the parts each file is for from the vendor's readmes (``bsdl/*_readme.txt``; a file named for the AS part is also for the ASL part), and is absent for densities without one.

.. _schema-jtag:

Node ``device['jtag']``
=======================

This node is what a programmer has to know about the device: the JTAG instructions, the words of the Flash memory, where each fuse of a fuse map is in them, and what is done to them in which order. :doc:`fuseconv <tools/fuseconv>` reads all of it from here. It is present for AS-series devices, and holds for every part of the density (``jtag['parts']``). It is written by ``fuzzers/036-jtag``; :ref:`how each part of it is known <jtagas-determined>` is on the AS-series programming page.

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

``flow['procedures']`` and ``flow['operations']``
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Both are maps from names to arrays of steps. An operation is what a programmer does from beginning to end (``program``, ``program_secure``, ``verify``, ``erase``, ``blank_check``, ``secure``, ``verify_secure``, ``read_ues``, ``read``, ``identify``; :ref:`what each is <jtagas-vendor>`); a procedure is a part that operations and other procedures ``call``.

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
   ``["dr_status"]``                          Shift ``flow['status_length']`` zeros into DR; what comes out is not compared.
   ``["dr_idcode", "exact"]``                 Shift 32 ones into DR and expect the IDCODE of the part (``device['idcodes'][part]``),
                                              every bit compared, those that its ``mask`` leaves open as 0. For a part without an
                                              IDCODE there: shift a single 1 and expect a 1 (the bit that every IDCODE begins with).
   ``["dr_idcode", "masked"]``                The same, comparing only the bits of the ``mask``.
   ``["idle"]``                               Go to Run-Test/Idle.
   ``["reset"]``                              Go to Test-Logic-Reset.
   ``["wait", NAME]``                         Stay in Run-Test/Idle (going there first) for ``flow['waits'][NAME]`` microseconds.
   ``["call", NAME]``                         Do the steps of ``flow['procedures'][NAME]``, with the same current word.
   ``["each_word", SOURCE, STEPS, AFTER]``    For each range of ``flow['order']`` in turn: for each address in it, ascending, do
                                              ``STEPS`` with the word at that address as the current word; then do ``AFTER`` once.
                                              ``SOURCE`` gives the values: ``"fuses"``, those of the fuse map; ``"blank"``, all ones.
   ``["word", ADDRESS, SOURCE, STEPS]``       Do ``STEPS`` with the word at ``ADDRESS`` as the current word. ``SOURCE`` is ``"fuses"``,
                                              ``"blank"`` or an integer, the value itself: bit ``i`` of the word is bit ``i`` of the
                                              integer (the one worth 2\ :sup:`i`), for every bit of the word's ``width``; the integer
                                              is less than 2\ :sup:`width`. E.g. ``7`` for a word of 4 bits: bits 0 to 2 are 1, bit 3
                                              is 0.
   ``["if_security", STEPS]``                 Do ``STEPS`` if the security field of the fuse map is 1.
   ========================================== ==========================================================================================

Every shift ends in Run-Test/Idle. An ``idle`` step after one therefore moves nothing; the steps have it where the vendor software's files say so, so that a file written from the steps is the vendor's.

What the steps of an operation may not do:

* The steps ``ir_data``, ``dr_address``, ``dr_word`` and ``dr_word_expect`` need a current word. They occur only in the ``STEPS`` of an ``each_word`` or a ``word`` step, or in a procedure that is called (directly, or through other procedures or an ``if_security``) only from there. The ``AFTER`` of an ``each_word`` has no current word, and neither have the steps of an operation outside these two.
* An ``each_word`` or a ``word`` step does not occur where there is a current word already: the two do not nest.
* A procedure does not call itself, neither directly nor through other procedures; every procedure a ``call`` names exists, and so does every instruction of an ``ir`` and every wait of a ``wait``.
* The ``ADDRESS`` of a ``word`` step is the address of a word (``jtag['words']``).

Which operations take a fuse map: those that reach, directly or through the procedures they call, an ``each_word`` or a ``word`` step whose ``SOURCE`` is ``"fuses"``. In this database they are ``program``, ``program_secure`` and ``verify``; every other operation needs only the part. An ``if_security`` step does not make an operation take a fuse map: the security field belongs to the fuse map of an operation that takes one, and is 0 for one that takes none.

``util/test_fuseconv_vendor.py`` checks all of this for the database.

Node ``device['user']``
=======================

This node is an array of user signature byte specifications.

For ``user_byte`` in ``device['user']``:

Option ``user_byte``
--------------------

This option provides one byte (out of two) in the "user electronic signature" register accessible via JTAG (:ref:`ATF1502AS <flowas-read-ues>`, :ref:`ATF1502BE <flowbe-read-ues>`). Unlike with every other option, the values ``bit0``..\ ``bit7`` form a bit field rather than being mutually exclusive.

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

Range ``ranges['uim_muxes']``
-----------------------------

This range is occupied by interconnect muxes. It is only useful to the fuzzing machinery itself.

Range ``ranges['goe_muxes']``
-----------------------------

This range is occupied by global output enable muxes. It is only useful to the fuzzing machinery itself.

Range ``ranges['config']``
--------------------------

This range is occupied by global clock muxes, global network inverters, special function options, pin termination options, and other device-wide configuration options. It is only useful to the fuzzing machinery itself.

Range ``ranges['user']``
------------------------

This range is occupied by user signature fuses. It is only useful to the fuzzing machinery itself.

Range ``ranges['reserved']``
----------------------------

This range is reserved. All fuses in this range must be set to ``0``. They are in no word of the Flash memory (:ref:`device['jtag']['packing'] <schema-jtag>`).
