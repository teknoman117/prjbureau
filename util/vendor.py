"""The vendor's files in ``vendor/``: which package, and which version, each one comes from.

A file is known by its SHA-1. The fitters exist in two builds, which differ in what they accept
(see ``vendor/README.txt``); the database and the fuzzers' results can depend on the build, so
the tools say which one they ran. The programming software (ATMISP) is known the same way.
"""

import os
import sys
import hashlib
import argparse
import functools
import collections

from . import root_dir


__all__ = ['VendorFile', 'KNOWN', 'vendor_dir', 'sha1', 'identify', 'inventory', 'fingerprint']


# PRJBUREAU_VENDOR names another directory to take the vendor's files from
vendor_dir = os.path.abspath(os.environ.get("PRJBUREAU_VENDOR") or
                             os.path.join(root_dir, "vendor"))


# package: the vendor's package the file is installed by, with its version;
# version: the version the program itself reports (the fitters' banner), if it does.
VendorFile = collections.namedtuple('VendorFile', ('name', 'package', 'version'))

KNOWN = {
    # ProChip Designer: the builds the database was first made with. Their versions were not
    # recorded.
    "4ea7f7c5696990d84b587f4145ae0625ae9116eb":
        VendorFile("aprim.lib",   "ProChip Designer", None),
    "7e7010a44455e01e1db6a1f18f320823dcfb5d61":
        VendorFile("atmel.std",   "ProChip Designer", None),
    "fbcd61cd5348b05000ccad3d0e08cf8a8fb94538":
        VendorFile("fit1502.exe", "ProChip Designer", None),
    "e99b14f68fa5de131aa388503535c51ecdf31295":
        VendorFile("fit1504.exe", "ProChip Designer", None),
    "5f1ef6d220466dff8ac031acbce4e7a55dfed153":
        VendorFile("fit1508.exe", "ProChip Designer", None),

    # WinCUPL 5.30.4 (its installer's product version, 5.30.4; the fitters report
    # "Fitter Version 1.8.7.8 (02-05-03)"). It has no aprim.lib.
    "d3c1c8535e0842f342c2b6e724cbaaefe6ee5f22":
        VendorFile("atmel.std",   "WinCUPL 5.30.4", None),
    "c652478e7d2fc067655b9779539493e9e806119c":
        VendorFile("fit1502.exe", "WinCUPL 5.30.4", "1.8.7.8"),
    "e278af83b4de5d690713580e490ab54c69e01511":
        VendorFile("fit1504.exe", "WinCUPL 5.30.4", "1.8.7.8"),
    "e1dcce0fade88ef2706691d6c8640ab5088a3e1d":
        VendorFile("fit1508.exe", "WinCUPL 5.30.4", "1.8.7.8"),

    # ATMISP 7.3 (its installer's version, v7.3; its release notes date it 2020-03-28, and name
    # the FTDI driver it ships v2.12.28). The program does not report its version.
    "460209b23ee18fbbe8221799a8c191c93048f941":
        VendorFile("ATMISP.exe",  "ATMISP 7.3", None),
    "f315dcc6154427f06aa0a16e44c149527d61d918":
        VendorFile("ftd2xx.dll",  "ATMISP 7.3", None),
}

# the files the fitters read: the program, and the libraries in FITTERDIR
FITTER_FILES = ("atmel.std", "aprim.lib")


@functools.lru_cache(maxsize=None)
def _sha1(path, mtime_ns, size):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def sha1(name):
    """The SHA-1 of ``vendor/NAME``, or None when there is no such file."""
    path = os.path.join(vendor_dir, name)
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    return _sha1(os.path.realpath(path), st.st_mtime_ns, st.st_size)


def identify(name):
    """What ``vendor/NAME`` is: a :class:`VendorFile`, or None when it is absent or unknown."""
    digest = sha1(name)
    return None if digest is None else KNOWN.get(digest)


def inventory():
    """Every file in ``vendor/``: ``{name: (sha1, VendorFile or None)}``."""
    result = {}
    for name in sorted(os.listdir(vendor_dir)):
        if name.startswith(".") or name == "README.txt" or \
                not os.path.isfile(os.path.join(vendor_dir, name)):
            continue
        digest = sha1(name)
        result[name] = (digest, KNOWN.get(digest))
    return result


_warned = set()


def fingerprint(*names):
    """The SHA-1s of the files ``vendor/NAME`` there are, e.g. for cache keys.

    Warns once (on standard error) about each of them that is not a known build.
    """
    result = {}
    for name in names:
        digest = sha1(name)
        if digest is None:
            continue
        result[name] = digest
        known = KNOWN.get(digest)
        if (known is None or known.name != name) and name not in _warned:
            _warned.add(name)
            print(f"warning: vendor/{name} (SHA-1 {digest}) is not a known build; "
                  f"see vendor/README.txt", file=sys.stderr)
    return result


def describe(known):
    if known is None:
        return "unknown"
    if known.version is None:
        return known.package
    return f"{known.package}, version {known.version}"


def arg_parser():
    return argparse.ArgumentParser(description="""
    List the files of vendor/ with the package and version each one comes from, as known from
    its SHA-1. Exits with status 1 when a file is not known.
    """)


def main():
    arg_parser().parse_args()
    unknown = False
    for name, (digest, known) in inventory().items():
        if known is not None and known.name != name:
            text = f"{describe(known)} ({known.name})"
        else:
            text = describe(known)
        unknown |= known is None
        print(f"{digest}  {name:<12} {text}")
    sys.exit(1 if unknown else 0)


if __name__ == "__main__":
    main()
