# The AS-series devices as the chip database describes them for programming (the `jtag` node of
# a device, docs/schema.rst "Programming"; fuzzers/036-jtag puts it there): the instructions, the
# words of the Flash memory, and the packing of fuses into them. Nothing about a device is
# defined here; this module only evaluates the database.

import enum
from bitarray import bitarray

from . import database


__all__ = ['ATF15xxInstr', 'ATF15xxDevice', 'ATF1502ASDevice', 'ATF1504ASDevice',
           'ATF1508ASDevice', 'AS_DEVICES']


_db = {name: node for name, node in database.load().items() if 'jtag' in node}
assert _db, "the database has no device with a `jtag` node (run fuzzers/036-jtag)"

# The instructions are the same for every density.
_instructions = next(iter(_db.values()))['jtag']['instructions']
assert all(node['jtag']['instructions'] == _instructions for node in _db.values())
ATF15xxInstr = enum.IntEnum('ATF15xxInstr', _instructions)


def run_cell(run, fuse):
    """The cell (word address, bit) of `fuse` in a packing run."""
    q, r = divmod(fuse - run['fuses'][0], run['period'])
    if run['along'] == 'address':
        return run['address'] + r, run['bit'] - q
    return run['address'] + q, run['bit'] - r


class ATF15xxDevice:
    name = None         # the name of the device's database entry
    jtag = None         # its `jtag` node
    idcode = None       # int
    idcode_mask = None  # int: the bits of the IDCODE that are determined
    idcode_known = True # False: the database has no IDCODE for the part, `idcode` is a guess

    fuse_count = None   # int
    data_width = None   # dict(range, range): the addresses of words and their bits

    @classmethod
    def word_size(cls, svf_row):
        for svf_rows, svf_cols in cls.data_width.items():
            if svf_row in svf_rows:
                return len(svf_cols)
        assert False

    @classmethod
    def data_instruction(cls, svf_row):
        """The instruction that selects the data register for the word at `svf_row`."""
        for word in cls.jtag['words']:
            if word['addresses'][0] <= svf_row < word['addresses'][1]:
                return word['instruction']
        assert False

    @classmethod
    def jed_to_svf_coords(cls, jed_index):
        for run in cls.jtag['packing']:
            if run['fuses'][0] <= jed_index < run['fuses'][1]:
                return run_cell(run, jed_index)
        assert 0 <= jed_index < cls.fuse_count
        return # reserved

    @classmethod
    def jed_to_svf(cls, jed_bits):
        svf_bits = {}
        for svf_rows, svf_cols in cls.data_width.items():
            for svf_row in svf_rows:
                svf_bits[svf_row] = bitarray(len(svf_cols))
                svf_bits[svf_row].setall(1)
        for run in cls.jtag['packing']:
            for jed_index in range(*run['fuses']):
                svf_row, svf_col = run_cell(run, jed_index)
                svf_bits[svf_row][svf_col] = jed_bits[jed_index]
        # in the order of the first fuse of each word, as before the packing was data
        first = {}
        for run in cls.jtag['packing']:
            for jed_index in range(*run['fuses']):
                first.setdefault(run_cell(run, jed_index)[0], jed_index)
        return {svf_row: svf_bits[svf_row] for svf_row in sorted(first, key=first.get)}

    @classmethod
    def svf_to_jed_coords(cls, svf_row, svf_col):
        if cls._cells is None:
            cls._cells = {run_cell(run, jed_index): jed_index
                          for run in cls.jtag['packing'] for jed_index in range(*run['fuses'])}
        assert svf_col in range(cls.word_size(svf_row))
        return cls._cells.get((svf_row, svf_col)) # None: always 1

    @classmethod
    def svf_to_jed(cls, svf_bits):
        jed_bits = bitarray(cls.fuse_count)
        jed_bits.setall(0)
        for svf_row, svf_word in svf_bits.items():
            for svf_col, svf_bit in enumerate(svf_word):
                jed_index = cls.svf_to_jed_coords(svf_row, svf_col)
                if jed_index is None: continue
                jed_bits[jed_index] = svf_bit
        return jed_bits


def _device(name, node):
    jtag = node['jtag']
    idcode = node['idcodes'][name]
    config = node['config']
    return type(name + 'Device', (ATF15xxDevice,), {
        '__doc__': name,
        'name': name,
        'part': name,
        'jtag': jtag,
        'idcode': int(idcode['value'], 16),
        # every AS part reports its IDCODE with bit 12 undetermined (an X in its BSDL file)
        'idcode_mask': int(idcode['mask'], 16),
        'fuse_count': node['ranges']['reserved'][1],
        'data_width': {range(*word['addresses']): range(word['width']) for word in jtag['words']},
        '_cells': None,
        # The cells the order of programming depends on (docs/options/program.rst): the
        # database's options (fuzzers 030-device, 033-arming, 034-security).
        'arming_switch_fuse': config['arming_switch']['fuses'][0],
        'read_protection_fuse': config['read_protection']['fuses'][0],
        'jtag_pin_func_fuse': config['jtag_pin_func']['fuses'][0],
    })


def _variant(base, name, idcode, mask, known=True):
    return type(name + 'Device', (base,), {'__doc__': name, 'name': base.name, 'part': name,
                                           'idcode': idcode, 'idcode_mask': mask,
                                           'idcode_known': known})


# The parts (database: `jtag.parts`) and their IDCODEs (database: `idcodes`, from the vendor's
# BSDL files, fuzzers/035-idcode). The words and the fuse packing are the same for every part
# of a density. The database has no IDCODE for the ATF1502ASVL (the vendor's readmes name no
# BSDL file for it, and the vendor programming software checks none for it). For fuseconv's own
# flow it is given the ATF1502ASV's here, as the ASVL parts of the other densities have their
# ASV part's: an assumption (`idcode_known` is False); the vendor's flow checks only that
# there is an IDCODE.
AS_DEVICES = {}
for _name, _node in _db.items():
    _base = _device(_name, _node)
    for _part in _node['jtag']['parts']:
        _idcode = _node['idcodes'].get(_part)
        if _part == _name:
            AS_DEVICES[_part] = _base
        elif _idcode is not None:
            AS_DEVICES[_part] = _variant(
                _base, _part, int(_idcode['value'], 16), int(_idcode['mask'], 16))
        else:
            assert _part.endswith('VL'), _part
            _like = AS_DEVICES[_part[:-1]]
            AS_DEVICES[_part] = _variant(
                _base, _part, _like.idcode, _like.idcode_mask, known=False)

ATF1502ASDevice = AS_DEVICES['ATF1502AS']
ATF1504ASDevice = AS_DEVICES['ATF1504AS']
ATF1508ASDevice = AS_DEVICES['ATF1508AS']


if __name__ == '__main__':
    # The packing as tables (those of fusemap/, which the database's runs were made from):
    # a cell that no fuse maps to gets a number past the last fuse.
    for device in (ATF1502ASDevice, ATF1504ASDevice, ATF1508ASDevice):
        stem = device.name.lower()
        no_fuse = (1 << device.fuse_count.bit_length()) - 1
        with open(stem + '_svf2jed.csv', 'w') as f:
            f.write('SVF ROW,SVF COL,JED\n')
            for svf_rows, svf_cols in device.data_width.items():
                for svf_row in svf_rows:
                    for svf_col in svf_cols:
                        jed_index = device.svf_to_jed_coords(svf_row, svf_col)
                        if jed_index is None: jed_index = no_fuse
                        f.write('{},{},{}\n'.format(svf_row, svf_col, jed_index))

        with open(stem + '_jed2svf.csv', 'w') as f:
            f.write('JED,SVF ROW,SVF COL\n')
            for jed_index in range(device.fuse_count):
                svf_index = device.jed_to_svf_coords(jed_index)
                if svf_index is None: continue
                f.write('{},{},{}\n'.format(jed_index, *svf_index))
