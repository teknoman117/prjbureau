-m util.svfinfo
###############

.. argparse::
   :ref: util.svfinfo.arg_parser
   :prog: python3 -m util.svfinfo

Examples
========

To see what an SVF file written by the vendor software does:

.. code-block:: console

   $ python3 -m util.svfinfo vendor.svf

To check that fuseconv does the same to the device:

.. code-block:: console

   $ python3 -m util.fuseconv -d ATF1504AS design.jed fuseconv.svf
   $ python3 -m util.svfinfo vendor.svf fuseconv.svf
   same effect

See :ref:`how the flows were determined <jtagas-determined>`.
