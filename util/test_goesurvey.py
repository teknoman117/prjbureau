import copy
import unittest

from . import bscan, database, goesurvey
from .goesurvey import Arrangement, NETWORKS


bench = bscan.load_bench()
device = database.load()[bench['device']]


def evaluate(d, arrangement, code):
    """The feedback of every macrocell of a design at a code, from its fuses alone: {name: the
    sum of its product terms}, with a term the AND of what its crosspoints at 0 select."""
    levels = {f"{arrangement.pad_of[pin]}_PAD": (code >> bit) & 1
              for bit, pin in enumerate(arrangement.code_pins)}
    out = {}
    for block_name, block in device['blocks'].items():
        line = {}
        for switch in block['switches']:
            name = d._get(device['switches'][switch]['mux'])
            line[switch] = levels.get(name, 0 if name == 'GND1' else None)
        points = {offset: name for name, offset in block['pterm_points'].items()}
        for name in block['macrocells']:
            macrocell = device['macrocells'][name]
            total = 0
            for first, last in macrocell['pterm_ranges'].values():
                low = [points[fuse - first] for fuse in range(first, last) if d.fuses[fuse] == 0]
                if len(low) == last - first:
                    continue            # the term that the fitter leaves unused: 0
                term = 1
                for point in low:
                    switch, polarity = point.rsplit('_', 1)
                    assert line[switch] is not None, (name, point)
                    term &= line[switch] if polarity == 'P' else 1 - line[switch]
                total |= term
            out[name] = total
    return out


class DesignTestCase(unittest.TestCase):
    def test_every_macrocell_answers_to_its_code(self):
        for number in goesurvey.ROUNDS:
            arrangement = Arrangement(number, bench)
            d = arrangement.build({network: 3 for network in NETWORKS})
            self.assertEqual(arrangement.problems(d), [])
            for name in arrangement.signed:
                options = d._options(name)
                self.assertEqual(
                    (options['pt1_mux'], options['xor_a_mux'], options['xor_b_mux'],
                     options['xor_invert'], options['fb_mux'], options['pt_power'],
                     options['cas_mux']),
                    ('sum', 'sum', 'VCC_pt12', 'on', 'comb', 'on', 'GND'), name)
            for code in range(128):
                on = {name for name, value in evaluate(d, arrangement, code).items() if value}
                self.assertEqual(on, {name for name, own in arrangement.signed.items()
                                      if own == code}, (number, code))
            # code 0 is the one of a macrocell that does not answer
            self.assertEqual(arrangement.codes[goesurvey.ROUNDS[number]['quiet']], 0)
            self.assertEqual(len(arrangement.signed), 124)

    def test_networks_and_outputs(self):
        arrangement = Arrangement(1, bench)
        positions = dict(zip(NETWORKS, (0, 5, 26, None, 13, 7)))
        d = arrangement.build(positions)
        for network, position in positions.items():
            node = device['globals'][network]
            self.assertEqual([d.fuses[fuse] for fuse in node['mux']['fuses']],
                             [0 if n == position else 1 for n in range(27)])
            self.assertEqual(d._get(node['invert']), 'off')
            self.assertEqual(d._get(device['macrocells'][d.mc(arrangement.probes[network])]
                                    ['oe_mux']), network)
        # nothing drives a pin that a state drives, the LED's pin or a bridge's
        for pin in arrangement.drivable + list(bench['do_not_drive']):
            self.assertEqual(d._get(device['macrocells'][d.mc(pin)]['oe_mux']), 'GND', pin)
        self.assertNotIn('4', arrangement.drivable)
        self.assertEqual(set(Arrangement(1, bench).code_pins + list(Arrangement(1, bench).probes.values()))
                         & set(Arrangement(2, bench).code_pins + list(Arrangement(2, bench).probes.values())),
                         set())

    def test_a_design_that_is_not_the_method_is_refused(self):
        arrangement = Arrangement(1, bench)
        d = arrangement.build({network: 0 for network in NETWORKS})
        spoiled = copy.copy(d)
        spoiled.fuses = d.fuses.copy()
        first, last = device['macrocells']['MC112']['pterm_ranges']['PT1']
        spoiled.fuses[first] = 1 - spoiled.fuses[first]
        self.assertTrue(any('MC112' in problem for problem in arrangement.problems(spoiled)))
        spoiled.fuses = d.fuses.copy()
        spoiled._set(device['config']['jtag_pin_func'], 'user')
        self.assertIn("jtag_pin_func is not jtag", arrangement.problems(spoiled))
        spoiled.fuses = d.fuses.copy()
        spoiled._set(device['macrocells']['MC64']['oe_mux'], 'VCC_pt5')
        self.assertTrue(any('outputs' in problem for problem in arrangement.problems(spoiled)))

    def test_designs(self):
        controls = goesurvey.designs('controls', device)
        self.assertEqual(len(controls), 5)
        named = {(network, position) for _, positions in controls
                 for network, position in positions.items() if position is not None}
        self.assertEqual(len(named), 27)
        survey = goesurvey.designs('survey', device)
        self.assertEqual([positions for _, positions in survey],
                         [{network: p for network in NETWORKS} for p in range(27)])


class FakeChip:
    """A chip that selects what `truth` says: {network: a source's name}."""
    def __init__(self, arrangement, truth, noisy=()):
        self.arrangement, self.truth, self.noisy, self.calls = arrangement, truth, noisy, 0

    def sequence(self, states):
        arrangement = self.arrangement
        self.calls += 1
        labels = arrangement.states()
        assert states == [arrangement.state(label) for label in labels]
        patterns = arrangement.candidates()
        out = []
        for index in range(len(labels)):
            reading = {}
            for network, pin in arrangement.probes.items():
                pattern = patterns.get(self.truth[network])
                bit = int(pattern[index]) if pattern else 0       # a source that cannot be moved
                if network in self.noisy and index == 5 and self.calls % 2:
                    bit = 1 - bit
                reading[pin] = {'enable': bit}
            out.append(reading)
        return out


class ReadingsTestCase(unittest.TestCase):
    def record(self, arrangement, positions, truth, kind='survey', noisy=()):
        chip = FakeChip(arrangement, truth, noisy)
        return {'round': arrangement.number, 'kind': kind, 'label': 'test',
                'positions': positions,
                'passes': [goesurvey.measure(chip, arrangement) for _ in range(2)]}

    def readings(self, records):
        rounds = {}
        for record in records:
            arrangement = Arrangement(record['round'], bench)
            rounds[str(record['round'])] = {
                'code_pins': arrangement.code_pins, 'probe_pins': arrangement.probes,
                'codes': arrangement.codes, 'not_signed': arrangement.untouched,
                'states': arrangement.states()}
        return {'rounds': rounds, 'records': records}

    def test_every_source_is_told_apart(self):
        for number in goesurvey.ROUNDS:
            arrangement = Arrangement(number, bench)
            patterns = arrangement.candidates()
            self.assertEqual(len(patterns), 179)
            for name, pattern in patterns.items():
                self.assertEqual(goesurvey.finding(arrangement, [pattern, pattern]), name)
            pattern = patterns['MC5_FB']
            other = pattern[:9] + ('1' if pattern[9] == '0' else '0') + pattern[10:]
            self.assertEqual(goesurvey.finding(arrangement, [pattern, other]), 'unstable')
            self.assertEqual(goesurvey.finding(arrangement, [other, other]), 'unknown')
            self.assertIn('M86_PAD or E1_PAD', patterns)
            self.assertIn('M85_PAD or C2_PAD', patterns)
            self.assertIn('M83_PAD or R_PAD', patterns)

    def test_survey_of_a_made_up_chip(self):
        one, two = Arrangement(1, bench), Arrangement(2, bench)
        # M3 is an output's pad in round 1, M115 in round 2; MC32 answers to nothing; M16 is the
        # LED's pad
        truth = {'GOE1': 'MC77_FB', 'GOE2': 'M3_PAD', 'GOE3': 'M115_PAD', 'GOE4': 'MC32_FB',
                 'GOE5': 'M16_PAD', 'GOE6': 'M86_PAD or E1_PAD'}
        positions = {'GOE1': 0, 'GOE2': 1, 'GOE3': 2, 'GOE4': 3, 'GOE5': 0, 'GOE6': 26}
        records = [self.record(one, positions, truth), self.record(two, positions, truth),
                   self.record(two, {**positions, 'GOE1': 1}, truth, noisy=('GOE1',))]
        verdicts = goesurvey.verdicts(self.readings(records), bench)
        self.assertEqual(verdicts['GOE1', 0][:2], ('MC77_FB', 2))
        self.assertEqual(verdicts['GOE2', 1], ('M3_PAD', 3, ['never', 'M3_PAD', 'M3_PAD']))
        self.assertEqual(verdicts['GOE3', 2][0], 'M115_PAD')
        self.assertEqual(verdicts['GOE4', 3][0], 'never')
        self.assertEqual(verdicts['GOE5', 0][0], 'never')
        self.assertEqual(verdicts['GOE6', 26][0], 'M86_PAD or E1_PAD')
        self.assertEqual(verdicts['GOE1', 1], ('not identified', 1, ['unstable']))
        values, measured = goesurvey.database_step(device, self.readings(records), bench)
        erased = (1 << 27) - 1
        self.assertEqual(values, {'GOE1': {'MC77_FB': erased ^ 1},
                                  'GOE2': {'M3_PAD': erased ^ 2}, 'GOE3': {'M115_PAD': erased ^ 4}})
        self.assertEqual(measured, {'GOE1': ['MC77_FB'], 'GOE2': ['M3_PAD'], 'GOE3': ['M115_PAD']})

    def test_a_feedback_seen_in_one_round_only_is_not_identified(self):
        one, two = Arrangement(1, bench), Arrangement(2, bench)
        positions = {network: 0 for network in NETWORKS}
        records = [self.record(one, positions, {network: 'MC5_FB' for network in NETWORKS}),
                   self.record(two, positions, {network: 'never' for network in NETWORKS})]
        self.assertEqual(goesurvey.verdicts(self.readings(records), bench)['GOE1', 0][0],
                         'not identified')

    def test_controls(self):
        arrangement = Arrangement(1, bench)
        named = goesurvey.named_positions(device)
        records = []
        for label, positions in goesurvey.designs('controls', device):
            truth = {network: dict(named[network]).get(position, 'never')
                     for network, position in positions.items()}
            truth = {network: {'E1_PAD': 'M86_PAD or E1_PAD', 'C2_PAD': 'M85_PAD or C2_PAD'}
                     .get(name, name) for network, name in truth.items()}
            records.append(self.record(arrangement, positions, truth, 'controls'))
        readings = self.readings(records)
        self.assertEqual(goesurvey.control_problems(readings, bench), [])
        # an expectation that is wrong, and a chip that is
        self.assertEqual(len(goesurvey.control_problems(
            readings, bench, {('GOE1', 26): 'MC3_FB'})), 1)
        wrong = copy.deepcopy(readings)
        wrong['records'][0]['passes'] = [
            {**p, 'GOE6': arrangement.candidates()['MC17_FB']} for p in wrong['records'][0]['passes']]
        problems = goesurvey.control_problems(wrong, bench)
        self.assertEqual(len(problems), 1)
        self.assertIn('MC16_FB', problems[0])
        # the names that this bench cannot move
        unmovable = [name for found in named.values() for _, name in found
                     if not any(name in candidate.split(' or ')
                                for candidate in arrangement.candidates())]
        self.assertEqual(sorted(unmovable),
                         ['M112_PAD', 'M16_PAD', 'M32_PAD', 'M48_PAD', 'M96_PAD'])


class VerifyTestCase(unittest.TestCase):
    def test_fuses_that_read_back_1(self):
        arrangement = Arrangement(1, bench)
        positions = {network: 0 for network in NETWORKS}
        mask = (1 << 326) - 1
        want = mask & ~0x3f
        # GOE1 is bit 5 of the word, GOE6 bit 0
        error = bscan.VerifyError("", want | 0b001101, want, mask)
        self.assertEqual(goesurvey.unprogrammed(arrangement, positions, error),
                         {'GOE3': 0, 'GOE4': 0, 'GOE6': 0})
        # a bit that is none of the survey's, a bit that read 0 where 1 was written, a
        # network that the design did not set: not explained here
        for read, written, asked in (((want | 0b000001) & ~(1 << 40), want, positions),
                                     (want, want | 0b000001, positions),
                                     (want | 0b000001, want, {**positions, 'GOE6': None})):
            with self.assertRaises(bscan.VerifyError):
                goesurvey.unprogrammed(arrangement, asked, bscan.VerifyError("", read, written, mask))


class RecordedTestCase(unittest.TestCase):
    """What tests/bscan/goe_survey/readings.json says, as results.txt and the documentation
    have it."""

    @classmethod
    def setUpClass(cls):
        cls.readings = goesurvey.load_readings()
        cls.verdicts = goesurvey.verdicts(cls.readings, bench)

    def test_every_position_twice_and_the_rounds_agree(self):
        self.assertEqual(len(self.verdicts), 6 * 27)
        for place, (verdict, times, names) in self.verdicts.items():
            self.assertGreaterEqual(times, 2, place)
            self.assertNotEqual(verdict, 'not identified', place)
            self.assertNotIn('unstable', names, place)
            self.assertFalse(any(name.startswith('unknown') for name in names), place)
        # one position's source is an output's own pad in one round: read in the other only
        self.assertEqual([place for place, (_, _, names) in self.verdicts.items()
                          if len(set(names)) > 1], [('GOE6', 25)])
        self.assertEqual(self.verdicts['GOE6', 25][0], 'M99_PAD')

    def test_controls(self):
        self.assertEqual(goesurvey.control_problems(self.readings, bench), [])
        self.assertEqual(len(goesurvey.control_problems(
            self.readings, bench, {('GOE1', 26): 'MC3_FB'})), 5)     # read five times

    def test_counts(self):
        import collections
        counts = collections.Counter()
        for (network, _), (verdict, _, _) in self.verdicts.items():
            kind = 'feedback' if verdict.endswith('_FB') else 'pad' if '_PAD' in verdict \
                else verdict
            counts[network, kind] += 1
        for network in NETWORKS:
            # fourteen fuses of a mux are there, thirteen are not
            self.assertEqual(counts[network, 'does not program'], 13, network)
        self.assertEqual(sum(count for (_, kind), count in counts.items() if kind == 'feedback'), 44)
        self.assertEqual(sum(count for (_, kind), count in counts.items() if kind == 'pad'), 25)
        self.assertEqual(sum(count for (_, kind), count in counts.items() if kind == 'never'), 9)
        self.assertEqual(sum(count for (_, kind), count in counts.items() if kind == 'always'), 6)

    def test_what_a_database_step_would_add(self):
        values, measured = goesurvey.database_step(device, self.readings, bench)
        self.assertEqual({network: len(found) for network, found in values.items()},
                         {'GOE1': 6, 'GOE2': 8, 'GOE3': 8, 'GOE4': 8, 'GOE5': 8, 'GOE6': 9})
        for network, found in values.items():
            mux = device['globals'][network]['mux']
            self.assertFalse(set(found) & set(mux['values']))
            self.assertFalse(set(found.values()) & set(mux['values'].values()))
            self.assertEqual(list(found), measured[network])
        self.assertEqual(sorted(name for found in values.values() for name in found
                                if name.endswith('_PAD')),
                         ['M120_PAD', 'M40_PAD', 'M88_PAD', 'M99_PAD'])

    def test_pattern(self):
        self.assertEqual(goesurvey.agreement(device, self.verdicts), (61, 13, 74))
        for network, found in goesurvey.groups(device, self.verdicts).items():
            for (kind, index), members in found.items():
                if len(members) > 1:
                    blocks = ''.join(sorted(block for block, _ in members))
                    self.assertTrue(all(b in 'ACFH' for b in blocks)
                                    or all(b in 'BDEG' for b in blocks), (network, kind, index))
        not_signed = self.readings['rounds']['1']['not_signed']
        predicted = {(network, position): name for network, position, name, _ in
                     goesurvey.predictions(device, self.verdicts, not_signed)}
        self.assertEqual(predicted, {
            ('GOE1', 0): 'MC112_FB', ('GOE1', 6): 'MC32_FB', ('GOE6', 19): 'MC48_FB',
            ('GOE6', 24): 'MC96_FB', ('GOE1', 5): 'GND0', ('GOE2', 2): 'GND0',
            ('GOE3', 1): 'GND0', ('GOE4', 17): 'GND0', ('GOE5', 2): 'GND0', ('GOE6', 3): 'GND0'})

    def test_results_are_the_readings(self):
        import os
        with open(os.path.join(goesurvey.survey_dir, 'results.txt')) as f:
            self.assertEqual(f.read(), goesurvey.results_text(device, self.readings, bench))
