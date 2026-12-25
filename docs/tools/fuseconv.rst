-m util.fuseconv
################

.. argparse::
   :ref: util.fuseconv.arg_parser
   :prog: python3 -m util.fuseconv

Examples
========

To prepare a JED file emitted by the fitter for flashing:

.. code-block:: console

   $ python3 -m util.fuseconv design.jed design.svf

To convert the resulting SVF file back to a fuse map:

.. code-block:: console

   $ python3 -m util.fuseconv design.svf design.jed

To program a device and set read protection (also done for a JED file with ``G1``):

.. code-block:: console

   $ python3 -m util.fuseconv --secure -d ATF1504AS design.jed design.svf

To verify a device, or erase it, or check that it is blank:

.. code-block:: console

   $ python3 -m util.fuseconv --operation verify -d ATF1504AS design.jed verify.svf
   $ python3 -m util.fuseconv --operation erase -d ATF1504ASV erase.svf
   $ python3 -m util.fuseconv --operation blank-check -d ATF1504ASV blank.svf
