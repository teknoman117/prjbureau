import os
import re
import json
import unittest
import collections

from . import timing, root_dir


# The parameters that are not monotonic from a faster speed grade to a slower one, as the
# datasheets print them (docs/timing.rst): (parts, the document's date, parameter, the numbers
# in the order of the grades). A change of the table that adds one or loses one is looked at.
# The ATF1508AS's document of 2022 is monotonic where its document of 2005 is not; the later
# documents of the other two parts are as the earlier ones.
NOT_MONOTONIC = {
    ('ATF1502AS', '2014-03', 'tOD1'): [2, 1.5, 6],
    ('ATF1502AS', '2021-11', 'tOD1'): [2, 1.5, 6],
    ('ATF1504AS', '2014-03', 'tOD1'): [2, 1.5, 6],
    ('ATF1504AS', '2014-03', 'tOD2'): [2.5, 2.0, 7],
    ('ATF1504AS', '2021-08', 'tOD1'): [2, 1.5, 6],
    ('ATF1504AS', '2021-08', 'tOD2'): [2.5, 2.0, 7],
    ('ATF1508AS', '2005-07', 'tOD1'): [2, 1.5, 4, 5, 6],
    ('ATF1508AS', '2005-07', 'tOD2'): [2.5, 2.0, 5, 6, 7],
    ('ATF1508AS', '2005-07', 'tSU_reg'): [3, 2, 4, 5, 6],
    ('ATF1508AS', '2005-07', 'tFSU_reg'): [3, 3, 2, 2, 3],
    ('ATF1508AS', '2005-07', 'tRD'): [1, 2, 1, 2, 2],
    ('ATF1508AS', '2005-07', 'tCOMB'): [1, 2, 1, 2, 2],
}

# The cells whose numbers differ between a part's two datasheets (docs/timing.rst): for the
# ATF1502AS(L) and the ATF1504AS(L) none.
REVISED = {
    'ATF1502AS': [],
    'ATF1504AS': [],
    'ATF1508AS': [('fMAX', '-25', {'min': 33.3}, {'min': 60}),
                  ('tOD1', '-10', {'max': 1.5}, {'max': 2.5}),
                  ('tOD2', '-10', {'max': 2.0}, {'max': 3.0}),
                  ('tSU_reg', '-10', {'min': 2}, {'min': 3})],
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
            for key in ('publisher', 'title', 'revision', 'date', 'obtained'):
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
        self.assertEqual(count, 1494)

    def test_parts_and_grades(self):
        found = {(tuple(entry['parts']), entry['source']['date']): entry['grades']
                 for entry in self.timing['documents']}
        self.assertEqual(found, {
            (('ATF1502AS', 'ATF1502ASL'), '2014-03'): ['-7', '-10', '-25'],
            (('ATF1504AS', 'ATF1504ASL'), '2014-03'): ['-7', '-10', '-25'],
            (('ATF1508AS', 'ATF1508ASL'), '2005-07'): ['-7', '-10', '-15', '-20', '-25'],
            (('ATF1502ASV',), '2006-01'): ['-15', '-20'],
            (('ATF1504ASV', 'ATF1504ASVL'), '2005-06'): ['-15', '-20'],
            (('ATF1508ASV', 'ATF1508ASVL'), '2005-07'): ['-15', '-20'],
            (('ATF1502AS', 'ATF1502ASL'), '2021-11'): ['-7', '-10', '-25'],
            (('ATF1504AS', 'ATF1504ASL'), '2021-08'): ['-7', '-10', '-25'],
            (('ATF1508AS', 'ATF1508ASL'), '2022-05'): ['-7', '-10', '-25'],
        })
        for entry in self.timing['documents']:
            # every code ordered is of a part and a grade of the datasheet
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
                                     if entry['source']['revision'].startswith('Atmel-0950P')
                                     else entry['grades'])
            # what the blocks of the timing model print is in every datasheet, but two rows
            printed = {ident for block in self.timing['model']['blocks']
                       for ident in block['parameters']}
            self.assertEqual(printed, {p['id'] for p in entry['parameters']
                                       if p['kind'] == 'internal'}
                             | ({'tOD2', 'tOD3'} if 'tOD2' not in ids else set()), entry['parts'])
        without = [entry['parts'][0] for entry in self.timing['documents']
                   if 'tOD2' not in [p['id'] for p in entry['parameters']]]
        self.assertEqual(without, ['ATF1502AS', 'ATF1502ASV', 'ATF1502AS'])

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
                        found[entry['parts'][0], entry['source']['date'], parameter['id']] = numbers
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
            self.assertEqual(agrees, timing.agrees(check))
            if check['revision'].startswith('DS2'):
                continue                # the later revisions: below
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
        self.assertEqual(sum(by_grade.values()), 255)
        # the later revisions of the three 5 V documents: the ATF1502AS(L)'s and the
        # ATF1504AS(L)'s as the earlier ones (25 of 45 each); the ATF1508AS(L)'s agrees in
        # fewer at -10 (6 of 15, where the earlier document has 13)
        later = collections.Counter((check['parts'][0], check['grade'], timing.agrees(check))
                                    for check in model['checks'] if check['revision'].startswith('DS2'))
        self.assertEqual({key: count for key, count in later.items() if key[2]}, {
            ('ATF1502AS', '-7', True): 14, ('ATF1502AS', '-10', True): 9, ('ATF1502AS', '-25', True): 2,
            ('ATF1504AS', '-7', True): 14, ('ATF1504AS', '-10', True): 9, ('ATF1504AS', '-25', True): 2,
            ('ATF1508AS', '-7', True): 14, ('ATF1508AS', '-10', True): 6, ('ATF1508AS', '-25', True): 2})
        self.assertEqual(sum(timing.agrees(check) for check in model['checks']), 223)
        self.assertEqual(len(model['checks']), 390)
        # the application note's equation for the hold time is negative everywhere, and every
        # table prints 0: the floor is this file's
        holds = [check for check in model['checks'] if check['path'] == 'tH']
        self.assertEqual(len(holds), 26)
        self.assertTrue(all(check['sum'] < 0 and check['printed'] == 0 for check in holds))
        self.assertLessEqual(max(abs(check['difference']) for check in model['checks']
                                 if not check['path'].startswith('f')), 11)


class RevisionsTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.timing = timing.load()

    def test_which_document(self):
        # the latest revision of a part by default; the latest that has the grade; one by name
        latest = timing.document(self.timing, 'ATF1508AS')
        self.assertEqual(latest['source']['revision'], 'DS20006682A')
        self.assertIs(timing.document(self.timing, 'ATF1508ASL', grade='-10'), latest)
        earlier = timing.document(self.timing, 'ATF1508AS', grade='-15')
        self.assertEqual(earlier['source']['revision'], '0784P-PLD-7/05')
        self.assertIs(timing.document(self.timing, 'ATF1508AS', revision='0784P'), earlier)
        self.assertEqual([entry['source']['date'] for entry in timing.revisions(self.timing, 'ATF1508AS')],
                         ['2005-07', '2022-05'])
        self.assertEqual(len(timing.revisions(self.timing, 'ATF1508ASV')), 1)
        for bad in (dict(revision='0995'), dict(revision='0'), dict(grade='-12')):
            with self.assertRaises(KeyError):
                timing.document(self.timing, 'ATF1508AS', **bad)
        with self.assertRaises(KeyError):
            timing.document(self.timing, 'ATF1500A')
        # a later document says which one it replaces, and that one is in the table
        revisions = {entry['source']['revision'] for entry in self.timing['documents']}
        replaced = [entry['source']['replaces'] for entry in self.timing['documents']
                    if 'replaces' in entry['source']]
        self.assertEqual(len(replaced), 3)
        self.assertLess(set(replaced), revisions)

    def test_what_differs_between_revisions(self):
        for part, expected in REVISED.items():
            found = timing.differences(self.timing, part)
            self.assertEqual([(ident, what, a, b) for _, _, ident, what, a, b in found
                              if what.startswith('-')], expected, part)
            # no row comes or goes, and but for the ATF1508AS's two grades, no grade
            self.assertEqual([d for d in found if d[3] == 'row'], [])
            self.assertEqual([(d[4], d[5]) for d in found if d[3] == 'grades'],
                             [(['-7', '-10', '-15', '-20', '-25'], ['-7', '-10', '-25'])]
                             if part == 'ATF1508AS' else [])
        # the ring oscillator cases of tests/bscan were written from the earlier ATF1508AS
        # document and stay on it (tests/bscan/pico_ring/case.py)
        earlier = timing.document(self.timing, 'ATF1508AS', revision='0784P')
        self.assertEqual([timing.number(earlier, ident, '-10') for ident in ('tOD1', 'tOD2', 'tOD3')],
                         [1.5, 2.0, 5.5])

    def test_the_choices_of_the_rules(self):
        entry = timing.document(self.timing, 'ATF1508AS', revision='0784P')
        paths = {path['id']: path for path in self.timing['model']['paths']}
        rules = {rule['id']: rule for rule in self.timing['model']['rules']}
        self.assertEqual(timing.evaluate(entry, paths['tPD1'], '-10'), 10)
        for slew, vccio, parameter, total in (('fast', '5', 'tOD1', 10), ('fast', '3.3', 'tOD2', 10.5),
                                              ('slow', '5', 'tOD3', 14), ('slow', '3.3', 'tOD3', 14)):
            choose = timing.choice(self.timing, slew, vccio)
            self.assertEqual(choose['output_delay'], parameter)
            self.assertIn(parameter, rules['output_delay']['choose'])
            self.assertIn(choose['output_enable_delay'], rules['output_enable_delay']['choose'])
            self.assertEqual(timing.evaluate(entry, paths['tPD1'], '-10', choose), total)
            # a path that has no output buffer in it is not changed
            self.assertEqual(timing.evaluate(entry, paths['tCNT'], '-10', choose), 10)
        # every parameter that a path may exchange is one that its rule chooses from
        for path in paths.values():
            for ident, rule in path.get('select', {}).items():
                self.assertIn(ident, path['add'])
                self.assertIn(ident, rules[rule]['choose'])

    def test_the_note_and_the_paths(self):
        model = self.timing['model']
        note = self.timing['notes'][0]
        ids = {parameter['id'] for entry in self.timing['documents'] for parameter in entry['parameters']}
        for path in model['paths']:
            self.assertTrue('source' in path or 'interpretation' in path, path['id'])
            if 'source' not in path:
                continue
            self.assertEqual(path['source']['note'], note['id'])
            self.assertLessEqual(path['source']['page'], note['pages'])
            equation = path['source'].get('equation')
            if equation is None:
                continue
            # the equation as printed has the path's parameters, and no other: the register's
            # own setup and hold times are printed without a mark, and the output buffer's
            # delay as a choice of three
            left, right = equation.split(' = ')
            printed = sorted(set(re.findall(r't[A-Z]+[0-9]?', right.replace('(tOD1 or tOD2 or tOD3)', 'tOD1'))))
            mine = sorted({ident.replace('_reg', '') for ident in path['add'] + path.get('subtract', [])})
            self.assertEqual(printed, mine, path['id'])
            if '(tOD1 or tOD2 or tOD3)' in right:
                self.assertEqual(path['select'], {'tOD1': 'output_delay'})
        cited = [path['id'] for path in model['paths'] if 'source' in path and 'interpretation' not in path]
        self.assertEqual(cited, ['tPD1', 'tSU', 'tCOP', 'tASU', 'tCNT', 'cascade', 'clear_global'])
        for definition in model['definitions']:
            self.assertIn(definition['id'], ids)
        self.assertEqual(len(model['definitions']), 40)
        for rule in model['rules']:
            for ident in list(rule.get('choose', ())) + rule.get('added_to', []) + \
                    ([rule['adds']] if 'adds' in rule else []):
                self.assertIn(ident, ids, rule['id'])
        self.assertEqual(model['reduced_power']['added_to'],
                         next(rule for rule in model['rules'] if rule['id'] == 'reduced_power')['added_to'])

    def test_figures(self):
        # four documents have curves of a normalised delay, six each, and they are the same
        # curves: every value within the uncertainty of the reading
        have = {entry['source']['revision']: entry['figures']['normalized_delay']
                for entry in self.timing['documents'] if entry['figures']['normalized_delay']}
        self.assertEqual(sorted(have), ['0784P-PLD-7/05', 'DS20006580A', 'DS20006619A', 'DS20006682A'])
        curves = collections.defaultdict(list)
        for revision, figures in have.items():
            self.assertEqual(sorted((figure['plots'], figure['against']) for figure in figures),
                             sorted((what, against) for what in ('tCO', 'tPD', 'tSU')
                                    for against in ('supply', 'temperature')))
            for figure in figures:
                at = [point['at'] for point in figure['points']]
                values = [point['value'] for point in figure['points']]
                self.assertEqual(at, [4.5, 4.75, 5.0, 5.25, 5.5] if figure['against'] == 'supply'
                                 else [-40, 0, 25, 75])
                # 1.00 at 5.0 V and 25 °C; a lower supply, a higher temperature: a longer delay
                reference = values[at.index(5.0 if figure['against'] == 'supply' else 25)]
                self.assertAlmostEqual(reference, 1.0, delta=figure['uncertainty'])
                self.assertEqual(values, sorted(values, reverse=figure['against'] == 'supply'))
                self.assertTrue(all(0.8 < value < 1.2 for value in values))
                curves[figure['plots'], figure['against']].append(values)
        for key, readings in curves.items():
            for values in zip(*readings):
                self.assertLessEqual(max(values) - min(values), 0.005, key)
        # the others: none in the two documents of 2014, and no delay in the three 3.3 V ones
        for entry in self.timing['documents']:
            if entry['source']['revision'] not in have:
                self.assertEqual('other' in entry['figures'], entry['parts'][0].endswith('V'),
                                 entry['parts'])


if __name__ == '__main__':
    unittest.main()
