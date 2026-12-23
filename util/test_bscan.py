# util.bscan and util.bscancase without a chip: the BSDL files, the vectors, the guard before
# programming, and every case of tests/bscan/ against a stand-in for OpenOCD's Tcl server.
# None of this says anything about a device.

import os
import shutil
import unittest

from . import root_dir, database
from . import bscan, bscancase
from .fuseconv import read_jed, write_jed


bench = bscan.load_bench()


class BsdlTestCase(unittest.TestCase):
    def test_every_file(self):
        for name in sorted(os.listdir(os.path.join(root_dir, 'bsdl'))):
            if not name.lower().endswith('.bsd'):
                continue
            bsdl = bscan.Bsdl(os.path.join(root_dir, 'bsdl', name))
            self.assertEqual(len(bsdl.cells), bsdl.length, name)
            self.assertEqual(bsdl.ir_length, 10, name)
            self.assertEqual(set(bsdl.instructions), {'EXTEST', 'BYPASS', 'SAMPLE', 'IDCODE'}, name)
            # four pins are inputs only; every other pin of the register has all three cells
            self.assertEqual(len(set(bsdl.input) - set(bsdl.output)), 4, name)
            self.assertEqual(set(bsdl.output), set(bsdl.enable), name)
            cells = list(bsdl.input.values()) + list(bsdl.output.values()) + \
                list(bsdl.enable.values())
            self.assertEqual(len(set(cells)), len(cells), name)

    def test_pins_are_the_database_ones(self):
        db = database.load()
        for device_name in ('ATF1502AS', 'ATF1504AS', 'ATF1508AS'):
            for package, pinout in db[device_name]['pins'].items():
                try:
                    bsdl = bscan.find_bsdl(device_name, package)
                except ValueError:
                    continue        # the vendor has no file for this package
                jtag = {pinout[db[device_name]['specials'][name]]
                        for name in ('TDI', 'TMS', 'TCK', 'TDO')}
                self.assertEqual(set(bsdl.input), set(pinout.values()) - jtag,
                                 (device_name, package))

    def test_vector_and_readings(self):
        bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        nothing = bsdl.vector({})
        for pin, cell in bsdl.enable.items():
            self.assertEqual((nothing >> cell) & 1, bsdl.disable[pin])
        # (the file's safe value of an output cell is 1)
        vector = bsdl.vector({'44': 1, '46': 0})
        self.assertEqual(vector ^ nothing,
                         (1 << bsdl.enable['44']) | (1 << bsdl.enable['46']) |
                         (1 << bsdl.output['46']))
        self.assertEqual(bsdl.readings(vector)['44'], {'pad': 0, 'core': 1, 'enable': 1})
        self.assertEqual(bsdl.readings(vector)['46'], {'pad': 0, 'core': 0, 'enable': 1})
        self.assertEqual(bsdl.readings(vector)['45'], {'pad': 0, 'core': 1, 'enable': 0})
        self.assertEqual(bsdl.readings(1 << bsdl.input['1'])['1'], {'pad': 1})
        with self.assertRaises(ValueError):
            bsdl.vector({'1': 1})       # a dedicated input cannot be driven


class GuardTestCase(unittest.TestCase):
    def changed(self, name, change):
        """A copy of the base fuse map in tests/bscan/, changed."""
        path = os.path.join(bscancase.cases_dir, name)
        with open(os.path.join(bscancase.cases_dir, 'base.jed')) as f:
            fuses, _ = read_jed(f)
        change(fuses, database.load()[bench['device']])
        with open(path, 'w') as f:
            write_jed(f, fuses, comment="")
        self.addCleanup(os.unlink, path)
        return path

    def test_base_may_be_programmed(self):
        bscan.checked_fuse_map(os.path.join(bscancase.cases_dir, 'base.jed'), bench)

    def test_patterns_are_refused(self):
        with self.assertRaises(bscan.Refused):
            bscan.checked_fuse_map(
                os.path.join(root_dir, 'tests', 'atmisp', 'program_ATF1508AS.jed'), bench)

    def test_jtag_off_is_refused_and_nothing_is_sent(self):
        def jtag_off(fuses, device):
            option = device['config']['jtag_pin_func']
            fuses[option['fuses'][0]] = option['values']['user']
        path = self.changed('_test_jtag_off.jed', jtag_off)
        stand_in = bscancase.StandIn(bscan.find_bsdl(bench['part'], bench['package']))
        openocd = stand_in.connect()
        self.addCleanup(openocd.close)
        with self.assertRaises(bscan.Refused):
            bscan.program(openocd, path, bench)
        self.assertEqual(stand_in.log, [])

    def test_a_design_that_drives_a_bench_pin_is_refused(self):
        def drive(fuses, device):
            for macrocell in device['macrocells'].values():
                if device['pins'][bench['package']].get(macrocell['pad']) == '4':
                    option = macrocell['oe_mux']
                    for n, fuse in enumerate(option['fuses']):
                        fuses[fuse] = (option['values']['VCC_pt5'] >> n) & 1
        with self.assertRaises(bscan.Refused):
            bscan.checked_fuse_map(self.changed('_test_drives.jed', drive), bench)

    def test_another_device_is_refused(self):
        path = os.path.join(bscancase.cases_dir, '_test_1502.jed')
        shutil.copy(os.path.join(root_dir, 'templates', 'ATF1502AS.jed'), path)
        self.addCleanup(os.unlink, path)
        with self.assertRaises(bscan.Refused):
            bscan.checked_fuse_map(path, bench)


class ChipTestCase(unittest.TestCase):
    def setUp(self):
        self.bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        self.stand_in = bscancase.StandIn(self.bsdl)
        self.openocd = self.stand_in.connect()
        self.addCleanup(self.openocd.close)
        self.chip = bscan.Chip(self.openocd, self.bsdl)

    def test_sample_drive_read_release(self):
        self.stand_in.levels = {'63': {'pad': 1, 'core': 1, 'enable': 1}, '1': {'pad': 1}}
        readings = self.chip.sample()
        self.assertEqual(readings['63'], {'pad': 1, 'core': 1, 'enable': 1})
        self.assertEqual(readings['1'], {'pad': 1})
        self.assertEqual(readings['44'], {'pad': 0, 'core': 0, 'enable': 0})
        self.chip.drive({44: 1})
        self.assertEqual(self.chip.read()['44']['pad'], 1)     # a driven pin reads what is driven
        self.chip.pulse(46)
        self.assertEqual(self.chip.driven, {'44': 1, '46': 0})
        self.chip.drive({44: None})
        self.assertEqual(self.chip.read()['44']['pad'], 0)
        self.chip.release()
        instructions = [int(command.split()[2], 16) for command in self.stand_in.log
                        if command.startswith('irscan')]
        names = {code: name for name, code in self.bsdl.instructions.items()}
        self.assertEqual([names[code] for code in instructions],
                         ['SAMPLE', 'SAMPLE', 'EXTEST', 'BYPASS'])
        # the register is loaded before EXTEST puts it on the pins, and emptied before BYPASS
        scans = [command for command in self.stand_in.log if command.startswith(('irscan', 'drscan'))]
        self.assertTrue(scans[scans.index(f"irscan cpld.tap 0x{self.bsdl.instructions['EXTEST']:x}") - 1]
                        .startswith('drscan'))
        self.assertEqual(int(scans[-2].split()[3], 16), self.bsdl.vector({}))

    def test_bridges(self):
        results = bscan.bridge_test(self.chip, bench)
        self.assertEqual([ok for _, ok, _ in results], [False] * len(bench['bridges']))


if __name__ == '__main__':
    unittest.main()
