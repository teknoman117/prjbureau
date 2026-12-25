AS-series programming
#####################

ATF15xxAS devices are always controlled by the contents of the integrated Flash memory. They are in-system programmable via `JTAG <https://en.wikipedia.org/wiki/JTAG>`_ using a command set close to but not entirely compatible with `IEEE 1532 <https://standards.ieee.org/standard/1532-2000.html>`_.

See also :doc:`programming options <../options/program>`.

.. _jtagas-instrs:

JTAG instructions
=================

AS-series CPLDs have a 10 bit long instruction register, and support the following programming-related JTAG instructions:

.. table::
   :widths: auto

   ===================== ============ =============== =========
   Instruction           IR value     Selected DR     DR length
   ===================== ============ =============== =========
   ``IDCODE``            ``059``      ``IDCODE``      32
   ``ATF_READ_UES``      ``270``      ``UES``         16
   ``ATF_CONFIG``        ``280``      ``FLASH_KEY``   10
   ``ATF_READ``          ``28c``      ``BYPASS``      1
   ``ATF_DATA0..3``      ``290..293`` ``FLASH_DATA``  varies
   ``ATF_PROGRAM_ERASE`` ``29e``      ``BYPASS``      1
   ``ATF_ADDRESS``       ``2a1``      ``FLASH_ADDR``  11
   ``ATF_LATCH_ERASE``   ``2b3``      ``BYPASS``      1
   ``ATF_UNKNOWN``       ``2bf``      ``BYPASS``      1
   ===================== ============ =============== =========

.. todo::

   Update the description and usage for the ``ATF_UNKNOWN`` instruction based on recent discoveries.

.. _jtagas-layout:

Memory layout
=============

The geometry of the Flash memory varies with the CPLD density. The following table describes the memory layouts for all device densities:

.. table::
   :widths: auto

   ======= =========== ===== =========== ===== =========== =====
   Device     ATF1502AS         ATF1504AS         ATF1508AS
   ------- ----------------- ----------------- -----------------
   Region  Address(es) Width Address(es) Width Address(es) Width
   ======= =========== ===== =========== ===== =========== =====
   A-side  ``00..6c``  86    ``00..6c``  166   ``00..6c``  326
   B-side  ``80..e5``  86    ``80..e9``  166   ``80..fb``  326
   Config  ``100``     32    ``100``     32    ``100``     32
   JTAG    ``200``     4     ``200``     4     ``200``     4
   UES     ``300``     16    ``300``     16    ``300``     16
   ======= =========== ===== =========== ===== =========== =====

During :ref:`programming <flowas-program>` or :ref:`reading <flowas-read>`, the actual DR size is determined by the contents of ``FLASH_ADDR`` and the table above.

.. _jtagas-flows:

Programming flows
=================

In all programming flows below, after shifting into IR or DR, enter Run-Test/Idle.

.. _flowas-read-ues:

Read UES
--------

To read the user signature ``ues``:

  1. Shift ``ATF_READ_UES`` into IR.
  2. Shift ``ues`` out of DR.
  3. Bit-reverse ``ues``.

.. _flowas-enable:

Enable
------

To enter programming mode:

  1. Shift ``ATF_CONFIG`` into IR.
  2. Shift ``1b9`` into DR.

This sequence disables normal operation and enables programming operations. It also disables the output buffers. If bus keepers are enabled with the corresponding fuse, the outputs will weakly hold their current state during programming.

.. _flowas-disable:

Disable
-------

To leave programming mode:

  1. Shift ``ATF_CONFIG`` into IR.
  2. Shift ``000`` into DR.

This sequence disables programming operations and enables normal operation. It also resets both the macrocells and the JTAG TAP.

.. _flowas-erase:

Erase
-----

To erase the currently programmed configuration:

  1. Shift ``ATF_LATCH_ERASE`` into IR.
  2. Shift ``ATF_PROGRAM_ERASE`` into IR.
  3. Wait 210 ms.

.. _flowas-program:

Program
-------

To program a configuration word ``data`` to address ``addr``:

  1. Shift ``ATF_ADDRESS`` into IR.
  2. Shift ``addr`` into DR.
  3. Shift ``ATF_DATA0 + (addr >> 8)`` into IR.
  4. Shift ``data`` into DR.
     DR length is determined by the address and the :ref:`memory layout <jtagas-layout>`.
  5. Shift ``ATF_PROGRAM_ERASE`` into IR.
  6. Wait 30 ms.

.. _flowas-read:

Read
----

To read a configuration word ``data`` from address ``addr``:

  1. Shift ``ATF_ADDRESS`` into IR.
  2. Shift ``addr`` into DR.
  3. Shift ``ATF_READ`` into IR.
  4. Wait 20 ms.
  5. Shift ``ATF_DATA0 + (addr >> 8)`` into IR.
  6. Shift ``data`` out of DR.
     DR length is determined by the address and the :ref:`memory layout <jtagas-layout>`.

.. _flowas-blank:

Verify and blank check
----------------------

To verify a device against a configuration, :ref:`read <flowas-read>` every word and compare it with the expected one. To check that a device is blank, compare every word with all ones (the erased state).

.. _flowas-secure:

Secure
------

To set :ref:`read protection <read_protection>` on a programmed device:

  1. Shift ``ATF_ADDRESS`` into IR.
  2. Shift ``200`` into DR.
  3. Shift ``ATF_DATA2`` into IR.
  4. Shift a word with the ``read_protection`` cell (column 3) at 0 and every other cell at 1 into DR. Programming only clears cells, so the ones leave the word's other options as they are.
  5. Shift ``ATF_PROGRAM_ERASE`` into IR.
  6. Wait 30 ms.

The vendor software does this after programming and verifying the device for its *Program/Verify/Secure* operation, and for *Program/Verify* of a JED file whose ``G`` (security) field is 1. It writes the word ``1110`` (columns 0 to 2 at 1, column 3 at 0).

.. _flowas-order:

Order of programming
--------------------

The :doc:`programming options <../options/program>` require the word with ``arming_switch`` (at ``100``) to be written after every other word except the one with ``jtag_pin_func`` and ``read_protection`` (at ``200``), and that one last. If it disables the JTAG port or enables read protection, it can only be verified while those cells are still 1. :doc:`fuseconv <../tools/fuseconv>` therefore programs the device in this order:

  1. Every word except ``100`` and ``200``, then ``100``.
  2. The word ``200`` with ``read_protection`` and ``jtag_pin_func`` both at 1 (off and JTAG).
  3. Every word is verified.
  4. Only if the configuration asks for read protection or for the JTAG pins as user I/O: ``200`` again with its final value.

The vendor software writes the words in another order: after the rows ``200``, then the user signature (``300``), then ``100``. Whether a device that this disables the JTAG port of could be programmed that way depends on when ``jtag_pin_func`` takes effect. That has not been tested. The order above is correct either way.

.. _jtagas-variants:

Device variants
---------------

Every density has standard, low-power (``L``), 3.3 V (``V``) and 3.3 V low-power (``VL``) parts. They share the memory layout and the fuse packing. Their IDCODEs, as the vendor's BSDL files (``bsdl/``) give them (database ``idcodes``, read by ``fuzzers/035-idcode``); bit 12 may read either way (an ``X`` in the BSDL files), so the IDCODE check masks it:

.. table::
   :widths: auto

   ============= ============= ==============================================================
   Device        IDCODE        Source
   ============= ============= ==============================================================
   ATF1502AS     ``0150203f``  BSDL
   ATF1502ASV    ``0151203f``  BSDL
   ATF1504AS     ``0150403f``  BSDL
   ATF1504ASV    ``0151403f``  BSDL
   ATF1508AS     ``0150803f``  BSDL
   ATF1508ASV    ``0151803f``  BSDL
   ``…L``        as without L  BSDL of the part without L, which the vendor gives for both; the vendor software expects the same IDCODE
   ATF1502ASVL   ``0151203f``  assumed, as the ATF1502ASV's: there is no BSDL file for it, and the vendor software checks no IDCODE for it
   ============= ============= ==============================================================

The vendor software expects these values with every bit compared, and for the ATF1502ASVL it checks no IDCODE.
The database (``device['idcodes']``) has every value here but the assumed one.

.. _jtagas-fusemap:

Fuse packing
============

Running the place & route tool produces a fuse map; a 1d sequence of fuses. However, the device's Flash memory is organized as a series of words; a 2d array of cells. Fuses can be packed into and unpacked from the Flash memory by applying the permutations described below.

In all of the code fragments below, let ``jed_index`` be the index of a fuse, ``svf_row`` be the address of a word, and ``svf_col`` be the bit offset into the word. Then, packing and unpacking are bit copy operations between the two representations.

ATF1502AS
---------

The following snippet implements the packing (``jed_to_svf_coords``) and unpacking (``svf_to_jed_coords``) permutations for ATF1502AS:

.. literalinclude:: ../../util/device.py
   :linenos:
   :lines: 85-105,107-134
   :dedent: 4

ATF1504AS
---------

The following snippet implements the packing (``jed_to_svf_coords``) and unpacking (``svf_to_jed_coords``) permutations for ATF1504AS:

.. literalinclude:: ../../util/device.py
   :linenos:
   :lines: 150-168,170-197
   :dedent: 4

ATF1508AS
---------

The following snippet implements the packing (``jed_to_svf_coords``) and unpacking (``svf_to_jed_coords``) permutations for ATF1508AS:

.. literalinclude:: ../../util/device.py
   :linenos:
   :lines: 213-231,233-260
   :dedent: 4
