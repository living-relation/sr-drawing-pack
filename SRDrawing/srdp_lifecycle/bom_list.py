"""The parts list read from the model (ADR-317): the one place that decides what is a row, how many, and under which number.
SR BOM makes its table and files from it. Plain Python, no adsk.

A placement is {'id', 'children': [placements]}, as the model is built; a record is what lifecycle_fusion.component_records
says about each part.
"""
from . import flow, hardware, part_numbers, preflight

NO_NUMBER, NO_DESCRIPTION = 'NO PART NUMBER', 'NO DESCRIPTION'
FIELDS = ('part_number', 'description', 'mfr_pn', 'material')


def cells(rec):
    """A part's BOM cells. The number and material follow the drawing's rule (part_numbers.bom_cells). The description is only
    what the Description property says, or a screw's own type-and-size name (ADR-201): blank stays blank, so it is seen."""
    named = part_numbers.with_name_fields([rec])[0]
    got = part_numbers.bom_cells(named)
    typed = (rec.get('description') or '').strip()
    if part_numbers.WRITER_TEXT_RE.match(typed):
        typed = ''
    if not typed and not rec.get('fastener_pn') and hardware.read_name(rec.get('name')):
        typed = got['desc']
    return {'part_number': got['pn'], 'description': typed, 'mfr_pn': got['mfr'], 'material': got['mat']}


def one_row(rec):
    """True for a component that holds others and is still one row of a drawing's parts list (Daniel 2026-12-24, ADR-317): a
    sub-assembly that is its own file, whose parts are on its own drawing, and a bought part of many pieces (ADR-291)."""
    return bool(rec.get('holds') or rec.get('is_linked') and rec.get('has_children') and not rec.get('is_root'))


def material_with(rec, material, inside):
    """The material cell of a component that holds others: its own when it has a solid of its own, else that of the one part
    in it, else none. inside: {part id: its material}."""
    if rec.get('solids') or rec.get('holds'):
        return material
    return next(iter(inside.values())) if len(inside) == 1 else ''


def tidy(placements, records):
    """The placements as a parts list counts them, each with its cells: the outer shells of an imported part are gone
    (ADR-174), a bought part of many pieces is one part (ADR-291), and a component with nothing in it and no number is
    left out. A part the records do not know raises: a list must never lose one."""
    by_id = {r['id']: r for r in records}
    stands_for = {outer: r['id'] for r in records for outer in r.get('around') or []}
    known = {}

    def materials(nodes):
        found = {}
        for n in nodes:
            if n['own'] or not n['children']:
                found[n['id']] = n['material']
            found.update(materials(n['children']))
        return found

    def one(node):
        cid = stands_for.get(node['id'], node['id'])
        rec = by_id.get(cid)
        if rec is None:
            raise ValueError('a placed part is missing from what was read of the design')
        if cid not in known:
            known[cid] = dict(cells(rec), id=cid, name=rec.get('name') or '', pieces=rec.get('pieces') or 1,
                              own=bool(rec.get('solids')))
        got = known[cid]
        whole = cid != node['id'] or rec.get('holds')
        children = [] if whole else [c for c in map(one, node['children']) if c]
        if rec.get('empty') and not children and not (got['part_number'] or got['mfr_pn']):
            return None
        if children:
            got = dict(got, material=material_with(rec, got['material'], materials(children)))
        return dict(got, children=children)
    return [n for n in map(one, placements) if n]


def _key(node, joined):
    """What makes two placements one row: the number (ADR-292), and for a part without one, the part itself."""
    if joined and node['part_number']:
        return 'pn', node['part_number']
    if joined and node['mfr_pn']:
        return 'mfr', node['mfr_pn']
    return 'id', node['id']


def _row(node, item, level, **more):
    row = {k: node[k] for k in ('id', 'name') + FIELDS}
    row.update(ids=[], qty=0, item=item, level=level, top=level == 0, has_children=bool(node['children']), **more)
    row['_orig'] = {k: row[k] for k in FIELDS}
    return row


def _add(row, node):
    row['qty'] += node['pieces']
    if node['id'] not in row['ids']:
        row['ids'].append(node['id'])


def build_rows(tree, style='top'):
    """The rows of a tidied tree. top: what sits right in the design, a sub-assembly as one row. indented: every level, items
    1, 1.1, 1.1.1, each quantity for one of its parent. parts: the parts alone, counted through the whole design; a
    solid that sits in a sub-assembly beside its parts is a part too."""
    if style == 'parts':
        rows = {}

        def walk(nodes):
            for n in nodes:
                if n['own'] or not n['children']:
                    if _key(n, True) not in rows:
                        rows[_key(n, True)] = _row(n, '', 0)
                    _add(rows[_key(n, True)], n)
                walk(n['children'])
        walk(tree)
        return [dict(row, item=str(i)) for i, row in enumerate(rows.values(), 1)]
    out = []

    def level_of(nodes, prefix, level):
        rows, first = {}, {}
        for n in nodes:
            # A layered list shows what is inside a sub-assembly, so two different ones never become one row there.
            key = _key(n, style == 'top' or not n['children'])
            if key not in rows:
                rows[key], first[key] = _row(n, prefix + str(len(rows) + 1), level), n
            _add(rows[key], n)
        for key, row in rows.items():
            out.append(row)
            if style == 'indented':
                level_of(first[key]['children'], row['item'] + '.', level + 1)
    level_of(tree, '', 0)
    return out


def missing(rows):
    """[(row, what)]: what a row lacks: a number (ours or the maker's), a description, a material."""
    out = []
    for row in rows:
        if not (row.get('part_number') or row.get('mfr_pn')):
            out.append((row, 'part number'))
        out += [(row, word) for key, word in (('description', 'description'), ('material', 'material')) if not row.get(key)
                and not (key == 'material' and row.get('has_children'))]
    return out


def shown(rows):
    """The rows as the files show them: a missing number or description says so, never a silent blank."""
    return [dict(r, part_number=r['part_number'] or ('' if r['mfr_pn'] else NO_NUMBER),
                 description=r['description'] or NO_DESCRIPTION) for r in rows]


def checks(records, twins=()):
    """What an engineer should put right, one line each. twins: [(part ids, how far off in cm)] with the
    same solid and material."""
    by_id = {r['id']: r for r in records}
    out = ['Part number %s is %s' % (number, text) for number, text, _level in preflight.clashes(part_numbers.with_name_fields(records))]
    out += ['%s has a solid of its own and also holds other parts (%s)' % (r['name'], flow.named(r['holds_parts']))
            for r in flow.mixed(records)]
    for ids, off in twins:
        said = []
        for rec in (by_id[i] for i in ids):
            got = cells(rec)
            said.append('%s (%s)' % (got['part_number'] or got['mfr_pn'] or 'no part number', got['description'] or rec['name']))
        same = 'same solid up to %.2f mm' % (off * 10) if off else 'same solid'
        out.append('These look like the same part, %s and same material: %s. Give them one file and one number' % (same, ' | '.join(said)))
    return out


def may_be_twins(records):
    """The parts worth comparing: made of solids, not hardware, not a bought part. Two with one number are one row already."""
    return [r for r in records if r.get('solids') and not r.get('is_root') and not r.get('has_children') and not r.get('holds')
            and not part_numbers.is_shop_hardware(r)]
