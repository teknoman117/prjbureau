import os
import json
import hashlib
import unittest
import collections

from . import bscan, bscancase, bscandata, database


bench = bscan.load_bench()


def load(path):
    with open(path) as f:
        return json.load(f)


def step_tuple(step):
    """A step of cases.json as a case.py has it (the default cell left out of none: 'core' is
    written), written here apart from util.bscandata.step_data, which goes the other way."""
    kind = step['kind']
    cells = {'output': 'core', 'input': 'pad', 'control': 'enable'}
    pins = lambda: {pin: value for pin, value in step['pins'].items()}
    low_high = lambda r: (r['low'], r['high'])
    if kind in ('drive', 'pico_drive', 'pico_pull', 'pico_check', 'pico_read'):
        return (kind, pins())
    if kind == 'pulse':
        return (kind, step['pin'])
    if kind in ('release', 'pico_release'):
        return (kind,)
    if kind in ('check', 'read'):
        return (kind, pins(), cells[step['cell']])
    if kind == 'pico_pulses':
        return (kind, step['pin'], step['count'], step['hz'])
    if kind == 'pico_clock':
        return (kind, step['pin'], step['hz'])
    if kind == 'pico_count':
        return (kind, step['pin'], step['microseconds'],
                {outcome: low_high(step['outcomes'][outcome]) for outcome in 'AB'})
    if kind == 'pico_count_check':
        return (kind, step['pin'], step['microseconds'], low_high(step))
    if kind == 'pico_count_ratio':
        return (kind, step['pin'], step['other'], step['microseconds'],
                {outcome: low_high(step['outcomes'][outcome]) for outcome in 'AB'})
    if kind == 'wait':
        return (kind, step['seconds'])
    raise ValueError(kind)


def normal(step):
    """A step of a case.py with its pins as strings and its cell written out."""
    out = list(step)
    if step[0] in ('drive', 'check', 'read', 'pico_drive', 'pico_pull', 'pico_check', 'pico_read'):
        out[1] = {str(pin): value for pin, value in step[1].items()}
    if step[0] in ('check', 'read') and len(step) == 2:
        out.append('core')
    if step[0] in ('pulse', 'pico_pulses', 'pico_clock', 'pico_count', 'pico_count_check',
                   'pico_count_ratio'):
        out[1] = str(step[1])
    if step[0] == 'pico_count_ratio':
        out[2] = str(step[2])
    if step[0] in ('pico_count', 'pico_count_ratio'):
        out[-1] = {outcome: tuple(pair) for outcome, pair in step[-1].items()}
    if step[0] == 'pico_count_check':
        out[-1] = tuple(step[-1])
    return tuple(out)


class CasesDataTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load(bscandata.CASES)

    def test_the_files_are_what_the_tool_writes(self):
        self.assertEqual(bscandata.problems(bench), [])
        # and a file that is not is found
        text = bscandata.text_of(self.data)
        self.assertEqual(bscandata.text_of(bscandata.cases_data(bench)), text)
        self.assertNotIn(os.sep + 'home' + os.sep, text)       # no path of a machine

    def test_the_data_and_the_python_agree(self):
        # every directory and every case, in the tool's order; every step of the data is the
        # step of the case.py, kind for kind and value for value
        self.assertEqual([d['directory'] for d in self.data['directories']], bscancase.directories())
        steps = 0
        for found in self.data['directories']:
            module, cases = bscancase.load(found['directory'])
            self.assertEqual([case['name'] for case in found['cases']], [case.name for case in cases])
            self.assertEqual(found['in_session'], bool(cases) and getattr(module, 'DEFAULT', True))
            with open(os.path.join(bscancase.cases_dir, found['directory'], 'design.jed'), 'rb') as f:
                self.assertEqual(found['design_sha256'], hashlib.sha256(f.read()).hexdigest())
            self.assertEqual(found['design'], f"tests/bscan/{found['directory']}/design.jed")
            for data, case in zip(found['cases'], cases):
                self.assertEqual((data['question'], data['outcomes']), (case.question, case.outcomes))
                self.assertEqual(data['bridges'], [str(pin) for pin in case.bridges])
                self.assertEqual(data['uses_pico'], case.uses_pico())
                self.assertEqual(data['tells_apart'], case.tells_apart())
                self.assertEqual([step_tuple(step) for step in data['steps']],
                                 [normal(step) for step in case.steps], case.name)
                # which side has the pins at each reading: as the runner goes
                sampling = False
                for step in data['steps']:
                    self.assertIn(step['kind'], self.data['steps'])
                    if step['kind'] in ('drive', 'pulse'):
                        sampling = False
                    elif step['kind'] == 'release':
                        sampling = True
                    elif step['kind'] in ('check', 'read'):
                        self.assertEqual(step['mode'], 'sample' if sampling else 'extest')
                        self.assertIn(step['cell'], self.data['cells'])
                steps += len(data['steps'])
        self.assertEqual(sum(len(found['cases']) for found in self.data['directories']), 314)
        self.assertEqual(sum(len(found['cases']) for found in self.data['directories']
                             if found['in_session']), 287)
        self.assertEqual(steps, 3779)
        self.assertEqual([found['directory'] for found in self.data['directories']
                          if not found['in_session']], ['predicted', 'predicted_uim', 'selftest'])

    def test_pins_are_the_packages(self):
        pins = set(database.load()[bench['device']]['pins'][bench['package']].values())
        for found in self.data['directories']:
            for case in found['cases']:
                self.assertLessEqual(set(case['bridges']), pins)
                for step in case['steps']:
                    named = set(step.get('pins', ())) | {step[key] for key in ('pin', 'other')
                                                         if key in step}
                    self.assertLessEqual(named, pins, case['name'])


class ResultsDataTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load(bscandata.CASES)
        cls.results = load(bscandata.RESULTS)
        cls.read = load(bscandata.READ)
        with open(bscandata.RECORD) as f:
            cls.record = f.read()
        cls.python = {case.name: (directory, case) for directory in bscancase.directories()
                      for case in bscancase.load(directory)[1]}

    def test_the_readings_are_the_record(self):
        # put back together by pin, cell and control, the readings of a case are the values of
        # its line in the record, each in the order taken: nothing added, nothing left out
        lines = {number: (verdict, outcome, name, rest)
                 for number, _, verdict, outcome, name, rest in bscandata.record_lines(self.record)}
        cells = {'output': 'core', 'input': 'pad', 'control': 'enable'}
        readings = 0
        for result in self.results['results']:
            verdict, outcome, name, rest = lines[result['recorded']['line']]
            self.assertEqual((verdict, outcome, name),
                             (result['verdict'], result['outcome'], result['case']))
            directory, case = self.python[name]
            together = collections.defaultdict(list)
            for reading in result['readings']:
                kind = case.steps[reading['step']][0]
                if 'over' in reading:
                    together[reading['pin'], reading['over']['pin'], 'ratio'].append(
                        (reading['value'], reading['over']['value']))
                else:
                    together[reading['pin'], cells.get(reading['cell'], reading['cell']),
                             kind.endswith('check')].append(reading['value'])
            self.assertEqual(dict(together), bscandata.recorded_values(rest), name)
            # one reading for each pin of each step that reads, in step order
            expected = []
            for index, step in enumerate(case.steps):
                if step[0] in ('check', 'read', 'pico_check', 'pico_read'):
                    expected += [(index, str(pin)) for pin in step[1]]
                elif step[0] in ('pico_count', 'pico_count_check', 'pico_count_ratio'):
                    expected.append((index, str(step[1])))
            self.assertEqual([(r['step'], r['pin']) for r in result['readings']], expected, name)
            readings += len(result['readings'])
        self.assertEqual((len(self.results['results']), readings), (287, 2426))

    def test_the_readings_give_the_outcome_recorded(self):
        # judged as the runner judges, the readings of a case give the verdict and the outcome
        # that the record has for it (the record is the source; this is a check on the reading
        # of it)
        outcomes = collections.Counter()
        for result in self.results['results']:
            directory, case = self.python[result['case']]
            self.assertEqual(bscandata.judged(case, result['readings']),
                             (result['verdict'], result['outcome']), result['case'])
            outcomes[result['verdict'], result['outcome']] += 1
        self.assertEqual(set(verdict for verdict, _ in outcomes), {'PASS'})

    def test_a_reading_is_of_the_case_as_it_was_read(self):
        # every result is of a case that is noted as read, with the digests of today's design
        # and steps, which are those of cases.json
        designs = {case['name']: (found['design_sha256'], case['steps'])
                   for found in self.cases['directories'] for case in found['cases']}
        for result in self.results['results']:
            noted = self.read['cases'][result['case']]
            self.assertEqual(result['of'], {key: noted[key] for key in result['of']})
            self.assertEqual(result['run'], noted['run'])
            design, steps = designs[result['case']]
            text = json.dumps(steps, sort_keys=True, separators=(',', ':'))
            self.assertEqual(result['of'], {'design_sha256': design,
                                            'steps_sha256': hashlib.sha256(text.encode()).hexdigest()})
        # the cases of the session are all there, each read by the last session
        session = {case['name'] for found in self.cases['directories'] if found['in_session']
                   for case in found['cases']}
        self.assertEqual({result['case'] for result in self.results['results']}, session)
        self.assertEqual({result['run'] for result in self.results['results']}, {'pico'})
        self.assertEqual(collections.Counter(result['recorded']['run']
                                             for result in self.results['results']),
                         {'before': 131, 'wired': 85, 'pico': 71})
        # a case that has changed since it was read gets no readings
        changed = json.loads(json.dumps(self.read))
        changed['cases']['ff_edge']['steps_sha256'] = '0' * 64
        del changed['cases']['pterm_all_0']
        again = bscandata.results_data(bench, register=changed)
        missing = {entry['case']: entry for entry in again['not_given']}
        self.assertIn('changed since it was read', missing['ff_edge']['reason'])
        self.assertIn('has not been read', missing['pterm_all_0']['reason'])
        self.assertNotIn('ff_edge', {result['case'] for result in again['results']})
        self.assertEqual(len(again['results']), 285)

    def test_what_is_not_given(self):
        # the two directories that are run by name were rearranged for the bench with the Pico
        # after they were read: their lines in the record are of another arrangement
        missing = collections.Counter(entry['directory'] for entry in self.results['not_given'])
        self.assertEqual(missing, {'predicted': 8, 'predicted_uim': 19})
        for entry in self.results['not_given']:
            self.assertNotIn(entry['case'], self.read['cases'])
            self.assertEqual(entry['recorded']['run'], 'before-predicted')
            self.assertIn('needs the bench', entry['reason'])
        self.assertEqual(len(self.results['results']) + len(self.results['not_given']), 314)

    def test_the_record_s_blocks(self):
        # the blocks of result lines of the record are the ones the tool knows; another record
        # is refused
        with self.assertRaises(bscandata.NotRecorded):
            bscandata.results_data(bench, text=self.record.replace(
                '\n  PASS  A    cascade_16_to_next_block ',
                '\n\n  PASS  A    cascade_16_to_next_block ', 1))
        for run in {run for _, _, run, what in bscandata.BLOCKS if what == 'results'}:
            self.assertIn(run, self.results['runs'])
        # a line that has not the readings of its case is not made to fit
        directory, case = self.python['ff_edge']
        with self.assertRaises(bscandata.NotRecorded):
            bscandata.readings(case, bscandata.recorded_values('41:0'))
        with self.assertRaises(bscandata.NotRecorded):
            bscandata.recorded_values('expected outcome B')


class BenchDataTestCase(unittest.TestCase):
    def test_the_oscillator(self):
        device = database.load()[bench['device']]
        oscillator = bench['oscillator']
        pad = next(pad for pad, pin in device['pins'][bench['package']].items()
                   if pin == oscillator['pin'])
        # pin 83 is the first global clock's dedicated pin
        self.assertEqual(device['specials']['CLK1'], pad)
        self.assertEqual(oscillator['network'], 'GCLK1')
        self.assertEqual(oscillator['hz'], 66_600_000)
        for measured in oscillator['measured']:
            self.assertLess(abs(measured['hz'] - oscillator['hz']), 0.002 * oscillator['hz'])
        self.assertIn(oscillator['pin'], bench['board'])
        # nothing of the bench drives it
        self.assertNotIn(oscillator['pin'], bench['pico']['gpio_of_pin'])
        self.assertNotIn(int(oscillator['pin']), [bridge['to'] for bridge in bench['bridges']])
        bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        self.assertIn(f"{bsdl.length} bits at {bench['openocd']['speed_khz']} kHz",
                      oscillator['between_steps'])
        self.assertEqual(bench['led']['pin'], list(bench['do_not_drive'])[0])
        self.assertEqual(bench['marking']['speed_grade'], '-10')


if __name__ == '__main__':
    unittest.main()
