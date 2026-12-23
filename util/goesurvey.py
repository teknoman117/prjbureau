"""A survey on a chip: what does each position of the ATF1508AS's six global output enable muxes
select? (tests/bscan/goe_survey/README.txt has the method, the controls and what was expected.)

    python3 -m util.goesurvey check                 build every design, without a chip: each may be
                                                    programmed, and is what the method says
    python3 -m util.goesurvey controls [K...]       on the bench: the designs with the positions
                                                    that the database names; FAILs unless every one
                                                    is found as named
    python3 -m util.goesurvey run ROUND [P...]      on the bench: the 27 designs of a round (or
                                                    those of positions P)
    python3 -m util.goesurvey table [--write]       what the recorded readings say, position by
                                                    position (--write: into results.txt)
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
            refused = {}
            try:
                bscan.program(openocd, path, arrangement.bench)
            except bscan.VerifyError as error:
                # fuses that read back 1 where 0 was written: leave those networks' mux alone
                # (every fuse at 1) and go on with the others
                refused = unprogrammed(arrangement, positions, error)
                out(f"    does not program (read back {error.read & 0x3f:06b}, written "
                    f"{error.want & 0x3f:06b}): {', '.join(refused)}", flush=True)
                positions = {network: None if network in refused else position
                             for network, position in positions.items()}
                path = save(arrangement, label + ' again', positions)
                bscan.checked_fuse_map(path, arrangement.bench)
                bscan.program(openocd, path, arrangement.bench)
            passes = [measure(chip, arrangement) for _ in range(2)]
            chip.release()
            record = {'round': arrangement.number, 'kind': kind, 'label': label,
                      'positions': positions, 'passes': passes}
            if refused:
                record['does_not_program'] = refused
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


def unprogrammed(arrangement, positions, error):
    """{network: position} of the mux fuses that a failed programming read back as 1. Anything
    else in the word that differs is not this survey's to explain: the error is raised again."""
    from .device import AS_DEVICES
    device = AS_DEVICES[arrangement.bench['part']]
    differs = (error.read ^ error.want) & error.mask
    refused = {}
    for network, position in positions.items():
        if position is None:
            continue
        fuse = arrangement.device['globals'][network]['mux']['fuses'][position]
        _, bit = device.jed_to_svf_coords(fuse)
        if (differs >> bit) & 1:
            if not (error.read >> bit) & 1:
                raise error
            refused[network] = position
            differs &= ~(1 << bit)
    if differs or not refused:
        raise error
    return refused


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
        for network, position in record.get('does_not_program', {}).items():
            out[network, position].append((number, record['kind'], record['label'],
                                           'does not program'))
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
    'unknown' there); 'never', 'always' or 'does not program' (the fuse read back 1 where 0 was
    written) if every reading says so; else 'not identified'."""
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
        elif not sources and len(set(names)) == 1 and names[0] in ('never', 'always',
                                                                   'does not program'):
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


# ---- what the survey found, as a whole ----

HALVES = ('ACFH', 'BDEG')       # the two sets of logic blocks that a group of sources is of


def sources(device, verdicts_):
    """{network: {position: name}}: what each position selects, as far as it is known: the
    database's name where it has one (the controls show that the chip agrees wherever the
    bench can move the source), else the survey's verdict."""
    named = named_positions(device)
    out = {}
    for network in NETWORKS:
        out[network] = {position: verdict
                        for (net, position), (verdict, _, _) in verdicts_.items() if net == network}
        out[network].update(dict(named[network]))
    return out


def groups(device, verdicts_):
    """{network: {(kind, index): [(block, position)]}}: the feedbacks and pads of a network by
    the index of their macrocell in its logic block (1 to 16)."""
    where = {}
    for block_name, block in device['blocks'].items():
        for index, macrocell_name in enumerate(block['macrocells'], start=1):
            where[macrocell_name] = (block_name, index)
            where[device['macrocells'][macrocell_name]['pad']] = (block_name, index)
    out = {}
    for network, found in sources(device, verdicts_).items():
        out[network] = collections.defaultdict(list)
        for position, name in sorted(found.items()):
            if name.endswith('_FB') and name[:-3] in where:
                block, index = where[name[:-3]]
                out[network]['feedback', index].append((block, position))
            elif name.endswith('_PAD') and name[:-4] in where:
                block, index = where[name[:-4]]
                out[network]['pad', index].append((block, position))
    return out


def interconnect_positions(device):
    """{signal: the positions at which a line of the interconnect has it} (util.layout)."""
    from . import layout
    where = collections.defaultdict(set)
    for table in layout.switch_layout(device).values():
        for (_, position), signal in table.items():
            if signal:
                where[signal].add(position)
    return where


def agreement(device, verdicts_):
    """(sources at a position at which an interconnect line has the same signal, sources next
    to such a position, all sources that are one feedback or one pad)."""
    where = interconnect_positions(device)
    same = near = total = 0
    for found in sources(device, verdicts_).values():
        for position, name in found.items():
            if not (name.endswith('_FB') or name.endswith('_PAD')) or ' or ' in name:
                continue
            total += 1
            same += position in where[name]
            near += position not in where[name] and any(abs(position - other) == 1
                                                        for other in where[name])
    return same, near, total


def predictions(device, verdicts_, not_signed):
    """[(network, position, name, why)] for positions that the readings do not identify. A
    prediction, not a reading; from two regularities of what was read:

    a group of feedbacks of a network is of one place in the logic block and of the four blocks
    of a half; where a group lacks macrocells, they are ones that the survey gave no code, and
    as many positions of the network always enable, those positions are taken for them, each
    at the position at which (or next to which) an interconnect line has it, if that settles
    the order;

    every mux of the smaller devices has one position without a signal; a network's one
    position that never enables and has no name is taken for that."""
    out = []
    names = sources(device, verdicts_)
    where = interconnect_positions(device)
    for network, found in groups(device, verdicts_).items():
        missing = []
        for (kind, index), members in found.items():
            if kind != 'feedback' or len(members) < 2:
                continue
            half = next(half for half in HALVES if all(block in half for block, _ in members))
            for block in half:
                if block not in [b for b, _ in members]:
                    missing.append(device['blocks'][block]['macrocells'][index - 1] + '_FB')
        always = [position for position, name in sorted(names[network].items())
                  if name == 'always']
        if always and len(always) == len(missing) and all(m[:-3] in not_signed for m in missing):
            orders = []
            for order in _orders(missing):
                if all(any(abs(position - other) <= 1 for other in where[name])
                       for position, name in zip(always, order)):
                    orders.append(order)
            if len(orders) == 1:
                out += [(network, position, name,
                         "the feedback that its group lacks, at its interconnect position")
                        for position, name in zip(always, orders[0])]
            else:
                out += [(network, position, ' or '.join(missing), "the feedbacks that a group lacks")
                        for position in always]
        never = [position for (net, position), (verdict, _, _) in sorted(verdicts_.items())
                 if net == network and verdict == 'never'
                 and names[network][position] == 'never']
        if len(never) == 1:
            out.append((network, never[0], 'GND0', "the network's one position without a signal"))
    return out


def _orders(items):
    if len(items) <= 1:
        yield list(items)
        return
    for index, item in enumerate(items):
        for rest in _orders(items[:index] + items[index + 1:]):
            yield [item] + rest


def results_text(device, readings, bench=None):
    """tests/bscan/goe_survey/results.txt, from the readings."""
    found = findings(readings, bench)
    verdicts_ = verdicts(readings, bench)
    named = {(network, position): name for network, places in named_positions(device).items()
             for position, name in places}
    lines = []
    out = lines.append
    out("What the positions of the ATF1508AS's global output enable muxes select: the readings")
    out("=" * 86)
    out("")
    out(f"Device: an {readings['part']} in {readings['package']} on the bench of ../bench.json. "
        f"Computed from readings.json")
    out("by python3 -m util.goesurvey table --write; the method is in README.txt.")
    out("")
    by_kind = collections.Counter((r['round'], r['kind']) for r in readings['records'])
    out("Designs read: " + ", ".join(f"round {number} {kind}: {count}"
                                     for (number, kind), count in sorted(by_kind.items())) + ".")
    problems = control_problems(readings, bench)
    out(f"Controls (the positions that the database names): "
        f"{'every one that the bench can move was found as named' if not problems else problems}.")
    out("")
    out("Position by position. `-`: the fuse does not program (it read back 1 where 0 was")
    out("written, in both rounds); `never`, `always`: the enable was 0, or 1, in all 176 states")
    out("of both rounds; `*`: the database has a name for the position.")
    out("")
    out("  pos  " + "".join(f"{network:20s}" for network in NETWORKS))
    width = len(device['globals']['GOE1']['mux']['fuses'])
    for position in range(width):
        row = f"  {position:3d}  "
        for network in NETWORKS:
            verdict = verdicts_[network, position][0]
            text = '-' if verdict == 'does not program' else verdict
            if (network, position) in named:
                text = named[network, position] + '*' + \
                    ('' if named[network, position] in verdict.split(' or ') else f" ({verdict})")
            row += f"{text:20s}"
        out(row.rstrip())
    out("")
    kinds = ['feedback', 'pad', 'pad or dedicated pin', 'never', 'always', 'does not program',
             'not identified']

    def kind(verdict):
        if verdict.endswith('_FB'):
            return 'feedback'
        if ' or ' in verdict:
            return 'pad or dedicated pin'
        return 'pad' if verdict.endswith('_PAD') else verdict
    counts = collections.Counter((network, kind(verdict))
                                 for (network, _), (verdict, _, _) in verdicts_.items())
    out("Counts (what the chip read, whatever the database names):")
    out("")
    out("        " + "".join(f"{k:>22s}" for k in kinds))
    for network in NETWORKS:
        out(f"  {network}  " + "".join(f"{counts[network, k]:22d}" for k in kinds))
    out("  all   " + "".join(f"{sum(counts[n, k] for n in NETWORKS):22d}" for k in kinds))
    out("")
    out("Every reading (round, design: finding):")
    out("")
    for (network, position), (verdict, times, _) in verdicts_.items():
        detail = "; ".join(f"{number} {label}: {got}"
                           for number, _, label, got in found[network, position])
        out(f"  {network} {position:2d}  {verdict:20s} read {times} times  [{detail}]")
    out("")
    out("The pattern. Feedbacks and pads of a network by the place of their macrocell in its")
    out("logic block (macrocell 1 to 16), with the block and, in brackets, the position:")
    out("")
    for network, found_groups in groups(device, verdicts_).items():
        for (kind_, index), members in sorted(found_groups.items()):
            out(f"  {network}  {kind_:8s} of macrocell {index:2d} of block  "
                + "  ".join(f"{block} [{position}]" for block, position in members))
    out("")
    same, near, total = agreement(device, verdicts_)
    out(f"Of the {total} positions that are one feedback or one pad, {same} are at a position at "
        f"which a line of the")
    out(f"interconnect has the same signal, and {near} next to one "
        f"({total - same - near} neither).")
    out("")
    not_signed = next(iter(readings['rounds'].values()))['not_signed']
    out("What these regularities say of the positions that the readings do not identify (a")
    out("prediction, not a reading):")
    out("")
    for network, position, name, why in predictions(device, verdicts_, not_signed):
        out(f"  {network} {position:2d}  {verdicts_[network, position][0]:7s} {name:10s} ({why})")
    out("")
    values, _ = database_step(device, readings, bench)
    out(f"A step of the database's build would add {sum(len(v) for v in values.values())} "
        f"values from these readings (python3 -m util.goesurvey database);")
    out("nothing has been added.")
    return "\n".join(lines) + "\n"


def rst_table(device, readings, bench=None):
    """The table of docs/schema.rst."""
    verdicts_ = verdicts(readings, bench)
    named = {(network, position): name for network, places in named_positions(device).items()
             for position, name in places}
    lines = [".. list-table::", "   :header-rows: 1", "", "   * - Position"]
    lines += [f"     - ``{network}``" for network in NETWORKS]
    for position in range(len(device['globals']['GOE1']['mux']['fuses'])):
        lines.append(f"   * - {position}")
        for network in NETWORKS:
            verdict = verdicts_[network, position][0]
            if (network, position) in named:
                name = named[network, position]
                text = f"``{name}`` *" + ('' if name in verdict.split(' or ') else f" ({verdict})")
            elif verdict == 'does not program':
                text = "—"
            elif verdict in ('never', 'always', 'not identified'):
                text = verdict
            else:
                text = f"``{verdict}``"
            lines.append(f"     - {text}")
    return "\n".join(lines) + "\n"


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
    parser.add_argument('--write', action='store_true',
                        help="for `table`: write tests/bscan/goe_survey/results.txt")
    parser.add_argument('--rst', action='store_true',
                        help="for `table`: the table of the documentation instead")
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
        text = rst_table(device, load_readings(), bench) if args.rst else \
            results_text(device, load_readings(), bench)
        if args.write:
            with open(os.path.join(survey_dir, 'results.txt'), 'w') as f:
                f.write(text)
        else:
            sys.stdout.write(text)
    elif args.command == 'database':
        values, measured = database_step(device, load_readings(), bench)
        for network in NETWORKS:
            print(f"{network}: {len(values.get(network, {}))} values: "
                  f"{', '.join(values.get(network, {}))}")
        print(f"{sum(len(found) for found in values.values())} values in all; nothing was written")


if __name__ == '__main__':
    main()
