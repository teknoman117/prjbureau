-m util.fuzz
############

.. argparse::
   :ref: util.fuzz.arg_parser
   :prog: python3 -m util.fuzz

How it works
============

The fuzzers, ``fuzzers/NNN-NAME/fuzzer.py``, run in order of their numbers. ``000-init`` writes the database afresh, with every device and none of the fuzzers' findings; every later one runs the vendor's fitter (through :doc:`util.runner <runner>`) on designs of its own and adds what the fuses it set tell. With devices named, the fuzzers see only those (``PRJBUREAU_DEVICES``), and the other devices of ``database.json`` stay as they were.

``036-jtag`` runs the vendor programming software instead (through :doc:`util.atmisp <atmisp>`, which needs ``ATMISP.exe`` and ``ftd2xx.dll`` in ``vendor/``) and derives the programming data of the AS series from the SVF files it writes; its files stay in ``work/jtag/`` and are used again by a later run. ``PRJBUREAU_JOBS`` is how many of them it has written at a time, which needs containers (``PRJBUREAU_RUNNER=podman`` or ``docker``; locally they take turns).

The last two run no design of their own choosing. ``037-layout`` adds what no fit shows one by one: three options of the ATF1508AS's macrocells without a pin, named by the rule that the option fuses found by all the fuzzers before it follow (``util/layout.py``, ``notes/layout.txt``). It writes them only if its checks of that rule hold and one pair of fits agrees with it, and lists them in the device's :ref:`derived node <schema-derived>`. Run again, it gives the same database. ``038-goe_survey`` runs nothing at all: it reads the recorded readings of a survey on a chip (``tests/bscan/goe_survey/readings.json``, :ref:`what the survey is <schema-goe-survey>`) and adds the values of the ATF1508AS's global output enable muxes that those readings show, and the fuses of those muxes that do not program, listed in the device's :ref:`measured node <schema-measured>`. It refuses unless the readings are consistent, and it too gives the same database when run again.

A fitter run is kept in ``cache/``, when that directory exists, under a digest of its input, its options and the fitter: a rerun fits only what is new. ``PRJBUREAU_JOBS`` lets the fuzzers that know their designs in advance fit that many at once.

In a container
==============

The database can be rebuilt without anything installed on the host but a container engine. ``Containerfile.fuzz`` describes an image with Python, the packages the fuzzers use, and Yosys; the vendor's programs run in containers of their own (``Containerfile``, see :doc:`util.runner <runner>`), which the runner starts beside the fuzzers' container through the engine's socket. Build the images (the runner builds ``prjbureau-wine`` itself when it is missing):

.. code-block:: console

   $ podman build -t prjbureau-wine .
   $ podman build -t prjbureau-fuzz -f Containerfile.fuzz .

and run the fuzzers with the checkout mounted at the same path as on the host (or anywhere, with ``-e PRJBUREAU_HOST_ROOT="$PWD"``), and podman's socket:

.. code-block:: console

   $ podman system service --time=0 &
   $ podman run --rm -v "$PWD:$PWD" -w "$PWD" \
       -v "$XDG_RUNTIME_DIR/podman:/run/podman" -e CONTAINER_HOST=unix:///run/podman/podman.sock \
       -e PRJBUREAU_RUNNER=podman -e PRJBUREAU_JOBS=8 \
       prjbureau-fuzz python3 -m util.fuzz ATF1502AS

Podman serves its API only while ``podman system service`` runs, and the runner cannot start it from inside a container: start it on the host first, without an idle time limit (or with ``systemctl --user start podman.socket``). Mount its directory rather than the socket, so that a service started again is seen. With docker, run the fuzzers as yourself, with the daemon's socket and its group:

.. code-block:: console

   $ docker build -t prjbureau-fuzz -f Containerfile.fuzz .
   $ docker run --rm -v "$PWD:$PWD" -w "$PWD" --user "$(id -u):$(id -g)" \
       -v /var/run/docker.sock:/var/run/docker.sock --group-add "$(stat -c %g /var/run/docker.sock)" \
       -e PRJBUREAU_RUNNER=docker -e PRJBUREAU_JOBS=8 \
       prjbureau-fuzz python3 -m util.fuzz ATF1502AS

The files in ``vendor/`` must be there in the container: if they are links to the vendor's installation, mount their targets too, at the same paths (read-only will do). :doc:`util.atmisp <atmisp>` runs in the same container the same way; its runs, which need their environment to themselves, each get a container of their own.
