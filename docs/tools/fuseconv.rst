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

To write the file that the vendor programming software writes for an operation (its order of the words, its waits, its layout: :ref:`the vendor software's flows <jtagas-vendor>`):

.. code-block:: console

   $ python3 -m util.fuseconv --flow vendor -d ATF1504AS design.jed design.svf
   $ python3 -m util.fuseconv --flow vendor -d ATF1504AS --secure design.jed design.svf
   $ python3 -m util.fuseconv --flow vendor -d ATF1504AS --operation verify design.jed verify.svf
   $ python3 -m util.fuseconv --flow vendor -d ATF1504ASV --operation erase erase.svf

Everything fuseconv knows about a device comes from the chip database (:ref:`device['jtag'] <schema-jtag>`); with ``--flow vendor`` the steps of the operation do too. The operation of the database that ``--operation NAME`` performs there is ``NAME`` with every hyphen as an underscore (``blank-check`` is ``blank_check``), and ``program`` with ``--secure`` is ``program_secure``.
