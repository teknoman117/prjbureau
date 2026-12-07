# The image util.runner runs wine in when PRJBUREAU_RUNNER is podman or docker (it builds it when
# it is missing, or older than the runner: the label prjbureau.runner):
# 32-bit wine, the MinGW-w64 cross compiler, and Python for the job server. The vendor files are
# never in this image: util.runner builds a local image from it, with a wine prefix holding them,
# that stays on this machine.
#
#   podman build -t prjbureau-wine .        (or: docker build -t prjbureau-wine .)
FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
RUN dpkg --add-architecture i386 \
 && apt-get update \
 && apt-get install -y --no-install-recommends wine wine32:i386 gcc-mingw-w64-i686 python3 \
 && rm -rf /var/lib/apt/lists/*
LABEL prjbureau.runner=2
