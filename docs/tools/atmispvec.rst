-m util.atmispvec
#################

.. argparse::
   :ref: util.atmispvec.arg_parser
   :prog: python3 -m util.atmispvec

How it is used
==============

``tests/atmisp/`` holds what the :ref:`vendor's flows <jtagas-vendor>` in the chip database are checked against: fuse maps of ours, and for each the digest of the SVF file that the vendor programming software wrote for it (``tests/atmisp/README.txt``). The vendor's files themselves are not kept. This tool runs the vendor software, through :doc:`util.atmisp <atmisp>`, on those inputs again and says for each case whether it did what is recorded.

Examples
========

To check every case, four at a time in containers:

.. code-block:: console

   $ PRJBUREAU_RUNNER=podman python3 -m util.atmispvec -j 4
   erase_ATF1502AS: same: writes e35632dcc87bdde9f93c915134732eee2bc66ab480a3fee06073f3d410abb118
   ...
   45 of 45 as recorded

To add a case, add an entry to ``tests/atmisp/vectors.json`` (with ``"vendor": "writes"`` and without ``sha256``) and its JED file, and record what the vendor software does with it:

.. code-block:: console

   $ python3 -m util.atmispvec --update my_case
