# util.bscan and util.bscancase without a chip: the BSDL files, the vectors, the guard before
# programming, and every case of tests/bscan/ against a stand-in for OpenOCD's Tcl server.
# None of this says anything about a device.

import os
import shutil
import unittest

from . import root_dir, database
from . import bscan, bscancase, benchpico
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

    @staticmethod
    def enable(pin, value):
        """A change of a fuse map: the output of a pin enabled."""
        def change(fuses, device):
            for macrocell in device['macrocells'].values():
                if device['pins'][bench['package']].get(macrocell['pad']) == pin:
                    option = macrocell['oe_mux']
                    for n, fuse in enumerate(option['fuses']):
                        fuses[fuse] = (option['values'][value] >> n) & 1
        return change

    def test_a_design_that_drives_a_bench_pin_is_refused(self):
        # the LED's pin and the pins that start a bridge: a design that enables the output of
        # any one of them is not programmed
        self.assertEqual(list(bench['do_not_drive']), ['4'])
        for pin in ['4'] + [str(bridge['from']) for bridge in bench['bridges']]:
            for value in ('VCC_pt5', 'GOE1'):
                with self.assertRaises(bscan.Refused, msg=pin):
                    bscan.checked_fuse_map(self.changed(f'_test_drives_{pin}_{value}.jed',
                                                        self.enable(pin, value)), bench)

    def test_a_design_that_drives_a_pin_of_the_pico(self):
        # the eleven other pins that are wired to the bench's Pico: a design that can enable
        # the output of one is programmed only after the Pico is released and has said so
        shared = sorted(set(bench['pico']['gpio_of_pin']) - set(bench['do_not_drive']), key=int)
        self.assertEqual(shared, ['5', '6', '8', '9', '10', '11', '12', '15', '24', '33', '81'])
        bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        for pin in shared:
            path = self.changed(f'_test_drives_{pin}.jed', self.enable(pin, 'VCC_pt5'))
            fuses = bscan.checked_fuse_map(path, bench)
            self.assertEqual(bscan.outputs_of(fuses, bench, shared), [pin])
            stand_in = bscancase.StandIn(bsdl)
            openocd = stand_in.connect()
            self.addCleanup(openocd.close)
            # without the Pico: refused, nothing sent
            with self.assertRaises(bscan.Refused):
                bscan.program(openocd, path, bench)
            self.assertEqual(stand_in.log, [])
            # with the Pico, which is driving a pin: released first, asked, then programmed
            board = benchpico.StandIn()
            pico = benchpico.Pico(board, bench)
            pico.attach(bscancase.Design(bench), bscan.Chip(openocd, bsdl))
            pico.drive(pin, 1)
            bscan.program(openocd, path, bench, pico=pico)
            self.assertEqual(board.log[-2:], ['release', 'state'])
            self.assertEqual((board.outputs, pico.driven), ({}, set()))
            self.assertTrue(stand_in.log[0].startswith('svf '))
        # a Pico that does not let go: nothing is programmed, whatever the design
        class Stuck(benchpico.StandIn):
            def _answer(self, words):
                return 'ok' if words == ['release'] else super()._answer(words)
        pico = benchpico.Pico(Stuck(), bench)
        pico.attach(bscancase.Design(bench), bscan.Chip(openocd, bsdl))
        pico.drive(12, 1)
        stand_in.log.clear()
        for name in (path, os.path.join(bscancase.cases_dir, 'base.jed')):
            with self.assertRaises(RuntimeError):
                bscan.program(openocd, name, bench, pico=pico)
        self.assertEqual(stand_in.log, [])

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

    def test_a_pin_of_the_bench_is_not_driven(self):
        # as util.bscan.connect makes the chip: with the bench's pins that are not to be driven
        chip = bscan.Chip(self.openocd, self.bsdl, forbidden=bench['do_not_drive'])
        for pin in bench['do_not_drive']:
            with self.assertRaises(bscan.Refused):
                chip.drive({pin: 0})
            with self.assertRaises(bscan.Refused):
                chip.drive({int(pin): 1})
            with self.assertRaises(bscan.Refused):
                chip.sequence([{'44': 0}, {'44': 1, pin: 1}])
        self.assertEqual(self.stand_in.log, [])            # nothing was sent
        chip.drive({44: 1, 4: None})                       # releasing one is nothing
        chip.release()
        # the probe is the one place that drives such a pin: one pin, one scan a level
        self.stand_in.log.clear()
        seen = bscan.pin_probe(chip, 4)
        self.assertEqual(seen, [(0, 0), (1, 1)])            # the stand-in's pads follow
        self.assertIsNone(chip.driven)
        with self.assertRaises(bscan.Refused):
            chip.drive({4: 1})

    def test_a_pin_of_the_pico_is_driven_only_while_the_pico_is_released(self):
        shared = bench['pico']['gpio_of_pin']
        # no Pico given: it is not known to be released, and the pin is not driven
        chip = bscan.Chip(self.openocd, self.bsdl, forbidden=bench['do_not_drive'], shared=shared)
        for pin in shared:
            with self.assertRaises(bscan.Refused):
                chip.drive({pin: 0})
            with self.assertRaises(bscan.Refused):
                chip.sequence([{'44': 0}, {pin: 1}])
        self.assertEqual(self.stand_in.log, [])
        chip.drive({44: 1})                                 # any other pin is free
        chip.release()
        # the Pico given and released: the firmware is asked, and the pin is driven
        board = benchpico.StandIn()
        pico = benchpico.Pico(board, bench)
        chip = bscan.Chip(self.openocd, self.bsdl, forbidden=bench['do_not_drive'], shared=shared,
                          pico=pico)
        chip.drive({81: 1})
        self.assertEqual(board.log[-1], 'state')
        self.assertEqual(chip.read()['81']['pad'], 1)
        chip.release()
        with self.assertRaises(bscan.Refused):
            chip.drive({4: 1})                              # the LED's pin stays as it was
        # the Pico drives one of its pins: the boundary register drives none of them
        pico.attach(bscancase.Design(bench), chip)
        pico.drive(12, 1)
        self.stand_in.log.clear()
        for pin in (12, 81):
            with self.assertRaises(bscan.Refused):
                chip.drive({pin: 0})
            with self.assertRaises(bscan.Refused):
                chip.pulse(pin)
        self.assertEqual(self.stand_in.log, [])
        chip.drive({44: 0})                                 # another pin is free
        chip.release()
        # it is the firmware's word that counts: it lets go by itself after ten quiet seconds
        board.outputs.clear()
        chip.drive({12: 0})
        self.assertEqual(pico.driven, set())
        # and the other way round: what the boundary register drives, the Pico does not
        with self.assertRaises(bscan.Refused):
            pico.drive(12, 1)
        pico.drive(11, 1)
        chip.release()
        pico.release()

    def test_sequence(self):
        states = [{'44': 0, '45': 1}, {'44': 1}, {'46': 1}]
        readings = self.chip.sequence(states)
        self.assertEqual(len(readings), 3)
        self.assertEqual(self.chip.driven, {'46': 1})
        self.assertEqual([r['44']['pad'] for r in readings], [0, 1, 0])
        self.chip.release()


if __name__ == '__main__':
    unittest.main()
