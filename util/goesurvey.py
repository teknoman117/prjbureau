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
    python3 -m util.goesurvey run ROUND --kind K    the designs that the readings of the
                                                    survey call for: jtag (rounds 3 and 4),
                                                    ground (with --invert on), extra (round 5)
    python3 -m util.goesurvey database              what fuzzers/038-goe_survey adds to the
                                                    database from the recorded readings
    python3 -m util.goesurvey evidence              ask the vendor's fitter whether it uses the
                                                    macrocells of the JTAG pins (needs it)

The designs set fuses that the database does not name, so none of this is part of the session of
util.bscancase. The readings are kept in tests/bscan/goe_survey/readings.json; everything that
`table` and `database` say is computed from that file.
"""

import os
import sys
import copy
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
PICO = ['4', '5', '6', '8', '9', '10', '11', '12', '15', '24', '33', '81']
ROUNDS = {
    1: {'code_pins': [41, 40, 39, 31, 30, 29, 28], 'probe_pins': [12, 11, 10, 22, 21, 20],
        'quiet': 'MC32', 'reverse': False},
    2: {'code_pins': [44, 45, 46, 49, 50, 58, 61], 'probe_pins': [73, 74, 75, 63, 64, 65],
        'quiet': 'MC48', 'reverse': True},
    # rounds 1 and 2 again, with a code for the four macrocells of the JTAG pins as well: for
    # the positions that always enable in rounds 1 and 2 (the designs of kind `jtag` only)
    3: {'code_pins': [41, 40, 39, 31, 30, 29, 28], 'probe_pins': [12, 11, 10, 22, 21, 20],
        'quiet': 'MC32', 'reverse': False, 'jtag': True},
    4: {'code_pins': [44, 45, 46, 49, 50, 58, 61], 'probe_pins': [73, 74, 75, 63, 64, 65],
        'quiet': 'MC48', 'reverse': True, 'jtag': True},
    # round 2 with another output where round 2 has pin 64, for a pad that only round 1 drives
    5: {'code_pins': [44, 45, 46, 49, 50, 58, 61], 'probe_pins': [73, 74, 75, 63, 77, 65],
        'quiet': 'MC96', 'reverse': False},
    # Rounds 1 to 5 are of the bench as it was until 2026-12-23, when only the LED's pin was not
    # to be driven. Twelve pins go to a Raspberry Pi Pico since, which a round must not drive;
    # the rounds for that bench have their outputs elsewhere and move fewer pads:
    6: {'code_pins': [41, 40, 39, 31, 30, 29, 28], 'probe_pins': [22, 21, 20, 17, 36, 68],
        'quiet': 'MC32', 'reverse': False, 'do_not_drive': PICO},
    7: {'code_pins': [44, 45, 46, 49, 50, 58, 61], 'probe_pins': [73, 74, 75, 63, 77, 65],
        'quiet': 'MC48', 'reverse': True, 'do_not_drive': PICO},
    # and those two with a code for the macrocells of the JTAG pins (as rounds 3 and 4)
    8: {'code_pins': [41, 40, 39, 31, 30, 29, 28], 'probe_pins': [22, 21, 20, 17, 36, 68],
        'quiet': 'MC32', 'reverse': False, 'do_not_drive': PICO, 'jtag': True},
    9: {'code_pins': [44, 45, 46, 49, 50, 58, 61], 'probe_pins': [73, 74, 75, 63, 77, 65],
        'quiet': 'MC48', 'reverse': True, 'do_not_drive': PICO, 'jtag': True},
}
# what a round with a code for the macrocells of the JTAG pins changes in them, and nothing else:
# their product terms get power, the XOR term takes the sum (as the vendor's fitter has them when
# it puts logic there with the JTAG pins kept: `python3 -m util.goesurvey evidence`), and PT1 is
# the code. Their output enable stays off.
JTAG_OPTIONS = {'pt_power': 'on', 'xor_a_mux': 'sum', 'cas_mux': 'GND'}


def apart(bench):
    """The pins of the bench that the survey leaves alone: those that are not to be driven,
    and those wired to the bench's Pico (the survey runs without it, and the boundary register
    drives such a pin only while a Pico is known to be released)."""
    return set(bench['do_not_drive']) | \
        {str(pin) for pin in bench.get('pico', {}).get('gpio_of_pin', ())}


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
        self.jtag_macrocells = [pad_macrocell[specials[name]]
                                for name in ('TDI', 'TMS', 'TCK', 'TDO')]
        self.sign_jtag = spec.get('jtag', False)
        # the macrocells of the JTAG pins are left exactly as the fitter left them, but in the
        # rounds that are there to give them a code
        self.untouched = [] if self.sign_jtag else self.jtag_macrocells
        names = list(self.device['macrocells'])
        start = names.index(spec['quiet'])
        self.codes = {}
        for index, name in enumerate(names):
            code = (index - start) % len(names)
            if spec['reverse']:
                code = int(f"{code:0{BITS}b}"[::-1], 2)
            self.codes[name] = code
        assert sorted(self.codes.values()) == list(range(1 << BITS))
        assert self.codes[spec['quiet']] == 0 and spec['quiet'] in self.jtag_macrocells
        self.signed = {name: code for name, code in self.codes.items()
                       if name not in self.untouched}
        pinout = self.device['pins'][self.bench['package']]
        self.pad_of = {pin: pad for pad, pin in pinout.items()}
        bridged = {str(b['from']): str(b['to']) for b in self.bench['bridges']}
        self.also = {pin: self.pad_of[to] for pin, to in bridged.items()}  # pin -> dedicated pad
        # the pins that the round leaves alone: those that the bench it was made for does not
        # let the boundary register drive (a round is its stimulus, whatever bench is there now)
        self.do_not_drive = set(spec.get('do_not_drive', ['4']))
        self.drivable = sorted((pin for pin in self.bsdl.output
                                if pin not in self.do_not_drive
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
    def build(self, positions, invert='off'):
        """The design that has every network at a position of its mux ({network: position};
        None: every fuse at 1), with the networks' polarity option at `invert`."""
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
            if name in self.jtag_macrocells:
                # not the fitter's output macrocell: only what JTAG_OPTIONS says, and the term
                for option_name, value in JTAG_OPTIONS.items():
                    d._set(macrocell[option_name], value)
            else:
                options = {'xor_invert': 'on'}  # the feedback is the sum, not its complement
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
            d._set(node['invert'], invert)
        return d

    def bench_problems(self):
        """Why the round cannot be run on the bench as it is now: the pins that it would drive,
        from the boundary register or from an output, and that the bench says are not to be."""
        return sorted((set(self.drivable) | set(self.probes.values())) & apart(self.bench),
                      key=int)

    def problems(self, d):
        """What is wrong with a design of this survey, beyond what util.bscan's guard checks."""
        from .fuseconv import read_jed
        device, problems = self.device, []
        with open(os.path.join(cases_dir, 'base.jed')) as f:
            base, _ = read_jed(f)
        if d._get(device['config']['jtag_pin_func']) != 'jtag':
            problems.append("jtag_pin_func is not jtag")
        def options(fuses, macrocell):
            out = {}
            for option_name, option in macrocell.items():
                if isinstance(option, dict) and 'fuses' in option:
                    number = sum(fuses[fuse] << n for n, fuse in enumerate(option['fuses']))
                    out[option_name] = next((value_name for value_name, value
                                             in option['values'].items() if value == number), None)
            return out

        for name in self.jtag_macrocells:
            macrocell = device['macrocells'][name]
            was, now = options(base, macrocell), options(d.fuses, macrocell)
            terms = {pterm: (list(base[first:last]), list(d.fuses[first:last]))
                     for pterm, (first, last) in macrocell['pterm_ranges'].items()}
            if not self.sign_jtag:
                if now != was or any(a != b for a, b in terms.values()):
                    problems.append(f"{name}, the macrocell of a JTAG pin, is not as in base.jed")
                continue
            # a round that gives these macrocells a code: exactly JTAG_OPTIONS and PT1, no more
            if now != {**was, **JTAG_OPTIONS}:
                changed = {key: now[key] for key in now if now[key] != was[key]}
                problems.append(f"{name}, the macrocell of a JTAG pin: options changed to "
                                f"{changed}, not to {JTAG_OPTIONS}")
            if now['oe_mux'] != 'GND' or (now['pt5_mux'], now['pt5_func']) != ('as_oe', 'oe'):
                problems.append(f"{name}, the macrocell of a JTAG pin, could enable its output")
            if any(a != b for pterm, (a, b) in terms.items() if pterm != 'PT1'):
                problems.append(f"{name}, the macrocell of a JTAG pin: a term but PT1 changed")
            block_name = macrocell['block']
            block = device['blocks'][block_name]
            code, expected = self.codes[name], set()
            for bit, pin in enumerate(self.code_pins):
                signal = d.net(pin)
                switch = d.switches[block_name][signal]
                if d._get(device['switches'][switch]['mux']) != signal:
                    problems.append(f"block {block_name}: {switch} does not carry {signal}")
                expected.add(block['pterm_points'][f"{switch}_{'P' if (code >> bit) & 1 else 'N'}"])
            if {n for n, bit in enumerate(terms['PT1'][1]) if bit == 0} != expected:
                problems.append(f"{name}, the macrocell of a JTAG pin: PT1 is not its code")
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
    """{network: [(position, name)]}: what the fitter's runs name, by position: the values of
    the database but those that its `measured` node says are from this survey."""
    out = {}
    measured = device.get('measured', {}).get('globals', {})
    for network in NETWORKS:
        mux = device['globals'][network]['mux']
        erased = (1 << len(mux['fuses'])) - 1
        ours = measured.get(network, {}).get('mux', {})
        out[network] = sorted(((erased ^ value).bit_length() - 1, name)
                              for name, value in mux['values'].items()
                              if value != erased and name not in ours)
    return out


def designs(kind, device, readings=None):
    """[(label, {network: position})]:

    'controls'  the positions that the fitter's names are at, five designs (a network that has
                no k-th name is left with every fuse at 1);
    'survey'    every position, the same one on all six networks, 27 designs;

    and, computed from the readings of those (`readings`):

    'jtag'      the positions that always enable and have no name, the k-th of each network in
                design k; a network that has none is at its k-th named position, as a control
                in the same design. For the rounds that give the macrocells of the JTAG pins a
                code.
    'ground'    one design: every network at its one position that never enables and has no
                name. To be read with the polarity option on as well.
    'extra'     the positions whose source only one round could move, one design each, the
                other networks at a named position."""
    named = named_positions(device)
    if kind == 'controls':
        return [(f"named {k}", {network: named[network][k][0] if k < len(named[network]) else None
                               for network in NETWORKS})
                for k in range(max(len(found) for found in named.values()))]
    if kind == 'survey':
        width = len(device['globals']['GOE1']['mux']['fuses'])
        return [(f"position {p}", {network: p for network in NETWORKS}) for p in range(width)]
    found = verdicts(readings if readings is not None else load_readings(), surveys_only=True)
    # a control in such a design: a named position whose source the bench can move
    fixed = {f"{device['specials'][name]}_PAD" for name in ('TDI', 'TMS', 'TCK', 'TDO')}
    bench = bscan.load_bench()
    fixed |= {f"{pad}_PAD" for pad, pin in device['pins'][bench['package']].items()
              if pin in apart(bench)}
    movable = {network: [position for position, name in named[network] if name not in fixed]
               for network in NETWORKS}
    control = lambda network, k: movable[network][k % len(movable[network])]
    if kind == 'jtag':
        always = {network: [position for (net, position), (verdict, _, _) in found.items()
                            if net == network and verdict == 'always'
                            and position not in dict(named[network])]
                  for network in NETWORKS}
        return [(f"always {k}", {network: always[network][k] if k < len(always[network])
                                else control(network, k) for network in NETWORKS})
                for k in range(max(len(places) for places in always.values()))]
    if kind == 'ground':
        never = {network: [position for (net, position), (verdict, _, _) in found.items()
                           if net == network and verdict == 'never'
                           and position not in dict(named[network])]
                 for network in NETWORKS}
        assert all(len(places) == 1 for places in never.values()), never
        return [("never", {network: never[network][0] for network in NETWORKS})]
    if kind == 'extra':
        once = [(network, position) for (network, position), (verdict, _, names) in found.items()
                if '_PAD' in verdict and ' or ' not in verdict
                and sum(name == verdict for name in names) == 1]
        return [(f"once {network} {position}",
                 {net: position if net == network else control(net, 2) for net in NETWORKS})
                for network, position in once]
    raise ValueError(kind)


def save(arrangement, label, positions, invert='off'):
    """Build a design and write it where util.bscan's guard lets a fuse map be programmed from;
    its path. Refuses a design that is not what the method says."""
    if arrangement.bench_problems():
        raise bscan.Refused(f"round {arrangement.number} drives pins that this bench does not let "
                            f"it drive: {', '.join(arrangement.bench_problems())}")
    d = arrangement.build(positions, invert)
    problems = arrangement.problems(d)
    if problems:
        raise bscan.Refused(f"round {arrangement.number}, {label}: {'; '.join(problems)}")
    os.makedirs(work_dir, exist_ok=True)
    path = os.path.join(work_dir, f"round{arrangement.number}-{label.replace(' ', '')}"
                                  f"{'-inverted' if invert == 'on' else ''}.jed")
    d.save(path)
    bscan.checked_fuse_map(path, arrangement.bench)
    return path


# ---- on the bench ----

def measure(chip, arrangement):
    """{network: the enable of its output in every state, as a string of 0 and 1}."""
    readings = chip.sequence([arrangement.state(label) for label in arrangement.states()])
    return {network: ''.join(str(reading[pin]['enable']) for reading in readings)
            for network, pin in arrangement.probes.items()}


def run(arrangement, chosen, kind, invert='off', out=print):
    """Program each design and read it twice; the records, which are also added to the file of
    readings. At the end the chip holds tests/bscan/base.jed. A programming that does not
    verify is gone on from only if the fuses that differ are mux fuses of the survey that read
    back 1, and never in a round that changes the macrocells of the JTAG pins: there it ends
    the run."""
    if arrangement.sign_jtag and kind != 'jtag':
        raise bscan.Refused(f"round {arrangement.number} is for the designs of kind jtag only")
    records = []
    paths = [(label, positions, save(arrangement, label, positions, invert))
             for label, positions in chosen]
    openocd, chip = bscan.connect(arrangement.bench)
    try:
        for label, positions, path in paths:
            # read here, from the file that is about to be programmed
            fuses = bscan.checked_fuse_map(path, arrangement.bench)
            option = arrangement.device['config']['jtag_pin_func']
            value = sum(fuses[fuse] << n for n, fuse in enumerate(option['fuses']))
            name = next(n for n, v in option['values'].items() if v == value)
            out(f"round {arrangement.number}, {label}"
                f"{', polarity on' if invert == 'on' else ''}: jtag_pin_func = {name}",
                flush=True)
            if name != 'jtag':
                raise bscan.Refused(path)
            chip.release()
            refused = {}
            try:
                bscan.program(openocd, path, arrangement.bench)
            except bscan.VerifyError as error:
                if arrangement.sign_jtag:
                    raise
                # fuses that read back 1 where 0 was written: leave those networks' mux alone
                # (every fuse at 1) and go on with the others
                refused = unprogrammed(arrangement, positions, error)
                out(f"    does not program (read back {error.read & 0x3f:06b}, written "
                    f"{error.want & 0x3f:06b}): {', '.join(refused)}", flush=True)
                positions = {network: None if network in refused else position
                             for network, position in positions.items()}
                path = save(arrangement, label + ' again', positions, invert)
                bscan.checked_fuse_map(path, arrangement.bench)
                bscan.program(openocd, path, arrangement.bench)
            passes = [measure(chip, arrangement) for _ in range(2)]
            chip.release()
            record = {'round': arrangement.number, 'kind': kind, 'label': label,
                      'positions': positions, 'passes': passes}
            if refused:
                record['does_not_program'] = refused
            if invert != 'off':
                record['invert'] = invert
            records.append(record)
            append(arrangement, record)
            for network in NETWORKS:
                out(f"    {network} position {positions[network]}: "
                    f"{finding(arrangement, [p[network] for p in passes], invert)}", flush=True)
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


def finding(arrangement, passes, invert='off'):
    """What a position selects, from the enable in every state, read twice: the name of the one
    source that would read so ('MC5_FB', 'M24_PAD', 'M83_PAD or R_PAD', 'never', 'always');
    'unstable' if the two readings differ; 'unknown' if nothing that the stimulus moves reads
    so. With the polarity option on the enable is the complement of the source: 'never' is
    then a source that is constantly 0, with which the output is always enabled."""
    if len(set(passes)) != 1:
        return 'unstable'
    pattern_read = passes[0]
    if invert == 'on':
        pattern_read = ''.join('1' if bit == '0' else '0' for bit in pattern_read)
    matches = [name for name, pattern in arrangement.candidates().items()
               if pattern == pattern_read]
    assert len(matches) <= 1
    return matches[0] if matches else 'unknown'


def describe(arrangement, pattern):
    """The states in which an enable was 1, for a reading that fits no source."""
    labels = arrangement.states()
    on = [label for label, bit in zip(labels, pattern) if bit == '1']
    return f"1 in {len(on)} of {len(labels)} states" + (f": {', '.join(on)}" if len(on) <= 12 else "")


_arrangements = {}


def arrangement_of(readings, number, bench=None):
    """The Arrangement of a round of the readings, which has to be the one they were read with."""
    key = (number, id(bench))
    if key not in _arrangements:
        _arrangements[key] = Arrangement(number, bench)
    arrangement = _arrangements[key]
    kept = readings['rounds'][str(number)]
    assert (kept['states'], kept['codes'], kept['code_pins'], kept['probe_pins'],
            kept['not_signed']) == (arrangement.states(), arrangement.codes,
                                    arrangement.code_pins, arrangement.probes,
                                    arrangement.untouched), \
           f"round {number} was read with another stimulus"
    return arrangement


def findings(readings, bench=None, surveys_only=False):
    """{(network, position): [(round, kind, label, finding)]} from the recorded readings
    (`surveys_only`: of the designs of kind controls and survey, rounds 1 and 2)."""
    out = collections.defaultdict(list)
    for record in readings['records']:
        number = record['round']
        if surveys_only and record['kind'] not in ('controls', 'survey'):
            continue
        arrangement = arrangement_of(readings, number, bench)
        invert = record.get('invert', 'off')
        label = record['label'] + (', polarity on' if invert == 'on' else '')
        for network, position in record.get('does_not_program', {}).items():
            out[network, position].append((number, record['kind'], label, 'does not program'))
        for network, position in record['positions'].items():
            if position is None:
                continue
            passes = [p[network] for p in record['passes']]
            found = finding(arrangement, passes, invert)
            if found == 'unknown':
                found += f" ({describe(arrangement, passes[0])})"
            out[network, position].append((number, record['kind'], label, found))
    return out


def verdicts(readings, bench=None, surveys_only=False):
    """{(network, position): (verdict, times read, [findings])}. The verdict is a source's name
    if at least one reading names it and every reading of the position is what that source
    gives in its round: its name where the round moves it, and 'never', 'always' or 'unknown'
    where the round cannot (a pad that the round does not drive, the feedback of a macrocell
    that the round gives no code). 'never', 'always' or 'does not program' (the fuse read back
    1 where 0 was written) if every reading says so; else 'not identified'."""
    out = {}
    for key, found in sorted(findings(readings, bench, surveys_only).items(),
                             key=lambda item: (item[0][0], item[0][1])):
        names = [f for _, _, _, f in found]
        sources = {f for f in names if f.endswith('_FB') or '_PAD' in f}
        if len(sources) == 1:
            source = next(iter(sources))
            verdict = source
            for number, _, _, got in found:
                moved = source in arrangement_of(readings, number, bench).candidates()
                if got != source and (moved or not (got in ('never', 'always')
                                                    or got.startswith('unknown'))):
                    verdict = 'not identified'
        elif not sources and len(set(names)) == 1 and names[0] in ('never', 'always',
                                                                   'does not program'):
            verdict = names[0]
        else:
            verdict = 'not identified'
        out[key] = (verdict, len(names), names)
    return out


def control_problems(readings, bench=None, expect=None, device=None):
    """What the readings of the named positions have that the database does not: a list, empty
    if every name that the bench can move was found, and no other."""
    bench = bench or bscan.load_bench()
    device = device or database.load()[bench['device']]
    problems = []
    found = findings(readings, bench)
    for network, named in named_positions(device).items():
        for position, name in named:
            expected = (expect or {}).get((network, position), name)
            for number, kind, label, got in found.get((network, position), []):
                arrangement = arrangement_of(readings, number, bench)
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


# ---- the step of the database's build (fuzzers/038-goe_survey) ----

SURVEY = 'tests/bscan/goe_survey'


class StepError(Exception):
    """The readings are not fit to be written into the database."""


def unmeasured(device):
    """A copy of a device without what `database_step` adds: the database as the fitter's runs
    (and the layout rule) made it."""
    device = copy.deepcopy(device)
    measured = device.pop('measured', {})
    for network, node in measured.get('globals', {}).items():
        for name in node['mux']:
            del device['globals'][network]['mux']['values'][name]
    return device


def database_step(device, readings, bench=None):
    """What the readings add to a device: {'values': {network: {name: value}}, the mux values
    that the chip showed and the fitter's runs did not; 'absent': the fuses that do not
    program}. Computed from the readings alone; StepError unless

      * the controls hold: every position that the fitter's runs name and that the bench can
        move was found as named, in every reading of it;
      * every position of every mux was read in rounds 1 and 2, and no position's readings
        contradict each other;
      * a feedback that is added was named by two rounds or more, with different codes; a pad
        by one round at least, every other reading of it being of a round that cannot move
        that pad;
      * no name is added to a mux that has it, or added twice, and no position gets a second
        name;
      * a fuse that is listed as absent read back 1 where 0 was written in every reading of it,
        two at least.

    What is not added: a position that only never or always enables. `GND0` is added for a
    network's one such position that never enables only when readings with the polarity
    option on (the output then always enabled) are there from two rounds; a feedback of a
    macrocell of a JTAG pin only when the rounds that give those macrocells a code have named
    it. Neither is predicted into the database."""
    device = unmeasured(device)

    def require(condition, message):
        if not condition:
            raise StepError(message)

    problems = control_problems(readings, bench, device=device)
    require(not problems, f"the controls do not hold: {problems[:3]}")
    found = findings(readings, bench)
    verdicts_ = verdicts(readings, bench)
    named = named_positions(device)
    values, absent = {}, []
    for network in NETWORKS:
        mux = device['globals'][network]['mux']
        erased = (1 << len(mux['fuses'])) - 1
        added = {}
        for position in range(len(mux['fuses'])):
            require((network, position) in verdicts_, f"{network} {position} was not read")
            verdict, times, names = verdicts_[network, position]
            rounds = {number: got for number, kind, _, got in found[network, position]}
            require({1, 2} <= set(rounds), f"{network} {position} was not read in rounds 1 and 2")
            require(verdict != 'not identified',
                    f"{network} {position}: its readings contradict each other: {names}")
            name = None
            if verdict == 'does not program':
                require(position not in dict(named[network]),
                        f"{network} {position} is named and does not program")
                absent.append(mux['fuses'][position])
            elif position in dict(named[network]):
                continue
            elif verdict.endswith('_FB') or (verdict.endswith('_PAD') and ' or ' not in verdict):
                naming = {number for number, _, _, got in found[network, position]
                          if got == verdict}
                if verdict.endswith('_FB') and len(naming) < 2:
                    continue
                name = verdict
            elif verdict == 'never':
                inverted = {number for number, _, label, got in found[network, position]
                            if label.endswith('polarity on') and got == 'never'}
                alone = [p for p in range(len(mux['fuses']))
                         if verdicts_[network, p][0] == 'never' and p not in dict(named[network])]
                if len(inverted) >= 2 and alone == [position]:
                    name = 'GND0'
            if name is not None:
                require(name not in mux['values'] and name not in added,
                        f"{network} would have {name} twice")
                value = erased ^ (1 << position)
                require(value not in mux['values'].values(),
                        f"{network} {position} has a name already")
                added[name] = value
        if added:
            values[network] = added
    return {'values': values, 'absent': sorted(absent)}


def apply_step(device, added):
    """Write what `database_step` returned into a device, with the node that marks it."""
    for network, names in added['values'].items():
        device['globals'][network]['mux']['values'].update(names)
    device.pop('measured', None)
    device['measured'] = {
        'globals': {network: {'mux': {name: SURVEY for name in names}}
                    for network, names in added['values'].items()},
        'absent': {SURVEY: added['absent']},
    }


def fitter_evidence(out=print):
    """Ask the vendor's fitter (it has to be there: docs/fitter.rst) whether it puts logic into
    the macrocell of a JTAG pin while the JTAG pins are kept: a flip-flop placed there by its
    node number, for each of the four; and 126 buried flip-flops that it places itself, two
    more than there are other macrocells. Prints what it made of those macrocells."""
    import subprocess
    from . import toolchain
    bench = bscan.load_bench()
    device = database.load()[bench['device']]
    target = f"{bench['device']}-{bench['package']}"
    pinout = device['pins'][bench['package']]
    names = list(device['macrocells'])
    arrangement = Arrangement(1, bench)

    def value(fuses, option):
        number = sum(fuses[fuse] << n for n, fuse in enumerate(option['fuses']))
        return next((name for name, v in option['values'].items() if v == number), None)

    def look(fuses, what):
        out(f"{what}: jtag_pin_func = {value(fuses, device['config']['jtag_pin_func'])}")
        for name in arrangement.jtag_macrocells:
            macrocell = device['macrocells'][name]
            terms = [pterm for pterm, (first, last) in macrocell['pterm_ranges'].items()
                     if fuses[first:last].any()]
            options = {key: value(fuses, macrocell[key]) for key in
                       ('pt_power', 'xor_a_mux', 'xor_invert', 'oe_mux', 'pt5_mux', 'pt5_func',
                        'fb_mux')}
            out(f"    {name}: terms in use {terms}; {options}")

    def fit(nodes, label):
        outputs = ' '.join(f"{node.split('+')[0]}.REG {node.split('+')[0]}.C" for node in nodes)
        text = (f"#$ PINS 2 CLK1+:{pinout['C1']} A+:{arrangement.code_pins[0]}\n"
                f"#$ NODES {len(nodes)} {' '.join(nodes)}\n"
                f".i 2\n.o {2 * len(nodes)}\n.type f\n.ilb CLK1 A\n.ob {outputs}\n"
                f".phase {'1' * 2 * len(nodes)}\n.p 2\n"
                f"-1 {'10' * len(nodes)}\n1- {'01' * len(nodes)}\n.e\n")
        try:
            look(toolchain.run(text, None, target, strategy={'JTAG': 'on'}, format='tt'), label)
        except (toolchain.FitterError, subprocess.CalledProcessError) as error:
            out(f"{label}: the fitter refused ({error!r})")

    for name in arrangement.jtag_macrocells:
        node = 601 + names.index(name)
        fit([f"ff+:{node}"], f"a flip-flop at node {node} ({name}), JTAG kept")
    fit([f"n{index}+" for index in range(126)], "126 buried flip-flops, JTAG kept")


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


def ground_positions(device, readings, bench=None):
    """{(network, position)} that the step names GND0: read as never enabling, and as always
    enabling with the polarity option on, in two rounds."""
    out = set()
    for network, names in database_step(device, readings, bench)['values'].items():
        if 'GND0' in names:
            mux = device['globals'][network]['mux']
            erased = (1 << len(mux['fuses'])) - 1
            out.add((network, (erased ^ names['GND0']).bit_length() - 1))
    return out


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
    grounds = ground_positions(device, readings, bench)
    for position in range(width):
        row = f"  {position:3d}  "
        for network in NETWORKS:
            verdict = verdicts_[network, position][0]
            text = '-' if verdict == 'does not program' else verdict
            if (network, position) in grounds:
                text = 'GND0 (never)'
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
    left = [item for item in predictions(device, verdicts_, not_signed)
            if (item[0], item[1]) not in grounds]
    for network, position, name, why in left:
        out(f"  {network} {position:2d}  {verdicts_[network, position][0]:7s} {name:10s} ({why})")
    if not left:
        out("  nothing: every position is a source, a ground or a fuse that does not program")
    out("")
    if grounds:
        out("GND0: the network's one position that never enables with the polarity option off was")
        out("read with the option on as well, in two rounds, and the output was then always")
        out("enabled: " + ", ".join(f"{network} {position}" for network, position in sorted(grounds))
            + ".")
        out("")
    added = database_step(device, readings, bench)
    out(f"From these readings the step of the database's build (fuzzers/038-goe_survey) names "
        f"{sum(len(v) for v in added['values'].values())}")
    out(f"mux values and lists {len(added['absent'])} fuses that do not program "
        f"(python3 -m util.goesurvey database).")
    return "\n".join(lines) + "\n"


def rst_table(device, readings, bench=None):
    """The table of docs/schema.rst."""
    verdicts_ = verdicts(readings, bench)
    named = {(network, position): name for network, places in named_positions(device).items()
             for position, name in places}
    grounds = ground_positions(device, readings, bench)
    lines = [".. list-table::", "   :header-rows: 1", "", "   * - Position"]
    lines += [f"     - ``{network}``" for network in NETWORKS]
    for position in range(len(device['globals']['GOE1']['mux']['fuses'])):
        lines.append(f"   * - {position}")
        for network in NETWORKS:
            verdict = verdicts_[network, position][0]
            if (network, position) in named:
                name = named[network, position]
                text = f"``{name}`` *" + ('' if name in verdict.split(' or ') else f" ({verdict})")
            elif (network, position) in grounds:
                text = "``GND0``"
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
    parser.add_argument('command', choices=('check', 'controls', 'run', 'table', 'database',
                                            'evidence'))
    parser.add_argument('arguments', nargs='*')
    parser.add_argument('--round', type=int, default=1, help="the round of `controls`")
    parser.add_argument('--kind', default='survey', choices=('survey', 'jtag', 'ground', 'extra'),
                        help="for `run`: which designs (default: the 27 of the survey)")
    parser.add_argument('--invert', default='off', choices=('off', 'on'),
                        help="for `run`: the networks' polarity option")
    parser.add_argument('--expect', action='append', default=[], metavar='NETWORK:POSITION=NAME',
                        help="for `controls`: expect this instead of the database's name (to see "
                             "the controls FAIL)")
    parser.add_argument('--write', action='store_true',
                        help="for `table`: write tests/bscan/goe_survey/results.txt")
    parser.add_argument('--rst', action='store_true',
                        help="for `table`: the table of the documentation instead")
    args = parser.parse_args()
    bench = bscan.load_bench()
    # the survey's own names out of the way: the fitter's names are the controls
    device = unmeasured(database.load()[bench['device']])

    if args.command == 'check':
        for number in ROUNDS:
            arrangement = Arrangement(number, bench)
            if arrangement.bench_problems():
                print(f"round {number}: not for this bench (it drives pin "
                      f"{', '.join(arrangement.bench_problems())})")
                continue
            kinds = ('jtag',) if arrangement.sign_jtag else ('controls', 'survey', 'ground',
                                                             'extra')
            count = 0
            for kind in kinds:
                for label, positions in designs(kind, device):
                    for invert in ('off', 'on') if kind == 'ground' else ('off',):
                        save(arrangement, label, positions, invert)
                        count += 1
            print(f"round {number}: {count} designs ({', '.join(kinds)}) build and may be "
                  f"programmed; {len(arrangement.states())} states, "
                  f"{len(arrangement.candidates())} sources told apart")
    elif args.command == 'evidence':
        fitter_evidence()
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
        chosen = designs(args.kind, device)
        if args.arguments[1:]:
            chosen = [chosen[int(p)] for p in args.arguments[1:]]
        run(arrangement, chosen, args.kind, args.invert)
    elif args.command == 'table':
        text = rst_table(device, load_readings(), bench) if args.rst else \
            results_text(device, load_readings(), bench)
        if args.write:
            with open(os.path.join(survey_dir, 'results.txt'), 'w') as f:
                f.write(text)
        else:
            sys.stdout.write(text)
    elif args.command == 'database':
        added = database_step(device, load_readings(), bench)
        for network in NETWORKS:
            names = added['values'].get(network, {})
            print(f"{network}: {len(names)} values: {', '.join(names)}")
        print(f"{sum(len(names) for names in added['values'].values())} values and "
              f"{len(added['absent'])} fuses that do not program; fuzzers/038-goe_survey writes "
              f"them")

if __name__ == '__main__':
    main()
