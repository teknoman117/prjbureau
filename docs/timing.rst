Timing
######

The chip database has no timing: the fuzzers find fuses, and a fuse map says nothing about delays. What the manufacturer's datasheets print about timing is in a file of its own beside the database, ``timing.json`` (schema: ``timing.schema.json``), **transcribed by hand** from those datasheets, with the timing equations of the manufacturer's application note. It is not measured and it is not the output of a fuzzer. One kind of number in it has been held against one device, with ring oscillators (:ref:`below <timing-rings>`); nothing in the file comes from that. Every number in it names its source: the document, its revision, the table and the page.

.. code-block:: console

   $ python3 -m util.timing
   $ python3 -m util.timing ATF1508AS -10
   $ python3 -m util.timing ATF1508AS -10 --revision 0784P --slew slow --vccio 3.3
   $ python3 -m util.timing ATF1508AS

The first lists the documents with their parts and speed grades. The second prints every number of a part at a grade with its table and page, what the paths of the timing model come to beside the numbers printed for them, and the delay of every step that a path can be made of; the third does so from another document of the part, with the output buffer's delays that the model's rules choose for a slow slew rate and a 3.3 V I/O supply. The last prints the cells in which the documents of a part differ.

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
   * - ATF1502AS, ATF1502ASL
     - Microchip, "ATF1502AS/ATF1502ASL: ATF1502AS 5V 32-Macrocell CPLD Data Sheet", DS20006619A (revision A, 11/2021; "replaces Atmel document 0995")
     - -7, -10, -25
     - Supplied by the owner of this fork on 2026-12-23, identified by its own footer.
   * - ATF1504AS, ATF1504ASL
     - Microchip, "ATF1504AS/ATF1504ASL: ATF1504AS(L) 5V 64-Macrocell CPLD Data Sheet", DS20006580A (revision A, 08/2021; "replaces Atmel document 0950")
     - -7, -10, -25
     - The same.
   * - ATF1508AS, ATF1508ASL
     - Microchip, "ATF1508AS/ATF1508ASL: ATF1508AS(L) 5V 128-Macrocell CPLD Data Sheet", DS20006682A (revision A, 05/2022; "replaces Atmel document 0784")
     - -7, -10, -25
     - The same.

And one document that has no numbers, but what the datasheets lack: Microchip's application note AN6606, "ATF15XX CPLD Timing Calculation", DS00006606A (revision A, 10/2026; 14 pages; supplied by the owner of this fork on 2026-12-23, identified by its own footer). It is for all eleven AS and ASV parts, defines every internal and external parameter, has the timing model's figure, and gives equations for some of the external parameters. :ref:`The model <timing-model>` is built on it.

The documents are the manufacturer's and are not in this repository; nothing of them is but the numbers, the names of the parameters, the equations and a few sentences quoted. There is no timing here for the ATF1502BE and the ATF1504BE: no datasheet of theirs was read.

Which part has which grade is in each document's ordering information (``ordering`` in the file: the part, the grade and the temperature range of every ordering code, not whether the code can still be ordered). The grades of the L parts are the slow ones: ATF1502ASL and ATF1504ASL -25, ATF1508ASL -20 and -25, ATF1504ASVL and ATF1508ASVL -20.

.. _timing-revisions:

Two documents for a part
========================

The three 5 V parts have two documents each: Atmel's, and Microchip's of 2021 and 2022 that says it replaces it. Both are in the file, each a document of its own with its own citations, and neither was corrected by the other. The two were compared cell by cell:

.. list-table:: Every cell of the AC and power-down tables that differs between a part's two documents
   :header-rows: 1

   * - Parts
     - Row
     - What
     - Earlier (0995L, 0950P, 0784P)
     - Later (DS20006619A, DS20006580A, DS20006682A)
   * - ATF1502AS(L)
     - ``tFH``
     - the unit printed
     - "MHz"
     - "ns"
   * - ATF1504AS(L)
     - ``tZX1``
     - the conditions printed
     - "Slow slew rate = OFF; VCCIO = 5.0V; CL = 35pF"
     - "Slow slew rate = OFF; VCCIO = 3.3V; CL = 35 pF"
   * - ATF1504AS(L)
     - ``tZX3``
     - the conditions printed
     - "Slow slew rate = ON; VCCIO = 5.0V/3.3V; CL = 35pF"
     - "Slow slew rate = ON; VCCIO = 3.3V; CL = 35 pF"
   * - ATF1508AS(L)
     - (the table)
     - the speed grades
     - -7, -10, -15, -20, -25
     - -7, -10, -25
   * - ATF1508AS(L)
     - ``tFH``
     - the unit printed
     - "MHz"
     - "ns"
   * - ATF1508AS(L)
     - ``fMAX``
     - the value at -25
     - min 33.3
     - min 60
   * - ATF1508AS(L)
     - ``tOD1``
     - the value at -10
     - max 1.5
     - max 2.5
   * - ATF1508AS(L)
     - ``tOD2``
     - the value at -10
     - max 2
     - max 3
   * - ATF1508AS(L)
     - ``tZX1``
     - the conditions printed
     - "Slow slew rate = OFF; VCCIO = 5.0V; CL = 35 pF"
     - "Slow slew rate = OFF; VCCIO = 3.3V; CL = 35 pF"
   * - ATF1508AS(L)
     - ``tZX3``
     - the conditions printed
     - "Slow slew rate = ON; VCCIO = 5.0V/3.3V; CL = 35 pF"
     - "Slow slew rate = ON; VCCIO = 3.3V; CL = 35 pF"
   * - ATF1508AS(L)
     - ``tSU_reg``
     - the value at -10
     - min 2
     - min 3

That is all. For the ATF1502AS(L) and the ATF1504AS(L) no number differs between 2014 and 2021: only how a unit and two conditions are printed. For the ATF1508AS(L) the speed grades -15 and -20 are gone, and four numbers differ: the output buffer's two fast delays and the register's setup time at -10, each 1 ns more than in 2005, and ``fMAX`` at -25. No row came or went. Beside the tables: the ATF1508AS(L)'s operating conditions have the 3.3 V I/O supply as 3.0 V to 3.6 V where the document of 2005 has 2.7 V to 3.6 V; the note under the AC tables about ``tRPA`` names other parameters (:ref:`below <timing-model>`); and the three later documents have a section of figures, "Device Characteristics", which the ATF1502AS(L)'s and the ATF1504AS(L)'s documents of 2014 do not have (:ref:`the figures <timing-figures>`).

**Which one a user of the table gets.** The later document, unless another is named. The rule is in the file (``selection``, with the document for every part and grade worked out), and ``util.timing`` follows it: ``util.timing.document(timing, part)`` gives the latest document that has the part, ``document(timing, part, grade=...)`` the latest that has that speed grade (so the ATF1508AS's -15 and -20 come from 0784P, the only document that has them), and ``document(timing, part, revision='0784P')`` the one named. The later document is the default because it is what the manufacturer now publishes and says replaces the other; for two of the three parts the choice changes no number; and for the third, every number that differs in a delay is larger in the later document, so that a path computed from it is never shorter than from the earlier one.

It is not the default because it is the better table. On its face the later document of the ATF1508AS(L) is the less consistent one at -10:

* With the three numbers changed, the manufacturer's own equations (the application note's) no longer give the external numbers of the same column: ``tPD1`` sums to 11 ns where 10 is printed, ``tCOP`` to 6 where 5 is printed, ``tSU`` to 8 where 7 is printed, ``tCNT`` to 11 where 10 is printed. With the numbers of 2005 each of these sums is the printed number. (``tASU`` is the other way round: 3 is printed, the sum is 2 with the numbers of 2005 and 3 with those of 2022.)
* The three numbers are the three in which the column of 2005 is not monotonic (a -10 that is faster than the -7: ``tOD1`` 2, 1.5; ``tOD2`` 2.5, 2.0; ``tSU_reg`` 3, 2); in 2022 they are monotonic (2, 2.5; 2.5, 3.0; 3, 3). The later documents of the other two parts keep the faster -10: the ATF1502AS(L)'s its 1.5, the ATF1504AS(L)'s its 1.5 and 2.0.

So the two documents of the ATF1508AS(L) disagree on which is right at -10, the sums or the order of the grades, and nothing here decides it. A user who wants the internal numbers that add up to the external ones at -10 names ``0784P``; one who wants the larger takes the default. The ring oscillators :ref:`below <timing-rings>` are compared with both.

What else the later documents print that looks wrong is in the list :ref:`below <timing-odd>`.

The file
========

``timing.json`` is an object with ``documents``, ``selection``, ``notes`` and ``model``.

``documents`` is a list, one entry for each datasheet:

``device``, ``parts``
   The device of the chip database that the parts are (``ATF1508AS``), and the parts that the datasheet is for.

``source``
   ``publisher``, ``title``, ``revision``, ``date`` (the year and month of the revision) and ``obtained``: where the copy read came from. A document that says it replaces another has ``replaces``, the revision of that document in this file, and ``replaces_printed``, its own words for it.

``conditions``
   What the datasheet states for its numbers, as it prints it: ``operating`` (the ambient temperature of the commercial and the industrial range and the supply voltages, from the table "DC and AC Operating Conditions"), ``output_load`` (the figure "Output AC Test Loads": the supply, the two resistors and the capacitance) and ``input`` (the figure "Input Test Waveforms and Measurement Levels"). Each has its ``table`` or ``figure`` and its ``page``.

``io_supply``
   The I/O supplies that the document's operating conditions have, as the model's rules need them: ``core``, the supply of the internal logic, and ``supplies``, each with its ``volts``, whether it ``is`` the internal logic's (``core``) or lower (``low``), and for the output delay and the output enable delay of an output with the fast slew rate the parameter that the rule gives (``by_rule``) and the rows whose printed conditions name that voltage (``by_print``). A ``remark`` where the two are not the same (:ref:`below <timing-steps>`).

``grades``
   The speed grades of the AC table's columns, fastest first.

``ordering``
   ``codes``: ``part``, ``grade`` and ``range`` of the ordering codes; ``table`` and ``page``.

``model``
   The ``figure`` and ``page`` of the document's timing model.

``notes``
   The notes printed under the AC table and under the power-down table.

``absent``
   Where the document has no row for a parameter that a rule of the model can choose: the parameter's ``id``, the ``reason``, and what follows (``so``). The two documents of the ATF1502AS(L) and the ATF1502ASV's have it, for ``tOD2`` and ``tOD3``: an output with the slow slew rate, or on an I/O supply at the low voltage, has no output delay there. A tool reads it instead of finding the row missing.

``figures``
   The document's figures of device characteristics (:ref:`below <timing-figures>`): ``normalized_delay``, the figures of a normalised delay with the values read from them, and ``other``, the pages of the rest and what they plot.

``parameters``
   The rows of the tables "AC Characteristics" and "Power-down AC Characteristics", in the order printed. For each: ``symbol`` and ``name`` as printed, ``conditions`` where the document prints some under the name, ``unit``, ``table``, ``page``, and ``values``: for each speed grade ``min`` and ``max`` as far as the row has them. ``kind`` is ``external`` (what is seen at the pins), ``internal`` (a parameter that is printed in a block of the timing model), ``adder`` (``tRPA``) or ``power-down``.

   ``id`` is the name by which the model refers to the row. It is the symbol, with one exception that is this file's and not the datasheets': they print ``tSU``, ``tH``, ``tFSU`` and ``tFH`` twice, for the setup and hold times at the pins ("Global Clock Setup Time") and for those of the register itself ("Register Setup Time"); the second of each has the id ``tSU_reg``, ``tH_reg``, ``tFSU_reg``, ``tFH_reg``.

   ``unit_printed`` is there where the unit that the document prints is not the one in ``unit``: the five Atmel documents other than the ATF1504AS(L)'s print ``MHz`` for the hold time ``tFH`` (the file has ``ns``), and the ATF1508ASV(L)'s leaves the unit of ``tZX1`` out (``null``; the file has ``ns``).

``selection`` is which document serves a part: the ``rule`` in words, ``by`` (``source.date``) and ``take`` (``latest``), and ``defaults``, the rule worked out: for every part and speed grade the ``revision`` of the document that serves it. The order of ``documents`` decides nothing.

``notes`` is a list of the application notes that the model draws on (one): its ``id``, ``publisher``, ``title``, ``number``, ``revision``, ``date``, ``pages``, ``obtained``, the parts it ``covers`` and what it ``has``.

``model`` is described :ref:`below <timing-model>`.

There are 1494 numbers in 507 rows: 165, 191 and 287 for the ATF1502AS(L), ATF1504AS(L) and ATF1508AS(L) of 2014 and 2005; 112, 116 and 116 for the ATF1502ASV, ATF1504ASV(L) and ATF1508ASV(L); and 165, 171 and 171 for the three documents of 2021 and 2022.

How it was read
===============

Text taken from a PDF misplaces the columns of a table easily, so every table was read twice, by two programs that do not share their way of finding columns: poppler's ``pdftotext -layout``, where a number's column is its character position under the heading ``Min`` or ``Max``, and MuPDF's structured text, where it is the position of its glyphs on the page. A cell went into the file only if both gave the same number in the same column. They agreed on every number. The cells that had to be settled by looking at the page were units:

* the four rows in µs of the power-down tables of the ATF1502AS(L) and the ATF1504AS(L) (page 15 of each), where the second program gave no unit: the pages print ``µs``;
* ``tZX1`` of the ATF1508ASV(L) (page 12), where neither gave one: the cell is empty on the page.

The three documents of 2021 and 2022 were read the same way (their headings are ``Min.`` and ``Max.``, and an empty cell is a dash); the two programs agreed on every number and every unit, and nothing had to be settled.

The curves of the figures were not read by eye. The pages draw them as outlines, and the outline of a curve has what the eye would estimate: in the documents of 2021 and 2022 a curve is a smooth line through one point for each tick of its horizontal axis, and those points are the joints of the outline; in the document of 2005 it is a run of short straight pieces, which was taken where it crosses the ticks. A value is the height of that point between the frame's bottom (0.80) and top (1.20). Read so, the four documents that have the curves give the same values to 0.001, and each curve is 1.000 at the point that it is normalised to. What a value may be off by as a reading of the drawing is put at 0.005 in the file (a curve is drawn 0.9 point thick in a frame 100 points high); how well the drawing renders what was measured is not known.

Pages were also looked at as images where a table seemed to lack something. Both did: see the next section. The names of the parameters, the conditions, the notes, the ordering codes and the citations were typed from the text, not taken by a program.

``util/test_timing.py`` checks the file against its schema, that every number has its document, table and page, the parts and grades, and the findings below that are about the numbers themselves: which rows are not monotonic, in which cells a part's two documents differ, how the model's sums compare, that each equation cited from the application note has the parameters of its path and no other, that every named path is the sum of its steps and every step and rule has its citation, that the dedicated input pins are the database's pads without a macrocell, that the document for every part and grade is the one the selection rule gives, and that the four documents' curves are the same.

.. _timing-odd:

What the datasheets print that looks wrong, and is in the file as printed
=========================================================================

Nothing was corrected.

* ``tFH`` ("Global Clock Hold Time of Fast Input") has the unit ``MHz`` in five of the six Atmel documents; the three later documents print ``ns``.
* The ATF1502AS(L)'s tables (both documents) and the ATF1502ASV's have no ``tOD2`` and no ``tOD3``, though their timing model figures name both. The file has no such rows for them.
* The ATF1504AS(L)'s AC table has three speed grades (-7, -10, -25) and its power-down table five (-7 to -25); the file has what each prints.
* ``tPD1`` and ``tPD2`` have a minimum of 3 ns at -15 in the documents that have that grade, and none at any other grade.
* In the later documents of the ATF1504AS(L) and the ATF1508AS(L), ``tZX1`` has the conditions of ``tZX2`` ("Slow slew rate = OFF; VCCIO = 3.3V"; the earlier documents and the ATF1502AS(L)'s later one have 5.0V, and the application note has ``tZX1`` for VCCIO = VCCINT), and ``tZX3`` is for "VCCIO = 3.3V" where the earlier ones have "5.0V/3.3V".
* The later document of the ATF1502AS(L), a 5 V part, draws its output test load (Figure 1-2) on 3.0V, over the two resistors that the earlier document has on 5.0V. (The page's text has only ".0V"; the figure shows 3.0V.)
* The ordering table of the ATF1508AS(L)'s later document has a ``tPD1`` of 17.5 ns for the -7 codes (the AC table: 7.5), and for the -25 codes a ``tCOP`` of 15 ns and an ``fMAX`` of 70 MHz (the AC table: 13 and 60).
* At -10 the ATF1508AS(L)'s later document has internal numbers that do not add up to its external ones: :ref:`above <timing-revisions>`.
* From a faster to a slower grade a delay does not always grow: ``tOD1`` and ``tOD2`` are smaller at -10 than at -7 (2 and 1.5; 2.5 and 2.0), and in the ATF1508AS(L)'s table of 2005 ``tSU_reg`` (3, 2, 4, 5, 6), ``tFSU_reg`` (3, 3, 2, 2, 3), ``tRD`` and ``tCOMB`` (1, 2, 1, 2, 2) go down and up. The register's setup time at -10 is 2 ns for the ATF1508AS (2005) and 3 ns for the ATF1502AS and the ATF1504AS. The ATF1508AS(L)'s table of 2022, with three grades left, is monotonic in every row; those of the ATF1502AS(L) and the ATF1504AS(L) of 2021 are as before. The tables of the ATF1502AS(L) and the ATF1504AS(L) are otherwise the same but in two cells at -25 (``tPEXP`` 2 and 1.2 ns, the register's ``tFH`` 5 and 2.5 ns).
* Note 2 of the Atmel documents' AC tables says that ``tRPA`` "must be added to the tLAD, tLAC,tTIC, tACL, and tSEXP parameters for macrocells running in the reduced-power mode". No table has a ``tTIC``, and ``tACL`` is a clock's low time. The ATF1502ASV's table refers to that note and does not print it. The later documents' note 1 has "tLAD, tLAC, tIC, tACL or tACH, tEN and tSEXP", as the application note has; the two pulse widths are still in it.
* In the document of 2005 the vertical axis of the figure "Normalized TCO vs. Supply Voltage" is labelled "NORMALIZED TPD".
* The notes of the power-down tables say "For slow slew outputs, add tSSO"; no document has a ``tSSO``.
* The ordering information of a document has its own ``tPD``, ``tCO1`` and ``fMAX`` for each group of codes. They are not in the file, and they are not always the AC table's numbers: for the ATF1508ASL-20 the ordering table prints 12 ns and 83.3 MHz where the AC table has ``tCOP`` 10 ns and ``fMAX`` 41.7 MHz.

.. _timing-model:

The timing model
================

Every datasheet has a figure "Timing Model": a block diagram of delays between an input pin, an I/O pin and the register, each block with the symbols of the parameters that belong to it. There are no equations in any of them. The application note AN6606 has the same figure (its Figure 3-1, page 6: "All of the ATF15 CPLDs use the same timing model"), and with it what the datasheets lack: what each parameter is (Tables 1-1 and 2-1), rules for applying some of them, and equations for seven external delays. ``model`` in the file has all of it, and keeps apart what is the manufacturer's and what is this file's:

``figure``
   Where the note has the diagram.

``blocks``
   The diagram: for each block its ``name``, the ``parameters`` printed in it, and the blocks its arrows come ``from`` and go ``to``. The arrows were read from the figure of the ATF1508AS(L)'s document of 2005 (page 15), enlarged. The figures of the ATF1504ASV(L)'s and the ATF1508ASV(L)'s documents, looked at as images, are the same drawing; of the others, and of the note's, only the blocks' labels were compared, not the arrows.

   In words: an input pin goes through the *Input Delay* (``tIN``) to the *Switch Matrix* (``tUIM``) and, beside it, straight to the *Global Control Delay* (``tGLOB``). An I/O pin goes through the *I/O Delay* (``tIO``) to the switch matrix and to the *Fast Input Delay* (``tFIN``). From the switch matrix: the *Logic Array Delay* (``tLAD``), the *Register Control Delay* (``tLAC``, ``tIC``, ``tEN``), the *Internal Output Enable Delay* (``tIOE``) and the *Foldback Term Delay* (``tSEXP``), whose output goes back into the logic array, the register control and the foldback terms. The logic array goes to the register block directly and through the *Cascade Logic Delay* (``tPEXP``), which also feeds itself. The *Register Delay* block (``tSU``, ``tH``, ``tPRE``, ``tCLR``, ``tRD``, ``tCOMB``, ``tFSU``, ``tFH``) takes the logic array, the register control, the global control and the fast input, and goes to the *Output Delay* (``tOD1`` to ``tOD3``, ``tXZ``, ``tZX1`` to ``tZX3``) and back to the switch matrix. The output delay is also reached by the internal output enable and by the global control.

``definitions``
   What the note says each parameter is: its ``id``, what the note ``says`` in this file's words (the note's sentences are its own and are not copied), and the ``source``: the note's table and page.

``rules``
   The note's rules for applying the parameters, each with its ``source`` and, where the rule hangs on the wording, the sentence quoted. A rule that chooses among parameters has ``choose``: the parameters and when each applies, in words; and ``selection``, the same as data: for each ``slew_rate`` (``fast``, ``slow``) and ``io_supply`` (``core``, ``low``) the ``parameter``. One that adds a parameter has ``adds`` and either ``per`` (for what) or ``added_to`` (to which parameters); the cascade's has ``count``, how often. ``options`` ties a rule to fuse options of the chip database.

``io_supply``
   What ``core`` and ``low`` mean: the note's "VCCIO = VCCINT" and "VCCIO operates at low voltage". Which voltage is which for a document is in the document (``io_supply``).

``dedicated_inputs``
   The pads that are the "dedicated input pins" of ``tIN`` and ``tGLOB``, for each device of the chip database.

``steps``
   What a path is made of (:ref:`below <timing-steps>`): for each step its ``id``, ``what`` it is, whether the model has a delay for it (``covered``), the ``parameter`` (``null`` for a step that adds nothing, and for one that is not covered), the ``rule`` that chooses or counts the parameter where one does, and where it is from: ``source`` (the note's definition) and ``also`` (the note's equations that have it), an ``interpretation`` where something of it is this file's. A step that is not covered has the ``reason`` and the parameters that come ``nearest``.

``paths``
   Sums of parameters. A path has the ids to ``add`` and to ``subtract``; ``floor`` where the result is not to go below a number; ``reciprocal`` where the result is 1000 divided by the sum (a frequency in MHz from times in ns); ``select`` where one of its parameters is the default of a rule's choice (``{"tOD1": "output_delay"}``: ``util.timing.evaluate`` takes ``tOD2`` or ``tOD3`` in its place when asked to); and ``compare`` where the path stands for an external parameter of the tables: that parameter and whether its ``min`` or ``max`` is meant. A parameter's number in a sum is its maximum, or its minimum where the table has only that.

   A path's ``steps`` are the same sum step by step: the ids of the steps to ``add`` and to ``subtract``, in the order of the parameters. (``fMAX`` has ``not_steps`` instead: it is made of two external numbers.)

   **Where a path is from** is in the path. One with a ``source`` is an equation of the note: the figure or section, the page, and the ``equation`` as the note prints it. One with an ``interpretation`` was written for this file, along the arrows of the figure, and is printed nowhere; the text says what it rests on. One with both has the note's equation and something added, and says which part is which.

``reduced_power``
   The adder ``tRPA`` and the parameters it is ``added_to`` for a macrocell with :fuse:`low_power` on, as the note has it; ``printed``: the three sentences that say so (the note's, the later datasheets', the earlier datasheets'); ``pulse_widths``: the two of them that are no delays, and what can be said of them (:ref:`below <timing-steps>`); and a ``remark`` on what the sentences leave open.

``checks``
   For every document, speed grade and path with a ``compare``: the document's ``revision``, what the sum comes to, what the table prints, and the difference; for a path with a floor also the ``sum`` before the floor.

Seven of the paths are the note's. Before the note was read, all of them were this file's interpretation of the figure; the six equations that the note gives for a parameter of the tables turned out to be the sums that the file had (the note's Figure 4-5 and its second example call the clock-to-output delay ``tCO1`` and ``tCOP``; the tables have ``tCOP``), so no sum changed, and what changed is what each sum is worth. The seventh, ``tGCLR``, is the path that the file had as ``clear_global``; no table has a ``tGCLR``.

.. list-table:: The sums
   :header-rows: 1
   :widths: 8 26 30 36

   * - Path
     - Sum
     - What it is
     - Where it is from
   * - ``tPD1``
     - ``tIN`` + ``tUIM`` + ``tLAD`` + ``tCOMB`` + ``tOD1``\ [#choice]_
     - An input pin, through the logic array, to an output pin, not registered.
     - The note: Figure 4-1. Combinatorial Delay, page 7 (``tPD1 = tIN + tUIM + tLAD + tCOMB + (tOD1 or tOD2 or tOD3)``)
   * - ``tPD2``
     - ``tIO`` + ``tUIM`` + ``tLAD`` + ``tCOMB``
     - An I/O pin, through the logic array, to the macrocell's feedback, not registered.
     - **This file's.** The note defines tPD2 (to where the signal is feedback to another macrocell) and gives no equation for it.
   * - ``tSU``
     - ``tIN`` + ``tUIM`` + ``tLAD`` + ``tSU_reg`` − ``tIN`` − ``tGLOB``
     - Setup of an input pin's data, through the logic array, before a global clock pin's edge: the data path less the clock path.
     - The note: Figure 4-2. Setup Time, page 7 (``tSU = (tIN + tUIM + tLAD) - (tIN + tGLOB) + tSU``)
   * - ``tH``
     - ``tH_reg`` + ``tIN`` + ``tGLOB`` − ``tIN`` − ``tUIM`` − ``tLAD``, not below 0
     - Hold of that data after the global clock pin's edge: the clock path and the register's hold time less the data path (which the datasheets give only as a maximum), not below 0.
     - The note: 5. Examples, Example 2, page 11 (``tH = (tIN + tGLOB) - (tIN + tUIM + tLAD) + tH``). The equation is the note's. That the result is not below 0 is this file's: the equation gives a negative number at every grade of every document, where every table prints 0.
   * - ``tFSU``
     - ``tIO`` + ``tFIN`` + ``tFSU_reg`` − ``tIN`` − ``tGLOB``
     - Setup of an I/O pin's level as the fast input before a global clock pin's edge.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``tFH``
     - ``tFH_reg`` + ``tIN`` + ``tGLOB`` − ``tIO`` − ``tFIN``
     - Hold of the fast input after the global clock pin's edge.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``tCOP``
     - ``tIN`` + ``tGLOB`` + ``tRD`` + ``tOD1``\ [#choice]_
     - A global clock pin's edge to an output pin.
     - The note: Figure 4-5. Clock-to-Output Delay, page 8 (``tCO1 = tIN + tGLOB + tRD + (tOD1 or tOD2 or tOD3)``)
   * - ``tASU``
     - ``tIN`` + ``tUIM`` + ``tLAD`` + ``tSU_reg`` − ``tIN`` − ``tUIM`` − ``tIC``
     - Setup of an input pin's data before the edge of a clock made by a product term of another input pin.
     - The note: Figure 4-4. Asynchronous Setup Time, page 8 (``tASU = (tIN + tUIM + tLAD) - (tIN + tUIM + tIC) + tSU``)
   * - ``tAH``
     - ``tH_reg`` + ``tIN`` + ``tUIM`` + ``tIC`` − ``tIN`` − ``tUIM`` − ``tLAD``
     - Hold of that data after the product term clock's edge.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``tACOP``
     - ``tIN`` + ``tUIM`` + ``tIC`` + ``tRD`` + ``tOD1``\ [#choice]_
     - An input pin, through a product term clock, to an output pin.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``tCNT``
     - ``tRD`` + ``tUIM`` + ``tLAD`` + ``tSU_reg``
     - A register, through its feedback and the logic array, to a register on the same global clock: the shortest clock period.
     - The note: Figure 4-3. Counter Frequency, page 7 (``tCNT = tRD + tUIM + tLAD + tSU``)
   * - ``fCNT``
     - 1000 / (``tRD`` + ``tUIM`` + ``tLAD`` + ``tSU_reg``)
     - 1000 / that period.
     - The note: Figure 4-3. Counter Frequency, page 7 (``tCNT = tRD + tUIM + tLAD + tSU``). The period is the note's tCNT; that fCNT is 1000 divided by it is this file's.
   * - ``tACNT``
     - ``tRD`` + ``tUIM`` + ``tLAD`` + ``tSU_reg``
     - The same between registers on the same product term clock.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``fACNT``
     - 1000 / (``tRD`` + ``tUIM`` + ``tLAD`` + ``tSU_reg``)
     - 1000 / that period.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``fMAX``
     - 1000 / (``tCH`` + ``tCL``)
     - 1000 / (the global clock's high time and low time).
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``foldback``
     - ``tSEXP``
     - What each foldback term on the way to the logic array adds to a path.
     - **This file's.** A reading of the note's definition of tSEXP (through the foldback array, back into the logic array); the note gives no equation with it.
   * - ``cascade``
     - ``tPEXP``
     - What a group of up to five cascaded product terms adds to a path.
     - The note: Table 1-1. Internal Timing Parameters, page 3
   * - ``enable_by_term``
     - ``tIN`` + ``tUIM`` + ``tIOE`` + ``tZX1``\ [#choice]_
     - An input pin, through an output enable product term, to an output pin driven.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``disable_by_term``
     - ``tIN`` + ``tUIM`` + ``tIOE`` + ``tXZ``
     - The same, to an output pin released.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``enable_global``
     - ``tIN`` + ``tGLOB`` + ``tZX1``\ [#choice]_
     - An output enable pin to an output pin driven.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``disable_global``
     - ``tIN`` + ``tGLOB`` + ``tXZ``
     - The same, to an output pin released.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``clear_by_term``
     - ``tIN`` + ``tUIM`` + ``tLAC`` + ``tCLR`` + ``tOD1``\ [#choice]_
     - An input pin, through a clear product term, to an output pin.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``preset_by_term``
     - ``tIN`` + ``tUIM`` + ``tLAC`` + ``tPRE`` + ``tOD1``\ [#choice]_
     - An input pin, through a preset product term, to an output pin.
     - **This file's.** A reading of the model's figure; the application note gives no equation for it.
   * - ``clear_global``
     - ``tIN`` + ``tGLOB`` + ``tCLR`` + ``tOD1``\ [#choice]_
     - The global clear pin to an output pin.
     - The note: 5. Examples, Example 2, page 11 (``tGCLR = tIN + tGLOB + tCLR + tOD1``)
   * - ``enable_setup``
     - ``tIN`` + ``tUIM`` + ``tEN`` + ``tSU_reg`` − ``tIN`` − ``tGLOB``
     - Setup of an input pin's level as a clock enable made by a product term, before a global clock pin's edge.
     - **This file's.** Made like the note's tSU with tEN in the place of tLAD: the note defines tEN and says that the register's setup time is for data and enable, and gives no equation.

.. [#choice] The default of a choice that a rule makes: ``tOD1``, ``tOD2`` or ``tOD3``; ``tZX1``, ``tZX2`` or ``tZX3``.

What the note's equations leave to interpretation, and still is one:

* **The hold time.** The note's ``tH = (tIN + tGLOB) - (tIN + tUIM + tLAD) + tH`` is the clock's path and the register's hold time less the data's path, where the tables have only the maximum of the data's path. It comes to -1 to -3 ns at every grade of every document, and every table prints 0. That a hold time is not below 0 is this file's addition; without it the equation agrees with no table.
* **The paths that the note does not give**: ``tPD2`` (the note defines it, as an I/O pin's signal through a macrocell's combinatorial logic to where it is feedback to another macrocell, and gives no sum), the fast input's ``tFSU`` and ``tFH``, the array clock's ``tAH``, ``tACOP`` and ``tACNT``, and ``fMAX``. They are made like the note's: a setup time is the data's path less the clock's, a hold time the other way round.
* **A frequency** is taken as 1000 divided by the period; the note's Figure 4-3 is titled "Counter Frequency" and gives the period.

.. list-table:: The rules
   :header-rows: 1
   :widths: 12 44 44

   * - Rule
     - What it says
     - Where the note has it
   * - ``output_delay``
     - Which output buffer delay a path through an output pin takes. ``tOD1``: slow slew rate off, VCCIO = VCCINT; ``tOD2``: slow slew rate off, VCCIO at the low voltage; ``tOD3``: slow slew rate on.
     - Table 1-1. Internal Timing Parameters, page 3
   * - ``output_enable_delay``
     - Which output enable delay a path that enables an output pin takes. ``tZX1``: slow slew rate off, VCCIO = VCCINT; ``tZX2``: slow slew rate off, VCCIO at the low voltage; ``tZX3``: slow slew rate on.
     - Table 1-1. Internal Timing Parameters, page 3
   * - ``cascade``
     - A function that takes product terms through the cascade pays tPEXP once for every group of up to five cascaded terms.
     - Table 1-1. Internal Timing Parameters, page 3: "For every group of up to five cascaded logic terms added to a single function, one additional tPEXP delay is added to the timing path."
   * - ``reduced_power``
     - A macrocell in reduced-power mode pays tRPA on its logic array delay, on its register control delays and on its foldback term delay.
     - Table 1-1. Internal Timing Parameters, page 4: "tRPA must be added to the logic array delay (tLAD), register control delays (tLAC, tIC, tACL, tACH and tEN), and foldback term delay (tSEXP) timing paths."
   * - ``logic_array``
     - tLAD is the whole of a macrocell's AND-OR-XOR structure: a product term that goes to the XOR instead of the OR has no parameter of its own.
     - Table 1-1. Internal Timing Parameters, page 3
   * - ``register_enable``
     - A clock enable made by a product term arrives after tEN from the switch matrix, and has to meet the register's setup and hold times as the data does.
     - Table 1-1. Internal Timing Parameters, page 4
   * - ``array_clock``
     - A clock made by a product term arrives after tIC.
     - Table 1-1. Internal Timing Parameters, page 4
   * - ``global_control``
     - tGLOB is from a dedicated input pin to any global control (clock, clear, output enable) of a macrocell or an I/O control block. A global network that is driven by something else has no parameter in the note.
     - Table 1-1. Internal Timing Parameters, page 4
   * - ``registers``
     - The register delays are those of the macrocell's register as a flip-flop or as a latch: the note has no parameter for a latch alone.
     - 4. Timing Calculation, page 7: "Timing characteristics associated with macrocell registers (flip-flops or latches), including setup time, hold time, and clock-to-output delay."
   * - ``external_numbers``
     - The external numbers of a datasheet are characterised and tested at the pins; the internal ones cannot be measured at the pins. A sum of internal numbers that is not the printed external number is therefore no contradiction of two measurements.
     - 2. External Timing Parameters, page 5: "The data sheet values for external timing parameters represent worst-case conditions determined through timing characterization and verified by testing."

.. list-table:: What the note says each parameter is (in this file's words)
   :header-rows: 1
   :widths: 10 70 20

   * - Parameter
     - The note
     - Where
   * - ``tIN``
     - From an input pin to the switch matrix or to the global control array.
     - Table 1-1, page 3
   * - ``tIO``
     - From an I/O pin that is used as an input to the switch matrix.
     - Table 1-1, page 3
   * - ``tFIN``
     - From an I/O pin to the macrocell's register, where the fast input register is used.
     - Table 1-1, page 3
   * - ``tSEXP``
     - Through the AND-NOT of the foldback product-term array, back into the logic array.
     - Table 1-1, page 3
   * - ``tPEXP``
     - What cascaded product terms add: once for every group of up to five cascaded terms added to one function.
     - Table 1-1, page 3
   * - ``tLAD``
     - Through a macrocell's AND-OR-XOR structure.
     - Table 1-1, page 3
   * - ``tLAC``
     - The AND array's delay for register control functions: preset, clear, output enable.
     - Table 1-1, page 3
   * - ``tIOE``
     - From an internally generated signal on the switch matrix to the enable of the tri-state buffer.
     - Table 1-1, page 3
   * - ``tOD1``
     - Output buffer and pad, slow slew rate off, VCCIO = VCCINT.
     - Table 1-1, page 3
   * - ``tOD2``
     - Output buffer and pad, slow slew rate off, VCCIO at the low voltage.
     - Table 1-1, page 3
   * - ``tOD3``
     - Output buffer and pad, slow slew rate on.
     - Table 1-1, page 3
   * - ``tZX1``
     - From the tri-state buffer's enable to the signal at the pin, slow slew rate off, VCCIO = VCCINT.
     - Table 1-1, page 3
   * - ``tZX2``
     - The same, slow slew rate off, VCCIO at the low voltage.
     - Table 1-1, page 3
   * - ``tZX3``
     - The same, slow slew rate on.
     - Table 1-1, page 3
   * - ``tXZ``
     - From the output buffer's enable being taken away to the pin at high impedance.
     - Table 1-1, page 3
   * - ``tSU_reg``
     - How long data and enable have to be stable before the rising edge of the register's clock.
     - Table 1-1, page 3
   * - ``tH_reg``
     - How long data and enable have to be stable after the rising edge of the register's clock.
     - Table 1-1, page 4
   * - ``tFSU_reg``
     - The same setup time where the fast input register is used.
     - Table 1-1, page 4
   * - ``tFH_reg``
     - The same hold time where the fast input register is used.
     - Table 1-1, page 4
   * - ``tRD``
     - From the rising edge of the register's clock to the data at the register's output.
     - Table 1-1, page 4
   * - ``tCOMB``
     - From where a combinatorial signal bypasses the register to the macrocell's output.
     - Table 1-1, page 4
   * - ``tIC``
     - Through a macrocell's clock product term to the register's clock input.
     - Table 1-1, page 4
   * - ``tEN``
     - The AND array's delay from the switch matrix to the register's enable input.
     - Table 1-1, page 4
   * - ``tGLOB``
     - From a dedicated input pin to any global control function in a macrocell or an I/O control block.
     - Table 1-1, page 4
   * - ``tPRE``
     - From the asynchronous preset to the register's output high.
     - Table 1-1, page 4
   * - ``tCLR``
     - From the asynchronous clear to the register's output low.
     - Table 1-1, page 4
   * - ``tUIM``
     - Through the switch matrix (the Universal Interconnect Matrix).
     - Table 1-1, page 4
   * - ``tRPA``
     - What a macrocell in reduced-power mode adds: to tLAD, to the register control delays (tLAC, tIC, tACL, tACH and tEN) and to tSEXP.
     - Table 1-1, page 4
   * - ``tPD1``
     - A dedicated input pin, through a macrocell's combinatorial logic, to an output pin.
     - Table 2-1, page 5
   * - ``tPD2``
     - An I/O pin used as an input, through a macrocell's combinatorial logic, to where it is feedback to another macrocell.
     - Table 2-1, page 5
   * - ``tSU``
     - How long input data has to be stable before the global clock at the clock pin.
     - Table 2-1, page 5
   * - ``tH``
     - How long input data has to be stable after the global clock at the clock pin.
     - Table 2-1, page 5
   * - ``tFSU``
     - The same setup time on the fast input path.
     - Table 2-1, page 5
   * - ``tFH``
     - The same hold time on the fast input path.
     - Table 2-1, page 5
   * - ``tCOP``
     - From the global clock at the clock pin to a valid output.
     - Table 2-1, page 5
   * - ``tASU``
     - How long data has to be stable at an input pin before an array clock.
     - Table 2-1, page 5
   * - ``tAH``
     - How long data has to be stable at an input pin after an array clock.
     - Table 2-1, page 5
   * - ``tACOP``
     - From an array clock at an input pin to a valid output.
     - Table 2-1, page 5
   * - ``tCNT``
     - The shortest clock period of a counter on a global clock.
     - Table 2-1, page 5
   * - ``tACNT``
     - The shortest clock period of a counter on an array clock.
     - Table 2-1, page 5

.. _timing-steps:

The steps of a path
===================

The named paths are whole sums. A tool that follows a signal through a design sums a path of its own, and for that it has to know which parameter each step takes. ``model.steps`` says it, one delay a step, each with where it is from; and it says of four steps that the model has no parameter for them, so that "not covered" is this file's statement and not a tool's guess. Every named path is the sum of its steps (``paths[].steps``), which ``util/test_timing.py`` checks for every document, grade, slew rate and I/O supply; ``util.timing.step_delay`` gives one step's number.

.. list-table:: The steps of a path
   :header-rows: 1
   :widths: 14 14 30 42

   * - Step
     - Parameter
     - What it is
     - Where it is from
   * - ``pad_dedicated``
     - ``tIN``
     - A dedicated input pin, through its pad and buffer, to the switch matrix or to the global control array.
     - The note: Table 1-1, page 3; Figure 4-1, page 7.
   * - ``pad_io``
     - ``tIO``
     - An I/O pin that is used as an input, through its pad and buffer, to the switch matrix.
     - The note: Table 1-1, page 3.
   * - ``interconnect``
     - ``tUIM``
     - Through the switch matrix, from a pad or a feedback to a logic block.
     - The note: Table 1-1, page 4; Figure 4-1, page 7; Figure 4-3, page 7.
   * - ``term_sum``
     - ``tLAD``
     - A product term into the macrocell's function: through the AND array, the OR and the XOR.
     - The note: Table 1-1, page 3; Figure 4-1, page 7.
   * - ``foldback``
     - ``tSEXP``
     - One level of foldback: a product term through the foldback array, back into the logic array.
     - The note: Table 1-1, page 3. **In part this file's.** The parameter and what it is are the note's. That it is taken once for every level of foldback before the product term that reads it is this file's, from the figure's arrows (the foldback block goes to the logic array, to the register control and to itself); the note has no equation with it.
   * - ``cascade``
     - ``tPEXP``, counted (rule ``cascade``)
     - The cascade into a function: product terms of other macrocells added to the function.
     - The note: Table 1-1, page 3.
   * - ``term_clock``
     - ``tIC``
     - A product term as the register's clock.
     - The note: Table 1-1, page 4; Figure 4-4, page 8.
   * - ``term_enable``
     - ``tEN``
     - A product term as the register's clock enable.
     - The note: Table 1-1, page 4.
   * - ``term_control``
     - ``tLAC``
     - A product term as the register's asynchronous reset or preset.
     - The note: Table 1-1, page 3.
   * - ``term_output_enable``
     - ``tIOE``
     - A product term as the output enable of the macrocell's pin.
     - The note: Table 1-1, page 3. **In part this file's.** That an output enable made by a product term takes tIOE is this file's reading of the figure, where the internal output enable delay is the block between the switch matrix and the output buffer, and of the note's definition of tIOE (from a signal on the switch matrix to the buffer's enable). The note's definition of tLAC names the output enable too, with preset and clear; the note has no equation with either, and does not say whether tLAC is to be added.
   * - ``global``
     - ``tGLOB``
     - A global network (clock, clear, output enable) from a dedicated input pin's buffer to the macrocell or the I/O control block.
     - The note: Table 1-1, page 4; Figure 4-2, page 7; Figure 4-5, page 8.
   * - ``register_output``
     - ``tRD``
     - The register, from its clock's edge to its output.
     - The note: Table 1-1, page 4; Figure 4-3, page 7; Figure 4-5, page 8.
   * - ``register_setup``
     - ``tSU_reg``
     - The register's setup time: data and enable before its clock's edge.
     - The note: Table 1-1, page 3; Figure 4-2, page 7.
   * - ``register_hold``
     - ``tH_reg``
     - The register's hold time: data and enable after its clock's edge.
     - The note: Table 1-1, page 4; 5. Examples, Example 2, page 11.
   * - ``register_clear``
     - ``tCLR``
     - The register, from its asynchronous clear to its output low.
     - The note: Table 1-1, page 4; 5. Examples, Example 2, page 11.
   * - ``register_preset``
     - ``tPRE``
     - The register, from its asynchronous preset to its output high.
     - The note: Table 1-1, page 4.
   * - ``bypass``
     - ``tCOMB``
     - The combinatorial signal past the register to the macrocell's output.
     - The note: Table 1-1, page 4; Figure 4-1, page 7.
   * - ``fast_input``
     - ``tFIN``
     - The fast input: from an I/O pin's buffer to the macrocell's register.
     - The note: Table 1-1, page 3.
   * - ``fast_setup``
     - ``tFSU_reg``
     - The register's setup time where it is loaded by the fast input.
     - The note: Table 1-1, page 4.
   * - ``fast_hold``
     - ``tFH_reg``
     - The register's hold time where it is loaded by the fast input.
     - The note: Table 1-1, page 4.
   * - ``output_buffer``
     - ``tOD1``, ``tOD2``, ``tOD3`` (rule ``output_delay``)
     - The output buffer and the pad, from the macrocell's output to the pin.
     - The note: Table 1-1, page 3; Figure 4-1, page 7; Figure 4-5, page 8.
   * - ``output_enable``
     - ``tZX1``, ``tZX2``, ``tZX3`` (rule ``output_enable_delay``)
     - The output buffer, from its enable to the signal at the pin.
     - The note: Table 1-1, page 3.
   * - ``output_disable``
     - ``tXZ``
     - The output buffer, from its enable being taken away to the pin at high impedance.
     - The note: Table 1-1, page 3.
   * - ``feedback``
     - nothing
     - A macrocell's feedback (of its register or of its combinatorial signal) to the switch matrix.
     - The note: Figure 4-3, page 7. **In part this file's.** Adds nothing. For the register's feedback that is the note's: its tCNT has tUIM next to tRD, with nothing between. For the combinatorial feedback it is this file's: the same is taken after tCOMB (the note defines tPD2 as ending where the signal is feedback to another macrocell, and gives no equation).
   * - ``register_in_logic``
     - **none**
     - The register's output as an input of its own macrocell's logic, without the switch matrix (a T flip-flop made with the XOR, a state held in the macrocell).
     - Not covered. The note's only way from a register back to a register is tCNT, through the switch matrix and the logic array. The way inside the macrocell has no parameter and no equation. Nearest: ``tRD``, ``tLAD``.
   * - ``term_data``
     - **none**
     - A product term as the register's data, past the OR and the XOR.
     - Not covered. tFIN is the pin's way to the register (from the I/O pin, when fast input registers are enabled), not a product term's; tLAD is the way through the OR and the XOR. Taking tLAD for it is a safe reading and not the note's. Nearest: ``tFIN``, ``tLAD``.
   * - ``latch_open``
     - **none**
     - A latch, from its data to its output while it is open.
     - Not covered. The note counts latches with the registers (setup time, hold time, clock-to-output delay) and has no delay from the data of an open latch to its output. Nearest: ``tRD``, ``tCOMB``.
   * - ``global_other``
     - **none**
     - A global network that is driven by something else than a dedicated input pin: an I/O pad (the third global clock's pin is one) or a macrocell's feedback.
     - Not covered. tGLOB is from a dedicated input pin, and tIN from an input pin to the switch matrix or the global control array; a global network on an I/O pad or on a feedback is neither. tIOE is from a signal on the switch matrix to an output buffer's enable; whether it is also the delay of a global output enable network that a feedback drives is not said. Nearest: ``tGLOB``, ``tIN``, ``tIO``, ``tIOE``.

Reading the table:

* Every internal parameter of the tables is the parameter of exactly the steps above, or one that a step's rule chooses. Nothing is left over, and no step has a parameter that the tables lack.
* A step's parameter grows by ``tRPA`` in a macrocell with :fuse:`low_power` on if the parameter is in ``reduced_power.added_to``: ``term_sum``, ``term_control``, ``term_clock``, ``term_enable`` and ``foldback``.
* ``feedback`` is a step so that a tool does not look for a delay there: there is none.
* The four that are not covered are the ones in :ref:`what the note settles <timing-parts>`. ``step_delay`` raises ``NoParameter`` for them; what a tool does then (refuse the path, or take the nearest parameter and say so) is the tool's decision.

**The output buffer's choice** (rules ``output_delay`` and ``output_enable_delay``). The note words it by the slew rate and by whether "VCCIO = VCCINT" or "VCCIO operates at low voltage". As data (``selection``): with the fast slew rate ``tOD1`` and ``tZX1`` where the I/O supply is the internal logic's (``core``), ``tOD2`` and ``tZX2`` where it is lower (``low``); with the slow slew rate ``tOD3`` and ``tZX3`` on either. Which voltage is which is a matter of the part, and the tables do not always print what the rule's words give:

.. list-table:: The I/O supplies of each document, and the rows for an output with the fast slew rate
   :header-rows: 1

   * - Document
     - I/O supply
     - Which is
     - Output delay by the rule
     - Printed for that voltage
     - Enable delay by the rule
     - Printed for that voltage
   * - ATF1502AS/ATF1502ASL (0995L)
     - 5.0V
     - the internal logic's
     - ``tOD1``
     - ``tOD1``
     - ``tZX1``
     - ``tZX1``
   * - ATF1504AS/ATF1504ASL (0950P)
     - 5.0V
     - the internal logic's
     - ``tOD1``
     - ``tOD1``
     - ``tZX1``
     - ``tZX1``
   * - ATF1504AS/ATF1504ASL (0950P)
     - 3.3V
     - the low voltage
     - ``tOD2``
     - ``tOD2``
     - ``tZX2``
     - ``tZX2``
   * - ATF1508AS/ATF1508ASL (0784P)
     - 5.0V
     - the internal logic's
     - ``tOD1``
     - ``tOD1``
     - ``tZX1``
     - ``tZX1``
   * - ATF1508AS/ATF1508ASL (0784P)
     - 3.3V
     - the low voltage
     - ``tOD2``
     - ``tOD2``
     - ``tZX2``
     - ``tZX2``
   * - ATF1502ASV (1615J)
     - 3.3V
     - the internal logic's
     - ``tOD1``
     - ``tOD1``
     - ``tZX1``
     - ``tZX2``
   * - ATF1504ASV/ATF1504ASVL (1409J)
     - 3.3V
     - the internal logic's
     - ``tOD1``
     - ``tOD2``
     - ``tZX1``
     - ``tZX2``
   * - ATF1508ASV/ATF1508ASVL (1408H)
     - 3.3V
     - the internal logic's
     - ``tOD1``
     - ``tOD2``
     - ``tZX1``
     - ``tZX2``
   * - ATF1502AS/ATF1502ASL (DS20006619A)
     - 5.0V
     - the internal logic's
     - ``tOD1``
     - ``tOD1``
     - ``tZX1``
     - ``tZX1``
   * - ATF1504AS/ATF1504ASL (DS20006580A)
     - 5.0V
     - the internal logic's
     - ``tOD1``
     - ``tOD1``
     - ``tZX1``
     - no row
   * - ATF1504AS/ATF1504ASL (DS20006580A)
     - 3.3V
     - the low voltage
     - ``tOD2``
     - ``tOD2``
     - ``tZX2``
     - ``tZX1``, ``tZX2``
   * - ATF1508AS/ATF1508ASL (DS20006682A)
     - 5.0V
     - the internal logic's
     - ``tOD1``
     - ``tOD1``
     - ``tZX1``
     - no row
   * - ATF1508AS/ATF1508ASL (DS20006682A)
     - 3.3V
     - the low voltage
     - ``tOD2``
     - ``tOD2``
     - ``tZX2``
     - ``tZX1``, ``tZX2``

* **The 5 V parts** with two I/O supplies (ATF1504AS(L), ATF1508AS(L)): 5.0 V is the internal logic's and 3.3 V the low voltage, and the earlier documents print exactly that. The later ones print ``tZX1`` for 3.3 V, as ``tZX2``, and no row for the enable delay at 5.0 V; the rule gives ``tZX1`` there, as the earlier documents print it.
* **The ATF1502AS(L)** has one supply in its operating conditions and no ``tOD2`` and ``tOD3`` (``absent``): its output delay is ``tOD1`` with the fast slew rate and nothing with the slow one. Its table still has ``tZX2`` and ``tZX3``.
* **The 3.3 V parts** have one supply, 3.3 V, which is the internal logic's: by the rule's words, ``tOD1`` and ``tZX1``. The ATF1502ASV's table prints ``tOD1`` for "VCC = 3.3V", as the rule has it. The ATF1504ASV(L)'s and the ATF1508ASV(L)'s print ``tOD1`` and ``tZX1`` for "VCCIO = 5V", a supply that these parts' operating conditions do not have, and ``tOD2`` and ``tZX2`` for 3.3 V: the conditions are those of the 5 V parts' tables. So the rule gives one row and the print another. For these two documents it does not matter to a number: ``tOD1`` is ``tOD2`` and ``tZX1`` is ``tZX2`` at both grades (3 and 4 ns; 7 and 9 ns). ``by_rule`` and ``by_print`` in the file have both, and the test holds the equality.

**The cascade's count** (rule ``cascade``). The note: "For every group of up to five cascaded logic terms added to a single function, one additional tPEXP delay is added to the timing path." As a formula that is ``ceil(terms / 5)`` times ``tPEXP``, ``terms`` being the product terms that the function takes through the cascade (``count.formula``). One reading had to be taken and is marked (``count.reading``): a macrocell has five product terms and hands on what it has, so on the chip a group is what one macrocell lends, and the count is the number of macrocells that lend (``lenders``). That is the note's count when every lender lends five, and more when one lends fewer; it is never less, and it is the one to take for a guaranteed number. It was not checked against the manufacturer.

**The dedicated input pins** of ``tIN`` and ``tGLOB`` (``model.dedicated_inputs``). Every datasheet counts them: in the words of 0784P (page 4), the part has "four dedicated input pins", and "Each dedicated pin can also serve as a global control signal, register clock, register reset or output enable." (The other eight say the same with small differences, the later documents on their first page.) The later documents' tables of dedicated pinouts (Table 2-1) name four pins ``INPUT``, and the third global clock's pin ``I/O``. In the chip database they are the four pads that are no macrocell's, which is how the file names them; that these are the same four pins was checked on the pin numbers of one package of each device.

.. list-table:: The dedicated input pins
   :header-rows: 1

   * - Device
     - Pad in the database
     - The documents' name
     - Special functions in the database
     - Global networks that can take it
     - Pin, by the document and the database
   * - ATF1502AS
     - ``C1``
     - INPUT/GCLK1
     - CLK1
     - GCLK1, GCLK2, GCLK3
     - 43 (PLCC44)
   * - ATF1502AS
     - ``C2``
     - INPUT/OE2/GCLK2
     - CLK2, OE2
     - GCLK1, GCLK2, GCLK3, GOE2
     - 2 (PLCC44)
   * - ATF1502AS
     - ``E1``
     - INPUT/OE1
     - OE1
     - GOE5
     - 44 (PLCC44)
   * - ATF1502AS
     - ``R``
     - INPUT/GCLR
     - CLR
     - GCLR
     - 1 (PLCC44)
   * - ATF1504AS
     - ``C1``
     - INPUT/GCLK1
     - CLK1
     - GCLK1, GCLK2, GCLK3
     - 83 (PLCC84)
   * - ATF1504AS
     - ``C2``
     - INPUT/OE2/GCLK2
     - CLK2, OE2
     - GCLK1, GCLK2, GCLK3, GOE2
     - 2 (PLCC84)
   * - ATF1504AS
     - ``E1``
     - INPUT/OE1
     - OE1
     - GOE1
     - 84 (PLCC84)
   * - ATF1504AS
     - ``R``
     - INPUT/GCLR
     - CLR
     - GCLR
     - 1 (PLCC84)
   * - ATF1508AS
     - ``C1``
     - INPUT/GCLK1
     - CLK1
     - GCLK1, GCLK2, GCLK3
     - 83 (PLCC84)
   * - ATF1508AS
     - ``C2``
     - INPUT/OE2/GCLK2
     - CLK2, OE2
     - GCLK1, GCLK2, GCLK3, GOE4
     - 2 (PLCC84)
   * - ATF1508AS
     - ``E1``
     - INPUT/OE1
     - OE1
     - GOE1
     - 84 (PLCC84)
   * - ATF1508AS
     - ``R``
     - INPUT/GCLR
     - CLR
     - GCLR
     - 1 (PLCC84)

A global network on any other source is not "from a dedicated input pin": the third global clock (its pin is an I/O pin with a macrocell), and every output enable network on an I/O pad or on a macrocell's feedback. Those are the step ``global_other``, which has no parameter.

**What tRPA does to a pulse width** (``reduced_power.pulse_widths``): open. The note lists ``tACL`` and ``tACH`` among the "register control delays" that the adder goes on; in the tables they are the minimum low time and high time of an array clock, no delays on a path, and no equation has them. Read as written, a clock made by a product term of a macrocell in reduced-power mode needs pulses longer by ``tRPA``. Whether that is meant is not said: the two may stand in the list for the array clock's path, whose delay ``tIC`` is in the list itself. The file marks it ``open`` and has the safe reading for a tool that needs a guaranteed width: ``tACL + tRPA`` and ``tACH + tRPA``.

The model against the table
===========================

The note says what to expect of this comparison: the external numbers of a datasheet "represent worst-case conditions determined through timing characterization and verified by testing", and the internal ones "cannot be measured directly through the external I/O pins". An external number is measured; an internal one is not; so a sum of internal numbers that is not the printed external number is no contradiction of two measurements. The equations still claim that the sums are the external delays, and for the fast grades of the 5 V parts they are:

* **-7, -10 and -15 of the ATF1508AS(L) (2005), -7 of the ATF1502AS(L) and the ATF1504AS(L)**: every sum is the printed number exactly (the frequencies to the digit printed), with two exceptions. ``tPD2`` is 1.5, 0.5 and 1 ns more in the table than the sum at -7, -10 and -15: whatever "Non-registered Feedback" is measured to, it is not what the sum takes it for. And the ATF1508AS(L)'s ``tASU`` at -10 is 1 ns more than its sum. That is fourteen of fifteen at -7 and -15 and thirteen at -10.
* **-10 of the ATF1502AS(L) and the ATF1504AS(L)**: nine of fifteen. Beside ``tPD2``, five differ (``tSU``, ``tCNT`` and ``tACNT`` are 1 ns less than the sum, and the two frequencies follow), and all five have the register's setup time in them, which is 3 ns in these two tables and 2 ns in the ATF1508AS(L)'s of 2005; with 2 ns they would agree.
* **-10 of the ATF1508AS(L) (2022)**: six of fifteen, where the document of 2005 has thirteen. The register's setup time is 3 ns here too, with the same five that follow from it, and the output buffer is 1 ns slower, which takes ``tPD1``, ``tCOP`` and ``tACOP`` with it; ``tASU`` now agrees. At -7 the two documents are the same, and at -25 they agree in the same two.
* **-20 and -25**, the grades of the L parts: two to four of fifteen agree. The printed delays are mostly larger than the sums, by up to 5 ns (``tPD1`` and ``tACOP`` at -25: 25 ns printed, 20 ns summed), ``tPD2`` by up to 11 ns; a few setup and hold times are 1 or 2 ns smaller. The external numbers of these grades are not the sums of the internal ones. The ATF1508AS(L)'s ``fMAX`` is 41.7 MHz at -20 and 33.3 MHz at -25 in 2005 (60 MHz at -25 in 2022), where its clock's high and low times give 83.3 and 71.4.
* **The 3.3 V parts**: the ATF1502ASV agrees in eleven of fifteen at -15 and seven at -20. The ATF1504ASV(L) and the ATF1508ASV(L), whose tables are the same in every number, agree in nine of fifteen at both grades; their ``tCNT`` is 2 ns less than the sum.

.. list-table:: How many of the comparisons agree
   :header-rows: 1

   * - Documents
     - Comparisons
     - Agree
     - Of them, the note's five equations (``tPD1``, ``tSU``, ``tCOP``, ``tASU``, ``tCNT``)
     - The note's ``tH`` with this file's floor, and ``fCNT``
     - This file's eight paths
   * - The six Atmel documents (2005 to 2014)
     - 255
     - 151
     - 52 of 85
     - 23 of 34
     - 76 of 136
   * - The three Microchip documents (2021, 2022)
     - 135
     - 72
     - 22 of 45
     - 12 of 18
     - 38 of 72
   * - All nine
     - 390
     - 223
     - 74 of 130
     - 35 of 52
     - 114 of 208

Before the note and the later documents, the count was 151 of 255. With the note it is still 151 of 255 for those six documents, because the note's equations are the sums that were there; with the three later documents it is 223 of 390. The note's own equations do no better than this file's readings: 74 of 130 against 114 of 208. The ATF1502AS(L)'s and the ATF1504AS(L)'s later documents agree exactly where the earlier ones do (25 of 45 each); the ATF1508AS(L)'s agrees in 22 of 45, where its earlier document has 29 at the same three grades.

Nothing in the file was changed to make more agree. A tool that computes a path from the internal numbers gets, for the slow grades, less than the datasheet promises at the pins; one that needs a guaranteed number should take the external parameter where there is one.

.. list-table:: Printed number less the model's sum, the ATF1502AS(L) and the ATF1504AS(L): both documents of each give the same (``=``: equal; ns, MHz for the frequencies)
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

.. list-table:: Printed number less the model's sum, the ATF1508AS(L), the document of 2005 (0784P) and that of 2022 (DS20006682A) (``=``: equal; ns, MHz for the frequencies)
   :header-rows: 1

   * - Path
     - 2005\ -7
     - 2005\ -10
     - 2005\ -15
     - 2005\ -20
     - 2005\ -25
     - 2022\ -7
     - 2022\ -10
     - 2022\ -25
   * - ``tPD1``
     - =
     - =
     - =
     - +2
     - +5
     - =
     - -1
     - +5
   * - ``tPD2``
     - +1.5
     - +0.5
     - +1
     - +3
     - +6
     - +1.5
     - +0.5
     - +6
   * - ``tSU``
     - =
     - =
     - =
     - +3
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
     - =
     - =
   * - ``tFSU``
     - =
     - =
     - =
     - =
     - -1
     - =
     - =
     - -1
   * - ``tFH``
     - =
     - =
     - =
     - +0.5
     - +0.5
     - =
     - =
     - +0.5
   * - ``tCOP``
     - =
     - =
     - =
     - =
     - +2
     - =
     - -1
     - +2
   * - ``tASU``
     - =
     - +1
     - =
     - -1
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
     - =
     - =
   * - ``tACOP``
     - =
     - =
     - =
     - +2
     - +5
     - =
     - -1
     - +5
   * - ``tCNT``
     - =
     - =
     - =
     - +1
     - +4
     - =
     - -1
     - +4
   * - ``fCNT``
     - =
     - =
     - =
     - +3.5
     - -5.6
     - =
     - +9.1
     - -5.6
   * - ``tACNT``
     - =
     - =
     - =
     - +1
     - +4
     - =
     - -1
     - +4
   * - ``fACNT``
     - =
     - =
     - =
     - +3.5
     - -5.6
     - =
     - +9.1
     - -5.6
   * - ``fMAX``
     - =
     - =
     - =
     - -41.6
     - -38.1
     - =
     - =
     - -11.4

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

.. _timing-parts:

What the note settles for the parts of a macrocell, and what it does not
========================================================================

A reader of the table who walks through a macrocell finds parts of it for which the datasheets name no delay. With the note's definitions:

.. list-table::
   :header-rows: 1
   :widths: 22 14 64

   * - The part
     - Settled?
     - What the note has
   * - A clock enable made by a product term (:fuse:`pt4_func` at ``ce``)
     - **Yes: a parameter and a rule**
     - ``tEN`` is "the AND-array delay from the UIM to the register enable input", and the register's setup and hold times are for "data and enable signals". The note writes no equation with ``tEN``; ``enable_setup`` in the file is made like the note's ``tSU`` with ``tEN`` in the place of ``tLAD``, and is marked as this file's.
   * - A product term that goes to the XOR and not to the OR (:fuse:`pt2_mux` at ``xor``)
     - **Yes: a rule**
     - ``tLAD`` is the delay "through a macrocell's AND-OR-XOR structure": the XOR is inside it, and a term on its way to the XOR has no parameter of its own. One ``tLAD``, whichever way the term goes.
   * - The register's output inside the XOR (:fuse:`xor_b_mux` at ``ff_qn``: a T flip-flop)
     - No
     - The note's only path from a register back to a register is ``tCNT``, out through the switch matrix and the logic array. The way from the register's output into the XOR of its own macrocell does not pass the switch matrix, and nothing is said of it. That it is no slower than ``tCNT`` is a guess; the counter of ``tests/bscan/pico_clock``, made of such flip-flops, counts at 62.5 MHz on a -10 part, which ``tCNT`` (10 ns) allows.
   * - The register's data from product term 2 (:fuse:`d_mux` at ``fast`` with :fuse:`dfast_mux` at ``pt2``)
     - No
     - ``tFIN`` is "from the I/O pin to the macrocell register when fast input registers are enabled": the pin's way, not the term's. A term that goes to the register past the OR and the XOR still passes the AND array; taking ``tLAD`` for it is a safe reading and not the note's.
   * - The feedback: which signal a macrocell gives the switch matrix (:fuse:`fb_mux`), and the pin's way back in
     - No
     - ``tCOMB`` ends "at the macrocell output" and ``tRD`` at "the register output"; ``tPD2`` is defined as ending where the signal "appear[s] as feedback to another macrocell", and has no equation. Nothing tells a buried feedback from one that comes back through the pin; the sum for the pin's way in this file (the output buffer, then ``tIO``) is a reading of the figure, and the :ref:`rings <timing-rings>` do not bear it out.
   * - A latch (:fuse:`storage` at ``latch``)
     - In part
     - The note counts latches with the registers: the register delays are the "timing characteristics associated with macrocell registers (flip-flops or latches), including setup time, hold time, and clock-to-output delay". So ``tSU``, ``tH`` and ``tRD`` are a latch's too. The delay from a latch's data to its output while it is open has no parameter.
   * - A global network that is not driven from a dedicated pin (a ``GCLK`` or ``GOE`` network on a pad or a feedback)
     - No
     - ``tGLOB`` is "from a dedicated input pin to any global control function within a macrocell or I/O control block", and ``tIN`` is from an input pin to "the Universal Interconnect Matrix (UIM) or the global control array". A network whose mux is on an I/O pad or a macrocell's feedback is neither. ``tIOE`` is "from an internally generated signal on the UIM to the output enable of the tri-state buffer", which is an output enable made by a product term; whether it is also the delay of a ``GOE`` network that a feedback drives is not said.

The four that are not settled are in the file as steps without a parameter (:ref:`above <timing-steps>`). Also settled: the cascade costs one ``tPEXP`` for every group of up to five cascaded terms (how that is counted: :ref:`above <timing-steps>`); and which of the three output delays and of the three output enable delays a path takes is a matter of the slew rate and of whether the I/O supply is the core's or "the low voltage" (:fuse:`slew_rate`; the tables have 5.0 V and 3.3 V).

.. _timing-figures:

The figures: a delay against supply voltage and temperature
===========================================================

An earlier state of this page said that the datasheets have no curve and no factor for temperature and supply. That was wrong for the ATF1508AS(L)'s document of 2005, and the three documents of 2021 and 2022 have the same figures:

.. list-table::
   :header-rows: 1

   * - Document
     - Figures of device characteristics
     - Of a delay
   * - ATF1508AS(L), 0784P (2005)
     - Seventeen, without numbers, on pages 16 to 18: supply current against supply voltage (standard, low-power, power-down) and against frequency (standard, low-power); output source current against supply voltage and against output voltage; output sink current against supply voltage and against output voltage; input clamp current and input current against input voltage; and six of a delay.
     - Normalized ``tPD``, ``tCO`` and ``tSU``, each against supply voltage (at 25 °C) and against temperature (at 5.0 V): pages 17 and 18.
   * - ATF1502AS(L), DS20006619A (2021)
     - The same seventeen as Figures 3-1 to 3-17, pages 18 to 20.
     - Figures 3-12 to 3-17.
   * - ATF1504AS(L), DS20006580A (2021)
     - The same seventeen as Figures 2-1 to 2-17, pages 18 to 20.
     - Figures 2-12 to 2-17.
   * - ATF1508AS(L), DS20006682A (2022)
     - The same seventeen as Figures 3-1 to 3-17, pages 22 to 24.
     - Figures 3-12 to 3-17.
   * - ATF1502AS(L) 0995L and ATF1504AS(L) 0950P (2014)
     - None.
     - None.
   * - ATF1502ASV 1615J, ATF1504ASV(L) 1409J, ATF1508ASV(L) 1408H
     - Supply current, output source and sink current, input and input clamp current (pages 19 and 20, 20 and 21, 20 and 21).
     - None.

Only the six of a delay are in the file with their values (``figures.normalized_delay`` of a document); of the others the file has the pages and what they plot (``figures.other``), no numbers: a timing calculation does not use them.

.. list-table:: The normalised delays, as read from the figures of DS20006682A (the other three documents' figures read the same to 0.001)
   :header-rows: 1
   :widths: 6 14 40 40

   * - Delay
     - Against
     - Value at each tick (1.000 is the delay at 5.0 V and 25 °C)
     - The figure in each document
   * - ``tCO``
     - supply voltage, at 25 °C
     - 4.5 V: 1.116; 4.75 V: 1.053; 5 V: 1.000; 5.25 V: 0.961; 5.5 V: 0.933
     - 0784P: no number, page 17; DS20006619A: Figure 3-14, page 20; DS20006580A: Figure 2-15, page 20; DS20006682A: Figure 3-15, page 24
   * - ``tPD``
     - supply voltage, at 25 °C
     - 4.5 V: 1.145; 4.75 V: 1.053; 5 V: 1.000; 5.25 V: 0.960; 5.5 V: 0.940
     - 0784P: no number, page 17; DS20006619A: Figure 3-12, page 19; DS20006580A: Figure 2-13, page 20; DS20006682A: Figure 3-13, page 24
   * - ``tSU``
     - supply voltage, at 25 °C
     - 4.5 V: 1.100; 4.75 V: 1.043; 5 V: 1.000; 5.25 V: 0.960; 5.5 V: 0.929
     - 0784P: no number, page 17; DS20006619A: Figure 3-16, page 20; DS20006580A: Figure 2-17, page 20; DS20006682A: Figure 3-17, page 24
   * - ``tCO``
     - temperature, at 5.0 V
     - -40 °C: 0.899; 0 °C: 0.941; 25 °C: 1.000; 75 °C: 1.089
     - 0784P: no number, page 17; DS20006619A: Figure 3-15, page 20; DS20006580A: Figure 2-14, page 20; DS20006682A: Figure 3-14, page 24
   * - ``tPD``
     - temperature, at 5.0 V
     - -40 °C: 0.878; 0 °C: 0.912; 25 °C: 1.000; 75 °C: 1.105
     - 0784P: no number, page 17; DS20006619A: Figure 3-13, page 20; DS20006580A: Figure 2-12, page 19; DS20006682A: Figure 3-12, page 23
   * - ``tSU``
     - temperature, at 5.0 V
     - -40 °C: 0.886; 0 °C: 0.923; 25 °C: 1.000; 75 °C: 1.086
     - 0784P: no number, page 18; DS20006619A: Figure 3-17, page 20; DS20006580A: Figure 2-16, page 20; DS20006682A: Figure 3-16, page 24

What these are, and are not:

* Each curve has one point for each tick of its axis and a smooth line between. The temperature axis is not to scale: its ticks -40, 0, 25 and 75 °C stand at equal distances. So the file has the points and nothing between them, and a value between two ticks is the user's interpolation.
* The four documents give the same values, for parts of 32, 64 and 128 macrocells and seventeen years apart: one set of curves for the family, not a characterisation of each part.
* They are relative to the delay at 5.0 V and 25 °C, which no table gives: the tables' numbers are maxima over the operating range. The curves say how a delay moves with supply and temperature, typically; they do not turn a maximum into a typical delay or back. No document says how to use them, and that the two factors multiply is an assumption.
* ``tCO`` is the figures' name; the tables have ``tCOP``. The figures do not say which ``tPD`` or which ``tSU``.
* The 3.3 V parts have no such figures, and nothing for the I/O supply at 3.3 V.

.. _timing-rings:

Against a chip: six ring oscillators
====================================

One thing in the table has been held against a device: how long a stage of logic takes, by ring oscillators on the ATF1508AS-10 of the boundary-scan bench (2026-12-23; ``tests/bscan/pico_ring``, ``pico_ring_direct`` and ``pico_ring_single``, whose readings are in ``tests/bscan/results.txt``; :doc:`tools/bscan`).

.. admonition:: How far this goes

   It is one chip, at the temperature of a room, its core on the board's 5 V and its I/O on 3.3 V, and what was measured is how long its logic *does* take. The table's numbers are maxima that the manufacturer guarantees for every part over 0 to 70 °C and 5 V ± 5 % (the ATF1508AS(L)'s two documents: 0784P of 2005, "AC Characteristics", pages 19 and 20, and DS20006682A of 2022, Table 1-4, pages 11 to 13; the column of the ``-10`` grade in each; an output delay is into 35 pF). A measured delay that is shorter than the table's says that this chip keeps the table at this point, and nothing more. It is no number to compute with, it says nothing of another part, another temperature or another supply, and nothing in ``timing.json`` was changed for it.

A ring is an odd number of inverting stages of one kind in a loop, so its period is twice the number of stages times the delay of one stage. The stages, and what each is in the parameters of the :ref:`timing model <timing-model>`. The application note has no equation for a stage of a ring (its equations go from a pin to a pin or from a register to a register), so each sum is this file's, put together from the note's definitions: ``tUIM`` through the switch matrix, ``tLAD`` through the AND-OR-XOR of a macrocell, ``tCOMB`` past the register to the macrocell's output, one ``tPEXP`` for a group of cascaded terms, ``tSEXP`` through the foldback array back into the logic array, ``tIO`` from an I/O pin to the switch matrix, and for the output buffer what the note's rule chooses on this bench: the I/O supply is 3.3 V and the core's 5 V, which is the note's "VCCIO operates at low voltage", so ``tOD2`` with the slow slew rate off and ``tOD3`` with it on.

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

.. list-table:: Six rings on one ATF1508AS-10, each running alone (edges of its sixteenth in 100 ms; ns; the tables' columns are the sums of the maxima at ``-10`` in the document of 2005 and in that of 2022)
   :header-rows: 1

   * - Ring
     - Stages
     - One stage, in the model's parameters
     - Table of 2005, a stage
     - Table of 2022, a stage
     - Counted
     - Frequency
     - Period
     - A stage
     - Of the table of 2005
     - Of the table of 2022
   * - ``feedback``
     - 3
     - ``tUIM`` + ``tLAD`` + ``tCOMB``
     - 8
     - 8
     - 168037
     - 26.89 MHz
     - 37.19
     - 6.20
     - 77 %
     - 77 %
   * - ``feedback_five``
     - 5
     - ``tUIM`` + ``tLAD`` + ``tCOMB``
     - 8
     - 8
     - 102849
     - 16.46 MHz
     - 60.77
     - 6.08
     - 76 %
     - 76 %
   * - ``cascade``
     - 3
     - ``tUIM`` + ``tLAD`` + ``tPEXP`` + ``tCOMB``
     - 8.8
     - 8.8
     - 159294
     - 25.49 MHz
     - 39.24
     - 6.54
     - 74 %
     - 74 %
   * - ``foldback``
     - 3
     - ``tUIM`` + ``tSEXP`` + ``tLAD`` + ``tCOMB``
     - 13
     - 13
     - 119122
     - 19.06 MHz
     - 52.47
     - 8.74
     - 67 %
     - 67 %
   * - ``pin``
     - 3
     - ``tIO`` + ``tUIM`` + ``tLAD`` + ``tCOMB`` + ``tOD2``
     - 10.5
     - 11.5
     - 185395
     - 29.66 MHz
     - 33.71
     - 5.62
     - 54 %
     - 49 %
   * - ``pin_slow``
     - 3
     - ``tIO`` + ``tUIM`` + ``tLAD`` + ``tCOMB`` + ``tOD3``
     - 14
     - 14
     - 167096
     - 26.74 MHz
     - 37.40
     - 6.23
     - 45 %
     - 45 %

These are the counts of the session of 2026-12-23, which runs every case of the bench in one go. In their first runs, some twenty minutes before, the same six rings were 0.8 to 1.1 % faster; no temperature was measured.

Read off the table, and no further than the admonition above allows:

* Every stage is shorter than the table's sum for it: 45 % to 77 % of it, by either document. The two documents differ for one ring only: ``tOD2`` at -10 is 2.0 ns in 2005 and 3.0 ns in 2022, so the sum for the stage through a pin with the fast slew rate is 10.5 or 11.5 ns, and the chip's stage 54 % or 49 % of it. The two that have an output buffer in them are the furthest below, on pins without the table's load.
* The ring of five stages and the ring of three give nearly the same stage (6.08 and 6.20 ns): the count is of the ring, and the stage is what divides it.
* What a path adds, measured as the difference between two rings (which are in different logic blocks, so some of each difference may be the place and not the path): the cascade 0.34 ns over the plain feedback (``tPEXP`` is 0.8 in both tables; the note's rule makes it one ``tPEXP`` here, for one group of cascaded terms); the foldback 2.55 ns (``tSEXP`` is 5); ``slow`` over ``fast`` 0.62 ns (``tOD3`` less ``tOD2`` is 3.5 in 2005 and 2.5 in 2022).
* The ring through pins with ``fast`` is *shorter* a stage than the ring through feedbacks, by 0.58 ns, where the model has it 2.5 ns longer with the numbers of 2005 and 3.5 ns longer with those of 2022. The note does not change this: its definitions are the ones the sum was made of (the output buffer's delay, then the I/O pin's way to the switch matrix), it has no equation for a way out through a pin and back in, and the later document's larger ``tOD2`` moves the table further from the chip, not nearer. The measurement is sound (sixteen to one, as above); what makes a stage through an unloaded pad shorter than a stage through a feedback is not known. The two rings are in different logic blocks, and nothing here separates the block from the path.
* With the documents' own curves (:ref:`above <timing-figures>`), as far as they can be used here: the normalised ``tPD`` is 1.105 at 75 °C, the figures' last tick (the commercial range ends at 70 °C), and 1.053 at 4.75 V, the low end of the commercial supply. If the two multiply, and if the chip was at 25 °C and 5.0 V when it was read (neither was measured), a stage of 6.20 ns would be 7.21 ns there, which is 90 % of the table's 8 ns, and the stage through the foldback 10.17 of 13. That is the same statement as before with a smaller margin, and no more: the curves are typical ones for the family, not this chip's.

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
* **Most of the paths.** No datasheet prints which parameters add along which path. The application note prints it for seven paths (``tPD1``, ``tSU``, ``tH``, ``tCOP``, ``tASU``, ``tCNT`` and ``tGCLR``); the rest is this file's: see :ref:`above <timing-model>`.
* **A delay for some parts of a macrocell**: the register's output inside the XOR, data from product term 2, the choice of the feedback, a latch while it is open, a global network that no dedicated pin drives: :ref:`above <timing-parts>`. The clock enable has one since the note (``tEN``).
* **Temperature and supply, for five of the nine documents.** The tables' numbers hold for the operating conditions of the document as a whole. Four documents have curves of a normalised delay against supply voltage and temperature (:ref:`above <timing-figures>`: the ATF1508AS(L)'s of 2005 and the three of 2021 and 2022); the two of 2014 and the three for the 3.3 V parts have none. There is one sentence in the ordering information of the 2005 and 2006 documents on using a commercial part in the industrial range ("down-grade one speed grade" in the ATF1508AS(L)'s).
* **Loads other than the test load**, and the slow-slew adder ``tSSO`` that the power-down tables refer to.
* **What an option costs** beyond the rows of the table: :fuse:`slew_rate` is ``tOD3`` and ``tZX3`` against ``tOD1`` and ``tZX1`` (or ``tOD2`` and ``tZX2`` on a 3.3 V I/O supply), :fuse:`low_power` is ``tRPA``; nothing is printed for :fuse:`pt_power`, for the choice of the feedback, or for the fast input register beyond ``tFIN``.
* **The BE series.**

Not transcribed, though the documents have it: the DC characteristics, the pin capacitances, the PCI tables, the absolute maximum ratings, and the figures of currents.
