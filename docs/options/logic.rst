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

The ``xt`` column is the combinatorial function of the macrocell. When :fuse:`xor_invert` is ``on``, it is the complement of the exclusive OR of ``XT.A`` and ``XT.B``. For example, if only the sum term is used, ``xt`` is ``st`` when :fuse:`xor_invert` is ``on``, and ``¬st`` when it is ``off``. The truth tables that were collected from a device for every combination of these options are in ``notes/xor.txt``.

The cascade output of a macrocell is an input of the sum term of the next macrocell in the logic block; e.g. ``MC2`` receives the cascade output of ``MC1``. If :fuse:`cas_mux` is ``sum``, a macrocell passes on the cascade input it receives together with its own product terms. There are two independent cascade chains in each logic block, one for the first eight macrocells, and one for the last eight. The first macrocell of each chain does not have a cascade input, and the cascade output of the last one is not connected to anything.

.. note::

   The direction and the extent of cascade chains were observed on an ATF1508AS using boundary scan.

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
.. [6] ``PT5`` is not used in these configurations. This was observed on an ATF1508AS using boundary scan.
.. [5] If :fuse:`pt5_func` is set to ``oe`` in this configuration, the output is never enabled, regardless of the state of ``PT5``.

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

   The routing of ``PT2`` through :fuse:`dfast_mux` violates rule (1) if :fuse:`pt2_mux` is ``xor``, because ``PT2`` is then an input of both the storage element and the XOR term. If :fuse:`pt2_mux` is ``sum``, ``PT2`` is an input of the storage element only: it is disconnected from the sum term, and ``y2`` is ``VCC``. This was observed on an ATF1508AS using boundary scan.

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

:fuse:`storage` configures the storage element as a D flip-flop (``dff``) or a D latch (``latch``). Its data input is chosen by the :ref:`D/Q routing group <d_mux>`, its clock and clock enable by the :ref:`PT4 routing group <pt4_mux>`, its asynchronous reset by the :ref:`PT3 routing group <pt3_mux>`, and its asynchronous set by the :ref:`PT5 routing group <pt5_mux>`.

:fuse:`reset` is the level of the storage element after power-on reset. It shares a fuse with :fuse:`xor_invert`: the level is ``VCC`` if that is ``off``, and ``GND`` if it is ``on``. The asynchronous reset and set are not affected by this option.

The following behavior was observed on an ATF1508AS using boundary scan:

* A D flip-flop samples its input on the rising edge of the clock. A D latch is transparent while the clock is high.
* While the clock enable is low, both a D flip-flop and a D latch keep their state.
* If the clock is constantly high, which is the case if :fuse:`pt4_mux` is ``sum`` and :fuse:`pt4_func` is ``clk``, a D flip-flop never samples its input, and a D latch is always transparent.
* The asynchronous reset has priority over the asynchronous set.
* After in-system programming, the storage element is low regardless of the :fuse:`reset` option. Whether this option has any effect on ATF1508AS after a power cycle was not observed.
