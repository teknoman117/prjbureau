import io
import random
import re
import unittest
from bitarray import bitarray

from .device import AS_DEVICES, ATF15xxInstr
from .fuseconv import read_svf, write_svf, protection_word, blank_words


def random_jed(device, seed, **fuses):
    rng = random.Random(seed)
    bits = bitarray(device.fuse_count)
    for index in range(device.fuse_count):
        bits[index] = rng.getrandbits(1)
    bits[device.read_protection_fuse] = 1
    bits[device.jtag_pin_func_fuse] = 1
    for name, value in fuses.items():
        bits[getattr(device, name + '_fuse')] = value
    return bits


def svf(device, jed_bits, **kwargs):
    out = io.StringIO()
    write_svf(out, device.jed_to_svf(jed_bits) if jed_bits is not None else {}, device,
              comment='test', **kwargs)
    return out.getvalue()


def steps(text):
    """('program' | 'verify', address, word as 0/1 string with column 0 first) in order."""
    out, ir, addr = [], None, None
    for st in re.sub(r'//[^\n]*', '', text).split(';'):
        st = ' '.join(st.split())
        m = re.match(r'(SIR|SDR) (\d+) TDI \(([0-9a-f]+)\)', st)
        if st.startswith('RUNTEST') and ir == ATF15xxInstr.ISC_PROGRAM_ERASE and addr is not None:
            out.append(('program', addr, data))
        if not m:
            continue
        n, v = int(m.group(2)), int(m.group(3), 16)
        if m.group(1) == 'SIR':
            ir = v
        elif ir == ATF15xxInstr.ISC_ADDRESS:
            addr = v
        elif ir & ~3 == ATF15xxInstr.ISC_DATA:
            data = ''.join(str((v >> c) & 1) for c in range(n))
            if 'TDO' in st:
                out.append(('verify', addr, data))
    return out


class FuseconvASTestCase(unittest.TestCase):
    def test_program_roundtrip_and_order(self):
        for name in ('ATF1502AS', 'ATF1504AS', 'ATF1508AS'):
            device = AS_DEVICES[name]
            jed = random_jed(device, name)
            text = svf(device, jed)
            back = device.svf_to_jed(read_svf(io.StringIO(text))[0])
            for index in range(device.fuse_count):
                if device.jed_to_svf_coords(index) is not None:
                    self.assertEqual(back[index], jed[index], f"{name} fuse {index}")
            prog = [a for k, a, _ in steps(text) if k == 'program']
            prot, _, _ = protection_word(device)
            config = device.jed_to_svf_coords(device.arming_switch_fuse)[0]
            self.assertEqual(prog[-2:], [config, prot], name)
            self.assertNotIn('Protection word, final value', text)

    def test_secure(self):
        device = AS_DEVICES['ATF1504AS']
        jed = random_jed(device, 'secure')
        st = steps(svf(device, jed, secure=True))
        prot, rp_col, jtag_col = protection_word(device)
        # every verify comes before the last program, which is the protection word with read
        # protection on and JTAG kept
        last = max(i for i, s in enumerate(st) if s[0] == 'verify')
        self.assertEqual([s[:2] for s in st[last + 1:]], [('program', prot)])
        self.assertEqual(st[-1][2][rp_col], '0')
        self.assertEqual(st[-1][2][jtag_col], '1')
        verified = [s for s in st if s[:2] == ('verify', prot)]
        self.assertEqual(verified[0][2][rp_col], '1')

    def test_user_pins(self):
        # JTAG pins as user I/O: the word is verified with JTAG kept, then written last
        device = AS_DEVICES['ATF1508AS']
        jed = random_jed(device, 'pins', jtag_pin_func=0)
        st = steps(svf(device, jed))
        prot, rp_col, jtag_col = protection_word(device)
        self.assertEqual(st[-1][:2], ('program', prot))
        self.assertEqual(st[-1][2][jtag_col], '0')
        self.assertTrue(all(s[2][jtag_col] == '1' for s in st[:-1] if s[1] == prot))

    def test_erase_and_blank_check(self):
        device = AS_DEVICES['ATF1502AS']
        blank = {a: w.to01() for a, w in blank_words(device).items()}
        for operation, erases in (('erase', 1), ('blank-check', 0)):
            text = svf(device, None, operation=operation)
            st = steps(text)
            self.assertEqual({a: w for k, a, w in st if k == 'verify'}, blank, operation)
            self.assertFalse([s for s in st if s[0] == 'program'], operation)
            self.assertEqual(text.count('SIR 10 TDI (2b3)'), erases, operation)

    def test_verify(self):
        device = AS_DEVICES['ATF1504AS']
        jed = random_jed(device, 'verify')
        st = steps(svf(device, jed, operation='verify'))
        self.assertEqual({a: w for k, a, w in st}, {a: w.to01() for a, w in device.jed_to_svf(jed).items()})
        self.assertEqual({k for k, _, _ in st}, {'verify'})

    def test_variants(self):
        for name, device in AS_DEVICES.items():
            text = svf(device, None, operation='blank-check')
            self.assertIn('TDO ({:08x})\n\tMASK ({:08x})'.format(device.idcode, device.idcode_mask), text, name)

    def test_idcodes_are_the_database_ones(self):
        import json, os
        with open(os.path.join(os.path.dirname(__file__), '..', 'database.json')) as f:
            db = json.load(f)
        checked, missing = 0, set()
        for name, device in AS_DEVICES.items():
            density = name[:len('ATF1502AS')]
            if 'idcodes' not in db.get(density, {}):
                continue
            entry = db[density]['idcodes']
            if name not in entry:
                missing.add(name)
                continue
            self.assertEqual((device.idcode, device.idcode_mask),
                             (int(entry[name]['value'], 16), int(entry[name]['mask'], 16)), name)
            checked += 1
        self.assertGreater(checked, 0)
        # no vendor BSDL file is for the ATF1502ASVL (bsdl/1502_readme.txt); fuseconv assumes the
        # ATF1502ASV's IDCODE for it
        self.assertEqual(missing, {'ATF1502ASVL'})

    def test_option_cells_are_the_database_fuses(self):
        import json, os
        with open(os.path.join(os.path.dirname(__file__), '..', 'database.json')) as f:
            db = json.load(f)
        checked = 0
        for name, device in AS_DEVICES.items():
            if name not in db:
                continue
            for option in ('arming_switch', 'read_protection', 'jtag_pin_func'):
                self.assertEqual(db[name]['config'][option]['fuses'],
                                 [getattr(device, option + '_fuse')], f"{name} {option}")
                checked += 1
        self.assertGreater(checked, 0)

    def test_svfinfo_effect(self):
        from .svfinfo import record, compare
        device = AS_DEVICES['ATF1502AS']
        jed = random_jed(device, 'svfinfo')
        a = record(io.StringIO(svf(device, jed)))
        b = record(io.StringIO(svf(device, jed, secure=True)))
        self.assertEqual(compare(a, record(io.StringIO(svf(device, jed)))), [])
        prot, rp_col, _ = protection_word(device)
        diffs = compare(a, b)
        self.assertEqual(len(diffs), 1)
        self.assertTrue(diffs[0].startswith('programmed {:03x}'.format(prot)))
        self.assertEqual(b.programmed[prot][rp_col], '0')
        self.assertEqual(a.idcode, device.idcode)
        self.assertEqual(a.erases, 1)
