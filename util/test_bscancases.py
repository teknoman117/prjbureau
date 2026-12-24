# Every case of tests/bscan/ without a chip: its design is what its case.py builds and may be
# programmed, and a stand-in for OpenOCD's Tcl server that reads back what an outcome says makes
# the case report that outcome. None of this says anything about a device.

import unittest

from . import bscan, bscancase, benchpico


bench = bscan.load_bench()


class DesignTestCase(unittest.TestCase):
    def test_options_that_share_a_fuse(self):
        # an option asked for is what the fuse map has, whatever the fitter's macrocell has for
        # the option that shares its fuse
        design = bscancase.Design(bench)
        name = design.macrocell(41, o_mux='sync', xor_a_mux='VCC_pt2', xor_invert='on')
        options = design._options(name)
        self.assertEqual((options['o_mux'], options['dfast_mux']), ('sync', 'pad'))
        self.assertEqual((options['xor_a_mux'], options['cas_mux']), ('VCC_pt2', 'sum'))
        self.assertEqual((options['xor_invert'], options['reset']), ('on', 'GND'))
        with self.assertRaises(AssertionError):
            design.macrocell(40, o_mux='sync', dfast_mux='pt2')


    def test_line_and_foldback_as_signals(self):
        design = bscancase.Design(bench)
        device = design.device
        block = device['blocks']['A']
        name = design.line('A', 2, 'GND0')
        self.assertEqual(name, block['switches'][2])
        self.assertEqual(design._get(device['switches'][name]['mux']), 'GND0')
        design.macrocell('MC3')
        design.term('MC3', 'PT1', '!' + name, design.net(44))
        design.term('MC3', 'PT2', name, 'MC5_FLB')
        # the pad's signal went to another line than the one taken
        self.assertNotEqual(design.switches['A'][design.net(44)], name)
        first, last = device['macrocells']['MC3']['pterm_ranges']['PT1']
        low = {fuse - first for fuse in range(first, last) if design.fuses[fuse] == 0}
        self.assertEqual(low, {block['pterm_points'][name + '_N'],
                               block['pterm_points'][design.switches['A'][design.net(44)] + '_P']})
        first, last = device['macrocells']['MC3']['pterm_ranges']['PT2']
        low = {fuse - first for fuse in range(first, last) if design.fuses[fuse] == 0}
        self.assertEqual(low, {block['pterm_points'][name + '_P'],
                               block['pterm_points']['MC5_FLB']})
        # a position without a name
        other = design.line('A', 36, position=7)
        fuses = device['switches'][other]['mux']['fuses']
        self.assertEqual([design.fuses[fuse] for fuse in fuses],
                         [0 if n == 7 else 1 for n in range(len(fuses))])
        with self.assertRaises(AssertionError):
            design.line('A', 36, 'GND1')


class Board(benchpico.StandIn):
    """The stand-in of the Pico's firmware, counting what a test tells it to (`edges`, or for
    a GPIO that `edges_of` names, that) and reading what a test says is wrong on a pin
    (`wrong`: {gpio: level}, also on a pin that the Pico drives: a short)."""
    edges = 0

    def __init__(self):
        super().__init__()
        self.edges_of, self.wrong = {}, {}

    def _answer(self, words):
        if words[0] == 'count':
            return f"ok {self.edges_of.get(int(words[1]), self.edges)}"
        answer = super()._answer(words)
        if words == ['read']:
            answer = 'ok ' + ''.join(str(self.wrong.get(gpio, int(digit)))
                                     for gpio, digit in enumerate(answer[3:], start=8))
        return answer


class Recorder(list):
    """A log that also notes each entry, with whose it is, in a common list."""
    def __init__(self, events, who):
        super().__init__()
        self.events, self.who = events, who

    def append(self, entry):
        super().append(entry)
        self.events.append((self.who, entry))


class CasesTestCase(unittest.TestCase):
    def test_every_design(self):
        self.assertGreaterEqual(len(bscancase.directories()), 16)
        for directory in bscancase.directories():
            self.assertEqual(bscancase.static_check(directory, bench), [], directory)

    def replay(self, case, outcome, spoil=None):
        """Run a case against the stand-ins, which read what the outcome says."""
        bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        stand_in = bscancase.StandIn(bsdl)
        openocd = stand_in.connect()
        self.addCleanup(openocd.close)
        board = Board()
        pico = benchpico.Pico(board, bench)
        chip = bscan.Chip(openocd, bsdl, forbidden=bench['do_not_drive'],
                          shared=bench['pico']['gpio_of_pin'], pico=pico)
        pico.attach(bscancase.build(self.directory_of[case.name], bench), chip)
        last = {}
        def before(case, index):
            step = case.steps[index]
            control = step[0].endswith('check')
            spoiled = spoil == ('check' if control else 'read')
            board.edges_of.clear()
            board.wrong.clear()
            if step[0] in ('pico_count', 'pico_count_check'):
                low, high = step[3] if control else step[3][outcome]
                board.edges = high + 1 if spoiled else low
                return
            if step[0] == 'pico_count_ratio':
                low, high = step[4][outcome]
                board.edges_of = {pico.gpio(step[1]): round(1000 * (low + min(high, low + 1)) / 2),
                                  pico.gpio(step[2]): 1000}
                return
            kind = 'pico' if step[0].startswith('pico_') else step[2] if len(step) > 2 else 'core'
            for pin, expected in step[1].items():
                value = expected if control else expected[outcome]
                value = {'ANY': 0, 'SAME': last.get((pin, kind), 0)}.get(value, value)
                if spoiled:
                    value = 1 - value
                last[pin, kind] = value
                if kind == 'pico':
                    board.levels[pico.gpio(pin)] = value
                    if spoiled:
                        board.wrong[pico.gpio(pin)] = value
                else:
                    stand_in.levels.setdefault(str(pin), {})[kind] = value
        result = bscancase.run_case(chip, case, before, pico, sleep=lambda seconds: None)
        self.assertEqual((board.outputs, board.clocks), ({}, {}), case.name)   # all let go
        return result

    def test_every_case_tells_its_outcomes_apart(self):
        count = 0
        self.directory_of = {}
        for directory in bscancase.directories():
            for case in bscancase.load(directory)[1]:
                self.directory_of[case.name] = directory
                same = not case.tells_apart()
                for outcome in 'AB':
                    verdict, found, _ = self.replay(case, outcome)
                    self.assertEqual((verdict, found), ('PASS', 'A=B' if same else outcome),
                                     case.name)
                # a case can fail: a control that does not hold, a reading that fits nothing
                if any(step[0].endswith('check') for step in case.steps):
                    self.assertEqual(self.replay(case, 'A', spoil='check')[0], 'FAIL', case.name)
                if same:
                    self.assertEqual(self.replay(case, 'A', spoil='read')[0], 'FAIL', case.name)
                count += 1
        self.assertGreaterEqual(count, 50)

    def test_cases_and_the_pico(self):
        cases = [(directory, case) for directory in bscancase.directories()
                 for case in bscancase.load(directory)[1]]
        # with the bench's Pico no case waits
        self.assertEqual([case.name for _, case in cases if bscancase.waiting(case, bench)], [])
        # without it: the cases that have steps for it, and those in which the boundary
        # register drives a pin that is wired to it (it does so only while the Pico is known to
        # be released)
        waits = {case.name: bscancase.waiting(case, bench, pico=False) for _, case in cases
                 if bscancase.waiting(case, bench, pico=False)}
        self.assertTrue(all(set(reasons) == {'pico'} for reasons in waits.values()))
        uses = {case.name for _, case in cases if case.uses_pico()}
        self.assertGreaterEqual(len(uses), 20)
        # they are the cases of the directories named for the Pico, and all of those
        self.assertEqual(uses, {case.name for directory, case in cases
                                if directory.startswith('pico_')})
        boundary = set(waits) - uses
        self.assertEqual(len(boundary), 22)
        self.assertTrue(all(name.startswith(('gclk', 'goe')) for name in boundary))
        shared = set(bench['pico']['gpio_of_pin'])
        for directory, case in cases:
            # no case has the boundary register drive the LED's pin, or a pin that the Pico
            # drives in the same case
            self.assertFalse(case.driven_pins() & set(bench['do_not_drive']), case.name)
            self.assertFalse(case.driven_pins() & case.pico_driven_pins(), case.name)
            self.assertLessEqual(case.pico_driven_pins(), shared - set(bench['do_not_drive']))
        for directory in bscancase.directories():
            design = bscancase.build(directory, bench)
            pico_pins = {pin for d, case in cases if d == directory
                         for pin in case.pico_driven_pins()}
            for pin in set(bench['do_not_drive']) | pico_pins:
                self.assertEqual(design._get(design.device['macrocells'][design.mc(pin)]
                                             ['oe_mux']), 'GND', (directory, pin))

    def test_without_the_pico_its_cases_wait(self):
        bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        stand_in = bscancase.StandIn(bsdl)
        openocd = stand_in.connect()
        self.addCleanup(openocd.close)
        chip = bscan.Chip(openocd, bsdl, forbidden=bench['do_not_drive'],
                          shared=bench['pico']['gpio_of_pin'])
        for directory in ('goe_sel6', 'pico_clock'):
            lines = []
            results = bscancase.run_design(openocd, chip, directory, bench, out=lines.append)
            self.assertEqual(set(results.values()), {('WAIT', None)})
            self.assertEqual(stand_in.log, [])              # not programmed, nothing driven
            self.assertTrue(all(line.startswith('WAIT ') for line in lines))

    def test_with_the_pico_it_is_released_before_the_design_is_programmed(self):
        bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        stand_in = bscancase.StandIn(bsdl)
        openocd = stand_in.connect()
        self.addCleanup(openocd.close)
        board = Board()
        pico = benchpico.Pico(board, bench)
        chip = bscan.Chip(openocd, bsdl, forbidden=bench['do_not_drive'],
                          shared=bench['pico']['gpio_of_pin'], pico=pico)
        pico.attach(bscancase.Design(bench), chip)
        pico.drive(6, 1)                                    # left over from something before
        events = []
        board.log, stand_in.log = Recorder(events, 'pico'), Recorder(events, 'chip')
        results = bscancase.run_design(openocd, chip, 'pico_clock', bench, out=lambda line: None,
                                       pico=pico)
        self.assertEqual(len(results), len(bscancase.load('pico_clock')[1]))
        programmed = next(n for n, event in enumerate(events) if event[1].startswith('svf '))
        self.assertEqual(events[:programmed], [('pico', 'release'), ('pico', 'state')])
        self.assertEqual(board.outputs, {})
        # the Pico knows the design: it does not drive a pin whose output the design enables
        with self.assertRaises(bscan.Refused):
            pico.drive(12, 1)
        # the cases ran: the Pico sent its pulses, and at the end it drives nothing
        self.assertTrue(any(event == ('pico', 'pulses 18 5 100000') for event in events))
        self.assertEqual(events[-2:], [('pico', 'release'), ('pico', 'state')])

    def test_show(self):
        design = bscancase.Design(bench)
        design.macrocell('MC1')
        name = design.show('MC1', 21)
        options = design._options(name)
        self.assertEqual((options['xor_invert'], options['oe_mux']), ('on', 'VCC_pt5'))
        self.assertIn('MC1_FB', design.switches[design.device['macrocells'][name]['block']])

    def test_a_design_end_to_end(self):
        bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        stand_in = bscancase.StandIn(bsdl)
        openocd = stand_in.connect()
        self.addCleanup(openocd.close)
        lines = []
        results = bscancase.run_design(openocd, bscan.Chip(openocd, bsdl), 'pterm', bench,
                                       out=lines.append)
        self.assertTrue(stand_in.log[0].startswith('svf '))       # programmed first
        # the stand-in reads 0 everywhere: the control of these cases does not hold
        self.assertEqual(set(results.values()), {('FAIL', None)})
        self.assertTrue(any(line.startswith('FAIL pterm_all_0') for line in lines))


if __name__ == '__main__':
    unittest.main()
