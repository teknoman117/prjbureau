-m util.atmisp
##############

.. argparse::
   :ref: util.atmisp.arg_parser
   :prog: python3 -m util.atmisp

How it works
============

The vendor programming software writes SVF files only from its window: it has no command line for that. This tool runs it under wine through :doc:`util.runner <runner>` and drives that window with a small Win32 program, ``util/atmisp_drive.c``, which the runner compiles into each wine prefix with ``i686-w64-mingw32-gcc`` (on the host, or in the container image). The driver opens a chain file of one device, as the software saves one, selects *Write SVF file*, sets the SVF options and presses *Run*; it records the software's message boxes and its log pane, and answers the boxes.

Nothing is shown on the screen. Locally, runs take turns; with ``PRJBUREAU_RUNNER=podman`` (or ``docker``) every run is a container of its own, so several go at once, from ``--jobs`` or from separate processes.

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

How these were found, without looking into the program: first by hand, working out in the running software which controls one uses to write an SVF file. Open a chain of one device, tick *Write SVF file*, type the file name into the box under *SVF File Name*, choose the revision under *SVF Version*, set *Use state reset* and the *TCK period (us)*, press *Run*, and read the log pane below the chain. Then ``--controls`` lists every control with its ID, class and caption; each control used by hand is found in that list by its caption, or by the label next to it (the table above), which gives its ID.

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
