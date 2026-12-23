"""Made parts with no material chosen in Fusion (ADR-201): which ones, and the short list to pick from.

Fusion gives every new body its default material, so a part always shows one; it counts only when an engineer chose it
(another material than the default, or the default picked in SR Drawing's window). The choice goes into the Fusion
model, so the title block, the BOM and the vault all read it from there (ADR-134). A material changed on sparkCAD's
Data Card is set the same way, on one approval (ADR-224). Plain Python.
"""
from . import part_numbers

# Fusion's own library names of what shops use most, offered first. Names a PC does not have are left out.
COMMON = (
    'Aluminum 6061', 'Aluminum 5052 H32', 'Aluminum 7075', 'Stainless Steel AISI 304', 'Stainless Steel 316L',
    'Steel, Mild', 'Steel AISI 1018 106 HR', 'Steel, Alloy', 'HP 3D HR CB PA 12 (with HP Jet Fusion 580 Color 3D Printer)',
    'Nylon 12 (with Formlabs Fuse 1 3D Printer)', 'Nylon 6', 'Nylon 6/6', 'ABS Plastic', 'PC/ABS Plastic', 'PET Plastic',
    'Polycarbonate, Clear', 'Polyethylene, High Density', 'Acetal Resin, Black', 'Acetal Resin, White', 'Acrylic, Clear',
    'PEEK', 'Polytetrafluoroethylene', 'Rubber, Silicone', 'Rubber, Nitrile', 'Brass', 'Bronze', 'Copper', 'FR4')
NEEDED_BY = ('PRT',)


def missing(records):
    """The made parts that have no chosen material, in tree order."""
    found = []
    for rec in records:
        c = part_numbers.classify(rec)
        if c['source'] == 'made' and c['kind'] in NEEDED_BY and (
                not (rec.get('material') or '').strip() or rec.get('material_soft')):
            found.append(rec)
    return found


def ask_rows(records, renames):
    """The approval window's rows: the names to change (naming.proposals) plus every part whose material can be set
    here, in tree order. stops: Save to vault waits for it; the rest are changes from sparkCAD's Data Card the engineer may
    leave out (ADR-260). A linked part is left out: its material is set in its own design."""
    here = {r.get('id'): r for r in missing(records) if not r.get('is_linked')}
    by_id = {r['id']: r for r in renames}
    rows = []
    for rec in records:
        row = by_id.get(rec.get('id'))
        told = '' if rec.get('is_linked') else rec.get('vault_material') or ''     # sparkCAD's, set on approval (ADR-224)
        extra = {'vault_material': told, 'material_now': '' if rec.get('material_soft') else rec.get('material') or ''} \
            if told else {}
        needs = rec.get('id') in here and not told      # sparkCAD names it: nothing to pick
        if row:
            rows.append(dict(row, rename=True, needs_material=needs, stops=row['stops'] or rec.get('id') in here, **extra))
        elif needs or told:
            number = (rec.get('part_number') or '').strip()
            blank = part_numbers.is_blank(number, rec.get('fusion_name') or rec.get('name'))    # never Fusion's time stamp
            rows.append(dict({'id': rec.get('id'), 'old': part_numbers.VERSION_RE.sub('', (rec.get('name') or '').strip()),
                              'number': '' if blank else number, 'description': rec.get('description') or '',
                              'is_root': bool(rec.get('is_root')), 'rename': False, 'needs_material': needs,
                              'stops': rec.get('id') in here}, **extra))
    return rows


def choices(used, favorites, library):
    """The names to pick from: the design's own first, then the engineer's favorites, then the common ones."""
    have = set(library)
    return list(dict.fromkeys([n for n in list(used) + list(favorites) if n] + [n for n in COMMON if n in have]))
