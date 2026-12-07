import io
import random
import unittest
from bitarray import bitarray

from .fuseconv import DEVICES, read_svf, write_svf


class FuseconvRoundTripTestCase(unittest.TestCase):
    """JED -> SVF -> JED must be lossless for every fuse that is stored in the device."""

    def roundtrip(self, device_name):
        device = DEVICES[device_name]
        rng = random.Random(device_name)
        jed_bits = bitarray(device.fuse_count, endian='little')
        for index in range(device.fuse_count):
            jed_bits[index] = rng.getrandbits(1)
        svf_bits = device.jed_to_svf(jed_bits)
        svf_file = io.StringIO()
        write_svf(svf_file, svf_bits, device, comment=device_name)
        read_bits, _ = read_svf(io.StringIO(svf_file.getvalue()), device)
        self.assertEqual({row: word.to01() for row, word in read_bits.items()},
                         {row: word.to01() for row, word in svf_bits.items()})
        back = device.svf_to_jed(read_bits)
        for index in range(device.fuse_count):
            if device.jed_to_svf_coords(index) is not None:
                self.assertEqual(back[index], jed_bits[index], f"{device_name} fuse {index}")

    def test_atf1502as(self): self.roundtrip('ATF1502AS')
    def test_atf1504as(self): self.roundtrip('ATF1504AS')
    def test_atf1508as(self): self.roundtrip('ATF1508AS')
    def test_atf1502be(self): self.roundtrip('ATF1502BE')
    def test_atf1504be(self): self.roundtrip('ATF1504BE')
    def test_atf1508be(self): self.roundtrip('ATF1508BE')
    def test_atf1508re(self): self.roundtrip('ATF1508RE')


class BEPackingTestCase(unittest.TestCase):
    def test_coverage(self):
        # every word cell is either a JED fuse or a constant 1, and every JED fuse that is
        # stored at all is stored in a cell that maps back to it
        for name in ('ATF1502BE', 'ATF1504BE', 'ATF1508BE'):
            device = DEVICES[name]
            for index in range(device.fuse_count):
                coords = device.jed_to_svf_coords(index)
                if coords is not None:
                    self.assertEqual(device.svf_to_jed_coords(*coords), index)


if __name__ == '__main__':
    unittest.main()


class FusemapCSVTestCase(unittest.TestCase):
    """The BE packing tables (util/device_be.py) equal the maps matched from ATMISP's SVF files
    (fusemap/, see fusemap/README.txt), cell for cell."""

    def check(self, device_name, csv_name):
        import csv, os
        device = DEVICES[device_name]
        path = os.path.join(os.path.dirname(__file__), '..', 'fusemap', csv_name + '_svf2jed.csv')
        with open(path) as f:
            matched = {(int(r['SVF ROW']), int(r['SVF COL'])): int(r['JED']) for r in csv.DictReader(f)}
        stored = {}
        for row in range(device.word_count):
            for col in range(8):
                index = device.svf_to_jed_coords(row, col)
                if index is not None:
                    stored[(row, col)] = index
        self.assertEqual(stored, matched)

    def test_atf1502be(self): self.check('ATF1502BE', 'atf1502be')
    def test_atf1504be(self): self.check('ATF1504BE', 'atf1504be')
    def test_atf1508be(self): self.check('ATF1508BE', 'atf1508be')
    def test_atf1508re(self): self.check('ATF1508RE', 'atf1508be')
