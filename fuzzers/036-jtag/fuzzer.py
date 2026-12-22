import os
import csv

from util import database, progress, root_dir


# This isn't really a fuzzer (it doesn't run the fitter): it puts what a programmer needs to
# know about the AS series into the database, so that nothing of it is only code.
#
# * The memory layout (`words`) and the fuse packing (`packing`) are read from the maps in
#   fusemap/, which were matched from the SVF files that the vendor programming software writes
#   for pattern fuse maps (fusemap/README.txt; fusemap/generate.sh repeats it). The packing is
#   stored as runs: a range of fuses that fills cells in a regular order.
# * The instructions, the keys, the waits, the order of the words and the steps of each
#   operation are those of the SVF files that the vendor programming software (Atmel ATMISP
#   7.3) writes for chains of one device, read with `python3 -m util.svfinfo`; docs/jtag/as.rst
#   ("How the flows were determined") says how to repeat it, and tests/atmisp/ holds the digests
#   of those files for inputs of ours, which `python3 -m util.fuseconv --flow vendor` has to
#   reproduce (util/test_fuseconv_vendor.py).

INSTRUCTIONS = {
    'EXTEST':            0x000,
    'SAMPLE':            0x055,
    'IDCODE':            0x059,
    'ISC_READ_UES':      0x270,
    'ISC_CONFIG':        0x280,
    'ISC_READ':          0x28c,
    'ISC_DATA':          0x290,
    'ISC_PROGRAM_ERASE': 0x29e,
    'ISC_ADDRESS':       0x2a1,
    'ISC_LATCH_ERASE':   0x2b3,
    'ISC_UNKNOWN':       0x2bf,
    'BYPASS':            0x3ff,
}

# The waits the vendor software's files have, in microseconds (each a round number of
# milliseconds and one microsecond; the first and the last another 20).
WAITS = {
    'start':       50021,   # before and after the TAP reset that starts a file
    'erase':       210001,
    'after_erase': 50001,   # after the TAP reset that follows an erase
    'program':     30001,   # for one word
    'read':        20001,   # for one word
    'disable':     10001,   # after leaving programming mode
    'end':         50021,   # after the TAP reset that ends a file
}

CONFIG_WORD, PROTECTION_WORD, USER_WORD = 0x100, 0x200, 0x300

# The steps of the vendor software's operations. A step is an array; its first element says
# what it does (docs/schema.rst, "Programming"). `call` runs a procedure of this table.
PROCEDURES = {
    'start':    [['wait', 'start'], ['reset'], ['idle'], ['wait', 'start']],
    'enable':   [['ir', 'ISC_CONFIG'], ['dr_key', 'enable'], ['idle']],
    'identify': [['ir', 'IDCODE'], ['dr_idcode', 'exact'], ['idle']],
    'disable':  [['ir', 'ISC_CONFIG'], ['dr_key', 'disable'], ['idle'], ['wait', 'disable']],
    'end':      [['reset'], ['wait', 'end']],
    'restart':  [['call', 'disable'], ['call', 'end'], ['call', 'start'], ['call', 'enable']],
    'erase': [
        ['ir', 'ISC_LATCH_ERASE'], ['ir', 'ISC_PROGRAM_ERASE'], ['idle'], ['wait', 'erase'],
        ['ir', 'ISC_UNKNOWN'], ['idle'], ['reset'], ['wait', 'after_erase'], ['idle'],
    ],
    'program_word': [
        ['ir', 'ISC_ADDRESS'], ['dr_address'], ['ir_data'], ['dr_word'],
        ['ir', 'ISC_PROGRAM_ERASE'], ['idle'], ['wait', 'program'], ['ir', 'ISC_UNKNOWN'],
    ],
    'read_word': [
        ['ir', 'ISC_ADDRESS'], ['dr_address'], ['ir', 'ISC_READ'], ['idle'], ['wait', 'read'],
        ['ir_data'],
    ],
    'program': [['each_word', 'fuses', [['call', 'program_word']], [['idle']]]],
    'verify': [
        ['each_word', 'fuses', [['call', 'read_word'], ['dr_word_expect', 'mask']], [['idle']]],
    ],
    'blank_check': [
        ['each_word', 'blank', [['call', 'read_word'], ['dr_word_expect', 'nomask']], [['idle']]],
    ],
    # read protection on, every other cell of the word left alone
    'secure': [['word', PROTECTION_WORD, 7, [['call', 'program_word'], ['idle']]]],
    # what the vendor software does to see whether a device is protected: it reads the
    # configuration word and shifts one bit more than the word has, comparing nothing
    'status': [['word', CONFIG_WORD, 'blank', [['call', 'read_word'], ['dr_status'], ['idle']]]],
    'read_ues': [
        ['word', USER_WORD, 0, [
            ['ir', 'ISC_READ_UES'], ['idle'], ['wait', 'read'], ['dr_word_expect', 'nomask'],
            ['idle'],
        ]],
    ],
}

def operation(*names):
    return [['call', name] if isinstance(name, str) else name
            for name in ('start', 'enable', 'identify') + names + ('disable', 'end')]

# The vendor software's operations for one device (its names in the comments).
OPERATIONS = {
    # Program/Verify; with a fuse map whose security field (G) is 1, read protection is set
    'program':        operation('erase', 'restart', 'program', 'verify',
                                ['if_security', [['call', 'secure']]]),
    # Program/Verify/Secure
    'program_secure': operation('erase', 'restart', 'program', 'verify', 'secure',
                                'restart', 'status'),
    'verify':         operation('verify'),                                # Verify
    'erase':          operation('erase', 'restart', 'blank_check'),       # Erase
    'blank_check':    operation('blank_check', 'restart', 'status'),      # Blank Check
    'secure':         operation('secure', 'restart', 'status'),           # Secure
    'verify_secure':  operation('restart', 'status'),                     # Verify Secure
    'read_ues':       operation('read_ues'),                              # Read UES
    # Load: it reads every word (into a fuse map; its file compares them with a blank device's)
    'read':           operation('restart', 'status', 'blank_check'),
    'identify':       operation(),                                        # Bypass
}

# The names the vendor software has for the parts of a density; what this node says holds for
# each of them. (Their IDCODEs are in `idcodes`, from the BSDL files, but for the ATF1502ASVL,
# for which the vendor publishes none and the vendor software checks none.)
PARTS = ('', 'L', 'V', 'VL')


def read_map(device_name, fuse_count):
    """fuse -> (address, bit) and (address, bit) -> fuse or None, from fusemap/ (where a cell
    that no fuse maps to has a number past the last fuse)."""
    stem = os.path.join(root_dir, 'fusemap', device_name.lower())
    jed_to_svf, svf_to_jed = {}, {}
    with open(stem + '_jed2svf.csv') as f:
        rows = csv.reader(f)
        next(rows)
        for jed, row, col in rows:
            if int(jed) < fuse_count:
                assert int(jed) not in jed_to_svf
                jed_to_svf[int(jed)] = (int(row), int(col))
    with open(stem + '_svf2jed.csv') as f:
        rows = csv.reader(f)
        next(rows)
        for row, col, jed in rows:
            svf_to_jed[int(row), int(col)] = int(jed) if int(jed) < fuse_count else None
    return jed_to_svf, svf_to_jed


def words_of(svf_to_jed):
    """[{addresses: range, width, instruction}], by address: consecutive words of one width
    together. The instruction is the one that selects the data register for the words: the
    vendor software's files have ISC_DATA plus the upper three bits of the address."""
    width = {}
    for address, bit in svf_to_jed:
        width[address] = max(width.get(address, 0), bit + 1)
    words = []
    for address in sorted(width):
        instruction = INSTRUCTIONS['ISC_DATA'] + (address >> 8)
        if words and words[-1]['addresses'][1] == address and \
                (words[-1]['width'], words[-1]['instruction']) == (width[address], instruction):
            words[-1]['addresses'][1] = address + 1
        else:
            words.append({'addresses': [address, address + 1], 'width': width[address],
                          'instruction': instruction})
    return words


def run_cell(run, fuse):
    """The cell of `fuse` in a packing run (docs/schema.rst, "Programming")."""
    q, r = divmod(fuse - run['fuses'][0], run['period'])
    if run['along'] == 'address':
        return run['address'] + r, run['bit'] - q
    else:
        return run['address'] + q, run['bit'] - r


def runs_of(jed_to_svf):
    """The packing as runs, each as long as it can be."""
    fuses = sorted(jed_to_svf)
    runs, index = [], 0
    while index < len(fuses):
        first = fuses[index]
        address, bit = jed_to_svf[first]
        # along which axis the next fuse lies, and after how many fuses the other one moves
        count = 1
        while (index + count < len(fuses) and fuses[index + count] == first + count and
                jed_to_svf[first + count] in ((address + count, bit), (address, bit - count))):
            count += 1
        along = 'address' if count > 1 and jed_to_svf[first + 1] == (address + 1, bit) else 'bit'
        run = {'fuses': [first, first + count], 'address': address, 'bit': bit,
               'period': count, 'along': along}
        end = first + count
        while end in jed_to_svf and jed_to_svf[end] == run_cell(run, end):
            end += 1
        run['fuses'][1] = end
        runs.append(run)
        index += end - first
    return runs


with database.transact() as db:
    for device_name, device in db.items():
        progress(device_name)
        if not device_name.endswith('AS'):
            progress()
            print(f"Skipping {device_name}: only the AS series has its programming data here")
            continue

        fuse_count = device['ranges']['reserved'][1]
        jed_to_svf, svf_to_jed = read_map(device_name, fuse_count)
        words = words_of(svf_to_jed)
        packing = runs_of(jed_to_svf)

        # every fuse but the reserved ones has a cell, the runs give exactly the map, and the
        # map's two directions agree
        reserved = range(*device['ranges']['reserved'])
        assert set(jed_to_svf) == set(range(fuse_count)) - set(reserved), device_name
        for run in packing:
            for fuse in range(*run['fuses']):
                assert run_cell(run, fuse) == jed_to_svf[fuse], (device_name, fuse)
        assert sum(run['fuses'][1] - run['fuses'][0] for run in packing) == len(jed_to_svf)
        for fuse, cell in jed_to_svf.items():
            assert svf_to_jed[cell] == fuse, (device_name, fuse)
        assert sum(fuse is not None for fuse in svf_to_jed.values()) == len(jed_to_svf)

        # the order the vendor software goes through the words in: the product term words, the
        # macrocell words, the multiplexer words, then protection, user signature, configuration
        array_end = max(word['addresses'][1] for word in words if word['addresses'][1] <= 0x100)
        order = [[12, 108], [128, 224], [0, 12], [224, array_end],
                 [PROTECTION_WORD, PROTECTION_WORD + 1], [USER_WORD, USER_WORD + 1],
                 [CONFIG_WORD, CONFIG_WORD + 1]]
        covered = sorted(a for lo, hi in order for a in range(lo, hi))
        assert covered == sorted(a for w in words for a in range(*w['addresses'])), device_name

        device['jtag'] = {
            'ir_length': 10,
            'instructions': INSTRUCTIONS,
            'key_length': 10,
            'enable_key': 0x1b9,
            'disable_key': 0x000,
            'address_length': 11,
            'parts': [device_name + suffix for suffix in PARTS],
            'words': words,
            'packing': packing,
            'flow': {
                'waits': WAITS,
                'order': order,
                'status_length': 33,
                'procedures': PROCEDURES,
                'operations': OPERATIONS,
            },
        }
