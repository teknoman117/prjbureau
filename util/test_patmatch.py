import io
import unittest

from .fuseconv import DEVICES, read_svf, write_svf
from .patgen import patterns, constants
from .patmatch import match


class PatmatchTestCase(unittest.TestCase):
    """patgen -> (fuseconv's own JED -> SVF in place of the vendor's) -> patmatch must give back
    fuseconv's packing, for an AS and a BE device."""

    def check(self, device_name):
        device = DEVICES[device_name]

        def svf_of(fuses):
            out = io.StringIO()
            write_svf(out, device.jed_to_svf(fuses), device, comment=device_name)
            return read_svf(io.StringIO(out.getvalue()), device)[0]

        pats = [svf_of(f) for _, f in patterns(device.fuse_count)]
        zero, one = (svf_of(f) for _, f in constants(device.fuse_count))
        svf_to_jed, constant = match(pats, zero, one)
        for (row, col), index in svf_to_jed.items():
            self.assertEqual(device.svf_to_jed_coords(row, col), index, f"{device_name} {row},{col}")
        for (row, col), value in constant.items():
            self.assertIsNone(device.svf_to_jed_coords(row, col), f"{device_name} {row},{col}")
            self.assertEqual(value, 1)

    def test_atf1502as(self): self.check('ATF1502AS')
    def test_atf1502be(self): self.check('ATF1502BE')
