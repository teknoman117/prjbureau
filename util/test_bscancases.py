# Every case of tests/bscan/ without a chip: its design is what its case.py builds and may be
# programmed, and a stand-in for OpenOCD's Tcl server that reads back what an outcome says makes
# the case report that outcome. None of this says anything about a device.

import unittest

from . import bscan, bscancase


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


class CasesTestCase(unittest.TestCase):
    def test_every_design(self):
        self.assertGreaterEqual(len(bscancase.directories()), 16)
        for directory in bscancase.directories():
            self.assertEqual(bscancase.static_check(directory, bench), [], directory)

    def replay(self, case, outcome, spoil=None):
        """Run a case against the stand-in, which reads what the outcome says."""
        bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        stand_in = bscancase.StandIn(bsdl)
        openocd = stand_in.connect()
        self.addCleanup(openocd.close)
        last = {}
        def before(case, index):
            step = case.steps[index]
            kind = step[2] if len(step) > 2 else 'core'
            for pin, expected in step[1].items():
                value = expected if step[0] == 'check' else expected[outcome]
                value = {'ANY': 0, 'SAME': last.get((pin, kind), 0)}.get(value, value)
                if spoil == step[0]:
                    value = 1 - value
                last[pin, kind] = value
                stand_in.levels.setdefault(str(pin), {})[kind] = value
        return bscancase.run_case(bscan.Chip(openocd, bsdl), case, before)

    def test_every_case_tells_its_outcomes_apart(self):
        count = 0
        for directory in bscancase.directories():
            for case in bscancase.load(directory)[1]:
                same = all(step[1][pin]['A'] == step[1][pin]['B'] for step in case.steps
                           if step[0] == 'read' for pin in step[1])
                for outcome in 'AB':
                    verdict, found, _ = self.replay(case, outcome)
                    self.assertEqual((verdict, found), ('PASS', 'A=B' if same else outcome),
                                     case.name)
                # a case can fail: a control that does not hold, a reading that fits nothing
                if any(step[0] == 'check' for step in case.steps):
                    self.assertEqual(self.replay(case, 'A', spoil='check')[0], 'FAIL', case.name)
                if same:
                    self.assertEqual(self.replay(case, 'A', spoil='read')[0], 'FAIL', case.name)
                count += 1
        self.assertGreaterEqual(count, 50)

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
