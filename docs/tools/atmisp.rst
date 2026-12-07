-m util.atmisp
##############

.. argparse::
   :ref: util.atmisp.arg_parser
   :prog: python3 -m util.atmisp

How it works
============

The vendor programming software writes SVF files only from its window: it has no command line for that. This tool runs it under wine and drives that window with a small Win32 program, ``util/atmisp_drive.c``, which it compiles with ``i686-w64-mingw32-gcc``. The driver opens a chain file of one device, as the software saves one, selects *Write SVF file*, sets the SVF options and presses *Run*; it records the software's message boxes and its log pane, and answers the boxes.

Nothing is shown on the screen. Each run takes a wine prefix of its own in ``work/atmisp/`` (made on first use: ``wineboot``, a copy of the two vendor files, the driver), set to wine's ``null`` display driver, which keeps windows and their messages but draws nothing; wine gets no ``DISPLAY`` or ``WAYLAND_DISPLAY`` either. A prefix serves one run at a time (a lock file), so several runs can go at once, from ``--jobs`` or from separate processes. Delete ``work/atmisp/`` to start afresh.

The driver finds the controls by the IDs that the running window has. ``--controls`` lists every window of the running software with its ID, class, caption and, for combo boxes, items, as a window inspector shows them; for ATMISP 7.3:

=========== ============== =================================================================
ID          Class          What it is
=========== ============== =================================================================
1007        Button         "Run"
1013        ListBox        the log pane
1019        Edit           below the label "SVF File Name", in the group "SVF Setting"
1020        Button         the check box "Write SVF file"
1022        ComboBox       below "SVF Version", with the items "Revision C" and "Revision D"
1023        Edit           below "TCK period (us)"
1024        Button         the check box "Use state reset"
=========== ============== =================================================================

The driver checks each of these, by class and caption, before it touches anything, and refuses a window that differs.

A file is reported as written when the software wrote a non-empty SVF file and showed no message box. Some inputs it rejects with a message box and still writes a file (e.g. a missing JED file gives a chain without the device); those are reported as not written, with the message.

Examples
========

To write the SVF file that the vendor software writes to program a JED file:

.. code-block:: console

   $ python3 -m util.atmisp design.jed
   design.svf: written

To write SVF files for several JED files, four at a time, for a given device name:

.. code-block:: console

   $ python3 -m util.atmisp -d ATF1504ASV -j 4 a.jed b.jed c.jed d.jed

An operation that takes no JED file:

.. code-block:: console

   $ python3 -m util.atmisp -d ATF1508AS --operation erase -o erase.svf

To regenerate the JED↔SVF mappings in ``fusemap/`` (``util.patgen``, this tool, ``util.patmatch``):

.. code-block:: console

   $ fusemap/generate.sh atf1504as
