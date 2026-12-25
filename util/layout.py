"""Regularities in where the fuses of the chip database are, found by looking at the database
alone: an analysis of the names that the fuzzers found, and of the places that they left
unnamed (notes/layout.txt).

One part of it goes into the database, by fuzzers/037-layout: `derive` names three options of
the macrocells that have no pin (`DERIVED_OPTIONS`), which the fitter cannot be asked for, by
the rule that every option fuse found by the fuzzers follows, and only if the rule's checks
hold. The device's `derived` node lists those leaves. The rest of what the analysis
suggests is a prediction and is not in the database (tests/bscan/predicted has the cases that
put some of it to a chip).

    python3 -m util.layout [DEVICE...]
"""

import sys
import copy
import json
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


# The options of a macrocell without a pin that the layout rule names in the database
# (fuzzers/037-layout). The fuzzers of these options find a macrocell's fuse by what a design
# with the macrocell's pin does to it, so they find none for a macrocell without one.
DERIVED_OPTIONS = ('d_mux', 'dfast_mux', 'low_power')


class LayoutError(Exception):
    """A precondition of naming fuses by the layout rule does not hold."""


def pinless(device):
    """The macrocells whose pad has a pin in no package."""
    pads = set().union(*(set(pinout) for pinout in device['pins'].values()))
    return [name for name, macrocell in device['macrocells'].items()
            if macrocell['pad'] not in pads]


def fitted(device):
    """A copy of `device` without the leaves that `derive` names: what the fitter runs gave."""
    device = copy.deepcopy(device)
    for name in pinless(device):
        for option_name in DERIVED_OPTIONS:
            device['macrocells'][name].pop(option_name, None)
    device.pop('derived', None)
    return device


def all_fuses(node):
    """Every fuse that a leaf below `node` names."""
    found = set()
    if isinstance(node, dict):
        if isinstance(node.get('fuses'), list):
            found.update(node['fuses'])
        for value in node.values():
            found |= all_fuses(value)
    return found


def derivation(device):
    """The `DERIVED_OPTIONS` of the macrocells without a pin, placed by the rule of
    `macrocell_layout`, with the values that the macrocells of the same class (parity of the
    index in the block, half of the device) have for the option: 'leaves', {macrocell: {option:
    leaf}}; and the numbers of the checks. None for a device in which every macrocell has a pin.

    Nothing is returned unless all of this holds on the database given (LayoutError if not):

    1. the rule gives the place of every option fuse that the fuzzers named, without exception;
    2. the macrocells that lack an option are the ones without a pin, they all lack the same
       options, the `DERIVED_OPTIONS` among them, and the rule places every one of them;
    3. the fuses so placed are in the macrocell range, and nothing in the device names one;
    4. the named fuses, the placed ones and the 16 empty columns of each row are the whole
       macrocell range, exactly;
    5. o_mux and dfast_mux are one fuse in every macrocell that has them, and the rule places
       them on one fuse in every macrocell that lacks them;
    6. the fuses placed for the `DERIVED_OPTIONS` of a macrocell are distinct;
    7. all macrocells of a class agree on the values of an option.

    Leaves that an earlier run put there are not taken as known: the device is looked at
    without them (`fitted`), so that a second run gives what the first gave."""
    names = pinless(device)
    if not names:
        return None
    device = fitted(device)

    def require(condition, message):
        if not condition:
            raise LayoutError(message)

    layout = macrocell_layout(device)
    # 1
    require(not layout['ambiguous'],
            f"the rule has more than one place for {sorted(layout['ambiguous'])[:3]}")
    # 2
    require(not layout['unplaced'], f"the rule places nothing for {layout['unplaced'][:3]}")
    lacking = {}
    for (macrocell_name, option_name), fuses in layout['predicted'].items():
        lacking.setdefault(macrocell_name, {})[option_name] = fuses
    require(sorted(lacking) == sorted(names),
            "the macrocells that lack options are not the ones without a pin")
    require(len({tuple(sorted(options)) for options in lacking.values()}) == 1,
            "the macrocells without a pin do not all lack the same options")
    require(all(option_name in options for options in lacking.values()
                for option_name in DERIVED_OPTIONS),
            f"a macrocell without a pin has one of {DERIVED_OPTIONS} already")
    # 3
    placed = {fuse for options in lacking.values() for fuses in options.values()
              for fuse in fuses}
    first, last = device['ranges']['macrocells']
    require(all(first <= fuse < last for fuse in placed), "a fuse is placed outside the range")
    require(not placed & all_fuses(device), "a placed fuse is named already")
    # 4
    empty = layout['region'] // 80 * 16
    require(len(layout['named']) + len(placed) + empty == layout['region'],
            "named, placed and empty fuses are not the whole macrocell range")
    # 5
    for macrocell_name, macrocell in device['macrocells'].items():
        if 'o_mux' in macrocell:
            require(macrocell['o_mux']['fuses'] == macrocell['dfast_mux']['fuses'],
                    f"o_mux and dfast_mux of {macrocell_name} are not one fuse")
    for macrocell_name, options in lacking.items():
        require(options['o_mux'] == options['dfast_mux'],
                f"o_mux and dfast_mux of {macrocell_name} are not placed on one fuse")
    # 6
    derived_fuses = [fuse for options in lacking.values() for option_name in DERIVED_OPTIONS
                     for fuse in options[option_name]]
    require(len(set(derived_fuses)) == len(derived_fuses),
            "two of the options to name are placed on one fuse")

    # 7: the values, from the macrocells of the same class that have the option
    blocks = list(device['blocks'])
    def kind(macrocell_name):
        for block_index, block_name in enumerate(blocks):
            if macrocell_name in device['blocks'][block_name]['macrocells']:
                index = device['blocks'][block_name]['macrocells'].index(macrocell_name)
                return index % 2, block_index >= len(blocks) // 2
    values = {}
    for macrocell_name, macrocell in device['macrocells'].items():
        for option_name in DERIVED_OPTIONS:
            if option_name in macrocell:
                values.setdefault((option_name, kind(macrocell_name)), set()).add(
                    tuple(sorted(macrocell[option_name]['values'].items())))
    leaves = {}
    for macrocell_name in names:
        leaves[macrocell_name] = {}
        for option_name in DERIVED_OPTIONS:
            found = values.get((option_name, kind(macrocell_name)), set())
            require(len(found) == 1, f"the macrocells like {macrocell_name} do not agree on the "
                                     f"values of {option_name}")
            leaves[macrocell_name][option_name] = {
                'fuses': lacking[macrocell_name][option_name],
                'values': dict(next(iter(found))),
            }
    return {
        'leaves': leaves,
        'known': layout['known'],                   # option leaves that the rule reproduces
        'lacking': sorted(next(iter(lacking.values()))),    # options that the macrocells lack
        'named': len(layout['named']), 'placed': len(placed), 'empty': empty,
        'region': layout['region'],
        'classes': {key: dict(next(iter(found))) for key, found in sorted(values.items())},
        'have': {option_name: sum(option_name in macrocell
                                  for macrocell in device['macrocells'].values())
                 for option_name in DERIVED_OPTIONS},
    }


def derive(device):
    """{macrocell: {option: leaf}}, the leaves of `derivation`; {} where there are none."""
    found = derivation(device)
    return found['leaves'] if found else {}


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
    found = derivation(device)
    device = fitted(device)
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

    if found:
        leaves = found['leaves']
        out(f"    named by the rule (fuzzers/037-layout): {', '.join(DERIVED_OPTIONS)} of "
            f"{len(leaves)} macrocells without a pin, "
            f"{sum(len(options) for options in leaves.values())} leaves")
        out(f"      the rule gives the place of {found['known']} option leaves of the fuzzers, "
            f"with no exception")
        out(f"      the macrocells without a pin lack {', '.join(found['lacking'])}: "
            f"{found['placed']} fuses placed, none of them named; {found['named']} named + "
            f"{found['placed']} placed + {found['empty']} empty = {found['region']}")
        for option_name in DERIVED_OPTIONS:
            tables = {json.dumps(values, sort_keys=True)
                      for (name, _), values in found['classes'].items() if name == option_name}
            classes = sum(name == option_name for name, _ in found['classes'])
            out(f"      {option_name}: values {', '.join(sorted(tables))} in "
                f"{found['have'][option_name]} macrocells with a pin, {classes} classes of "
                f"parity and half")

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
