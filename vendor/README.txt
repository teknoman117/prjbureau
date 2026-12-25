Populate this directory with the vendor's files. Either build of the fitters will do: the
fuzzers give them EDIF when aprim.lib is here (ProChip Designer's build), and TT2 otherwise
(WinCUPL's). The files are known by their SHA-1 (util/vendor.py; to list what is here:
python3 -m util.vendor).

ProChip Designer (the builds the database was first made with; their versions were not recorded):

4ea7f7c5696990d84b587f4145ae0625ae9116eb  aprim.lib
7e7010a44455e01e1db6a1f18f320823dcfb5d61  atmel.std
fbcd61cd5348b05000ccad3d0e08cf8a8fb94538  fit1502.exe
e99b14f68fa5de131aa388503535c51ecdf31295  fit1504.exe
5f1ef6d220466dff8ac031acbce4e7a55dfed153  fit1508.exe

WinCUPL 5.30.4 (from its Fitters directory; the fitters report version 1.8.7.8 (02-05-03)). It
has no aprim.lib, which the fitters need to read EDIF; they read TT2:

d3c1c8535e0842f342c2b6e724cbaaefe6ee5f22  atmel.std
c652478e7d2fc067655b9779539493e9e806119c  fit1502.exe
e278af83b4de5d690713580e490ab54c69e01511  fit1504.exe
e1dcce0fade88ef2706691d6c8640ab5088a3e1d  fit1508.exe

For util.atmisp (writing SVF files with the vendor programming software), optionally ATMISP 7.3
(its installer's version, v7.3; its release notes date it March 28th, 2020), the two files from its
installation directory; ftd2xx.dll is the FTDI driver it ships, v2.12.28 by its release notes:

460209b23ee18fbbe8221799a8c191c93048f941  ATMISP.exe
f315dcc6154427f06aa0a16e44c149527d61d918  ftd2xx.dll

util.runner copies every file of this directory into the wine prefixes it runs them in
(C:\vendor); see docs/tools/runner.rst.
