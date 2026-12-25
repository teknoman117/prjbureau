"""Boundary scan of an ATF15xxAS over JTAG: read the pads, drive pins, read what the core
presents, and program a test's fuse map.

The boundary register (its length, the order and the kinds of its cells, the pin of each) and the
instructions are read from the vendor's BSDL file for the part and package (``bsdl/``); nothing
about a device is written down here. The adapter is reached through OpenOCD, which runs as a
separate process: this module talks to its Tcl server (port 6666) and can start it.

What a boundary cell captures and drives *on a chip* is not taken for granted: ``selftest``
(with the design of ``tests/bscan/selftest``) finds it out and prints it. Until that has been run
on a device, the names used here are those of the BSDL file and of IEEE 1149.1, and the readings
are called by where they come from in the register:

``pad``     the capture of a pin's input cell
``core``    the capture of a pin's output cell
``enable``  the capture of a pin's control cell

Nothing is sent to a chip to program it before ``checked_fuse_map`` has passed the fuse map.
"""

import os
import re
import sys
import json
import time
import socket
import argparse
import textwrap
import tempfile
import subprocess
import collections

from . import root_dir, database


__all__ = ['Bsdl', 'find_bsdl', 'OpenOCD', 'Chip', 'Refused', 'checked_fuse_map', 'program',
           'load_bench']


# ---- the BSDL file ----

Cell = collections.namedtuple('Cell', 'number kind port function safe control disable result')


class Bsdl:
    """What a BSDL file says: the entity, the package, the instructions and the boundary
    register."""

    def __init__(self, path):
        with open(path, errors='replace') as f:
            text = re.sub(r'--[^\n]*', '', f.read())
        self.path = path
        self.entity = re.search(r'\bentity\s+(\w+)\s+is', text, re.I).group(1)
        self.package = re.search(r'PHYSICAL_PIN_MAP\s*:\s*string\s*:=\s*"(\w+)"', text,
                                 re.I).group(1)

        def attribute(name):
            match = re.search(rf'attribute\s+{name}\s+of\s+\w+\s*:\s*entity\s+is\s*([^;]*);',
                              text, re.I)
            return match.group(1)
        def string(value):
            return ''.join(re.findall(r'"([^"]*)"', value))

        self.ir_length = int(attribute('INSTRUCTION_LENGTH'))
        self.instructions = {name: int(bits, 2) for name, bits in
                             re.findall(r'(\w+)\s*\(([01]+)\)', string(attribute('INSTRUCTION_OPCODE')))}
        self.idcode = string(attribute('IDCODE_REGISTER'))
        self.length = int(attribute('BOUNDARY_LENGTH'))
        self.cells = []
        for number, fields in re.findall(r'(\d+)\s*\(((?:[^()]|\([^()]*\))*)\)',
                                         string(attribute('BOUNDARY_REGISTER'))):
            fields = [field.strip() for field in fields.split(',')]
            kind, port, function, safe = fields[:4]
            control, disable, result = (fields[4:7] + [None, None, None])[:3]
            self.cells.append(Cell(int(number), kind, None if port == '*' else port,
                                   function.lower(), safe,
                                   None if control is None else int(control),
                                   None if disable is None else int(disable), result))
        self.cells.sort()
        assert [cell.number for cell in self.cells] == list(range(self.length)), path

        pin_map = re.search(r'constant\s+\w+\s*:\s*PIN_MAP_STRING\s*:=\s*([^;]*);', text, re.I)
        self.pin_of = {}
        for port, pin, pins in re.findall(r'(\w+)\s*:\s*(?:(\w+)|\(([^)]*)\))\s*,',
                                          string(pin_map.group(1)) + ','):
            if pin:
                self.pin_of[port] = pin
            else:
                # a vector: PORT(1) is its first pin
                for index, pin in enumerate(pins.split(','), start=1):
                    self.pin_of[f"{port}({index})"] = pin.strip()
        self.port_of = {pin: port for port, pin in self.pin_of.items()}

        # by pin: the cells of the pin
        self.input, self.output, self.enable, self.disable = {}, {}, {}, {}
        for cell in self.cells:
            if cell.port is None or cell.port not in self.pin_of:
                continue
            pin = self.pin_of[cell.port]
            if cell.function == 'input':
                self.input[pin] = cell.number
            elif cell.function.startswith('output'):
                self.output[pin] = cell.number
                self.enable[pin] = cell.control
                self.disable[pin] = cell.disable

    def vector(self, drive):
        """The contents of the boundary register that drive the pins of `drive` ({pin: level})
        and no other: every other control cell has its disabling value, every other cell its
        safe one (0 where the file says X). Bit n is cell n; cell 0 is nearest TDO."""
        value = 0
        for cell in self.cells:
            if cell.safe == '1':
                value |= 1 << cell.number
        for pin, cell in self.enable.items():
            value &= ~(1 << cell)
            value |= self.disable[pin] << cell
        for pin, level in drive.items():
            pin = str(pin)
            if pin not in self.output:
                raise ValueError(f"pin {pin} has no output cell in {self.path}")
            value &= ~((1 << self.output[pin]) | (1 << self.enable[pin]))
            value |= (level & 1) << self.output[pin]
            value |= (1 - self.disable[pin]) << self.enable[pin]
        return value

    def readings(self, captured):
        """{pin: {'pad': level, 'core': level, 'enable': 0 or 1}} from what a scan captured.
        'enable' is 1 where the control cell does not have its disabling value."""
        out = {}
        for pin, cell in self.input.items():
            out[pin] = {'pad': (captured >> cell) & 1}
        for pin, cell in self.output.items():
            out.setdefault(pin, {})['core'] = (captured >> cell) & 1
            out[pin]['enable'] = ((captured >> self.enable[pin]) & 1) ^ self.disable[pin]
        return out


def find_bsdl(device_name, package):
    """The BSDL file of bsdl/ for a part (a name of `idcodes`, e.g. ATF1508ASV) and a package
    (as in the database, e.g. PLCC84)."""
    readme = {}
    for path in sorted(os.listdir(os.path.join(root_dir, 'bsdl'))):
        if not path.lower().endswith('.bsd'):
            continue
        bsdl = Bsdl(os.path.join(root_dir, 'bsdl', path))
        readme[bsdl.entity.upper(), bsdl.package.upper()] = bsdl
    part = device_name[len('ATF'):].upper()
    for candidate in (part, part.rstrip('L')):      # the L parts have the files of those without
        for (entity, entity_package), bsdl in readme.items():
            if entity.split('_')[0] == 'F' + candidate and entity_package == package.upper():
                return bsdl
    raise ValueError(f"no BSDL file for {device_name} in {package}")


# ---- OpenOCD ----

class OpenOCDError(Exception):
    pass


class VerifyError(OpenOCDError):
    """A programming whose read-back was not what was written: `read`, `want` and `mask` of the
    first word that differed, as OpenOCD's log has them (bit n of a number is bit n of the
    word)."""
    def __init__(self, message, read, want, mask):
        super().__init__(message)
        self.read, self.want, self.mask = read, want, mask


class OpenOCD:
    """A connection to the Tcl server of an OpenOCD process."""

    def __init__(self, host='localhost', port=6666, process=None, timeout=60):
        self.process = process
        self.socket = socket.create_connection((host, port), timeout=timeout)

    @classmethod
    def start(cls, bench, idcode, ir_length, port=6666):
        """Start OpenOCD for the adapter of `bench` (tests/bscan/bench.json) and one tap
        `cpld.tap`, and connect to it."""
        # OpenOCD writes the result of every command to its log as well: the log goes to a file
        # (a pipe that nobody reads fills up, and OpenOCD then stops)
        log = tempfile.NamedTemporaryFile('w+')
        process = subprocess.Popen(
            ['openocd', *sum((['-f', name] for name in bench['openocd']['config']), []),
             '-c', f"adapter speed {bench['openocd']['speed_khz']}",
             '-c', 'transport select jtag',
             '-c', f"jtag newtap cpld tap -irlen {ir_length} -expected-id 0x{idcode:08x}",
             '-c', f"tcl_port {port}", '-c', 'init'],
            stdout=subprocess.DEVNULL, stderr=log, text=True)
        deadline = time.time() + 15
        while True:
            if process.poll() is not None:
                log.seek(0)
                raise OpenOCDError("OpenOCD ended: " + log.read().strip())
            try:
                connection = cls(port=port, process=process)
                connection.log = log
                return connection
            except OSError:
                if time.time() > deadline:
                    process.terminate()
                    raise OpenOCDError("OpenOCD does not answer on its Tcl port")
                time.sleep(0.1)

    def command(self, text):
        """Run a Tcl command; its result, or OpenOCDError with its message."""
        self.socket.sendall(f"list [catch {{{text}}} result] $result".encode() + b'\x1a')
        reply = b''
        while not reply.endswith(b'\x1a'):
            chunk = self.socket.recv(65536)
            if not chunk:
                raise OpenOCDError("OpenOCD closed the connection")
            reply += chunk
        status, _, result = reply[:-1].decode(errors='replace').partition(' ')
        if result.startswith('{') and result.endswith('}'):
            result = result[1:-1]
        if status != '0':
            raise OpenOCDError(f"{text.split()[0]}: {result}")
        return result

    def log_since(self, mark=None):
        """(what OpenOCD has logged since `mark`, the next mark): for the errors that a command's
        result does not carry. Empty for an OpenOCD that this object did not start."""
        log = getattr(self, 'log', None)
        if log is None:
            return '', None
        with open(log.name, 'rb') as f:         # not through the handle that OpenOCD writes to
            f.seek(mark or 0)
            text = f.read()
            return text.decode(errors='replace'), f.tell()

    def close(self):
        """Close the connection, and end the OpenOCD process if this object started it."""
        try:
            if self.process is not None:
                try:
                    self.command('shutdown')
                except (OpenOCDError, OSError):
                    pass
        finally:
            self.socket.close()
            if self.process is not None:
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()


# ---- the chip ----

class Chip:
    """The boundary register of one device on the chain.

    `sample()` reads without disturbing the device. `drive()` takes the pins over (EXTEST):
    the pins given are driven to their levels and every other pin is released, until
    `release()`. `read()` reads while the pins are taken over."""

    def __init__(self, openocd, bsdl, tap='cpld.tap', forbidden=(), shared=(), pico=None):
        self.openocd, self.bsdl, self.tap = openocd, bsdl, tap
        self.driven = None          # {pin: level} while the pins are taken over
        # the pins that the bench does not let the boundary register drive (bench.json)
        self.forbidden = {str(pin) for pin in forbidden}
        # the pins that are wired to the bench's Pico, and the Pico (util.benchpico.Pico), if
        # it is there: the boundary register drives such a pin only while the Pico does not
        self.shared = {str(pin) for pin in shared}
        self.pico = pico

    def _allowed(self, levels, allow=()):
        wanted = {str(pin) for pin, level in levels.items() if level is not None} \
            - {str(pin) for pin in allow}
        for pin in sorted(wanted & self.forbidden, key=int):
            raise Refused(f"pin {pin} is not to be driven on this bench")
        shared = sorted(wanted & self.shared, key=int)
        if shared:
            # The boundary register drives a pin that is wired to the bench's Pico only while
            # the Pico is released: all of it, by its firmware's word, asked each time (the
            # firmware lets go by itself, so what this side remembers is not what it does).
            if self.pico is None:
                raise Refused(f"pin {', '.join(shared)}: wired to the bench's Pico, which is "
                              f"not known to be released (no Pico was given)")
            held = self.pico.held()
            if held:
                raise Refused(f"pin {', '.join(shared)}: wired to the bench's Pico, which is "
                              f"not released (it holds pin {', '.join(sorted(held, key=int))})")

    def _instruction(self, name):
        self.openocd.command(f"irscan {self.tap} 0x{self.bsdl.instructions[name]:x}")

    def _scan(self, vector):
        digits = (self.bsdl.length + 3) // 4
        captured = self.openocd.command(
            f"drscan {self.tap} {self.bsdl.length} 0x{vector:0{digits}x}")
        return int(captured.strip(), 16)

    def sample(self):
        """The readings of every pin, with the device running (SAMPLE). The register is loaded
        with the vector that drives nothing."""
        assert self.driven is None, "the pins are taken over: release() first"
        self._instruction('SAMPLE')
        return self.bsdl.readings(self._scan(self.bsdl.vector({})))

    def drive(self, levels={}, _allow=(), **more):
        """Take the pins over, or change what is driven: the pins of `levels` ({pin: level})
        are driven, in addition to those driven already; a level of None releases a pin."""
        levels = {str(pin): level for pin, level in {**levels, **more}.items()}
        self._allowed(levels, _allow)
        driven = dict(self.driven or {})
        for pin, level in levels.items():
            if level is None:
                driven.pop(pin, None)
            else:
                driven[pin] = level
        vector = self.bsdl.vector(driven)
        if self.driven is None:
            # load the register before the instruction puts it on the pins
            self._instruction('SAMPLE')
            self._scan(vector)
            self._instruction('EXTEST')
        else:
            self._scan(vector)
        self.driven = driven

    def pulse(self, pin, level=1):
        """Drive a pin to `level` and back."""
        self.drive({pin: level})
        self.drive({pin: 1 - level})

    def read(self):
        """The readings of every pin while the pins are taken over (what is driven stays)."""
        assert self.driven is not None, "drive() first"
        return self.bsdl.readings(self._scan(self.bsdl.vector(self.driven)))

    def sequence(self, states):
        """Drive one state after another ({pin: level} each: exactly these pins are driven, every
        other pin is released) and return the readings of every pin in each: one scan a state,
        since the scan that brings the next state captures the pins as the last one left them."""
        states = [{str(pin): level for pin, level in state.items()} for state in states]
        for state in states:
            self._allowed(state)
        if not states:
            return []
        if self.driven is not None:
            self.drive({pin: None for pin in self.driven})
        self.drive(states[0])
        readings = []
        for state in states[1:]:
            readings.append(self.bsdl.readings(self._scan(self.bsdl.vector(state))))
            self.driven = state
        readings.append(self.read())
        return readings

    def release(self):
        """Give the pins back to the device (the register is loaded with the vector that drives
        nothing, then BYPASS)."""
        if self.driven is not None:
            self._scan(self.bsdl.vector({}))
        self._instruction('BYPASS')
        self.driven = None


# ---- programming, and the guard before it ----

class Refused(Exception):
    """A fuse map that this tool does not program."""


def load_bench(path=None):
    with open(path or os.path.join(root_dir, 'tests', 'bscan', 'bench.json')) as f:
        return json.load(f)


def checked_fuse_map(path, bench):
    """The fuses of the JED file `path`, if it may be programmed on the bench; Refused if not.

    It may if it is a file of tests/bscan/ (nothing else is ever programmed: not the patterns of
    tests/atmisp/, not what a fuzzer or the fitter left in work/), has the fuses of the bench's
    device, keeps the JTAG pins as JTAG pins, and leaves alone every pin that the bench says a
    design must not drive (those wired to something that may drive them, and the I/O end of every
    bridge)."""
    from .fuseconv import read_jed

    real = os.path.realpath(path)
    allowed = os.path.realpath(os.path.join(root_dir, 'tests', 'bscan'))
    if os.path.commonpath([real, allowed]) != allowed:
        raise Refused(f"{path}: only the fuse maps of tests/bscan/ are programmed")
    with open(real) as f:
        fuses, _ = read_jed(f)
    device = database.load()[bench['device']]
    if len(fuses) != device['ranges']['reserved'][1]:
        raise Refused(f"{path}: {len(fuses)} fuses, the {bench['device']} has "
                      f"{device['ranges']['reserved'][1]}")

    def value(option):
        number = sum(fuses[fuse] << n for n, fuse in enumerate(option['fuses']))
        return next((name for name, v in option['values'].items() if v == number), None)

    if value(device['config']['jtag_pin_func']) != 'jtag':
        raise Refused(f"{path}: it makes the JTAG pins user I/O (jtag_pin_func is not jtag)")
    quiet = {**bench['do_not_drive'],
             **{str(bridge['from']): f"bridge to pin {bridge['to']}" for bridge in bench['bridges']}}
    for pin in outputs_of(fuses, bench, quiet):
        raise Refused(f"{path}: it drives pin {pin} ({quiet[pin]})")
    return fuses


def outputs_of(fuses, bench, pins):
    """Those of `pins` whose output a fuse map can enable (oe_mux is not GND)."""
    device = database.load()[bench['device']]
    pin_of = device['pins'][bench['package']]
    wanted = {str(pin) for pin in pins}
    enabled = []
    for macrocell in device['macrocells'].values():
        pin = pin_of.get(macrocell['pad'])
        if pin in wanted:
            option = macrocell['oe_mux']
            if sum(fuses[fuse] << n for n, fuse in enumerate(option['fuses'])) \
                    != option['values']['GND']:
                enabled.append(pin)
    return sorted(enabled, key=int)


def program(openocd, path, bench, part=None, pico=None):
    """Program and verify the fuse map of `path` (the vendor software's sequence, as
    util.fuseconv writes it), after `checked_fuse_map`.

    The pins that are wired to the bench's Pico: with the Pico (`pico`, a util.benchpico.Pico)
    it is released first, and has to say that it drives nothing; without it a fuse map that
    can enable an output on one of those pins is refused."""
    from .device import AS_DEVICES
    from .fuseconv import write_svf

    fuses = checked_fuse_map(path, bench)       # before anything is sent
    if pico is not None:
        pico.release()                          # (an error if it still drives a pin)
    else:
        shared = outputs_of(fuses, bench, bench.get('pico', {}).get('gpio_of_pin', ()))
        if shared:
            raise Refused(f"{path}: it can drive pin {', '.join(shared)}, wired to the bench's "
                          f"Pico, which is not known to be released (no Pico was given)")
    device = AS_DEVICES[part or bench['part']]
    words = device.jed_to_svf(fuses)
    # the same check on what will be shifted: the cell of jtag_pin_func in its word
    address, bit = device.jed_to_svf_coords(device.jtag_pin_func_fuse)
    if words[address][bit] != 1:
        raise Refused(f"{path}: the programming data clears the JTAG cell")
    os.makedirs(os.path.join(root_dir, 'work'), exist_ok=True)
    with tempfile.NamedTemporaryFile('w', suffix='.svf', dir=os.path.join(root_dir, 'work'),
                                     delete=False, newline='') as f:
        write_svf(f, words, device, comment='', operation='program', flow='vendor')
    _, mark = openocd.log_since()
    try:
        openocd.command(f"svf -tap cpld.tap -quiet {f.name}")
    except OpenOCDError as error:
        # a word that does not read back as written: say which bits
        text, _ = openocd.log_since(mark)
        found = re.search(r"tdo check error.*?READ = 0x([0-9a-f]+).*?WANT = 0x([0-9a-f]+)"
                          r".*?MASK = 0x([0-9a-f]+)", text, re.S)
        if found:
            read, want, mask = (int(digits, 16) for digits in found.groups())
            raise VerifyError(f"{path}: a word read back {read:x} where {want:x} was written",
                              read, want, mask) from error
        raise
    finally:
        os.unlink(f.name)


# ---- the first session: what the cells do, and the bridges ----

def bridge_test(chip, bench):
    """Whether every bridge of the bench is there, one at a time: its I/O pin is driven to 0, 1
    and 0, each for the time of one reading, and both its own pad and the dedicated pin's input
    cell have to read that level. At the first reading that does not (the wire is missing, or
    something else drives the node), the pin is released at once and the bridge is not tried
    again. [(bridge, ok, readings)], a reading being (level driven, pad of the I/O pin, pad of
    the dedicated pin)."""
    results = []
    for bridge in bench['bridges']:
        source, target, seen, ok = str(bridge['from']), str(bridge['to']), [], True
        for level in (0, 1, 0):
            chip.drive({source: level})
            readings = chip.read()
            seen.append((level, readings[source]['pad'], readings[target]['pad']))
            if seen[-1] != (level, level, level):
                ok = False
                break
        chip.release()
        results.append((bridge, ok, seen))
    return results


def pin_probe(chip, pin):
    """Whether anything but the boundary register drives a pin at this moment: the pin is
    driven to 0 and to 1, one scan each, and its own input cell is read. (level driven, level
    read) for each; it stops at the first level that does not read back (something else
    drives the pin: no second try). The pin is released at once either way. For a pin that the
    bench does not let a case drive: this is the one place that drives it, on purpose."""
    pin = str(pin)
    assert chip.driven is None, "the pins are taken over: release() first"
    seen = []
    try:
        for level in (0, 1):
            chip.drive({pin: level}, _allow=(pin,))
            read = chip.read()[pin]['pad']
            seen.append((level, read))
            if read != level:
                break
    finally:
        chip.release()
    return seen


def selftest(chip, bench):
    """What the boundary cells capture and drive on the chip, with the design of
    tests/bscan/selftest programmed (see its case.py for the pins). Returns the lines of a
    report; the caller prints them."""
    with open(os.path.join(root_dir, 'tests', 'bscan', 'selftest', 'pins.json')) as f:
        pins = json.load(f)
    high, low, loop_in, loop_out, off = (str(pins[name]) for name in
                                         ('high', 'low', 'loop_in', 'loop_out', 'off'))
    lines = []
    def show(title, readings):
        lines.append(title)
        for name, pin in (('high', high), ('low', low), ('loop_in', loop_in),
                          ('loop_out', loop_out), ('off', off)):
            lines.append(f"  {name:9s} pin {pin:>2s}: " +
                         ' '.join(f"{key}={value}" for key, value in readings[pin].items()))

    show("SAMPLE, the design running (high and low are outputs at 1 and 0, loop_out = loop_in, "
         "off is an output that is never enabled):", chip.sample())
    chip.drive({})
    show("EXTEST, nothing driven:", chip.read())
    for level in (1, 0):
        chip.drive({loop_in: level})
        show(f"EXTEST, loop_in driven to {level} (does loop_out's core reading follow? does "
             f"loop_in's pad reading?):", chip.read())
    chip.drive({loop_in: None})
    for level in (1, 0):
        chip.drive({off: level})
        show(f"EXTEST, the pin of the disabled output driven to {level} (does its pad reading "
             f"follow?):", chip.read())
    chip.release()
    show("SAMPLE again, after release:", chip.sample())
    return lines


def arg_parser():
    parser = argparse.ArgumentParser(description=textwrap.dedent("""
    Boundary scan of the device on the bench (tests/bscan/bench.json), through OpenOCD, which is
    started for the command and ended after it (or, with --running, one that runs already).
    sample: read every pin. bridges: check the bridges of the bench. selftest: program the design
    of tests/bscan/selftest and print what the boundary cells capture and drive. program: program
    a fuse map of tests/bscan/ (anything else, and anything that would disable the JTAG pins, is
    refused before OpenOCD is started). The cases are run with python3 -m util.bscancase.
    """))
    parser.add_argument('command', choices=('sample', 'bridges', 'selftest', 'program', 'check'))
    parser.add_argument('jed', nargs='?', help='the fuse map (program, check)')
    parser.add_argument('--running', action='store_true',
                        help='use the OpenOCD that is running (Tcl port 6666)')
    return parser


def connect(bench, running=False, pico=None):
    bsdl = find_bsdl(bench['part'], bench['package'])
    idcode = database.load()[bench['device']]['idcodes'][bench['part']]
    idcode = int(idcode['value'], 16) & int(idcode['mask'], 16)
    openocd = OpenOCD() if running else OpenOCD.start(bench, idcode, bsdl.ir_length)
    return openocd, Chip(openocd, bsdl, forbidden=bench['do_not_drive'],
                         shared=bench.get('pico', {}).get('gpio_of_pin', ()), pico=pico)


def main():
    args = arg_parser().parse_args()
    bench = load_bench()
    if args.command in ('program', 'check'):
        if args.jed is None:
            raise SystemExit("give the fuse map")
        try:
            checked_fuse_map(args.jed, bench)
        except Refused as refused:
            raise SystemExit(f"refused: {refused}")
        if args.command == 'check':
            print(f"{args.jed}: may be programmed")
            return
    elif args.command == 'selftest':
        checked_fuse_map(os.path.join(root_dir, 'tests', 'bscan', 'selftest', 'design.jed'),
                         bench)
    openocd, chip = connect(bench, args.running)
    try:
        if args.command == 'sample':
            for pin, reading in sorted(chip.sample().items(), key=lambda item: int(item[0])):
                print(f"pin {pin:>2s}: " + ' '.join(f"{k}={v}" for k, v in reading.items()))
        elif args.command == 'bridges':
            failed = 0
            for bridge, ok, seen in bridge_test(chip, bench):
                print(f"bridge pin {bridge['from']} -> pin {bridge['to']} ({bridge['for']}): "
                      f"{'there' if ok else 'MISSING OR WRONG'}; (driven, pin {bridge['from']}, "
                      f"pin {bridge['to']}) read {seen}")
                failed += not ok
            raise SystemExit(1 if failed else 0)
        elif args.command == 'selftest':
            program(openocd, os.path.join(root_dir, 'tests', 'bscan', 'selftest', 'design.jed'),
                    bench)
            print('\n'.join(selftest(chip, bench)))
        else:
            program(openocd, args.jed, bench)
            print(f"{args.jed}: programmed and verified")
    finally:
        try:
            chip.release()
        finally:
            openocd.close()


if __name__ == '__main__':
    main()
