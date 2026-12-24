"""The timing table: timing.json, transcribed from the manufacturer's datasheets, with the
manufacturer's timing equations (docs/timing.rst).

    python3 -m util.timing                  the datasheets, their parts and speed grades
    python3 -m util.timing PART GRADE       the numbers of a part at a speed grade (e.g.
                                            ATF1508AS -10), and what the timing model's paths
                                            come to beside the numbers printed for them
    python3 -m util.timing PART             the cells in which the datasheet revisions of a part
                                            differ

A part can have more than one datasheet revision in the table. The numbers are those of the
latest revision that has the speed grade, unless --revision names another (any part of its
revision string that only it has: 0784P). --slew and --vccio choose the output buffer's delays
as the model's rules have them (default: fast, 5: tOD1 and tZX1).
"""

import sys
import json
import argparse

from . import database


def load():
    with open(database.path('timing.json')) as f:
        return json.load(f)


def revisions(timing, part):
    """The datasheets' entries that have `part` (e.g. 'ATF1508ASL'), the earliest first."""
    found = [entry for entry in timing['documents'] if part in entry['parts']]
    if not found:
        raise KeyError(f"no datasheet in timing.json has {part}")
    return sorted(found, key=lambda entry: entry['source']['date'])


def document(timing, part, revision=None, grade=None):
    """The datasheet's entry for `part`: the latest revision (the latest that has `grade`, if
    one is given), or the one whose revision string has `revision` in it."""
    found = revisions(timing, part)
    if revision is not None:
        named = [entry for entry in found if revision in entry['source']['revision']]
        if len(named) != 1:
            raise KeyError(f"{part}: {len(named)} datasheets have a revision with {revision!r} "
                           f"({', '.join(entry['source']['revision'] for entry in found)})")
        return named[0]
    if grade is not None:
        found = [entry for entry in found if grade in entry['grades']]
        if not found:
            raise KeyError(f"no datasheet of {part} has the speed grade {grade}")
    return found[-1]


def number(entry, ident, grade):
    """The number of a parameter at a speed grade: its maximum, or its minimum where the
    datasheet gives only that (a setup or hold time, a pulse width, a frequency)."""
    for parameter in entry['parameters']:
        if parameter['id'] == ident:
            value = parameter['values'][grade]
            return value['max'] if 'max' in value else value['min']
    raise KeyError(f"{'/'.join(entry['parts'])} has no {ident}")


def evaluate(entry, path, grade, choose=None, floor=True):
    """What a path of the timing model (timing['model']['paths']) comes to at a speed grade:
    ns, or MHz for a path that is a reciprocal. `choose` ({rule: parameter}, e.g.
    {'output_delay': 'tOD2'}) takes another of the parameters that a rule of the model lets a
    path choose from (the path's `select` says which of its parameters stands for which rule).
    Without `floor` the sum is not raised to the path's floor."""
    select = path.get('select', {})

    def chosen(ident):
        return (choose or {}).get(select.get(ident), ident)

    total = sum(number(entry, chosen(ident), grade) for ident in path['add'])
    total -= sum(number(entry, chosen(ident), grade) for ident in path.get('subtract', ()))
    if floor and 'floor' in path:
        total = max(path['floor'], total)
    if path.get('reciprocal'):
        total = 1000 / total
    return round(total, 3)


def choice(timing, slew='fast', vccio='5'):
    """What the model's rules choose for an output with that slew rate, on that I/O supply
    ('5': VCCIO = VCCINT; '3.3': the low voltage): {rule: parameter} for `evaluate`."""
    n = '3' if slew == 'slow' else '1' if vccio == '5' else '2'
    return {'output_delay': 'tOD' + n, 'output_enable_delay': 'tZX' + n}


def checks(timing):
    """Every path that stands for an external parameter, for every datasheet and speed grade:
    what it comes to and what the datasheet prints (as timing['model']['checks'] has it)."""
    out = []
    for entry in timing['documents']:
        for grade in entry['grades']:
            for path in timing['model']['paths']:
                if 'compare' not in path:
                    continue
                computed = evaluate(entry, path, grade)
                compare = path['compare']
                for parameter in entry['parameters']:
                    if parameter['id'] == compare['parameter']:
                        printed = parameter['values'][grade][compare['bound']]
                check = {'parts': entry['parts'], 'revision': entry['source']['revision'],
                         'grade': grade, 'path': path['id'], 'computed': computed,
                         'printed': printed, 'difference': round(printed - computed, 3)}
                if 'floor' in path:
                    check['sum'] = evaluate(entry, path, grade, floor=False)
                out.append(check)
    return out


def agrees(check):
    """Whether a path's sum is the printed number: a time exactly, a frequency to the last
    digit printed."""
    if check['path'].startswith('f'):
        return abs(check['difference']) < 0.05
    return check['difference'] == 0


def differences(timing, part):
    """The cells in which the datasheet revisions of a part differ, each revision against the
    one before it: [(earlier revision, later revision, parameter, what, earlier, later)], `what`
    being a speed grade (the values), 'row', 'unit', 'conditions', 'name' or 'grades'."""
    out = []
    found = revisions(timing, part)
    for earlier, later in zip(found, found[1:]):
        names = earlier['source']['revision'], later['source']['revision']
        if earlier['grades'] != later['grades']:
            out.append(names + (None, 'grades', earlier['grades'], later['grades']))
        old = {parameter['id']: parameter for parameter in earlier['parameters']}
        new = {parameter['id']: parameter for parameter in later['parameters']}
        for ident in list(old) + [ident for ident in new if ident not in old]:
            if ident not in old or ident not in new:
                out.append(names + (ident, 'row', ident in old, ident in new))
                continue
            for what in ('unit_printed', 'conditions', 'name'):
                a = old[ident].get(what, old[ident]['unit'] if what == 'unit_printed' else None)
                b = new[ident].get(what, new[ident]['unit'] if what == 'unit_printed' else None)
                if a != b:
                    out.append(names + (ident, what.replace('_printed', ''), a, b))
            for grade in earlier['grades']:
                if grade in later['grades'] and old[ident]['values'][grade] != new[ident]['values'][grade]:
                    out.append(names + (ident, grade, old[ident]['values'][grade],
                                        new[ident]['values'][grade]))
    return out


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('part', nargs='?')
    parser.add_argument('grade', nargs='?')
    parser.add_argument('--revision', help='the datasheet revision to take the numbers from')
    parser.add_argument('--slew', choices=('fast', 'slow'), default='fast')
    parser.add_argument('--vccio', choices=('5', '3.3'), default='5')
    args = parser.parse_args()
    timing = load()
    if args.part is None:
        for entry in sorted(timing['documents'], key=lambda entry: (entry['parts'][0],
                                                                    entry['source']['date'])):
            source = entry['source']
            latest = revisions(timing, entry['parts'][0])[-1] is entry
            print(f"{', '.join(entry['parts'])}: {' '.join(entry['grades'])}   "
                  f"({source['publisher']}, \"{source['title']}\", {source['revision']}, "
                  f"{source['date']}{'' if latest else '; a later revision is in the table'})")
        for note in timing['notes']:
            print(f"the model's equations: {note['publisher']}, {note['number']} "
                  f"\"{note['title']}\", {note['revision']}, {note['date']}")
        return
    grade = args.grade if args.grade is None or args.grade.startswith('-') else '-' + args.grade
    try:
        if grade is None:
            found = differences(timing, args.part)
            names = [entry['source']['revision'] for entry in revisions(timing, args.part)]
            print(f"{args.part}: {' then '.join(names)}")
            for earlier, later, ident, what, a, b in found:
                if what != 'name':
                    print(f"  {ident or '':9s} {what:10s} {a!r} -> {b!r}")
            if len(names) > 1 and not found:
                print("  no cell differs")
            return
        entry = document(timing, args.part, args.revision, None if args.revision else grade)
    except KeyError as problem:
        raise SystemExit(problem.args[0])
    if grade not in entry['grades']:
        raise SystemExit(f"speed grades of {args.part} in {entry['source']['revision']}: "
                         f"{' '.join(entry['grades'])}")
    choose = choice(timing, args.slew, args.vccio)
    print(f"{entry['source']['publisher']}, {entry['source']['revision']} "
          f"({entry['source']['date']}); output: slew rate {args.slew}, VCCIO {args.vccio} V")
    for parameter in entry['parameters']:
        value = parameter['values'].get(grade)
        if value is None:
            continue
        text = ', '.join(f"{bound} {number:g}" for bound, number in value.items())
        print(f"{parameter['id']:9s} {text:18s} {parameter['unit']:4s} {parameter['name']}"
              f"  [{parameter['table']}, page {parameter['page']}]")
    print()
    for path in timing['model']['paths']:
        try:
            computed = evaluate(entry, path, grade, choose)
        except KeyError:
            continue
        select = path.get('select', {})
        names = [[choose.get(select.get(ident), ident) for ident in path.get(part, ())]
                 for part in ('add', 'subtract')]
        terms = ' + '.join(names[0]) + ''.join(f" - {ident}" for ident in names[1])
        line = f"{path['id']:16s} {computed:8g}  = {'1000 / (' + terms + ')' if path.get('reciprocal') else terms}"
        line += '   [the note]' if 'source' in path and 'interpretation' not in path else \
            '   [the note, in part]' if 'source' in path else ''
        if 'compare' in path:
            compare = path['compare']
            printed = next(p for p in entry['parameters']
                           if p['id'] == compare['parameter'])['values'][grade][compare['bound']]
            line += f"   (printed: {printed:g})"
        print(line)


if __name__ == '__main__':
    main()
