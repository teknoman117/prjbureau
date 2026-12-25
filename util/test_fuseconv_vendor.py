# The programming data of the database (`jtag`, fuzzers/036-jtag) and the flow of the vendor
# programming software that fuseconv writes from it (`--flow vendor`), checked against
# * the fuse maps of fusemap/, matched from the vendor software's files, and
# * tests/atmisp/: inputs of ours and the digests of the files the vendor software wrote for
#   them (tests/atmisp/README.txt).

import csv
import hashlib
import io
import json
import os
import tempfile
import unittest

from . import database, root_dir
from .device import AS_DEVICES, ATF15xxInstr, run_cell
from .fuseconv import main, read_jed, read_svf, write_svf, VENDOR_OPERATIONS
from .jesd3 import JESD3ParsingError
from .test_fuseconv_as import random_jed


vectors_dir = os.path.join(root_dir, 'tests', 'atmisp')


def body(data):
    """An SVF file without the two lines that differ from one writer and one run to the next:
    the first line that names the writer and the first that has the date."""
    lines, markers = [], [b'SVF file written by', b'//  Created on: ']
    for line in data.splitlines(keepends=True):
        marker = next((marker for marker in markers if marker in line), None)
        if marker is not None:
            markers.remove(marker)
            continue
        lines.append(line)
    return b''.join(lines)


def fuseconv(*args):
    """Run `python3 -m util.fuseconv` with `args`; the bytes of the file it wrote."""
    with tempfile.TemporaryDirectory() as work:
        output = os.path.join(work, 'out.svf')
        main([*args, output])
        with open(output, 'rb') as f:
            return f.read()


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.db = database.load()

    def test_as_devices_have_the_node(self):
        self.assertEqual(sorted(name for name, node in self.db.items() if 'jtag' in node),
                         ['ATF1502AS', 'ATF1504AS', 'ATF1508AS'])

    def test_packing_is_the_fuse_map(self):
        # every fuse and every cell of fusemap/, in both directions
        for name, node in self.db.items():
            if 'jtag' not in node:
                continue
            jtag, fuse_count = node['jtag'], node['ranges']['reserved'][1]
            cells = {}
            for run in jtag['packing']:
                for fuse in range(*run['fuses']):
                    self.assertNotIn(fuse, cells, name)
                    cells[fuse] = run_cell(run, fuse)
            self.assertEqual(len(set(cells.values())), len(cells), name)
            stem = os.path.join(root_dir, 'fusemap', name.lower())
            with open(stem + '_jed2svf.csv') as f:
                rows = [row for row in list(csv.reader(f))[1:] if int(row[0]) < fuse_count]
            self.assertEqual({int(jed): (int(row), int(col)) for jed, row, col in rows}, cells,
                             name)
            with open(stem + '_svf2jed.csv') as f:
                rows = list(csv.reader(f))[1:]
            self.assertEqual({(int(row), int(col)) for row, col, jed in rows
                              if int(jed) < fuse_count}, set(cells.values()), name)
            # the words are those of the map, each as wide as its highest cell
            width = {}
            for row, col, jed in rows:
                width[int(row)] = max(width.get(int(row), 0), int(col) + 1)
            words = {address: word['width'] for word in jtag['words']
                     for address in range(*word['addresses'])}
            self.assertEqual(words, width, name)
            # every fuse but the reserved ones has a cell
            self.assertEqual(sorted(cells), list(range(node['ranges']['reserved'][0])), name)

    def test_order_has_every_word_once(self):
        for name, node in self.db.items():
            if 'jtag' not in node:
                continue
            jtag = node['jtag']
            order = [address for first, last in jtag['flow']['order']
                     for address in range(first, last)]
            words = [address for word in jtag['words'] for address in range(*word['addresses'])]
            self.assertEqual(sorted(order), words, name)

    def test_steps_name_what_exists(self):
        for name, node in self.db.items():
            if 'jtag' not in node:
                continue
            jtag, flow = node['jtag'], node['jtag']['flow']
            def check(steps):
                for step in steps:
                    if step[0] == 'ir':
                        self.assertIn(step[1], jtag['instructions'])
                    elif step[0] == 'wait':
                        self.assertIn(step[1], flow['waits'])
                    elif step[0] == 'each_word':
                        check(step[2])
                        check(step[3])
                    elif step[0] in ('word', 'if_security'):
                        check(step[-1])
            for steps in flow['operations'].values():
                check(steps)

    def test_steps_are_well_formed(self):
        # what docs/schema.rst says the steps of an operation may not do, and which
        # operations take a fuse map
        word_steps = ('ir_data', 'dr_address', 'dr_word', 'dr_word_expect')
        for name, node in self.db.items():
            if 'jtag' not in node:
                continue
            jtag, flow = node['jtag'], node['jtag']['flow']
            addresses = {address for word in jtag['words']
                         for address in range(*word['addresses'])}
            def walk(steps, place, last_ir=None):
                # `place`: 'top' (of the operation), 'word' (the STEPS of an each_word or a word
                # step: there is a current word) or 'after' (of an each_word); an if_security
                # stands in the place it is in. True if the steps use the fuses of a fuse map.
                fuses = False
                for step in steps:
                    kind = step[0]
                    if kind in ('ir', 'ir_data'):
                        last_ir[0] = kind
                    if kind in word_steps:
                        self.assertEqual(place, 'word', (name, step))
                    elif kind == 'dr_status':
                        self.assertEqual(last_ir[0], 'ir_data', (name, step))
                    elif kind == 'if_security':
                        fuses |= walk(step[1], place, last_ir)
                    elif kind in ('each_word', 'word'):
                        self.assertEqual(place, 'top', (name, step))
                        if kind == 'each_word':
                            source, inner = step[1], step[2]
                        else:
                            self.assertIn(step[1], addresses, (name, step))
                            source, inner = step[2], step[3]
                            if isinstance(source, int):
                                width = next(word['width'] for word in jtag['words']
                                             if step[1] in range(*word['addresses']))
                                self.assertLess(source, 1 << width, (name, step))
                        fuses |= source == 'fuses'
                        fuses |= walk(inner, 'word', last_ir)
                        if kind == 'each_word':
                            walk(step[3], 'after', last_ir)
                return fuses
            with_fuse_map = {operation for operation, steps in flow['operations'].items()
                             if walk(steps, 'top', [None])}
            self.assertEqual(with_fuse_map, {'program', 'program_secure', 'verify'}, name)

    def test_node_fits_the_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        with open(os.path.join(root_dir, 'schema.json')) as f:
            schema = json.load(f)
        device = next(iter(schema['patternProperties'].values()))
        node = dict(device['properties']['jtag'], definitions=schema['definitions'])
        validator = jsonschema.Draft201909Validator(node)
        for name, entry in self.db.items():
            if 'jtag' in entry:
                self.assertEqual([error.message for error in validator.iter_errors(entry['jtag'])],
                                 [], name)

    def test_instructions(self):
        for node in self.db.values():
            if 'jtag' in node:
                self.assertEqual(node['jtag']['instructions'],
                                 {instr.name: instr.value for instr in ATF15xxInstr})


class DerivationTestCase(unittest.TestCase):
    def test_analysis_gives_back_the_node(self):
        # fuzzers/036-jtag derives the node from the vendor software's files. Here its analysis
        # is given, for every file it asks the vendor software for, the file that fuseconv
        # writes from the node: what it derives from them has to be the node again.
        import contextlib
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'fuzzer_036_jtag', os.path.join(root_dir, 'fuzzers', '036-jtag', 'fuzzer.py'))
        fuzzer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fuzzer)
        operations = {'bypass': 'identify', 'load': 'read', 'program-secure': 'program'}

        def write(stem, part, operation, jed=None):
            if part not in AS_DEVICES:
                return None
            device, svf_bits, security = AS_DEVICES[part], {}, False
            if jed is not None:
                jed_bits, _, security = read_jed(io.StringIO(jed), with_security=True)
                svf_bits = device.jed_to_svf(jed_bits)
            os.makedirs(os.path.dirname(stem), exist_ok=True)
            with open(stem + '.svf', 'w', newline='') as f:
                write_svf(f, svf_bits, device, comment='', flow='vendor', security=security,
                          operation=operations.get(operation, operation),
                          secure=operation == 'program-secure')
            return stem + '.svf'

        db = database.load()
        with tempfile.TemporaryDirectory() as work:
            fuzzer.work_dir, fuzzer.vendor_svf = work, write
            with contextlib.redirect_stderr(io.StringIO()):
                derived = fuzzer.derive('ATF1502AS', db['ATF1502AS'])
        self.assertEqual(derived, db['ATF1502AS']['jtag'])


class VendorFlowTestCase(unittest.TestCase):
    def test_vectors(self):
        with open(os.path.join(vectors_dir, 'vectors.json')) as f:
            cases = json.load(f)
        same = 0
        for case in cases:
            with self.subTest(case['name']):
                args = ['--flow', 'vendor', '-d', case['part'], '--operation', case['operation']]
                if case.get('secure'):
                    args.append('--secure')
                if 'jed' in case:
                    args.append(os.path.join(vectors_dir, case['jed']))
                if case['fuseconv'] == 'refuses':
                    with self.assertRaises((SystemExit, JESD3ParsingError)):
                        fuseconv(*args)
                else:
                    self.assertEqual(case['vendor'], 'writes')
                    self.assertEqual(hashlib.sha256(body(fuseconv(*args))).hexdigest(),
                                     case['sha256'])
                    same += 1
        self.assertEqual(same, 37)

    def test_layout(self):
        data = fuseconv('--flow', 'vendor', '-d', 'ATF1502AS', '--operation', 'erase')
        lines = data.split(b'\r\n')
        self.assertEqual(lines[:9], [
            b'//  SVF file written by prjbureau fuseconv', b'//  SVF Rev. D  ', b'TRST ABSENT;',
            b'ENDIR IDLE;', b'ENDDR IDLE;', b'HDR 0;', b'HIR 0;', b'TDR 0;', b'TIR 0;'])
        self.assertEqual(lines[-1], b'')
        self.assertNotIn(b'\n', b''.join(lines))
        self.assertIn(b'SDR 32 TDI (ffffffff)\r\n\tTDO (0150203f)\r\n\tMASK (ffffffff);\r\n', data)
        self.assertIn(b'RUNTEST 210001E-6 SEC;\r\n', data)

    def test_every_operation_of_every_part(self):
        # each is the database's steps, and a file that the SVF reader takes
        for name, device in AS_DEVICES.items():
            jed_bits = random_jed(device, seed=1)
            jed_bits[device.jtag['packing'][-1]['fuses'][1]:] = 0  # reserved: in no word
            for operation in VENDOR_OPERATIONS:
                out = io.StringIO()
                write_svf(out, device.jed_to_svf(jed_bits), device, comment='',
                          operation=operation, flow='vendor')
                svf_bits, _ = read_svf(io.StringIO(out.getvalue()))
                if operation == 'program':
                    self.assertEqual(device.svf_to_jed(svf_bits), jed_bits, name)
                elif operation == 'secure':
                    self.assertEqual({hex(row): word.to01() for row, word in svf_bits.items()},
                                     {'0x200': '1110'}, name)
                else:
                    self.assertEqual(svf_bits, {}, (name, operation))

    def test_other_operations_need_the_vendor_flow(self):
        with self.assertRaises(SystemExit):
            fuseconv('-d', 'ATF1502AS', '--operation', 'read-ues')


if __name__ == '__main__':
    unittest.main()
