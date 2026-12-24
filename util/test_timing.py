import os
import re
import json
import math
import unittest
import collections

from . import timing, database, root_dir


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
            self.assertEqual(choose, timing.choice(self.timing, slew, vccio, entry))
            self.assertEqual(choose, timing.choice(self.timing, slew, {'5': 'core', '3.3': 'low'}[vccio]))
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


class StepsTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.timing = timing.load()
        cls.model = cls.timing['model']
        cls.steps = timing.steps(cls.timing)

    def test_the_named_paths_are_the_sums_of_their_steps(self):
        without = []
        for path in self.model['paths']:
            if 'steps' not in path:
                without.append(path['id'])
                self.assertTrue(path['not_steps'].strip())
                continue
            add, subtract = timing.step_parameters(self.timing, path)
            self.assertEqual(add, path['add'], path['id'])
            self.assertEqual(subtract, path.get('subtract', []), path['id'])
            # a parameter that a rule lets the path choose is the step's, under the same rule
            for ident, rule in path.get('select', {}).items():
                self.assertIn((ident, rule), [(self.steps[step]['parameter'], self.steps[step].get('rule'))
                                              for step in path['steps']['add']], path['id'])
            # and so the path's number is the sum of its steps' numbers, for every document,
            # grade and choice of the rules
            for entry in self.timing['documents']:
                for grade in entry['grades']:
                    for slew in ('fast', 'slow'):
                        for supply in entry['io_supply']['supplies']:
                            choose = timing.choice(self.timing, slew, supply['is'])
                            try:
                                total = sum(timing.step_delay(self.timing, entry, step, grade, choose)
                                            for step in path['steps']['add'])
                                total -= sum(timing.step_delay(self.timing, entry, step, grade, choose)
                                             for step in path['steps'].get('subtract', ()))
                            except timing.NoParameter:
                                # the ATF1502AS's documents have no tOD2 and no tOD3
                                self.assertEqual(entry['device'], 'ATF1502AS')
                                self.assertEqual(slew, 'slow')
                                with self.assertRaises(KeyError):
                                    timing.evaluate(entry, path, grade, choose)
                                continue
                            if path.get('reciprocal'):
                                total = 1000 / total
                            self.assertAlmostEqual(
                                total, timing.evaluate(entry, path, grade, choose, floor=False),
                                places=3, msg=(path['id'], entry['source']['revision'], grade))
        self.assertEqual(without, ['fMAX'])     # two external numbers, not steps

    def test_every_step_and_rule_has_its_citation(self):
        note = self.timing['notes'][0]
        ids = {parameter['id'] for entry in self.timing['documents'] for parameter in entry['parameters']}
        rules = {rule['id']: rule for rule in self.model['rules']}

        def cited(source):
            self.assertEqual(source['note'], note['id'])
            self.assertTrue(1 <= source['page'] <= note['pages'])
            self.assertTrue(source.get('table') or source.get('figure') or source.get('section'))

        for rule in self.model['rules']:
            cited(rule['source'])
        for step in self.model['steps']:
            if step['covered']:
                self.assertTrue('source' in step or 'interpretation' in step, step['id'])
                for source in ([step['source']] if 'source' in step else []) + step.get('also', []):
                    cited(source)
                if step['parameter'] is not None:
                    self.assertIn(step['parameter'], ids, step['id'])
                else:
                    self.assertTrue(step['interpretation'].startswith('Adds nothing'), step['id'])
                if 'rule' in step:
                    rule = rules[step['rule']]
                    self.assertIn(step['parameter'], list(rule.get('choose', ())) + [rule.get('adds')])
            else:
                # a step that has no parameter says so, why, and which parameters come nearest
                self.assertIsNone(step['parameter'])
                self.assertTrue(step['reason'].strip())
                self.assertLessEqual(set(step['nearest']), ids)
        # every internal parameter of the tables is the parameter of a step, or one that a
        # rule of a step chooses, or the adder
        of_steps = {step['parameter'] for step in self.model['steps']} - {None}
        for step in self.model['steps']:
            of_steps |= set(rules[step['rule']].get('choose', ())) if 'rule' in step else set()
        internal = {parameter['id'] for entry in self.timing['documents']
                    for parameter in entry['parameters'] if parameter['kind'] == 'internal'}
        self.assertEqual(of_steps, internal)
        # the steps that the model has no parameter for
        self.assertEqual([step['id'] for step in self.model['steps'] if not step['covered']],
                         ['register_in_logic', 'term_data', 'latch_open', 'global_other'])
        entry = timing.document(self.timing, 'ATF1508AS')
        for step in self.model['steps']:
            if not step['covered']:
                with self.assertRaises(timing.NoParameter):
                    timing.step_delay(self.timing, entry, step['id'], '-10')
        self.assertEqual(timing.step_delay(self.timing, entry, 'feedback', '-10'), 0)
        self.assertEqual(timing.step_delay(self.timing, entry, 'cascade', '-10', count=3), 3 * 0.8)

    def test_the_choice_by_slew_rate_and_io_supply(self):
        rules = {rule['id']: rule for rule in self.model['rules']}
        self.assertEqual(set(self.model['io_supply']), {'core', 'low'})
        for name, family in (('output_delay', 'tOD'), ('output_enable_delay', 'tZX')):
            selection = {(s['slew_rate'], s['io_supply']): s['parameter'] for s in rules[name]['selection']}
            self.assertEqual(selection, {('fast', 'core'): family + '1', ('fast', 'low'): family + '2',
                                         ('slow', 'core'): family + '3', ('slow', 'low'): family + '3'})
            # as the rule's words and its fuse options have it
            self.assertEqual(set(selection.values()), set(rules[name]['choose']))
            for slew, parameters in rules[name]['options']['slew_rate'].items():
                self.assertEqual({p for (s, _), p in selection.items() if s == slew}, set(parameters))
        # what that is for each document: its I/O supplies, which is the internal logic's, and
        # for each the parameter that the rule gives and those printed for that voltage
        odd = {}
        for entry in self.timing['documents']:
            supply = entry['io_supply']
            volts = [s['volts'] for s in supply['supplies']]
            self.assertEqual([s['is'] for s in supply['supplies']],
                             ['core' if v == supply['core'] else 'low' for v in volts])
            self.assertEqual(supply['core'], '3.3V' if entry['parts'][0].endswith('V') else '5.0V')
            ids = {parameter['id']: parameter for parameter in entry['parameters']}
            for s in supply['supplies']:
                choose = timing.choice(self.timing, 'fast', s['is'])
                for name in ('output_delay', 'output_enable_delay'):
                    self.assertEqual(s[name]['by_rule'], choose[name])
                    # the rows of the two fast delays whose printed conditions name the voltage
                    names = r'5(\.0)?V' if s['volts'] == '5.0V' else r'3\.3V'
                    printed = [ident for ident in (choose[name][:3] + '1', choose[name][:3] + '2')
                               if ident in ids and re.search(r'(= |/| or )' + names,
                                                             ids[ident]['conditions'])]
                    self.assertEqual(s[name]['by_print'], printed, entry['source']['revision'])
                    if s[name]['by_print'] != [s[name]['by_rule']]:
                        odd[entry['source']['revision'], s['volts'], name] = s[name]['by_print']
                        self.assertTrue(supply['remark'].strip())
        # where what is printed is not what the rule gives: the 3.3 V parts' rows for VCCIO =
        # 5V, and the later documents' tZX1
        self.assertEqual(odd, {
            ('1615J-PLD-01/06', '3.3V', 'output_enable_delay'): ['tZX2'],
            ('1409J-PLD-6/05', '3.3V', 'output_delay'): ['tOD2'],
            ('1409J-PLD-6/05', '3.3V', 'output_enable_delay'): ['tZX2'],
            ('1408H-PLD-7/05', '3.3V', 'output_delay'): ['tOD2'],
            ('1408H-PLD-7/05', '3.3V', 'output_enable_delay'): ['tZX2'],
            ('DS20006580A', '5.0V', 'output_enable_delay'): [],
            ('DS20006580A', '3.3V', 'output_enable_delay'): ['tZX1', 'tZX2'],
            ('DS20006682A', '5.0V', 'output_enable_delay'): [],
            ('DS20006682A', '3.3V', 'output_enable_delay'): ['tZX1', 'tZX2'],
        })
        # for the 3.3 V parts it makes no difference to a number
        for revision in ('1409J', '1408H'):
            entry = next(e for e in self.timing['documents'] if revision in e['source']['revision'])
            for grade in entry['grades']:
                self.assertEqual(timing.number(entry, 'tOD1', grade), timing.number(entry, 'tOD2', grade))
                self.assertEqual(timing.number(entry, 'tZX1', grade), timing.number(entry, 'tZX2', grade))

    def test_absent_parameters(self):
        # a document that has no row for a parameter that a rule can choose says so
        chosen = {s['parameter'] for rule in self.model['rules'] for s in rule.get('selection', ())}
        for entry in self.timing['documents']:
            ids = {parameter['id'] for parameter in entry['parameters']}
            self.assertEqual(sorted(a['id'] for a in entry.get('absent', ())), sorted(chosen - ids),
                             entry['source']['revision'])
            for absent in entry.get('absent', ()):
                self.assertEqual(entry['device'], 'ATF1502AS')
                with self.assertRaises(timing.NoParameter):
                    timing.step_delay(self.timing, entry, 'output_buffer', entry['grades'][0],
                                      {'output_delay': absent['id']})
            self.assertEqual(timing.step_delay(self.timing, entry, 'output_buffer', entry['grades'][0]),
                             timing.number(entry, 'tOD1', entry['grades'][0]))

    def test_the_cascade_count(self):
        count = next(rule for rule in self.model['rules'] if rule['id'] == 'cascade')['count']
        self.assertEqual(count['formula'], 'ceil(terms / 5)')
        self.assertEqual(count['reading']['formula'], 'lenders')
        self.assertTrue(count['reading']['never_less'])
        # the reading is never less than the note's count: a lender has at most five terms
        for lenders in range(1, 8):
            for terms in range(lenders, 5 * lenders + 1):
                self.assertGreaterEqual(lenders, math.ceil(terms / 5))

    def test_the_dedicated_inputs(self):
        db = database.load()
        devices = self.model['dedicated_inputs']['devices']
        self.assertEqual([d['device'] for d in devices], ['ATF1502AS', 'ATF1504AS', 'ATF1508AS'])
        revisions = {entry['source']['revision'] for entry in self.timing['documents']}
        for found in devices:
            device = db[found['device']]
            of_macrocells = {macrocell['pad'] for macrocell in device['macrocells'].values()}
            pads = sorted({pad for pinout in device['pins'].values() for pad in pinout} - of_macrocells)
            # the pads that are no macrocell's: four, as every datasheet counts them
            self.assertEqual([p['pad'] for p in found['pads']], pads)
            self.assertEqual(len(pads), 4)
            for p in found['pads']:
                self.assertEqual(p['specials'], sorted(name for name, pad in device['specials'].items()
                                                       if pad == p['pad']))
                networks = sorted([name for name, node in device['globals'].items()
                                   if f"{p['pad']}_PAD" in node.get('mux', {}).get('values', {})]
                                  + (['GCLR'] if device['specials']['CLR'] == p['pad'] else []))
                self.assertEqual(p['networks'], networks)
                self.assertTrue(p['printed'].startswith('INPUT/'))
            # the document's pin numbers for them, in one package, are the database's
            source = found['source']
            self.assertIn(source['revision'], revisions)
            self.assertEqual(source['pins'], {pad: device['pins'][source['package']][pad] for pad in pads})
            # the third global clock's pad is a macrocell's: not a dedicated input
            self.assertIn(device['specials']['CLK3'], of_macrocells)

    def test_the_selection_of_a_document(self):
        selection = self.timing['selection']
        self.assertEqual((selection['by'], selection['take']), ('source.date', 'latest'))
        parts = {part for entry in self.timing['documents'] for part in entry['parts']}
        expected = []
        for part in parts:
            grades = {grade for entry in timing.revisions(self.timing, part) for grade in entry['grades']}
            for grade in grades:
                expected.append((part, grade,
                                 timing.document(self.timing, part, grade=grade)['source']['revision']))
        self.assertEqual(sorted((d['part'], d['grade'], d['revision']) for d in selection['defaults']),
                         sorted(expected))
        # the rule does not hang on the order of the documents in the file
        shuffled = dict(self.timing, documents=list(reversed(self.timing['documents'])))
        for part, grade, revision in expected:
            self.assertEqual(timing.document(shuffled, part, grade=grade)['source']['revision'], revision)
        # no two documents of a part have the same date
        for part in parts:
            dates = [entry['source']['date'] for entry in timing.revisions(self.timing, part)]
            self.assertEqual(len(dates), len(set(dates)), part)

    def test_the_reduced_power_adder_and_the_pulse_widths(self):
        reduced = self.model['reduced_power']
        widths = reduced['pulse_widths']
        self.assertEqual((widths['parameters'], widths['status']), (['tACL', 'tACH'], 'open'))
        self.assertLess(set(widths['parameters']), set(reduced['added_to']))
        # the rest of what the adder is added to are parameters of steps
        of_steps = {step['parameter'] for step in self.model['steps']}
        self.assertEqual(set(reduced['added_to']) - set(widths['parameters']),
                         {'tLAD', 'tLAC', 'tIC', 'tEN', 'tSEXP'})
        self.assertLessEqual(set(reduced['added_to']) - set(widths['parameters']), of_steps)


if __name__ == '__main__':
    unittest.main()
