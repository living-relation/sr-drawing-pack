"""Press-in parts (clinch nuts, studs and standoffs) on a sheet metal drawing (ADR-266, handbuilt-cad DRAWING-RULES 86b).

The engineer picks the part for a hole size on the Sheet tab. Its holes then read `4X \u2300.213 +.003/-.000 THRU, H1` on
every sheet, and the flat pattern sheet gets the CLINCH HARDWARE table. Every number is the maker's own for that part
number, from `pressin.json`, which tools/srfastener/build_catalog.py writes from SR Fastener's catalog with the data
sheet page it was read from. The drawing keeps the numbers it was made with.

Plain Python: no Fusion, no OCP.
"""
import json
import os

from .units import from_mm, places_text, units_of

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pressin.json')
SLOP = .0005 * 25.4         # rounding allowed on a size or distance held to the maker's limit
SIDES = ('NEAR', 'FAR')
OTHER = {'NEAR': 'FAR', 'FAR': 'NEAR'}
SS304_HRB = 92.0            # annealed 304 may be this hard (ASTM A240): most clinch parts are made for softer sheet
DIA = '\u2300'
_ROWS = []


def table():
    """[{'pn', 'desc', 'hole', 'plus', 'minus', 'min_t', 'max_t', 'min_edge', 'max_hrb', 'source'}], mm."""
    if not _ROWS:
        with open(DATA, encoding='utf-8') as f:
            d = json.load(f)
        _ROWS.extend(dict(zip(d['columns'], row), source=d['sources'][row[-1]]) for row in d['rows'])
    return _ROWS


def takes(row, d):
    """True when a hole of this diameter (mm) is inside the maker's hole size and tolerance."""
    return row['hole'] - row['minus'] - SLOP <= d <= row['hole'] + row['plus'] + SLOP


def _fits(row, t):
    return row['min_t'] - SLOP <= t and (row['max_t'] is None or t <= row['max_t'] + SLOP)


def rows(picked, blank):
    """The picked parts in order with their tag and the holes they go in: every round hole of that size."""
    return [dict(p, tag='H%d' % i, pts=[h['c'] for h in (blank or {}).get('holes') or [] if takes(p, h['d'])])
            for i, p in enumerate(picked or [], 1)]


def choices(st):
    """[{'d', 'size', 'count', 'pn', 'side', 'options': [[pn, words]]}]: each hole size of the blank that a press-in part this
    sheet can hold is made for, then the picked parts whose hole is gone (d None)."""
    from .features import num
    out, sizes = [], {}
    for h in (st['blank'] or {}).get('holes') or []:
        sizes.setdefault(round(h['d'], 2), []).append(h)
    for d, holes in sorted(sizes.items()):
        mine = next((r for r in st['hardware'] if takes(r, holes[0]['d'])), None)
        fit = [r for r in table() if takes(r, holes[0]['d']) and _fits(r, st['t_mm'])]
        if mine and mine['pn'] not in [r['pn'] for r in fit]:
            fit.insert(0, mine)
        if fit:
            out.append({'d': d, 'size': DIA + num(d, st['units']), 'count': len(holes), 'pn': mine and mine['pn'], 'side': mine and mine['side'],
                        'options': [[r['pn'], r['desc']] for r in fit]})
    return out + [{'d': None, 'size': None, 'count': 0, 'pn': r['pn'], 'side': r['side'], 'options': [[r['pn'], r['desc']]]}
                  for r in st['hardware'] if not r['pts']]


def pick(st, picked, args):
    """The picked parts after the engineer's change: pn and side ('near' or 'far') for the holes of d mm; pn empty takes
    the part off (was: its number, for one whose hole is gone)."""
    pn, d, was = args.get('pn'), args.get('d'), args.get('was')
    left = [p for p in picked or [] if not (p['pn'] == was or d is not None and takes(p, float(d)))]
    if not pn:
        return left
    side = str(args.get('side') or '').upper() or None       # None: still to be said, never guessed (ADR-272)
    if side is not None and side not in SIDES:
        raise ValueError('side is near or far: the face the part is pressed into, as the flat pattern shows it')
    row = next((r for r in table() if r['pn'] == pn), None) or next((p for p in picked or [] if p['pn'] == pn), None)
    if row is None:
        raise ValueError('%r is not a press-in part on file' % pn)
    if d is None or not takes(row, float(d)) or not any(takes(row, h['d']) for h in (st['blank'] or {}).get('holes') or []):
        raise ValueError('%s does not fit that hole' % pn)
    at = next((i for i, p in enumerate(picked or []) if takes(p, float(d))), len(left))
    left.insert(at, dict(row, side=side))
    return left


def problems(st, edge_dist):
    """Where the model breaks the maker's own limits. Never accepted by name: the limit is not ours (rule 99)."""
    out, units = [], st['units']
    for r in st['hardware']:
        if not r['pts']:
            out.append(dict(what='no %s hole for %s' % (hole_size(r, units), r['pn']), where=None, maker=True))
        if st['t_mm'] < r['min_t'] - SLOP:
            out.append(dict(what='sheet is too thin for %s' % r['pn'], where=None, value=st['t_mm'], min=r['min_t'], maker=True))
        if r['max_t'] is not None and st['t_mm'] > r['max_t'] + SLOP:
            out.append(dict(what='sheet is too thick for %s, made for %s at most' % (r['pn'], _size(r['max_t'], units)),
                            where=None, maker=True))
        for c in r['pts']:
            e = edge_dist(st['blank']['poly'], c)
            if e < r['min_edge'] - SLOP:
                out.append(dict(what='hole center for %s too close to the edge' % r['pn'], where=c, value=e,
                                min=r['min_edge'], maker=True))
    return out


def too_hard(st):
    """The part numbers whose maker's hardness limit is under what stainless sheet may be: the drawing cannot measure it."""
    return [r for r in st['hardware'] if st['material'] == 'ss304' and r['max_hrb'] < SS304_HRB]


def _size(mm, units):
    """A size as the maker prints it: up to 4 places in inches (.1875, .213), up to 2 in mm."""
    if units_of(units) == 'in':
        s = places_text(from_mm(mm, 'in'), 4).lstrip('0')
        return s[:-1] if s.endswith('0') else s
    from .features import num
    return num(mm, 'mm')


def hole_size(r, units):
    """'\u2300.213 +.003/-.000': the maker's hole and its tolerance, tighter than the block's."""
    a, b = (('%.3f' % from_mm(v, 'in')).lstrip('0') if units_of(units) == 'in' else '%.2f' % v for v in (r['plus'], r['minus']))
    return '%s%s +%s/-%s' % (DIA, _size(r['hole'], units), a, b)


def callout(props, rec):
    """The callout of a plain through hole (a hole record) that a press-in part goes in, or None. Every sheet gives the
    hole one size."""
    from .sheetmetal import state
    plain = rec.get('through') and not any(rec.get(k) for k in ('thread', 'steps', 'cbore', 'fcbore', 'csk'))
    st = state(props) if plain else None
    r = next((r for r in st['hardware'] if r['pts'] and takes(r, float(rec['dia']))), None) if st else None
    return '%s THRU, %s' % (hole_size(r, props.get('units')), r['tag']) if r else None


def table_rows(st):
    """TAG, QTY, PART NUMBER, DESCRIPTION (type and thread; the part number gives the metal), HOLE, SIDE.
    SIDE is read from the side the sheet shows: '-' while nobody knows that one (rule 86b)."""
    from .sheetmetal import side_unknown
    return [[r['tag'], len(r['pts']), r['pn'], ', '.join(r['desc'].split(', ')[:2]).upper(), hole_size(r, st['units']), '-' if side_unknown(st) else r['side'] or '?'] for r in st['hardware']]
