-m util.vendor
##############

.. argparse::
   :ref: util.vendor.arg_parser
   :prog: python3 -m util.vendor

How it works
============

The vendor's programs are not part of this repository; ``vendor/README.txt`` says which files go in ``vendor/``. They come in two builds, with different files:

* **ProChip Designer:** the database was first made with these files. Their versions were not recorded.
* **WinCUPL 5.30.4:** the version is the installer's product version. Its fitters report ``Fitter Version 1.8.7.8 (02-05-03)``.

``util.vendor`` knows each file by its SHA-1, and says which package and version it comes from. ``util.toolchain`` puts the SHA-1s of the fitter and of its libraries into the key of each cached fitter run, so that results from one build are never taken for the other's. It warns once about each file it does not know.

Example
=======

.. code-block:: console

   $ python3 -m util.vendor
   d3c1c8535e0842f342c2b6e724cbaaefe6ee5f22  atmel.std    WinCUPL 5.30.4
   c652478e7d2fc067655b9779539493e9e806119c  fit1502.exe  WinCUPL 5.30.4, version 1.8.7.8
   e278af83b4de5d690713580e490ab54c69e01511  fit1504.exe  WinCUPL 5.30.4, version 1.8.7.8
   e1dcce0fade88ef2706691d6c8640ab5088a3e1d  fit1508.exe  WinCUPL 5.30.4, version 1.8.7.8
