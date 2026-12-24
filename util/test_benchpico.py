import unittest

from . import bscan, bscancase, benchpico


bench = bscan.load_bench()


class PicoTestCase(unittest.TestCase):
    def setUp(self):
        self.board = benchpico.StandIn()
        self.pico = benchpico.Pico(self.board, bench)
        self.design = bscancase.Design(bench)       # base.jed: every one of the pins is free
        bsdl = bscan.find_bsdl(bench['part'], bench['package'])
        stand_in = bscancase.StandIn(bsdl)
        self.openocd = stand_in.connect()
        self.addCleanup(self.openocd.close)
        self.chip = bscan.Chip(self.openocd, bsdl, forbidden=bench['do_not_drive'])

    def test_the_wiring(self):
        # twelve pins, GPIO8 to 19; the LED's pin among them is still not for the chip's side
        self.assertEqual(len(self.pico.gpio_of_pin), 12)
        self.assertLess(set(bench['do_not_drive']), set(self.pico.gpio_of_pin))
        self.assertEqual(sorted(self.pico.gpio_of_pin.values()), list(range(8, 20)))
        self.assertEqual((self.pico.gpio(4), self.pico.gpio(12), self.pico.gpio(81),
                          self.pico.gpio(24), self.pico.gpio(15), self.pico.gpio(33)),
                         (8, 15, 18, 16, 17, 19))
        for pin, gpio in self.pico.gpio_of_pin.items():
            self.assertIn(f"GPIO{gpio} ", bench['board'][pin] + ' ')
        with self.assertRaises(bscan.Refused):
            self.pico.gpio(44)

    def test_another_board_is_refused(self):
        with self.assertRaises(benchpico.NotThere):
            benchpico.Pico(benchpico.StandIn(identity='something-else 1'), bench)
        with self.assertRaises(benchpico.NotThere):
            benchpico.Pico(benchpico.StandIn(identity='prjbureau-bench-pico 1'), bench)
        with self.assertRaises(benchpico.NotThere):
            benchpico.find(bench, paths=[])

    def test_nothing_is_driven_before_the_chip_side_is_known(self):
        for act in (lambda: self.pico.drive(12, 1), lambda: self.pico.clock(81, 1000),
                    lambda: self.pico.pulses(81, 3, 1000)):
            with self.assertRaises(bscan.Refused):
                act()
        self.assertEqual(self.board.log, ['id'])

    def test_drive_read_release(self):
        self.pico.attach(self.design, self.chip)
        self.board.levels = {9: 1}
        self.pico.drive(12, 1)
        self.pico.drive(33, 0)
        self.assertEqual(self.board.log[-2:], ['out 15 1', 'out 19 0'])
        levels = self.pico.read()
        self.assertEqual((levels['12'], levels['33'], levels['5'], levels['4']), (1, 0, 1, 0))
        self.assertEqual(self.pico.driven, {'12', '33'})
        self.pico.drive(12, None)
        self.assertEqual(self.pico.driven, {'33'})
        self.assertEqual(self.pico.clock(81, 1_000_000), 1_000_000)
        self.assertEqual(self.pico.count(81, 100_000), 100_000)
        self.assertEqual(self.pico.pulses(81, 5, 100_000), 100_000)
        self.assertEqual(self.pico.count(81, 100_000), 0)
        self.assertEqual(self.pico.held(), {'33', '81'})         # the firmware's word
        self.pico.close()
        self.assertEqual(self.board.log[-2:], ['release', 'state'])
        self.assertTrue(self.board.closed)
        self.assertEqual((self.board.outputs, self.board.clocks, self.pico.driven), ({}, {}, set()))

    def test_a_pin_that_the_chip_side_drives_is_refused(self):
        # a design that can enable the output of pin 12: the Pico does not drive that pin
        design = bscancase.Design(bench)
        design.macrocell(12)
        self.pico.attach(design, self.chip)
        with self.assertRaises(bscan.Refused):
            self.pico.drive(12, 0)
        with self.assertRaises(bscan.Refused):
            self.pico.clock(12, 1000)
        with self.assertRaises(bscan.Refused):
            self.pico.pull(12, 'down')
        self.pico.drive(11, 1)                  # its neighbour is free
        # and such a design is not programmed on this bench in the first place
        # a pin that the boundary register drives
        self.pico.attach(self.design, self.chip)
        self.chip.driven = {'81': 0}
        with self.assertRaises(bscan.Refused):
            self.pico.pulses(81, 2, 1000)
        self.chip.driven = None
        self.assertEqual(self.pico.pulses(81, 2, 1000), 1000)

    def test_what_the_firmware_says_it_drives(self):
        self.pico.attach(self.design, self.chip)
        self.pico.drive(12, 1)
        self.pico.clock(81, 1000)
        self.pico.pull(15, 'down')
        self.pico.pull(33, 'up')
        self.assertEqual(self.board.log[-2:], ['pull 17 down', 'pull 19 up'])
        state = self.pico.state()
        self.assertEqual((state['12'], state['81'], state['15'], state['33'], state['5']),
                         ('o', 'g', 'd', 'u', 'i'))
        self.assertEqual(self.pico.held(), {'12', '81', '15', '33'})
        self.assertEqual((self.pico.driven, self.pico.pulled),
                         ({'12', '81'}, {'15': 'down', '33': 'up'}))
        self.pico.pull(15, None)
        self.assertEqual(self.pico.held(), {'12', '81', '33'})
        with self.assertRaises(ValueError):
            self.pico.pull(15, 'sideways')
        # the firmware lets go by itself after ten quiet seconds: its word, not the bookkeeping
        self.board.outputs.clear()
        self.board.clocks.clear()
        self.board.pulls.clear()
        self.assertEqual(self.pico.held(), set())
        self.assertEqual((self.pico.driven, self.pico.pulled), (set(), {}))
        # a release that the firmware does not confirm is an error
        class Stuck(benchpico.StandIn):
            def _answer(self, words):
                return 'ok' if words == ['release'] else super()._answer(words)
        pico = benchpico.Pico(Stuck(), bench)
        pico.attach(self.design, self.chip)
        pico.drive(5, 0)
        with self.assertRaises(RuntimeError):
            pico.release()

    def test_an_error_of_the_board_is_an_error(self):
        with self.assertRaises(RuntimeError):
            self.pico.command('reboot')
        with self.assertRaises(RuntimeError):
            self.pico.command('out 25 1')


if __name__ == '__main__':
    unittest.main()
