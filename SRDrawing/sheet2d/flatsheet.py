"""The FLAT PATTERN sheet of a sheet metal part (ADR-158; handbuilt-cad DRAWING-RULES 80-86, 52 and 99).

One view of the blank as the model's flat pattern gives it, plus `flat_item` elements that are worked out from the
model and the engineer's answers at every render (nothing here is stored text):

    marks    title, ordinates from the blank's bottom-left 0,0 (a slanted bend line by both ends), bend tags, callouts, numbered problem boxes
    tables   bend table, hole table (more than MAX_CALLED_OUT holes; they then leave the ordinates), rolling
             direction arrow, and a draft's numbered problems (rule 99), stacked down the right side
    notes    flat pattern notes

The view's lines are made from the facts in the drawing, so the sheet draws the same with no model beside it.
Plain Python.
"""
import hashlib
import json
import math

from . import gauges as G
from . import sheetmetal as SM
from .canvas import DIM_GAP
from .features import DIA, num
from .font import text_width_mm
from . import bendplaces, cutouts, ordlines, ownsize
from .annotate import with_own_text
from .units import at_hole, bent, degrees_text, tight, worked

SHEET = 'flat'
VIEW = 'v_flat'
REGION = (40.0, 95.0, 240.0, 216.0)     # the blank at its largest: room for ordinates round it and tables beside it
TABLE_X, TABLE_TOP = 303.0, 262.0
NOTES_XY, NOTES_W = (14.0, 60.0), 128.0
TEXT = 2.3
ORD_H, ORD_STEP, ORD_OFF = 2.3, 3.5, 12.0
MAX_CALLED_OUT = 12
OVERRUN = 4.0           # sheet mm a bend line runs past the blank
ROW_H = 4.6
BEND_COLS = (12, 19, 13, 17, 9, 22, 23)
HOLE_COLS = (13, 21, 21)
ITEMS = ('marks', 'tables', 'notes')


# ---------------------------------------------------------------- lines of the view
def _lines(st):
    out = []
    for edges in [st['blank']['outer']] + st['blank']['cutouts']:
        for e in edges:
            if e['kind'] == 'line':
                out.append({'kind': 'poly', 'pts': [e['a'], e['b']], 'style': 'vis'})
            elif e['kind'] == 'circle':
                out.append({'kind': 'circle', 'c': e['c'], 'r': e['r'], 'style': 'vis'})
            elif e['kind'] == 'arc':
                out.append({'kind': 'arc', 'c': e['c'], 'r': e['r'], 'a0': e['a0'], 'a1': e['a1'], 'style': 'vis'})
                if st.get('cuts') and edges is not st['blank']['outer'] and not SM._circle_of(edges):
                    out[-1]['mark'] = False         # an opening is marked where it is placed (`_marks_of`)
            else:
                out.append({'kind': 'poly', 'pts': e['pts'], 'style': 'vis'})
    for b in st['bends']:       # snapped to like any line; drawn with their overrun by _marks
        out.append({'kind': 'poly', 'pts': [b['p0'], b['p1']], 'style': 'bend'})
    return out


def _marks_of(st):
    """[(centre, radius)] of the centre marks of slots and cut-outs: the middle of a slot, the arcs of another shape."""
    out = []
    for q in st['blank']['cuts'] if st.get('cuts') else []:
        out += [(q['c'], min(q['w'], q['h']) / 2)] if q['c'] else [(c, r) for c, r in q['centers']]
    return out


def ensure_geometry(doc):
    """Register the flat view's lines, made from the facts in the drawing."""
    from .viewsheet import register_view_geometry, view_geometry
    if SM.data_of(doc.properties) is None:
        return
    els = [el for sheet in doc.sheets for el in sheet.get('elements') or []
           if el.get('type') == 'view' and el.get('kind') == 'flat']
    if not els:
        return
    st = SM.state(doc.properties)
    if st['blank'] is None:
        return
    key = 'flat:' + hashlib.sha1(json.dumps([st['flat'], 1] if st['cuts'] else st['flat'], sort_keys=True).encode('utf-8')).hexdigest()[:16]
    if view_geometry(key) is None:
        register_view_geometry(key, {'lines': _lines(st), 'name': 'flat', 'marks': _marks_of(st),
                                     'extent': (0.0, st['blank']['w'], 0.0, st['blank']['h'])})
    for el in els:
        el['geom'] = key


# ---------------------------------------------------------------- build
def build(doc):
    """Add, refresh or remove the flat pattern sheet. The view keeps its place and scale while the blank keeps its
    size. Returns True when the drawing has the sheet."""
    from .annotate import scale_value
    from .viewsheet import STD_SCALES
    st = SM.state(doc.properties)
    old = next((s for s in doc.sheets if s.get('id') == SHEET), None)
    if st is None or st['blank'] is None:
        if old is not None and len(doc.sheets) > 1:
            doc.sheets.remove(old)
        return False
    doc.properties[SM.KEY].update(bend_ends=True, bend_names=True, cut_words=True, bend_places=True)
    st = SM.state(doc.properties)
    w, h = st['blank']['w'], st['blank']['h']
    if old is None:
        old = {'id': SHEET, 'name': 'Flat pattern', 'size': doc.sheets[0].get('size') or 'B', 'elements': []}
        doc.sheets.append(old)
    view = next((e for e in old['elements'] if e.get('id') == VIEW), None)
    s = scale_value(old.get('scale'))
    x0, y0, x1, y1 = REGION
    top = lambda s: min(y1, TITLE_TOP - _title_room(st, s))       # the title goes over the numbers above the blank and stays inside the frame
    if view is None or not s or abs(view['w'] - w * s) > 0.01 or abs(view['h'] - h * s) > 0.01 or view['y'] + view['h'] > max(top(s), view['h'] + y0) + 0.01:
        s, label = next(((v, t) for v, t in STD_SCALES if w * v <= x1 - x0 and h * v <= top(v) - y0), STD_SCALES[-1])
        old['scale'] = label
        if view is None:
            view = {'id': VIEW, 'type': 'view', 'kind': 'flat', 'label': 'FLAT PATTERN'}
            old['elements'].insert(0, view)
        view.update(x=round((x0 + x1 - w * s) / 2, 4), y=round((y0 + top(s) - h * s) / 2, 4), w=round(w * s, 4),
                    h=round(h * s, 4))
    have = {e.get('part') for e in old['elements'] if e.get('type') == 'flat_item'}
    for part in ITEMS:
        if part not in have:
            old['elements'].append({'id': 'flat_' + part, 'type': 'flat_item', 'part': part, 'view': VIEW})
    ensure_geometry(doc)
    return True


TITLE_TOP = 270.0       # nothing of this sheet's own prints above it


def _title_room(st, s):
    """How far the title's top is above the blank at scale s: over the numbers above it."""
    above = [text_width_mm(('%s %s' % (num(r['v'], r['units']), r['name'])).strip(), ORD_H) for r in ordinate_rows(st, s)[0] if r['far']]
    return (ORD_OFF + max(above) + 2.0 if above else 6.0) + 3.0 + 5.0 + 3.8


# ---------------------------------------------------------------- ordinates
def spread(positions, step):
    """Text positions as near as possible to `positions` (ascending) and at least `step` apart: runs that crowd are
    centred on what they name."""
    groups = []
    for i, p in enumerate(positions):
        groups.append([p, 1])       # [mean of (position - offset in run), count]
        while len(groups) > 1 and groups[-2][0] + groups[-2][1] * step > groups[-1][0]:
            m, n = groups.pop()
            gm, gn = groups[-1]
            groups[-1] = [(gm * gn + (m - gn * step) * n) / (gn + n), gn + n]
    return [m + k * step for m, n in groups for k in range(n)]


def _distinct(values, tol=0.05):
    out = []
    for v in sorted(values):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def _spots(st, with_holes=True):
    """([(place across, how far up its feature is there, on a centre mark, its opening)], [the same up]) of every cut feature: straight edges
    along the axes (so a corner radius adds none), ends of slanted edges, the centres of holes and slots, the sides, corners and arc centres
    of other cut-outs (`cutouts`), and how far the blank reaches."""
    blank, out = st['blank'], ([], [])
    cuts = blank['cuts'] if st.get('cuts') else []

    def point(p, centre=False, opening=None):
        for k in (0, 1):
            out[k].append((p[k], p[1 - k], centre, opening))
    for k, last in ((0, blank['w']), (1, blank['h'])):
        for v in (0.0, last):
            reach = min(abs(p[k] - v) for p in blank['poly'])
            out[k].extend((v, p[1 - k], False, None) for p in blank['poly'] if abs(p[k] - v) < reach + .02)
    for e in [e for lp in [blank['outer']] + ([] if cuts else blank['openings']) for e in lp]:
        if e['kind'] == 'line':
            a, b = e['a'], e['b']
            k = next((k for k in (0, 1) if abs(a[k] - b[k]) < 1e-3), None)
            if k is None:
                point(a)
                point(b)
            else:
                out[k].extend((a[k], p[1 - k], False, None) for p in (a, b))
        elif e['kind'] == 'circle':
            point(e['c'], True)
    if with_holes:
        for i, h in enumerate(blank['holes']):
            point(h['c'], True, ('hole', i))
        for c in [] if cuts else [c for s in blank['slots'] for c in s['ends']]:
            point(c, True)
    for i, q in enumerate(cuts):
        if with_holes or q['c'] is None:            # a hole table places the rest
            for k in (0, 1):
                out[k].extend(p + (('cut', i),) for p in q['anchors'][k])
    return out


def ordinate_values(st, with_holes=True):
    """(xs, ys): the distances from 0,0 that locate every cut feature."""
    return tuple(_distinct(p[0] for p in rows) for rows in _spots(st, with_holes))


def _covered(poly, k, c, lo, hi):
    """How much of the straight line at place c, from lo to hi on the other axis, is inside a shape."""
    most = 0.0
    for v in (c - 1e-4, c + 1e-4):
        at = sorted(p[1 - k] + (v - p[k]) * (q[1 - k] - p[1 - k]) / (q[k] - p[k]) for p, q in zip(poly, poly[1:] + poly[:1]) if (p[k] > v) != (q[k] > v))
        most = max(most, sum(max(0.0, min(b, hi) - max(a, lo)) for a, b in zip(at[::2], at[1::2])))
    return most


def _line_edges(st):
    """The blank's drawn edges, for what lies along them (`ordlines`)."""
    if '_edges' not in st:
        st['_edges'] = ordlines.Edges([ln for ln in _lines(st) if ln['style'] != 'bend'], max(st['blank']['w'], st['blank']['h']))
    return st['_edges']


def ordinate_rows(st, s, with_holes=True):
    """([across], [up]): the ordinates of the blank at scale s, each {'v': the place from 0,0; 'q': where on the other axis its line starts, None:
    at the view's edge; 'centre': on a centre mark; 'far': its number is above (across) or right (up), not below or left; 'name'; 'units': as it prints}. A line
    starts at the feature farthest from its number and runs through the others at that place. A place goes below or left, by the 0,0
    corner, unless its line is clearly shorter or crosses fewer openings on the other side; the 0 line and the overall size never do
    (handbuilt-cad DRAWING-RULES 62a, its `sheetmetal.flat_ordinates`). The bend lines are always above and right."""
    blank, size, out = st['blank'], (st['blank']['w'], st['blank']['h']), []
    whole = st['cuts']                      # an older drawing keeps the look it was issued with until it is changed
    if whole:
        edges = _line_edges(st)
        ring = lambda h: [(h['c'][0] + h['d'] / 2 * math.cos(math.pi * i / 18), h['c'][1] + h['d'] / 2 * math.sin(math.pi * i / 18)) for i in range(36)]
        openings = [(('cut', i), q['poly']) for i, q in enumerate(blank['cuts'])] + [(('hole', i), ring(h)) for i, h in enumerate(blank['holes'])]
    for k, spots in enumerate(_spots(st, with_holes)):
        rows = []                           # [place, number, its spots]
        for p in sorted(spots, key=lambda p: p[0]):
            t = num(p[0], bendplaces.units_at(st, (p[0], p[1]) if k == 0 else (p[1], p[0]), k))
            if rows and (p[0] - rows[-1][0] <= .05 or st['named'] and float(t) == float(rows[-1][1])):     # a number printed twice only makes the shop look for the difference
                rows[-1][2].append(p)
            else:
                rows.append([p[0], t, [p]])

        def cost(v, own, q, far):
            """How much a line at v from q to that side runs over: sheet mm of blank and beside other edges, more for each opening."""
            lo, hi = sorted((q, size[1 - k] + 1 if far else -1.0))
            hit = sum(5 if o in own else 15 for o, poly in openings if max(_covered(poly, k, v + d, lo, hi) for d in (-.3 / s, 0.0, .3 / s)) * s > .5)
            by = sum(max(0.0, min(b, hi) - max(a, lo)) for a, b in edges.beside(k, v, 2.2 / s, 1.0 / s))
            return (_covered(blank['poly'], k, v, lo, hi) + by) * s + hit
        got = []
        for v, _t, at in rows:
            row = {'v': v, 'q': None, 'centre': False, 'far': False, 'name': '', 'units': next(
                (u for u in (bendplaces.units_at(st, (p[0], p[1]) if k == 0 else (p[1], p[0]), k) for p in at) if u is not st['units']), st['units'])}
            if whole:
                at = sorted((q, c, o) for _v, q, c, o in at)
                end = v <= .05 or v >= size[k] - .05
                near, own = at[0], {o for _q, _c, o in at}
                row['far'] = not end and cost(v, own, near[0], True) + 8 < cost(v, own, at[-1][0], False)
                row['q'], row['centre'], _o = near if end or row['far'] else at[-1]
            got.append(row)
        for v, name in _bend_rows(st, k):
            ends = [p[1 - k] for b in st['bends'] for p in (b['p0'], b['p1']) if abs(p[k] - v) <= .06]
            got.append({'v': v, 'q': max(ends) if whole else None, 'centre': False, 'far': True, 'name': name,
                        'units': worked(st['units']) if st['bend_places'] else st['units']})
        out.append(sorted(got, key=lambda r: r['v']))
    return tuple(out)


def _bend_rows(st, k):
    """[(place, name)] of the bend lines across (0) or up (1)."""
    if st['named']:
        return bend_ordinates(st)[k]
    ends = st['bend_ends']      # both ends of a slanted one (rule 81)
    return [(v, '') for v in _distinct(p[k] for b in st['bends'] if (ends if b['skew'] else b['upright'] == (k == 0)) for p in (b['p0'], b['p1']))]


def bend_ordinates(st):
    """([(across, name)], [(up, name)]): the bend lines from 0,0 with their names (rule 81): a square line once by its tag, a slanted
    one by both of its ends, B3 LEFT and B3 RIGHT, the same two names in both directions. Bends at one place share a location."""
    out = ([], [])
    for b in st['bends']:
        ends = [(' LEFT', b['p0']), (' RIGHT', b['p1'])] if b['skew'] else [('', b['p0'])]      # p0 is the left end
        for k in (0, 1):
            if b['skew'] or b['upright'] == (k == 0):
                out[k].extend((p[k], b['id'] + e) for e, p in ends)
    got = []
    for rows in out:
        at = []
        for v, n in sorted(rows, key=lambda r: r[0]):
            if at and abs(v - at[-1][0]) <= .05:
                at[-1][1].append(n)
            else:
                at.append((v, [n]))
        got.append([(v, ', '.join(ns)) for v, ns in at])
    return tuple(got)


def slant_lines(st):
    """What stands under the bend table for bend lines at an angle: a reference angle, because their ends place them (rule 81)."""
    by = {}
    for b in st['bends']:
        if b['skew']:
            a = math.degrees(math.atan2(abs(b['p1'][1] - b['p0'][1]), abs(b['p1'][0] - b['p0'][0])))
            by.setdefault(degrees_text(a) + '\u00b0', []).append(b['id'])
    return ['%s %s (%s) FROM HORIZONTAL; %s END LOCATIONS GOVERN.' % (
        ', '.join(ids), 'LINES RUN' if len(ids) > 1 else 'LINE RUNS', a, 'THEIR' if len(ids) > 1 else 'ITS') for a, ids in by.items()]


def _ordinate_row(sh, side, place, box, rows, st, own):
    """One row of ordinates beside the view box. own: (item, properties) for the engineer's own tolerance on one. Returns the room it takes."""
    x0, y0, x1, y1 = box
    k, far = (0, side == 'above') if side in ('below', 'above') else (1, side == 'right')
    edge, sg, s = box[(1 - k) + 2 * far], 1.0 if far else -1.0, place['s']
    at = edge + sg * ORD_OFF
    turn = lambda a, b: (a, b) if k == 0 else (b, a)
    on = lambda a, b: turn(box[k] + a * s, box[1 - k] + b * s)
    end, longest = (at - sg * 5.0 - box[1 - k]) / s, 0.0
    edges = _line_edges(st) if st['cuts'] else ordlines.Edges((), 1.0)
    el, props = own
    for r, pos in zip(rows, spread([box[k] + r['v'] * s for r in rows], ORD_STEP)):
        v, q = r['v'], (edge - box[1 - k]) / s if r['q'] is None else r['q'] + (OVERRUN / s if r['name'] else 0.0)
        key = side if r['name'] or not far else 'below' if k == 0 else 'left'          # a tolerance stays with its size when the size changes sides
        mine = ownsize.find(el, key, (v,))
        t = ' '.join(x for x in (ownsize.worded(mine, ownsize.sized(mine, 'size', v, r['units'], props)), r['name']) if x)
        wide, half = text_width_mm(t, ORD_H), ORD_STEP / 2
        lo, hi = sorted((at + sg * 0.8, at + sg * (0.8 + wide)))
        if v > 0:
            ownsize.hit(sh, el, key, (v,), t, turn(pos - half, lo) + turn(pos + half, hi))
        longest = max(longest, wide)
        ordlines.draw(sh, on, edges, k, v, q, end, s, r['centre'], [turn(pos, at - sg * 1.5), turn(pos, at)])
        sh.txt(*turn(pos, at + sg * 0.8), t, h=ORD_H, rot=90 - 90 * k, ha='left' if far else 'right')
    return ORD_OFF + longest + 2.0


# ---------------------------------------------------------------- callouts
def _groups(items, key):
    out = {}
    for it in items:
        out.setdefault(key(it), []).append(it)
    return [out[k] for k in sorted(out)]


def hole_key(d, rec=None):
    """The numbers that tell a hole callout of this sheet from the others (`ownsize`): its size, then its thread and its steps, those
    of the far side below 0."""
    rec = rec or {}
    sign = lambda q: -1.0 if q.get('far') else 1.0
    out = [sign(rec['thread']) * rec['thread']['major']] if rec.get('thread') else []
    return (d,) + tuple(out + [v for s in rec.get('steps') or [] for v in (sign(s) * s['dia'], s['value'])])


def _hole_words(st, d, call, own, props, parts):
    """The callout of one hole, its lines parted by a line break: all the hole needs (handbuilt-cad DRAWING-RULES 81). parts: a list that
    gets its numbers, as in `features.hole_note`. call: see `flatface.hole_calls`, None for a hole of which only the size is known."""
    from .features import hole_note
    u = st['units']
    see = bool(call and call['see'])
    if see or call is None:
        parts.append(('size', 'Hole', False))
        text = ownsize.sized(own, 'size', d, u, props, DIA, kind='dia') + ' THRU' + (', SEE %s' % st.get('see', 'SHEET 1') if see else '')
        return '\n'.join(with_own_text(own, [text]))
    lines = hole_note(call['rec'], u, 1, own, props, parts)
    if call['rec'].get('thread'):           # the size to cut first, then the thread
        bore = next((t for t in lines[1:] if t.startswith(DIA)), None)
        if bore is None:
            parts.insert(0, ('drill', 'Bore', False))
            named = call['rec']['thread'].get('designation')
            bore = ownsize.sized(own, 'drill', call['rec']['dia'], u, props, DIA, kind='tapped' if named else 'dia',
                                 where=None if named else at_hole(call['rec'].get('center'))) + ' THRU'
        lines = [bore] + [t for t in lines if t is not bore]
    return '\n'.join(with_own_text(own, lines))


def hole_groups(st, el=None, props=None, keys=None):
    """[(letter, note without the count, [centres])]: every hole callout and slot size, holes first, small to large. el: the item
    with the engineer's own tolerances; keys: a list that gets the (kind, numbers, parts) of each note."""
    from .partdims import SLOT_PARTS, slot_text
    u, out, ids = st['units'], [], [] if keys is None else keys
    said = st['holes']['calls'] if st.get('holes') else [None] * len(st['blank']['holes'])
    rows = {}
    for h, call in zip(st['blank']['holes'], said):
        d, parts = h['d'], []
        key = hole_key(d, call and not call['see'] and call['rec'])
        note = _hole_words(st, d, call, ownsize.find(el, 'hole', key), props, parts)
        rows.setdefault((round(d, 2), note), (key, tuple(parts), []))[2].append(h['c'])
    for (_d, note), (key, parts, cs) in sorted(rows.items(), key=lambda r: r[0]):
        ids.append(('hole', key, parts))
        out.append((note, cs))
    for (key, parts, note), cs in _cut_groups(st, el, props) if st.get('cuts') else []:
        ids.append(('cutout', key, parts))
        out.append((note, cs))
    for g in [] if st.get('cuts') else _groups(st['blank']['slots'], lambda s: (round(s['w'], 2), round(s['l'], 2))):
        w, l = g[0]['w'], g[0]['l']
        ids.append(('slot', (w, l), SLOT_PARTS))
        own = ownsize.find(el, 'slot', (w, l))
        out.append((ownsize.worded(own, slot_text(own, w, l, u, props) + ' THRU'), [s['c'] for s in g]))
    return [(_letter(i), note, sorted(cs, key=lambda c: (c[1], c[0]))) for i, (note, cs) in enumerate(out)]


CUT_PARTS = (('size', 'Width', False), ('length', 'Overall length', False))


def _cut_groups(st, el, props):
    """[((numbers, parts, note), [middles])] of the slots and cut-outs, slots first (handbuilt-cad DRAWING-RULES 81a). Any other shape, a rectangle
    too, is said by its ordinates and radii, one with a side no size can give also by a note."""
    u, rows = st['units'], {}
    for q in sorted(st['blank']['cuts'], key=lambda q: (q['kind'] != 'slot', q['w'] or 0, q['h'] or 0)):
        if q['kind'] == 'shape':
            if q['odd']:
                rows.setdefault(((), (), 'CUTOUT THRU, CURVED SIDE PER 3D MODEL'), []).append(cutouts.inside(q['poly']))
            continue
        key = (q['w'], q['h'], q['lean'] or 0.0)
        own = ownsize.find(el, 'cutout', key)
        lines = ['SLOT %s X %s OVERALL THRU' % (ownsize.sized(own, 'size', q['w'], u, props), ownsize.sized(own, 'length', q['h'], bendplaces.units_between(st, *cutouts.long_ends(q)), props))]
        if q['lean'] is not None:
            lines.append('%s\u00b0 TO HORIZONTAL' % degrees_text(q['lean']))
        rows.setdefault((key, CUT_PARTS, '\n'.join(with_own_text(own, lines))), []).append(q['c'])
    return list(rows.items())


def _letter(i):
    letters = 'ABCDEFGHJKMNPRSTUVWXYZ'
    return letters[i % len(letters)] * (1 + i // len(letters))


def uses_hole_table(st):
    return sum(len(c) for _l, _n, c in hole_groups(st)) > MAX_CALLED_OUT


def _radius_notes(st, el=None, props=None):
    """[(text, model points on the arcs, (kind, numbers, parts))]: corner radii, outside and inside apart (rule 54)."""
    found = {}
    for edges, cutout in [(st['blank']['outer'], False)] + ([] if st.get('cuts') else [(o, True) for o in st['blank']['openings']]):
        for e in edges:
            if e['kind'] != 'arc' or abs(e['a1'] - e['a0']) > math.radians(200):
                continue
            mid = (e['a0'] + e['a1']) / 2
            p = (e['c'][0] + e['r'] * math.cos(mid), e['c'][1] + e['r'] * math.sin(mid))
            outside = not cutout and SM._inside(st['blank']['poly'], (e['c'][0], e['c'][1])) and SM._inside(
                st['blank']['poly'], (e['c'][0] + 0.9 * (p[0] - e['c'][0]), e['c'][1] + 0.9 * (p[1] - e['c'][1])))
            found.setdefault((not outside, round(e['r'], 2)), []).append((p, e['r']))
    out = []
    for (inside, _key), ps in sorted(found.items()):
        r = ps[0][1]
        key = ('radius', (r, float(inside)), (('size', 'Radius', False),))
        own = ownsize.find(el, *key[:2])
        text = '%s%s %s' % ('%dX ' % len(ps) if len(ps) > 1 else '', ownsize.sized(own, 'size', r, st['units'], props, 'R', kind='rad'), 'INSIDE' if inside else 'OUTSIDE')
        out.append((ownsize.worded(own, text), [p for p, _r in ps], key))
    found = {}
    for r, p in [a for q in st['blank']['cuts'] for a in q['radii']] if st.get('cuts') else []:
        found.setdefault(round(r, 2), []).append((p, r))
    for _key, ps in sorted(found.items()):      # an odd shape's arcs, counted over the sheet (rule 81a)
        r = ps[0][1]
        key = ('cut_radius', (r,), (('size', 'Radius', False),))
        own = ownsize.find(el, *key[:2])
        out.append((ownsize.worded(own, ('%dX ' % len(ps) if len(ps) > 1 else '') + ownsize.sized(own, 'size', r, st['units'], props, 'R')), [p for p, _r in ps], key))
    return out


def _callouts(st, place, occupied, bounds, apart=True, el=None, props=None, lines=()):
    """[(line, tip, (x, y), (kind, numbers, parts))]: one leader note per hole size, slot size and corner radius, on free paper. apart: a note also stays
    off the leaders placed before it (rule 13a); a drawing from before ADR-266 keeps its look till its next issue. lines: the ordinates' lines, which
    the words keep off wherever there is room, a slot's on two lines if need be (rule 62a)."""
    from .anchors import to_sheet
    from .autodims import Grid, _text_box, best_text
    jobs = []
    mid = (st['blank']['w'] / 2, st['blank']['h'] / 2)
    if not uses_hole_table(st):
        sizes = {h['c']: h['d'] / 2 for h in st['blank']['holes']}
        shapes = {q['c'] or cutouts.inside(q['poly']): q['poly'] for q in st['blank']['cuts']} if st.get('cuts') else {}
        keys = []
        groups = hole_groups(st, el, props, keys)
        for (_letter_, note, cs), key in zip(groups, keys):
            first = sorted(cs, key=lambda c: (mid[0] - c[0]) + 0.6 * (mid[1] - c[1]))[:TRY if st.get('cuts') else 1]
            jobs.append((('%dX ' % len(cs) if len(cs) > 1 else '') + note, first, key))
        size = lambda c: sizes[c] if c in sizes else shapes[c] if c in shapes else min(s['w'] / 2 for s in st['blank']['slots'] if s['c'] == c)
        # a slot or cut-out: the leader ends on its edge
        jobs = [(t, [(to_sheet(place, *c), c[0] >= mid[0], [to_sheet(place, *p) for p in r] if isinstance(r, list) else r * place['s'])
                     for c, r in ((c, size(c)) for c in first)], key) for t, first, key in jobs]
    for text, ps, key in _radius_notes(st, el, props):
        p = max(ps, key=lambda p: (p[0] - mid[0]) + 0.6 * (p[1] - mid[1]))
        jobs.append((text, [(to_sheet(place, *p), p[0] >= mid[0], 0.0)], key))
    placed, light = [], Grid(lines) if lines else None
    for text, tips, key in jobs:
        best = None
        for tip, right, r in tips:
            poly = r if isinstance(r, list) else None
            if poly:
                r = max(math.dist(p, tip) for p in poly)
            # the hole's own rim is no obstacle to its leader (it made a leader leave through the row of sizes below)
            others = [b for b in occupied if max(abs(b[0] - tip[0]), abs(b[2] - tip[0]), abs(b[1] - tip[1]), abs(b[3] - tip[1])) > r + 2 * EDGE]
            for t in dict.fromkeys((text, text.replace(' OVERALL THRU', '\nOVERALL THRU'))) if lines else (text,):
                got = best_text(t.split('\n'), tip, right, others, bounds, (max(abs(p[1] - tip[1]) for p in poly) if poly else r) + 4.0, light)
                if got and (best is None or got[0] + 15 < best[0]):         # one more line, or another hole of the size, for a much nearer place
                    best = got + (t, tip, r, poly)
        if best:
            x, y, text, tip, r, poly = best[1:]
        else:
            tip, _right, r = tips[0]
            poly = r if isinstance(r, list) else None
            x, y = tip[0] + 10.0, tip[1] + 10.0
        words = text.split('\n')
        occupied.append(_text_box(words, x, y, tip[0] <= x))
        L = max(math.hypot(x - tip[0], y - tip[1]), 1e-9)       # the arrow meets the rim, pointing at the centre
        tip = cutouts.edge_toward(poly, tip, (x, y)) if poly else (tip[0] + (x - tip[0]) / L * r, tip[1] + (y - tip[1]) / L * r)
        placed.append((text, tip, (x, y), key))
        if apart:
            a, b, c, d = occupied[-1]       # in level strips: a leader through the words costs several lines, not one
            occupied += [(a, b + (d - b) * i / 5, c, b + (d - b) * (i + 1) / 5) for i in range(5)]
            n = max(1, int(L / 3.0))
            spots = [(tip[0] + (x - tip[0]) * i / n, tip[1] + (y - tip[1]) * i / n) for i in range(n + 1)]
            occupied += [(min(p[0], q[0]) - EDGE, min(p[1], q[1]) - EDGE, max(p[0], q[0]) + EDGE, max(p[1], q[1]) + EDGE)
                         for p, q in zip(spots, spots[1:])]
    return placed


EDGE = 0.5      # mm on paper each side of a drawn edge, so a leader through a corner crosses both its edges
TRY = 3         # how many holes of one size are tried for its leader
CROSSED = 4     # a leader over words or a bend line is this many times as bad as over an edge of the blank (ADR-329)


def _line_boxes(st, place, bends=1):
    """Thin rectangles over the drawn lines, so a callout's text stays off them. bends: how often a bend line counts."""
    from .anchors import to_sheet
    out, folds = [], []
    for edges in [st['blank']['outer']] + st['blank']['cutouts']:
        pts = [to_sheet(place, *p) for p in SM.loop_points(edges)]
        for a, b in zip(pts, pts[1:]):
            n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 6.0)) if min(
                abs(a[0] - b[0]), abs(a[1] - b[1])) > 0.5 else 1
            for i in range(n):
                p = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
                q = (a[0] + (b[0] - a[0]) * (i + 1) / n, a[1] + (b[1] - a[1]) * (i + 1) / n)
                out.append((min(p[0], q[0]) - EDGE, min(p[1], q[1]) - EDGE, max(p[0], q[0]) + EDGE, max(p[1], q[1]) + EDGE))
    for b in st['bends']:
        p, q = to_sheet(place, *b['p0']), to_sheet(place, *b['p1'])
        L = max(math.hypot(q[0] - p[0], q[1] - p[1]), 1e-9)
        ex, ey = abs(q[0] - p[0]) / L * 4.0 + 0.2, abs(q[1] - p[1]) / L * 4.0 + 0.2      # with its overrun
        more = (ORD_OFF - 4.0 if bends > 1 and not b['skew'] else 0.0) / 4.0        # and the line to its place, above or on the right
        folds.append((min(p[0], q[0]) - ex, min(p[1], q[1]) - ey, max(p[0], q[0]) + ex + more * (ex - 0.2), max(p[1], q[1]) + ey + more * (ey - 0.2)))
    for c in [h['c'] for h in st['blank']['holes']] + [c for c, _r in _marks_of(st)]:        # centre marks
        p = to_sheet(place, *c)
        out.append((p[0] - 2.5, p[1] - 2.5, p[0] + 2.5, p[1] + 2.5))
    return list({tuple(round(v, 3) for v in b): b for b in out + folds}.values()) + folds * (bends - 1)      # an edge counts once


_PLACED = {}


def _marks(sh, doc, sheet, st, place, el):
    from .anchors import to_sheet
    from .canvas import draw_hole_callout
    from .draftcheck import _printed
    u, s = st['units'], place['s']
    x0, y0 = to_sheet(place, 0, 0)
    x1, y1 = to_sheet(place, st['blank']['w'], st['blank']['h'])
    box = (x0, y0, x1, y1)
    table = uses_hole_table(st)
    rows, first = ordinate_rows(st, s, with_holes=not table), len(sh.items)
    below, left, above, right = (_ordinate_row(sh, side, place, box, [r for r in rows[k] if r['far'] == far], st, (el, doc.properties))
                                 if far == 0 or any(r['far'] for r in rows[k]) else 0.0
                                 for side, k, far in (('below', 0, False), ('left', 1, False), ('above', 0, True), ('right', 1, True)))
    lines = ordlines.boxes(sh, first) if st['cuts'] else []
    words = [_printed(it) for it in sh.items[first:] if it[0] == 'tx'] if st['cuts'] else []
    for q in st['blank']['cuts'] if st['cuts'] else []:
        for a, b in q['meet']:              # a rounded corner's sharp point, which its sizes are to
            sh.line(to_sheet(place, *a), to_sheet(place, *b), 'dim')
    off = SM.origin_off(st) if st['named'] else None
    sh.txt(x0 - 1.5, y0 - (2.5 if off else 1.5), '0,0 (OFF PART)' if off else '0,0', h=2.2, ha='right', va='top')     # under the 0.00 beside it
    if off:                                 # the two edges, carried to the corner where they would meet
        for dx, dy, far in ((1, 0, off['x'] * s - DIM_GAP), (0, 1, off['y'] * s - DIM_GAP)):
            if far > 0:
                sh.line((x0, y0), (x0 + dx * far, y0 + dy * far), 'dim')
    top = y1 + max(above, 6.0) + 3.0
    head = 'BLANK %s X %s%s' % tuple([num(size, next(r['units'] for r in reversed(row) if not r['name'])) for size, row in zip((st['blank']['w'], st['blank']['h']), rows)] + [seen_from(st, doc)])
    sh.txt((x0 + x1) / 2, top + 5.0, 'FLAT PATTERN', h=3.8, bold=True, va='bottom')
    sh.txt((x0 + x1) / 2, top, head, h=2.6, va='bottom')
    tags = []
    for b in st['bends']:
        p, q = to_sheet(place, *b['p0']), to_sheet(place, *b['p1'])
        L = max(math.hypot(q[0] - p[0], q[1] - p[1]), 1e-9)
        d = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
        sh.line((p[0] - d[0] * OVERRUN, p[1] - d[1] * OVERRUN), (q[0] + d[0] * OVERRUN, q[1] + d[1] * OVERRUN),
                'thin' if u == 'mm' else 'phantom')
        spots = [(q[0] - d[0] * far - d[1] * 3.4 * way, q[1] - d[1] * far + d[0] * 2.4 * way) for far in range(6, max(7, int(L / 2)), 2) for way in (1, -1)]
        wide = text_width_mm(b['id'], 2.8, True) / 2 + 0.8
        t = next((t for t in spots if not any(r[0] < t[0] + wide and t[0] - wide < r[2] and r[1] < t[1] + 2.2 and t[1] - 2.2 < r[3] for r in lines)), spots[0])
        sh.txt(t[0], t[1], b['id'], h=2.8, bold=True)       # beside the line's far end, off the ordinates' lines
        tags.append((t[0] - 3, t[1] - 2.5, t[0] + 3, t[1] + 2.5))
    flags = []
    for i, p in enumerate(_flagged(st), 1):
        if p.get('where'):
            tip = to_sheet(place, *p['where'])
            c = (tip[0] + 7.0, tip[1] + 7.0)
            while any(abs(c[0] - f[0]) < 6 and abs(c[1] - f[1]) < 6 for f in flags):
                c = (c[0] + 6.5, c[1])
            flags.append(c)
            _problem_box(sh, c, i, tip)
            tags.append((c[0] - 3, c[1] - 3, c[0] + 3, c[1] + 3))
    if table:
        for letter, _note, cs in hole_groups(st):
            for n, c in enumerate(cs, 1):
                p = to_sheet(place, *c)
                sh.txt(p[0] + 1.6, p[1] + 1.6, '%s%d' % (letter, n), h=2.0, ha='left', va='bottom')
    key = (st['key'], st.get('see'), repr((doc.properties.get('typed_sizes'), el.get('own'))), st['bend_ends'], st['named'], round(place['cx'], 3), round(place['cy'], 3), round(s, 6))
    if key not in _PLACED:
        _PLACED.clear()
        occupied = [(x0, y0 - below, x1, y0), (x0 - left, y0, x0, y1), (x0, y1, x1, top + 10.0),
                    (x1, y0, x1 + right, y1)] + tags + _line_boxes(st, place)
        if st['cuts']:              # only the words round the blank are in the way, so a leader may go out between them
            heads = [text_width_mm(t, h, bold) / 2 + 1.0 for t, h, bold in (('FLAT PATTERN', 3.8, True), (head, 2.6, False))]
            words += [((x0 + x1) / 2 - half, top + y, (x0 + x1) / 2 + half, top + y + 5.0) for half, y in zip(heads, (5.0, -0.5))]
            occupied = tags + words * CROSSED + _line_boxes(st, place, CROSSED)
        elif st['bend_ends']:       # the title's own strips: a leader through it costs more than one box (rule 13a, ADR-267)
            half = text_width_mm('FLAT PATTERN', 3.8, True) / 2 + 1.0
            occupied += [((x0 + x1) / 2 - half, top + 5.0 + i, (x0 + x1) / 2 + half, top + 6.0 + i) for i in range(5)]
        _PLACED[key] = _callouts(st, place, occupied, (12.0, 64.0, TABLE_X - 3.0, 266.0), st['bend_ends'], el, doc.properties, lines)
    from .autodims import _text_box
    for text, tip, (x, y), (k, p, numbers) in _PLACED[key]:
        words = text.split('\n')
        ownsize.hit(sh, el, k, p, text.replace('\n', ' / '), _text_box(words, x, y, tip[0] <= x), numbers)
        draw_hole_callout(sh, {'x': x, 'y': y, 'ax': tip[0], 'ay': tip[1]}, words)


def _problem_box(sh, c, number, tip=None):
    """A problem's number in a square: the one shape no other annotation uses (ADR-154)."""
    r = 2.6
    if tip is not None:
        from .canvas import leader
        leader(sh, [tip, (c[0] - r, c[1] - r)])
    sh.pl([(c[0] - r, c[1] - r), (c[0] + r, c[1] - r), (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)], 'vis', closed=True)
    sh.txt(c[0], c[1], str(number), h=2.6, bold=True)


# ---------------------------------------------------------------- tables
def draw_table(sh, x0, ytop, cols, header, rows, title=None, h=2.2):
    """A ruled table with an optional title row; text shrinks to its column. Returns the bottom y."""
    from .symbols import draw_line, has_symbols, line_width
    W, y = sum(cols), ytop
    if title:
        sh.txt(x0 + W / 2, y - ROW_H / 2, title, h=2.6, bold=True)
        y -= ROW_H
        sh.line((x0, y), (x0 + W, y), 'thin')
    y_head = y
    edges = [x0]
    for c in cols:
        edges.append(edges[-1] + c)
    for i, row in enumerate([header] + list(rows)):
        for k, cell in enumerate(row):
            size = 1.9 if i == 0 else h
            if i and has_symbols(str(cell)):       # a callout with drawn symbols (counterbore, depth), left in its cell
                size = min(size, size * (cols[k] - 2.0) / max(line_width(str(cell), size), 1e-6))
                draw_line(sh, edges[k] + 1.0, y - ROW_H / 2 - size * 0.36, str(cell), size)
                continue
            wide = text_width_mm(str(cell), size, i == 0)
            size = min(size, size * (cols[k] - 1.5) / max(wide, 1e-6))
            sh.txt((edges[k] + edges[k + 1]) / 2, y - ROW_H / 2, cell, h=size, bold=(i == 0 or k == 0))
        y -= ROW_H
        sh.line((x0, y), (x0 + W, y), 'thin')
    for e in edges[1:-1]:
        sh.line((e, y_head), (e, y), 'thin')
    sh.pl([(x0, ytop), (x0 + W, ytop), (x0 + W, y), (x0, y)], 'tb', closed=True)
    sh.tables.append((x0, y, x0 + W, ytop))
    return y


def cell_box(x0, ytop, cols, row, col):
    """(x0, y0, x1, y1) of a cell of a titled `draw_table`; row 0 is the first under the header."""
    x, y = x0 + sum(cols[:col]), ytop - ROW_H * (2 + row)
    return (x, y - ROW_H, x + cols[col], y)


def direction_lines(st, doc=None):
    """What the bend table says about UP and DOWN. They are read from the side the sheet shows, so while nobody knows that side, or a
    bend came with no direction, the shop is sent to the formed views (rules 80, 83, ADR-274)."""
    no = [b['id'] for b in st['bends'] if st['named'] and (SM.side_unknown(st) or not b['dir'])]
    out = ['UP = TOWARD VIEWER.'] if len(no) < len(st['bends']) else []
    if no:
        out.append('%s NOT CONFIRMED. BEND AS SHOWN ON SHEET %d.' % (
            'DIRECTIONS' if len(no) == len(st['bends']) else '- =', SM.top_sheet(doc) or 1))
    return out


def bend_rows(st, el=None, props=None, keys=None):
    """The bend table's rows. The radius is the model's own; the allowance and deduction are worked out from it with one place more
    (rules 50a, 83, ADR-295). keys: a list that gets [(column, kind, numbers, parts)] of each row's sizes."""
    u, k, t = st['units'], st['k'], st['t_mm']
    k_cell = ('%.2f' % k).lstrip('0') if st['k_from'] else '-'
    out, unknown, ids = [], SM.side_unknown(st), [] if keys is None else keys
    for b in st['bends']:
        at, row = [(p + q) / 2 for p, q in zip(b['p0'], b['p1'])], []
        ids.append(row)

        def own(col, kind, name, angle=False, zeros=True):
            row.append((col, kind, at, (('size', name, angle, zeros),)))
            return ownsize.find(el, kind, at)
        a = own(2, 'angle', 'Angle', True)
        cells = [b['id'], '-' if unknown else b['dir'] or '-', ownsize.worded(a, ownsize.angled(a, 'size', b['angle']))]
        if SM.mixed_radii(st):
            out.append(cells + ['SEE MODEL', k_cell, '-', '-'])
            continue
        r = SM.bend_radius(st, b)
        if r is None or not st['k_from']:       # nothing made up in their place (rules 78 and 83)
            own(3, 'bend_radius', 'Inside radius')
            out.append(cells + ['NOT READ' if r is None else 'R' + num(r, bent(u)), k_cell, '-', '-'])
            continue
        ded = G.bend_deduction(b['angle'], r, t, k)
        mine = own(3, 'bend_radius', 'Inside radius')
        cells += [ownsize.worded(mine, ownsize.sized(mine, 'size', r, bent(u), props, 'R', kind='rad')), k_cell]
        for col, kind, name, v in ((5, 'allowance', 'Bend allowance', G.bend_allowance(b['angle'], r, t, k)), (6, 'deduction', 'Bend deduction', ded)):
            mine = own(col, kind, name, zeros=False) if v is not None else {}
            cells.append('-' if v is None else ownsize.worded(mine, ownsize.sized(mine, 'size', v, tight(u), props)))
        out.append(cells)
    return out


BEND_SIZES = ('angle', 'bend_radius', 'allowance', 'deduction')


def follow_bends(doc, before):
    """The model changed: what the engineer typed on a bend's sizes goes along with the bend (ADR-295). A bend is the same one when
    as many are left and it is the nearest, by its share of the blank, in the same direction; else nothing is guessed, and Checks
    says what no longer prints. before: `sheetmetal.state` from before the change."""
    after = SM.state(doc.properties)
    if not before or not after or not before['bends'] or len(before['bends']) != len(after['bends']):
        return

    def spots(st):
        return [([(p + q) / 2 for p, q in zip(b['p0'], b['p1'])], b['upright'], (st['blank']['w'], st['blank']['h'])) for b in st['bends']]
    old, new = spots(before), spots(after)

    def far(a, b):
        return math.dist(*([v / w for v, w in zip(at, wide)] for at, _up, wide in (a, b))) + 9.0 * (a[1] != b[1])
    best = [min(range(len(new)), key=lambda i: far(o, new[i])) for o in old]
    if len(set(best)) < len(best) or any(far(o, new[i]) > .5 for o, i in zip(old, best)):
        return
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            for own in el.get('own') or [] if el.get('type') == 'flat_item' else ():
                if own['k'] in BEND_SIZES:
                    i = next((i for i, o in enumerate(old) if math.dist(o[0], own['p']) < ownsize.NEAR), None)
                    own['p'] = own['p'] if i is None else list(new[best[i]][0])


def _bends(sh, st, x, y, doc=None, el=None):
    if not st['bends']:
        return y
    keys = []
    rows = bend_rows(st, el, doc.properties if doc else None, keys)
    heads = ['BEND', 'DIRECTION', 'ANGLE', 'INSIDE R', 'K', 'BEND ALLOW.', 'BEND DEDUCT.']
    cols = _room(BEND_COLS, heads, rows) if (el or {}).get('own') else BEND_COLS
    _cells(sh, el, x, y, cols, rows, keys)
    y = draw_table(sh, x, y, cols, heads, rows, title='BEND TABLE')
    lines = direction_lines(st, doc) + (slant_lines(st) if st['named'] else [])
    if st['k_from'] == 'usual':
        lines.append(SM.k_text(st) + '.')
    for i, line in enumerate(lines):
        sh.txt(x, y - 1.5 - 3.6 * i, line, h=2.2, ha='left', va='top')
    return y - 9.0 - 3.6 * (len(lines) - 1)


def _room(cols, heads, rows):
    """The column widths with room for what the engineer typed in a cell, taken from the columns with room to spare. The table
    keeps its width."""
    need = [max(text_width_mm(str(r[i]), 1.9 if r is heads else 2.2, r is heads or not i) for r in [heads] + rows) + 2.0 for i in range(len(cols))]
    short, spare = [max(0.0, n - c) for n, c in zip(need, cols)], [max(0.0, c - n) for n, c in zip(need, cols)]
    if not sum(short):
        return cols
    part = min(1.0, sum(spare) / sum(short))
    return tuple(c + a * part - (b * sum(short) * part / sum(spare) if sum(spare) else 0.0) for c, a, b in zip(cols, short, spare))


def _cells(sh, el, x, y, cols, rows, keys):
    """Note the sizes of a table's cells for the editor. keys: [(column, kind, numbers, parts)] for each row."""
    for r, (row, marks) in enumerate(zip(rows, keys)):
        for col, k, p, numbers in marks if el else ():
            ownsize.hit(sh, el, k, p, row[col], cell_box(x, y, cols, r, col), numbers)


HOLE_SIZE_W = 60.0      # the SIZE column: the table then fills the column's 115 mm
HOLE_FLOOR = 80.0       # a one-piece table must end above this, so the grain mark and notes keep their room


def _holes(sh, st, x, y, doc=None, el=None):
    """The hole table. With SIZE in the table when it fits the column in one piece (handbuilt-cad DRAWING-RULES 52,
    ADR-229); a longer one is split in two halves side by side, which leaves no room for SIZE, so the sizes are
    listed under it by tag range."""
    from .symbols import draw_line, has_symbols
    if not uses_hole_table(st):
        return y
    rows, marks, sizes, u, keys, props = [], [], [], st['units'], [], doc.properties if doc else None
    for (letter, note, cs), key in zip(hole_groups(st, el, props, keys), keys):
        note = note.replace('\n', ' / ')
        for i, c in enumerate(cs, 1):
            own = [ownsize.find(el, k, c) for k in 'xy']
            rows.append(['%s%d' % (letter, i)] + [ownsize.worded(o, ownsize.sized(o, 'size', v, bendplaces.units_at(st, c, k), props)) for k, (o, v) in enumerate(zip(own, c))] + [note])
            marks.append([(1, 'x', c, (('size', 'X', False),)), (2, 'y', c, (('size', 'Y', False),)), (3,) + key])
        sizes.append('%s%s: %s' % (letter + '1', ' - %s%d' % (letter, len(cs)) if len(cs) > 1 else '', note))
    if y - (len(rows) + 2) * ROW_H >= HOLE_FLOOR:
        _cells(sh, el, x, y, HOLE_COLS + (HOLE_SIZE_W,), rows, marks)
        return draw_table(sh, x, y, HOLE_COLS + (HOLE_SIZE_W,), ['TAG', 'X LOC', 'Y LOC', 'SIZE'], rows,
                          title='HOLE TABLE') - 5.0
    rows = [r[:3] for r in rows]
    half = (len(rows) + 1) // 2
    for i, at in enumerate((0, half)):
        _cells(sh, el, x + i * (sum(HOLE_COLS) + 5), y, HOLE_COLS, rows[at:at + half], [m[:2] for m in marks[at:at + half]])
    bottoms = [draw_table(sh, x + i * (sum(HOLE_COLS) + 5), y, HOLE_COLS, ['TAG', 'X LOC', 'Y LOC'], part,
                          title='HOLE TABLE' if i == 0 else 'HOLE TABLE (CONTINUED)')
               for i, part in enumerate((rows[:half], rows[half:])) if part]
    y = min(bottoms) - 1.5
    for t, (k, p, numbers) in zip(sizes, keys):
        draw_line(sh, x, y - 2.2, t, 2.2) if has_symbols(t) else sh.txt(x, y, t, h=2.2, ha='left', va='top')
        if el:
            ownsize.hit(sh, el, k, p, t, (x, y - 3.0, x + text_width_mm(t, 2.2), y + 0.4), numbers)
        y -= 3.8
    return y - 5.0


def _flagged(st):
    """The problems numbered on the flat pattern: a draft's open ones, then the accepted ones. An as-modeled drawing
    claims no standard, so it numbers none (rule 99)."""
    return (st['problems'] if st['mode'] == 'draft' else []) + (st['accepted'] if st['mode'] != 'override' else [])


def _numbered(sh, x, y, title, lines, width, boxes=False, start=1):
    from .canvas import _wrap
    sh.txt(x, y, title, h=2.8, ha='left', va='top', bold=True)
    y -= 5.5
    for i, t in enumerate(lines, start):
        body = _wrap(t, width - 7.0, TEXT)
        if boxes:
            _problem_box(sh, (x + 2.8, y - 2.0), i)
        else:
            sh.txt(x, y, '%d.' % i, h=TEXT, ha='left', va='top')
        sh.txt(x + 7.0, y, '\n'.join(body), h=TEXT, ha='left', va='top')
        y -= max(len(body) * TEXT * 1.6 + 1.0, 6.4 if boxes else 0)
    return y


def _grain(sh, x, y, axis):
    from .canvas import _arrow
    if axis == 'x':
        a, b, d = (x, y - 2), (x + 30, y - 2), (1, 0)
    else:
        a, b, d = (x + 4, y - 22), (x + 4, y), (0, 1)
    sh.line(a, b, 'thin')
    _arrow(sh, b, *d)
    _arrow(sh, a, -d[0], -d[1])
    sh.txt(b[0] + 3 if axis == 'x' else x + 7, (a[1] + b[1]) / 2, 'GRAIN (ROLLING DIRECTION)', h=TEXT, ha='left')
    return a[1] - 7.0


def draw_item(sh, doc, sheet, el):
    """One flat_item. The column on the right stacks in order: bend table, hole table, grain arrow, problems."""
    from .anchors import view_place
    st = SM.state(doc.properties)
    if st is None or st['blank'] is None:
        return
    if st['holes']:
        from .partdims import dims_sheets
        st = dict(st, see='SHEET %d' % (doc.sheets.index(next(iter(dims_sheets(doc)), doc.sheets[0])) + 1))
    part = el.get('part')
    if part == 'marks':
        view = next((e for e in sheet.get('elements') or [] if e.get('id') == el.get('view')), None)
        place = view_place(doc, sheet, view) if view is not None else None
        if place:
            _marks(sh, doc, sheet, st, place, el)
        return
    if part == 'notes':
        _numbered(sh, NOTES_XY[0], NOTES_XY[1], 'NOTES:', SM.flat_notes(doc.properties, doc), NOTES_W)
        return
    if part != 'tables':
        return
    _column(sh, st, doc, el)


def _column(sh, st, doc=None, el=None):
    y = _holes(sh, st, TABLE_X, _bends(sh, st, TABLE_X, TABLE_TOP, doc, el), doc, el)
    if st['answers'].get('grain'):          # only a direction the engineer set (rule 85)
        y = _grain(sh, TABLE_X, y, st['answers']['grain'])
    if st['mode'] == 'draft':
        y = _numbered(sh, TABLE_X, y, 'MODEL PROBLEMS TO FIX BEFORE RELEASE:',
                      [SM.problem_text(p, st['units']) for p in st['problems']], 114.0, boxes=True)
    if st['accepted'] and st['mode'] != 'override':
        y = _numbered(sh, TABLE_X, y - (3.0 if st['mode'] == 'draft' else 0.0), 'ACCEPTED AS DESIGNED:',
                      [SM.accepted_text(p, st['units']) for p in st['accepted']], 114.0, boxes=True,
                      start=len(st['problems']) + 1)
    return y


def seen_from(st, doc):
    """Which side of the formed part the sheet shows, against its top view and the sheet that is on (rule 80, ADR-271, 273); ''
    when nobody can tell."""
    if not st['named'] and not st['bends']:
        return ''
    face, on = st['face'], SM.top_sheet(doc) if st['named'] else None
    return '' if face is None else '  (%s TOP VIEW%s)' % ('SAME SIDE AS' if face > 0 else 'OPPOSITE SIDE TO', ', SHEET %d' % on if on else '')


def column_bottom(st):
    """How far down the right-hand column reaches (for the check that it clears the strip)."""
    from .canvas import Sheet
    return _column(Sheet(), st)
