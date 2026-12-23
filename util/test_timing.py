import os
import json
import unittest
import collections

from . import timing, root_dir


# The parameters that are not monotonic from a faster speed grade to a slower one, as the
# datasheets print them (docs/timing.rst): (parts, parameter, the numbers in the order of the
# grades). A change of the table that adds one or loses one is looked at.
NOT_MONOTONIC = {
    ('ATF1502AS', 'tOD1'): [2, 1.5, 6],
    ('ATF1504AS', 'tOD1'): [2, 1.5, 6],
    ('ATF1504AS', 'tOD2'): [2.5, 2.0, 7],
    ('ATF1508AS', 'tOD1'): [2, 1.5, 4, 5, 6],
    ('ATF1508AS', 'tOD2'): [2.5, 2.0, 5, 6, 7],
    ('ATF1508AS', 'tSU_reg'): [3, 2, 4, 5, 6],
    ('ATF1508AS', 'tFSU_reg'): [3, 3, 2, 2, 3],
    ('ATF1508AS', 'tRD'): [1, 2, 1, 2, 2],
    ('ATF1508AS', 'tCOMB'): [1, 2, 1, 2, 2],
}


class TimingTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.timing = timing.load()

    def test_fits_the_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        with open(os.path.join(root_dir, 'timing.schema.json')) as f:
            schema = json.load(f)
        validator = jsonschema.Draft201909Validator(schema)
        self.assertEqual([error.message for error in validator.iter_errors(self.timing)], [])

    def test_every_number_is_cited(self):
        count = 0
        for entry in self.timing['documents']:
            source = entry['source']
            for key in ('publisher', 'title', 'revision', 'obtained'):
                self.assertTrue(source[key].strip(), entry['parts'])
            for parameter in entry['parameters']:
                self.assertTrue(parameter['table'].strip(), parameter['id'])
                self.assertGreaterEqual(parameter['page'], 1, parameter['id'])
                if parameter['kind'] != 'power-down':
                    self.assertEqual(list(parameter['values']), entry['grades'], parameter['id'])
                count += sum(len(value) for value in parameter['values'].values())
            for cited in (entry['conditions']['operating'], entry['conditions']['output_load'],
                          entry['conditions']['input'], entry['ordering'], entry['model']):
                self.assertGreaterEqual(cited['page'], 1)
                self.assertTrue(cited.get('table') or cited.get('figure'))
        self.assertEqual(count, 987)

    def test_parts_and_grades(self):
        found = {tuple(entry['parts']): entry['grades'] for entry in self.timing['documents']}
        self.assertEqual(found, {
            ('ATF1502AS', 'ATF1502ASL'): ['-7', '-10', '-25'],
            ('ATF1504AS', 'ATF1504ASL'): ['-7', '-10', '-25'],
            ('ATF1508AS', 'ATF1508ASL'): ['-7', '-10', '-15', '-20', '-25'],
            ('ATF1502ASV',): ['-15', '-20'],
            ('ATF1504ASV', 'ATF1504ASVL'): ['-15', '-20'],
            ('ATF1508ASV', 'ATF1508ASVL'): ['-15', '-20'],
        })
        for entry in self.timing['documents']:
            # a part is in one datasheet, and every code ordered is of a part and a grade of it
            for code in entry['ordering']['codes']:
                self.assertIn(code['part'], entry['parts'])
                self.assertIn(code['grade'], entry['grades'])
            self.assertEqual(entry['device'], entry['parts'][0].rstrip('VL')[:9])

    def test_parameters(self):
        for entry in self.timing['documents']:
            ids = [parameter['id'] for parameter in entry['parameters']]
            self.assertEqual(len(ids), len(set(ids)), entry['parts'])
            for parameter in entry['parameters']:
                # an id is the symbol, but for the register's own setup and hold times
                self.assertIn(parameter['id'], (parameter['symbol'], parameter['symbol'] + '_reg'))
                self.assertEqual(parameter['unit'] == 'MHz', parameter['symbol'].startswith('f'))
                if parameter['kind'] == 'power-down':
                    # the ATF1504AS's power-down table has five grades, its AC table three
                    self.assertEqual(list(parameter['values']),
                                     ['-7', '-10', '-15', '-20', '-25']
                                     if entry['parts'][0] == 'ATF1504AS' else entry['grades'])
            # what the blocks of the timing model print is in every datasheet, but two rows
            printed = {ident for block in self.timing['model']['blocks']
                       for ident in block['parameters']}
            self.assertEqual(printed, {p['id'] for p in entry['parameters']
                                       if p['kind'] == 'internal'}
                             | ({'tOD2', 'tOD3'} if 'tOD2' not in ids else set()), entry['parts'])
        without = [entry['parts'][0] for entry in self.timing['documents']
                   if 'tOD2' not in [p['id'] for p in entry['parameters']]]
        self.assertEqual(without, ['ATF1502AS', 'ATF1502ASV'])

    def test_monotonic_but_where_the_datasheets_are_not(self):
        found = {}
        for entry in self.timing['documents']:
            for parameter in entry['parameters']:
                for bound in ('min', 'max'):
                    numbers = [value[bound] for value in parameter['values'].values()
                               if bound in value]
                    if len(numbers) != len(parameter['values']):
                        continue        # tPD1, tPD2: a minimum at one grade only
                    rising = all(a <= b for a, b in zip(numbers, numbers[1:]))
                    falling = all(a >= b for a, b in zip(numbers, numbers[1:]))
                    # a slower grade: a longer time, a lower frequency
                    if not (falling if parameter['unit'] == 'MHz' else rising):
                        found[entry['parts'][0], parameter['id']] = numbers
        self.assertEqual(found, NOT_MONOTONIC)

    def test_model(self):
        model = self.timing['model']
        names = {block['name'] for block in model['blocks']} | {'input pin', 'I/O pin'}
        for block in model['blocks']:
            self.assertTrue(set(block['from']) | set(block['to']) <= names, block['name'])
            for other in block['to']:
                if other != 'I/O pin':
                    self.assertIn(block['name'], next(b for b in model['blocks']
                                                      if b['name'] == other)['from'])
        # the sums of the model beside the numbers printed: as recorded, and how many agree
        self.assertEqual(timing.checks(self.timing), model['checks'])
        by_grade = collections.Counter()
        for check in model['checks']:
            if check['path'].startswith('f'):
                agrees = abs(check['difference']) < 0.05        # the last digit printed
            else:
                agrees = check['difference'] == 0
            by_grade[check['parts'][0], check['grade'], agrees] += 1
        # the three fastest grades of the 5 V parts: every sum is the printed number, but tPD2
        # (and, at -10, the three that have the register's setup time where it is not the
        # ATF1508AS's 2 ns)
        self.assertEqual(by_grade['ATF1508AS', '-7', False], 1)
        self.assertEqual(by_grade['ATF1508AS', '-10', False], 2)
        self.assertEqual(by_grade['ATF1508AS', '-15', False], 1)
        self.assertEqual(by_grade['ATF1502AS', '-7', False], 1)
        self.assertEqual(by_grade['ATF1504AS', '-7', False], 1)
        self.assertEqual(sum(count for (_, _, agrees), count in by_grade.items() if agrees), 151)
        self.assertEqual(len(model['checks']), 255)
        self.assertLessEqual(max(abs(check['difference']) for check in model['checks']
                                 if not check['path'].startswith('f')), 11)
