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

The chip database has all of this page that a programmer needs as data, in the node :ref:`device['jtag'] <schema-jtag>`: the instructions (there ``ISC_READ_UES``, ``ISC_CONFIG``, ``ISC_READ``, ``ISC_DATA``, ``ISC_PROGRAM_ERASE``, ``ISC_ADDRESS``, ``ISC_LATCH_ERASE`` and ``ISC_UNKNOWN``), the register lengths and keys, the memory layout, the fuse packing, and the steps of every operation with their waits. :doc:`fuseconv <../tools/fuseconv>` works from that node alone.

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

In all programming flows below, after shifting into IR or DR, enter Run-Test/Idle. The waits are given as round numbers; the database (``flow['waits']``) and fuseconv have each as the vendor software's files have it, one microsecond longer (and the waits around the first and the last TAP reset of a file another 20 µs).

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

Three cells decide in which order a device can be programmed: ``arming_switch`` (in the word at ``100``), and ``read_protection`` and ``jtag_pin_func`` (both in the word at ``200``). What is known about them, and how:

* The vendor software programs the word ``200`` with the value the fuse map has for it, after the words of the logic array and before the user signature (``300``) and the word ``100``. It then reads every word back, ``200`` included, and compares every bit. It does this for every fuse map, also for one that sets ``jtag_pin_func`` to ``user`` or ``read_protection`` to ``on``. This is known from the files it writes (:ref:`below <jtagas-determined>`): what it writes, not what a device then does.
* The :doc:`programming options <../options/program>` say that ``jtag_pin_func`` takes effect immediately once it is programmed, so that it has to be programmed in the very last operation, and the same of ``read_protection``; and that the word with ``arming_switch`` has to be written after every other word but that one. How that was determined is not recorded.
* The two do not agree. If ``jtag_pin_func`` took effect as soon as it is programmed, the vendor software's own file for such a fuse map could not finish: its programming of ``300`` and ``100`` and its whole verification come later. That suggests that the option takes effect only when the device leaves programming mode (or at power-up), and likewise ``read_protection``, which the vendor software checks for only after leaving and entering programming mode again. It is a suggestion: **neither order has been played into a device with such a fuse map by this project**, and a device whose JTAG port is disabled needs 12 V on :pin:`OE1` to be programmed again.

So there are two flows, and it is open which of the two orders a device needs, or whether it cares:

* The database (``device['jtag']['flow']``) describes the vendor software's operations, with its order, because that is the one sequence there is evidence for: it is what the manufacturer's programmer does to every device it programs. ``fuseconv --flow vendor`` writes it.
* :doc:`fuseconv <../tools/fuseconv>` by default (``--flow safe``) programs in an order that is right under either reading:

  1. Every word except ``100`` and ``200``, then ``100``.
  2. The word ``200`` with ``read_protection`` and ``jtag_pin_func`` both at 1 (off and JTAG).
  3. Every word is verified.
  4. Only if the configuration asks for read protection or for the JTAG pins as user I/O: ``200`` again with its final value. Programming only clears cells, so this leaves the rest of the word as it is.

  It differs from the vendor's in this order only, and in what the :ref:`vendor's flows <jtagas-vendor>` do around the words.

Read protection asked for by the security field of a JED file (``G1``) or by the operation is not part of this question: both flows, and the vendor software, set it with a :ref:`write of its own <flowas-secure>` after the verification.

.. _jtagas-variants:

Device variants
---------------

Every density has standard, low-power (``L``), 3.3 V (``V``) and 3.3 V low-power (``VL``) parts (database: ``device['jtag']['parts']``). They share the memory layout and the fuse packing. Their IDCODEs, as the vendor's BSDL files (``bsdl/``) give them (database: ``device['idcodes']``, read by ``fuzzers/035-idcode``):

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
   ``…L``        as without L  BSDL of the part without L: the vendor's readmes (``bsdl/*_readme.txt``) give the AS files for the AS and ASL parts, the ASV files for the ASV and ASVL parts; the vendor software expects the same IDCODE
   ATF1502ASVL   none          the vendor's readme (``bsdl/1502_readme.txt``) names no BSDL file for it, and the vendor software checks no IDCODE for it
   ============= ============= ==============================================================

Bit 12 may read either way according to the BSDL files (an ``X`` there; the ``mask`` of the database has it as 0). The vendor software expects these values with every bit compared, bit 12 as 0; whether any device reports a 1 there is not known. So the database keeps the BSDL files' mask, the vendor's flow compares every bit (the step ``["dr_idcode", "exact"]``), and fuseconv's own flow compares under the mask.

For the ATF1502ASVL the vendor software shifts one bit after the ``IDCODE`` instruction and expects a 1, the bit that every IDCODE begins with; the vendor's flow does the same for a part without an IDCODE in the database. fuseconv's own flow expects the ATF1502ASV's IDCODE of it, as the ASVL parts of the other densities have their ASV part's: an assumption.

.. _jtagas-vendor:

The vendor software's flows
---------------------------

The vendor software (Atmel ATMISP 7.3) has ten operations for a device. The database has what each does to a chain of one device, step by step and in full (``device['jtag']['flow']['operations']``: :ref:`the steps <schema-jtag>`; the names *begin*, *restart* and so on below are this page's), and ``fuseconv --flow vendor`` writes the SVF file of each from those steps:

.. table::
   :widths: auto

   ========================= ===================== =========================================================================================
   Vendor operation          Database operation    What it does, between *begin* and *end*
   ========================= ===================== =========================================================================================
   *Program/Verify*          ``program``           erase, restart, program every word, verify every word; with ``G1``, secure
   *Program/Verify/Secure*   ``program_secure``    erase, restart, program, verify, secure, restart, status
   *Verify*                  ``verify``            verify every word
   *Erase*                   ``erase``             erase, restart, blank check
   *Blank Check*             ``blank_check``       blank check, restart, status
   *Secure*                  ``secure``            secure, restart, status
   *Verify Secure*           ``verify_secure``     restart, status
   *Read UES*                ``read_ues``          ``ATF_READ_UES``, wait 20 ms, expect 16 zeros
   *Load*                    ``read``              restart, status, read every word (in an SVF file: a blank check)
   *Bypass*                  ``identify``          nothing
   ========================= ===================== =========================================================================================

where

* *begin* is: wait 50 ms, reset the TAP, wait 50 ms, :ref:`enable <flowas-enable>`, then the IDCODE check (:ref:`above <jtagas-variants>`); *end* is: :ref:`disable <flowas-disable>`, wait 10 ms, reset the TAP, wait 50 ms;
* *restart* is *end* and then *begin* without the IDCODE check;
* *erase* is the :ref:`erase <flowas-erase>` above, then ``ATF_UNKNOWN``, a TAP reset and a wait of 50 ms;
* *program* and *verify* go through the words in the order ``0c..6c``, ``80..e0``, ``00..0c``, ``e0`` to the last, ``200``, ``300``, ``100`` (``flow['order']``), :ref:`programming <flowas-program>` each (with ``ATF_UNKNOWN`` after the wait) or :ref:`reading <flowas-read>` and comparing each; *blank check* is *verify* against all ones;
* *secure* is the :ref:`write <flowas-secure>` of ``1110`` to ``200``;
* *status* reads the word ``100`` and shifts 33 zero bits through its 32-bit register without comparing them. This is what the vendor software does where it would look whether a device is protected; what it looks at is not in a file.

*Read UES* expects every bit of the user signature to be 0, which fails on a device whose signature is programmed.

"Writes the SVF file" is meant exactly: for each of these operations, a file that ``fuseconv --flow vendor`` writes is, byte for byte, the file that the vendor software writes for the same part and fuse map with its default SVF options (revision D, *Use state reset* on), except for the first line, which names the writer, and the second line of the vendor's file, which has the date and which fuseconv's file has not. ``util/test_fuseconv_vendor.py`` checks it against ``tests/atmisp/``: 37 files of the vendor's, kept as the SHA-256 of the file without those two lines, with the fuse maps they were written for (every operation; every part for *Erase*). What is not covered:

* chains of more than one device, and devices that are not AS-series;
* the vendor software's other SVF options. With revision C its files have the same steps, with the waits as counts of TCK periods that come to a thousandth of the time for the period given; without *Use state reset* they have the same steps without the TAP resets;
* JED files that the vendor software takes and fuseconv refuses: one with a wrong fuse checksum (the vendor software does not check it), one with lower-case field identifiers, and ones it takes and writes something for that is no conversion of them (fuse states other than 0 and 1, fields of 200 bytes or more, a fuse map of another density). ``tests/atmisp/`` has one of each.

Whether a device needs what the vendor's flows do beyond fuseconv's own flow is not known: enabling before the IDCODE check, the TAP reset and the restart after the erase, the waits around the TAP resets and after leaving programming mode, ``ATF_UNKNOWN`` after the erase, and the :ref:`order <flowas-order>` of the last words.

.. _jtagas-determined:

How the flows were determined
-----------------------------

Every statement on this page that is about the vendor software comes from the SVF files it writes for inputs made for the purpose; the software itself was only run. The database's node :ref:`device['jtag'] <schema-jtag>` is derived from such files by ``fuzzers/036-jtag``, with no value entered by hand:

.. code-block:: console

   $ PRJBUREAU_RUNNER=podman PRJBUREAU_JOBS=12 python3 -m util.fuzz --from 036-jtag ATF1502AS ATF1504AS ATF1508AS

**What it runs.** The vendor software, through :doc:`util.atmisp <../tools/atmisp>` (SVF revision D, TCK 1 µs, *Use state reset* on), for a chain of one device:

* *Bypass* for the name of the database entry and that name with ``L``, ``V`` and ``VL`` added. The names it writes a file for are the parts.
* For every part, each of its ten operations. Those that take a fuse map (*Program/Verify*, *Program/Verify/Secure*, *Verify*) four times: for a fuse map with every fuse 0 and one with every fuse 1, each without and with the security field ``G1``.
* For the part named as the entry, *Program/Verify* of the pattern fuse maps: in pattern *n*, fuse *i* is bit *n* of *i* (15, 16 and 17 patterns for the three densities).

That is 95, 96 and 97 files; with twelve at a time in containers the three densities took 4 min 21 s, and one at a time (``PRJBUREAU_RUNNER=local``, about a quarter of a minute a file) they would take over an hour. The files stay in ``work/jtag/`` and are used again by a later run that asks for the same.

**What it reads from them.** A file is a sequence of four kinds of statements: an instruction scan, a data scan (with or without an expected value, with or without a mask), a move to Run-Test/Idle or Test-Logic-Reset, and a wait. Its header says that every scan ends in Run-Test/Idle. A file with anything else is refused. From all files of a density:

* The instruction length is the one length of the instruction scans.
* What differs between the files for the two fuse maps is a word: a data scan. The instruction before it selects its register (``instruction`` of ``words``), the data scan before that one is its address, and its length is the word's width.
* The number of a fuse is spelled, pattern by pattern, in the cell that holds it (a cell that no fuse is in spells all ones, which is past the last fuse): the :ref:`packing <jtagas-fusemap>`.
* The instructions are named. The four that the BSDL files declare have their names (``EXTEST``, ``BYPASS``, ``SAMPLE``, ``IDCODE``). The others are named for what the files show of them:

  .. table::
     :widths: auto

     ===================== ==========================================================================================
     Name                  The instruction
     ===================== ==========================================================================================
     ``ISC_CONFIG``        of the first scan of every file; the register it selects takes the keys
     ``ISC_DATA``          the lowest of those whose register takes a word
     ``ISC_ADDRESS``       whose register is the last one scanned before a word's instruction (the address)
     ``ISC_PROGRAM_ERASE`` that follows a word shifted in without an expected value
     ``ISC_READ``          between the address and a word shifted with an expected value
     ``ISC_LATCH_ERASE``   directly before an ``ISC_PROGRAM_ERASE`` that follows no word
     ``ISC_READ_UES``      not named so far, whose register is scanned
     ``ISC_UNKNOWN``       that is left: nothing is scanned after it (there has to be exactly one)
     ===================== ==========================================================================================

  (The table at the :ref:`top of this page <jtagas-instrs>` has them as ``ATF_…``.)
* The keys are what is scanned after the first and after the last ``ISC_CONFIG`` of every file.
* Every statement becomes a step (:ref:`the steps <schema-jtag>`) by the instruction before it; a data scan through a word's register that is not as long as the word is the ``dr_status`` step. A wait is named for what it follows:

  .. table::
     :widths: auto

     =============== =====================================================================================
     Name            The wait
     =============== =====================================================================================
     ``end``         directly after a TAP reset
     ``after_erase`` the same, where the last instruction before the reset is ``ISC_UNKNOWN``
     ``program``     after ``ISC_PROGRAM_ERASE`` that follows a word shifted in
     ``erase``       after ``ISC_PROGRAM_ERASE`` otherwise
     ``read``        after ``ISC_READ`` or ``ISC_READ_UES``
     ``disable``     after the key that leaves programming mode
     ``start``       any other: at the beginning of a file, after another wait, after a TAP reset and a move
     =============== =====================================================================================

  In the first two rows the reset is the step directly before the wait; in the others, moves to Run-Test/Idle between the two are passed over. Every name has to have one time in all files.
* The steps on words are gathered. Where the steps from one ``ISC_ADDRESS`` to the next are the same for a word and for the word at the next address, they are the ``STEPS`` of an ``each_word``; a range of it ends where other steps follow a word (they are its ``AFTER``) or another address than the next, and its ranges are ``flow['order']``. Any other step on a word is put into a ``word`` step with the steps up to the last one on the same word, and no more. The source is ``"fuses"`` where the values are those of the fuse map in both files, ``"blank"`` where they are all ones (or where the word is only addressed), and otherwise the number that is there.
* What the security field adds to an operation's steps is its ``if_security`` step.
* The steps of an operation have to be the same for every part, and the identification scan of a part has to be what ``["dr_idcode", "exact"]`` says for it (:ref:`above <jtagas-variants>`).

Whenever one of these rules does not give exactly one answer, the fuzzer stops; it does not choose.

**What holds it to the vendor software afterwards.** ``tests/atmisp/`` keeps inputs and the digests of the vendor's files for them, ``python3 -m unittest util.test_fuseconv_vendor`` checks that ``fuseconv --flow vendor`` writes those files from the database, and :doc:`python3 -m util.atmispvec <../tools/atmispvec>` runs the vendor software on the inputs again and checks the digests.

**By hand.** To look at any of it, read the files with :doc:`svfinfo <../tools/svfinfo>`: those in ``work/jtag/``, or write them with :doc:`util.atmisp <../tools/atmisp>`, or by hand in the vendor software, for a chain of one device each and with *Write SVF file* selected (the files used were written with ATMISP 7.3, SVF revision D, TCK 1 µs, with the TAP reset option on: ``util.atmisp``'s defaults); a JED file written by the fitter for any design will do where one is needed, as long as it leaves ``read_protection`` off; for a JED file with ``G1``, add the field ``G1*`` after ``QF``. For example:

.. code-block:: console

   $ python3 -m util.atmisp -d ATF1504ASV --operation blank-check -o id_ATF1504ASV.svf
   $ python3 -m util.atmisp -d ATF1504AS --operation erase -o erase.svf
   $ python3 -m util.atmisp design.jed design_g1.jed
   $ python3 -m util.atmisp --operation program-secure -o secure.svf design.jed
   $ python3 -m util.svfinfo id_ATF1504ASV.svf
   $ python3 -m util.fuseconv -d ATF1504AS --operation erase fuseconv_erase.svf
   $ python3 -m util.svfinfo erase.svf fuseconv_erase.svf

Then:

.. table::
   :widths: auto

   =================================== =========================================== ===========================================================================================
   Statement                           Vendor operation(s)                         What to look at
   =================================== =========================================== ===========================================================================================
   What the vendor expects as IDCODE   *Blank Check* of each name                  ``svfinfo FILE``: "IDCODE expected" (none: a one-bit scan, for the ATF1502ASVL)
   Erase, blank check, verify          *Erase*, *Blank Check*, *Verify*            ``svfinfo VENDOR.svf FUSECONV.svf`` with the same device and ``--operation``: "same effect"
   Program                             *Program/Verify*                            the same, with the JED file
   Secure, and ``G1``                  *Program/Verify/Secure*; *Program/Verify*   ``svfinfo``: the steps end with ``IR 292`` ``DR 4 (7)``, written to ``200`` (the last of
                                       of the JED file with ``G1``                 "last writes") after the verification: column 3 cleared, columns 0 to 2 left at 1; and
                                                                                   ``svfinfo VENDOR.svf FUSECONV.svf`` against ``fuseconv --secure`` (or the ``G1`` file):
                                                                                   "same effect", on every density
   Vendor's order of the last words    *Program/Verify*                            "last writes": ``200 300 100``
   Memory layout                       *Program/Verify*                            "addresses scanned before each data instruction" (``ATF_DATA0`` to ``ATF_DATA3``)
   The vendor's other steps and waits  all of the above, and *Read UES*            ``svfinfo FILE``, the steps
   The whole of every operation        each operation                              ``cmp`` of the vendor's file and ``fuseconv --flow vendor``'s without their first lines
                                                                                   (the vendor's first two)
   =================================== =========================================== ===========================================================================================

What does not come from the vendor software's files:

* The names and codes of ``EXTEST``, ``BYPASS``, ``SAMPLE`` and ``IDCODE``, and the IDCODEs: the BSDL files and the parts the vendor's readmes say each is for (``bsdl/*_readme.txt``), by ``fuzzers/035-idcode``; for the ATF1502ASVL, which no file is for, fuseconv's own flow takes the ATF1502ASV's, an assumption.

* The meaning of the cells: ``read_protection``, ``jtag_pin_func`` and ``arming_switch`` are the database's (fuzzers 030, 033 and 034) for the ATF1502AS, ATF1504AS and ATF1508AS (``util/test_fuseconv_as.py`` checks that fuseconv has them there); the vendor's *secure* step agrees for ``read_protection``.
* The :ref:`order of programming <flowas-order>` of fuseconv's own flow: it follows the requirements of the :doc:`programming options <../options/program>`, and it was not tested on a device. Neither was the vendor's.
* That programming a word only clears cells, so that a word written twice holds the AND of both writes: the :doc:`programming options <../options/program>` (the "wired-AND nature" of the Flash memory); the vendor's *secure* step, which writes ones into the cells it leaves alone, agrees with it.

.. _jtagas-fusemap:

Fuse packing
============

Running the place & route tool produces a fuse map; a 1d sequence of fuses. However, the device's Flash memory is organized as a series of words; a 2d array of cells. Fuses can be packed into and unpacked from the Flash memory by applying the permutations described below.

The chip database has the packing as runs of fuses (:ref:`device['jtag']['packing'] <schema-jtag>`). For the fuse ``k`` places after the first of a run, let ``q = k div period`` and ``r = k mod period``. If the run goes along the address, the fuse is in the word at ``address + r``, in bit ``bit - q``; if it goes along the bit, in the word at ``address + q``, in bit ``bit - r``. A cell that no fuse is in is always 1, and the fuses after the last run (reserved, always 0) are in no word.

``fuzzers/036-jtag`` finds the cell of every fuse from SVF files that the vendor software writes for fuse maps with a pattern (:ref:`above <jtagas-determined>`), and folds the result into runs: from the lowest fuse not yet in a run, a run goes along the axis on which the next fuse lies, its period is the number of consecutive fuses that lie on that axis, and it is as long as the fuses that follow are where it puts them. The maps in ``fusemap/`` were made earlier by the same method, with ``python3 -m util.patgen``, the vendor software and ``python3 -m util.patmatch`` (``fusemap/generate.sh``); the fuzzer's map equals them, which ``util/test_fuseconv_vendor.py`` checks for every fuse and cell. ``python3 -m util.device`` writes the maps back from the runs.

ATF1502AS
---------

.. table::
   :widths: auto

   ================ =========== ======= ========== ===========
   Fuses            Address     Bit     Period     Along
   ================ =========== ======= ========== ===========
   ``0..7680``      ``c``       79      96         ``address``
   ``7680..15360``  ``80``      79      96         ``address``
   ``15360..16320`` ``0``       79      80         ``bit``
   ``16320..16720`` ``e0``      79      5          ``address``
   ``16720..16750`` ``e0``      85      5          ``address``
   ``16750..16782`` ``100``     31      32         ``bit``
   ``16782..16786`` ``200``     3       4          ``bit``
   ``16786..16802`` ``300``     15      16         ``bit``
   ================ =========== ======= ========== ===========

ATF1504AS
---------

.. table::
   :widths: auto

   ================ =========== ======= ========== ===========
   Fuses            Address     Bit     Period     Along
   ================ =========== ======= ========== ===========
   ``0..15360``     ``c``       165     96         ``address``
   ``15360..30720`` ``80``      165     96         ``address``
   ``30720..32640`` ``0``       165     160        ``bit``
   ``32640..34134`` ``e0``      165     9          ``address``
   ``34134..34166`` ``100``     31      32         ``bit``
   ``34166..34170`` ``200``     3       4          ``bit``
   ``34170..34186`` ``300``     15      16         ``bit``
   ================ =========== ======= ========== ===========

ATF1508AS
---------

.. table::
   :widths: auto

   ================ =========== ======= ========== ===========
   Fuses            Address     Bit     Period     Along
   ================ =========== ======= ========== ===========
   ``0..30720``     ``c``       325     96         ``address``
   ``30720..61440`` ``80``      325     96         ``address``
   ``61440..65280`` ``0``       325     320        ``bit``
   ``65280..74082`` ``e0``      325     27         ``address``
   ``74082..74114`` ``100``     31      32         ``bit``
   ``74114..74118`` ``200``     3       4          ``bit``
   ``74118..74134`` ``300``     15      16         ``bit``
   ================ =========== ======= ========== ===========

Addresses are hexadecimal, the rest decimal; a range of fuses excludes its upper bound.
