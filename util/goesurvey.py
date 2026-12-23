"""A survey on a chip: what does each position of the ATF1508AS's six global output enable muxes
select? (tests/bscan/goe_survey/README.txt has the method, the controls and what was expected.)

    python3 -m util.goesurvey check                 build every design, without a chip: each may be
                                                    programmed, and is what the method says
    python3 -m util.goesurvey controls [K...]       on the bench: the designs with the positions
                                                    that the database names; FAILs unless every one
                                                    is found as named
    python3 -m util.goesurvey run ROUND [P...]      on the bench: the 27 designs of a round (or
                                                    those of positions P)
    python3 -m util.goesurvey table                 what the recorded readings say, position by
                                                    position
    python3 -m util.goesurvey database              what a step of the database's build would add
                                                    from the recorded readings (it adds nothing)

The designs set fuses that the database does not name, so none of this is part of the session of
util.bscancase. The readings are kept in tests/bscan/goe_survey/readings.json; everything that
`table` and `database` say is computed from that file.
"""

import os
import sys
import json
import argparse
import collections

from . import root_dir, database
from . import bscan
from .bscancase import Design, cases_dir


survey_dir = os.path.join(cases_dir, 'goe_survey')
work_dir = os.path.join(survey_dir, 'work')             # the fuse maps: built, not kept
readings_path = os.path.join(survey_dir, 'readings.json')
NETWORKS = ['GOE1', 'GOE2', 'GOE3', 'GOE4', 'GOE5', 'GOE6']
BITS = 7

# A round: the seven pads that carry the code, the six outputs whose enables are read (one for
# each network), and which code each macrocell answers to. The rounds share no code pad and no
# output, so a pad that one round cannot drive (an output's own pad) is driven in the other.
ROUNDS = {
    1: {'code_pins': [41, 40, 39, 31, 30, 29, 28], 'probe_pins': [12, 11, 10, 22, 21, 20],
        'quiet': 'MC32', 'reverse': False},
    2: {'code_pins': [44, 45, 46, 49, 50, 58, 61], 'probe_pins': [73, 74, 75, 63, 64, 65],
        'quiet': 'MC48', 'reverse': True},
}


class Arrangement:
    def __init__(self, number, bench=None):
        self.number = number
        self.bench = bench or bscan.load_bench()
        self.device = database.load()[self.bench['device']]
        self.bsdl = bscan.find_bsdl(self.bench['part'], self.bench['package'])
        spec = ROUNDS[number]
        self.code_pins = [str(pin) for pin in spec['code_pins']]
        self.probes = dict(zip(NETWORKS, (str(pin) for pin in spec['probe_pins'])))
        specials = self.device['specials']
        pad_macrocell = {macrocell['pad']: name
                         for name, macrocell in self.device['macrocells'].items()}
        # the macrocells of the JTAG pins are left exactly as the fitter left them
        self.untouched = [pad_macrocell[specials[name]] for name in ('TDI', 'TMS', 'TCK', 'TDO')]
        names = list(self.device['macrocells'])
        start = names.index(spec['quiet'])
        self.codes = {}
        for index, name in enumerate(names):
            code = (index - start) % len(names)
            if spec['reverse']:
                code = int(f"{code:0{BITS}b}"[::-1], 2)
            self.codes[name] = code
        assert sorted(self.codes.values()) == list(range(1 << BITS))
        assert self.codes[spec['quiet']] == 0 and spec['quiet'] in self.untouched
        self.signed = {name: code for name, code in self.codes.items()
                       if name not in self.untouched}
        pinout = self.device['pins'][self.bench['package']]
        self.pad_of = {pin: pad for pad, pin in pinout.items()}
        bridged = {str(b['from']): str(b['to']) for b in self.bench['bridges']}
        self.also = {pin: self.pad_of[to] for pin, to in bridged.items()}  # pin -> dedicated pad
        self.drivable = sorted((pin for pin in self.bsdl.output
                                if pin not in self.bench['do_not_drive']
                                and pin not in self.probes.values()), key=int)
        assert all(pin in self.drivable for pin in self.code_pins)
        self.others = [pin for pin in self.drivable if pin not in self.code_pins]

    # -- the stimulus --
    def state(self, label):
        """The pins driven in a state: 'code N', 'pin P', 'rest 0' or 'rest 1'."""
        kind, value = label.split()
        levels = {pin: 0 for pin in self.drivable}
        if kind == 'code':
            for bit, pin in enumerate(self.code_pins):
                levels[pin] = (int(value) >> bit) & 1
        elif kind == 'pin':
            levels[value] = 1
        elif kind == 'rest':
            for pin in self.others:
                levels[pin] = int(value)
        return levels

    def states(self):
        """Every code on the code pads, the other pads at 0; then, at code 0 (to which no
        macrocell answers), every other pad at 1 by itself, none of them, all of them."""
        return ([f"code {code}" for code in range(1 << BITS)]
                + [f"pin {pin}" for pin in self.others] + ['rest 0', 'rest 1'])

    # -- what a source would read --
    def candidates(self):
        """{name: the enable in every state, as a string of 0 and 1}, for everything that the
        stimulus moves, and for a source that it does not move."""
        labels = self.states()
        levels = [self.state(label) for label in labels]
        codes = [sum(state[pin] << bit for bit, pin in enumerate(self.code_pins))
                 for state in levels]
        out = {'never': '0' * len(labels), 'always': '1' * len(labels)}
        for name, code in self.signed.items():
            out[f"{name}_FB"] = ''.join('1' if c == code else '0' for c in codes)
        for pin in self.drivable:
            name = f"{self.pad_of[pin]}_PAD"
            if pin in self.also:
                name += f" or {self.also[pin]}_PAD"
            out[name] = ''.join(str(state[pin]) for state in levels)
        assert len(set(out.values())) == len(out), "two sources would read the same"
        return out

    # -- the design --
    def build(self, positions):
        """The design that has every network at a position of its mux ({network: position};
        None: every fuse at 1)."""
        d = Design(self.bench)
        device = self.device
        signals = [d.net(pin) for pin in self.code_pins]
        for block_name, block in device['blocks'].items():
            choice = {signal: [switch for switch in block['switches']
                               if signal in device['switches'][switch]['mux']['values']]
                      for signal in signals}
            for signal, switch in matching(choice).items():
                d._set(device['switches'][switch]['mux'], signal)
                d.switches.setdefault(block_name, {})[signal] = switch
        probe_of = {d.mc(pin): network for network, pin in self.probes.items()}
        for name, macrocell in device['macrocells'].items():
            if name in self.untouched:
                continue
            options = {'xor_invert': 'on'}      # the feedback is the sum, not its complement
            if 'oe_mux' in macrocell:
                options['oe_mux'] = probe_of.get(name, 'GND')
            d.macrocell(name, **options)
            code = self.codes[name]
            d.term(name, 'PT1', *(('' if (code >> bit) & 1 else '!') + signal
                                  for bit, signal in enumerate(signals)))
        for network in NETWORKS:
            node = device['globals'][network]
            for n, fuse in enumerate(node['mux']['fuses']):
                d.fuses[fuse] = 0 if n == positions.get(network) else 1
            d._set(node['invert'], 'off')
        return d

    def problems(self, d):
        """What is wrong with a design of this survey, beyond what util.bscan's guard checks."""
        from .fuseconv import read_jed
        device, problems = self.device, []
        with open(os.path.join(cases_dir, 'base.jed')) as f:
            base, _ = read_jed(f)
        if d._get(device['config']['jtag_pin_func']) != 'jtag':
            problems.append("jtag_pin_func is not jtag")
        for name in self.untouched:
            macrocell = device['macrocells'][name]
            fuses = [fuse for option in macrocell.values()
                     if isinstance(option, dict) and 'fuses' in option for fuse in option['fuses']]
            for first, last in macrocell['pterm_ranges'].values():
                fuses += range(first, last)
            if any(d.fuses[fuse] != base[fuse] for fuse in fuses):
                problems.append(f"{name}, the macrocell of a JTAG pin, is not as in base.jed")
        enabled = {name: d._get(macrocell['oe_mux'])
                   for name, macrocell in device['macrocells'].items()
                   if 'oe_mux' in macrocell and d._get(macrocell['oe_mux']) != 'GND'}
        if enabled != {d.mc(pin): network for network, pin in self.probes.items()}:
            problems.append(f"the outputs are not the six of the method: {enabled}")
        return problems


def matching(choice):
    """{signal: line}: a line of its own for every signal, from the lines that can carry it."""
    taken = {}

    def place(signal, seen):
        for line in choice[signal]:
            if line in seen:
                continue
            seen.add(line)
            if line not in taken or place(taken[line], seen):
                taken[line] = signal
                return True
        return False

    for signal in choice:
        if not place(signal, set()):
            raise ValueError(f"no line left for {signal}")
    return {signal: line for line, signal in taken.items()}


# ---- the designs ----

def named_positions(device):
    """{network: [(position, name)]}: what the database names, by position."""
    out = {}
    for network in NETWORKS:
        mux = device['globals'][network]['mux']
        erased = (1 << len(mux['fuses'])) - 1
        out[network] = sorted(((erased ^ value).bit_length() - 1, name)
                              for name, value in mux['values'].items() if value != erased)
    return out


def designs(kind, device):
    """[(label, {network: position})]: 'controls', the positions that the database names, five
    designs (a network that has no k-th name is left with every fuse at 1); 'survey', every
    position, the same one on all six networks, 27 designs."""
    if kind == 'controls':
        named = named_positions(device)
        return [(f"named {k}", {network: named[network][k][0] if k < len(named[network]) else None
                               for network in NETWORKS})
                for k in range(max(len(found) for found in named.values()))]
    width = len(device['globals']['GOE1']['mux']['fuses'])
    return [(f"position {p}", {network: p for network in NETWORKS}) for p in range(width)]


def save(arrangement, label, positions):
    """Build a design and write it where util.bscan's guard lets a fuse map be programmed from;
    its path. Refuses a design that is not what the method says."""
    d = arrangement.build(positions)
    problems = arrangement.problems(d)
    if problems:
        raise bscan.Refused(f"round {arrangement.number}, {label}: {'; '.join(problems)}")
    os.makedirs(work_dir, exist_ok=True)
    path = os.path.join(work_dir, f"round{arrangement.number}-{label.replace(' ', '')}.jed")
    d.save(path)
    bscan.checked_fuse_map(path, arrangement.bench)
    return path


# ---- on the bench ----

def measure(chip, arrangement):
    """{network: the enable of its output in every state, as a string of 0 and 1}."""
    readings = chip.sequence([arrangement.state(label) for label in arrangement.states()])
    return {network: ''.join(str(reading[pin]['enable']) for reading in readings)
            for network, pin in arrangement.probes.items()}


def run(arrangement, chosen, kind, out=print):
    """Program each design and read it twice; the records, which are also added to the file of
    readings. At the end the chip holds tests/bscan/base.jed."""
    records = []
    paths = [(label, positions, save(arrangement, label, positions))
             for label, positions in chosen]
    openocd, chip = bscan.connect(arrangement.bench)
    try:
        for label, positions, path in paths:
            # read here, from the file that is about to be programmed
            fuses = bscan.checked_fuse_map(path, arrangement.bench)
            option = arrangement.device['config']['jtag_pin_func']
            value = sum(fuses[fuse] << n for n, fuse in enumerate(option['fuses']))
            name = next(n for n, v in option['values'].items() if v == value)
            out(f"round {arrangement.number}, {label}: jtag_pin_func = {name}", flush=True)
            if name != 'jtag':
                raise bscan.Refused(path)
            chip.release()
            bscan.program(openocd, path, arrangement.bench)
            passes = [measure(chip, arrangement) for _ in range(2)]
            chip.release()
            record = {'round': arrangement.number, 'kind': kind, 'label': label,
                      'positions': positions, 'passes': passes}
            records.append(record)
            append(arrangement, record)
            for network in NETWORKS:
                out(f"    {network} position {positions[network]}: "
                    f"{finding(arrangement, [p[network] for p in passes])}", flush=True)
    finally:
        try:
            chip.release()
            bscan.program(openocd, os.path.join(cases_dir, 'base.jed'), arrangement.bench)
            out("the chip holds tests/bscan/base.jed")
        finally:
            openocd.close()
    return records


# ---- the readings, and what they say ----

def load_readings():
    try:
        with open(readings_path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {'rounds': {}, 'records': []}


def append(arrangement, record):
    readings = load_readings()
    readings.setdefault('device', arrangement.bench['device'])
    readings.setdefault('part', arrangement.bench['part'])
    readings.setdefault('package', arrangement.bench['package'])
    readings['rounds'][str(arrangement.number)] = {
        'code_pins': arrangement.code_pins, 'probe_pins': arrangement.probes,
        'codes': arrangement.codes, 'not_signed': arrangement.untouched,
        'states': arrangement.states()}
    readings['records'].append(record)
    with open(readings_path + '.new', 'w') as f:
        json.dump(readings, f, indent=1)
        f.write('\n')
    os.rename(readings_path + '.new', readings_path)


def finding(arrangement, passes):
    """What a position selects, from the enable in every state, read twice: the name of the one
    source that would read so ('MC5_FB', 'M24_PAD', 'M83_PAD or R_PAD', 'never', 'always');
    'unstable' if the two readings differ; 'unknown' if nothing that the stimulus moves reads
    so."""
    if len(set(passes)) != 1:
        return 'unstable'
    matches = [name for name, pattern in arrangement.candidates().items() if pattern == passes[0]]
    assert len(matches) <= 1
    return matches[0] if matches else 'unknown'


def describe(arrangement, pattern):
    """The states in which an enable was 1, for a reading that fits no source."""
    labels = arrangement.states()
    on = [label for label, bit in zip(labels, pattern) if bit == '1']
    return f"1 in {len(on)} of {len(labels)} states" + (f": {', '.join(on)}" if len(on) <= 12 else "")


def findings(readings, bench=None):
    """{(network, position): [(round, kind, label, finding)]} from the recorded readings."""
    arrangements = {}
    out = collections.defaultdict(list)
    for record in readings['records']:
        number = record['round']
        if number not in arrangements:
            arrangements[number] = arrangement = Arrangement(number, bench)
            kept = readings['rounds'][str(number)]
            # the readings are of the stimulus that this module has now
            assert (kept['states'], kept['codes'], kept['code_pins'], kept['probe_pins']) == \
                   (arrangement.states(), arrangement.codes, arrangement.code_pins,
                    arrangement.probes), f"round {number} was read with another stimulus"
        arrangement = arrangements[number]
        for network, position in record['positions'].items():
            if position is None:
                continue
            passes = [p[network] for p in record['passes']]
            found = finding(arrangement, passes)
            if found == 'unknown':
                found += f" ({describe(arrangement, passes[0])})"
            out[network, position].append((number, record['kind'], record['label'], found))
    return out


def verdicts(readings, bench=None):
    """{(network, position): (verdict, times read, [findings])}. The verdict is a source's name
    if at least one reading names it and every other reading of the position is one that could
    not have seen it (the source is a pad that the round did not drive: 'never', 'always' or
    'unknown' there); 'never' or 'always' if every reading says so; else 'not identified'."""
    out = {}
    for key, found in sorted(findings(readings, bench).items(),
                             key=lambda item: (item[0][0], item[0][1])):
        names = [f for _, _, _, f in found]
        sources = {f for f in names if f.endswith('_FB') or '_PAD' in f}
        blind = [f for f in names if f not in sources]
        if len(sources) == 1:
            source = next(iter(sources))
            seen_everywhere = not blind
            pad_blind = '_PAD' in source and all(
                f in ('never', 'always') or f.startswith('unknown') for f in blind)
            verdict = source if seen_everywhere or pad_blind else 'not identified'
        elif not sources and len(set(names)) == 1 and names[0] in ('never', 'always'):
            verdict = names[0]
        else:
            verdict = 'not identified'
        out[key] = (verdict, len(names), names)
    return out


def control_problems(readings, bench=None, expect=None):
    """What the readings of the named positions have that the database does not: a list, empty
    if every name that the bench can move was found, and no other."""
    bench = bench or bscan.load_bench()
    device = database.load()[bench['device']]
    problems = []
    found = findings(readings, bench)
    for network, named in named_positions(device).items():
        for position, name in named:
            expected = (expect or {}).get((network, position), name)
            for number, kind, label, got in found.get((network, position), []):
                arrangement = Arrangement(number, bench)
                movable = expected in arrangement.candidates() or any(
                    expected in candidate.split(' or ') for candidate in arrangement.candidates())
                if movable and expected not in got.split(' or '):
                    problems.append(f"{network} position {position}: the database has {expected}, "
                                    f"round {number} ({label}) read {got}")
                elif not movable and (got.endswith('_FB') or '_PAD' in got):
                    problems.append(f"{network} position {position}: {expected} cannot be moved "
                                    f"in round {number}, and it read {got}")
            if not found.get((network, position)):
                problems.append(f"{network} position {position} ({name}) has not been read")
    return problems


def database_step(device, readings, bench=None):
    """What a step of the database's build would add from the readings: ({network: {name:
    value}}, the names by network for a node that says they were measured on a chip). Only a
    position whose verdict is one feedback or one pad, and that has no name yet, gets one; a
    name that a mux has already is refused."""
    values, measured = {}, {}
    for (network, position), (verdict, times, _) in verdicts(readings, bench).items():
        mux = device['globals'][network]['mux']
        erased = (1 << len(mux['fuses'])) - 1
        value = erased ^ (1 << position)
        if value in mux['values'].values():
            continue
        if not (verdict.endswith('_FB') or verdict.endswith('_PAD')) or ' or ' in verdict:
            continue
        assert verdict not in mux['values'], f"{network} has {verdict} at another position"
        assert verdict not in values.get(network, {}), f"{network}: {verdict} twice"
        values.setdefault(network, {})[verdict] = value
        measured.setdefault(network, []).append(verdict)
    return values, measured


# ---- the command line ----

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('check', 'controls', 'run', 'table', 'database'))
    parser.add_argument('arguments', nargs='*')
    parser.add_argument('--round', type=int, default=1, help="the round of `controls`")
    parser.add_argument('--expect', action='append', default=[], metavar='NETWORK:POSITION=NAME',
                        help="for `controls`: expect this instead of the database's name (to see "
                             "the controls FAIL)")
    args = parser.parse_args()
    bench = bscan.load_bench()
    device = database.load()[bench['device']]

    if args.command == 'check':
        for number in ROUNDS:
            arrangement = Arrangement(number, bench)
            for kind in ('controls', 'survey'):
                for label, positions in designs(kind, device):
                    save(arrangement, label, positions)
            print(f"round {number}: {len(designs('controls', device))} + "
                  f"{len(designs('survey', device))} designs build and may be programmed; "
                  f"{len(arrangement.states())} states, {len(arrangement.candidates())} sources "
                  f"told apart")
    elif args.command == 'controls':
        arrangement = Arrangement(args.round, bench)
        chosen = designs('controls', device)
        if args.arguments:
            chosen = [chosen[int(k)] for k in args.arguments]
        records = run(arrangement, chosen, 'controls')
        expect = {}
        for item in args.expect:
            place, name = item.split('=')
            network, position = place.split(':')
            expect[network, int(position)] = name
        asked = {(network, position) for record in records
                 for network, position in record['positions'].items()}
        problems = [problem for problem in control_problems(
            {'rounds': load_readings()['rounds'], 'records': records}, bench, expect)
            if 'has not been read' not in problem]
        for problem in problems:
            print(problem)
        print(f"controls: {'PASS' if not problems else 'FAIL'} "
              f"({len([1 for place in asked if place[1] is not None])} named positions read)")
        raise SystemExit(1 if problems else 0)
    elif args.command == 'run':
        arrangement = Arrangement(int(args.arguments[0]), bench)
        chosen = designs('survey', device)
        if args.arguments[1:]:
            chosen = [chosen[int(p)] for p in args.arguments[1:]]
        run(arrangement, chosen, 'survey')
    elif args.command == 'table':
        for (network, position), (verdict, times, names) in verdicts(load_readings(), bench).items():
            detail = '' if len(set(names)) == 1 else '   [' + '; '.join(names) + ']'
            print(f"{network} {position:2d}  {verdict:22s} read {times} times{detail}")
    elif args.command == 'database':
        values, measured = database_step(device, load_readings(), bench)
        for network in NETWORKS:
            print(f"{network}: {len(values.get(network, {}))} values: "
                  f"{', '.join(values.get(network, {}))}")
        print(f"{sum(len(found) for found in values.values())} values in all; nothing was written")


if __name__ == '__main__':
    main()
