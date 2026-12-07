import os
import re
import sys
import time
import fcntl
import shutil
import argparse
import textwrap
import contextlib
import subprocess
from concurrent.futures import ThreadPoolExecutor

from . import root_dir


__all__ = ['OPERATIONS', 'convert', 'list_controls']


# The operations of the vendor programming software that this runs, by its names, and the number
# of each in its chain files (the instruction of a device).
OPERATIONS = {
    'program':        1,    # Program/Verify
    'erase':          2,    # Erase
    'blank-check':    3,    # Blank Check
    'verify':         4,    # Verify
    'program-secure': 7,    # Program/Verify/Secure
    'read-ues':       9,    # Read UES
}

# The device a JED file is for, by its fuse count, where the name is not given.
DEVICE_BY_QF = {
    16808: 'ATF1502AS', 34192: 'ATF1504AS', 74136: 'ATF1508AS',
    16814: 'ATF1502BE', 34198: 'ATF1504BE', 74146: 'ATF1508BE',
}

DRIVER_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'atmisp_drive.c')
VENDOR_FILES = ('ATMISP.exe', 'ftd2xx.dll')


def atmisp_dir():
    """The directory with the vendor files: $ATMISP, or vendor/."""
    return os.path.expanduser(os.environ.get('ATMISP') or os.path.join(root_dir, 'vendor'))


def prefixes_dir():
    return os.path.join(root_dir, 'work', 'atmisp')


def _environ(prefix):
    # No display: the prefix uses wine's null display driver, and wine gets neither DISPLAY nor
    # WAYLAND_DISPLAY, so nothing is shown. No Mono/Gecko installers, no debugger dialogs.
    env = {k: v for k, v in os.environ.items() if k not in ('DISPLAY', 'WAYLAND_DISPLAY')}
    env.update(WINEPREFIX=prefix, WINEARCH='win32', WINEDEBUG='-all',
               WINEDLLOVERRIDES='mscoree,mshtml=;winedbg.exe=d')
    return env


def _run(args, env, timeout):
    subprocess.run(['timeout', str(timeout)] + args, env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _prepare(prefix):
    """Make the wine prefix if it is not ready; returns its environment."""
    env = _environ(prefix)
    source = atmisp_dir()
    ready = os.path.join(prefix, '.ready')
    if not (os.path.exists(ready) and open(ready).read() == source):
        for name in VENDOR_FILES:
            if not os.path.exists(os.path.join(source, name)):
                raise SystemExit(f"{name} not found in {source} (see vendor/README.txt)")
        shutil.rmtree(prefix, ignore_errors=True)
        os.makedirs(prefix)
        _run(['wineboot', '-i'], env, 300)
        _run(['wine', 'reg', 'add', 'HKCU\\Software\\Wine\\Drivers',
              '/v', 'Graphics', '/d', 'null', '/f'], env, 60)
        _run(['wineserver', '-w'], env, 60)
        os.makedirs(os.path.join(prefix, 'drive_c', 'ATMISP7'))
        for name in VENDOR_FILES:
            shutil.copy(os.path.join(source, name), os.path.join(prefix, 'drive_c', 'ATMISP7'))
        with open(ready, 'w') as f:
            f.write(source)
    driver = os.path.join(prefix, 'drive_c', 'atmisp_drive.exe')
    if not os.path.exists(driver) or os.path.getmtime(driver) < os.path.getmtime(DRIVER_SOURCE):
        subprocess.run(['i686-w64-mingw32-gcc', '-O1', '-o', driver, DRIVER_SOURCE, '-luser32'],
                       check=True)
    return env


@contextlib.contextmanager
def _prefix():
    """A wine prefix of our own, locked while in use: one run of the vendor software per prefix
    at a time, any number of prefixes at once (threads or processes)."""
    os.makedirs(prefixes_dir(), exist_ok=True)
    while True:
        for n in range(64):
            lock = open(os.path.join(prefixes_dir(), f"{n}.lock"), 'w')
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock.close()
                continue
            try:
                yield os.path.join(prefixes_dir(), str(n))
            finally:
                lock.close()
            return
        time.sleep(1)


def device_of(jed_path):
    with open(jed_path, 'rb') as f:
        match = re.search(rb'\*\s*QF\s*(\d+)', b'*' + f.read())
    if not match or int(match.group(1)) not in DEVICE_BY_QF:
        raise SystemExit(f"{jed_path}: give the device (-d): no fuse count of a known device")
    return DEVICE_BY_QF[int(match.group(1))]


def convert(device, operation, jed_path, svf_path, *, revision='D', state_reset=True, tck=1):
    """Have the vendor software write the SVF file of `operation` on a one-device chain of
    `device` (with the JED file, where the operation takes one). Returns (ok, transcript): ok
    when it wrote a file; the transcript is the driver's record of the message boxes and the
    software's log pane."""
    with _prefix() as prefix:
        env = _prepare(prefix)
        work = os.path.join(prefix, 'drive_c', 'work')
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        jed = ''
        if jed_path is not None:
            shutil.copy(jed_path, os.path.join(work, 'input.jed'))
            jed = 'C:\\work\\input.jed'
        # a chain file as the vendor software saves one: device count, port, calibration, then
        # per device its name, instruction register length, operation and JED file
        with open(os.path.join(work, 'chain.chn'), 'w', newline='') as f:
            f.write(f"1 4 1 0 \n\n{device}\n10\n{OPERATIONS[operation]}\n{jed}\n")
        _run(['wineserver', '-k'], env, 20)
        _run(['wine', 'C:\\atmisp_drive.exe', 'C:\\work\\chain.chn', 'C:\\work\\out.svf',
              revision, str(int(state_reset)), str(tck)], env, 120)
        _run(['wineserver', '-k'], env, 20)
        _run(['wineserver', '-w'], env, 20)
        log = os.path.join(work, 'out.svf.log')
        transcript = open(log, errors='replace').read() if os.path.exists(log) else ''
        out = os.path.join(work, 'out.svf')
        ok = os.path.exists(out) and os.path.getsize(out) > 0 and \
            not any(l.startswith(('MSGBOX', 'ERROR')) for l in transcript.splitlines())
        if ok:
            shutil.copy(out, svf_path)
        shutil.rmtree(work, ignore_errors=True)
        return ok, transcript


def list_controls():
    """The windows and controls of the running vendor software, as a window inspector shows
    them: one line per window, indented by depth: control ID, class, style, screen rectangle,
    caption, and the items of combo boxes."""
    with _prefix() as prefix:
        env = _prepare(prefix)
        out = os.path.join(prefix, 'drive_c', 'controls.txt')
        if os.path.exists(out):
            os.remove(out)
        _run(['wineserver', '-k'], env, 20)
        _run(['wine', 'C:\\atmisp_drive.exe', '--controls', 'C:\\controls.txt'], env, 60)
        _run(['wineserver', '-k'], env, 20)
        _run(['wineserver', '-w'], env, 20)
        return open(out, encoding='utf-8', errors='replace').read()


def arg_parser():
    parser = argparse.ArgumentParser(description=textwrap.dedent("""
    Write SVF files with the vendor programming software (Atmel ATMISP 7.3), run under wine
    without a display. Each JED file given is converted for a one-device chain, as one would by
    hand: a chain of the device with the JED file and the operation, "Write SVF file" selected,
    Run. The SVF file is written beside it (with .svf for .jed), or to --output. Needs a 32-bit
    wine, the MinGW cross compiler i686-w64-mingw32-gcc, and the vendor files listed in
    vendor/README.txt (in vendor/, or in the directory $ATMISP names).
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
        help='convert N files at a time (default: %(default)s)')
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
