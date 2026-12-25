"""The Raspberry Pi Pico of the boundary-scan bench, as the cases use it: an outside driver for
twelve pins of the CPLD (tests/bscan/bench.json: `pico`), commanded over its USB serial port.
Its firmware is tests/bscan/pico (the README there says how to build and flash it); this module
finds the board by what the firmware says it is and refuses anything else.

    python3 -m util.benchpico             find the board and print what it answers to `id`
    python3 -m util.benchpico read        the levels on the twelve pins
    python3 -m util.benchpico check       on the bench: the wiring pin by pin, both ways, and
                                          the idle rule (the chip on tests/bscan/base.jed);
                                          then `clock`, `pulses` and `count` against the
                                          counter of tests/bscan/pico_clock, and their limits

A pin is named by its number on the CPLD's package, as everywhere in tests/bscan; the firmware
is told the GPIO that bench.json has for it. Nothing is driven after `release()`, after the
port is closed, and ten seconds after the last command (the firmware sees to the last two).

The Pico drives a pin only if nothing on the chip's side does: `attach` gives this module the
design that the chip holds and the boundary-scan Chip, and `drive`, `pull`, `clock` and `pulses`
refuse a pin whose output the design enables or that the boundary register is driving. The
other way round is util.bscan's: the boundary register drives one of these pins, and a design
that can drive one is programmed, only while the Pico is released (`held()` is empty: the
firmware's own word).
"""

import os
import glob
import time
import select
import termios
import argparse

from . import bscan


class NotThere(Exception):
    """No serial port answers as the bench's Pico."""


class Pico:
    def __init__(self, port, bench=None):
        """`port`: a file-like object with write(bytes) and readline() -> bytes (a serial port
        opened by `open_port`, or a stand-in)."""
        self.port = port
        self.bench = bench or bscan.load_bench()
        self.gpio_of_pin = {str(pin): gpio for pin, gpio in self.bench['pico']['gpio_of_pin'].items()}
        self.design = self.chip = None
        self.driven = set()         # the pins that the Pico drives now
        self.pulled = {}            # {pin: 'up' or 'down'} of the pins that it pulls
        identity = self.command('id')
        if identity != self.bench['pico']['identity']:
            raise NotThere(f"the board says it is {identity!r}, not "
                           f"{self.bench['pico']['identity']!r}")

    # -- the line protocol --
    def command(self, line):
        """Send one command; what follows `ok` in the answer. An `err` answer is an error."""
        self.port.write(line.encode() + b'\n')
        answer = self.port.readline().decode(errors='replace').strip()
        if answer == 'ok':
            return ''
        if answer.startswith('ok '):
            return answer[3:]
        raise RuntimeError(f"{line!r}: the board answered {answer!r}")

    def gpio(self, pin):
        try:
            return self.gpio_of_pin[str(pin)]
        except KeyError:
            raise bscan.Refused(f"pin {pin} is not wired to the Pico") from None

    # -- the guard --
    def attach(self, design, chip):
        """The design that the chip holds (a bscancase.Design) and the Chip that drives its
        boundary register: what `drive`, `clock` and `pulses` check a pin against."""
        self.design, self.chip = design, chip

    def _free(self, pin):
        pin = str(pin)
        if self.design is None or self.chip is None:
            raise bscan.Refused("the Pico drives nothing before attach(design, chip): it has to "
                                "know what the chip's side drives")
        macrocell = self.design.device['macrocells'][self.design.mc(pin)]
        if self.design._get(macrocell['oe_mux']) != 'GND':
            raise bscan.Refused(f"pin {pin}: the design can enable its output there")
        if pin in (self.chip.driven or {}):
            raise bscan.Refused(f"pin {pin}: the boundary register is driving it")

    # -- what the cases use --
    def drive(self, pin, level):
        """Drive a pin to 0 or 1; None makes it an input again."""
        if level is None:
            self.command(f"in {self.gpio(pin)}")
            self.driven.discard(str(pin))
            self.pulled.pop(str(pin), None)
            return
        self._free(pin)
        self.command(f"out {self.gpio(pin)} {int(bool(level))}")
        self.driven.add(str(pin))
        self.pulled.pop(str(pin), None)

    def pull(self, pin, direction):
        """Make a pin an input with the RP2040's pull-up ('up') or pull-down ('down'): a load
        of some tens of kilohms on the pin, not a driver. None: an input without a pull."""
        if direction is None:
            return self.drive(pin, None)
        if direction not in ('up', 'down'):
            raise ValueError(f"a pull is 'up' or 'down', not {direction!r}")
        self._free(pin)
        self.command(f"pull {self.gpio(pin)} {direction}")
        self.driven.discard(str(pin))
        self.pulled[str(pin)] = direction

    def _per_pin(self, command):
        by_gpio = dict(enumerate(self.command(command), start=8))
        return {pin: by_gpio[gpio] for pin, gpio in self.gpio_of_pin.items()}

    def read(self):
        """{pin: level} of the twelve pins, as the Pico sees them."""
        return {pin: int(digit) for pin, digit in self._per_pin('read').items()}

    def state(self):
        """{pin: use} as the firmware says: 'i' an input without a pull, 'u' and 'd' an input
        pulled up or down, 'o' an output, 'g' a clock or pulses."""
        return self._per_pin('state')

    def held(self):
        """The pins that the firmware says are anything but inputs without a pull: its word,
        not this module's bookkeeping. Empty after `release`, and after the firmware has let go
        by itself: then the Pico is released."""
        state = self.state()
        self.driven = {pin for pin in self.driven if state[pin] in 'og'}
        self.pulled = {pin: pull for pin, pull in self.pulled.items() if state[pin] in 'ud'}
        return {pin for pin, use in state.items() if use != 'i'}

    def clock(self, pin, hz):
        """A clock on a pin until it is released; the frequency that it has."""
        self._free(pin)
        actual = int(self.command(f"clock {self.gpio(pin)} {int(hz)}"))
        self.driven.add(str(pin))
        return actual

    def pulses(self, pin, count, hz):
        """Exactly `count` pulses on a pin, which is driven low before and after; the
        frequency that they had."""
        self._free(pin)
        self.driven.add(str(pin))
        return int(self.command(f"pulses {self.gpio(pin)} {int(count)} {int(hz)}"))

    def count(self, pin, microseconds):
        """The rising edges on a pin in a window."""
        return int(self.command(f"count {self.gpio(pin)} {int(microseconds)}"))

    def release(self):
        """Every pin an input, nothing running: asked of the firmware, and confirmed by it."""
        self.command('release')
        self.driven.clear()
        self.pulled.clear()
        still = self.held()
        if still:
            raise RuntimeError(f"after `release` the Pico still holds pin "
                               f"{', '.join(sorted(still, key=int))}")

    def close(self):
        try:
            self.release()
        finally:
            self.port.close()


class Port:
    """A serial port, raw, with a time limit on reading a line (the standard library only).
    Closing it drops DTR (HUPCL), which is what the firmware takes for the host going away:
    also when this process ends without closing it."""

    def __init__(self, path, timeout=3.0):
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY)
        settings = termios.tcgetattr(self.fd)
        settings[0] = settings[1] = settings[3] = 0             # raw: no translation, no echo
        settings[2] = termios.CS8 | termios.CREAD | termios.CLOCAL | termios.HUPCL
        settings[6][termios.VMIN], settings[6][termios.VTIME] = 0, 0
        termios.tcsetattr(self.fd, termios.TCSANOW, settings)
        termios.tcflush(self.fd, termios.TCIOFLUSH)
        self.timeout = timeout

    def write(self, data):
        os.write(self.fd, data)

    def readline(self):
        line = b''
        while not line.endswith(b'\n'):
            ready, _, _ = select.select([self.fd], [], [], self.timeout)
            if not ready:
                break
            line += os.read(self.fd, 1)
        return line

    def close(self):
        os.close(self.fd)


USB_IDS = ('16c0', '27dd')         # what the firmware gives as its vendor and product


def usb_ids(path):
    """(vendor, product) of the USB device behind a serial port, where the system says (Linux:
    sysfs); None where it does not."""
    device = os.path.join('/sys/class/tty', os.path.basename(path), 'device', '..')
    try:
        with open(os.path.join(device, 'idVendor')) as vendor, \
                open(os.path.join(device, 'idProduct')) as product:
            return vendor.read().strip(), product.read().strip()
    except OSError:
        return None


def find(bench=None, paths=None):
    """The bench's Pico: the first serial port that answers `id` as its firmware does. A port
    that is known to be another USB device is not opened, and nothing is written to it."""
    bench = bench or bscan.load_bench()
    seen = []
    for path in paths if paths is not None else sorted(glob.glob('/dev/ttyACM*')):
        if usb_ids(path) not in (None, USB_IDS):
            seen.append(f"{path}: another USB device ({':'.join(usb_ids(path))})")
            continue
        try:
            port = Port(path)
        except OSError as problem:
            seen.append(f"{path}: {problem.strerror}")
            continue
        try:
            return Pico(port, bench)
        except (NotThere, RuntimeError, UnicodeError) as problem:
            port.close()
            seen.append(f"{path}: {problem}")
    raise NotThere("no serial port answers as the bench's Pico"
                   + (': ' + '; '.join(seen) if seen else ' (there is no /dev/ttyACM*: is the '
                      'firmware on the board? tests/bscan/pico/README.txt)'))


class StandIn:
    """What the firmware does with the commands, without a board: a port for `Pico` in the
    tests. `levels` ({gpio: level}) is what the pins read where the Pico does not drive."""

    def __init__(self, identity='prjbureau-bench-pico 3'):
        self.identity, self.levels, self.outputs, self.clocks = identity, {}, {}, {}
        self.pulls = {}
        self.log, self.answers, self.closed = [], [], False

    def write(self, data):
        for line in data.decode().splitlines():
            self.log.append(line)
            self.answers.append(self._answer(line.split()))

    def readline(self):
        return (self.answers.pop(0) + '\n').encode() if self.answers else b''

    def close(self):
        self.closed = True

    def _answer(self, words):
        pull = None
        if words[:1] == ['pull'] and len(words) == 3 and words[2] in ('up', 'down'):
            pull = words.pop()
        try:
            name, numbers = words[0], [int(word) for word in words[1:]]
        except (IndexError, ValueError):
            return 'err not a command'
        if numbers and name != 'id' and not 8 <= numbers[0] <= 19:
            return 'err not a pin that is wired to the CPLD (GPIO8 to GPIO19)'
        if name == 'id' and not numbers:
            return f"ok {self.identity}"
        if name in ('in', 'pull', 'out', 'clock', 'pulses') and numbers:
            for use in (self.outputs, self.clocks, self.pulls):     # the pin's use before
                use.pop(numbers[0], None)
        if name == 'in' and len(numbers) == 1:
            return 'ok'
        if name == 'pull' and len(numbers) == 1 and pull:
            self.pulls[numbers[0]] = pull
            return 'ok'
        if name == 'out' and len(numbers) == 2 and numbers[1] in (0, 1):
            self.outputs[numbers[0]] = numbers[1]
            return 'ok'
        if name == 'read' and not numbers:
            return 'ok ' + ''.join(str(self.outputs.get(gpio, self.levels.get(gpio, 0)))
                                   for gpio in range(8, 20))
        if name == 'state' and not numbers:
            return 'ok ' + ''.join('o' if gpio in self.outputs else 'g' if gpio in self.clocks
                                   else self.pulls.get(gpio, 'i')[0] for gpio in range(8, 20))
        if name == 'clock' and len(numbers) == 2 and numbers[1] > 0:
            self.clocks[numbers[0]] = numbers[1]
            return f"ok {numbers[1]}"
        if name == 'pulses' and len(numbers) == 3 and numbers[1] > 0 and numbers[2] > 0:
            self.outputs[numbers[0]] = 0
            return f"ok {numbers[2]}"
        if name == 'count' and len(numbers) == 2 and 0 < numbers[1] <= 1_000_000:
            return f"ok {self.clocks.get(numbers[0], 0) * numbers[1] // 1_000_000}"
        if name == 'release' and not numbers:
            self.outputs.clear()
            self.clocks.clear()
            self.pulls.clear()
            return 'ok'
        return 'err unknown command'


def board_check(pico, chip, bench, out=print, quiet_seconds=11):
    """With the chip holding tests/bscan/base.jed (which drives none of these pins): is the
    board wired as bench.json says, does each side read what the other drives, and does the
    Pico let go by itself? Prints what it sees; (whether all of it was as it has to be, the
    Pico to go on with: the port is closed and opened again on the way)."""
    from . import bscancase
    design = bscancase.Design(bench)
    pico.attach(design, chip)
    pins = sorted(pico.gpio_of_pin, key=int)
    good = True

    def followed(pin):
        """Whether a pin that the boundary register drives for one scan reads what is driven,
        there and at the Pico: nothing else drives it."""
        seen = []
        for level in (0, 1, 0):
            chip.drive({pin: level})
            seen.append((chip.read()[pin]['pad'], pico.read()[pin]))
        chip.release()
        return seen == [(0, 0), (1, 1), (0, 0)], seen

    out("the Pico drives a pin, SAMPLE reads the chip's pins (the pins that read 1; then 0):")
    for pin in pins:
        pico.drive(pin, 1)
        high = [p for p in pins if chip.sample()[p]['pad']]
        pico.drive(pin, 0)
        low = [p for p in pins if chip.sample()[p]['pad']]
        pico.drive(pin, None)
        ok = (high, low) == ([pin], [])
        good &= ok
        out(f"  GPIO{pico.gpio(pin)} at 1: pin {', '.join(high) or 'none'}; at 0: "
            f"{', '.join(low) or 'none'}   {'as wired' if ok else 'NOT AS bench.json HAS IT'}")
    out("the boundary register drives a pin for one scan (0, 1, 0), the Pico reads it:")
    for pin in pins:
        if pin in bench['do_not_drive']:
            out(f"  pin {pin}: not driven ({bench['do_not_drive'][pin]})")
            continue
        ok, seen = followed(pin)
        good &= ok
        out(f"  pin {pin}: (pad, GPIO{pico.gpio(pin)}) read {seen}   "
            f"{'follows' if ok else 'DOES NOT FOLLOW'}")
    probe = next(pin for pin in pins if pin not in bench['do_not_drive'])
    out(f"idle: pin {probe} driven to 1 by the Pico, then")
    pico.drive(probe, 1)
    held = chip.sample()[probe]['pad']
    pico.release()
    ok, seen = followed(probe)
    good &= ok and held == 1
    out(f"  `release`: read {held} while driven; then {seen}   {'let go' if ok else 'STILL DRIVEN'}")

    def let_go(what):
        """The firmware's word first; only if it says that it drives nothing is the pin moved
        from the chip's side, for one scan (a pin that is still driven would not follow)."""
        nonlocal good
        still = pico.held()
        if still:
            good = False
            out(f"  {what}: the firmware says it holds pin {', '.join(sorted(still))}   "
                f"STILL DRIVEN")
            return
        kept = chip.sample()[probe]['pad']
        chip.drive({probe: 0})
        back = chip.read()[probe]['pad']
        chip.release()
        good &= back == 0
        out(f"  {what}: the firmware says it holds nothing; the pin read {kept} (kept), and "
            f"driven to 0 for one scan it read {back}   {'let go' if back == 0 else 'STILL DRIVEN'}")

    pico.drive(probe, 1)
    pico.port.close()                           # no `release`: the firmware sees the port go
    time.sleep(0.5)
    pico = find(bench)
    chip.pico = pico
    pico.attach(design, chip)
    let_go("the port closed, and opened again half a second later")
    pico.drive(probe, 1)
    time.sleep(quiet_seconds)
    let_go(f"{quiet_seconds} s without a command")

    led = next(iter(bench['do_not_drive']))
    out(f"pin {led} ({bench['do_not_drive'][led]}) beside pin {probe}: driven by the Pico, then "
        f"let go; (chip, Pico) while driven, 0.3 s after, 5 s after:")
    for pin in (led, probe):
        for level in (1, 0):
            pico.drive(pin, level)
            driven = (chip.sample()[pin]['pad'], pico.read()[pin])
            pico.drive(pin, None)
            time.sleep(0.3)
            soon = (chip.sample()[pin]['pad'], pico.read()[pin])
            time.sleep(4.7)
            later = (chip.sample()[pin]['pad'], pico.read()[pin])
            good &= driven == (level, level)
            out(f"  pin {pin} at {level}: {driven}, {soon}, {later}")
    pico.release()
    return good, pico


# What `firmware_check` asks, and what the firmware's README says of its limits.
PULSES = [(1, 477), (1, 1_000), (1, 31_250_000), (2, 31_250_000), (3, 1_000), (255, 100_000),
          (256, 100_000), (1_000, 1_000_000), (77, 5_000_000), (100_001, 10_000_000),
          (200_003, 15_625_000), (500_007, 20_833_333), (1_000_005, 31_250_000)]
CLOCKS = [954, 10_000, 1_000_000, 5_000_000, 10_000_000, 12_500_000, 15_625_000, 17_857_143,
          20_833_333, 25_000_000, 31_250_000, 41_666_667, 50_000_000, 62_500_000]
COUNTED_TO = 41_666_667         # the fastest clock of CLOCKS whose every edge is counted
WINDOW = 100_000                # microseconds


def near(edges, hz, microseconds=WINDOW, divided=1):
    """Whether a count is what a clock of `hz` gives in the window, which the processor closes:
    to an edge at each end and five microseconds of the clock."""
    expected = hz * microseconds / 1_000_000 / divided
    return abs(edges - expected) <= 2 + hz * 5 / 1_000_000 / divided


def firmware_check(pico, chip, bench, out=print):
    """With the chip holding the design of tests/bscan/pico_clock (an eight-bit counter on
    pin 81, the third global clock, that the boundary register resets and reads; the complement
    of pin 81 on pin 12, half of the clock on pin 24, a sixteenth on pin 15): `pulses`, `clock`
    and `count`, each against the chip, and how far they go. Prints what it sees; whether all
    of it was as it has to be."""
    from . import bscancase
    module, _ = bscancase.load('pico_clock')
    pico.attach(bscancase.build('pico_clock', bench), chip)
    clock, good = str(module.CLOCK), True

    def counter():
        readings = chip.sample() if chip.driven is None else chip.read()
        return sum(readings[str(pin)]['core'] << bit for bit, pin in enumerate(module.BITS))

    def refused(command, *arguments):
        try:
            command(*arguments)
        except RuntimeError as problem:
            return str(problem).split('answered ')[-1]
        return None

    out(f"`pulses` on pin {clock}, counted by the chip's counter (read by the boundary "
        f"register):")
    for count, hz in PULSES:
        chip.drive({module.A: 0, module.R: 0})
        pico.drive(clock, 0)
        chip.pulse(module.R)
        before = counter()
        actual = pico.pulses(clock, count, hz)
        after = counter()
        ok = (before, after) == (0, count % 256)
        good &= ok
        out(f"  {count} at {actual} Hz: the counter {before} -> {after}   "
            f"{'every pulse' if ok else f'HAS TO BE {count % 256}'}")
    chip.release()
    pico.release()
    answer = refused(pico.pulses, clock, 1, 476)
    good &= answer is not None
    out(f"  1 at 476 Hz: {answer or 'NOT REFUSED'}")

    out(f"`clock` on pin {clock}, seen by SAMPLE on the pin and by the chip's counter:")
    answer = refused(pico.clock, clock, 953)
    good &= answer is not None
    out(f"  953 Hz: {answer or 'NOT REFUSED'}")
    actual = pico.clock(clock, 954)
    seen = ''.join(str(chip.sample()[clock]['pad']) for _ in range(24))
    first = counter()
    time.sleep(0.05)
    second = counter()
    ok = '0' in seen and '1' in seen and first != second
    good &= ok
    out(f"  {actual} Hz: pin {clock} in 24 samples {seen}; the counter {first}, then {second}   "
        f"{'edges' if ok else 'NO EDGES'}")
    pico.drive(clock, 0)
    pico.release()
    seen = ''.join(str(chip.sample()[clock]['pad']) for _ in range(12))
    first = counter()
    time.sleep(0.05)
    ok = seen == '0' * 12 and counter() == first
    good &= ok
    out(f"  released at 0: pin {clock} in 12 samples {seen}; the counter stands   "
        f"{'no edges' if ok else 'EDGES'}")

    # No edge but those asked for. The PIO block and the pin's output latch each keep the
    # level that they drove last, and a pin that changes hands takes up what its new owner
    # has: a clock stopped while high, or a 1 driven before, must not come back as an edge.
    out(f"`pulses` after a clock that was stopped where it was (the level it stopped at; the "
        f"counter after 1 pulse; reset, and after 1 more):")
    seen = []
    for n in range(12):
        pico.clock(clock, 1_000 + 37 * n)
        time.sleep(0.011 * (n + 1))
        pico.drive(clock, None)
        left = pico.read()[clock]
        chip.drive({module.A: 0, module.R: 0})
        pico.drive(clock, 0)
        chip.pulse(module.R)
        pico.pulses(clock, 1, 1_000)
        first = counter()
        chip.pulse(module.R)
        pico.pulses(clock, 1, 1_000)
        seen.append((left, first, counter()))
        chip.release()
    ok = all((first, second) == (1, 1) for _, first, second in seen)
    good &= ok
    out(f"  {' '.join(f'{left}:{first},{second}' for left, first, second in seen)}   "
        f"{'one edge each' if ok else 'AN EDGE TOO MANY'}")
    chip.drive({module.A: 0, module.R: 0})
    pico.drive(clock, 0)
    pico.drive(clock, 1)
    chip.pulse(module.R)
    pico.pulses(clock, 3, 1_000)
    first = counter()
    pico.drive(clock, 0)
    pico.drive(clock, None)
    pico.drive(clock, 0)
    second = counter()
    chip.release()
    pico.release()
    ok = (first, second) == (3, 3)
    good &= ok
    out(f"  the pin at 1 before 3 pulses, and driven to 0 after them: the counter {first}, then "
        f"{second}   {'three edges' if ok else 'NOT THREE'}")

    seen_clock, halved, sixteenth = (str(pin) for pin in
                                     (module.SEEN_CLOCK, module.SEEN_BIT0, module.SEEN_BIT3))
    out(f"`count`, 100 ms, of the Pico's own clock: on pin {clock} itself, on pin {seen_clock} "
        f"(through the chip), pin {halved} (the chip's counter: half), pin {sixteenth} (a "
        f"sixteenth)")
    for hz in CLOCKS:
        pico.drive(clock, 0)
        actual = pico.clock(clock, hz)
        edges = [pico.count(pin, WINDOW) for pin in (clock, seen_clock, halved, sixteenth)]
        pico.release()
        direct = near(edges[0], actual) and near(edges[1], actual)
        divided = near(edges[2], actual, divided=2) and near(edges[3], actual, divided=16)
        # up to COUNTED_TO every edge has to be counted; above, the chip still has to divide
        # (the sixteenth is slow enough to be counted), and the count is what it is
        ok = (direct and divided) if hz <= COUNTED_TO else near(edges[3], actual, divided=16)
        good &= ok
        out(f"  {actual:>8} Hz: {edges[0]:>7} {edges[1]:>7} {edges[2]:>7} {edges[3]:>7}   "
            + ('every edge' if direct and divided else
               'NOT EVERY EDGE' if hz <= COUNTED_TO else
               "not every edge on the fast pins; the chip's sixteenth is right" if ok else
               'THE SIXTEENTH IS WRONG'))
    for microseconds in (1_000, 10_000, 1_000_000):
        actual = pico.clock(clock, 1_000_000)
        edges = [pico.count(seen_clock, microseconds) for _ in range(3)]
        pico.release()
        ok = all(near(count, actual, microseconds) for count in edges)
        good &= ok
        out(f"  a window of {microseconds} us at {actual} Hz, pin {seen_clock}: {edges}   "
            f"{'right' if ok else 'WRONG'}")
    pico.drive(clock, 0)
    edges = [pico.count(pin, WINDOW) for pin in (clock, seen_clock, halved, sixteenth)]
    pico.release()
    good &= edges == [0, 0, 0, 0]
    out(f"  no clock: {edges}   {'no edges' if edges == [0, 0, 0, 0] else 'EDGES'}")
    return good


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', nargs='?', choices=('id', 'read', 'check'), default='id')
    args = parser.parse_args()
    try:
        pico = find()
    except NotThere as problem:
        raise SystemExit(str(problem))
    try:
        if args.command == 'id':
            print(pico.bench['pico']['identity'])
        elif args.command == 'check':
            from . import bscancase
            bench = pico.bench
            base = os.path.join(bscancase.cases_dir, 'base.jed')
            openocd, chip = bscan.connect(bench, pico=pico)
            try:
                bscan.program(openocd, base, bench, pico=pico)
                good, pico = board_check(pico, chip, bench)
                if good:
                    try:
                        bscan.program(openocd, os.path.join(bscancase.cases_dir, 'pico_clock',
                                                            'design.jed'), bench, pico=pico)
                        good = firmware_check(pico, chip, bench)
                    finally:
                        chip.release()
                        bscan.program(openocd, base, bench, pico=pico)
                        print("the chip holds tests/bscan/base.jed")
            finally:
                chip.release()
                openocd.close()
            print("the board is as bench.json has it, and the firmware does what it says"
                  if good else 'SOMETHING IS NOT AS IT HAS TO BE')
            if not good:
                raise SystemExit(1)
        else:
            for pin, level in sorted(pico.read().items(), key=lambda item: int(item[0])):
                print(f"pin {pin:>2} (GPIO{pico.gpio(pin)}): {level}")
    finally:
        pico.close()


if __name__ == '__main__':
    main()
