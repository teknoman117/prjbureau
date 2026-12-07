import os
import re
import glob

from util import database, progress, root_dir


# This isn't really a fuzzer (it doesn't run the fitter): the IDCODE of every part is read from
# its BSDL file (bsdl/, the vendor's), where it is a 32-bit pattern in which an X marks a bit
# that may be either value. All packages of a part must agree. Each density's entry lists its
# parts (e.g. ATF1504AS and ATF1504ASV); parts without a BSDL file get no entry.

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


parts = {}
for path in sorted(glob.glob(os.path.join(root_dir, 'bsdl', '*.[bB][sS][dD]'))):
    part = 'ATF' + os.path.basename(path).split('_')[0].upper()
    code = idcode_of(path)
    assert parts.setdefault(part, code) == code, f"{path}: another IDCODE than the part's other packages"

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
