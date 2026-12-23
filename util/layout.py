"""Regularities in where the fuses of the chip database are, found by looking at the database
alone. Nothing here is a fact about a device and nothing is written to the database: this is an
analysis of names that the fuzzers found, and of the places that they left unnamed. What it
suggests of those places is a prediction (notes/layout.txt; tests/bscan/predicted has cases
that would confirm it on a chip).

    python3 -m util.layout [DEVICE...]
"""

import sys
import collections

from . import database


def macrocell_layout(device):
    """The place of every option fuse of a macrocell, as (row group, column role) within the
    macrocell's own rows and columns; the rule (option, fuse of the option, parity of the
    macrocell's index in its block, half of the device) -> place; and what it gives."""
    first, last = device['ranges']['macrocells']
    blocks = list(device['blocks'])
    where = {}                  # macrocell -> (block index, index in block)
    for block_index, block_name in enumerate(blocks):
        for index, macrocell_name in enumerate(device['blocks'][block_name]['macrocells']):
            where[macrocell_name] = (block_index, index)

    def leaves(macrocell):
        return {name: option['fuses'] for name, option in macrocell.items()
                if isinstance(option, dict) and 'fuses' in option}

    # the rows of a block and the columns of an index in a block, from the named fuses
    rows, columns = collections.defaultdict(set), collections.defaultdict(set)
    for macrocell_name, macrocell in device['macrocells'].items():
        block_index, index = where[macrocell_name]
        for fuses in leaves(macrocell).values():
            for fuse in fuses:
                row, column = divmod(fuse - first, 80)
                rows[block_index].add(row)
                columns[index].add(column)
    rows = {block_index: sorted(found) for block_index, found in rows.items()}
    columns = {index: sorted(found) for index, found in columns.items()}

    def place(macrocell_name, fuse):
        block_index, index = where[macrocell_name]
        row, column = divmod(fuse - first, 80)
        return rows[block_index].index(row), columns[index].index(column)

    def key(macrocell_name, option_name, n):
        block_index, index = where[macrocell_name]
        return option_name, n, index % 2, block_index >= len(blocks) // 2

    rule = collections.defaultdict(collections.Counter)
    known = 0
    for macrocell_name, macrocell in device['macrocells'].items():
        for option_name, fuses in leaves(macrocell).items():
            known += 1
            for n, fuse in enumerate(fuses):
                rule[key(macrocell_name, option_name, n)][place(macrocell_name, fuse)] += 1
    ambiguous = {k: dict(v) for k, v in rule.items() if len(v) > 1}

    # what the rule gives for the options that a macrocell lacks
    named = {fuse for macrocell in device['macrocells'].values()
             for fuses in leaves(macrocell).values() for fuse in fuses}
    options = {name: len(fuses) for macrocell in device['macrocells'].values()
               for name, fuses in leaves(macrocell).items()}
    predicted, unplaced = {}, []
    for macrocell_name, macrocell in device['macrocells'].items():
        block_index, index = where[macrocell_name]
        for option_name, count in options.items():
            if option_name in macrocell:
                continue
            fuses = []
            for n in range(count):
                places = rule.get(key(macrocell_name, option_name, n))
                if places is None or len(places) != 1:
                    unplaced.append((macrocell_name, option_name))
                    break
                group, role = next(iter(places))
                fuses.append(first + rows[block_index][group] * 80 + columns[index][role])
            else:
                predicted[macrocell_name, option_name] = fuses
    return {
        'rows': rows, 'columns': columns, 'known': known, 'ambiguous': ambiguous,
        'predicted': predicted, 'unplaced': unplaced, 'named': named,
        'region': last - first,
    }


def switch_layout(device):
    """The interconnect muxes as tables: for each block, (line, position) -> signal, where a
    line is a switch of the block (in the block's order) and a position a fuse of its mux."""
    tables = {}
    for block_name, block in device['blocks'].items():
        table = {}
        for line, switch_name in enumerate(block['switches']):
            mux = device['switches'][switch_name]['mux']
            erased = (1 << len(mux['fuses'])) - 1
            for position in range(len(mux['fuses'])):
                table[line, position] = None
            for name, value in mux['values'].items():
                if name != 'GND1':
                    table[line, (erased ^ value).bit_length() - 1] = name
        tables[block_name] = table
    return tables


def report(device_name, device, out=print):
    out(f"{device_name}")
    layout = macrocell_layout(device)
    out(f"  macrocell options")
    out(f"    rows of each block: " + "; ".join(
        f"{name} {layout['rows'][index]}" for index, name in enumerate(device['blocks'])))
    out(f"    columns of the first, second and last macrocell of a block: "
        f"{layout['columns'][0]}, {layout['columns'][1]}, {layout['columns'][15]}")
    out(f"    rule (option, fuse, parity of the index in the block, half) -> (row group, column): "
        f"{layout['known']} known options, {len(layout['ambiguous'])} keys with more than one place")
    by_option = collections.Counter(option for _, option in layout['predicted'])
    fuses = [fuse for found in layout['predicted'].values() for fuse in found]
    out(f"    options that macrocells lack, placed by the rule: {dict(sorted(by_option.items()))}"
        f"; not placed: {len(layout['unplaced'])}")
    out(f"    predicted fuses: {len(set(fuses))} distinct, {len(set(fuses) & layout['named'])} of "
        f"them named by a known option")
    shared = collections.Counter(len(set(layout['predicted'][m, 'o_mux']) &
                                     set(layout['predicted'][m, 'dfast_mux']))
                                 for m, option in layout['predicted'] if option == 'o_mux'
                                 if (m, 'dfast_mux') in layout['predicted'])
    if shared:
        out(f"    predicted o_mux and dfast_mux of a macrocell share a fuse: {dict(shared)}")
    padding = layout['region'] // 80 * 16
    out(f"    the region: {layout['region']} fuses = {len(layout['named'])} named + "
        f"{len(set(fuses))} predicted + {padding} in the first 16 columns of the rows"
        f" ({'exactly' if len(layout['named']) + len(set(fuses)) + padding == layout['region'] else 'NOT'})")

    tables = switch_layout(device)
    names = list(tables)
    out(f"  interconnect muxes")
    groups = collections.defaultdict(list)
    for name in names:
        groups[tuple(sorted((key, value) for key, value in tables[name].items()
                            if value and not value.startswith('GND')))].append(name)
    out(f"    blocks with the same table of (line, position) -> signal: "
        f"{[blocks for blocks in groups.values()]}")
    for blocks in groups.values():
        name = blocks[0]
        kinds = collections.Counter(
            'unnamed' if value is None else 'GND0' if value == 'GND0'
            else 'feedback' if value.endswith('_FB')
            else 'pad' if value.startswith('M') else 'dedicated input'
            for value in tables[name].values())
        times = collections.Counter(value for value in tables[name].values()
                                    if value and value.endswith('_FB'))
        usual = collections.Counter(times.values()).most_common(1)[0][0]
        odd = {signal: count for signal, count in times.items() if count != usual}
        pads = collections.Counter(collections.Counter(
            value for value in tables[name].values()
            if value and value.endswith('_PAD') and value.startswith('M')).values())
        out(f"    blocks {''.join(blocks)}, each: {len(tables[name])} positions = "
            f"{dict(sorted(kinds.items()))}; a feedback is selectable {usual} times, but "
            f"{odd or 'none other'}; a pad {dict(pads)} (times: pads)")
        for signal in odd:
            places = sorted(key for key, value in tables[name].items() if value == signal)
            out(f"      {signal} at (line, position) {places}")
        unnamed = sorted(key for key, value in tables[name].items() if value is None)
        if unnamed:
            out(f"      unnamed (line, position): {unnamed}")
        gnd0 = sorted(key for key, value in tables[name].items() if value == 'GND0')
        if gnd0:
            out(f"      GND0 (line, position): {gnd0}")

    goe = {name: switch['mux'] for name, switch in device['globals'].items()
           if name.startswith('GOE')}
    found = total = 0
    everywhere = collections.defaultdict(set)       # signal -> positions in interconnect lines
    for table in tables.values():
        for (line, position), value in table.items():
            if value:
                everywhere[value].add(position)
    for name, mux in goe.items():
        erased = (1 << len(mux['fuses'])) - 1
        for signal, value in mux['values'].items():
            if signal.startswith('GND'):
                continue
            total += 1
            found += (erased ^ value).bit_length() - 1 in everywhere.get(signal, ())
    out(f"  output enable muxes: {total} named signals, {found} of them at a position number "
        f"at which an interconnect line has the same signal")


def main():
    db = database.load()
    for device_name in sys.argv[1:] or [name for name in db if name.endswith('AS')]:
        report(device_name, db[device_name])


if __name__ == '__main__':
    main()
