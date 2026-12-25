Macrocell options (WIP)
#################

The design of the ATF15xx macrocell is remarkably complicated; the combination of backwards compatibility, cost optimization, ad-hoc evolution, and pressure to add more routing options has resulted in a circuit that is almost biological in nature. The amount of macrocell edge cases that bring out bugs in the vendor toolchain seems to demonstrate that it is challenging to use even with first-party documentation. Nevertheless, with the right approach, even this macrocell can be painlessly understood.

The ATF15xx macrocell appears to have been designed by strictly following two rules:

  1. Never route a product term to more than one destination.
  2. Never let a fuse combination become redundant.

Rule (1) requires that, even though a product term may be routed through multiple muxes/decoders, these components (and by extension the fuses that drive them) must act together to prevent the product term from being connected to more than one possible destination at once. E.g. there must be no configuration where ``PT4`` drives ``CLK`` and ``CE`` simultaneously.

Rule (2) requires that, when any redundancies happen to arise from the layout of the macrocell routing paths, the fuse combinations that encode the redundant configurations must be repurposed for a new capability, without particular regard to orthogonality, and even at the cost of eliminating some rarely needed but otherwise reasonable configurations. E.g. the fuse that controls the fast registered input, :fuse:`dfast_mux`, is physically shared with the fuse that controls the output multiplexer, :fuse:`o_mux`.

.. admonition:: Fun fact

   Both of these rules are violated in exactly one obscure corner case, specific to each rule.

   The corner case of rule (1) is known: with :fuse:`d_mux` at ``fast``, :fuse:`dfast_mux` at ``pt2`` and :fuse:`pt2_mux` at ``xor``, ``PT2`` is the input of the storage element and of the XOR term at once (:ref:`D/Q routing group <d_mux>`). Which corner case of rule (2) was meant is not recorded.

In reality, these "rules" could well have been a natural consequence of conserving NVM cells and/or routability and not something that was followed explicitly. Regardless, the macrocell design is a lot easier to understand from this perspective.

Overview
--------

A macrocell has five product terms, a sum term, an XOR term, a storage element and, if its pad is bonded out, an output buffer. The tables below say, for every group of options, what each of these is connected to. Their columns use two kinds of names.

Names in capitals are the inputs and outputs of the parts of the macrocell:

.. table::
   :widths: auto

   ================================ =======================================================================================
   Name                             What it is
   ================================ =======================================================================================
   ``ST.I1`` … ``ST.I5``            The inputs of the sum term, one for each product term. (The sum term also has the
                                    cascade output of the macrocell before it in its logic block as an input: see the
                                    PT1/PT2 routing group.)
   ``XT.A``, ``XT.B``               The two inputs of the XOR term.
   ``FF.D``, ``FF.CLK``, ``FF.CE``, The data input, the clock, the clock enable, the asynchronous reset and the asynchronous
   ``FF.AR``, ``FF.AS``             set of the storage element.
   ``IO.A``, ``IO.EN``              The data input and the enable of the output buffer of the pad.
   ``MC.CASOUT``                    The cascade output of the macrocell.
   ``MC.FLB``                       Its :ref:`foldback signal <n-flb>` ``MCx_FLB``.
   ``MC.FB``                        Its :ref:`feedback signal <n-fb>` ``MCx_FB``.
   ================================ =======================================================================================

Names in small letters are signals inside the macrocell:

.. table::
   :widths: auto

   ====================== =================================================================================================
   Name                   What it is
   ====================== =================================================================================================
   ``pt1`` … ``pt5``      The product terms ``PT1`` to ``PT5``.
   ``y1``, ``y2``, ``yf`` What ``PT1`` and ``PT2`` are for the XOR term and the foldback: defined by the first table of the
                          :ref:`PT1/PT2 routing group <pt1_mux>`.
   ``st``                 The output of the sum term.
   ``xt``                 The output of the XOR term: the combinatorial function of the macrocell.
   ``ffq``, ``ffqn``      The output of the storage element, and its complement.
   ``ioq``                The signal on the pad.
   ``GND``, ``VCC``       Constantly low, constantly high.
   ====================== =================================================================================================

``¬`` is the complement, ``∨`` the OR. ``GCLR``, ``GCLKx`` and ``GOEx`` are the :ref:`global networks <n-gnet>`.

Where this comes from: the tables were written by the author of the fuzzers, from the fuzzers' results (each fuzzer's comments say what its designs show), from the macrocell diagram of the vendor's datasheet (redrawn in ``schem/Atmel_Macrocell.sch``, which has ``ST`` and ``XT`` for the two terms), and from tests on devices that the comments refer to. One of those tests is recorded: ``notes/xor.txt`` has the function of the output, the cascade output and the foldback of a macrocell, read back from an ATF1502AS for all 32 combinations of the fuses of the PT1/PT2 routing group (under the option names of the time: ``xor_a_input`` for today's ``xor_a_mux`` and ``xor_b_mux``, ``o_inv`` for ``xor_invert``).

.. _logic-open:

What these pages do not establish
---------------------------------

Nothing below is stated anywhere in this repository; each needs the experiment named.

* **The state after a cold power-up**, as distinct from the state after programming: see :ref:`the storage element <storage>`.
* **Timing and power**: nothing here was measured. What the vendor's datasheets print is in :doc:`../timing`, transcribed, with what they do not print (minimum delays, the cost of ``pt_power`` and of the feedback choice); see :doc:`power` for what the options are.

Everything else that used to be in this list was put to a chip with the cases of ``tests/bscan/`` and is now stated where it belongs on this page.


.. _pt1_mux:
.. _pt2_mux:
.. _xor_a_mux:
.. _xor_b_mux:
.. _xor_invert:
.. _cas_mux:

PT1/PT2 routing group
---------------------

.. todo:: write this

.. table::
   :widths: auto

   ======= ======= ======= ======= ======= ======= =======
   Configuration   Routing
   --------------- ---------------------------------------
   pt1_mux pt2_mux ST.I1   ST.I2   y1      y2      yf
   ======= ======= ======= ======= ======= ======= =======
   ``flb`` ``xor`` ``GND`` ``GND`` ``pt1`` ``pt2`` ``pt1``
   ``sum`` ``xor`` ``pt1`` ``GND`` ``VCC`` ``pt2`` ``GND``
   ``flb`` ``sum`` ``GND`` ``pt2`` ``pt1`` ``VCC`` ``pt1``
   ``sum`` ``sum`` ``pt1`` ``pt2`` ``VCC`` ``VCC`` ``GND``
   ======= ======= ======= ======= ======= ======= =======

.. table::
   :widths: auto

   ============== ============ ============ =============== ====== ======== ======================== ========= =========
   Configuration                                            Routing
   -------------------------------------------------------- ------------------------------------------------------------
   xor_a_mux [1]_ xor_b_mux    cas_mux [1]_ xor_invert [2]_ XT.A   XT.B     xt                       MC.CASOUT MC.FLB
   ============== ============ ============ =============== ====== ======== ======================== ========= =========
   ``sum``        ``VCC_pt12`` ``GND``      ``on``          ``st`` ``VCC``  ¬(``XT.A`` ⊕ ``XT.B``)   ``GND``   ¬\ ``yf``
   ``sum``        ``VCC_pt12`` ``GND``      ``off``         ``st`` ``y2``   ``XT.A`` ⊕ ``XT.B``      ``GND``   ¬\ ``yf``
   ``sum``        ``ff_qn``    ``GND``      ``on``          ``st`` ``ffqn`` ¬(``XT.A`` ⊕ ``XT.B``)   ``GND``   ¬\ ``yf``
   ``sum``        ``ff_qn``    ``GND``      ``off``         ``st`` ``ffqn`` ``XT.A`` ⊕ ``XT.B``      ``GND``   ¬\ ``yf``
   ``VCC_pt2``    ``ff_qn``    ``sum``      ``on``          ``y2`` ``ffqn`` ¬(``XT.A`` ⊕ ``XT.B``)   ``st``    ¬\ ``yf``
   ``VCC_pt2``    ``ff_qn``    ``sum``      ``off``         ``y2`` ``ffqn`` ``XT.A`` ⊕ ``XT.B``      ``st``    ¬\ ``yf``
   ``VCC_pt2``    ``VCC_pt12`` ``sum``      ``on``          ``y2`` ``VCC``  ¬(``XT.A`` ⊕ ``XT.B``)   ``st``    ¬\ ``yf``
   ``VCC_pt2``    ``VCC_pt12`` ``sum``      ``off``         ``y2`` ``y1``   ``XT.A`` ⊕ ``XT.B``      ``st``    ``VCC``
   ============== ============ ============ =============== ====== ======== ======================== ========= =========

The column ``xt`` is the combinatorial function, as a pad with :fuse:`o_mux` at ``comb`` shows it. With :fuse:`xor_invert` at ``on`` it is the complement of the exclusive OR of the two inputs: so a macrocell with a plain sum (first row) has ``xt`` = ``st`` with ``on``, and ``xt`` = ¬\ ``st`` with ``off`` (second row, ``y2`` being ``VCC``). This table had no such column before, and read as if ``xt`` were the exclusive OR in every row; ``notes/xor.txt`` had the complement. The cases ``xor_sum`` and ``xor_flb`` of ``tests/bscan/`` read the pad for all 32 combinations of :fuse:`pt1_mux`, :fuse:`pt2_mux` and these four options, for every value of ``pt1``, ``pt2``, a third term of the sum and the register, on an ATF1508AS, 2026-12-22 (``tests/bscan/results.txt``): every one is as the table now has it. With ``ff_qn`` and ``on`` the storage element is a T flip-flop of the sum (case ``tff``). The storage element's input is this ``xt`` in all sixteen settings of :fuse:`pt1_mux`, :fuse:`pt2_mux`, :fuse:`xor_a_mux` and :fuse:`xor_invert` with :fuse:`xor_b_mux` at ``ff_qn``: at a clock edge it toggles while ``XT.A`` is 1 with ``on`` and while ``XT.A`` is 0 with ``off``, and keeps its state otherwise. So with ``XT.A`` the sum it is a T flip-flop of the sum (``on``) or of its complement (``off``); with ``xor_a_mux`` at ``VCC_pt2`` it is one of ``PT2`` or its complement where ``pt2_mux`` is ``xor``, and where ``pt2_mux`` is ``sum`` it toggles at every edge (``on``) or never changes (``off``) (cases ``tff_*`` of ``tests/bscan/tff_all``, on an ATF1508AS, 2026-12-23).

The column ``MC.FLB`` is the foldback, which the product terms of the macrocell's logic block can have as an input. It is the complement of ``PT1`` (macrocell ``MC98`` read by a term of ``MC97``: case ``foldback``), and the term of a foldback can itself have a foldback as an input (case ``foldback_two_levels``). A macrocell whose storage element loads its pad gives a foldback as any other (``foldback_of_input_register``). In a macrocell that hands its sum on, with ``xor_b_mux`` at ``VCC_pt12``, the foldback is the complement of ``PT1`` with ``xor_invert`` at ``on`` and constantly 1 with ``off``, the last row of the table, where ``PT1`` is ``XT.B`` instead (``foldback_of_lender_invert_on``, ``_off``; all on an ATF1508AS, 2026-12-23). The other rows' foldback was not read row by row.

The feedback of a macrocell that the fitter leaves unused (``xor_a_mux`` ``sum``, ``xor_b_mux`` ``VCC_pt12``, ``xor_invert`` ``on``, its terms without power) is 0, the table's first row with an empty sum (case ``unused_feedback``).

A macrocell's cascade output goes to the next macrocell of its logic block (``MC38`` to ``MC39``), a macrocell that hands its sum on hands on what it receives with it, and the eighth macrocell of a block does not hand on to the ninth; the last macrocell of a block hands on neither to the first of the next block nor to the first of its own (``MC16`` to ``MC17`` and to ``MC1``: cases ``cascade_16_to_next_block``, ``cascade_16_to_first``, 2026-12-23). So a logic block has two chains, of its first eight and its last eight macrocells, and the first of each receives nothing (cases ``cascade_neighbour``, ``cascade_chain``, ``cascade_8_to_9``; on an ATF1508AS, 2026-12-22 (``tests/bscan/results.txt``)). Three macrocells in a row that hand on, the middle one without a pin, give the fourth the sums of all three (``cascade_chain_of_three``). A macrocell whose storage element loads its pad (:fuse:`d_mux` ``fast``, :fuse:`dfast_mux` ``pad``) can hand on as any other: the next macrocell has its sum and what it received, while the storage element goes on loading the pad (``fastin_lends``, ``fastin_passes_on``, ``fastin_lender_register``). If such a macrocell does not hand on, the chain ends there, and what it received is in its own combinatorial function (``fastin_not_lending_ends_chain``, ``fastin_not_lending_receives``; on an ATF1508AS, 2026-12-23).

.. [1] Options :fuse:`xor_a_mux` and :fuse:`cas_mux` share a fuse.
.. [2] Options :fuse:`xor_invert` and :fuse:`reset` share a fuse.

.. _pt3_mux:
.. _gclr_mux:

PT3 routing group
-----------------

.. todo:: write this

.. table::
   :widths: auto

   ========== ========= ======= =====================
   Configuration        Routing
   -------------------- -----------------------------
   pt3_mux    gclr_mux  ST.I3   FF.AR
   ========== ========= ======= =====================
   ``ar``     ``GCLR``  ``GND`` ``pt3``\ ∨ \ ``GCLR``
   ``ar``     ``GND``   ``GND`` ``pt3``
   ``sum``    ``GCLR``  ``pt3`` ``GCLR``
   ``sum``    ``GND``   ``pt3`` ``GND``
   ========== ========= ======= =====================


.. _pt4_mux:
.. _pt4_func:
.. _gclk_mux:

PT4 routing group
-----------------

.. todo:: write this

.. table::
   :widths: auto

   ========== ========= ====================== ======= ====================== =======
   Configuration                               Routing
   ------------------------------------------- --------------------------------------
   pt4_mux    pt4_func  gclk_mux               ST.I4   FF.CLK                 FF.CE
   ========== ========= ====================== ======= ====================== =======
   ``clk_ce`` ``ce``    ``GCLK1``..\ ``GCLK3`` ``GND`` ``GCLK1``..\ ``GCLK3`` ``pt4``
   ``clk_ce`` ``clk``   —                      ``GND`` ``pt4``                ``VCC``
   ``sum``    ``ce``    ``GCLK1``..\ ``GCLK3`` ``pt4`` ``GCLK1``..\ ``GCLK3`` ``VCC``
   ``sum``    ``clk``   —                      ``pt4`` ``VCC``                ``VCC``
   ========== ========= ====================== ======= ====================== =======


.. _pt5_mux:
.. _pt5_func:
.. _oe_mux:

PT5 routing group
-----------------

.. todo:: write this

.. table::
   :widths: auto

   ========= =========== ==================== ======= ======= ==================
   Configuration                              Routing
   ------------------------------------------ ----------------------------------
   pt5_mux   pt5_func    oe_mux               ST.I5   FF.AS   IO.EN
   ========= =========== ==================== ======= ======= ==================
   ``sum``   —           ``GND``              ``pt5`` ``GND`` ``GND``
   ``sum``   —           ``GOE1``..\ ``GOE6`` ``pt5`` ``GND`` ``GOE1``..\ ``GOE6``
   ``sum``   ``as`` [3]_ ``VCC_pt5``          ``pt5`` ``GND`` ``VCC``
   ``sum``   ``oe`` [5]_ ``VCC_pt5``          ``pt5`` ``GND`` ``GND``
   ``as_oe`` ``oe``      ``VCC_pt5``          ``GND`` ``GND`` ``pt5``
   ``as_oe`` ``oe`` [6]_ ``GND``              ``GND`` ``GND`` ``GND``
   ``as_oe`` ``oe`` [6]_ ``GOE1``..\ ``GOE6`` ``GND`` ``GND`` ``GOE1``..\ ``GOE6``
   ``as_oe`` ``as``      ``GND``              ``GND`` ``pt5`` ``GND``
   ``as_oe`` ``as``      ``GOE1``..\ ``GOE6`` ``GND`` ``pt5`` ``GOE1``..\ ``GOE6``
   ``as_oe`` ``as``      ``VCC_pt5``          ``GND`` ``pt5`` ``VCC``
   ========= =========== ==================== ======= ======= ==================

.. [3] Although ``PT5`` is not routed to to either ``FF.AS`` or ``IO.EN`` in this configuration, :fuse:`pt5_func` must be set to ``as``.
.. [6] ``PT5`` goes nowhere in these two configurations: it does not enable the output, set the storage element, or enter the sum (the cases ``pt5_oe_*``, with ``GND`` and with each of ``GOE1`` to ``GOE6``, on an ATF1508AS, 2026-12-23). The fitter leaves a macrocell it does not use for an output in the first of them.
.. [5] With :fuse:`pt5_func` at ``oe`` the output is never enabled, whatever ``PT5`` is (case ``oe_pt5_in_sum_func_oe``; with ``as`` it always is: case ``oe_pt5_in_sum``; on an ATF1508AS, 2026-12-22 (``tests/bscan/results.txt``)).

.. _d_mux:
.. _dfast_mux:
.. _o_mux:

D/Q routing group
-----------------

.. todo:: write this

.. table::
   :widths: auto

   ========= ========== ============== ======== =======
   Configuration                       Routing
   ----------------------------------- ----------------
   d_mux     o_mux [4]_ dfast_mux [4]_ FF.D     IO.A
   ========= ========== ============== ======== =======
   ``comb``  ``sync``   ``pad``        ``xt``   ``ffq``
   ``fast``  ``sync``   ``pad``        ``ioq``  ``ffq``
   ``comb``  ``comb``   ``pt2``        ``xt``   ``xt``
   ``fast``  ``comb``   ``pt2``        ``pt2``  ``xt``
   ========= ========== ============== ======== =======

.. [4] Options :fuse:`o_mux` and :fuse:`dfast_mux` share a fuse.

.. note::

   With :fuse:`d_mux` at ``fast`` and :fuse:`dfast_mux` at ``pt2`` the storage element is loaded from ``PT2``. What else ``PT2`` then is depends on :fuse:`pt2_mux`. At ``sum`` it is nothing else: it is not an input of the sum term (``ST.I2`` is ``GND``), and ``y2`` stays ``VCC``, as the first table has it for ``sum``: the pad of the case showed the complement of the sum of the other terms. At ``xor`` it is ``y2`` as well, as the first table has it for ``xor``: the pad showed the sum exclusive-or ``PT2`` while the storage element loaded ``PT2`` (cases ``fast_pt2_xor_term``, ``fast_pt2_xor_register``, on an ATF1508AS, 2026-12-23 (``tests/bscan/results.txt``)). That is the one configuration in which a product term has two destinations (rule (1)). For ``sum``: case ``fast_pt2_sum``; on an ATF1508AS, 2026-12-22 (``tests/bscan/results.txt``)). This page used to say that the routing of ``PT2`` through :fuse:`dfast_mux` happened regardless of the other fuses that affect ``PT2`` and so violated rule (1).

A macrocell whose pad has no pin (32 of the ATF1508AS) has no output buffer in the database and so no ``o_mux``; its :fuse:`d_mux` and :fuse:`dfast_mux` are named by a rule of the fuse layout, not found in a fit (:ref:`device['derived'] <schema-derived>`). On a chip, with ``fast`` and ``pt2`` the storage element of such a macrocell loaded ``PT2`` (four macrocells), and with ``fast`` and ``pad`` it did not load ``PT2`` and read 0 (two macrocells), while a macrocell with a pin and the same options loaded the level on its pin, the second row of the table (cases ``predicted_d_mux*`` and ``predicted_dfast_mux*`` of ``tests/bscan/predicted``, on an ATF1508AS, 2026-12-23).

The pad input of a macrocell whose output is not enabled is the level on the pin, not the storage element (case ``disabled_output``). An output with :fuse:`output_driver` at ``open_drain`` drives its pin for a 0 and not for a 1 (case ``open_collector``).

.. _fb_mux:

FB routing group
----------------

.. todo:: write this

.. table::
   :widths: auto

   ============= =======
   Configuration Routing
   ------------- -------
   fb_mux        MC.FB
   ============= =======
   ``comb``      ``xt``
   ``sync``      ``ffq``
   ============= =======


.. _storage:
.. _reset:

FF/latch configuration
----------------------

:fuse:`storage` makes the storage element a D flip-flop (``dff``) or a D latch (``latch``); ``fuzzers/003-ff_type`` finds the fuse with the vendor's ``DFF`` and ``LATCH`` cells. Its data input is chosen by the :ref:`D/Q routing group <d_mux>`, its clock and clock enable by the :ref:`PT4 routing group <pt4_mux>`, its asynchronous reset by the :ref:`PT3 routing group <pt3_mux>` and its asynchronous set by the :ref:`PT5 routing group <pt5_mux>`.

:fuse:`reset` is the level of the storage element after power-on reset. It is not an option of its own: it is the fuse of :fuse:`xor_invert`, ``VCC`` where that is ``off`` and ``GND`` where it is ``on``. ``fuzzers/015-o_invert`` has this from the vendor's datasheet ("the state of each output will depend on the polarity of its buffer"), and ``notes/xor.txt`` reports the same seen on a device; the asynchronous reset and set are not affected by it (they make the storage element 0 and 1).

What the cases of ``tests/bscan/`` read on an ATF1508AS, 2026-12-22 (``tests/bscan/results.txt``):

* A flip-flop loads on the rising edge of its clock, and a latch is transparent while its enable (the clock input) is 1 (cases ``ff_edge``, ``latch_level``).
* With the clock enable at 0 a flip-flop keeps its state (case ``clock_enable``), and so does a latch, which is then closed while its clock is 1 (case ``latch_clock_enable``, 2026-12-23).
* With a clock that is constantly 1 (:fuse:`pt4_mux` at ``sum`` and :fuse:`pt4_func` at ``clk``, the state of every macrocell that the fitter does not use) a flip-flop never loads its data: it is what the asynchronous reset and set make it. A latch is transparent then: it follows its data (cases ``clk_vcc_ff``, ``clk_vcc_latch``, 2026-12-23).
* With the asynchronous reset and set both active, the storage element is 0: the reset wins (case ``reset_and_set``).
* After in-system programming a storage element is 0, for both values of the fuse that :fuse:`reset` shares with :fuse:`xor_invert` (case ``reset_option``): the option does not decide that state.

All of the above was read through the boundary register, which gives a design one clock edge for a scan and reads its own cells. With a Raspberry Pi Pico on twelve pins of the same chip as an outside driver (2026-12-23, I/O supply 3.3 V; the cases ``pico_*``):

* At speed: an eight-bit counter on ``GCLK3``, each bit a T flip-flop (:fuse:`xor_b_mux` at ``ff_qn``, :fuse:`xor_invert` at ``on``, its sum the AND of the bits below), held exactly the number of pulses sent to the clock pin, from one pulse at 1 kHz to 250003 pulses at 31.25 MHz, and its outputs divided a free-running clock of up to 62.5 MHz by two and by sixteen (cases ``pico_pulses_*``, ``pico_clock_*``; ``tests/bscan/pico/README.txt``).
* Seen on the pins of a running design, not in the boundary cells: an output with ``PT5`` as its enable follows its function while ``PT5`` is 1 and lets the pin go when it is 0; a level put on a pad whose output is off reaches the logic; a storage element with :fuse:`d_mux` at ``fast`` and :fuse:`dfast_mux` at ``pad`` loads the level that is on its pad at the clock's edge and keeps it until the next (cases ``pico_output_*``, ``pico_pad_input_running``, ``pico_input_register_running``; the level was on the pad milliseconds before the edge, so this says nothing of a setup time).

The state of the storage elements when the device starts, and how each part of it is known:

* *External* (the vendor's datasheets, each in its section "Power-up Reset"). All six documents of the AS series say the same and name no value: "At a point delayed slightly from VCC crossing VRST, all registers will be initialized, and the state of each output will depend on the polarity of its buffer." The three later revisions of the 5 V parts' documents (2021 and 2022; :doc:`../timing`) have the same sentence, without the comma, on pages 6, 7 and 8.

  * Atmel, "ATF1502AS and ATF1502ASL", Atmel-0995L-CPLD-ATF1502AS(L)-Datasheet_032014, section 7, page 8
  * Atmel, "ATF1504AS and ATF1504ASL", Atmel-0950P-CPLD-ATF1504AS(L)-Datasheet_032014, section 7, page 8
  * Atmel, "ATF1508AS / ATF1508ASL", Rev. 0784P–PLD–7/05, page 8
  * Atmel, "ATF1502ASV", 1615J–PLD–01/06, section 4, page 7
  * Atmel, "ATF1504ASV / ATF1504ASVL", Rev. 1409J–PLD–6/05, page 9
  * Atmel, "ATF1508ASV / ATF1508ASVL", Rev. 1408H–PLD–7/05, page 8

  A value is named in the datasheet of an older part that is not in this database: Atmel, "ATF1500A / ATF1500AL", Rev. 0759F–6/05, page 11, "Power-up Reset": "all registers will be reset to the low state. As a result, the registered output state will always be low on power-up." That is the ATF1500A's sentence, not one about the AS series; the AS series' documents replaced it by the one above.
* *Silicon* (case ``reset_option`` of ``tests/bscan/``, on an ATF1508AS, 2026-12-22): after in-system programming a storage element is 0, for both values of the fuse.
* *Open* (one of four things that still need a chip: :ref:`the list <bscan-open>`): the value after a cold power-up. The sentence of the ATF1500A's datasheet suggests 0, but the AS series' documents do not say so, and nothing here shows it. A power cycle with the storage elements observed would settle it; boundary scan alone cannot do that, since the device has to be read after it has been without power, and the bench of ``tests/bscan/`` has nothing that switches the chip's supply under a program's control.

What else is not established about the storage element is :ref:`listed above <logic-open>`.
