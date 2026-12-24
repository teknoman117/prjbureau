Timing
######

The chip database has no timing: the fuzzers find fuses, and a fuse map says nothing about delays. What the manufacturer's datasheets print about timing is in a file of its own beside the database, ``timing.json`` (schema: ``timing.schema.json``), **transcribed by hand** from those datasheets. It is not measured and it is not the output of a fuzzer. One kind of number in it has been held against one device, with ring oscillators (:ref:`below <timing-rings>`); nothing in the file comes from that. Every number in it names its source: the document, its revision, the table and the page.

.. code-block:: console

   $ python3 -m util.timing
   $ python3 -m util.timing ATF1508AS -10

The first lists the parts and their speed grades; the second prints every number of a part at a grade with its table and page, and what the paths of the timing model come to beside the numbers printed for them.

The datasheets
==============

.. list-table::
   :header-rows: 1

   * - Parts
     - Document
     - Speed grades of its AC table
     - Where the copy read is from
   * - ATF1502AS, ATF1502ASL
     - Atmel, "ATF1502AS and ATF1502ASL", Atmel-0995L-CPLD-ATF1502AS(L)-Datasheet_032014
     - -7, -10, -25
     - A copy identified by its own footer; the manufacturer's server refused the file (``doc0995.pdf``) on 2026-12-23.
   * - ATF1504AS, ATF1504ASL
     - Atmel, "ATF1504AS and ATF1504ASL", Atmel-0950P-CPLD-ATF1504AS(L)-Datasheet_032014
     - -7, -10, -25
     - Supplied by the owner of this fork on 2026-12-23, identified by its own footer; the manufacturer's server refused the file (``doc0950.pdf``).
   * - ATF1508AS, ATF1508ASL
     - Atmel, "ATF1508AS / ATF1508ASL", Rev. 0784P-PLD-7/05
     - -7, -10, -15, -20, -25
     - ``https://ww1.microchip.com/downloads/en/DeviceDoc/doc0784.pdf``, 2026-12-22
   * - ATF1502ASV
     - Atmel, "ATF1502ASV", 1615J-PLD-01/06
     - -15, -20
     - ``https://ww1.microchip.com/downloads/en/DeviceDoc/doc1615.pdf``, 2026-12-23
   * - ATF1504ASV, ATF1504ASVL
     - Atmel, "ATF1504ASV / ATF1504ASVL", Rev. 1409J-PLD-6/05
     - -15, -20
     - ``https://ww1.microchip.com/downloads/en/DeviceDoc/doc1409.pdf``, 2026-12-23
   * - ATF1508ASV, ATF1508ASVL
     - Atmel, "ATF1508ASV / ATF1508ASVL", Rev. 1408H-PLD-7/05
     - -15, -20
     - ``https://ww1.microchip.com/downloads/en/DeviceDoc/doc1408.pdf``, 2026-12-23

The documents are the manufacturer's and are not in this repository; nothing of them is but the numbers, the names of the parameters and a few sentences quoted. There is no timing here for the ATF1502BE and the ATF1504BE: no datasheet of theirs was read.

Which part has which grade is in each document's ordering information (``ordering`` in the file: the part, the grade and the temperature range of every ordering code, not whether the code can still be ordered). The grades of the L parts are the slow ones: ATF1502ASL and ATF1504ASL -25, ATF1508ASL -20 and -25, ATF1504ASVL and ATF1508ASVL -20.

The file
========

``timing.json`` is an object with ``documents`` and ``model``.

``documents`` is a list, one entry for each datasheet:

``device``, ``parts``
   The device of the chip database that the parts are (``ATF1508AS``), and the parts that the datasheet is for.

``source``
   ``publisher``, ``title``, ``revision``, and ``obtained``: where the copy read came from.

``conditions``
   What the datasheet states for its numbers, as it prints it: ``operating`` (the ambient temperature of the commercial and the industrial range and the supply voltages, from the table "DC and AC Operating Conditions"), ``output_load`` (the figure "Output AC Test Loads": the supply, the two resistors and the capacitance) and ``input`` (the figure "Input Test Waveforms and Measurement Levels"). Each has its ``table`` or ``figure`` and its ``page``.

``grades``
   The speed grades of the AC table's columns, fastest first.

``ordering``
   ``codes``: ``part``, ``grade`` and ``range`` of the ordering codes; ``table`` and ``page``.

``model``
   The ``figure`` and ``page`` of the document's timing model.

``notes``
   The notes printed under the AC table and under the power-down table.

``parameters``
   The rows of the tables "AC Characteristics" and "Power-down AC Characteristics", in the order printed. For each: ``symbol`` and ``name`` as printed, ``conditions`` where the document prints some under the name, ``unit``, ``table``, ``page``, and ``values``: for each speed grade ``min`` and ``max`` as far as the row has them. ``kind`` is ``external`` (what is seen at the pins), ``internal`` (a parameter that is printed in a block of the timing model), ``adder`` (``tRPA``) or ``power-down``.

   ``id`` is the name by which the model refers to the row. It is the symbol, with one exception that is this file's and not the datasheets': they print ``tSU``, ``tH``, ``tFSU`` and ``tFH`` twice, for the setup and hold times at the pins ("Global Clock Setup Time") and for those of the register itself ("Register Setup Time"); the second of each has the id ``tSU_reg``, ``tH_reg``, ``tFSU_reg``, ``tFH_reg``.

   ``unit_printed`` is there where the unit that the document prints is not the one in ``unit``: every document but the ATF1504AS(L)'s prints ``MHz`` for the hold time ``tFH`` (the file has ``ns``), and the ATF1508ASV(L)'s leaves the unit of ``tZX1`` out (``null``; the file has ``ns``).

``model`` is described :ref:`below <timing-model>`.

There are 987 numbers in 338 rows: 165, 191 and 287 for the ATF1502AS(L), ATF1504AS(L) and ATF1508AS(L), and 112, 116 and 116 for the ATF1502ASV, ATF1504ASV(L) and ATF1508ASV(L).

How it was read
===============

Text taken from a PDF misplaces the columns of a table easily, so every table was read twice, by two programs that do not share their way of finding columns: poppler's ``pdftotext -layout``, where a number's column is its character position under the heading ``Min`` or ``Max``, and MuPDF's structured text, where it is the position of its glyphs on the page. A cell went into the file only if both gave the same number in the same column. They agreed on every number. The cells that had to be settled by looking at the page were units:

* the four rows in µs of the power-down tables of the ATF1502AS(L) and the ATF1504AS(L) (page 15 of each), where the second program gave no unit: the pages print ``µs``;
* ``tZX1`` of the ATF1508ASV(L) (page 12), where neither gave one: the cell is empty on the page.

Pages were also looked at as images where a table seemed to lack something. Both did: see the next section. The names of the parameters, the conditions, the notes, the ordering codes and the citations were typed from the text, not taken by a program.

``util/test_timing.py`` checks the file against its schema, that every number has its document, table and page, the parts and grades, and the two findings below that are about the numbers themselves: which rows are not monotonic, and how the model's sums compare.

What the datasheets print that looks wrong, and is in the file as printed
=========================================================================

Nothing was corrected.

* ``tFH`` ("Global Clock Hold Time of Fast Input") has the unit ``MHz`` in five of the six documents.
* The ATF1502AS(L)'s and the ATF1502ASV's tables have no ``tOD2`` and no ``tOD3``, though their timing model figures name both. The file has no such rows for them.
* The ATF1504AS(L)'s AC table has three speed grades (-7, -10, -25) and its power-down table five (-7 to -25); the file has what each prints.
* ``tPD1`` and ``tPD2`` have a minimum of 3 ns at -15 in the documents that have that grade, and none at any other grade.
* From a faster to a slower grade a delay does not always grow: ``tOD1`` and ``tOD2`` are smaller at -10 than at -7 (2 and 1.5; 2.5 and 2.0), and in the ATF1508AS(L)'s table ``tSU_reg`` (3, 2, 4, 5, 6), ``tFSU_reg`` (3, 3, 2, 2, 3), ``tRD`` and ``tCOMB`` (1, 2, 1, 2, 2) go down and up. The register's setup time at -10 is 2 ns for the ATF1508AS and 3 ns for the ATF1502AS and the ATF1504AS. The tables of the ATF1502AS(L) and the ATF1504AS(L) are otherwise the same but in two cells at -25 (``tPEXP`` 2 and 1.2 ns, the register's ``tFH`` 5 and 2.5 ns).
* Note 2 of the AC tables says that ``tRPA`` "must be added to the tLAD, tLAC,tTIC, tACL, and tSEXP parameters for macrocells running in the reduced-power mode". No table has a ``tTIC``, and ``tACL`` is a clock's low time. The ATF1502ASV's table refers to that note and does not print it.
* The notes of the power-down tables say "For slow slew outputs, add tSSO"; no document has a ``tSSO``.
* The ordering information of a document has its own ``tPD``, ``tCO1`` and ``fMAX`` for each group of codes. They are not in the file, and they are not always the AC table's numbers: for the ATF1508ASL-20 the ordering table prints 12 ns and 83.3 MHz where the AC table has ``tCOP`` 10 ns and ``fMAX`` 41.7 MHz.

.. _timing-model:

The timing model
================

Every one of the six documents has a figure "Timing Model": a block diagram of delays between an input pin, an I/O pin and the register, each block with the symbols of the parameters that belong to it. There are no equations in any of them. ``model`` in the file has three things, and only the first is the datasheets':

``blocks``
   The diagram: for each block its ``name``, the ``parameters`` printed in it, and the blocks its arrows come ``from`` and go ``to``. The arrows were read from the figure of the ATF1508AS(L)'s document (page 15), enlarged. The figures of the ATF1504ASV(L)'s and the ATF1508ASV(L)'s documents, looked at as images, are the same drawing; of the other three only the blocks' labels were compared, not the arrows.

   In words: an input pin goes through the *Input Delay* (``tIN``) to the *Switch Matrix* (``tUIM``) and, beside it, straight to the *Global Control Delay* (``tGLOB``). An I/O pin goes through the *I/O Delay* (``tIO``) to the switch matrix and to the *Fast Input Delay* (``tFIN``). From the switch matrix: the *Logic Array Delay* (``tLAD``), the *Register Control Delay* (``tLAC``, ``tIC``, ``tEN``), the *Internal Output Enable Delay* (``tIOE``) and the *Foldback Term Delay* (``tSEXP``), whose output goes back into the logic array, the register control and the foldback terms. The logic array goes to the register block directly and through the *Cascade Logic Delay* (``tPEXP``), which also feeds itself. The *Register Delay* block (``tSU``, ``tH``, ``tPRE``, ``tCLR``, ``tRD``, ``tCOMB``, ``tFSU``, ``tFH``) takes the logic array, the register control, the global control and the fast input, and goes to the *Output Delay* (``tOD1`` to ``tOD3``, ``tXZ``, ``tZX1`` to ``tZX3``) and back to the switch matrix. The output delay is also reached by the internal output enable and by the global control.

``paths``
   Sums of parameters along those arrows, **written for this file**: an interpretation of the figure, printed in no datasheet. A path has the ids to ``add`` and to ``subtract``; ``floor`` where the result is not to go below a number; ``reciprocal`` where the result is 1000 divided by the sum (a frequency in MHz from times in ns); and ``compare`` where the path stands for an external parameter of the table: that parameter and whether its ``min`` or ``max`` is meant. A parameter's number in a sum is its maximum, or its minimum where the table has only that.

``reduced_power``
   The adder ``tRPA`` and the parameters it is ``added_to`` for a macrocell with :fuse:`low_power` on, as note 2 has it (``printed``), with what was made of the note's two odd names (``interpretation``): ``tTIC`` is read as ``tIC``, and ``tACL`` is left out.

``checks``
   For every document, speed grade and path with a ``compare``: what the sum comes to, what the table prints, and the difference.

.. list-table:: The sums
   :header-rows: 1

   * - Path
     - Sum
     - What it is
   * - ``tPD1``
     - ``tIN`` + ``tUIM`` + ``tLAD`` + ``tCOMB`` + ``tOD1``
     - An input pin, through the logic array, to an output pin, not registered.
   * - ``tPD2``
     - ``tIO`` + ``tUIM`` + ``tLAD`` + ``tCOMB``
     - An I/O pin, through the logic array, to the macrocell's feedback, not registered.
   * - ``tSU``
     - ``tIN`` + ``tUIM`` + ``tLAD`` + ``tSU_reg`` − ``tIN`` − ``tGLOB``
     - Setup of an input pin's data, through the logic array, before a global clock pin's edge: the data path less the clock path.
   * - ``tH``
     - ``tH_reg`` + ``tIN`` + ``tGLOB`` − ``tIN`` − ``tUIM`` − ``tLAD``, not below 0
     - Hold of that data after the global clock pin's edge: the clock path and the register's hold time less the data path (which the datasheets give only as a maximum), not below 0.
   * - ``tFSU``
     - ``tIO`` + ``tFIN`` + ``tFSU_reg`` − ``tIN`` − ``tGLOB``
     - Setup of an I/O pin's level as the fast input before a global clock pin's edge.
   * - ``tFH``
     - ``tFH_reg`` + ``tIN`` + ``tGLOB`` − ``tIO`` − ``tFIN``
     - Hold of the fast input after the global clock pin's edge.
   * - ``tCOP``
     - ``tIN`` + ``tGLOB`` + ``tRD`` + ``tOD1``
     - A global clock pin's edge to an output pin.
   * - ``tASU``
     - ``tIN`` + ``tUIM`` + ``tLAD`` + ``tSU_reg`` − ``tIN`` − ``tUIM`` − ``tIC``
     - Setup of an input pin's data before the edge of a clock made by a product term of another input pin.
   * - ``tAH``
     - ``tH_reg`` + ``tIN`` + ``tUIM`` + ``tIC`` − ``tIN`` − ``tUIM`` − ``tLAD``
     - Hold of that data after the product term clock's edge.
   * - ``tACOP``
     - ``tIN`` + ``tUIM`` + ``tIC`` + ``tRD`` + ``tOD1``
     - An input pin, through a product term clock, to an output pin.
   * - ``tCNT``
     - ``tRD`` + ``tUIM`` + ``tLAD`` + ``tSU_reg``
     - A register, through its feedback and the logic array, to a register on the same global clock: the shortest clock period.
   * - ``fCNT``
     - 1000 / (``tRD`` + ``tUIM`` + ``tLAD`` + ``tSU_reg``)
     - 1000 / that period.
   * - ``tACNT``
     - ``tRD`` + ``tUIM`` + ``tLAD`` + ``tSU_reg``
     - The same between registers on the same product term clock.
   * - ``fACNT``
     - 1000 / (``tRD`` + ``tUIM`` + ``tLAD`` + ``tSU_reg``)
     - 1000 / that period.
   * - ``fMAX``
     - 1000 / (``tCH`` + ``tCL``)
     - 1000 / (the global clock's high time and low time).
   * - ``foldback``
     - ``tSEXP``
     - What each foldback term on the way to the logic array adds to a path.
   * - ``cascade``
     - ``tPEXP``
     - What each macrocell that hands its sum on adds to a path.
   * - ``enable_by_term``
     - ``tIN`` + ``tUIM`` + ``tIOE`` + ``tZX1``
     - An input pin, through an output enable product term, to an output pin driven.
   * - ``disable_by_term``
     - ``tIN`` + ``tUIM`` + ``tIOE`` + ``tXZ``
     - The same, to an output pin released.
   * - ``enable_global``
     - ``tIN`` + ``tGLOB`` + ``tZX1``
     - An output enable pin to an output pin driven.
   * - ``disable_global``
     - ``tIN`` + ``tGLOB`` + ``tXZ``
     - The same, to an output pin released.
   * - ``clear_by_term``
     - ``tIN`` + ``tUIM`` + ``tLAC`` + ``tCLR`` + ``tOD1``
     - An input pin, through a clear product term, to an output pin.
   * - ``preset_by_term``
     - ``tIN`` + ``tUIM`` + ``tLAC`` + ``tPRE`` + ``tOD1``
     - An input pin, through a preset product term, to an output pin.
   * - ``clear_global``
     - ``tIN`` + ``tGLOB`` + ``tCLR`` + ``tOD1``
     - The global clear pin to an output pin.

Three things in these sums are choices: that a setup time at the pins is the data's path less the clock's (so the input delay cancels); that a hold time is the register's hold time and the clock's path less the data's path, though the tables have only the maximum of a delay where a minimum would be needed; and that ``tPD2`` ends at the feedback without the output buffer. The paths below ``fMAX`` in the table stand for nothing that the datasheets print, and nothing checks them.

The model against the table
===========================

If the sums are the model that the manufacturer had, they should give the external numbers. They do for the fast grades of the 5 V parts, and not for the slow ones:

* **-7, -10 and -15 of the ATF1508AS(L), -7 of the ATF1502AS(L) and the ATF1504AS(L)**: every sum is the printed number exactly (the frequencies to the digit printed), with two exceptions. ``tPD2`` is 1.5, 0.5 and 1 ns more in the table than the sum at -7, -10 and -15: whatever "Non-registered Feedback" is measured to, it is not what the sum takes it for. And the ATF1508AS(L)'s ``tASU`` at -10 is 1 ns more than its sum. That is fourteen of fifteen at -7 and -15 and thirteen at -10.
* **-10 of the ATF1502AS(L) and the ATF1504AS(L)**: nine of fifteen. Beside ``tPD2``, five differ (``tSU``, ``tCNT`` and ``tACNT`` are 1 ns less than the sum, and the two frequencies follow), and all five have the register's setup time in them, which is 3 ns in these two tables and 2 ns in the ATF1508AS(L)'s; with 2 ns they would agree.
* **-20 and -25**, the grades of the L parts: two to four of fifteen agree. The printed delays are mostly larger than the sums, by up to 5 ns (``tPD1`` and ``tACOP`` at -25: 25 ns printed, 20 ns summed), ``tPD2`` by up to 11 ns; a few setup and hold times are 1 or 2 ns smaller. The external numbers of these grades are not the sums of the internal ones. The ATF1508AS(L)'s ``fMAX`` is 41.7 MHz at -20 and 33.3 MHz at -25, where its clock's high and low times give 83.3 and 71.4.
* **The 3.3 V parts**: the ATF1502ASV agrees in eleven of fifteen at -15 and seven at -20. The ATF1504ASV(L) and the ATF1508ASV(L), whose tables are the same in every number, agree in nine of fifteen at both grades; their ``tCNT`` is 2 ns less than the sum.

In all, 151 of the 255 comparisons agree. Nothing in the file was changed to make more agree. A tool that computes a path from the internal numbers gets, for the slow grades, less than the datasheet promises at the pins; one that needs a guaranteed number should take the external parameter where there is one.

.. list-table:: Printed number less the model's sum, the ATF1502AS(L) and the ATF1504AS(L) (``=``: equal; ns, MHz for the frequencies)
   :header-rows: 1

   * - Path
     - 1502AS\ -7
     - 1502AS\ -10
     - 1502AS\ -25
     - 1504AS\ -7
     - 1504AS\ -10
     - 1504AS\ -25
   * - ``tPD1``
     - =
     - =
     - +5
     - =
     - =
     - +5
   * - ``tPD2``
     - +1.5
     - +0.5
     - +11
     - +1.5
     - +0.5
     - +11
   * - ``tSU``
     - =
     - -1
     - +5
     - =
     - -1
     - +5
   * - ``tH``
     - =
     - =
     - =
     - =
     - =
     - =
   * - ``tFSU``
     - =
     - =
     - +1
     - =
     - =
     - +1
   * - ``tFH``
     - =
     - =
     - -2
     - =
     - =
     - +0.5
   * - ``tCOP``
     - =
     - =
     - +2
     - =
     - =
     - +2
   * - ``tASU``
     - =
     - =
     - -1
     - =
     - =
     - -1
   * - ``tAH``
     - =
     - =
     - =
     - =
     - =
     - =
   * - ``tACOP``
     - =
     - =
     - +5
     - =
     - =
     - +5
   * - ``tCNT``
     - =
     - -1
     - +4
     - =
     - -1
     - +4
   * - ``fCNT``
     - =
     - +9.1
     - -5.6
     - =
     - +9.1
     - -5.6
   * - ``tACNT``
     - =
     - -1
     - +4
     - =
     - -1
     - +4
   * - ``fACNT``
     - =
     - +9.1
     - -5.6
     - =
     - +9.1
     - -5.6
   * - ``fMAX``
     - =
     - =
     - -11.4
     - =
     - =
     - -11.4

.. list-table:: Printed number less the model's sum, the ATF1508AS(L) (``=``: equal; ns, MHz for the frequencies)
   :header-rows: 1

   * - Path
     - 1508AS\ -7
     - 1508AS\ -10
     - 1508AS\ -15
     - 1508AS\ -20
     - 1508AS\ -25
   * - ``tPD1``
     - =
     - =
     - =
     - +2
     - +5
   * - ``tPD2``
     - +1.5
     - +0.5
     - +1
     - +3
     - +6
   * - ``tSU``
     - =
     - =
     - =
     - +3
     - +5
   * - ``tH``
     - =
     - =
     - =
     - =
     - =
   * - ``tFSU``
     - =
     - =
     - =
     - =
     - -1
   * - ``tFH``
     - =
     - =
     - =
     - +0.5
     - +0.5
   * - ``tCOP``
     - =
     - =
     - =
     - =
     - +2
   * - ``tASU``
     - =
     - +1
     - =
     - -1
     - -1
   * - ``tAH``
     - =
     - =
     - =
     - =
     - =
   * - ``tACOP``
     - =
     - =
     - =
     - +2
     - +5
   * - ``tCNT``
     - =
     - =
     - =
     - +1
     - +4
   * - ``fCNT``
     - =
     - =
     - =
     - +3.5
     - -5.6
   * - ``tACNT``
     - =
     - =
     - =
     - +1
     - +4
   * - ``fACNT``
     - =
     - =
     - =
     - +3.5
     - -5.6
   * - ``fMAX``
     - =
     - =
     - =
     - -41.6
     - -38.1

.. list-table:: Printed number less the model's sum, the 3.3 V parts (``=``: equal; ns, MHz for the frequencies)
   :header-rows: 1

   * - Path
     - 1502ASV\ -15
     - 1502ASV\ -20
     - 1504ASV\ -15
     - 1504ASV\ -20
     - 1508ASV\ -15
     - 1508ASV\ -20
   * - ``tPD1``
     - -1
     - +2
     - =
     - =
     - =
     - =
   * - ``tPD2``
     - +1
     - +3
     - =
     - =
     - =
     - =
   * - ``tSU``
     - =
     - +3
     - =
     - =
     - =
     - =
   * - ``tH``
     - =
     - =
     - =
     - =
     - =
     - =
   * - ``tFSU``
     - =
     - =
     - +1
     - +2
     - +1
     - +2
   * - ``tFH``
     - =
     - +0.5
     - -1
     - -1
     - -1
     - -1
   * - ``tCOP``
     - -1
     - =
     - =
     - =
     - =
     - =
   * - ``tASU``
     - =
     - -1
     - =
     - =
     - =
     - =
   * - ``tAH``
     - =
     - =
     - =
     - =
     - =
     - =
   * - ``tACOP``
     - -1
     - +2
     - =
     - =
     - =
     - =
   * - ``tCNT``
     - =
     - =
     - -2
     - -2
     - -2
     - -2
   * - ``fCNT``
     - =
     - +3.5
     - +10.2
     - +13.4
     - +10.2
     - +13.4
   * - ``tACNT``
     - =
     - =
     - -2
     - -2
     - -2
     - -2
   * - ``fACNT``
     - =
     - +3.5
     - +10.2
     - +6.2
     - +10.2
     - +6.2
   * - ``fMAX``
     - =
     - =
     - =
     - =
     - =
     - =


.. _timing-rings:

Against a chip: six ring oscillators
====================================

One thing in the table has been held against a device: how long a stage of logic takes, by ring oscillators on the ATF1508AS-10 of the boundary-scan bench (2026-12-23; ``tests/bscan/pico_ring``, ``pico_ring_direct`` and ``pico_ring_single``, whose readings are in ``tests/bscan/results.txt``; :doc:`tools/bscan`).

.. admonition:: How far this goes

   It is one chip, at the temperature of a room, its core on the board's 5 V and its I/O on 3.3 V, and what was measured is how long its logic *does* take. The table's numbers are maxima that the manufacturer guarantees for every part over 0 to 70 °C and 5 V ± 5 % (the ATF1508AS(L)'s document, 0784P, "AC Characteristics", pages 19 and 20, the column of the ``-10`` grade; an output delay is into 35 pF). A measured delay that is shorter than the table's says that this chip keeps the table at this point, and nothing more. It is no number to compute with, it says nothing of another part, another temperature or another supply, and nothing in ``timing.json`` was changed for it.

A ring is an odd number of inverting stages of one kind in a loop, so its period is twice the number of stages times the delay of one stage. The stages, and what each is in the parameters of the :ref:`timing model <timing-model>` (an interpretation, as every path of the model is):

``feedback``, ``feedback_five``
   A macrocell whose one product term is the feedback of the macrocell before it: through the switch matrix, a product term and the macrocell, ``tUIM + tLAD + tCOMB``. Three stages, and in a second ring five.

``cascade``
   The same, the product term in a macrocell that hands its sum to the next one, which is the stage's output: ``tUIM + tLAD + tPEXP + tCOMB``.

``foldback``
   The same through a foldback term and then a product term: ``tUIM + tSEXP + tLAD + tCOMB``.

``pin``, ``pin_slow``
   An output whose one product term is the pad of the output before it: out of the output buffer, in at the same pin, through the switch matrix, a product term and the macrocell. With :fuse:`slew_rate` at ``fast`` and the I/O supply at 3.3 V that is ``tIO + tUIM + tLAD + tCOMB + tOD2``; with ``slow``, ``tOD3`` in place of ``tOD2``. The pins of these two rings are connected to nothing but the board's traces, not to the 35 pF of the table.

Every macrocell here has :fuse:`low_power` off, so ``tRPA`` is not in it. The six rings are in six different logic blocks of the chip.

How a ring is counted. A pin of the bench's Raspberry Pi Pico lets the rings run or stand; standing, each stage is the complement of the one before, which the boundary register reads as the control. A ring clocks four T flip-flops in a row, and the last is on a pin of the Pico, which counts its rising edges for 100 ms by its crystal: a sixteenth of the ring. In ``pico_ring_single`` the Pico also chooses which one ring runs, and the ring itself is on a second pin: counted there edge by edge, in a second 100 ms, it came to 16.001 to 16.004 times its sixteenth for every ring, so the flip-flops take every edge of the ring and no other.

.. list-table:: Six rings on one ATF1508AS-10, each running alone (edges of its sixteenth in 100 ms; ns; the table's column is the sum of the maxima of ``timing.json`` at ``-10``)
   :header-rows: 1

   * - Ring
     - Stages
     - One stage, in the model's parameters
     - Table, a stage
     - Table, the period
     - Counted
     - Frequency
     - Period
     - A stage
     - Of the table
   * - ``feedback``
     - 3
     - ``tUIM`` + ``tLAD`` + ``tCOMB``
     - 8
     - 48
     - 168037
     - 26.89 MHz
     - 37.19
     - 6.20
     - 77 %
   * - ``feedback_five``
     - 5
     - ``tUIM`` + ``tLAD`` + ``tCOMB``
     - 8
     - 80
     - 102849
     - 16.46 MHz
     - 60.77
     - 6.08
     - 76 %
   * - ``cascade``
     - 3
     - ``tUIM`` + ``tLAD`` + ``tPEXP`` + ``tCOMB``
     - 8.8
     - 52.8
     - 159294
     - 25.49 MHz
     - 39.24
     - 6.54
     - 74 %
   * - ``foldback``
     - 3
     - ``tUIM`` + ``tSEXP`` + ``tLAD`` + ``tCOMB``
     - 13
     - 78
     - 119122
     - 19.06 MHz
     - 52.47
     - 8.74
     - 67 %
   * - ``pin``
     - 3
     - ``tIO`` + ``tUIM`` + ``tLAD`` + ``tCOMB`` + ``tOD2``
     - 10.5
     - 63
     - 185395
     - 29.66 MHz
     - 33.71
     - 5.62
     - 54 %
   * - ``pin_slow``
     - 3
     - ``tIO`` + ``tUIM`` + ``tLAD`` + ``tCOMB`` + ``tOD3``
     - 14
     - 84
     - 167096
     - 26.74 MHz
     - 37.40
     - 6.23
     - 45 %

These are the counts of the session of 2026-12-23, which runs every case of the bench in one go. In their first runs, some twenty minutes before, the same six rings were 0.8 to 1.1 % faster; no temperature was measured.

Read off the table, and no further than the admonition above allows:

* Every stage is shorter than the table's sum for it: 45 % to 77 % of it. The two that have an output buffer in them are the furthest below, on pins without the table's load.
* The ring of five stages and the ring of three give nearly the same stage (6.08 and 6.20 ns): the count is of the ring, and the stage is what divides it.
* What a path adds, measured as the difference between two rings (which are in different logic blocks, so some of each difference may be the place and not the path): the cascade 0.34 ns over the plain feedback (``tPEXP`` is 0.8 in the table); the foldback 2.55 ns (``tSEXP`` is 5); ``slow`` over ``fast`` 0.62 ns (``tOD3`` less ``tOD2`` is 3.5).
* The ring through pins with ``fast`` is *shorter* a stage than the ring through feedbacks, by 0.58 ns, where the model has it 2.5 ns longer. The measurement is sound (sixteen to one, as above); what makes a stage through an unloaded pad shorter than a stage through a feedback is not known. The two rings are in different logic blocks, and nothing here separates the block from the path.

Two more ways of counting the same rings, kept because the second went wrong:

.. list-table:: The same rings counted in other ways (edges in 100 ms)
   :header-rows: 1

   * - Ring
     - Alone: the ring's own pin
     - Alone: its sixteenth, in the next 100 ms
     - The one over the other
     - All six running: its sixteenth
     - Against alone
     - All six running: the ring's own pin
     - Over sixteen times its sixteenth
   * - ``feedback``
     - 2685051
     - 167778
     - 16.004
     - 167977
     - -0.0 %
     - 3098285
     - 1.15
   * - ``feedback_five``
     - 1644657
     - 102775
     - 16.003
     - 102902
     - +0.1 %
     - 3325814
     - 2.02
   * - ``cascade``
     - 2547388
     - 159197
     - 16.001
     - 159203
     - -0.1 %
     - 2583249
     - 1.01
   * - ``foldback``
     - 1905260
     - 119068
     - 16.001
     - 119026
     - -0.1 %
     - 3442941
     - 1.81
   * - ``pin``
     - 2964769
     - 185269
     - 16.003
     - 185543
     - +0.1 %
     - 3735090
     - 1.26
   * - ``pin_slow``
     - 2672509
     - 167014
     - 16.002
     - 167604
     - +0.3 %
     - 3557870
     - 1.33

* With all six rings running at once (``pico_ring``), a ring's sixteenth is within 0.3 % of what it is alone.
* With all six running and each ring's own output on a pin of the Pico (``pico_ring_direct``), the counts were 1.01 to 2.02 times what sixteen times the sixteenth gives, and all six much alike, which the rings are not. Six outputs switched at 17 to 30 MHz at once, each ring on its own time, on wires to neighbouring pins of the Pico, and the likely reason is that they disturb each other; with one ring running and its two pins apart, the counts agree. The reason was not shown: what was shown is that the disagreement goes away. A count on a pin of the Pico is to be trusted where one signal changes at a time.

What is in no datasheet
=======================

* **Minimum delays.** The tables have maxima for the delays (and a 3 ns minimum for ``tPD1`` and ``tPD2`` at one grade). A hold time at the pins cannot be computed from maxima; the sums for ``tH`` and ``tFH`` above are for comparison only.
* **The paths themselves.** Which parameters add along which path is not printed anywhere: see :ref:`above <timing-model>`.
* **Which parameter a clock enable takes.** The register control block has ``tLAC``, ``tIC`` and ``tEN`` ("Register Enable Time"); no path here uses ``tEN``.
* **Temperature and supply.** The numbers hold for the operating conditions of the document as a whole; there is no curve and no factor, but one sentence in the ordering information of the 2005 and 2006 documents on using a commercial part in the industrial range ("down-grade one speed grade" in the ATF1508AS(L)'s).
* **Loads other than the test load**, and the slow-slew adder ``tSSO`` that the power-down tables refer to.
* **What an option costs** beyond the rows of the table: :fuse:`slew_rate` is ``tOD3`` and ``tZX3`` against ``tOD1`` and ``tZX1``, :fuse:`low_power` is ``tRPA``; nothing is printed for :fuse:`pt_power`, for the choice of the feedback, or for the fast input register beyond ``tFIN``.
* **The BE series.**

Not transcribed, though the documents have it: the DC characteristics, the pin capacitances, the PCI tables and the absolute maximum ratings.
