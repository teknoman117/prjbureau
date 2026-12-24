"""Questions put to a chip over boundary scan: the cases of tests/bscan/.

A directory of tests/bscan/ with a `case.py` holds one design and the questions asked of it.
`case.py` defines

``design(d)``   builds the fuse map, on a `Design`: the fitter's fit of tests/bscan/base.py,
                changed with the names of the database (macrocell options, product term
                crosspoints, interconnect and global muxes). Nothing but this repository's own
                tools is involved, so `design.jed` beside it is simply kept.
``CASES``       a list of `Case`: a question with two outcomes, `A` and `B`, and the steps that
                tell them apart.

A step is a tuple:

``('drive', {pin: level})``     the boundary register drives these pins from now on (None: no more)
``('pulse', pin)``              drive the pin to 1 and back to 0
``('release',)``                give the pins back to the device; the reads that follow sample it
``('check', {pin: value}, kind)``           a control: this has to be read whatever the answer is
``('read', {pin: {'A': v, 'B': v}}, kind)`` what each outcome reads: 0, 1, 'ANY' (it does not
                                            say) or 'SAME' (what this pin read last time)

`kind` says which reading of the pin is meant (util.bscan): 'core' (the default), 'pad' or
'enable'. A case PASSES if every control holds and the readings fit exactly one outcome, which
is reported; it FAILS if a control fails (the stimulus did not arrive, or the design is not
what it was meant to be), or if the readings fit neither outcome or both.

Until a case has been run on a chip it says nothing about one: see tests/bscan/README.txt.
"""

import os
import re
import sys
import json
import socket
import argparse
import textwrap
import threading
import importlib.util

from . import root_dir, database
from . import bscan


__all__ = ['Design', 'Case', 'load', 'run_design', 'StandIn']


cases_dir = os.path.join(root_dir, 'tests', 'bscan')


# ---- building a fuse map ----

class Design:
    """A fuse map made from tests/bscan/base.jed with the names of the database.

    Pins are package pins. `net(pin)` is the input signal of a pin's pad and `fb(pin)` the
    feedback signal of its macrocell, for product terms; a signal with `!` before it is its
    complement."""

    def __init__(self, bench=None):
        from .fuseconv import read_jed

        self.bench = bench or bscan.load_bench()
        self.device = database.load()[self.bench['device']]
        with open(os.path.join(cases_dir, 'base.jed')) as f:
            self.fuses, _ = read_jed(f)
        self.pinout = self.device['pins'][self.bench['package']]
        self.pad_of = {pin: pad for pad, pin in self.pinout.items()}
        self.macrocell_of = {macrocell['pad']: name
                             for name, macrocell in self.device['macrocells'].items()}
        # the fitter's macrocell for a combinatorial output, and for a pad it does not use
        self.output_options = self._options(self.mc(45))
        self.unused_options = self._options(self.mc(44))
        self.unused(45)
        for switch in self.device['switches'].values():
            self._set(switch['mux'], 'GND1')
        self.switches = {}          # block -> {net: switch}
        self.made = set()           # the macrocells that `macrocell` has made

    # names
    def mc(self, pin):
        return self.macrocell_of[self.pad_of[str(pin)]]

    def net(self, pin):
        return f"{self.pad_of[str(pin)]}_PAD"

    def fb(self, pin_or_macrocell):
        name = pin_or_macrocell if str(pin_or_macrocell).startswith('MC') \
            else self.mc(pin_or_macrocell)
        return f"{name}_FB"

    # fuses
    def _set(self, option, value):
        number = option['values'][value]
        for n, fuse in enumerate(option['fuses']):
            self.fuses[fuse] = (number >> n) & 1

    def _get(self, option):
        number = sum(self.fuses[fuse] << n for n, fuse in enumerate(option['fuses']))
        return next(name for name, value in option['values'].items() if value == number)

    def _options(self, macrocell_name):
        macrocell = self.device['macrocells'][macrocell_name]
        return {name: self._get(option) for name, option in macrocell.items()
                if isinstance(option, dict) and 'fuses' in option}

    def macrocell(self, pin_or_name, **options):
        """Make a macrocell what the fitter makes of a combinatorial output (tests/bscan/base.py),
        with `options` changed, and every product term of it off (all its fuses 0, as the
        fitter leaves a term it does not use). `term` then gives it terms."""
        name = pin_or_name if str(pin_or_name).startswith('MC') else self.mc(pin_or_name)
        macrocell = self.device['macrocells'][name]
        for option_name, value in self.output_options.items():
            if option_name in macrocell:
                self._set(macrocell[option_name], value)
        # the options asked for come last: some options share a fuse with another (xor_a_mux
        # with cas_mux, xor_invert with reset, o_mux with dfast_mux), and the fitter's value
        # of the other must not undo them
        for option_name, value in options.items():
            assert option_name in macrocell, f"{name} has no option {option_name}"
            self._set(macrocell[option_name], value)
        for option_name, value in options.items():
            assert self._get(macrocell[option_name]) == value, \
                   f"{name}: {option_name} = {value} is undone by another option asked for"
        for first, last in macrocell['pterm_ranges'].values():
            self.fuses[first:last] = 0
        self.made.add(name)
        return name

    def fill(self, signal, keep=()):
        """Give every macrocell that the design has not made the one term `signal`, its output
        off: its feedback is then the complement of the signal, where the fitter's unused
        macrocell has a constant. Left as they are: the macrocells of `keep`, those of the
        JTAG pins, and those of the pins that start a bridge. The names of the macrocells
        filled."""
        specials = self.device['specials']
        left = {self.macrocell_of[specials[name]] for name in ('TDI', 'TMS', 'TCK', 'TDO')}
        left |= {self.mc(bridge['from']) for bridge in self.bench['bridges']}
        filled = []
        for name, macrocell in self.device['macrocells'].items():
            if name in self.made or name in left or name in keep:
                continue
            self.macrocell(name, **({'oe_mux': 'GND'} if 'oe_mux' in macrocell else {}))
            self.term(name, 'PT1', signal)
            filled.append(name)
        return filled

    def show(self, source, pin):
        """Show the feedback of a macrocell on the pad of another one, where the first has no
        pin that a design may drive: the macrocell of `pin` has that feedback as its only term
        and xor_invert on, so that its pad is the feedback itself (not its complement, which
        `macrocell` alone would show). The name of the showing macrocell."""
        name = self.macrocell(pin, xor_invert='on')
        self.term(name, 'PT1', self.fb(source))
        return name

    def unused(self, pin_or_name):
        """Make a macrocell what the fitter makes of one it does not use."""
        name = pin_or_name if str(pin_or_name).startswith('MC') else self.mc(pin_or_name)
        macrocell = self.device['macrocells'][name]
        for option_name, value in self.unused_options.items():
            if option_name in macrocell:
                self._set(macrocell[option_name], value)
        for first, last in macrocell['pterm_ranges'].values():
            self.fuses[first:last] = 0
        return name

    def line(self, block_name, index, value=None, position=None):
        """Take line `index` of a block (its switch, in the block's order) out of the lines
        that `term` routes signals on, and make it select `value` (a name of its mux: 'GND0',
        'GND1', a signal) or the fuse at `position` of its mux, whether that has a name or not.
        The name of the switch: `term` takes it as a signal, the line itself."""
        name = self.device['blocks'][block_name]['switches'][index]
        mux = self.device['switches'][name]['mux']
        if value is not None:
            self._set(mux, value)
        else:
            for n, fuse in enumerate(mux['fuses']):
                self.fuses[fuse] = 0 if n == position else 1
        routed = self.switches.setdefault(block_name, {})
        assert name not in routed.values(), f"line {index} of block {block_name} is in use"
        routed[f"line {index}"] = name
        return name

    def term(self, pin_or_name, pterm, *signals):
        """Make a product term the AND of `signals` ('M65_PAD', '!M65_PAD', 'MC17_FB', ...):
        every fuse of the term is 1 but those of the signals. Without signals this is the
        erased term, which is not the term that the fitter leaves unused: see `macrocell`.
        'MC17_FLB' is the foldback of a macrocell of the same block, and the name of a switch
        of the block ('UIM49', from `line`) is that line, whatever it selects."""
        name = pin_or_name if str(pin_or_name).startswith('MC') else self.mc(pin_or_name)
        macrocell = self.device['macrocells'][name]
        block_name = macrocell['block']
        block = self.device['blocks'][block_name]
        first, last = macrocell['pterm_ranges'][pterm]
        self.fuses[first:last] = 1
        for signal in signals:
            complement, signal = signal.startswith('!'), signal.lstrip('!')
            routed = self.switches.setdefault(block_name, {})
            if signal.endswith('_FLB'):
                assert not complement, "a foldback has one crosspoint"
                self.fuses[first + block['pterm_points'][signal]] = 0
                continue
            if signal in block['switches']:
                assert signal in routed.values(), f"{signal} was not taken with line()"
                point = f"{signal}_{'N' if complement else 'P'}"
                self.fuses[first + block['pterm_points'][point]] = 0
                continue
            if signal not in routed:
                for switch_name in block['switches']:
                    mux = self.device['switches'][switch_name]['mux']
                    if signal in mux['values'] and switch_name not in routed.values():
                        self._set(mux, signal)
                        routed[signal] = switch_name
                        break
                else:
                    raise ValueError(f"no free interconnect switch of block {block_name} "
                                     f"selects {signal}")
            point = f"{routed[signal]}_{'N' if complement else 'P'}"
            self.fuses[first + block['pterm_points'][point]] = 0

    def glob(self, name, **options):
        """Set options of a global network: mux='M24_PAD', invert='on'."""
        for option_name, value in options.items():
            self._set(self.device['globals'][name][option_name], value)

    def save(self, path):
        from .fuseconv import write_jed
        with open(path, 'w') as f:
            write_jed(f, self.fuses, comment="")


# ---- cases ----

class Case:
    def __init__(self, name, question, A, B, steps, bridges=()):
        self.name, self.question, self.outcomes, self.steps = name, question, {'A': A, 'B': B}, steps
        self.bridges = tuple(bridges)       # the dedicated pins that have to be bridged

    def driven_pins(self):
        pins = set()
        for step in self.steps:
            if step[0] == 'drive':
                pins.update(str(pin) for pin in step[1])
            elif step[0] == 'pulse':
                pins.add(str(step[1]))
        return pins


def waiting(case, bench):
    """Why a case cannot be run on this bench: it drives pins that the bench does not let the
    boundary register drive ({pin: the bench's reason}). Such a case waits; it is not wrong."""
    return {pin: bench['do_not_drive'][pin] for pin in sorted(case.driven_pins(), key=int)
            if pin in bench['do_not_drive']}


def load(directory):
    """(module, cases) of a directory of tests/bscan/."""
    path = os.path.join(cases_dir, directory, 'case.py')
    spec = importlib.util.spec_from_file_location(f"bscan_case_{directory}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, module.CASES


def directories():
    return sorted(name for name in os.listdir(cases_dir)
                  if os.path.exists(os.path.join(cases_dir, name, 'case.py')))


def build(directory, bench=None):
    """Build the design of a directory; its fuses."""
    module, _ = load(directory)
    design = Design(bench)
    module.design(design)
    return design


def static_check(directory, bench):
    """What can be said of a design and its cases without a chip: the fuse map beside the case
    is what the case builds, it may be programmed (util.bscan.checked_fuse_map), and every pin a
    case drives is an I/O pin that the bench lets it drive and that the design leaves alone.
    Returns the problems found."""
    from .fuseconv import read_jed

    problems = []
    module, cases = load(directory)
    jed = os.path.join(cases_dir, directory, 'design.jed')
    design = build(directory, bench)
    try:
        with open(jed) as f:
            kept, _ = read_jed(f)
        if kept != design.fuses:
            problems.append("design.jed is not what case.py builds")
        bscan.checked_fuse_map(jed, bench)
    except (OSError, bscan.Refused) as problem:
        problems.append(str(problem))
    bsdl = bscan.find_bsdl(bench['part'], bench['package'])
    bridged = {str(bridge['from']): str(bridge['to']) for bridge in bench['bridges']}
    for case in cases:
        for pin in case.driven_pins():
            if pin not in bsdl.output:
                problems.append(f"{case.name}: pin {pin} cannot be driven")
            elif pin in bench['do_not_drive']:
                pass        # the case waits (`waiting`): it is not run on this bench
            elif design._get(design.device['macrocells'][design.mc(pin)]['oe_mux']) != 'GND':
                problems.append(f"{case.name}: the design drives pin {pin} too")
            elif pin in bridged and bridged[pin] not in map(str, case.bridges):
                problems.append(f"{case.name}: pin {pin} is the end of a bridge the case "
                                f"does not name")
        for pin in map(str, case.bridges):
            if pin not in bridged.values():
                problems.append(f"{case.name}: the bench has no bridge to pin {pin}")
    return problems


def run_case(chip, case, before=None):
    """Do the steps of a case. (verdict, outcome, lines): verdict is 'PASS' or 'FAIL'."""
    lines, fits, controls, sampling, last = [], {'A': True, 'B': True}, True, False, {}
    for index, step in enumerate(case.steps):
        if step[0] == 'drive':
            chip.drive(step[1])
            sampling = False
        elif step[0] == 'pulse':
            chip.pulse(step[1])
            sampling = False
        elif step[0] == 'release':
            chip.release()
            sampling = True
        else:
            if before is not None:
                before(case, index)
            kind = step[2] if len(step) > 2 else 'core'
            readings = chip.sample() if sampling else chip.read()
            for pin, expected in step[1].items():
                value = readings[str(pin)][kind]
                if step[0] == 'check':
                    ok = value == expected
                    controls &= ok
                    lines.append(f"    control pin {pin} {kind}: read {value}, "
                                 f"{'as it has to be' if ok else f'has to be {expected}'}")
                else:
                    for outcome in 'AB':
                        want = expected[outcome]
                        if want == 'SAME':
                            want = last[pin, kind]
                        fits[outcome] &= want == 'ANY' or value == want
                    last[pin, kind] = value
                    lines.append(f"    pin {pin} {kind}: read {value} "
                                 f"(A: {expected['A']}, B: {expected['B']})")
    chip.release()
    if not controls:
        return 'FAIL', None, lines + ["    a control failed: the readings say nothing"]
    fitting = [outcome for outcome in 'AB' if fits[outcome]]
    if len(fitting) == 2:
        same = all(step[1][pin]['A'] == step[1][pin]['B'] for step in case.steps
                   if step[0] == 'read' for pin in step[1])
        return ('PASS', 'A=B', lines) if same else ('FAIL', None, lines + ["    both outcomes fit"])
    if not fitting:
        return 'FAIL', None, lines + ["    neither outcome fits"]
    return 'PASS', fitting[0], lines


def run_design(openocd, chip, directory, bench, names=None, expect={}, before=None, out=print):
    """Program the design of a directory and run its cases. {case name: (verdict, outcome)}.
    `expect` ({case name: outcome}) makes a case FAIL when its outcome is another."""
    problems = static_check(directory, bench)
    _, cases = load(directory)
    if problems:
        for problem in problems:
            out(f"{directory}: {problem}")
        return {case.name: ('FAIL', None) for case in cases}
    results = {}
    wanted = [case for case in cases
              if not (names and case.name not in names and directory not in names)]
    for case in wanted:
        if waiting(case, bench):
            pins = ', '.join(waiting(case, bench))
            out(f"WAIT {case.name}: it needs pin {pins} driven, which this bench does not let "
                f"the boundary register do")
            results[case.name] = ('WAIT', None)
    if all(case.name in results for case in wanted):
        return results              # nothing to run: the design is not programmed
    bscan.program(openocd, os.path.join(cases_dir, directory, 'design.jed'), bench)
    for case in wanted:
        if case.name in results:
            continue
        verdict, outcome, lines = run_case(chip, case, before)
        if verdict == 'PASS' and case.name in expect and expect[case.name] != outcome:
            verdict = 'FAIL'
            lines.append(f"    expected outcome {expect[case.name]}")
        out(f"{verdict} {case.name}: {case.question}", flush=True) if out is print else \
            out(f"{verdict} {case.name}: {case.question}")
        if outcome in ('A', 'B'):
            out(f"    outcome {outcome}: {case.outcomes[outcome]}")
        elif outcome == 'A=B':
            out(f"    as both outcomes have it: {case.outcomes['A']}")
        for line in lines:
            out(line)
        results[case.name] = (verdict, outcome)
    return results


# ---- a stand-in for OpenOCD, for the tests ----

class StandIn:
    """A Tcl server that answers `irscan`, `drscan` and `svf` as OpenOCD does, for a boundary
    register described by a BSDL file. What the pins' cells capture is in `levels`
    ({pin: {'pad': .., 'core': .., 'enable': ..}}, 0 where nothing is said); a driven pin's pad
    reads what is driven while the pins are taken over. `log` has every command."""

    def __init__(self, bsdl):
        self.bsdl, self.levels, self.log = bsdl, {}, []
        self.instruction, self.register = None, 0
        self.server = socket.socket()
        self.server.bind(('localhost', 0))
        self.server.listen(1)
        self.port = self.server.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _capture(self):
        value = 0
        extest = self.instruction == self.bsdl.instructions['EXTEST']
        for pin, cell in self.bsdl.input.items():
            level = self.levels.get(pin, {}).get('pad', 0)
            if extest and pin in self.bsdl.output:
                enabled = ((self.register >> self.bsdl.enable[pin]) & 1) != self.bsdl.disable[pin]
                if enabled:
                    level = (self.register >> self.bsdl.output[pin]) & 1
            value |= level << cell
        for pin, cell in self.bsdl.output.items():
            value |= self.levels.get(pin, {}).get('core', 0) << cell
            enable = self.levels.get(pin, {}).get('enable', 0)
            value |= (enable ^ self.bsdl.disable[pin]) << self.bsdl.enable[pin]
        return value

    def _answer(self, command):
        self.log.append(command)
        words = command.split()
        if words[0] == 'irscan':
            self.instruction = int(words[2], 16)
            return ''
        if words[0] == 'drscan':
            captured = self._capture()
            self.register = int(words[3], 16)
            return f"{captured:0{(self.bsdl.length + 3) // 4}x}"
        return ''

    def _serve(self):
        connection, _ = self.server.accept()
        with connection:
            data = b''
            while True:
                chunk = connection.recv(65536)
                if not chunk:
                    return
                data += chunk
                while b'\x1a' in data:
                    line, _, data = data.partition(b'\x1a')
                    command = re.fullmatch(r'list \[catch \{(.*)\} result\] \$result',
                                           line.decode(), re.S).group(1)
                    connection.sendall(f"0 {{{self._answer(command)}}}".encode() + b'\x1a')

    def connect(self):
        return bscan.OpenOCD(port=self.port)


# ---- the command ----

def arg_parser():
    parser = argparse.ArgumentParser(description=textwrap.dedent("""
    The cases of tests/bscan/. list: the cases, with the bridges each needs. build: write every
    design.jed from its case.py. check: what can be checked without a chip (every design builds
    to its design.jed, keeps the JTAG pins, and its cases drive only pins they may). run: on the
    bench, through OpenOCD: program each design and run its cases, PASS or FAIL for each and a
    summary; at the end the chip holds tests/bscan/base.jed. session: the bridges and the
    self-test of util.bscan first, then run.
    """))
    parser.add_argument('command', choices=('list', 'build', 'check', 'run', 'session'))
    parser.add_argument('names', nargs='*', help='directories or cases (default: all)')
    parser.add_argument('--no-bridges', action='store_true',
                        help='leave out the cases that need a bridge')
    parser.add_argument('--expect', metavar='CASE=OUTCOME', action='append', default=[],
                        help='fail the case if its outcome is another (to see a case fail)')
    return parser


def main():
    args = arg_parser().parse_args()
    bench = bscan.load_bench()
    # a directory whose case.py says DEFAULT = False is used only when it is named
    chosen = [name for name in directories() if name != 'selftest'
              if (not args.names and getattr(load(name)[0], 'DEFAULT', True))
              or name in args.names
              or any(case.name in args.names for case in load(name)[1])]
    if args.command == 'list':
        for directory in chosen:
            for case in load(directory)[1]:
                bridges = ', '.join(f"pin {pin}" for pin in case.bridges) or 'none'
                waits = f"; WAITS for pin {', '.join(waiting(case, bench))}" \
                    if waiting(case, bench) else ''
                print(f"{directory}/{case.name} (bridges: {bridges}{waits}): {case.question}")
        return
    if args.command == 'build':
        for directory in directories():
            build(directory, bench).save(os.path.join(cases_dir, directory, 'design.jed'))
            print(f"{directory}/design.jed")
        return
    if args.command == 'check':
        failed = 0
        for directory in directories():
            problems = static_check(directory, bench)
            print(f"{directory}: {'; '.join(problems) if problems else 'builds, keeps JTAG, drives only what it may'}")
            failed += bool(problems)
        raise SystemExit(1 if failed else 0)

    expect = dict(item.split('=') for item in args.expect)
    openocd, chip = bscan.connect(bench)
    results = {}
    try:
        if args.command == 'session':
            if not args.no_bridges:
                for bridge, ok, seen in bscan.bridge_test(chip, bench):
                    print(f"bridge pin {bridge['from']} -> pin {bridge['to']}: "
                          f"{'there' if ok else 'MISSING OR WRONG'} {seen}")
                    if not ok:
                        raise SystemExit("fit the bridge, or run with --no-bridges")
            bscan.program(openocd, os.path.join(cases_dir, 'selftest', 'design.jed'), bench)
            print('\n'.join(bscan.selftest(chip, bench)))
        for directory in chosen:
            names = [case.name for case in load(directory)[1]
                     if not (args.no_bridges and case.bridges)
                     and (not args.names or directory in args.names or case.name in args.names)]
            if names:
                results.update(run_design(openocd, chip, directory, bench, names, expect))
    finally:
        try:
            chip.release()
            bscan.program(openocd, os.path.join(cases_dir, 'base.jed'), bench)
            print("the chip holds tests/bscan/base.jed")
        finally:
            openocd.close()
    passed = sum(verdict == 'PASS' for verdict, _ in results.values())
    waits = sum(verdict == 'WAIT' for verdict, _ in results.values())
    print(f"{passed} of {len(results) - waits} cases PASS"
          + (f"; {waits} wait for a pin that this bench does not let a case drive"
             if waits else ''))
    raise SystemExit(0 if passed == len(results) - waits else 1)


if __name__ == '__main__':
    main()
