"""Parts of an imported STEP assembly (ADR-174). Fusion brings each one in as two or more nested components with one
name: an outer one that holds only the next ("FH-201_Flange (1)"), and the inner one that has the body ("FH-201_Flange",
or "COMPOUND"). That is one part, so it takes one number, one name and one BOM row. Plain Python.
"""
import re

from . import part_numbers

# Off until its trial in work Fusion has passed (ADR-214): the split then puts ONE linked file where an imported part and
# the components round it are. Off, the file goes into the innermost of them, as released in v0.2.1.
ONE_FILE = False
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


def best_name(names):
    """The name a part is known by: the innermost one that is not just a shape word."""
    named = [n for n in names if (n or '').strip() and not shape_word(n)]
    return COPY_RE.sub('', named[0]) if named else (names[0] or '')
