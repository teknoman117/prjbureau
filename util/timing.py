"""The timing table: timing.json, transcribed from the manufacturer's datasheets (docs/timing.rst).

    python3 -m util.timing                  the parts and their speed grades
    python3 -m util.timing PART GRADE       the numbers of a part at a speed grade (e.g.
                                            ATF1508AS -10), and what the timing model's paths
                                            come to beside the numbers printed for them
"""

import sys
import json
import argparse

from . import database


def load():
    with open(database.path('timing.json')) as f:
        return json.load(f)


def document(timing, part):
    """The datasheet's entry that has `part` (e.g. 'ATF1508ASL')."""
    for entry in timing['documents']:
        if part in entry['parts']:
            return entry
    raise KeyError(f"no datasheet in timing.json has {part}")


def number(entry, ident, grade):
    """The number of a parameter at a speed grade: its maximum, or its minimum where the
    datasheet gives only that (a setup or hold time, a pulse width, a frequency)."""
    for parameter in entry['parameters']:
        if parameter['id'] == ident:
            value = parameter['values'][grade]
            return value['max'] if 'max' in value else value['min']
    raise KeyError(f"{'/'.join(entry['parts'])} has no {ident}")


def evaluate(entry, path, grade):
    """What a path of the timing model (timing['model']['paths']) comes to at a speed grade:
    ns, or MHz for a path that is a reciprocal."""
    total = sum(number(entry, ident, grade) for ident in path['add'])
    total -= sum(number(entry, ident, grade) for ident in path.get('subtract', ()))
    if 'floor' in path:
        total = max(path['floor'], total)
    if path.get('reciprocal'):
        total = 1000 / total
    return round(total, 3)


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
                out.append({'parts': entry['parts'], 'grade': grade, 'path': path['id'],
                            'computed': computed, 'printed': printed,
                            'difference': round(printed - computed, 3)})
    return out


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('part', nargs='?')
    parser.add_argument('grade', nargs='?')
    args = parser.parse_args()
    timing = load()
    if args.part is None:
        for entry in timing['documents']:
            source = entry['source']
            print(f"{', '.join(entry['parts'])}: {' '.join(entry['grades'])}   "
                  f"({source['publisher']}, \"{source['title']}\", {source['revision']})")
        return
    try:
        entry = document(timing, args.part)
    except KeyError as problem:
        raise SystemExit(problem.args[0])
    grade = args.grade if args.grade is None or args.grade.startswith('-') else '-' + args.grade
    if grade not in entry['grades']:
        raise SystemExit(f"speed grades of {args.part}: {' '.join(entry['grades'])}")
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
            computed = evaluate(entry, path, grade)
        except KeyError:
            continue
        terms = ' + '.join(path['add']) + ''.join(f" - {ident}" for ident in path.get('subtract', ()))
        line = f"{path['id']:16s} {computed:8g}  = {'1000 / (' + terms + ')' if path.get('reciprocal') else terms}"
        if 'compare' in path:
            compare = path['compare']
            printed = next(p for p in entry['parameters']
                           if p['id'] == compare['parameter'])['values'][grade][compare['bound']]
            line += f"   (printed: {printed:g})"
        print(line)


if __name__ == '__main__':
    main()
