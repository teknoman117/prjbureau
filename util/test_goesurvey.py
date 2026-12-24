import copy
import unittest

from . import bscan, database, goesurvey
from .goesurvey import Arrangement, NETWORKS


bench = bscan.load_bench()
# the device as the fitter's runs made it: the survey's own names are what is tested here
device = goesurvey.unmeasured(database.load()[bench['device']])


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
                if name in arrangement.jtag_macrocells:
                    continue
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
            self.assertEqual(len(arrangement.signed), 128 if arrangement.sign_jtag else 124)
            self.assertEqual(arrangement.sign_jtag, number in (3, 4, 8, 9))

    def test_networks_and_outputs(self):
        arrangement = Arrangement(6, bench)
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
        self.assertEqual(set(Arrangement(6, bench).code_pins + list(Arrangement(6, bench).probes.values()))
                         & set(Arrangement(7, bench).code_pins + list(Arrangement(7, bench).probes.values())),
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

    def test_the_macrocells_of_the_jtag_pins(self):
        from .fuseconv import read_jed
        import os
        with open(os.path.join(goesurvey.cases_dir, 'base.jed')) as f:
            base, _ = read_jed(f)
        positions = {network: 3 for network in NETWORKS}
        # rounds 1, 2, 5, 6 and 7: not one fuse of theirs differs from base.jed
        for number in (1, 2, 5, 6, 7):
            arrangement = Arrangement(number, bench)
            d = arrangement.build(positions)
            for name in arrangement.jtag_macrocells:
                macrocell = device['macrocells'][name]
                fuses = [fuse for option in macrocell.values()
                         if isinstance(option, dict) and 'fuses' in option
                         for fuse in option['fuses']]
                for first, last in macrocell['pterm_ranges'].values():
                    fuses += range(first, last)
                self.assertTrue(all(d.fuses[fuse] == base[fuse] for fuse in fuses), name)
        # rounds 3, 4, 8 and 9: three options and PT1, and the guard refuses anything else
        for number in (3, 4, 8, 9):
            arrangement = Arrangement(number, bench)
            d = arrangement.build(positions)
            self.assertEqual(arrangement.problems(d), [])
            self.assertEqual(d._get(device['config']['jtag_pin_func']), 'jtag')
            for name in arrangement.jtag_macrocells:
                macrocell = device['macrocells'][name]
                options = d._options(name)
                self.assertEqual((options['oe_mux'], options['pt5_mux'], options['pt5_func'],
                                  options['pt_power'], options['xor_a_mux'],
                                  options['xor_invert'], options['fb_mux']),
                                 ('GND', 'as_oe', 'oe', 'on', 'sum', 'on', 'comb'), name)
                changed = [key for key, option in macrocell.items()
                           if isinstance(option, dict) and 'fuses' in option
                           and any(d.fuses[fuse] != base[fuse] for fuse in option['fuses'])]
                self.assertEqual(sorted(changed), ['cas_mux', 'pt_power', 'xor_a_mux'], name)
                for pterm, (first, last) in macrocell['pterm_ranges'].items():
                    if pterm != 'PT1':
                        self.assertEqual(d.fuses[first:last], base[first:last], (name, pterm))

            def refused(change):
                spoiled = copy.copy(d)
                spoiled.fuses = d.fuses.copy()
                change(spoiled)
                return arrangement.problems(spoiled)
            mc = device['macrocells']
            self.assertTrue(refused(lambda s: s._set(mc['MC112']['xor_invert'], 'off')))
            self.assertTrue(refused(lambda s: s._set(mc['MC32']['oe_mux'], 'VCC_pt5')))
            self.assertTrue(refused(lambda s: s._set(mc['MC48']['pt5_func'], 'as')))
            self.assertTrue(refused(lambda s: s._set(mc['MC96']['fb_mux'], 'sync')))
            first, last = mc['MC96']['pterm_ranges']['PT2']
            self.assertTrue(refused(lambda s: s.fuses.__setitem__(first + 3, 1)))
            first, last = mc['MC48']['pterm_ranges']['PT1']
            zero = next(fuse for fuse in range(first, last) if d.fuses[fuse] == 0)
            self.assertTrue(refused(lambda s: s.fuses.__setitem__(zero, 1)))
            self.assertTrue(refused(lambda s: s._set(device['config']['jtag_pin_func'], 'user')))
            # and such a round runs no design but those for the positions that always enable
            with self.assertRaises(bscan.Refused):
                goesurvey.run(arrangement, goesurvey.designs('survey', device)[:1], 'survey')

    def test_rounds_and_the_bench(self):
        # the rounds of the bench as it was drive pins that go to its Pico now: not run again
        pico = set(goesurvey.PICO)
        self.assertEqual(pico, set(bench['do_not_drive']))
        for number in goesurvey.ROUNDS:
            arrangement = Arrangement(number, bench)
            used = set(arrangement.drivable) | set(arrangement.probes.values())
            self.assertEqual(bool(used & pico), number <= 5, number)
            self.assertEqual(bool(arrangement.bench_problems()), number <= 5)
            if number <= 5:
                with self.assertRaises(bscan.Refused):
                    goesurvey.save(arrangement, 'test', {network: 3 for network in NETWORKS})
            else:
                d = arrangement.build({network: 3 for network in NETWORKS})
                for pin in pico:
                    self.assertEqual(d._get(device['macrocells'][d.mc(pin)]['oe_mux']), 'GND')
                for label in arrangement.states():
                    self.assertFalse(set(arrangement.state(label)) & pico)

    def test_designs(self):
        controls = goesurvey.designs('controls', device)
        self.assertEqual(len(controls), 5)
        named = {(network, position) for _, positions in controls
                 for network, position in positions.items() if position is not None}
        self.assertEqual(len(named), 27)
        survey = goesurvey.designs('survey', device)
        self.assertEqual([positions for _, positions in survey],
                         [{network: p for network in NETWORKS} for p in range(27)])
        # those that the readings of the survey call for
        # (the networks that have no such position are at a named one that this bench can move)
        self.assertEqual(goesurvey.designs('jtag', device), [
            ('always 0', {'GOE1': 0, 'GOE2': 4, 'GOE3': 19, 'GOE4': 15, 'GOE5': 11, 'GOE6': 19}),
            ('always 1', {'GOE1': 6, 'GOE2': 9, 'GOE3': 22, 'GOE4': 21, 'GOE5': 11, 'GOE6': 24})])
        self.assertEqual(goesurvey.designs('ground', device), [
            ('never', {'GOE1': 5, 'GOE2': 2, 'GOE3': 1, 'GOE4': 17, 'GOE5': 2, 'GOE6': 3})])
        self.assertEqual([label for label, _ in goesurvey.designs('extra', device)],
                         ['once GOE6 25'])
        d = Arrangement(6, bench).build(goesurvey.designs('ground', device)[0][1], 'on')
        self.assertEqual({d._get(device['globals'][network]['invert']) for network in NETWORKS},
                         {'on'})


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
            self.assertEqual(len(patterns), (183 if number <= 5 else 172) if arrangement.sign_jtag
                             else (179 if number <= 5 else 168))
            inverted = ''.join('1' if bit == '0' else '0' for bit in patterns['never'])
            self.assertEqual(goesurvey.finding(arrangement, [inverted, inverted], 'on'), 'never')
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
        # too little to write anything from
        with self.assertRaises(goesurvey.StepError):
            goesurvey.database_step(device, self.readings(records), bench)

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
    """What tests/bscan/goe_survey/readings.json says, as results.txt, the documentation and
    the database have it."""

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

    def test_controls(self):
        self.assertEqual(goesurvey.control_problems(self.readings, bench, device=device), [])
        self.assertTrue(goesurvey.control_problems(
            self.readings, bench, {('GOE1', 26): 'MC3_FB'}, device=device))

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
        total = lambda kind: sum(count for (_, k), count in counts.items() if k == kind)
        self.assertEqual(total('pad'), 25)
        self.assertEqual(total('feedback'), 48)
        self.assertEqual(total('always'), 2)        # the pads of TDO and TCK
        self.assertEqual(total('never'), 9)         # three pads that cannot be moved; six grounds

    def test_the_database_is_the_fitted_database_and_the_step(self):
        committed = database.load()[bench['device']]
        again = goesurvey.unmeasured(committed)
        self.assertNotIn('measured', again)
        added = goesurvey.database_step(again, self.readings, bench)
        goesurvey.apply_step(again, added)
        self.assertEqual(again, committed)
        import json
        self.assertEqual(json.dumps(again), json.dumps(committed))
        # the step on the database that has its entries already gives the same
        twice = copy.deepcopy(committed)
        goesurvey.apply_step(twice, goesurvey.database_step(twice, self.readings, bench))
        self.assertEqual(json.dumps(twice), json.dumps(committed))
        # only the device that was read has the node
        self.assertEqual([name for name, entry in database.load().items() if 'measured' in entry],
                         [bench['device']])

    def before(self):
        """The readings of the survey proper, without the designs that it called for."""
        readings = copy.deepcopy(self.readings)
        readings['records'] = [r for r in readings['records']
                               if r['kind'] in ('controls', 'survey')]
        return readings

    def test_what_the_step_adds(self):
        added = goesurvey.database_step(device, self.readings, bench)
        measured = database.load()[bench['device']]['measured']
        self.assertEqual({network: list(names) for network, names in added['values'].items()},
                         {network: list(node['mux']) for network, node
                          in measured['globals'].items()})
        self.assertEqual(measured['absent'], {goesurvey.SURVEY: added['absent']})
        self.assertEqual(len(added['absent']), 78)
        erased = (1 << 27) - 1
        for network in NETWORKS:
            mux = device['globals'][network]['mux']
            names = added['values'][network]
            self.assertFalse(set(names) & set(mux['values']))
            self.assertFalse(set(names.values()) & set(mux['values'].values()))
            # 13 fuses of every mux are absent, and none of them is the fuse of a value
            absent = [fuse for fuse in mux['fuses'] if fuse in added['absent']]
            self.assertEqual(len(absent), 13, network)
            for value in list(names.values()) + list(mux['values'].values()):
                if value != erased:
                    self.assertNotIn(mux['fuses'][(erased ^ value).bit_length() - 1], absent)
            # every fuse of the mux is now a value's or absent: 14 positions and 13
            self.assertEqual(len(names) + len(mux['values']) - 1 + len(absent), 27, network)
            self.assertIn('GND0', names)
        # 47 from the survey proper; 4 feedbacks of the macrocells of the JTAG pins and 6
        # grounds from the designs that it called for
        self.assertEqual(sum(len(names) for names in added['values'].values()), 57)
        self.assertEqual({network: sorted(set(names) & {'MC32_FB', 'MC48_FB', 'MC96_FB', 'MC112_FB'})
                          for network, names in added['values'].items() if network in ('GOE1', 'GOE6')},
                         {'GOE1': ['MC112_FB', 'MC32_FB'], 'GOE6': ['MC48_FB', 'MC96_FB']})
        # and nothing of that from the survey proper alone: no reading showed it
        before = goesurvey.database_step(device, self.before(), bench)
        self.assertEqual(sum(len(names) for names in before['values'].values()), 47)
        self.assertEqual(before['absent'], added['absent'])
        for names in before['values'].values():
            self.assertNotIn('GND0', names)
            self.assertFalse({'MC32_FB', 'MC48_FB', 'MC96_FB', 'MC112_FB'} & set(names))

    def with_records(self, *records):
        readings = self.before()
        for record in records:
            arrangement = Arrangement(record['round'], bench)
            readings['rounds'][str(record['round'])] = {
                'code_pins': arrangement.code_pins, 'probe_pins': arrangement.probes,
                'codes': arrangement.codes, 'not_signed': arrangement.untouched,
                'states': arrangement.states()}
            readings['records'].append(record)
        return readings

    def made_up(self, number, kind, positions, truth, invert='off'):
        arrangement = Arrangement(number, bench)
        patterns = arrangement.candidates()
        flip = (lambda p: ''.join('1' if b == '0' else '0' for b in p)) if invert == 'on' \
            else (lambda p: p)
        passes = {network: flip(patterns[truth[network]]) for network in NETWORKS}
        record = {'round': number, 'kind': kind, 'label': 'made up', 'positions': positions,
                  'passes': [passes, passes]}
        if invert == 'on':
            record['invert'] = 'on'
        return record

    def test_the_step_refuses(self):
        def refused(readings):
            with self.assertRaises(goesurvey.StepError):
                goesurvey.database_step(device, readings, bench)
        # a control that does not hold
        named = {network: dict(goesurvey.named_positions(device)[network]) for network in NETWORKS}
        truth = {network: 'MC5_FB' for network in NETWORKS}
        positions = {'GOE1': 8, 'GOE2': None, 'GOE3': None, 'GOE4': None, 'GOE5': None,
                     'GOE6': None}
        refused(self.with_records(self.made_up(5, 'controls', positions, truth)))
        # two readings of a position that contradict each other
        positions = {**positions, 'GOE1': 1}
        refused(self.with_records(self.made_up(5, 'survey', positions, truth)))
        # a position that one round did not read
        fewer = self.before()
        fewer['records'] = [r for r in fewer['records']
                            if not (r['round'] == 2 and r['label'] == 'position 7')]
        refused(fewer)

    def test_what_more_readings_would_add(self):
        # the feedback of a macrocell of a JTAG pin: when two rounds that give it a code name it
        positions = {'GOE1': 0, 'GOE2': 4, 'GOE3': 17, 'GOE4': 15, 'GOE5': 3, 'GOE6': 19}
        truth = {'GOE1': 'MC112_FB', 'GOE2': 'M125_PAD', 'GOE3': 'M11_PAD',
                 'GOE4': 'M85_PAD or C2_PAD', 'GOE5': 'M128_PAD', 'GOE6': 'MC48_FB'}
        base = sum(len(names) for names in
                   goesurvey.database_step(device, self.before(), bench)['values'].values())
        one = self.with_records(self.made_up(3, 'jtag', positions, truth))
        added = goesurvey.database_step(device, one, bench)['values']
        self.assertEqual(sum(len(names) for names in added.values()), base)
        two = self.with_records(self.made_up(3, 'jtag', positions, truth),
                                self.made_up(4, 'jtag', positions, truth))
        added = goesurvey.database_step(device, two, bench)['values']
        self.assertEqual(added['GOE1']['MC112_FB'], (1 << 27) - 1 ^ 1)
        self.assertIn('MC48_FB', added['GOE6'])
        self.assertEqual(sum(len(names) for names in added.values()), base + 2)
        # the ground: when the polarity option on has been read in two rounds
        positions = goesurvey.designs('ground', device)[0][1]
        truth = {network: 'never' for network in NETWORKS}
        one = self.with_records(self.made_up(1, 'ground', positions, truth, 'on'))
        self.assertNotIn('GND0', goesurvey.database_step(device, one, bench)['values']['GOE1'])
        two = self.with_records(self.made_up(1, 'ground', positions, truth, 'on'),
                                self.made_up(2, 'ground', positions, truth, 'on'))
        added = goesurvey.database_step(device, two, bench)['values']
        self.assertEqual([added[network]['GND0'] for network in NETWORKS],
                         [(1 << 27) - 1 ^ (1 << positions[network]) for network in NETWORKS])
        # and a position that enables with the polarity on only sometimes is no ground
        truth = {**truth, 'GOE1': 'MC5_FB'}
        with self.assertRaises(goesurvey.StepError):
            goesurvey.database_step(device, self.with_records(
                self.made_up(1, 'ground', positions, truth, 'on')), bench)

    def test_pattern(self):
        # what the survey proper predicted, before the designs that it called for were read
        before = goesurvey.verdicts(self.before(), bench)
        self.assertEqual(goesurvey.agreement(device, before), (61, 13, 74))
        not_signed = self.readings['rounds']['1']['not_signed']
        predicted = {(network, position): name for network, position, name, _ in
                     goesurvey.predictions(device, before, not_signed)}
        self.assertEqual(predicted, {
            ('GOE1', 0): 'MC112_FB', ('GOE1', 6): 'MC32_FB', ('GOE6', 19): 'MC48_FB',
            ('GOE6', 24): 'MC96_FB', ('GOE1', 5): 'GND0', ('GOE2', 2): 'GND0',
            ('GOE3', 1): 'GND0', ('GOE4', 17): 'GND0', ('GOE5', 2): 'GND0',
            ('GOE6', 3): 'GND0'})
        # and what they then read: every prediction, with the feedbacks at their positions
        for (network, position), name in predicted.items():
            if name != 'GND0':
                self.assertEqual(self.verdicts[network, position][0], name)
        self.assertEqual(goesurvey.ground_positions(device, self.readings, bench),
                         {place for place, name in predicted.items() if name == 'GND0'})
        self.assertEqual(goesurvey.agreement(device, self.verdicts), (64, 14, 78))
        for network, found in goesurvey.groups(device, self.verdicts).items():
            for (kind, index), members in found.items():
                if len(members) > 1:
                    blocks = ''.join(sorted(block for block, _ in members))
                    self.assertTrue(all(b in 'ACFH' for b in blocks)
                                    or all(b in 'BDEG' for b in blocks), (network, kind, index))

    def test_results_are_the_readings(self):
        import os
        with open(os.path.join(goesurvey.survey_dir, 'results.txt')) as f:
            self.assertEqual(f.read(), goesurvey.results_text(device, self.readings, bench))
