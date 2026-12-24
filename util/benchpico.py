"""The Raspberry Pi Pico of the boundary-scan bench, as the cases use it: an outside driver for
twelve pins of the CPLD (tests/bscan/bench.json: `pico`), commanded over its USB serial port.
Its firmware is tests/bscan/pico (the README there says how to build and flash it); this module
finds the board by what the firmware says it is and refuses anything else.

    python3 -m util.benchpico             find the board and print what it answers to `id`
    python3 -m util.benchpico read        the levels on the twelve pins

A pin is named by its number on the CPLD's package, as everywhere in tests/bscan; the firmware
is told the GPIO that bench.json has for it. Nothing is driven after `release()`, after the
port is closed, and ten seconds after the last command (the firmware sees to the last two).

The Pico drives a pin only if nothing on the chip's side does: `attach` gives this module the
design that the chip holds and the boundary-scan Chip, and `drive`, `clock` and `pulses` refuse
a pin whose output the design enables or that the boundary register is driving.
"""

import os
import glob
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
            return
        self._free(pin)
        self.command(f"out {self.gpio(pin)} {int(bool(level))}")
        self.driven.add(str(pin))

    def read(self):
        """{pin: level} of the twelve pins, as the Pico sees them."""
        levels = self.command('read')
        by_gpio = {8 + index: int(digit) for index, digit in enumerate(levels)}
        return {pin: by_gpio[gpio] for pin, gpio in self.gpio_of_pin.items()}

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
        """Every pin an input, nothing running."""
        self.command('release')
        self.driven.clear()

    def close(self):
        try:
            self.release()
        finally:
            self.port.close()


class Port:
    """A serial port, raw, with a time limit on reading a line (the standard library only)."""

    def __init__(self, path, timeout=3.0):
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY)
        settings = termios.tcgetattr(self.fd)
        settings[0] = settings[1] = settings[3] = 0             # raw: no translation, no echo
        settings[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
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


def find(bench=None, paths=None):
    """The bench's Pico: the first serial port that answers `id` as its firmware does."""
    bench = bench or bscan.load_bench()
    seen = []
    for path in paths if paths is not None else sorted(glob.glob('/dev/ttyACM*')):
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

    def __init__(self, identity='prjbureau-bench-pico 1'):
        self.identity, self.levels, self.outputs, self.clocks = identity, {}, {}, {}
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
        try:
            name, numbers = words[0], [int(word) for word in words[1:]]
        except (IndexError, ValueError):
            return 'err not a command'
        if numbers and name != 'id' and not 8 <= numbers[0] <= 19:
            return 'err not a pin that is wired to the CPLD (GPIO8 to GPIO19)'
        if name == 'id' and not numbers:
            return f"ok {self.identity}"
        if name == 'in' and len(numbers) == 1:
            self.outputs.pop(numbers[0], None)
            self.clocks.pop(numbers[0], None)
            return 'ok'
        if name == 'out' and len(numbers) == 2 and numbers[1] in (0, 1):
            self.clocks.pop(numbers[0], None)
            self.outputs[numbers[0]] = numbers[1]
            return 'ok'
        if name == 'read' and not numbers:
            return 'ok ' + ''.join(str(self.outputs.get(gpio, self.levels.get(gpio, 0)))
                                   for gpio in range(8, 20))
        if name == 'clock' and len(numbers) == 2 and numbers[1] > 0:
            self.outputs.pop(numbers[0], None)
            self.clocks[numbers[0]] = numbers[1]
            return f"ok {numbers[1]}"
        if name == 'pulses' and len(numbers) == 3 and numbers[1] > 0 and numbers[2] > 0:
            self.clocks.pop(numbers[0], None)
            self.outputs[numbers[0]] = 0
            return f"ok {numbers[2]}"
        if name == 'count' and len(numbers) == 2 and 0 < numbers[1] <= 1_000_000:
            return f"ok {self.clocks.get(numbers[0], 0) * numbers[1] // 1_000_000}"
        if name == 'release' and not numbers:
            self.outputs.clear()
            self.clocks.clear()
            return 'ok'
        return 'err unknown command'


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', nargs='?', choices=('id', 'read'), default='id')
    args = parser.parse_args()
    try:
        pico = find()
    except NotThere as problem:
        raise SystemExit(str(problem))
    try:
        if args.command == 'id':
            print(pico.bench['pico']['identity'])
        else:
            for pin, level in sorted(pico.read().items(), key=lambda item: int(item[0])):
                print(f"pin {pin:>2} (GPIO{pico.gpio(pin)}): {level}")
    finally:
        pico.close()


if __name__ == '__main__':
    main()
