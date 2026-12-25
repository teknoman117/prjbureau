import os
import re
import csv
import glob
import json
import math
import hashlib
from concurrent.futures import ThreadPoolExecutor

from util import database, progress, root_dir, atmisp, vendor


# What a programmer needs to know about an AS-series device (the node `jtag`, docs/schema.rst),
# derived from the SVF files that the vendor programming software (Atmel ATMISP 7.3) writes for
# inputs made here. Nothing in this file is a fact about a device: the constants below say what
# is asked of the vendor software and how what is found is named. The vendor software is run
# through util.atmisp, without a display; its files stay in work/jtag/ (see CLAUDE.md here).
#
# This module must not use util.device, util.fuseconv or what is built on them: they read the
# node that this step writes.

# ---- what is asked of the vendor software (the method) ----

# The names tried for the parts of a density: the name of the database entry and that name with
# each of these added. A part is one that the vendor software writes an SVF file for.
PART_SUFFIXES = ('', 'L', 'V', 'VL')

# The operations asked for: the name in the database, the vendor software's operation
# (util.atmisp.OPERATIONS), and whether the vendor software is given a fuse map for it.
OPERATIONS = (
    ('program',        'program',        True),     # Program/Verify
    ('program_secure', 'program-secure', True),     # Program/Verify/Secure
    ('verify',         'verify',         True),     # Verify
    ('erase',          'erase',          False),    # Erase
    ('blank_check',    'blank-check',    False),    # Blank Check
    ('secure',         'secure',         False),    # Secure
    ('verify_secure',  'verify-secure',  False),    # Verify Secure
    ('read_ues',       'read-ues',       False),    # Read UES
    ('read',           'load',           False),    # Load
    ('identify',       'bypass',         False),    # Bypass
)

# The fuse maps an operation with a fuse map is asked for: every fuse 0 and every fuse 1, each
# without and with the security field (G1). What differs between the first two is the fuse
# map's; what the security field adds is the security step.
MAPS = (('zeros', 0, 0), ('ones', 1, 0), ('zeros-g1', 0, 1), ('ones-g1', 1, 1))

jobs = int(os.environ.get('PRJBUREAU_JOBS', '1'))
work_dir = os.path.join(root_dir, 'work', 'jtag')


# ---- running the vendor software ----

def jed_text(fuses, security=0):
    """A JED file of `fuses` (an iterable of 0/1), as util.fuseconv writes one (which this step
    cannot use), with the security field if it is 1."""
    fuses = ''.join(str(fuse) for fuse in fuses)
    lines = ["\x02*", f"QF{len(fuses)}* F0*"]
    if security:
        lines.append("G1*")
    lines += [f"L{start:05d} {fuses[start:start + 64]}*" for start in range(0, len(fuses), 64)]
    return '\n'.join(lines) + "\n\x030000\n"


def vendor_svf(stem, part, operation, jed=None):
    """The SVF file `stem`.svf that the vendor software writes for `operation` on `part` (with
    the JED text `jed`); None if it writes none. A file that is there from an earlier run for the
    same request and the same vendor software is kept."""
    request = json.dumps([vendor.sha1('ATMISP.exe'), part, operation,
                          None if jed is None else hashlib.sha256(jed.encode()).hexdigest()])
    key = stem + '.key'
    if os.path.exists(key) and open(key).read() == request:
        return stem + '.svf' if os.path.exists(stem + '.svf') else None
    os.makedirs(os.path.dirname(stem), exist_ok=True)
    for name in (key, stem + '.svf', stem + '.log'):
        if os.path.exists(name):
            os.remove(name)
    if jed is not None:
        with open(stem + '.jed', 'w') as f:
            f.write(jed)
    ok, transcript = atmisp.convert(part, operation, None if jed is None else stem + '.jed',
                                    stem + '.svf')
    with open(stem + '.log', 'w') as f:
        f.write(transcript)
    with open(key, 'w') as f:
        f.write(request)
    return stem + '.svf' if ok else None


def run_all(requests):
    """{name: file or None} for {name: (stem, part, operation, jed)}, `jobs` at a time."""
    names = sorted(requests)
    with ThreadPoolExecutor(max(1, jobs)) as executor:
        def one(name):
            file = vendor_svf(*requests[name])
            progress(0 if file else 3)
            return file
        return dict(zip(names, executor.map(one, names)))


# ---- reading an SVF file of the vendor software ----

HEADER = ['TRST ABSENT', 'ENDIR IDLE', 'ENDDR IDLE', 'HDR 0', 'HIR 0', 'TDR 0', 'TIR 0']

def read_svf(path):
    """The statements of a file after its header, as tuples:
    ('sir', length, tdi), ('sdr', length, tdi, tdo or None, mask or None),
    ('state', 'IDLE' or 'RESET'), ('wait', microseconds).
    The header says that there is one device (no header or trailer bits) and that every scan
    ends in Run-Test/Idle; a file that says anything else, or has a statement that is none of
    these, is refused."""
    with open(path, newline='') as f:
        text = re.sub(r'//[^\n]*', '', f.read())
    statements = [' '.join(statement.split()) for statement in text.split(';')]
    statements = [statement for statement in statements if statement]
    assert statements[:len(HEADER)] == HEADER, path
    events = []
    for statement in statements[len(HEADER):]:
        match = re.fullmatch(r'(SIR|SDR) (\d+) TDI \(([0-9a-f]+)\)'
                             r'(?: TDO \(([0-9a-f]+)\))?(?: MASK \(([0-9a-f]+)\))?', statement)
        if match:
            kind, length, tdi, tdo, mask = match.groups()
            number = lambda digits: None if digits is None else int(digits, 16)
            if kind == 'SIR':
                assert tdo is None and mask is None, (path, statement)
                events.append(('sir', int(length), int(tdi, 16)))
            else:
                assert mask is None or tdo is not None, (path, statement)
                events.append(('sdr', int(length), int(tdi, 16), number(tdo), number(mask)))
            continue
        match = re.fullmatch(r'STATE (IDLE|RESET)', statement)
        if match:
            events.append(('state', match.group(1)))
            continue
        match = re.fullmatch(r'RUNTEST (\d+)E-6 SEC', statement)
        if match:
            events.append(('wait', int(match.group(1))))
            continue
        assert False, (path, statement)
    return events


def one_of(values, what):
    values = set(values)
    assert len(values) == 1, f"{what}: {sorted(values)}"
    return values.pop()


# ---- the instructions and the registers ----

def bsdl_instructions(device_name):
    """(instruction length, {name: code}) as the BSDL files of the density have them."""
    found = set()
    for path in sorted(glob.glob(os.path.join(root_dir, 'bsdl', '*.[bB][sS][dD]'))):
        if not os.path.basename(path).upper().startswith(device_name[len('ATF'):]):
            continue
        with open(path, errors='replace') as f:
            text = re.sub(r'--[^\n]*', '', f.read())
        length = re.search(r'attribute\s+INSTRUCTION_LENGTH\s+of\s+\w+\s*:\s*entity\s+is\s+(\d+)',
                           text, re.I)
        opcodes = re.search(r'attribute\s+INSTRUCTION_OPCODE\s+of\s+\w+\s*:\s*entity\s+is\s*'
                            r'((?:"[^"]*"\s*&?\s*)+);', text, re.I)
        opcodes = ''.join(re.findall(r'"([^"]*)"', opcodes.group(1)))
        found.add((int(length.group(1)),
                   tuple(sorted((name, int(bits, 2))
                                for name, bits in re.findall(r'(\w+)\s*\(([01]+)\)', opcodes)))))
    length, opcodes = one_of(found, f"{device_name}: the BSDL files' instructions")
    return length, dict(opcodes)


def instructions_of(files, program_a, program_b, bsdl):
    """The instructions that the files have, named: {name: code}, and the registers' facts.

    `files` is every file of the density; `program_a` and `program_b` are the files of the
    programming operation for two fuse maps that differ in every fuse.

    The names are the BSDL files' where they have the code. The others are named for what the
    files show of them (a convention, docs/jtag/as.rst):

    ISC_CONFIG         the instruction of the first scan of every file; the register it selects
                       takes the key
    ISC_DATA           the lowest of the instructions whose register takes what differs with the
                       fuse map (a word)
    ISC_ADDRESS        the instruction whose register is the last one scanned before such an
                       instruction (it takes the address of the word)
    ISC_PROGRAM_ERASE  the instruction that follows a word shifted in without an expected value
    ISC_READ           the instruction between the address and a word shifted with one
    ISC_LATCH_ERASE    the instruction directly before an ISC_PROGRAM_ERASE that follows no word
    ISC_READ_UES       an instruction not named so far whose register is scanned
    ISC_UNKNOWN        the one instruction that is left: nothing is scanned after it
    """
    names = dict(bsdl)
    def name(role, codes):
        code = one_of(codes, role)
        assert code not in names.values(), (role, code)
        names[role] = code
        return code

    facts = {'ir_length': one_of((e[1] for events in files for e in events if e[0] == 'sir'),
                                 'instruction length')}
    scans = lambda events: [e for e in events if e[0] in ('sir', 'sdr')]

    config = name('ISC_CONFIG', (scans(events)[0][2] for events in files
                                 if scans(events)[0][0] == 'sir'))
    assert all(scans(events)[0] == ('sir', facts['ir_length'], config) for events in files)
    keys = [[after for scan, after in zip(scans(events), scans(events)[1:])
             if scan[0] == 'sir' and scan[2] == config] for events in files]
    assert all(key[0] == 'sdr' and key[3] is None for file in keys for key in file)
    facts['key_length'] = one_of((key[1] for file in keys for key in file), 'key length')
    facts['enable_key'] = one_of((file[0][2] for file in keys), 'enable key')
    facts['disable_key'] = one_of((file[-1][2] for file in keys), 'disable key')
    assert {key[2] for file in keys for key in file} == \
        {facts['enable_key'], facts['disable_key']}

    # what differs between the two fuse maps is a word, scanned through a data register
    assert len(program_a) == len(program_b)
    data = [index for index, (a, b) in enumerate(zip(program_a, program_b)) if a != b]
    assert data and all(program_a[index][0] == 'sdr' and program_b[index][0] == 'sdr' and
                        program_a[index][1] == program_b[index][1] for index in data)
    is_data = set(data)
    data_instructions, address, address_length, program, read, words = set(), set(), set(), \
        set(), set(), {}
    for index in data:
        assert program_a[index - 1][0] == 'sir', index
        data_instructions.add(program_a[index - 1][2])
        before = max(i for i in range(index) if program_a[i][0] == 'sdr' and i not in is_data)
        assert program_a[before - 1][0] == 'sir' and program_a[before][3] is None, index
        address.add(program_a[before - 1][2])
        address_length.add(program_a[before][1])
        between = [e[2] for e in program_a[before + 1:index - 1] if e[0] == 'sir']
        word = (program_a[index][1], program_a[index - 1][2])
        assert words.setdefault(program_a[before][2], word) == word, index
        if program_a[index][3] is None:
            assert not between and program_a[index + 1][0] == 'sir', index
            program.add(program_a[index + 1][2])
        else:
            read.update(between)
            assert len(between) == 1, index
    name('ISC_DATA', [min(data_instructions)])
    name('ISC_ADDRESS', address)
    facts['address_length'] = one_of(address_length, 'address length')
    program = name('ISC_PROGRAM_ERASE', program)
    name('ISC_READ', read)

    seen = {e[2] for events in files for e in events if e[0] == 'sir'}
    unnamed = lambda: seen - set(names.values()) - data_instructions
    name('ISC_LATCH_ERASE', (a[2] for events in files for a, b in zip(events, events[1:])
                             if a[0] == 'sir' and b == ('sir', facts['ir_length'], program)
                             and a[2] in unnamed()))
    name('ISC_READ_UES', (scan[2] for events in files
                          for scan, after in zip(scans(events), scans(events)[1:])
                          if scan[0] == 'sir' and scan[2] in unnamed() and after[0] == 'sdr'))
    name('ISC_UNKNOWN', unnamed())
    assert not unnamed()
    return names, facts, words, data_instructions


# ---- from statements to steps ----

class Token:
    """A step of the flat sequence, with the address and the value of the word it is done on,
    where it is done on one."""
    def __init__(self, step, address=None, value=None):
        self.step, self.address, self.value = step, address, value


def wait_name(tokens, names):
    """The name of the wait that comes after `tokens`: for what it follows (a convention).

    end          directly after a TAP reset
    after_erase  the same, where the last instruction before the reset is ISC_UNKNOWN
    and otherwise, for the last step before it that is not a move to Run-Test/Idle:
    program      ISC_PROGRAM_ERASE after a word was shifted in
    erase        ISC_PROGRAM_ERASE otherwise
    read         ISC_READ or ISC_READ_UES
    disable      the key that leaves programming mode
    start        anything else (the beginning of a file, another wait, a TAP reset)
    """
    steps = [token.step for token in tokens]
    if steps and steps[-1] == ['reset']:
        instructions = [step for step in steps if step[0] in ('ir', 'ir_data')]
        return 'after_erase' if instructions and instructions[-1] == ['ir', 'ISC_UNKNOWN'] \
            else 'end'
    steps = [step for step in steps if step != ['idle']]
    if steps and steps[-1] == ['ir', 'ISC_PROGRAM_ERASE']:
        return 'program' if steps[-2] == ['dr_word'] else 'erase'
    if steps and steps[-1] in (['ir', 'ISC_READ'], ['ir', 'ISC_READ_UES']):
        return 'read'
    if steps and steps[-1] == ['dr_key', 'disable']:
        return 'disable'
    return 'start'


def tokens_of(events, names, facts, words, data_instructions, waits, identification):
    """The flat steps of a file. `waits` ({name: microseconds}), `identification` (the scans
    after IDCODE) and facts['status_length'] are added to."""
    code_names = {code: name for name, code in names.items()}
    tokens, last, address = [], None, None
    for event in events:
        if event[0] == 'sir':
            code = event[2]
            if code in data_instructions:
                assert address is not None and words[address][1] == code, event
                last = 'data'
                tokens.append(Token(['ir_data'], address))
            else:
                last = code_names[code]
                tokens.append(Token(['ir', last]))
        elif event[0] == 'sdr':
            _, length, tdi, tdo, mask = event
            ones = (1 << length) - 1
            if last == 'ISC_CONFIG':
                assert length == facts['key_length'] and tdo is None, event
                which = {facts['enable_key']: 'enable', facts['disable_key']: 'disable'}[tdi]
                tokens.append(Token(['dr_key', which]))
            elif last == 'IDCODE':
                identification.add((length, tdi, tdo, mask))
                tokens.append(Token(['dr_idcode', 'exact']))
            elif last == 'ISC_ADDRESS':
                assert length == facts['address_length'] and tdo is None and tdi in words, event
                address = tdi
                tokens.append(Token(['dr_address'], address))
            elif last == 'data' and length == words[address][0]:
                if tdo is None:
                    tokens.append(Token(['dr_word'], address, tdi))
                else:
                    assert tdo == tdi and mask in (None, ones), event
                    tokens.append(Token(['dr_word_expect', 'nomask' if mask is None else 'mask'],
                                        address, tdi))
            elif last == 'data':
                # a scan of another length than the word's: nothing in, nothing expected
                assert tdi == 0 and tdo is None, event
                assert facts.setdefault('status_length', length) == length, event
                tokens.append(Token(['dr_status']))
            elif last == 'ISC_READ_UES':
                # a register that no address was given for: taken as the one word that is as
                # long (a convention; the files do not say which cells it holds)
                assert tdo == tdi and mask in (None, ones), event
                word = one_of((a for a, (width, _) in words.items() if width == length),
                              f"the word of {length} bits")
                tokens.append(Token(['dr_word_expect', 'nomask' if mask is None else 'mask'],
                                    word, tdi))
            else:
                assert False, (last, event)
            last = None
        elif event[0] == 'state':
            tokens.append(Token([{'IDLE': 'idle', 'RESET': 'reset'}[event[1]]]))
        else:
            name = wait_name(tokens, names)
            assert waits.setdefault(name, event[1]) == event[1], (name, event[1], waits[name])
            tokens.append(Token(['wait', name]))
    return tokens


WORD_STEPS = ('ir_data', 'dr_address', 'dr_word', 'dr_word_expect')
ADDRESS = ['ir', 'ISC_ADDRESS']

def source_of(values, widths, address, packed):
    """Where the value of the word at `address` comes from: `values` is what each variant of
    the file (one per fuse map) shifts for it, `packed` the words of each variant's fuse map."""
    if not values[0]:
        return 'blank'                          # the word is addressed, its value not shifted
    if packed is not None and all(value == words[address]
                                  for variant, words in zip(values, packed) for value in variant):
        return 'fuses'
    constant = one_of((value for variant in values for value in variant),
                      f"the value of the word at {address}")
    return 'blank' if constant == (1 << widths[address]) - 1 else constant


def structure(variants, widths, packed=None):
    """The steps of an operation from the flat steps of its files (`variants`: one per fuse
    map, or one). The steps on words are gathered by two rules:

    * `each_word`: where the steps from one ISC_ADDRESS to the next are the same for a word and
      the word at the next address, they are the steps of a loop over words. A range of the
      loop ends where a word is followed by other steps than the loop's (those are the steps
      after a range, taken from the first range that is followed by another) or by another
      address than the next; the loop ends where what follows does not begin with its steps, or
      comes back to a word it has had.
    * `word`: any other step that is done on a word is in a `word` step, together with the
      steps up to the last one for the same word: the shortest run of steps that has them all.
    """
    tokens = variants[0]
    for variant in variants[1:]:
        assert [(t.step, t.address) for t in variant] == [(t.step, t.address) for t in tokens]
    steps = [token.step for token in tokens]
    starts = [index for index, step in enumerate(steps) if step == ADDRESS] + [len(steps)]
    end_of = dict(zip(starts, starts[1:]))
    address_of = lambda start: tokens[start + 1].address
    values_of = lambda first, last: [[t.value for t in variant[first:last]
                                      if t.step[0] in ('dr_word', 'dr_word_expect')]
                                     for variant in variants]

    out, index, order = [], 0, None
    while index < len(steps):
        if steps[index] == ADDRESS:
            assert steps[index + 1] == ['dr_address'], index
            end = end_of[index]
            body = steps[index:end]
            begins = lambda start: start < len(steps) and \
                steps[start:start + len(body)] == body
            if begins(end) and address_of(end) == address_of(index) + 1:
                ranges, sources, after, seen, first, start = [], set(), None, set(), None, index
                while True:
                    address = address_of(start)
                    first = address if first is None else first
                    seen.add(address)
                    sources.add(source_of(values_of(start, start + len(body)), widths, address,
                                          packed))
                    rest = steps[start + len(body):end_of[start]]
                    following = end_of[start]
                    more = begins(following) and address_of(following) not in seen
                    if more and not rest and address_of(following) == address + 1:
                        start = following
                        continue
                    ranges.append([first, address + 1])
                    first = None
                    if more and (after is None or rest == after):
                        after, start = rest, following
                        continue
                    after = [] if after is None else after
                    assert rest[:len(after)] == after, start
                    index = start + len(body) + len(after)
                    break
                source = one_of(map(str, sources), "the source of a loop over words")
                assert source in ('fuses', 'blank'), source
                assert order in (None, ranges), (order, ranges)
                order = ranges
                out.append(['each_word', source, body, after])
                continue
            last = max(i for i in range(index, end) if steps[i][0] in WORD_STEPS)
            out.append(['word', address_of(index),
                        source_of(values_of(index, last + 1), widths, address_of(index), packed),
                        steps[index:last + 1]])
            index = last + 1
        elif steps[index][0] in WORD_STEPS:
            address = tokens[index].address
            out.append(['word', address,
                        source_of(values_of(index, index + 1), widths, address, packed),
                        [steps[index]]])
            index += 1
        else:
            out.append(steps[index])
            index += 1
    return out, order


def with_security(plain, secure):
    """The steps of an operation from its steps without (`plain`) and with the security field:
    what the field adds, as one `if_security` step (as early as the two allow)."""
    if plain == secure:
        return plain
    head = 0
    while head < len(plain) and plain[head] == secure[head]:
        head += 1
    tail = 0
    while tail < len(plain) - head and plain[len(plain) - 1 - tail] == secure[len(secure) - 1 - tail]:
        tail += 1
    assert head + tail == len(plain), "the security field does more than add steps"
    return plain[:head] + [['if_security', secure[head:len(secure) - tail]]] + plain[head:]


# ---- the packing ----

def packing_of(count, pattern_words, widths):
    """fuse -> (address, bit) from the words that the programming operation shifts in for the
    pattern fuse maps: in pattern n, fuse i is bit n of i, so the patterns spell in every cell
    the number of its fuse. A cell that is 1 in every pattern spells a number past the last fuse:
    no fuse is in it."""
    cells = {}
    for address, width in sorted(widths.items()):
        for bit in range(width):
            fuse = sum(((words[address] >> bit) & 1) << n for n, words in enumerate(pattern_words))
            if fuse == (1 << len(pattern_words)) - 1:
                continue
            assert fuse < count and fuse not in cells, (address, bit, fuse)
            cells[fuse] = (address, bit)
    return cells


def run_cell(run, fuse):
    """The cell of `fuse` in a packing run (docs/schema.rst)."""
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


def words_of(widths, words):
    """[{addresses: range, width, instruction}], by address: consecutive words that are alike
    together."""
    out = []
    for address in sorted(widths):
        width, instruction = words[address]
        if out and out[-1]['addresses'][1] == address and \
                (out[-1]['width'], out[-1]['instruction']) == (width, instruction):
            out[-1]['addresses'][1] = address + 1
        else:
            out.append({'addresses': [address, address + 1], 'width': width,
                        'instruction': instruction})
    return out


def write_maps(stem, cells, widths, count):
    """The packing as the tables of fusemap/ (for comparing; a cell without a fuse has the
    number that the patterns spell there)."""
    no_fuse = (1 << math.ceil(math.log2(count))) - 1
    fuse_of = {cell: fuse for fuse, cell in cells.items()}
    with open(stem + '_svf2jed.csv', 'w') as f:
        f.write('SVF ROW,SVF COL,JED\n')
        for address in sorted(widths):
            for bit in range(widths[address]):
                f.write(f"{address},{bit},{fuse_of.get((address, bit), no_fuse)}\n")
    with open(stem + '_jed2svf.csv', 'w') as f:
        f.write('JED,SVF ROW,SVF COL\n')
        for fuse in sorted(cells):
            f.write("{},{},{}\n".format(fuse, *cells[fuse]))


# ---- a device ----

def derive(device_name, device):
    directory = os.path.join(work_dir, device_name)
    count = device['ranges']['reserved'][1]

    # which of the names tried the vendor software has a part for
    progress(f" parts ")
    tried = [device_name + suffix for suffix in PART_SUFFIXES]
    known = run_all({part: (os.path.join(directory, part, 'identify'), part, 'bypass', None)
                     for part in tried})
    parts = [part for part in tried if known[part]]
    assert device_name in parts, f"the vendor software has no part {device_name}"

    # every operation for every part, and the pattern fuse maps for the packing
    progress(f" operations ")
    requests = {}
    for part in parts:
        for name, operation, with_map in OPERATIONS:
            stem = os.path.join(directory, part, name)
            if with_map:
                for map_name, fuse, security in MAPS:
                    requests[part, name, map_name] = (
                        f"{stem}-{map_name}", part, operation, jed_text([fuse] * count, security))
            else:
                requests[part, name, None] = (stem, part, operation, None)
    patterns = math.ceil(math.log2(count))
    for n in range(patterns):
        requests[device_name, 'pattern', n] = (
            os.path.join(directory, 'patterns', str(n)), device_name, 'program',
            jed_text((fuse >> n) & 1 for fuse in range(count)))
    files = run_all(requests)
    missing = sorted(map(str, (key for key, file in files.items() if file is None)))
    assert not missing, f"the vendor software wrote no file for {missing}"
    events = {key: read_svf(file) for key, file in files.items()}

    # the instructions, the keys, the lengths and the words
    progress(f" analysis")
    bsdl_length, bsdl = bsdl_instructions(device_name)
    names, facts, words, data_instructions = instructions_of(
        list(events.values()), events[device_name, 'program', 'zeros'],
        events[device_name, 'program', 'ones'], bsdl)
    assert facts['ir_length'] == bsdl_length
    widths = {address: width for address, (width, _) in words.items()}

    waits, identifications = {}, {part: set() for part in parts}
    tokens = {key: tokens_of(file, names, facts, words, data_instructions, waits,
                             identifications[key[0]])
              for key, file in sorted(events.items(), key=str)}

    # the packing: the words that the programming operation shifts in for the patterns
    def programmed(key):
        out = {}
        for token in tokens[key]:
            if token.step == ['dr_word']:
                assert out.setdefault(token.address, token.value) == token.value
        assert set(out) == set(widths), key
        return out
    cells = packing_of(count, [programmed((device_name, 'pattern', n)) for n in range(patterns)],
                       widths)
    packing = runs_of(cells)
    for run in packing:
        for fuse in range(*run['fuses']):
            assert run_cell(run, fuse) == cells[fuse], (device_name, fuse)
    assert sum(run['fuses'][1] - run['fuses'][0] for run in packing) == len(cells)
    # the fuses that are in no cell are the reserved ones
    assert sorted(set(range(count)) - set(cells)) == list(range(*device['ranges']['reserved']))
    def packed(fuse):
        out = {address: (1 << width) - 1 for address, width in widths.items()}
        if fuse == 0:
            for address, bit in cells.values():
                out[address] &= ~(1 << bit)
        return out
    write_maps(os.path.join(directory, device_name.lower()), cells, widths, count)

    # the operations: the same for every part
    order, operations = set(), {}
    for name, operation, with_map in OPERATIONS:
        found = set()
        for part in parts:
            if with_map:
                plain, plain_order = structure(
                    [tokens[part, name, 'zeros'], tokens[part, name, 'ones']], widths,
                    [packed(0), packed(1)])
                secure, secure_order = structure(
                    [tokens[part, name, 'zeros-g1'], tokens[part, name, 'ones-g1']], widths,
                    [packed(0), packed(1)])
                steps = with_security(plain, secure)
                orders = (plain_order, secure_order)
            else:
                steps, plain_order = structure([tokens[part, name, None]], widths)
                orders = (plain_order,)
            order.update(json.dumps(o) for o in orders if o is not None)
            found.add(json.dumps(steps))
        operations[name] = json.loads(one_of(found, f"{device_name}: the steps of {name}"))
    order = json.loads(one_of(order, f"{device_name}: the order of the words"))
    assert sorted(a for first, last in order for a in range(first, last)) == sorted(widths)

    # what the vendor software expects of each part's identification is what the step
    # ["dr_idcode", "exact"] says for it (docs/schema.rst), with the IDCODEs of the BSDL files
    for part in parts:
        length, tdi, tdo, mask = one_of(identifications[part], f"{part}: identification")
        idcode = device.get('idcodes', {}).get(part)
        if idcode is None:
            assert (length, tdi, tdo, mask) == (1, 1, 1, 1), (part, length, tdi, tdo, mask)
        else:
            value = int(idcode['value'], 16) & int(idcode['mask'], 16)
            assert (length, tdi, tdo, mask) == (32, 0xffffffff, value, 0xffffffff), \
                (part, length, tdi, tdo, mask)

    jtag = {
        'ir_length': facts['ir_length'],
        'instructions': dict(sorted(names.items(), key=lambda item: item[1])),
        'key_length': facts['key_length'],
        'enable_key': facts['enable_key'],
        'disable_key': facts['disable_key'],
        'address_length': facts['address_length'],
        'parts': parts,
        'words': words_of(widths, words),
        'packing': packing,
        'flow': {
            'waits': dict(sorted(waits.items())),
            'order': order,
            'status_length': facts['status_length'],
            'operations': operations,
        },
    }
    with open(os.path.join(directory, 'jtag.json'), 'w') as f:
        json.dump(jtag, f, indent=2)
    return jtag


if __name__ == '__main__':
    with database.transact() as db:
        for device_name, device in db.items():
            progress(device_name)
            if not device_name.endswith('AS'):
                progress()
                print(f"Skipping {device_name}: only the AS series has its programming data here")
                continue
            device['jtag'] = derive(device_name, device)
