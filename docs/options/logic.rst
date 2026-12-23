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

* **The XOR term and ``xor_invert``.** That the XOR term is the exclusive OR of ``XT.A`` and ``XT.B`` is in its name and in ``notes/xor.txt``, whose factored table has ``out = (a ^ b)`` or its complement for every combination. The table of the PT1/PT2 routing group shows ``xor_invert`` only as a change of ``XT.B``, which is no change in the rows where ``XT.B`` is ``ffqn``, while ``notes/xor.txt`` has the output inverted there too. The function of ``xt`` in today's option names, for all sixteen rows, has to be written down from ``notes/xor.txt`` and checked against it (no device is needed for that), or measured again.
* **The latch.** ``storage`` is ``latch`` for a design with the vendor's ``LATCH`` cell (``fuzzers/003-ff_type``). Which level of ``FF.CLK`` makes it transparent, and what ``FF.CE`` does to it, is not stated; ``util/tt2.py`` only records that the fitter treats the enable of the EDIF cell and the TT2 ``.LE`` function with opposite polarities. A device test, or a comparison with the vendor's simulation model.
* **``FF.CLK`` = ``VCC``** (``pt4_mux`` at ``sum`` with ``pt4_func`` at ``clk``): the table has it; what a storage element with a constant clock does (in particular as a latch) is not said.
* **The cascade.** Which macrocell's ``MC.CASOUT`` is an input of which macrocell's sum term, and what happens at the ends of a logic block. ``fuzzers/008-xor_a_cas_muxes`` only finds the fuse.
* **The clock enable, the reset and the set**: their active levels (high, as the vendor's cells have them, is assumed throughout), and which wins when reset and set are both active. ``notes/xor.txt`` only says that strobing one sets the storage element to 0 and the other to 1 whatever ``xor_invert`` is.
* **Timing and power**: nothing here says what ``low_power``, ``pt_power``, ``slew_rate`` or the feedback choice cost or gain; see :doc:`power` for what the options are.
* **A product term** with every fuse at ``1``, or with a signal and its complement both in it (:doc:`../schema`, ``pterm_points``).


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

   ============== ============ ============ =============== ====== ======== ========= =========
   Configuration                                            Routing
   -------------------------------------------------------- -----------------------------------
   xor_a_mux [1]_ xor_b_mux    cas_mux [1]_ xor_invert [2]_ XT.A   XT.B     MC.CASOUT MC.FLB
   ============== ============ ============ =============== ====== ======== ========= =========
   ``sum``        ``VCC_pt12`` ``GND``      ``on``          ``st`` ``VCC``  ``GND``   ¬\ ``yf``
   ``sum``        ``VCC_pt12`` ``GND``      ``off``         ``st`` ``y2``   ``GND``   ¬\ ``yf``
   ``sum``        ``ff_qn``    ``GND``      ``on``          ``st`` ``ffqn`` ``GND``   ¬\ ``yf``
   ``sum``        ``ff_qn``    ``GND``      ``off``         ``st`` ``ffqn`` ``GND``   ¬\ ``yf``
   ``VCC_pt2``    ``ff_qn``    ``sum``      ``on``          ``y2`` ``ffqn`` ``st``    ¬\ ``yf``
   ``VCC_pt2``    ``ff_qn``    ``sum``      ``off``         ``y2`` ``ffqn`` ``st``    ¬\ ``yf``
   ``VCC_pt2``    ``VCC_pt12`` ``sum``      ``on``          ``y2`` ``VCC``  ``st``    ¬\ ``yf``
   ``VCC_pt2``    ``VCC_pt12`` ``sum``      ``off``         ``y2`` ``y1``   ``st``    ``VCC``
   ============== ============ ============ =============== ====== ======== ========= =========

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
   ``as_oe`` ``oe``      ``VCC_pt5``          ``GND`` ``GND`` ``pt5``
   ``as_oe`` ``as``      ``GND``              ``GND`` ``pt5`` ``GND``
   ``as_oe`` ``as``      ``GOE1``..\ ``GOE6`` ``GND`` ``pt5`` ``GOE1``..\ ``GOE6``
   ``as_oe`` ``as``      ``VCC_pt5``          ``GND`` ``pt5`` ``VCC``
   ========= =========== ==================== ======= ======= ==================

.. [3] Although ``PT5`` is not routed to to either ``FF.AS`` or ``IO.EN`` in this configuration, :fuse:`pt5_func` must be set to ``as``.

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

   The routing of ``PT2`` through :fuse:`dfast_mux` violates rule (1) because it happens regardless of the state of other fuses that affect ``PT2`` (:fuse:`pt2_mux`, etc).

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

What is not established about the storage element is :ref:`listed above <logic-open>`.
