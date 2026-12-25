"""The cases of tests/bscan/ and what they read on a chip, as data: tests/bscan/cases.json and
tests/bscan/results.json, for a reader that does not run Python (a simulator that replays the
cases against the fuse maps beside them).

    python3 -m util.bscancase data                  write both files
    python3 -m util.bscancase data --read NAME ...  after a bench run whose lines are in
                                                    results.txt: note that these directories or
                                                    cases, as they are now, are what was read
    python3 -m util.bscancase check                 ... and says if a file is not what the tool
                                                    writes

cases.json is the `case.py` of every directory, step by step: nothing in it that the Python
does not have, and util/test_bscandata.py holds the two together. Its `about` and `steps` say
what a step does.

results.json is what tests/bscan/results.txt records of the chip, reading by reading. A line
of results.txt has, for each pin and cell, the values read in the order they were taken; the
steps of the case say which reading each value is of. Nothing is taken from what a case
expects.

A reading is of a case as it was when the chip was asked. tests/bscan/read.json keeps that:
for each case that was read, a digest of its design and one of its steps as they were then. A
case that has changed since (or was never noted as read in its present form) gets no readings
in results.json: `not_given` says so, and a reading of it needs the bench.
"""

import os
import re
import json
import hashlib

from . import root_dir
from . import bscan
from . import bscancase


CASES = os.path.join(bscancase.cases_dir, 'cases.json')
RESULTS = os.path.join(bscancase.cases_dir, 'results.json')
READ = os.path.join(bscancase.cases_dir, 'read.json')
RECORD = os.path.join(bscancase.cases_dir, 'results.txt')

# the names of a pin's three boundary cells here, for util.bscan's 'core', 'pad' and 'enable'
CELLS = {'core': 'output', 'pad': 'input', 'enable': 'control'}

ABOUT_CASES = (
    "The cases of tests/bscan/, generated from the case.py of each directory by "
    "`python3 -m util.bscancase data`: do not edit. A directory has one design (`design`, the fuse "
    "map; `design_sha256` of that file) and the cases asked of it. A case is a question with two "
    "outcomes, A and B, and the steps that tell them apart. It passes if every control (`check`) "
    "reads its value and the readings (`read`) fit exactly one outcome: a reading fits an outcome "
    "if it is the outcome's value, or the value is ANY, or the value is SAME and the reading is "
    "what the same pin and cell read at the `read` before. A case whose two outcomes have the "
    "same values everywhere (`tells_apart` false) passes if the readings are those. Pins are pin "
    "numbers of the package. Before a case and after it the boundary register and the Pico drive "
    "nothing; `mode` of a reading says whether the boundary register has the pins then (`extest`: "
    "the design's outputs do not reach the pins, and a driven pin's input cell reads what is "
    "driven) or the device runs (`sample`).")

STEPS = {
    'drive': "The boundary register takes the pins over (EXTEST), or keeps them: the pins of `pins` "
             "are driven to their levels from now on, in addition to those driven already (null: "
             "that pin no more); every other pin is not driven by the register.",
    'pulse': "The pin is driven to 1 and then to 0, as two `drive` steps.",
    'release': "The boundary register gives the pins back to the device, which runs.",
    'check': "A control. Each pin's cell (`cell`) is read and has to be the value.",
    'read': "Each pin's cell is read; `pins` has for each pin the value that each outcome says: 0, "
            "1, ANY or SAME.",
    'pico_drive': "The bench's Pico drives the pins to their levels (null: that pin an input "
                  "without a pull again).",
    'pico_pull': "The Pico's pins become inputs with its pull-up or pull-down (null: without a "
                 "pull): a load of some tens of kilohms, not a driver.",
    'pico_pulses': "The Pico sends exactly `count` pulses at `hz` on the pin, which it drives low "
                   "before and after.",
    'pico_clock': "The Pico drives a clock of `hz` on the pin until the pin is released or driven.",
    'pico_release': "The Pico drives and pulls nothing.",
    'pico_check': "A control. The Pico reads each pin and it has to be the value.",
    'pico_read': "The Pico reads each pin; `pins` has the value that each outcome says.",
    'pico_count': "The Pico counts the rising edges on the pin for `microseconds`; an outcome fits "
                  "a count from its `low` to its `high`.",
    'pico_count_check': "A control. The same count has to be from `low` to `high`.",
    'pico_count_ratio': "The Pico counts the rising edges on `pin` and then on `other`, "
                        "`microseconds` each; an outcome fits if the first count over the second "
                        "is from its `low` to its `high`.",
    'wait': "That many seconds pass.",
}

CELLS_ABOUT = {
    'output': "A pin's output cell: what the design would drive on the pin, whether or not the "
              "output is enabled and whether or not the register has the pins.",
    'input': "A pin's input cell: the level on the pin.",
    'control': "A pin's control cell: the device's own enable of the pin's output, 1 for enabled.",
}


def _pins(mapping):
    return {str(pin): value for pin, value in mapping.items()}


def _range(pair):
    return {'low': pair[0], 'high': pair[1]}


def step_data(step, sampling):
    """One step of a case as an object. `sampling`: whether the device has the pins."""
    kind = step[0]
    if kind in ('drive', 'pico_drive', 'pico_pull'):
        return {'kind': kind, 'pins': _pins(step[1])}
    if kind == 'pulse':
        return {'kind': kind, 'pin': str(step[1])}
    if kind in ('release', 'pico_release'):
        return {'kind': kind}
    if kind in ('check', 'read'):
        return {'kind': kind, 'cell': CELLS[step[2] if len(step) > 2 else 'core'],
                'mode': 'sample' if sampling else 'extest', 'pins': _pins(step[1])}
    if kind in ('pico_check', 'pico_read'):
        return {'kind': kind, 'pins': _pins(step[1])}
    if kind == 'pico_pulses':
        return {'kind': kind, 'pin': str(step[1]), 'count': step[2], 'hz': step[3]}
    if kind == 'pico_clock':
        return {'kind': kind, 'pin': str(step[1]), 'hz': step[2]}
    if kind == 'pico_count':
        return {'kind': kind, 'pin': str(step[1]), 'microseconds': step[2],
                'outcomes': {outcome: _range(step[3][outcome]) for outcome in 'AB'}}
    if kind == 'pico_count_check':
        return {'kind': kind, 'pin': str(step[1]), 'microseconds': step[2], **_range(step[3])}
    if kind == 'pico_count_ratio':
        return {'kind': kind, 'pin': str(step[1]), 'other': str(step[2]), 'microseconds': step[3],
                'outcomes': {outcome: _range(step[4][outcome]) for outcome in 'AB'}}
    if kind == 'wait':
        return {'kind': kind, 'seconds': step[1]}
    raise ValueError(f"a step of an unknown kind: {step!r}")


def case_data(case):
    steps, sampling = [], False
    for step in case.steps:
        if step[0] in ('drive', 'pulse'):
            sampling = False
        elif step[0] == 'release':
            sampling = True
        steps.append(step_data(step, sampling))
    return {'name': case.name, 'question': case.question,
            'outcomes': dict(case.outcomes), 'tells_apart': case.tells_apart(),
            'bridges': [str(pin) for pin in case.bridges], 'uses_pico': case.uses_pico(),
            'steps': steps}


def cases_data(bench=None):
    """What cases.json has."""
    bench = bench or bscan.load_bench()
    directories = []
    for directory in bscancase.directories():
        module, cases = bscancase.load(directory)
        jed = os.path.join(bscancase.cases_dir, directory, 'design.jed')
        with open(jed, 'rb') as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        directories.append({
            'directory': directory,
            # the session runs every directory but those that say DEFAULT = False (run by name)
            # and the self-test's, which has no cases
            'in_session': bool(cases) and getattr(module, 'DEFAULT', True),
            'design': f"tests/bscan/{directory}/design.jed",
            'design_sha256': digest,
            'cases': [case_data(case) for case in cases],
        })
    return {'about': ABOUT_CASES, 'device': bench['device'], 'part': bench['part'],
            'package': bench['package'], 'bench': 'tests/bscan/bench.json',
            'cells': CELLS_ABOUT, 'steps': STEPS, 'directories': directories}


# -- what the chip read --

# The record, tests/bscan/results.txt, lists result lines in blocks, a blank line between. Each
# block is named here by its first case and its length, so that an edit of the record that moves
# them does not go unnoticed, with the run that it is of (RUNS) and whether its lines are a
# run's results (the others are kept beside them: a first FAIL, a first reading).
BLOCKS = [
    # (first case, lines, run, what the block is)
    ('cascade_chain', 86, 'wired', 'results'),
    ('cascade_neighbour', 108, 'before', 'results'),
    ('fastin_lends', 64, 'before', 'results'),
    ('reset_option', 1, 'first-day', 'superseded'),
    ('oe_pt5_in_sum_func_oe', 1, 'first-day', 'superseded'),
    ('ff_edge', 1, 'first-day', 'made to fail'),
    ('predicted_d_mux', 3, 'first-day', 'superseded'),
    ('pico_pulses_1', 1, 'second-image', 'superseded'),
    ('oe_pt5_in_sum_func_oe', 1, 'pico', 'results'),
    ('gclk_fourth_oscillator', 22, 'pico', 'results'),
    ('pico_pulses_1', 48, 'pico', 'results'),
    ('pico_clock_seen_1mhz', 26, 'pico-first', 'first readings'),
    ('predicted_d_mux', 8, 'before-predicted', 'results'),
    ('predicted_mc88_fb_block_b', 19, 'before-predicted', 'results'),
]

RUNS = {
    'before': {
        'date': '2026-12-23', 'what': "The session on the bench as it was before the Pico: 172 cases.",
        'bench': "The breakout board, the FT232H and the three bridges; no Pico. The chip's I/O "
                 "supply was not recorded."},
    'before-predicted': {
        'date': '2026-12-23', 'what': "The cases of `predicted` and `predicted_uim`, run by name.",
        'bench': "As `before`."},
    'wired': {
        'date': '2026-12-23', 'what': "The session after the Pico was wired: 217 cases, 22 waiting.",
        'bench': "The Pico on twelve pins, in its boot ROM (its pads' weak pull-downs on those "
                 "pins), and its regulator the chip's I/O supply: 3.3 V. Nothing on the chip's "
                 "side drove those twelve pins."},
    'pico': {
        'date': '2026-12-23', 'what': "The session with the Pico: 287 cases, none waiting.",
        'bench': "tests/bscan/bench.json as it is: the Pico with its firmware (prjbureau-bench-pico "
                 "3) as the outside driver of twelve pins, released wherever a case does not use "
                 "it; I/O supply 3.3 V."},
}

ABOUT_RESULTS = (
    "What the cases of tests/bscan/cases.json read on a chip, generated from tests/bscan/"
    "results.txt by `python3 -m util.bscancase data`: do not edit. One device was read. `results` "
    "has one entry for each case of the last session (`run`: pico), which ran every case of the "
    "session: the verdict and the outcome recorded, and the readings, one for each pin of each "
    "`check` and `read` step (and the Pico's steps of those kinds), in step order: the index of "
    "the step in the case's `steps`, the pin, the cell (output, input, control; pico: the Pico's "
    "reading of the pin; edges: its count of rising edges) and the value read. The record lists a "
    "case's line again in a later session only where it differs from the session before, and "
    "says of the others that they read the same: `recorded` has the run under which the values "
    "stand in the record and the line. Nothing here is taken from what a case expects. `of`: the "
    "digests of the case's design and steps that were read (tests/bscan/read.json), which are "
    "those of cases.json. `not_given`: the cases that have no readings here, and why.")

ABOUT_READ = (
    "Which cases of tests/bscan/ were read on the chip as they are now: for each, the run of "
    "tests/bscan/results.txt that read it, the sha256 of its design.jed and the sha256 of its "
    "steps as tests/bscan/cases.json has them (the JSON of `steps` with sorted keys and no "
    "spaces). Written by `python3 -m util.bscancase data --read` after a bench run is recorded. "
    "A case that is not here, or whose design or steps are no longer these, has no readings in "
    "tests/bscan/results.json.")

_LINE = re.compile(r'^  (PASS|FAIL)\s+(\S+)\s+(\S+)(?:\s+(.*))?$')
_TOKEN = re.compile(r'(\d+) edges over (\d+) edges:(\S+)'
                    r'|(\d+)(?: (pad|enable|pico|edges))?(\(control\))?:(\S+)')


class NotRecorded(Exception):
    """A recorded line does not have the readings that the case's steps take."""


def record_lines(text):
    """The result lines of the record: [(line number, block index, verdict, outcome, case,
    readings as text)]; a block is a run of result lines without a blank line between."""
    out, block, inside = [], -1, False
    for number, line in enumerate(text.split('\n'), start=1):
        match = _LINE.match(line)
        if match:
            if not inside:
                block += 1
            inside = True
            out.append((number, block, match[1], match[2], match[3], match[4] or ''))
        elif not line.strip():
            inside = False
        # (a line of prose under a result line belongs to it: the block goes on)
    return out


def recorded_values(text):
    """The readings of a result line: {(pin, kind, control): [values in the order taken]}, kind
    being core, pad, enable, pico or edges; a ratio is under (pin, other pin, 'ratio')."""
    values, position = {}, 0
    text = text.strip()
    while position < len(text):
        match = _TOKEN.match(text, position)
        if not match:
            raise NotRecorded(f"not readings: {text[position:position + 30]!r}")
        if match[1]:
            pairs = [item.split('=')[0].split('/') for item in match[3].split(',')]
            values[match[1], match[2], 'ratio'] = [(int(a), int(b)) for a, b in pairs]
        elif match[5] == 'edges':
            values[match[4], 'edges', bool(match[6])] = [int(v) for v in match[7].split(',')]
        else:
            if not match[7].isdigit():
                raise NotRecorded(f"not readings: {match[0]!r}")
            values[match[4], match[5] or 'core', bool(match[6])] = [int(v) for v in match[7]]
        position = match.end()
        while position < len(text) and text[position] == ' ':
            position += 1
    return values


def readings(case, values):
    """The readings of a case in step order, from the values of its recorded line; NotRecorded
    if the line does not have exactly the readings that the steps take."""
    left = {key: list(found) for key, found in values.items()}

    def take(key):
        if not left.get(key):
            raise NotRecorded(f"no reading of pin {key[0]} ({key[1]}"
                              f"{', a control' if key[2] is True else ''}) is recorded where "
                              f"the case takes one")
        return left[key].pop(0)

    out = []
    for index, step in enumerate(case.steps):
        kind = step[0]
        if kind in ('check', 'read'):
            cell = step[2] if len(step) > 2 else 'core'
            for pin in step[1]:
                out.append({'step': index, 'pin': str(pin), 'cell': CELLS[cell],
                            'value': take((str(pin), cell, kind == 'check'))})
        elif kind in ('pico_check', 'pico_read'):
            for pin in step[1]:
                out.append({'step': index, 'pin': str(pin), 'cell': 'pico',
                            'value': take((str(pin), 'pico', kind == 'pico_check'))})
        elif kind in ('pico_count', 'pico_count_check'):
            out.append({'step': index, 'pin': str(step[1]), 'cell': 'edges',
                        'value': take((str(step[1]), 'edges', kind == 'pico_count_check'))})
        elif kind == 'pico_count_ratio':
            edges, other = take((str(step[1]), str(step[2]), 'ratio'))
            out.append({'step': index, 'pin': str(step[1]), 'cell': 'edges', 'value': edges,
                        'over': {'pin': str(step[2]), 'value': other}})
    rest = {key: found for key, found in left.items() if found}
    if rest:
        key = next(iter(rest))
        raise NotRecorded(f"the record has readings that the case does not take "
                          f"(pin {key[0]}, {key[1]})")
    return out


def judged(case, found):
    """(verdict, outcome) of a case for readings, as util.bscancase.run_case judges them."""
    by_step = {}
    for reading in found:
        by_step.setdefault(reading['step'], []).append(reading)
    fits, controls, last = {'A': True, 'B': True}, True, {}
    for index, step in enumerate(case.steps):
        kind = step[0]
        taken = by_step.get(index, [])
        if kind in ('check', 'pico_check'):
            controls &= all(reading['value'] == step[1][key]
                            for reading, key in zip(taken, step[1]))
        elif kind in ('read', 'pico_read'):
            for reading, key in zip(taken, step[1]):
                for outcome in 'AB':
                    want = step[1][key][outcome]
                    if want == 'SAME':
                        want = last[reading['pin'], reading['cell']]
                    fits[outcome] &= want == 'ANY' or reading['value'] == want
                last[reading['pin'], reading['cell']] = reading['value']
        elif kind == 'pico_count_check':
            controls &= step[3][0] <= taken[0]['value'] <= step[3][1]
        elif kind == 'pico_count':
            for outcome in 'AB':
                fits[outcome] &= step[3][outcome][0] <= taken[0]['value'] <= step[3][outcome][1]
        elif kind == 'pico_count_ratio':
            over = taken[0]['over']['value']
            ratio = taken[0]['value'] / over if over else float('inf')
            for outcome in 'AB':
                fits[outcome] &= step[4][outcome][0] <= ratio <= step[4][outcome][1]
    if not controls:
        return 'FAIL', '-'
    fitting = [outcome for outcome in 'AB' if fits[outcome]]
    if len(fitting) == 2:
        return ('FAIL', '-') if case.tells_apart() else ('PASS', 'A=B')
    return ('PASS', fitting[0]) if fitting else ('FAIL', '-')


def digests(directory, case):
    """What a reading is of: the design's file and the case's steps, as digests."""
    with open(os.path.join(bscancase.cases_dir, directory, 'design.jed'), 'rb') as f:
        design = hashlib.sha256(f.read()).hexdigest()
    steps = json.dumps(case_data(case)['steps'], sort_keys=True, separators=(',', ':'))
    return {'design_sha256': design, 'steps_sha256': hashlib.sha256(steps.encode()).hexdigest()}


def read_register():
    try:
        with open(READ) as f:
            return json.load(f)
    except FileNotFoundError:
        return {'about': ABOUT_READ, 'cases': {}}


def note_read(names, run):
    """Note that the cases named (by directory or by case), as they are now, are what `run` of
    the record read. The names of the cases noted."""
    register, noted = read_register(), []
    register['about'] = ABOUT_READ
    for directory in bscancase.directories():
        for case in bscancase.load(directory)[1]:
            if directory in names or case.name in names:
                register['cases'][case.name] = {'run': run, **digests(directory, case)}
                noted.append(case.name)
    register['cases'] = dict(sorted(register['cases'].items()))
    with open(READ, 'w') as f:
        f.write(text_of(register))
    return noted


def results_data(bench=None, text=None, register=None):
    """What results.json has."""
    bench = bench or bscan.load_bench()
    if text is None:
        with open(RECORD) as f:
            text = f.read()
    register = (register or read_register())['cases']
    lines = record_lines(text)
    # the blocks are the ones this module knows
    blocks = []
    for number, block, _, _, name, _ in lines:
        if block == len(blocks):
            blocks.append([name, 0])
        blocks[block][1] += 1
    if [tuple(block) for block in blocks] != [(name, count) for name, count, _, _ in BLOCKS]:
        raise NotRecorded("the blocks of result lines in tests/bscan/results.txt are not those "
                          "that util.bscandata knows: " + repr(blocks))
    # for each case its lines that are results of a run, the last run first
    order = ['pico', 'wired', 'before', 'before-predicted']
    recorded = {}
    for number, block, verdict, outcome, name, rest in lines:
        _, _, run, what = BLOCKS[block]
        if what == 'results':
            recorded.setdefault(name, []).append((order.index(run), run, number, verdict, outcome, rest))
    results, not_given = [], []
    for directory in bscancase.directories():
        for case in bscancase.load(directory)[1]:
            found = sorted(recorded.get(case.name, []))
            if not found:
                not_given.append({'case': case.name, 'directory': directory,
                                  'reason': "The record has no line for the case."})
                continue
            _, run, number, verdict, outcome, rest = found[0]
            line = {'run': run, 'line': number}
            noted, now = register.get(case.name), digests(directory, case)
            reason = None
            if noted is None:
                reason = ("The case as it is now has not been read: the line in the record is of "
                          "the case as it was before it was rearranged.")
            elif {key: noted[key] for key in now} != now:
                reason = "The case's design or steps have changed since it was read."
            else:
                try:
                    found = readings(case, recorded_values(rest))
                except NotRecorded as problem:
                    reason = f"The record does not have the case's readings: {problem.args[0]}."
            if reason is not None:
                not_given.append({'case': case.name, 'directory': directory,
                                  'recorded': dict(line, verdict=verdict, outcome=outcome),
                                  'reason': reason + " A reading of it needs the bench."})
                continue
            results.append({'case': case.name, 'directory': directory, 'run': noted['run'],
                            'verdict': verdict, 'outcome': outcome, 'recorded': line, 'of': now,
                            'readings': found})
    return {
        'about': ABOUT_RESULTS,
        'device': bench['device'], 'part': bench['part'], 'package': bench['package'],
        'idcode': '0150803f',
        'record': 'tests/bscan/results.txt', 'cases': 'tests/bscan/cases.json',
        'read': 'tests/bscan/read.json',
        'runs': RUNS,
        'results': results,
        'not_given': not_given,
    }


def files(bench=None):
    """[(path, what the tool writes there)]."""
    bench = bench or bscan.load_bench()
    return [(CASES, cases_data(bench)), (RESULTS, results_data(bench))]


def text_of(data):
    return json.dumps(data, indent=1, ensure_ascii=False) + '\n'


def write(bench=None):
    for path, data in files(bench):
        with open(path, 'w') as f:
            f.write(text_of(data))
        yield os.path.relpath(path, root_dir)


def problems(bench=None):
    """The data files that are not what the tool writes."""
    out = []
    for path, data in files(bench):
        try:
            with open(path) as f:
                kept = f.read()
        except FileNotFoundError:
            kept = None
        if kept != text_of(data):
            out.append(f"{os.path.relpath(path, root_dir)} is not what `python3 -m "
                       f"util.bscancase data` writes")
    return out
