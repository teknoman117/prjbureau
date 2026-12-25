import os.path
import sys
import json
import argparse
import contextlib

from . import root_dir


def path(name="database.json"):
    """The file NAME of the chip database (``database.json`` or ``schema.json``): installed with
    the package, or else in this checkout."""
    installed = os.path.join(os.path.dirname(__file__), name)
    if os.path.exists(installed):
        return installed
    return os.path.join(root_dir, name)


def load():
    with open(path()) as f:
        return json.load(f)


def _devices():
    """The devices that the fuzzers rebuild, from ``PRJBUREAU_DEVICES`` (a comma-separated list:
    ``python3 -m util.fuzz DEVICE...`` sets it), or None for every device."""
    devices = os.environ.get("PRJBUREAU_DEVICES")
    return None if not devices else devices.split(",")


def save(database):
    devices = _devices()
    if devices is not None and os.path.exists(os.path.join(root_dir, "database.json")):
        # only those devices change: the others are kept as they are in the file, in its order
        with open(os.path.join(root_dir, "database.json")) as f:
            current = json.load(f)
        database = {
            **{name: (database[name] if name in devices and name in database else entry)
               for name, entry in current.items()},
            **{name: entry for name, entry in database.items()
               if name in devices and name not in current},
        }
    with open(os.path.join(root_dir, "database.json.new"), "w") as f:
        json.dump(database, f, indent=2)
    os.rename(os.path.join(root_dir, "database.json.new"),
              os.path.join(root_dir, "database.json"))


@contextlib.contextmanager
def transact():
    """The database for a fuzzer to change: with ``PRJBUREAU_DEVICES``, only those devices."""
    db = load()
    devices = _devices()
    if devices is not None:
        db = {name: entry for name, entry in db.items() if name in devices}
    yield db
    save(db)


def arg_parser():
    parser = argparse.ArgumentParser(description="""
    Print the chip database: the names of its devices, or the description of one device
    (as JSON).
    """)
    parser.add_argument(
        '--path', action='store_true',
        help="Print the path of database.json instead; schema.json is beside it.")
    parser.add_argument(
        'device', metavar='DEVICE', nargs='?',
        help="The device to describe (e.g. ATF1502AS).")
    return parser


def main():
    args = arg_parser().parse_args()
    if args.path:
        print(path())
        return
    db = load()
    if args.device is None:
        for device in db:
            print(device)
    elif args.device in db:
        json.dump(db[args.device], sys.stdout, indent=2)
        print()
    else:
        raise SystemExit(f"No device {args.device} in the database: {', '.join(db)}")


if __name__ == "__main__":
    main()
