"""Drawing checks (automatic, inside SR Drawing): what the title block and parts list are missing.

Made items need a vault number, a description and, for parts, a material (Fusion's default material does not
count, the same rule as sr-bom). Bought and customer parts need their maker or customer number and a description;
they get no vault item (ADR-064).
"""
from .part_numbers import classify, is_vault_number

NEEDS_MATERIAL = ('PRT',)


def check(records):
    """[{'component', 'id', 'problem'}] in tree order. Empty when nothing is missing."""
    out = []

    def add(rec, problem):
        out.append({'component': rec.get('name') or '', 'id': rec.get('id'), 'problem': problem})

    for rec in records:
        c = classify(rec)
        number = (rec.get('part_number') or '').strip()
        if c['source'] == 'made':
            if c['blank']:
                add(rec, 'no part number')
            elif not is_vault_number(number):
                add(rec, 'part number is not a vault number')
        elif c['blank']:
            add(rec, 'no maker number' if c['source'] == 'bought' else 'no customer number')
        if not (rec.get('description') or '').strip():
            add(rec, 'no description')
        if c['source'] == 'made' and c['kind'] in NEEDS_MATERIAL:
            if not (rec.get('material') or '').strip() or rec.get('material_soft'):
                add(rec, 'no material')
    return out


def summary(problems, limit=40):
    """Short text for the dialog: one line per problem."""
    if not problems:
        return 'Nothing missing.'
    lines = ['%s: %s' % (p['component'], p['problem']) for p in problems[:limit]]
    if len(problems) > limit:
        lines.append('... and %d more' % (len(problems) - limit))
    return '\n'.join(lines)
