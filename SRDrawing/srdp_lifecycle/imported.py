"""Parts of an imported STEP assembly (ADR-174). Fusion brings each one in as two or more nested components with one
name: an outer one that holds only the next ("FH-201_Flange (1)"), and the inner one that has the body ("FH-201_Flange",
or "COMPOUND"). That is one part, so it takes one number, one name and one BOM row. Plain Python.
"""
import re

from . import part_numbers

COPY_RE = re.compile(r'\s*\(\d+\)$')        # Fusion's " (1)" on a second component with the same name
# What CAD kernels write as the name or number of a shape nobody named.
SHAPE_RE = re.compile(r'^(?:solid|compound|compsolid|shell)(?:\s*\(\d+\))?$', re.I)


def shape_word(text):
    return bool(SHAPE_RE.match((text or '').strip()))


def _same(outer, inner):
    a, b = (COPY_RE.sub('', part_numbers.VERSION_RE.sub('', (n or '').strip())) for n in (outer, inner))
    if a.lower() == b.lower() or shape_word(b):
        return True
    a, b = part_numbers.parse_name(a), part_numbers.parse_name(b)
    return bool(a and b and a['pn'] == b['pn'])


def wrappers(tree):
    """{part id: [the ids of the components round it, nearest first]}. tree: one {'id', 'name', 'bodies', 'children'
    (ids, one per placement), 'is_root', 'is_linked'} per component. A sub-assembly with one part in it is not a
    wrapper: its name says something else."""
    by_id = {t['id']: t for t in tree}
    parents = {}
    for t in tree:
        for child in t['children']:
            parents.setdefault(child, []).append(t)
    out = {}
    for t in tree:
        if t['children'] or not t['bodies']:
            continue
        found, inner = [], t
        while True:
            above = parents.get(inner['id']) or []
            if len(above) != 1:
                break
            outer = above[0]
            if outer['is_root'] or outer['bodies'] or len(outer['children']) != 1 \
                    or outer['is_linked'] != t['is_linked'] or not _same(outer['name'], inner['name']):
                break
            found.append(outer['id'])
            inner = by_id[outer['id']]
        if found:
            out[t['id']] = found
    return out


def units(records, chains):
    """{id of a bought part made of several components: [the ids in it]}: a maker's motor or gearbox, linked in as a file of
    its own, whose STEP came in as many pieces. It is one part: the maker's number is on the whole (ADR-291). chains: the
    component ids from the top of the design down to each placement. A file with another linked file in it, or with a
    number typed on anything inside, is an assembly of parts, and each of those stays a part."""
    by_id = {r['id']: r for r in records}
    below = {}
    for chain in chains:
        for i, cid in enumerate(chain[:-1]):
            below.setdefault(cid, {}).update(dict.fromkeys(chain[i + 1:]))

    def piece(cid):
        rec = by_id.get(cid)            # None: a component that only holds one part (wrappers)
        return rec is None or not (rec.get('is_linked') or rec.get('fastener_pn')
                                   or not part_numbers.filled_in(rec.get('part_number'), rec.get('fusion_name') or rec['name']))

    def whole(cid):
        rec = by_id.get(cid)
        if not rec or rec.get('is_root') or not rec.get('is_linked') or not all(piece(c) for c in below[cid]):
            return False
        c = part_numbers.classify(part_numbers.with_name_fields([rec])[0])
        return c['source'] == 'bought' and not c['blank']
    return {cid: list(inside) for cid, inside in below.items() if whole(cid)}


def best_name(names):
    """The name a part is known by: the innermost one that is not just a shape word."""
    named = [n for n in names if (n or '').strip() and not shape_word(n)]
    return COPY_RE.sub('', named[0]) if named else (names[0] or '')
