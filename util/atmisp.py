import os
import re
import sys
import shutil
import argparse
import tempfile
import textwrap
from concurrent.futures import ThreadPoolExecutor

from . import runner, vendor


__all__ = ['OPERATIONS', 'convert', 'list_controls']


# The operations of the vendor programming software that this runs, by its names, and the number
# of each in its chain files (the instruction of a device).
OPERATIONS = {
    'bypass':         0,    # Bypass
    'program':        1,    # Program/Verify
    'erase':          2,    # Erase
    'blank-check':    3,    # Blank Check
    'verify':         4,    # Verify
    'load':           5,    # Load (it names a JED file to write; none is written with an SVF file)
    'secure':         6,    # Secure
    'program-secure': 7,    # Program/Verify/Secure
    'verify-secure':  8,    # Verify Secure
    'read-ues':       9,    # Read UES
}

# The device a JED file is for, by its fuse count, where the name is not given.
DEVICE_BY_QF = {
    16808: 'ATF1502AS', 34192: 'ATF1504AS', 74136: 'ATF1508AS',
    16814: 'ATF1502BE', 34198: 'ATF1504BE', 74146: 'ATF1508BE',
}

VENDOR_FILES = ('ATMISP.exe', 'ftd2xx.dll')

# the driver of the software's window, util/atmisp_drive.c, is compiled by util.runner into
# every wine prefix as C:\atmisp_drive.exe


def _check_vendor():
    for name in VENDOR_FILES:
        if not os.path.exists(os.path.join(vendor.vendor_dir, name)):
            raise SystemExit(f"{name} not found in {vendor.vendor_dir} (see vendor/README.txt)")
    # warns about a build that is not ATMISP 7.3's
    vendor.fingerprint(*VENDOR_FILES)


def device_of(jed_path):
    with open(jed_path, 'rb') as f:
        match = re.search(rb'\*\s*QF\s*(\d+)', b'*' + f.read())
    if not match or int(match.group(1)) not in DEVICE_BY_QF:
        raise SystemExit(f"{jed_path}: give the device (-d): no fuse count of a known device")
    return DEVICE_BY_QF[int(match.group(1))]


def convert(device, operation, jed_path, svf_path, *, revision='D', state_reset=True, tck=1):
    """Have the vendor software write the SVF file of `operation` on a one-device chain of
    `device` (with the JED file, where the operation takes one). Returns (ok, transcript): ok
    when it wrote a file and showed no message box; the transcript is the driver's record of the
    message boxes and the software's log pane."""
    _check_vendor()
    os.makedirs(runner.wine_dir, exist_ok=True)  # a new checkout has none yet
    with tempfile.TemporaryDirectory(dir=os.path.join(runner.wine_dir, '..')) as job:
        jed = ''
        if jed_path is not None:
            shutil.copy(jed_path, os.path.join(job, 'input.jed'))
            jed = 'W:\\input.jed'
        elif operation == 'load':
            jed = 'W:\\load.jed'
        # a chain file as the vendor software saves one: device count, port, calibration, then
        # per device its name, instruction register length, operation and JED file
        with open(os.path.join(job, 'chain.chn'), 'w', newline='') as f:
            f.write(f"1 4 1 0 \n\n{device}\n10\n{OPERATIONS[operation]}\n{jed}\n")
        runner.run(['C:\\atmisp_drive.exe', 'W:\\chain.chn', 'W:\\out.svf',
                    revision, str(int(state_reset)), str(tck)], job, timeout=120, kill=True)
        log = os.path.join(job, 'out.svf.log')
        transcript = open(log, errors='replace').read() if os.path.exists(log) else ''
        out = os.path.join(job, 'out.svf')
        ok = os.path.exists(out) and os.path.getsize(out) > 0 and \
            not any(l.startswith(('MSGBOX', 'ERROR')) for l in transcript.splitlines())
        if ok:
            shutil.copy(out, svf_path)
        return ok, transcript


def list_controls():
    """The windows and controls of the running vendor software, as a window inspector shows
    them: one line per window, indented by depth: control ID, class, style, screen rectangle,
    caption, and the items of combo boxes."""
    _check_vendor()
    with tempfile.TemporaryDirectory(dir=os.path.join(runner.wine_dir, '..')) as job:
        runner.run(['C:\\atmisp_drive.exe', '--controls', 'W:\\controls.txt'], job,
                   timeout=60, kill=True)
        return open(os.path.join(job, 'controls.txt'), encoding='utf-8', errors='replace').read()


def arg_parser():
    parser = argparse.ArgumentParser(description=textwrap.dedent("""
    Write SVF files with the vendor programming software (Atmel ATMISP 7.3), run under wine
    without a display. Each JED file given is converted for a one-device chain, as one would by
    hand: a chain of the device with the JED file and the operation, "Write SVF file" selected,
    Run. The SVF file is written beside it (with .svf for .jed), or to --output. Runs through
    util.runner (locally: a 32-bit wine and the MinGW cross compiler i686-w64-mingw32-gcc, one
    run at a time; with PRJBUREAU_RUNNER=podman or docker, in parallel containers) with the
    vendor files listed in vendor/README.txt.
    """))
    parser.add_argument(
        '-d', '--device', metavar='DEVICE', type=str,
        help='the device name, e.g. ATF1504ASV (default: from the fuse count of each JED file)')
    parser.add_argument(
        '--operation', metavar='OPERATION', choices=OPERATIONS, default='program',
        help='the operation: %(choices)s (default: %(default)s)')
    parser.add_argument(
        '--revision', choices=('C', 'D'), default='D',
        help='SVF revision (default: %(default)s)')
    parser.add_argument(
        '--tck', metavar='MICROSECONDS', type=int, default=1,
        help='TCK period in microseconds (default: %(default)s)')
    parser.add_argument(
        '--no-state-reset', action='store_true',
        help='clear "Use state reset"')
    parser.add_argument(
        '-o', '--output', metavar='SVF', type=str,
        help='the SVF file (one JED file, or none for operations that take none)')
    parser.add_argument(
        '-j', '--jobs', metavar='N', type=int, default=1,
        help='convert N files at a time, in containers (default: %(default)s)')
    parser.add_argument(
        '--controls', action='store_true',
        help="list the vendor software's windows and controls, and exit")
    parser.add_argument(
        'jed', metavar='JED', type=str, nargs='*',
        help='JED files to convert')
    return parser


def main():
    args = arg_parser().parse_args()
    if args.controls:
        sys.stdout.write(list_controls())
        return
    if args.output and len(args.jed) > 1:
        raise SystemExit('--output with more than one JED file')
    if args.jed:
        jobs = [(path, args.output or os.path.splitext(path)[0] + '.svf') for path in args.jed]
    elif args.output and args.device:
        jobs = [(None, args.output)]
    else:
        raise SystemExit('give JED files, or --device and --output for an operation without one')

    def one(job):
        jed, svf = job
        ok, transcript = convert(args.device or device_of(jed), args.operation, jed, svf,
                                 revision=args.revision, state_reset=not args.no_state_reset,
                                 tck=args.tck)
        messages = [l for l in transcript.splitlines() if l.startswith(('MSGBOX', 'ERROR'))]
        return svf, ok, messages

    failed = 0
    with ThreadPoolExecutor(max(1, args.jobs)) as executor:
        for svf, ok, messages in executor.map(one, jobs):
            print(f"{svf}: {'written' if ok else 'not written'}" +
                  ''.join(f"\n  {m}" for m in messages), flush=True)
            failed += not ok
    raise SystemExit(1 if failed else 0)


if __name__ == '__main__':
    main()
