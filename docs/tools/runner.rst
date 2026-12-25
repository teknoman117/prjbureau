-m util.runner
##############

.. argparse::
   :ref: util.runner.arg_parser
   :prog: python3 -m util.runner

How it works
============

The vendor's programs are Windows programs; this runs them under wine, the fuzzers' fitter runs (``util.toolchain``) included, without a display. ``PRJBUREAU_RUNNER`` selects where:

* ``local`` (the default): in a wine prefix of its own, ``work/wine/local``. This needs only a 32-bit wine (and ``i686-w64-mingw32-gcc`` for :doc:`util.atmisp <atmisp>`'s driver).
* ``podman`` or ``docker``: in containers. The engines are driven through their Python libraries, `podman-py <https://pypi.org/project/podman/>`__ and `docker-py <https://pypi.org/project/docker/>`__ (``pip3 install podman`` or ``pip3 install docker``); podman's API service is started (``podman system service``, ending after ten idle minutes) when it is not running, and ``CONTAINER_HOST`` names another one.

  The containers come from a local image, ``prjbureau-wine-local``, built on this machine when it is needed (``Containerfile.local``): on the image ``Containerfile`` describes (``PRJBUREAU_IMAGE``, default ``prjbureau-wine``: 32-bit wine, MinGW-w64 and Python, no vendor file; built when it is missing, or older than the runner, as its label ``prjbureau.runner`` says), a prefix made by that image's wine, the files of ``vendor/``, the programs of ``util/*.c``, compiled, and the job server and the script of a job that runs alone (``util/jobserver.py``, ``util/jobalone.sh``). It is built again, and the previous one removed, when any of those changes. It holds the vendor files, so it is never to be published. The containers have no network and write the job's files as the calling user (rootless podman's root is that user; docker runs as its UID).

Jobs run side by side (``util.atmisp --jobs``, and the fuzzers' parallel runs with ``PRJBUREAU_JOBS``). A console program, such as a fitter, shares its environment with the other jobs of its kind; each gets a ``FITTERDIR`` of its own, ``C:\jobs\ID`` (links to the vendor files: the fitter writes temporary files with fixed names there), and the job's directory as its working directory. In the container modes these jobs run in one long-lived container per checkout and local image, which mounts ``work/``. Its job server, under the engine's init, listens on a Unix socket in ``work/wine/`` (through Python's ``multiprocessing.connection``): every runner, a thread of a process, connects to it once and keeps the connection, a worker of its own in the container, which runs the runner's jobs one after another. So the runners decide which worker runs what, as with Bazel's persistent workers, and a job costs what starting the program costs, as locally: no container and no ``exec`` per job, and nothing of the engine, whose API is used only to start containers. A job whose answer does not come (the container ended, say) is sent again, to a container started afresh. The container's wineserver runs as long as the container: a wineserver that ends three seconds after its last program, as wine's does, can lose a program that starts as it goes ("wine client error", status 1). Should it end all the same, the container ends too, without answering the jobs it was running. A job that fails with wine's client error all the same is run again, locally too. The container ends ten minutes after its last connection closed. A job whose directory is outside ``work/`` gets a throwaway container of its own. Wine's own messages are off; when a program that runs side by side fails and wine said something all the same (wine itself failed, say), the runner prints it.

A program that needs its environment to itself, a GUI program or one that uses the registry (:doc:`util.atmisp <atmisp>`'s driver of the vendor's programming software), runs alone: locally the other jobs wait for it, and in the container modes it gets a throwaway container whose only mount is the job's directory. Its job's directory is also drive ``W:``, its ``FITTERDIR`` is ``C:\vendor``, and every wine process of the environment is ended after it.

The runner can itself run in a container, with the engine's socket mounted into it: it then starts the vendor's containers beside its own (sibling containers, as CI runners do with the engine's socket), and for the mounts it names paths as the engine's host knows them. Mount the checkout at the same path as on the host, or set ``PRJBUREAU_HOST_ROOT`` to the checkout's path there; a container that does not see a job's directory is an error, never an empty directory. Podman's API service is then the host's to run: the runner cannot start it from inside.

A prefix holds, besides what ``wineboot`` makes, wine's ``null`` display driver (windows and their messages work, nothing is drawn; wine gets no ``DISPLAY`` or ``WAYLAND_DISPLAY`` either), the files of ``vendor/`` (or of the directory ``PRJBUREAU_VENDOR`` names) in ``C:\vendor``, and the programs of ``util/*.c``. Delete ``work/wine/`` to start the local prefix afresh.

Examples
========

To fit a design with the fitter in ``vendor/``:

.. code-block:: console

   $ python3 -m util.runner fit1504.exe design.tt2 -device P1504C44

The same in a podman container:

.. code-block:: console

   $ PRJBUREAU_RUNNER=podman python3 -m util.runner fit1504.exe design.tt2 -device P1504C44
