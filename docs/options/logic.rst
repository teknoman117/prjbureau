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
                                    cascade output of a neighbouring macrocell as an input; which neighbour is not written
                                    down here.)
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

* **The latch and the clock enable**: what ``FF.CE`` does to a latch.
* **``FF.CLK`` = ``VCC``** (``pt4_mux`` at ``sum`` with ``pt4_func`` at ``clk``): the table has it; what a latch with a constant clock does is not said.
* **The cascade at the ends**: whether the last macrocell of a logic block hands on to the first of another (the eighth does not hand on to the ninth).
* **The state after a cold power-up**, as distinct from the state after programming: see :ref:`the storage element <storage>`.
* **Timing and power**: nothing here says what ``low_power``, ``pt_power``, ``slew_rate`` or the feedback choice cost or gain; see :doc:`power` for what the options are.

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

The column ``xt`` is the combinatorial function, as a pad with :fuse:`o_mux` at ``comb`` shows it. With :fuse:`xor_invert` at ``on`` it is the complement of the exclusive OR of the two inputs: so a macrocell with a plain sum (first row) has ``xt`` = ``st`` with ``on``, and ``xt`` = ¬\ ``st`` with ``off`` (second row, ``y2`` being ``VCC``). This table had no such column before, and read as if ``xt`` were the exclusive OR in every row; ``notes/xor.txt`` had the complement. The cases ``xor_sum`` and ``xor_flb`` of ``tests/bscan/`` read the pad for all 32 combinations of :fuse:`pt1_mux`, :fuse:`pt2_mux` and these four options, for every value of ``pt1``, ``pt2``, a third term of the sum and the register, on an ATF1508AS, 2026-12-22 (``tests/bscan/results.txt``): every one is as the table now has it. With ``ff_qn`` and ``on`` the storage element is a T flip-flop of the sum (case ``tff``).

A macrocell's cascade output goes to the next macrocell of its logic block (``MC38`` to ``MC39``), a macrocell that hands its sum on hands on what it receives with it, and the eighth macrocell of a block does not hand on to the ninth (cases ``cascade_neighbour``, ``cascade_chain``, ``cascade_8_to_9``; on an ATF1508AS, 2026-12-22 (``tests/bscan/results.txt``)).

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
   ``as_oe`` ``as``      ``GND``              ``GND`` ``pt5`` ``GND``
   ``as_oe`` ``as``      ``GOE1``..\ ``GOE6`` ``GND`` ``pt5`` ``GOE1``..\ ``GOE6``
   ``as_oe`` ``as``      ``VCC_pt5``          ``GND`` ``pt5`` ``VCC``
   ========= =========== ==================== ======= ======= ==================

.. [3] Although ``PT5`` is not routed to to either ``FF.AS`` or ``IO.EN`` in this configuration, :fuse:`pt5_func` must be set to ``as``.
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

   With :fuse:`d_mux` at ``fast`` and :fuse:`dfast_mux` at ``pt2`` the storage element is loaded from ``PT2``, and ``PT2`` is then not an input of the sum term, even with :fuse:`pt2_mux` at ``sum`` (case ``fast_pt2_sum``; on an ATF1508AS, 2026-12-22 (``tests/bscan/results.txt``)). This page used to say that the routing of ``PT2`` through :fuse:`dfast_mux` happened regardless of the other fuses that affect ``PT2`` and so violated rule (1).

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
* With the clock enable at 0 a flip-flop keeps its state (case ``clock_enable``).
* With the asynchronous reset and set both active, the storage element is 0: the reset wins (case ``reset_and_set``).
* After in-system programming a storage element is 0, for both values of the fuse that :fuse:`reset` shares with :fuse:`xor_invert` (case ``reset_option``): the option does not decide that state.

The state of the storage elements when the device starts, and how each part of it is known:

* *External* (the vendor's datasheet): Atmel, "ATF1508AS / ATF1508ASL", Rev. 0784P–PLD–7/05, section "Power-up Reset": "The ATF1508AS is designed with a power-up reset, a feature critical for state machine initialization. At a point delayed slightly from VCC crossing VRST, all registers will be initialized, and the state of each output will depend on the polarity of its buffer." It names no value.
* *Silicon* (case ``reset_option`` of ``tests/bscan/``, on an ATF1508AS, 2026-12-22): after in-system programming a storage element is 0, for both values of the fuse.
* *Open*: the value after a cold power-up. A datasheet of the low-power variant is reported to say that the registers are "reset to the low state" (in a third-party copy; not checked against the manufacturer's), and the owner of this fork reads the datasheet as saying 0. A power cycle with the storage elements observed would settle it; boundary scan alone cannot do that, since the device has to be read after it has been without power.

What else is not established about the storage element is :ref:`listed above <logic-open>`.
