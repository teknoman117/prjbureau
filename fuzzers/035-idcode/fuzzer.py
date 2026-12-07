import os
import re
import glob

from util import database, progress, root_dir


# This isn't really a fuzzer (it doesn't run the fitter): the IDCODE of every part is read from
# its BSDL file (bsdl/, the vendor's), where it is a 32-bit pattern in which an X marks a bit
# that may be either value. All packages of a part must agree. The vendor's readmes of the BSDL
# packages (bsdl/*_readme.txt) name the parts each file is for: a file named for the AS part is
# also for the low-power ASL part, and so on (e.g. "1504ASV_J44.bsd - BSDL file for
# ATF1504ASV/ASVL in ..."); those parts get the file's IDCODE. Each density's entry lists its parts
# (e.g. ATF1504AS, ATF1504ASL, ATF1504ASV and ATF1504ASVL); parts that no file is for get no entry.

def idcode_of(path):
    with open(path, errors='replace') as f:
        text = f.read()
    match = re.search(r'attribute\s+IDCODE_REGISTER\s+of\s+\w+\s*:\s*entity\s+is\s*'
                      r'((?:"[01Xx]*"\s*&?\s*)+);', text, re.I)
    bits = ''.join(re.findall(r'"([01Xx]*)"', match.group(1)))
    assert len(bits) == 32, path
    value = int(bits.upper().replace('X', '0'), 2)
    mask = int(''.join('0' if c in 'Xx' else '1' for c in bits), 2)
    return value, mask


def parts_of_readme(path):
    """file name (upper case) -> the part names the readme gives it ("ATF1504AS/ASL" -> both)."""
    out = {}
    with open(path) as f:
        for line in f:
            match = re.match(r'\s*(\S+\.bsd)\s+-\s+BSDL file for (ATF\d+)(\w+)((?:/\w+)*) in ',
                             line, re.I)
            if match:
                file, family, first, rest = match.groups()
                out[file.upper()] = [family + suffix for suffix in [first] + rest.split('/')[1:]]
    return out


readme = {}
for path in sorted(glob.glob(os.path.join(root_dir, 'bsdl', '*_readme.txt'))):
    readme.update(parts_of_readme(path))

parts = {}
for path in sorted(glob.glob(os.path.join(root_dir, 'bsdl', '*.[bB][sS][dD]'))):
    file = os.path.basename(path)
    code = idcode_of(path)
    for part in readme.get(file.upper(), ['ATF' + file.split('_')[0].upper()]):
        assert parts.setdefault(part, code) == code, f"{path}: another IDCODE for {part}"

with database.transact() as db:
    for device_name, device in db.items():
        progress(device_name)
        family = device_name[:len('ATF1502')]
        series = device_name[len('ATF1502'):]  # AS or BE
        found = {part: code for part, code in parts.items()
                 if part.startswith(family) and part[len(family):].startswith(series)}
        if not found:
            progress()
            print(f"Skipping {device_name}: no BSDL file")
            continue
        device['idcodes'] = {
            part: {'value': f"{value:08x}", 'mask': f"{mask:08x}"}
            for part, (value, mask) in sorted(found.items())
        }
