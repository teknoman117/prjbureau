import os, os.path
import subprocess
import hashlib
import struct
import pickle
import json
from contextlib import contextmanager
from bitarray import bitarray

from . import root_dir, progress, runner, vendor
from .jesd3 import JESD3Parser
from . import tt2


vendor_dir = vendor.vendor_dir
work_dir   = os.path.join(root_dir, "work")
cache_dir  = os.path.join(root_dir, "cache")
has_cache  = os.path.exists(cache_dir)
# The fitter builds distributed with WinCUPL do not include `aprim.lib` and cannot read EDIF;
# with those, Verilog input is translated to TT2 instead (see `util/tt2.py`).
has_aprim  = os.path.exists(os.path.join(vendor_dir, "aprim.lib"))


class FitterError(Exception):
    pass


def run_uncached(input, pins, device, *, strategy={}, options=[], name="work", format="v"):
    progress(0)

    assert format in ("v", "tt", "edif")
    series, package = device.split("-") # eg ATF1502AS-TQFP44

    with open(os.path.join(work_dir, f"{name}.{format}"), "w") as f:
        f.write(input)

    if format == "v" and has_aprim:
        subprocess.check_call([
            "yosys",
            "-q",
            "-p", f"read_verilog -lib {os.path.join(root_dir, 'cells.v')}",
            "-p", f"read_verilog {name}.v",
            "-p", f"hierarchy",
            "-p", f"write_edif -attrprop {name}.edif",
        ], cwd=work_dir)
        format = "edif"
    elif format == "v":
        subprocess.check_call([
            "yosys",
            "-q",
            *tt2.yosys_args(os.path.join(root_dir, 'cells.v'), f"{name}.v", f"{name}.json"),
        ], cwd=work_dir)
        with open(os.path.join(work_dir, f"{name}.tt"), "w") as f:
            f.write(tt2.translate_file(os.path.join(work_dir, f"{name}.json"), pins or {}))
        format = "tt"

    if pins is not None:
        with open(os.path.join(work_dir, f"{name}.pin"), "w") as f:
            f.write(f"CHIP \"{name}\" ASSIGNED TO AN {package}\n")
            for net, pin in pins.items():
                f.write(f"{net} : {pin}\n")

    # When the fitter fails (e.g. due to routing congestion), it does not produce a JED file.
    # Make sure there isn't a stale one.
    try:
        os.unlink(os.path.join(work_dir, f"{name}.jed"))
    except FileNotFoundError:
        pass

    strategy = {
        "ifmt": format,
        "optimize": "off",
        "DEBUG": "on",
        "output_fast": "off",
        "JTAG": "off",
        **strategy
    }
    if series == 'ATF1504BE' and 'no_tff' not in strategy:
        strategy['no_tff'] = 'on'
    if not has_aprim and 'gclk_itd' in strategy:
        # The WinCUPL builds spell this option `GCK_ITD`, with the pins numbered from 0.
        value = strategy.pop('gclk_itd')
        strategy['GCK_ITD'] = f"GCK{int(value[4:]) - 1}" if value.startswith('GCLK') else value
    strategy_options = []
    for strategy_option in strategy.items():
        strategy_options += ["-strategy", *strategy_option]
    # the fitter runs through util.runner, beside any other runs, in work_dir
    fitter_args = [
        f"fit{series[3:7]}.exe",
        "-silent",
        "-i", f"{name}.{format}",
        "-o", f"{name}.jed",
        "-tech", series,
        "-device", package,
        "-preassign", "keep",
        *options,
        *strategy_options,
    ]
    status, _ = runner.run(fitter_args, work_dir)
    if status != 0:
        raise subprocess.CalledProcessError(status, fitter_args)

    with open(os.path.join(work_dir, f"{name}.fit"), encoding='windows-1252') as f:
        fitter_log = f.read()
        if "Warning : Routing fail" in fitter_log:
            raise FitterError("Routing fail")
        if "Warning : Conflict" in fitter_log:
            raise FitterError("Conflict")

    with open(os.path.join(work_dir, f"{name}.jed"), "rb") as f:
        parser = JESD3Parser(f.read())
        parser.parse()
        return parser.fuse


def _cache_key(input, pins, device, *, strategy={}, options=[], name="work", format="v"):
    return hashlib.sha1(json.dumps({
        'input': input,
        'format': format,
        'pins': None if pins is None else dict(sorted(pins.items())),
        'device': device,
        'strategy': strategy,
        'options': options,
        # the fitter build: the builds differ in what they accept and what they write
        'vendor': vendor.fingerprint(f"fit{device.split('-')[0][3:7]}.exe",
                                     *vendor.FITTER_FILES),
    }).encode('ascii')).hexdigest()


def run(input, pins, device, *, strategy={}, options=[], name="work", format="v"):
    if not has_cache:
        return run_uncached(input, pins, device, strategy=strategy, options=options,
                            name=name, format=format)

    cache_key = _cache_key(input, pins, device, strategy=strategy, options=options, format=format)
    if cache_key in _pending:
        _pending.pop(cache_key).wait()   # being fitted ahead: its result goes to the cache

    # quick and dirty caching code; i didn't bother making this properly portable because bitarray
    # will screw it up anyway
    try:
        with open(os.path.join(cache_dir, cache_key), 'rb') as f:
            length, = struct.unpack('i', f.read(struct.calcsize('i')))
            if length != 0:
                fuses = bitarray(endian='little')
                fuses.fromfile(f)
                del fuses[length:]
                return fuses
            else:
                raise pickle.load(f)

    except FileNotFoundError:
        @contextmanager
        def write_atomic():
            with open(os.path.join(cache_dir, cache_key + '.new'), 'wb') as f:
                yield f
            os.rename(os.path.join(cache_dir, cache_key + '.new'),
                      os.path.join(cache_dir, cache_key))

        try:
            fuses = run_uncached(input, pins, device, strategy=strategy, options=options,
                                 name=name, format=format)
            with write_atomic() as f:
                f.write(struct.pack('i', len(fuses)))
                fuses.tofile(f)
            return fuses

        except (subprocess.CalledProcessError, FitterError) as exn:
            with write_atomic() as f:
                f.write(struct.pack('i', 0))
                pickle.dump(exn, f)
            raise


# Number of fitter processes `prefetch` may run at once (default 1: no prefetching).
jobs = int(os.environ.get("PRJBUREAU_JOBS", "1"))


def _prefetch_one(call):
    input, pins, device, kwargs = call
    try:
        run(input, pins, device, name=f"work{os.getpid()}", **kwargs)
    except (subprocess.CalledProcessError, FitterError):
        pass # cached as well; reported when the fuzzer runs it


def prefetch(calls):
    """Start fitting `calls`, a list of `(input, pins, device, kwargs)` arguments of `run`, with
    `PRJBUREAU_JOBS` fitter processes, and return at once.

    Only the cache is filled: the fuzzer then runs the same calls one by one, in its own order;
    `run` waits for a call that is still being fitted and reads its result from the cache. So
    every decision the fuzzer takes is the one it takes without prefetching, whatever the number
    of jobs and whichever fitter finishes first. A call that the fuzzer does not reach in the end
    costs a fitter run and changes nothing. Calls already cached, or already started, are not
    fitted again."""
    if not has_cache or jobs <= 1:
        return
    for call in calls:
        key = _cache_key(call[0], call[1], call[2], **call[3])
        if key not in _pending and not os.path.exists(os.path.join(cache_dir, key)):
            _pending[key] = _pool().apply_async(_prefetch_one, (call,))


# prefetched calls not yet read by `run`: cache key -> the pool's result
_pending = {}
_workers = None


def _pool():
    # one pool for the whole fuzzer, started at the first prefetch: a fit takes a fraction of a
    # second, and starting workers for every prefetch can cost more than the fits they run
    global _workers
    if _workers is None:
        import atexit, multiprocessing
        # the workers do not interfere: util.runner runs the fitters side by side, every run with
        # a FITTERDIR of its own (locally, and in a container with PRJBUREAU_RUNNER=podman or docker)
        _workers = multiprocessing.get_context("fork").Pool(jobs)
        atexit.register(lambda: (_workers.close(), _workers.join()))
    return _workers
