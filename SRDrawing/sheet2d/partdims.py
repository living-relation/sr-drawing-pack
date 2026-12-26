"""The DIMENSIONS sheet of a part drawing (ADR-160; handbuilt-cad DRAWING-RULES 45, 49-55, 62-65 and 70).

Sheet 1 introduces the part (standard views, trimetric, overall sizes). This sheet carries the sizes that make it:
the same front, top and right views again, at the largest standard scale that fits, each with

    ordinates    distances from the view's bottom-left 0,0 (a view from behind: its partner's 0 edges) to its straight
                 edges, holes, slots and bosses, each named (EDGE, CORNER, HOLE, SLOT, BOSS; the engineer can rename or hide one), a distance given in one view only
    callouts     slots, bosses and corner radii (OUTSIDE and INSIDE apart); hole sizes are ordinary hole callouts
    hole tables  a hole size used TABLE_FROM times or more leaves the ordinates for a table with X and Y; one used
                 PATTERN_FROM times or more is a vent pattern: its callout says the places are in the 3D model

A view with nothing to dimension is left out; a part with none has no such sheet. What the model knows (holes,
round faces) is stored per view and refreshed when the model changes; every distance is worked out from the view's
lines at each render, so nothing here can go stale. Plain Python; `vieweng.holes.round_faces_of` reads the model.
"""
import math
import re

from .units import along, either, in_view, shown_units
from . import auxview, cutview, formedpart, letters, ordlines, ownsize
from .anchors import view_basis
from .features import DIA, hole_key, hole_note, holes_in_view, num, rims
from .font import text_width_mm

SHEET = 'dims'
SHEET2 = 'dims2'         # the views from behind, when they leave the first sheet too little room (ADR-251)
SHEETS = (SHEET, SHEET2)
VIEWS = (('front', 'd_front'), ('top', 'd_top'), ('right', 'd_right'))
# The view from the other side, on the sheet only when it shows a hole its partner cannot (ADR-244).
BEHIND = {'front': 'back', 'top': 'bottom', 'right': 'left'}
# It is its partner turned half round, so this axis of it runs the other way: its 0 is at the far end, on the partner's 0 edge.
TURNED = {'d_back': 'u', 'd_left': 'u', 'd_bottom': 'v'}
IDENTS = {n: 'd_' + n for n in tuple(BEHIND) + tuple(BEHIND.values())}
GRID = {'front': (1, 1), 'top': (1, 2), 'right': (2, 1), 'bottom': (1, 0), 'left': (0, 1), 'back': (3, 1)}     # column, row (third angle)
TABLE_FROM = 6
PATTERN_FROM = 40       # this many of one size is a vent or perforation: one callout, no places
PATTERN = 'PLACES PER 3D MODEL'
MAX_ROUNDS = 6          # corner radius callouts per view
TRY = 6                 # members of a group tried for its callout
MIN_ROUND = 1.0         # sheet mm: a corner radius drawn smaller than this gets no callout
NEAR = 0.3              # model mm: an edge this close to a longer one, a hole or the view's end is an edge break
ORD_H, ORD_STEP, ORD_OFF = 2.3, 3.5, 12.0
MARGIN = 38.0           # ordinates below and left of a view
CALLOUT = 44.0          # callout text right of a view
ABOVE = 14.0
BARE = 8.0              # round a view with no size on it
AREA = (12.0, 30.0, 418.0, 266.0)
OPEN_R = 1.5            # model mm: a bore open on a side, or a round-ended notch, from this radius on has its center given (ADR-253)
SMALL_MM = 60.0         # a sheet whose biggest view is smaller than this on paper is hard to read
TABLE_COLS = (13, 21, 21)
TABLE_W = 60.0         # a table without its SIZE column, with the gap to the next one
SIZE_MIN = 18.0         # the SIZE column is as wide as its longest callout (ADR-221), never under this
SAME = 0.02             # model mm: two distances this close are one
NEAR_SIZE = 0.05        # model mm: a slot or corner radius of the flat pattern
NOTE = 'THE 3D MODEL DEFINES EVERY SIZE NOT SHOWN.'


# ---------------------------------------------------------------- what a view shows
def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def view_facts(features, rounds, basis):
    """What the model knows about one view: {'groups': [hole records], 'holes': [[u, v, r, rmax, group]] (and a 1 at the end
    for a blind hole behind another one that opens toward the viewer, a 2 when that one is its equal and its callout says BOTH SIDES),
    'rounds': [[u, v, r, inside, full]], 'sides': [[u...], [v...]]} (model mm in the view's plane). sides: where the
    side of a full cylinder lying across the view shows as a straight line; it is no edge to dimension."""
    toward, right, up = basis
    keys, groups, holes = {}, [], []
    for h in holes_in_view(features, basis):
        i = keys.setdefault(h['key'], len(keys))
        if i == len(groups):
            groups.append({k: v for k, v in h['rec'].items() if k not in ('dir', 'open')})
        holes.append([round(h['u'], 5), round(h['v'], 5), round(h['r'], 5), round(h.get('rmax') or h['r'], 5), i] + ([2 if h.get('twin') else 1] if h.get('far') else []))
    out = []
    for f in rounds or []:
        if abs(abs(_dot(f['d'], toward)) - 1.0) < 1e-3:
            row = [round(_dot(f['base'], right), 5), round(_dot(f['base'], up), 5), round(f['r'], 5),
                   bool(f['concave']), bool(f['full'])]
            if row not in out:
                out.append(row)
    sides = ([], [])
    for f in rounds or []:
        for k, vec in enumerate((right, up)):
            if f['full'] and abs(_dot(f['d'], toward)) < 1e-3 and abs(_dot(f['d'], vec)) < 1e-3:
                c = _dot(f['base'], vec)
                sides[k].extend(round(p, 5) for p in (c - f['r'], c + f['r']))
    return {'groups': groups, 'holes': holes, 'rounds': out, 'sides': [sorted(set(p)) for p in sides]}


def _visible(line):
    return (line.get('style') or 'vis') == 'vis'


def _joined(arcs):
    """The arcs of a view with the pieces of one arc made one: a model can cut the round end of a slot into several faces,
    and it is still one end (handbuilt-cad `draftcheck.slots`, ADR-263). Pieces that close a circle stay as they are."""
    out = []
    for a in arcs:
        a = dict(a, a0=min(a['a0'], a['a1']), a1=max(a['a0'], a['a1']))
        met = True
        while met:
            met = False
            for b in out:
                if math.dist(a['c'], b['c']) > SAME or abs(a['r'] - b['r']) > SAME:
                    continue
                for turn in (-2 * math.pi, 0.0, 2 * math.pi):
                    lo, hi = b['a0'] + turn, b['a1'] + turn
                    tol = 0.05 / max(a['r'], 0.05)
                    if (abs(hi - a['a0']) < tol or abs(lo - a['a1']) < tol) and a['a1'] - a['a0'] + hi - lo < 2 * math.pi - 0.05:
                        out = [q for q in out if q is not b]
                        a = dict(a, a0=min(lo, a['a0']), a1=max(hi, a['a1']))
                        met = True
                        break
                if met:
                    break
        out.append(a)
    return out


def _slots(arcs, segs):
    """[(slot, arcs used)]: two half circles of one radius joined by two straight lines."""
    out, used = [], set()
    half = [(i, a) for i, a in enumerate(arcs) if abs(abs(a['a1'] - a['a0']) - math.pi) < math.radians(3)]
    for i, a in half:
        for j, b in half:
            if j <= i or i in used or j in used or abs(a['r'] - b['r']) > SAME:
                continue
            dx, dy = b['c'][0] - a['c'][0], b['c'][1] - a['c'][1]
            L = math.hypot(dx, dy)
            if L < 1e-3:
                continue
            m = (a['a0'] + a['a1']) / 2
            if math.cos(m) * dx + math.sin(m) * dy > -0.999 * L:
                continue        # the round end must face away from the other one
            n = (-dy / L * a['r'], dx / L * a['r'])
            sides = 0
            for s in (1, -1):
                p = (a['c'][0] + s * n[0], a['c'][1] + s * n[1])
                q = (b['c'][0] + s * n[0], b['c'][1] + s * n[1])
                sides += any(_near(e, p, q) for e in segs)
            if sides == 2:
                used.update((i, j))
                out.append({'c': ((a['c'][0] + b['c'][0]) / 2, (a['c'][1] + b['c'][1]) / 2), 'w': 2 * a['r'],
                            'l': L + 2 * a['r'], 'ends': [tuple(a['c']), tuple(b['c'])], 'r': a['r']})
    return out, used


def _cut_ends(ends, segs):
    """True when both ends of a round stop at a corner on a straight edge: a bore that a face cuts open. A rounded corner
    runs into its edges with no corner, so they give its place and its center needs no size (ADR-257)."""
    def corner(p, a):
        met = [math.atan2(e[1][1] - e[0][1], e[1][0] - e[0][0]) for e in segs if min(math.dist(e[0], p), math.dist(e[1], p)) < 0.05]
        return bool(met) and all(abs(math.cos(t - a)) > math.sin(math.radians(10)) for t in met)
    return len(ends) == 2 and all(corner(p, a) for p, a in ends)


def _near(e, p, q, tol=0.05):
    return (math.dist(e[0], p) < tol and math.dist(e[1], q) < tol) or (
        math.dist(e[0], q) < tol and math.dist(e[1], p) < tol)


def face_places(doc, geom):
    """([u], [v]): where the model's flat faces along X, Y, Z stand edge-on in a view (`model_steps`)."""
    out = ([], [])
    for k in (0, 1):
        ax = _model_axis({'geom': geom}, k)
        if ax is not None:
            out[k].extend(float(at) if ax[1] else -float(at) for i, at in doc.properties.get('model_steps') or [] if int(i) == ax[0])
    return out


def shown(geom, facts, faces=((), ()), join=True):
    """What of the part this view shows in true shape: holes (seen as a circle), slots, bosses, corner radii and the
    straight edges along the view's axes, in the view's own model units. faces: `face_places`. 'sized': the edges that get an
    ordinate, all of them unless a flat pattern sheet gives the blank's (`formedpart`, which also takes out its holes and slots)."""
    from .anchors import snap_index
    from .autodims import _drawn_circle
    out = {'holes': [], 'slots': [], 'bosses': [], 'centers': [], 'radii': [], 'edges': ([], []), 'missed': 0, 'missed_at': []}
    flat = facts.get('flat')
    for n, (u, v, r, rmax, g, *far) in enumerate(facts['holes']):
        if flat and formedpart.on_flat(facts, (u, v)) or far == [2]:
            continue
        rim = None if far else _drawn_circle(geom, (u, v), [r, rmax] + rims(facts['groups'][g]), 0.05)
        if rim is None:
            twin = [i for i, h in enumerate(facts['holes']) if h[5:] == [2] and math.dist(h[:2], (u, v)) < 0.05] if facts['groups'][g].get('both') else []
            out['missed'] += 1 + len(twin)
            out['missed_at'] += [n] + twin
        else:
            out['holes'].append({'c': (u, v), 'r': rim, 'g': g})
    segs = []
    for e in snap_index(geom).edges:
        if e['style'] == 'vis' and not e.get('curved'):
            segs.append((tuple(e['a']), tuple(e['b'])))
    text = facts.get('letters') or []           # what a text made is no edge and no corner (ADR-341)
    segs = [s for s in segs if not letters.inside([min(s[0][0], s[1][0]), min(s[0][1], s[1][1]), max(s[0][0], s[1][0]), max(s[0][1], s[1][1])], text)] if text else segs
    lines = letters.shape_lines(geom.get('lines') or [], text)
    arcs = [ln for ln in lines if ln.get('kind') == 'arc' and _visible(ln)]
    arcs = _joined(arcs) if join else arcs

    def face(c, r):
        return next((f for f in facts['rounds'] if abs(f[2] - r) < 0.03 and math.dist(f[:2], c) < 0.05), None)
    slots, used = _slots(arcs, segs)
    cut = []
    for s in slots:
        f = face(s['ends'][0], s['r'])
        if f is not None and f[3]:
            cut.append(s)
            if not flat or not any(abs(s['w'] - w) < NEAR_SIZE and abs(s['l'] - l) < NEAR_SIZE for w, l in flat['slots']):
                out['slots'].append(s)
    for ln in lines:
        if ln.get('kind') != 'circle' or not _visible(ln):
            continue
        f = face(ln['c'], ln['r'])
        if f is not None and not f[3] and f[4]:
            old = next((b for b in out['bosses'] if math.dist(b['c'], ln['c']) < 0.05), None)
            if old is None:
                out['bosses'].append({'c': tuple(ln['c']), 'r': ln['r']})
            else:
                old['r'] = max(old['r'], ln['r'])
    groups, opened = {}, []
    for i, a in enumerate(arcs):
        if i in used:
            continue
        f = face(a['c'], a['r'])
        if f is None or f[4]:
            continue
        m = (a['a0'] + a['a1']) / 2
        p = (a['c'][0] + a['r'] * math.cos(m), a['c'][1] + a['r'] * math.sin(m))
        if f[3] and a['r'] >= OPEN_R:
            bore = next((b for b in opened if math.dist(b[0], f[:2]) < 0.05), None)
            if bore is None:
                bore = (tuple(f[:2]), set(), [])
                opened.append(bore)
            lo, hi = sorted((math.degrees(a['a0']), math.degrees(a['a1'])))
            for t in (a['a0'], a['a1']):    # two pieces of one bore meet at a point that is no end
                q = (a['c'][0] + a['r'] * math.cos(t), a['c'][1] + a['r'] * math.sin(t))
                same = next((e for e in bore[2] if math.dist(e[0], q) < 0.05), None)
                bore[2].remove(same) if same else bore[2].append((q, t))
            bore[1].update(int(d) % 360 for d in range(round(lo), round(hi)))
        key = next((k for k in groups if k[0] == f[3] and abs(k[1] - a['r']) < 0.015), (f[3], a['r']))
        rows = groups.setdefault(key, [])
        if not any(math.dist(p, q) < 0.05 for q in rows):
            rows.append(p)
    out['radii'] = [{'inside': k[0], 'r': k[1], 'at': pts} for k, pts in
                    sorted(groups.items(), key=lambda kv: (-len(kv[1]), -kv[0][1]))]
    out['centers'] = [c for c, turn, ends in opened if len(turn) >= 170 or len(turn) >= 88 and _cut_ends(ends, segs)]
    out['edges'] = out['sized'] = _edge_positions(geom, segs, cut, facts['sides'], faces)
    if flat:
        out['radii'] = [g for g in out['radii'] if _bend_called(facts, flat, g)]
        out['centers'] = []
        out['sized'] = tuple([(s[1], 1.0) for s in flat['sizes'] if s[0] == axis] for axis in (0, 1))
    return out


def _bend_called(facts, flat, g):
    """True for a bend radius that prints on a formed view: one the bend note does not give, and one the engineer typed something on
    (ADR-327). A drawing from before has 'radii', inside and outside, and keeps them until it is made again."""
    if 'inside' not in flat:
        return any(abs(g['r'] - r) < NEAR_SIZE for r in flat['radii'])
    return g['inside'] and any(abs(g['r'] - r) < NEAR_SIZE for r in flat['inside']) or \
        bool(ownsize.find(facts, 'radius', (g['r'], float(bool(g['inside'])))))


def on_face(p, q, long, face):
    """True when a line `long` mm long, whose ends stand at p and q across it, is the edge of a flat face at `face`. The view
    engine can put one end off by hundredths of a mm: a long line may be off by twice as much as a short one."""
    return max(abs(face - p), abs(face - q)) <= max(STEP_TOL, min(2 * STEP_TOL, long / 250.0))


def _edge_positions(geom, segs, slots, sides=((), ()), faces=((), ())):
    """([(u, total length)], [(v, total length)]) of the straight edges along each axis, both ends of the view left
    out (the origin and the overall size), and the sides of slots and of round bosses. A line drawn on a flat face of the
    model counts where that face is: the view's own lines can be off, or aslant, by a few hundredths of a mm (ADR-249)."""
    ext = geom['extent']
    out = []
    for k in (0, 1):
        lo, hi = ext[2 * k], ext[2 * k + 1]
        found = {}
        for a, b in segs:
            L = abs(b[1 - k] - a[1 - k])
            face = min(faces[k], key=lambda f: abs(f - a[k]) + abs(f - b[k]), default=None)
            if face is not None and on_face(a[k], b[k], L, face):
                a, b = [list(p) for p in (a, b)]
                a[k] = b[k] = face
            if abs(a[k] - b[k]) > 1e-3 or L < 1e-3 or min(a[k] - lo, hi - a[k]) < 0.05:
                continue
            if a[k] != face and any(abs(a[k] - p) < SAME for p in sides[k]):      # a flat face that meets a round is still a face
                continue
            if any(abs(s['ends'][0][k] - s['ends'][1][k]) < 1e-3 and abs(abs(a[k] - s['c'][k]) - s['r']) < SAME
                   and abs((a[1 - k] + b[1 - k]) / 2 - s['c'][1 - k]) < s['l'] / 2 for s in slots):
                continue
            at = next((p for p in found if abs(p - a[k]) < SAME), a[k])
            found[at] = found.get(at, 0.0) + L
        # a scrap of line shorter than an edge break is where two shapes meet, not an edge to measure
        out.append(sorted((at, L) for at, L in found.items() if L >= NEAR or at in faces[k]))
    return tuple(out)


# ---------------------------------------------------------------- the ordinates
def _sheet_parts(doc, sheet):
    """[(part_dims element, view element, place, what it shows)] in view order."""
    from .anchors import view_place
    out = []
    by_id = {e.get('id'): e for e in sheet.get('elements') or []}
    for el in sheet.get('elements') or []:
        if el.get('type') != 'part_dims':
            continue
        view = by_id.get(el.get('view'))
        place = view_place(doc, sheet, view) if view is not None and not view.get('aux') else None      # `auxview` has its own hole places
        if place is not None:
            what = shown(place['geom'], el, face_places(doc, place['geom']), beside(doc))
            out.append((el, view, place, what))
    return out


def _size_key(rec):
    return '|'.join(hole_key(rec))


def beside(doc):
    """True when this drawing's own callouts stand beside its views (ADR-263). A drawing saved before that keeps them where it
    was issued with them until its next issue (handbuilt-cad DRAWING-RULES 7a): `next_issue`."""
    return bool(doc.properties.get('callouts_beside'))


def to_features(doc):
    """True when the lines of the ordinates run to their features (ADR-324); a drawing issued before keeps its lines until its next issue."""
    return bool(doc.properties.get('lines_to_features'))


def next_issue(props):
    """The drawing is being changed, so its next issue takes the current placement. props: the drawing's properties."""
    props['callouts_beside'] = props['lines_to_features'] = True


def dims_sheets(doc):
    """The drawing's dimensions sheets: one, or two when the views from behind have their own."""
    return [s for s in doc.sheets if s.get('id') in SHEETS]


def _all_parts(doc, sheet=None):
    """`_sheet_parts` of every dimensions sheet: a size given on one is not given again on the other."""
    sheets = dims_sheets(doc)
    if sheet is not None and not any(s is sheet for s in sheets):
        sheets = [sheet]
    return [p for s in sheets for p in _sheet_parts(doc, s)]


def tabled(what):
    """The hole sizes of a view that go in its hole table: {group index}."""
    count = {}
    for h in what['holes']:
        count[h['g']] = count.get(h['g'], 0) + 1
    return {g for g, n in count.items() if TABLE_FROM <= n < PATTERN_FROM}


def patterned(what):
    """The hole sizes of a view with too many holes to place one by one: {group index}."""
    count = {}
    for h in what['holes']:
        count[h['g']] = count.get(h['g'], 0) + 1
    return {g for g, n in count.items() if n >= PATTERN_FROM}


def _edge_keys(geom, what):
    """{(model axis, rounded place along it)} of a view's straight edges."""
    out = set()
    for k in (0, 1):
        ax = _model_axis({'geom': geom}, k)
        if ax is not None:
            out |= {(ax[0], round((at if ax[1] else -at) / SAME / 2)) for at, _L in what['sized'][k]}
    return out


def _model_axis(place, k):
    basis = view_basis(place)
    if basis is None:
        return None
    vec = basis[1 + k]
    i = max(range(3), key=lambda n: abs(vec[n]))
    return (i, vec[i] > 0) if abs(vec[i]) > 0.9999 else None


def zero_end(view, axis, ext):
    """(place of the 0 line along a view's axis, True when it is the axis's far end). Every view measures from its lower
    left corner; a view from behind from the same edges of the part as its partner (ADR-247)."""
    k = 'uv'.index(axis)
    far = TURNED.get(view) == axis
    return ext[2 * k + (1 if far else 0)], far


def ordinates(parts):
    """{(part_dims id, axis 'u' | 'v'): [{'at', 'name', 'end', 'auto'}]}, `at` in the view's model units, sorted.
    A straight edge seen in two views is given in the one that shows most of it."""
    best = {}
    for el, _view, place, what in parts:
        for k in (0, 1):
            ax = _model_axis(place, k)
            for at, L in what['sized'][k]:
                if ax is not None:
                    key = (ax[0], round((at if ax[1] else -at) / SAME / 2))
                    if L > best.get(key, (0.0, None))[0] * 1.001:
                        best[key] = (L, (el['id'], k))
            for end in el.get('ends') or []:        # the end of an angled face is given in the view that shows its angle (ADR-305)
                if ax is not None:
                    best[(ax[0], round((end[k] if ax[1] else -end[k]) / SAME / 2))] = (math.inf, (el['id'], k))
    out = {}
    for el, _view, place, what in parts:
        ext, basis = place['geom']['extent'], view_basis(place)
        skip = tabled(what) | patterned(what)
        for k in (0, 1):
            ax = _model_axis(place, k)
            rows = [(h['c'][k], 'HOLE') for h in what['holes'] if h['g'] not in skip]
            wide = min(ext[1] - ext[0], ext[3] - ext[2])
            rows += [(b['c'][k], 'BOSS' if 2 * b['r'] < 0.98 * wide else 'CENTER') for b in what['bosses']]
            rows += [(c[k], 'SLOT') for s in what['slots'] for c in s['ends']]
            rows += [(c[k], 'CENTER') for c in what['centers'] if all(abs(c[k] - at) >= SAME * 2 for at, _n in rows)]
            edges = []
            for at, L in what['sized'][k] + [(end[k], math.inf) for end in el.get('ends') or []]:
                if ax is not None:
                    n = round((at if ax[1] else -at) / SAME / 2)
                    owner = next((best[(ax[0], m)][1] for m in (n, n - 1, n + 1) if (ax[0], m) in best), None)
                    if owner is not None and owner != (el['id'], k):
                        continue
                edges.append((L, at))
            edges.sort(reverse=True)
            kept = [ext[2 * k], ext[2 * k + 1]] + [at for at, _n in rows]
            named = [at for _L, at in edges if any(abs(at - at0) < SAME * 2 for at0, _n in rows)]
            sharp = [s[1] for s in (el.get('flat') or {}).get('sizes') or [] if s[0] == k and len(s) > 2]
            kind = lambda at: 'CORNER' if at in sharp else 'EDGE'       # where two faces of a bend would meet (ADR-320)
            rows += [(at, kind(at)) for at in named]
            for _L, at in edges:
                if all(abs(at - o) >= NEAR for o in kept):
                    kept.append(at)
                    rows.append((at, kind(at)))
            axis = 'uv'[k]
            zero, far = zero_end(el['view'], axis, ext)
            for e in el.get('edits') or []:         # sizes the engineer added from Checks, while their edge is there (ADR-248)
                if e.get('added') and e['axis'] == axis:
                    rows += [(at, 'EDGE') for at, _L in what['edges'][k] if abs(abs(at - zero) - e['at']) < SAME * 2
                             and all(abs(at - o) >= SAME * 2 for o, _n in rows)]
            merged = []
            for at, name in sorted(rows, key=lambda r: r[0]):
                if merged and at - merged[-1]['at'] < SAME * 2:
                    if name not in merged[-1]['auto'].split('/'):
                        both = [n for n in ('HOLE', 'SLOT', 'BOSS', 'CENTER', 'CORNER', 'EDGE') if n in merged[-1]['auto'].split('/') + [name]]
                        merged[-1]['auto'] = '/'.join(both)
                else:
                    merged.append({'at': at, 'auto': name})
            if merged or what['holes']:
                last = ext[2 * k] if far else ext[2 * k + 1]
                merged = [m for m in merged if abs(m['at'] - zero) > SAME]
                if not any(abs(m['at'] - last) < SAME for m in merged):
                    merged.append({'at': last, 'auto': 'TOP' if ax == (2, True) else 'END', 'end': True})
                merged = sorted(merged + [{'at': zero, 'auto': '', 'end': True}], key=lambda m: m['at'])
            for m in merged:
                m['value'], m['where'] = abs(m['at'] - zero), along(basis and basis[1 + k], zero, m['at'])
                m['along'] = m['at'] - ext[2 * k]       # from the view's low end, where it is drawn
                edit = edit_of(el, axis, m['value'])
                m['own'] = ownsize.find(el, axis, (m['value'],))
                m['name'] = m['auto'] if edit is None or edit.get('name') is None else edit['name']
                m['hidden'] = bool(edit and edit.get('hidden'))
                m['plain'] = False
            out[(el['id'], axis)] = merged
    # each overall size once, without parentheses: the first far line that gives it (ADR-221)
    flagged, taken = {el['id'] for el, _v, _p, _w in parts if el.get('overall')}, set()
    for key, size in OVERALL.items():
        far = [m for m in out.get(key) or [] if m.get('end') and m['value'] > 0 and not m['hidden']]
        if far and key[0] in flagged and size not in taken:
            taken.add(size)
            for m in far:
                m['plain'] = True
    return out


def edit_of(el, axis, value, tol=0.05):
    """The engineer's own name (or hiding) of the ordinate at this distance, or None."""
    return next((e for e in el.get('edits') or [] if e['axis'] == axis and abs(e['at'] - value) < tol), None)


# The far ordinate line that is an overall size of the part, and the plain overall dimension of sheet 1 it replaces:
# one dimensioning method per drawing (ADR-221, handbuilt-cad DRAWING-RULES 50). In order of preference.
OVERALL = {('pd_front', 'u'): 'ad-w', ('pd_front', 'v'): 'ad-h', ('pd_right', 'u'): 'ad-d',
           ('pd_top', 'u'): 'ad-w', ('pd_top', 'v'): 'ad-d'}


def overall_given(doc):
    """The sheet 1 overall sizes ('ad-w', 'ad-h', 'ad-d') that a far ordinate line of the Dimensions sheet gives."""
    return {OVERALL[key] for key, rows in ordinates(_all_parts(doc)).items()
            if key in OVERALL and any(r.get('plain') and r.get('end') and r['value'] > 0 and not r['hidden'] for r in rows)}


def _row_text(item, units, props=None):
    t = ownsize.worded(item['own'], ownsize.sized(item['own'], 'size', item['value'], units, props, where=item.get('where')))
    if item.get('end') and item['value'] > 0 and not item.get('plain'):
        t = '(%s)' % t          # the overall size is on sheet 1 (or another view's far line): here it is for reference
    return t, item['name']


def _starts(place, what, el, k):
    """start(item) -> (where on the other axis the line of an ordinate starts, True on a centre mark): its feature, of several at that place
    the one farthest from the number (handbuilt-cad DRAWING-RULES 62a). The 0 line and the overall size start at the near end of the part's edge."""
    from .anchors import snap_index
    geom, j, tol = place['geom'], 1 - k, 2 * SAME
    skip, edges = tabled(what) | patterned(what), ordlines.edges_of(geom)
    centres = [h['c'] for h in what['holes'] if h['g'] not in skip] + [b['c'] for b in what['bosses']] + [c for s in what['slots'] for c in s['ends']] + what['centers']
    sharp = [s[2][1] for s in (el.get('flat') or {}).get('sizes') or [] if s[0] == k and len(s) > 2]
    here = lambda rows, at: [p[j] for p in rows if abs(p[k] - at) <= tol]

    def start(item):
        at, end = item['at'], item.get('end')
        mid = [] if end else here(centres, at)
        edge = here(sharp, at) or edges.ends(k, at, tol) if end or not mid or {'EDGE', 'CORNER'} & set(item['auto'].split('/')) else []
        if not mid and not edge:            # a corner between angled edges, else the side of a round
            idx = snap_index(geom)
            edge = here([p for p in idx.points if p[2] == 'vertex'], at) or [r['c'][j] for r in idx.rounds if abs(abs(r['c'][k] - at) - r['r']) <= tol]
        if end:
            return min(edge, default=geom['extent'][2 * j]), False
        return max([(q, False) for q in edge] + [(q, True) for q in mid], default=(geom['extent'][2 * j], False))
    return start


def _draw_row(sh, doc, axis, place, items, what, units, el, pick=True):
    """One view's ordinates along one axis, below (u) or left (v) of it. Returns [(item, text box)]. pick: the editor can pick them."""
    from .flatsheet import spread
    k = 'uv'.index(axis)
    box, s, ext = _view_box(place), place['s'], place['geom']['extent']
    at = box[1 - k] - ORD_OFF
    items = [i for i in items if not i['hidden']]
    if to_features(doc):
        edges, start = ordlines.edges_of(place['geom']), _starts(place, what, el, k)
    else:                           # as it was issued: from the view's own box
        edges, start = ordlines.Edges((), 1.0), lambda _item: (ext[2 * (1 - k)], False)
    turn = lambda a, b: (a, b) if k == 0 else (b, a)
    on = lambda a, b: turn(box[k] + (a - ext[2 * k]) * s, box[1 - k] + (b - ext[2 * (1 - k)]) * s)
    where = [box[k] + i['along'] * s for i in items]
    hits = []
    for item, pos in zip(items, spread(where, ORD_STEP)):
        text = ' '.join(t for t in reversed(_row_text(item, units, doc.properties)) if t)
        wide, half = text_width_mm(text, ORD_H), ORD_STEP / 2
        q, centre = start(item)
        ordlines.draw(sh, on, edges, k, item['at'], q, ext[2 * (1 - k)] - (ORD_OFF - 5.0) / s, s, centre, [turn(pos, at + 1.5), turn(pos, at)])
        sh.txt(*turn(pos, at - 0.8), text, h=ORD_H, rot=90 - 90 * k, ha='right')
        hits.append((item, turn(pos - half, at - 0.8 - wide) + turn(pos + half, at)))
        if pick and item['value'] > 0:
            ownsize.hit(sh, el, axis, (item['value'],), text, hits[-1][1])
    return hits


# ---------------------------------------------------------------- callouts of slots, bosses and radii
def _view_box(place):
    from .anchors import to_sheet
    u0, u1, v0, v1 = place['geom']['extent']
    return to_sheet(place, u0, v0) + to_sheet(place, u1, v1)


def round_notes(what, units, scale=None):
    """[(text, model point, radius drawn there)] for the slots, bosses and corner radii of a view. scale:
    leave out the radii too small to see at it."""
    return [n[:3] for n in _round_notes(what, units, scale)]


def _round_notes(what, units, scale=None, el=None, props=None, basis=None):
    """`round_notes` with (kind, numbers, parts) of each as the engineer's own tolerance finds it, and what el holds on them. basis:
    the view's own, for telling which slot of the model a size is (ADR-295)."""
    out, size = [], {}

    def add(k, p, pts, r, times, words, parts=(('size', 'Size', False),)):
        own = ownsize.find(el, k, p)
        out.append((ownsize.worded(own, times + words(own)), pts, r, (k, p, parts)))
    for s in what['slots']:
        size.setdefault((round(s['w'], 2), round(s['l'], 2)), []).append(s)
    for _key, rows in sorted(size.items()):
        w, l = rows[0]['w'], rows[0]['l']       # the model's own: rounded once, when printed
        add('slot', (w, l), [r['ends'][1] for r in rows], w / 2, _times(rows), lambda own: slot_text(own, w, l, units, props, _slot_places(rows[0], basis)), SLOT_PARTS)
    size = {}
    for b in what['bosses']:
        size.setdefault(round(b['r'], 2), []).append(b)
    for _key, rows in sorted(size.items()):
        r = rows[0]['r']
        add('boss', (r,), [b['c'] for b in rows], r, _times(rows), lambda own: ownsize.sized(own, 'size', 2 * r, units, props, DIA, kind='dia'))
    seen = [g for g in what['radii'] if scale is None or g['r'] * scale >= MIN_ROUND]
    for g in seen[:MAX_ROUNDS]:
        add('radius', (g['r'], float(bool(g['inside']))), g['at'], 0.0, _times(g['at']), lambda own: '%s %s' % (
            ownsize.sized(own, 'size', g['r'], units, props, 'R', kind='rad'), 'INSIDE' if g['inside'] else 'OUTSIDE'))
    return out


SLOT_PARTS = (('size', 'Width', False), ('length', 'Length', False))


def _slot_places(slot, basis):
    """The tests of the two distances of a slot, its width and its length over the ends."""
    (u1, v1), (u2, v2) = slot['ends']
    run = math.hypot(u2 - u1, v2 - v1)
    out = []
    for (du, dv), size in ((((v1 - v2) / run, (u2 - u1) / run), slot['w']), (((u2 - u1) / run, (v2 - v1) / run), slot['l'])):
        mid = slot['c'][0] * du + slot['c'][1] * dv
        out.append(along(basis and [du * r + dv * u for r, u in zip(basis[1], basis[2])], mid - size / 2, mid + size / 2))
    out[0] = either(out[0], in_view(basis, u1, v1), in_view(basis, u2, v2))
    return out


def slot_text(own, w, l, units, props=None, where=(None, None)):
    return 'SLOT %s X %s' % tuple(ownsize.sized(own, part, v, units, props, kind=kind, where=at)
                                  for part, v, kind, at in zip(('size', 'length'), (w, l), ('width', None), where))


def _times(rows):
    return '%dX ' % len(rows) if len(rows) > 1 else ''


def _view_boxes(doc, sheet):
    """The box of every drawn view of a sheet, one with no size on it included."""
    from .anchors import view_place
    places = [view_place(doc, sheet, e) for e in sheet.get('elements') or [] if e.get('type') == 'view']
    return [_view_box(p) for p in places if p is not None]


def _line_boxes(place, circles=True, room=2.0):
    """Thin rectangles over a view's drawn lines (long ones at an angle cut up), so callout text stays off them. A small circle is one
    square with `room` round it; room=None: only its line, the paper inside and beside it stays free, and ellipses and other bent lines
    count too."""
    from .anchors import snap_index, to_sheet
    out, seen = [], set()
    idx = snap_index(place['geom'])
    for e in idx.edges:
        a, b = to_sheet(place, *e['a']), to_sheet(place, *e['b'])
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(L / 6.0)) if min(abs(a[0] - b[0]), abs(a[1] - b[1])) > 0.5 else 1
        for i in range(n):
            p = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            q = (a[0] + (b[0] - a[0]) * (i + 1) / n, a[1] + (b[1] - a[1]) * (i + 1) / n)
            r = tuple(round(v, 1) for v in (min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])))
            if r not in seen:
                seen.add(r)
                out.append(r)
    for r in idx.rounds:
        if r['kind'] == 'circle' and not circles and r['r'] * place['s'] < 8.0:
            continue            # a hole, not a line of the part
        if r['kind'] == 'circle' and room is not None:
            c = to_sheet(place, *r['c'])
            d = r['r'] * place['s'] + room
            if d < 8.0:
                out.append((c[0] - d, c[1] - d, c[0] + d, c[1] + d))
                continue
        if r['kind'] in ('circle', 'arc'):      # small boxes along the curve
            a0, a1 = (0.0, 2 * math.pi) if r['kind'] == 'circle' else (r['a0'], r['a1'])
            n = max(2 if room is not None else 12, int(abs(a1 - a0) * r['r'] * place['s'] / 4.0))
            pts = [to_sheet(place, r['c'][0] + r['r'] * math.cos(a0 + (a1 - a0) * i / n),
                            r['c'][1] + r['r'] * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
            out += [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])) for a, b in zip(pts, pts[1:])]
    if room is None:
        bent = [[to_sheet(place, *p) for p in pts] for pts, _style, _line in idx.curves]
        for r in (r for r in idx.rounds if r['kind'] == 'ellipse'):
            cs, sn = math.cos(r['rot']), math.sin(r['rot'])
            ring = [(r['rx'] * math.cos(math.pi * k / 12), r['ry'] * math.sin(math.pi * k / 12)) for k in range(25)]
            bent.append([to_sheet(place, r['c'][0] + a * cs - b * sn, r['c'][1] + a * sn + b * cs) for a, b in ring])
        out += [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])) for pts in bent for a, b in zip(pts, pts[1:])]
    return out


def _leader_boxes(p, q):
    """Small boxes along a leader, so the next one does not cross it."""
    n = max(1, int(math.dist(p, q) / 3.0))
    pts = [(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(n + 1)]
    return [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])) for a, b in zip(pts, pts[1:])]


def _tips(points, r, place):
    """[(sheet point, True when the text goes right, radius on the sheet)] of the members of a group, the ones nearest
    the view's upper right first."""
    from .anchors import to_sheet
    x0, y0, x1, y1 = _view_box(place)
    mid = ((x0 + x1) / 2, (y0 + y1) / 2)
    pts = sorted((to_sheet(place, *p) for p in points), key=lambda q: mid[0] - q[0] + 0.6 * (mid[1] - q[1]))
    return [(p, p[0] >= mid[0] - 0.01, r * place['s']) for p in pts]


def _place(lines, tips, taken, light, bounds):
    """(tip, (x, y)) of one callout: of the first members of the group, the one whose text and leader cross least."""
    from .autodims import best_text
    best = None
    for i, (tip, right, rad) in enumerate(tips[:TRY]):
        got = best_text(lines, tip, right, taken, bounds, min_dy=min(rad, 20.0) + 4.0, light=light)
        if got and (best is None or got[0] + 5.0 * i < best[0]):
            best = (got[0] + 5.0 * i, tips[i], got[1:])
        if best and best[0] < 60.0:         # near and clear
            break
    return best[1:] if best else (tips[0], (tips[0][0][0] + 10.0, tips[0][0][1] + 10.0))


def _note_at(doc):
    return 14.0, 22.0 + (7.0 if doc.draft else 0.0)


def blocked(doc, sheet, parts=None):
    """(rectangles that callout text and leaders keep off, Grid of view lines, bounds): the first are ordinates, tables, the
    strip and every placed callout; a leader may cross a view line where it must, text never sits on one."""
    from .autodims import Grid
    from .canvas import Sheet
    from .layoutcheck import element_box, keepouts
    from .model import FRAME_MARGIN, _sheet_wh
    parts = _sheet_parts(doc, sheet) if parts is None else parts
    width, height = _sheet_wh(doc, sheet)
    units = shown_units(doc.properties)
    out, light = [r for _n, r in keepouts(doc, sheet, 1, width, height)], []
    ords = ordinates(_all_parts(doc, sheet))
    for el, _view, place, what in parts:
        box = _view_box(place)
        for axis in 'uv':
            row = Sheet()
            hits = _draw_row(row, doc, axis, place, ords[(el['id'], axis)], what, units, el, pick=False)
            out += [b for _item, b in hits]
            if hits:        # the lines from the view to the texts
                out.append((box[0] - ORD_OFF, box[1], box[0] - 0.5, box[3]) if axis == 'v' else
                           (box[0], box[1] - ORD_OFF, box[2], box[1] - 0.5))
                if to_features(doc):            # over the view the words move first (rule 62a)
                    light += ordlines.boxes(row)
        light += _line_boxes(place)
    for part in _tables(doc, sheet, parts):
        out += part['boxes']
        out += [(x, y, x + text_width_mm(tag, h), y + h) for tag, x, y, h in _tag_spots(part)]
    if parts:
        x, y = _note_at(doc)
        out.append((x, y, x + text_width_mm(NOTE, ORD_H), y + ORD_H))
    for el in sheet.get('elements') or []:
        if el.get('type') in ('hole', 'dim', 'text_note', 'balloon', 'note_flag', 'rev_mark'):
            b = element_box(doc, el)
            if b:
                out.append(b)
            if el['type'] == 'hole':
                out += _leader_boxes((float(el['ax']), float(el['ay'])), (float(el['x']), float(el['y'])))
        elif auxview.is_aux(el):
            out += auxview.boxes(doc, sheet, el)
    m = FRAME_MARGIN + 1.0
    return out, Grid(light, _view_boxes(doc, sheet) if beside(doc) else ()), (m, m, width - m, height - m)


_PLACED = {}


def _callouts(doc, sheet, parts):
    """{part_dims id: [(text, tip, (x, y))]}, worked out once per state of the sheet."""
    from .autodims import _text_box
    units = shown_units(doc.properties)
    jobs = [(el['id'], text, pts, r, place, size) for el, _v, place, what in parts
            for text, pts, r, size in _round_notes(what, units, place['s'], el, doc.properties, view_basis(place))]
    if not jobs:
        return {}
    holes = [(e.get('id'), e.get('x'), e.get('y'), len(e.get('extra') or ()), e.get('count')) for e in sheet['elements']
             if e.get('type') not in ('part_dims', 'part_tables', 'view')]
    key = repr((doc.properties.get('units'), doc.properties.get('typed_sizes'), [el.get('own') for el, _v, _p, _w in parts], beside(doc), to_features(doc), doc.draft, holes, [(el, place['cx'], place['cy'], place['s'], id(place['geom']))
                                                                for el, _v, place, _w in parts]))
    if key in _PLACED:
        return _PLACED[key]
    taken, light, bounds = blocked(doc, sheet, parts)
    out = {}
    tips = [_tips(pts, r, place) for _i, _t, pts, r, place, _z in jobs]
    ends = [(t[0][0][0] - 2.5, t[0][0][1] - 2.5, t[0][0][0] + 2.5, t[0][0][1] + 2.5) for t in tips]
    for n, (ident, text, _pts, _r, _at, size) in enumerate(jobs):
        (tip, _right, rad), (x, y) = _place([text], tips[n], taken + ends[:n] + ends[n + 1:], light, bounds)
        taken.append(_text_box([text], x, y, tip[0] <= x))
        taken += _leader_boxes(tip, (x, y))
        L = max(math.hypot(x - tip[0], y - tip[1]), 1e-9)
        tip = (tip[0] + (x - tip[0]) / L * rad, tip[1] + (y - tip[1]) / L * rad)
        out.setdefault(ident, []).append((text, tip, (x, y), size))
    _PLACED.clear()
    _PLACED[key] = out
    return out


# ---------------------------------------------------------------- hole tables
def _table_specs(views, units, letter=0, props=None, el=None):
    """([table], columns, column pitch) for views [(view id, its facts, what it shows, geometry)]: every table with
    its rows cut up into pieces that fit, 'spots' [(column, top)] of the pieces, 'low' its bottom. A row is TAG, X LOC,
    Y LOC and SIZE, the full callout of that hole (ADR-221, handbuilt-cad DRAWING-RULES 52); 'size_w' is the width of
    that column, the same in every table so they line up. letter: how many tag letters the sheet before used. el: the
    sheet's tables item, with the engineer's own tolerances on their cells; 'keys' says which cell is which size."""
    from .flatsheet import ROW_H, _letter
    names = {ident: n.upper() for n, ident in IDENTS.items()}
    out = []
    top, bottom = AREA[3] - 4.0, AREA[1]
    col, y = 0, top
    for ident, facts, what, geom in views:
        groups = sorted(tabled(what))
        if not groups:
            continue
        x0, y0 = (zero_end(ident, axis, geom['extent'])[0] for axis in 'uv')
        basis = view_basis({'geom': geom})
        rows, tags = [], []
        for g in groups:
            t = _letter(letter)
            letter += 1
            hs = sorted((h for h in what['holes'] if h['g'] == g), key=lambda h: (round(h['c'][1], 2), h['c'][0]))
            rec, parts = facts['groups'][g], []
            key = ('size:' + ident, (rec['dia'], rec.get('depth') or 0.0, len(rec.get('steps') or ()) + (0.5 if rec.get('both') else 0.0), (rec.get('thread') or {}).get('major') or 0.0))
            own = ownsize.find(el, *key)
            note = ' '.join(hole_note(rec, units, 1, own, props, parts))
            note = ownsize.worded(own, note)
            for i, h in enumerate(hs, 1):
                tag, cells, at = '%s%d' % (t, i), [], []
                for k, zero in ((0, x0), (1, y0)):
                    at.append(('xy'[k] + ':' + ident, h['c']))
                    mine = ownsize.find(el, *at[-1])
                    cells.append(ownsize.worded(mine, ownsize.sized(mine, 'size', abs(h['c'][k] - zero), units, props, 
                                                 where=along(basis and basis[1 + k], zero, h['c'][k]))))
                rows.append(([tag] + cells + [note], at + [key + (parts,)]))
                tags.append((tag, h['c'], h['r']))
        t = {'view': ident, 'title': 'HOLE TABLE, %s VIEW' % names.get(ident, ''), 'cols': [], 'keys': [], 'spots': [],
             'tags': tags, 'low': 0.0}
        foot = 0.0
        while rows:
            need = ROW_H * (2 + len(rows)) + foot
            fit = int((y - bottom) / ROW_H) - 2
            if need > y - bottom and y < top and (fit < 6 or need <= top - bottom):
                col, y = col + 1, top
                continue
            n = len(rows) if need <= y - bottom else max(1, min(fit, len(rows) - 1))
            t['cols'].append([r for r, _k in rows[:n]])
            t['keys'].append([k for _r, k in rows[:n]])
            t['spots'].append((col, y))
            rows = rows[n:]
            y -= ROW_H * (2 + n)
            if rows:
                col, y = col + 1, top
        t['low'] = y
        y -= foot + 6.0
        out.append(t)
    from .symbols import line_width
    size_w = max([SIZE_MIN] + [line_width(r[3], 2.2) + 3.0 for t in out for rows in t['cols'] for r in rows])
    for t in out:
        t['size_w'] = size_w
    return out, (col + 1 if out else 0), TABLE_W + size_w


def _letters_before(doc, sheet):
    """How many hole tag letters the first dimensions sheet uses, for the tables of the second."""
    first = next((s for s in doc.sheets if s.get('id') == SHEET), None)
    if sheet.get('id') != SHEET2 or first is None:
        return 0
    return sum(len(tabled(what)) for _e, _v, _p, what in _sheet_parts(doc, first))


def _tables(doc, sheet, parts):
    """The hole tables of a sheet as `_table_specs` gives them, placed: 'at' [(x, y)] of the pieces, 'boxes'."""
    from .flatsheet import ROW_H
    out, n_cols, pitch = _table_specs([(el['view'], el, what, place['geom']) for el, _v, place, what in parts],
                                      shown_units(doc.properties), _letters_before(doc, sheet), doc.properties,
                                      next((e for e in sheet.get('elements') or [] if e.get('type') == 'part_tables'), None))
    x0 = AREA[2] - n_cols * pitch + 5.0
    places = {el['view']: place for el, _v, place, _w in parts}
    for t in out:
        t['place'] = places[t['view']]
        t['at'] = [(x0 + c * pitch, y) for c, y in t['spots']]
        t['boxes'] = [(x - 1.0, y - ROW_H * (2 + len(rows)), x + pitch - 4.0, y + 1.0)
                      for (x, y), rows in zip(t['at'], t['cols'])]
    return out


def _tag_spots(table):
    """[(tag, x, y, height)]: each hole's tag beside its rim, off the other holes, tags and view lines; smaller where
    it is crowded."""
    from .anchors import to_sheet
    from .autodims import Grid
    lines = Grid(_line_boxes(table['place'], False))
    s = table['place']['s']
    at = [(tag, to_sheet(table['place'], *c), r * s) for tag, c, r in table['tags']]
    cells = {}

    def add(b):
        for i in range(int(b[0] // 10), int(b[2] // 10) + 1):
            for j in range(int(b[1] // 10), int(b[3] // 10) + 1):
                cells.setdefault((i, j), []).append(b)

    def hits(b):
        near = {q for i in range(int(b[0] // 10), int(b[2] // 10) + 1) for j in range(int(b[1] // 10), int(b[3] // 10) + 1)
                for q in cells.get((i, j), ())}
        return sum(1 for q in near if b[0] < q[2] and q[0] < b[2] and b[1] < q[3] and q[1] < b[3])
    for _t, p, r in at:
        q = 0.7 * r         # the square inside the rim: a tag may sit beside the round
        add((p[0] - q, p[1] - q, p[0] + q, p[1] + q))
    out = []
    for tag, p, r in at:
        best = None
        for h in (2.0, 1.6, 1.3):
            w, d, e = text_width_mm(tag, h), 0.71 * r + 0.4, r + 0.5
            for x, y in ((p[0] + d, p[1] + d), (p[0] - d - w, p[1] + d), (p[0] + d, p[1] - d - h), (p[0] - d - w, p[1] - d - h),
                         (p[0] - w / 2, p[1] + e), (p[0] - w / 2, p[1] - e - h), (p[0] + e, p[1] - h / 2),
                         (p[0] - e - w, p[1] - h / 2)):
                n = hits((x, y, x + w, y + h)) + 0.5 * lines.covers((x, y, x + w, y + h))
                if best is None or n < best[0]:
                    best = (n, x, y, w, h)
            if best[0] == 0:
                break
        _n, x, y, w, h = best
        add((x, y, x + w, y + h))
        out.append((tag, x, y, h))
    return out


def draw_item(sh, doc, sheet, el):
    """One part_dims (a view's ordinates and callouts) or the sheet's part_tables (hole tables and the note)."""
    from .canvas import draw_hole_callout
    from .flatsheet import cell_box, draw_table
    parts = _sheet_parts(doc, sheet)
    units = shown_units(doc.properties)
    if el.get('type') == 'part_tables':
        for t in _tables(doc, sheet, parts):
            for i, ((x, y), rows) in enumerate(zip(t['at'], t['cols'])):
                cols = TABLE_COLS + (t['size_w'],)
                draw_table(sh, x, y, cols, ['TAG', 'X LOC', 'Y LOC', 'SIZE'], rows, title=t['title'] if i == 0 else 'CONTINUED')
                for r, (row, keys) in enumerate(zip(rows, t['keys'][i])):
                    for c, (k, p, *numbers) in enumerate(keys, 1):
                        ownsize.hit(sh, el, k, p, row[c], cell_box(x, y, cols, r, c), *numbers)
            for tag, x, y, h in _tag_spots(t):
                sh.txt(x, y, tag, h=h, ha='left', va='bottom')
        if parts:
            sh.txt(*_note_at(doc), NOTE, h=ORD_H, ha='left', va='bottom')
        return
    mine = next((p for p in parts if p[0] is el), None)
    if mine is None:
        view = next((e for e in sheet['elements'] if e.get('id') == el.get('view') and auxview.is_aux(e)), None)
        if view:
            auxview.draw_rows(sh, view, el, auxview.middle(view), auxview.scale_of(doc, view), units, doc.properties, pick=True)
        return
    _el, _view, place, what = mine
    ords = ordinates(_all_parts(doc, sheet))
    for axis in 'uv':
        _draw_row(sh, doc, axis, place, ords[(el['id'], axis)], what, units, el)
    for k, at, corner in [s for s in (el.get('flat') or {}).get('sizes') or [] if len(s) > 2]:      # the size goes to a sharp corner
        if any(not m['hidden'] and abs(m['at'] - at) < SAME * 2 for m in ords[(el['id'], 'uv'[k])]):
            _draw_corner(sh, place, corner)
    from .autodims import _text_box
    for text, tip, (x, y), (k, p, numbers) in _callouts(doc, sheet, parts).get(el['id'], []):
        ownsize.hit(sh, el, k, p, text, _text_box([text], x, y, tip[0] <= x), numbers)
        draw_hole_callout(sh, {'x': x, 'y': y, 'ax': tip[0], 'ay': tip[1]}, [text])


def _draw_corner(sh, place, corner):
    """The outside faces of a bend run on, thin, a little past the sharp corner they would make (ADR-320)."""
    from .anchors import to_sheet
    a, q, b = (to_sheet(place, *p) for p in corner)
    for e in (a, b):
        far = math.dist(e, q)
        if far > 1e-6:
            f = (far + 1.0) / far
            sh.line(e, (e[0] + (q[0] - e[0]) * f, e[1] + (q[1] - e[1]) * f), 'dim')


def readouts(doc, sheet):
    """The ordinates of a sheet as the editor picks them: [{'id', 'axis', 'at', 'name', 'auto', 'text', 'box',
    'hidden', 'view'}]."""
    from .canvas import Sheet
    parts = _sheet_parts(doc, sheet)
    units = shown_units(doc.properties)
    ords, out = ordinates(_all_parts(doc, sheet)) if parts else {}, []

    def add(el, axis, item, b):
        out.append({'id': el['id'], 'view': el['view'], 'axis': axis, 'at': round(item['value'], 5), 'name': item['name'],
                    'auto': item['auto'], 'text': _row_text(item, units, doc.properties)[0], 'size': ownsize.ident(el, axis, (item['value'],)), 'hidden': item['hidden'],
                    'box': [round(v, 3) for v in b] if b else None})
    for el, _view, place, what in parts:
        for axis in 'uv':
            rows = ords[(el['id'], axis)]
            hits = {id(i): b for i, b in _draw_row(Sheet(), doc, axis, place, rows, what, units, el, pick=False)}
            for item in rows:
                if item['value'] <= 0:
                    continue
                add(el, axis, item, hits.get(id(item)))
    for view in [e for e in sheet.get('elements') or [] if auxview.is_aux(e)]:
        el = auxview.dims_of(sheet, view)
        for axis, item, b in auxview.places(doc, view, el) if el else []:
            add(el, axis, item, b)
    return out


# ---------------------------------------------------------------- build
def _split_sides(facts, geoms):
    """Each hole belongs to one of two opposite views: the one from behind keeps only the holes its partner does not show,
    and the partner no longer counts those as missed. facts, geoms: {view name: ...}; facts change. The two views list the
    model's holes in the same order."""
    for name, other in BEHIND.items():
        if other not in facts:
            continue
        front, back = facts.get(name), facts[other]
        gone = set(shown(geoms[name], front)['missed_at']) if front else set(range(len(back['holes'])))
        gives = gone - set(shown(geoms[other], back)['missed_at'])
        back['holes'] = [h for n, h in enumerate(back['holes']) if n in gives]
        back['rounds'] = []         # its corners and bosses are the partner's
        if front:
            front['holes'] = [h for n, h in enumerate(front['holes']) if n not in gives]


def _drop_doubles(doc):
    """A blind hole called out from behind that now goes through, or now has its equal on the near side, belongs to the front view, which
    calls it out with the others of its size: the callout from behind goes (ADR-290, ADR-309). One the engineer changed stays, and so does the only one there is."""
    from .annotate import TEXT_FIELDS
    parts = {view['id']: (el, what) for el, view, _place, what in _all_parts(doc)}
    calls = [(s, e) for s in dims_sheets(doc) for e in s['elements'] if e.get('type') == 'hole']
    on = lambda e: (e.get('bind') or {}).get('view')
    for name, other in BEHIND.items():
        if IDENTS[name] not in parts or IDENTS[other] not in parts:
            continue
        (front, ours), (back, theirs) = parts[IDENTS[name]], parts[IDENTS[other]]
        for sheet, el in calls:
            rec = el.get('feature') or {}
            if on(el) != IDENTS[other] or not (rec.get('through') or rec.get('both')) or rec.get('angled') or _on_hole(el, theirs['holes']) \
                    or el.get('tol') or any(el.get(k) for k in TEXT_FIELDS):
                continue
            key = _size_key(rec)
            same = [h for h in ours['holes'] if _size_key(front['groups'][h['g']]) == key]
            if same and (key not in (front.get('called') or []) or any(on(e) == IDENTS[name] and _on_hole(e, same) for _s, e in calls)):
                sheet['elements'].remove(el)
                left = {_size_key(back['groups'][h['g']]) for h in theirs['holes']}
                back['called'] = [k for k in back.get('called') or [] if k in left]     # made blind again, it is called out again


def _facts(doc, features, rounds, basis):
    """`view_facts`, with what the flat pattern sheet of a sheet metal part gives noted on them."""
    facts, text = view_facts(features, rounds, basis), letters.in_view(doc.properties, basis)
    return formedpart.mark(doc, dict(facts, letters=text) if text else facts, basis)


def _here(facts):
    """How many holes of a view are sized on its own sheet."""
    return sum(1 for h in facts['holes'] if h[5:] != [2] and not formedpart.on_flat(facts, h))


def _bent_sizes(doc, facts, geoms):
    formedpart.place_sizes(doc, {n: (f, view_basis({'geom': geoms[n]}), geoms[n]) for n, f in facts.items()})


def _sheet_facts(doc, features, rounds):
    """({view name: facts}, {view name: geometry}) of the first sheet's front, top and right views."""
    from .viewsheet import view_geometry
    facts, geoms = {}, {}
    for name, _ident in VIEWS:
        src = next((e for e in doc.sheets[0].get('elements') or [] if e.get('id') == 'v_' + name), None)
        geom = view_geometry(src.get('geom')) if src else None
        basis = view_basis({'geom': geom}) if geom else None
        if basis:
            facts[name], geoms[name] = _facts(doc, features, rounds, basis), geom
    return facts, geoms


def views_behind(doc, step, features, rounds):
    """{'bottom' | 'back' | 'left': geometry key}: the views from behind that show a hole the first sheet's views cannot
    (ADR-244). They are drawn here, from the model; only for a drawing with no dimensions sheet yet."""
    from .engines import small_part_pct
    from .viewsheet import project_display, register_view_geometry, view_geometry
    if any(s.get('id') == SHEET for s in doc.sheets):
        return {}
    facts, geoms = _sheet_facts(doc, features, rounds)
    out = {}
    for name in facts:
        missed = shown(geoms[name], facts[name])['missed_at']
        if not missed:
            continue
        other = BEHIND[name]
        src = next(e for e in doc.sheets[0]['elements'] if e.get('id') == 'v_' + name)
        view = project_display(step, other, src, small_part_pct(doc.properties.get('small_part_pct')))
        key = register_view_geometry('%s:%s' % (str(src['geom']).rsplit(':', 1)[0], other), view)
        geom = view_geometry(key)
        still = shown(geom, _facts(doc, features, rounds, view_basis({'geom': geom})))['missed_at']
        if set(missed) - set(still):
            out[other] = key
    return out


def _count_unseen(doc, features, rounds, have):
    """Keep, for the drawing check, how many holes no view of the sheet gives: those only a direction left off it shows (a changed model),
    and those that direction does not show from their open side. have: {the sheet's view ids: how many holes each gives}."""
    from .viewsheet import view_geometry
    n = 0
    for name, ident in VIEWS:
        src = next((e for e in doc.sheets[0].get('elements') or [] if e.get('id') == 'v_' + name), None)
        geom = view_geometry(src.get('geom')) if src and ident not in have else None
        basis = view_basis({'geom': geom}) if geom else None
        if basis:
            what = shown(geom, _facts(doc, features, rounds, basis))
            n += max(0, len(what['holes']) + what['missed'] - have.get(IDENTS[BEHIND[name]], 0))
    doc.properties.pop('unseen_holes', None)
    if n:
        doc.properties['unseen_holes'] = n


def _dimensioned(what):
    """True when a view has something to size. A bend radius its note gives is not among them (`_bend_called`)."""
    return bool(what['holes'] or what['slots'] or what['bosses'] or what['radii'] or what['sized'][0] or what['sized'][1])


def _frames(sizes, projection, table_w, bare=()):
    """(scale, label, {name: (x, y, w, h)}): the chosen views in projection, each with its own margins, at the
    largest standard scale that fits beside the hole tables. bare: views with no size on them, which need less room."""
    from .viewsheet import STD_SCALES
    x0, y0, x1, y1 = AREA
    x1 -= table_w
    full = {GRID[n] for n in sizes if n not in bare}
    left, under, side, over = {}, {}, {}, {}
    for c, r in (GRID[n] for n in sizes):
        left[c], side[c] = (MARGIN, CALLOUT) if any(g[0] == c for g in full) else (BARE, BARE)
        under[r], over[r] = (MARGIN, ABOVE) if any(g[1] == r for g in full) else (BARE, 0.0)
    for s, label in STD_SCALES:
        last = (s, label) == STD_SCALES[-1]     # nothing smaller to try: draw it anyway, the drawing check says so
        wh = {n: (w * s, h * s) for n, (w, h) in sizes.items()}
        col, row = {}, {}
        for n, (w, h) in wh.items():
            col[GRID[n][0]] = max(col.get(GRID[n][0], 0.0), w)
            row[GRID[n][1]] = max(row.get(GRID[n][1], 0.0), h)
        wide = sum(size + left[c] + side[c] for c, size in col.items())
        tall = sum(size + under[r] + over[r] for r, size in row.items())
        if not last and (wide > x1 - x0 or tall > y1 - y0):
            continue
        cx, x = {}, x0 + max(0.0, (x1 - x0 - wide) / 2)
        for c in sorted(col, reverse=projection == 'first'):
            cx[c] = x + left[c] + col[c] / 2
            x += col[c] + left[c] + side[c]
        cy, y = {}, y0 + max(0.0, (y1 - y0 - tall) / 2)
        for r in sorted(row, reverse=projection == 'first'):
            cy[r] = y + under[r] + row[r] / 2
            y += row[r] + under[r] + over[r]
        return s, label, {n: (cx[GRID[n][0]] - w / 2, cy[GRID[n][1]] - h / 2, w, h) for n, (w, h) in wh.items()}


def build(doc, features, rounds, overall=False, steps=None, behind=None, step=None):
    """Make the dimensions sheet, or bring its facts up to date after a model change. Returns True when the drawing
    has one. The views keep their place, scale and names once they are there; a new hole size gets its callout.
    overall: on a new sheet the far ordinate lines of the front and right views are the part's overall sizes, printed
    without parentheses (ADR-221); sheet 1 then leaves those sizes out (`overall_given`).
    behind: `views_behind`, the views from the other side a new sheet needs. A sheet metal part has its flat pattern sheet first: it gives the holes
    (`formedpart`). step: the model file, to draw the views square to its angled faces from (`auxview`)."""
    from .model import projection_of
    from .viewsheet import projected_link, view_geometry
    next_issue(doc.properties)
    if steps is not None:                       # where the model has a flat face along X, Y, Z (`missing_sizes`)
        doc.properties['model_steps'] = [[int(a), float(c)] for a, c in steps]
    doc.properties.pop('tilted_holes', None)
    if features and features.get('tilted'):
        doc.properties['tilted_holes'] = features['tilted'] - sum(1 for h in features['holes'] if h.get('axis', 'X') is None and formedpart.is_told(doc, h))
    doc.properties.pop('hole_unread', None)
    if features and features.get('unread'):
        doc.properties['hole_unread'] = [[str(a), str(what), str(why), int(n)] for a, what, why, n in features['unread']]
    doc.properties.pop('tilted_radii', None)
    if features and features.get('tilted_radii'):
        doc.properties['tilted_radii'] = [[float(r), bool(inside), int(n)] for r, inside, n in features['tilted_radii']]
    sheets = dims_sheets(doc)
    if sheets:
        if step:
            auxview.follow(doc, step, features)
        names = {ident: n for n, ident in IDENTS.items()}
        facts, geoms = {}, {}
        items = [e for s in sheets for e in s['elements']]
        for el in items:
            if el.get('type') == 'part_dims':
                view = next((v for v in items if v.get('id') == el.get('view') and not v.get('aux')), None)
                basis = view_basis({'geom': view_geometry(view.get('geom'))}) if view and view_geometry(view.get('geom')) else None
                if basis:
                    name = names.get(el['view'], el['id'])
                    facts[name], geoms[name] = _facts(doc, features, rounds, basis), view_geometry(view.get('geom'))
        first, first_geoms = _sheet_facts(doc, features, rounds)
        for name, other in BEHIND.items():          # a view from behind keeps to its own holes when its partner is only on sheet 1
            if other in facts and name not in facts and name in first:
                facts[name], geoms[name] = first[name], first_geoms[name]
        _split_sides(facts, geoms)
        _bent_sizes(doc, facts, geoms)
        for el in items:
            name = names.get(el.get('view'), el.get('id')) if el.get('type') == 'part_dims' else None
            if name in facts:
                el.pop('flat', None)
                el.update(facts[name])
        formedpart.follow(doc)
        _drop_doubles(doc)
        auxview.mark_ends(doc, features)
        for sheet in sheets:
            place_hole_callouts(doc, sheet)
        if step:
            cutview.update(doc, step, features, auxview.place(doc, step, features))
            auxview.clear_callouts(doc)
        _count_unseen(doc, features, rounds, dict(
            {v.get('id'): 0 for v in items}, **{IDENTS[n]: _here(f) for n, f in facts.items() if n in BEHIND.values()}))
        return True
    first = doc.sheets[0]
    chosen, bare = {}, set()
    all_facts, geoms = _sheet_facts(doc, features, rounds)
    for name, key in (behind or {}).items():
        geoms[name] = view_geometry(key)
        all_facts[name] = _facts(doc, features, rounds, view_basis({'geom': geoms[name]}))
    _split_sides(all_facts, geoms)
    _bent_sizes(doc, all_facts, geoms)
    partner = {other: name for name, other in BEHIND.items()}
    parents = auxview.parents(doc, features, {name: view_basis({'geom': geom}) for name, geom in geoms.items()}) if step else set()
    for name, facts in all_facts.items():
        src = next(e for e in first['elements'] if e.get('id') == 'v_' + partner.get(name, name))
        if name in partner:
            src = dict(src, geom=behind[name])
        what = shown(geoms[name], facts, face_places(doc, geoms[name]))
        if _dimensioned(what) or name in parents or (name == 'front' and behind):
            chosen[name] = (IDENTS[name], src, geoms[name], facts, what)
    # a view with no hole or round of its own, whose edges the other views show too, is not shown again
    for n in ('right', 'top', 'front'):
        what = chosen[n][4] if n in chosen else None
        if what and n not in parents and not (what['holes'] or what['slots'] or what['bosses'] or what['radii']):
            other = set().union(*[_edge_keys(c[2], c[4]) for m, c in chosen.items() if m != n])
            if all(any((i, k + d) in other for d in (-1, 0, 1)) for i, k in _edge_keys(chosen[n][2], what)):
                if n == 'front' and behind:     # views carry no names: the front view tells the side a view from behind shows
                    bare.add(n)
                else:
                    del chosen[n]
    _count_unseen(doc, features, rounds, {c[0]: _here(c[3]) for c in chosen.values()})
    if not chosen:
        if step:                    # nothing to size but holes no view can show
            cutview.update(doc, step, features)
        return False
    projection, units = projection_of(doc), shown_units(doc.properties)

    def lay(names, bare):
        """(scale, label, {name: frame}, biggest view on paper in mm) of these views on one sheet."""
        views = [chosen[n] for n in names]
        _specs, n_cols, pitch = _table_specs([(c[0], c[3], c[4], c[2]) for c in views], units, props=doc.properties)
        sizes = {n: (chosen[n][2]['extent'][1] - chosen[n][2]['extent'][0], chosen[n][2]['extent'][3] - chosen[n][2]['extent'][2])
                 for n in names}
        s, label, frames = _frames(sizes, projection, pitch * n_cols, bare)
        return s, label, frames, max(max(f[2:]) for f in frames.values())
    plan = [(SHEET, 'Dimensions', list(chosen), bare, lay(list(chosen), bare))]
    near, rear = [n for n in chosen if n not in partner and n not in bare], [n for n in chosen if n in partner]
    s, _label, _frames_of, big = plan[0][4]
    if near and rear and s < 1 and big < SMALL_MM and lay(near, ())[0] >= 2 * s:
        if 'front' not in chosen:       # nothing of its own to size, but it tells the side the others show
            src = next(e for e in first['elements'] if e.get('id') == 'v_front')
            chosen['front'] = (IDENTS['front'], src, geoms['front'], all_facts['front'], None)
        behind_names = ['front'] + rear
        plan = [(SHEET, 'Dimensions', near, (), lay(near, ())),
                (SHEET2, 'Dimensions, other side', behind_names, {'front'}, None)]
        kept, chosen['front'] = chosen['front'], chosen['front'][:4] + ({'holes': []},)
        plan[1] = plan[1][:4] + (lay(behind_names, {'front'}),)
        chosen['front'] = kept
    made = []
    for ident, title, names, _bare, (_s, label, frames, _big) in plan:
        second = ident == SHEET2
        sheet = {'id': ident, 'name': title, 'size': first.get('size') or 'B', 'scale': label, 'elements': []}
        front = 'd2_front' if second else 'd_front'
        for name in names:
            x, y, w, h = (round(v, 4) for v in frames[name])
            src = chosen[name][1]
            view = {'id': front if name == 'front' else chosen[name][0], 'type': 'view', 'label': name.upper(),
                    'x': x, 'y': y, 'w': w, 'h': h, 'geom': src['geom']}
            view.update({k: src[k] for k in ('style', 'quality') if k in src})
            link = projected_link(name, projection, front) if 'front' in names else None
            if link:
                view['link'] = link
            sheet['elements'].append(view)
        for name in names:
            if second and name == 'front':
                continue
            sheet['elements'].append(dict(chosen[name][3], id='pd_' + name, type='part_dims', view=chosen[name][0]))
            if overall:
                sheet['elements'][-1]['overall'] = True
        sheet['elements'].append({'id': 'pd2_tables' if second else 'pd_tables', 'type': 'part_tables'})
        made.append(sheet)
    doc.sheets[1:1] = made
    auxview.mark_ends(doc, features)
    for sheet in made:
        place_hole_callouts(doc, sheet)
    if step:
        cutview.update(doc, step, features, auxview.place(doc, step, features))
    return True


def place_hole_callouts(doc, sheet):
    """One callout per hole size that is not in a table, in the view that shows it as a circle, on free paper. Sizes
    that already have (or once had) one are left alone, so a callout the engineer deleted stays deleted."""
    from . import anchors as A
    from .annotate import hole_callout_lines
    from .layoutcheck import element_box
    from .smartdim import _hole_callout
    parts = _sheet_parts(doc, sheet)
    taken = light = bounds = None
    for el, view, place, what in parts:
        done = el.setdefault('called', [])
        have = [e for e in sheet['elements'] if e.get('type') == 'hole' and (e.get('bind') or {}).get('view') == view['id']]
        for g in range(len(el['groups'])):
            holes = [h for h in what['holes'] if h['g'] == g]
            rec = el['groups'][g]
            key = _size_key(rec)
            if not holes or g in tabled(what) or key in done:
                continue
            done.append(key)
            if any(_on_hole(e, holes) for e in have):
                continue
            if taken is None:
                taken, light, bounds = blocked(doc, sheet, parts)
            tips = _tips([h['c'] for h in holes], holes[0]['r'], place)
            lines = hole_callout_lines({'feature': rec, 'count': len(holes), 'dia': rec['dia']}, doc.properties)
            more = [PATTERN] if g in patterned(what) else []
            lines = lines + more
            (tip, _right, _rad), (x, y) = _place(lines, tips, taken, light, bounds)
            u, v = A.to_model(place, *tip)
            h = min(holes, key=lambda q: math.dist(q['c'], (u, v)))
            circle = {'kind': 'circle', 'u': h['c'][0], 'v': h['c'][1], 'r': h['r']}
            made = _hole_callout(doc, sheet, place, view, circle, ({'rec': rec}, len(holes)), (x, y), {})
            made = next(e for e in sheet['elements'] if e.get('id') == made['id'])
            if more:
                made['extra'] = more
            box = element_box(doc, made)
            if box:
                taken.append(box)
            taken += _leader_boxes((made['ax'], made['ay']), (x, y))


def _angled_given(doc):
    """How many holes in angled faces have a callout: on the dimensions sheets together, or on one other sheet that gives more."""
    given = {}
    for sheet in doc.sheets:
        where = SHEET if str(sheet.get('id')).startswith(('dims', 'aux')) else sheet.get('id')
        for el in sheet.get('elements') or []:
            rec = el.get('feature') or {}
            if rec.get('angled') and not ((el.get('anchors') or {}).get('a') or {}).get('lost'):
                given[where] = given.get(where, 0) + int(el.get('count') or 1) * (2 if rec.get('both') else 1)
    return max(given.values(), default=0)


def _on_hole(el, holes):
    a = (el.get('anchors') or {}).get('a') or {}
    return any(math.dist((a.get('u', 1e9), a.get('v', 1e9)), h['c']) < 0.05 for h in holes)


def size_for(doc, axis, at, parts=None):
    """{'id', 'axis', 'at'} for `edit` with added: the ordinate that gives the flat face at `at` mm along the model's X, Y or Z
    (axis 0 | 1 | 2), in the Dimensions sheet view with the longest edge of it. None when no such view draws one."""
    best = None
    for el, view, place, what in _all_parts(doc) if parts is None else parts:
        for k in (0, 1):
            ax = _model_axis(place, k)
            if ax is None or ax[0] != axis:
                continue
            for pos, long in what['edges'][k] + what['sized'][k]:
                if abs(pos - (at if ax[1] else -at)) <= STEP_TOL and (best is None or long > best[0]):
                    zero, _far = zero_end(view['id'], 'uv'[k], place['geom']['extent'])
                    best = (long, {'id': el['id'], 'axis': 'uv'[k], 'at': round(abs(pos - zero), 4)})
    return best[1] if best else None


def edit(doc, args):
    """Rename, hide or show one ordinate: id (part_dims), axis, at (distance, or a list of them), name (None restores ours), hidden; added: give an
    edge that has no ordinate one."""
    from .model import find_element
    _sheet, el = find_element(doc, args.get('id'))
    if el is None or el.get('type') != 'part_dims':
        raise ValueError('no dimensions %r' % args.get('id'))
    at, *more = args['at'] if isinstance(args['at'], (list, tuple)) else [args['at']]
    axis, at = args.get('axis'), float(at)
    if axis not in ('u', 'v'):
        raise ValueError("axis must be 'u' or 'v'")
    if more:
        edit(doc, dict(args, at=more))
    old = edit_of(el, axis, at)
    new = dict(old or {'axis': axis, 'at': at})
    if 'name' in args:
        new.pop('name', None)
        if args['name'] is not None:
            from .modelrule import check_words
            new['name'] = check_words(' '.join(str(args['name']).upper().split())[:24])
    if 'hidden' in args:
        new.pop('hidden', None)
        if args['hidden']:
            new['hidden'] = True
    if args.get('added'):
        new['added'] = True
        new.pop('hidden', None)
    el['edits'] = [e for e in el.get('edits') or [] if e is not old]
    if len(new) > 2:
        el['edits'].append(new)
    return {'id': el['id'], 'edits': el['edits']}


STEP_TOL = 0.03      # mm: a face this close to a dimensioned position has its size


def missing_sizes(doc, parts=None):
    """[(axis 0 | 1 | 2, position mm, mm from the low side)]: flat faces of the model along X, Y or Z whose position no
    ordinate line and no dimension tied to the model gives (handbuilt-cad `part.sizes_missing`, DRAWING-RULES 50b).
    Nothing without the Dimensions sheet's ordinates: the check is for an ordinate drawing."""
    from .anchors import view_place
    steps = doc.properties.get('model_steps') or []
    if not steps or not dims_sheets(doc):
        return []
    parts = _all_parts(doc) if parts is None else parts
    cover, low = {0: [], 1: [], 2: []}, {}
    lines = ordinates(parts)
    for el, _view, place, what in parts:
        ext = place['geom']['extent']
        for k in (0, 1):
            ax = _model_axis(place, k)
            if ax is not None:
                low[ax[0]] = float(ext[2 * k] if ax[1] else -ext[2 * k + 1])
                cover[ax[0]] += [r['at'] if ax[1] else -r['at'] for r in lines.get((el['id'], 'uv'[k]), []) if not r['hidden']]
                cover[ax[0]] += [(s['c'][k] + side * s['r']) * (1 if ax[1] else -1) for s in what['slots'] for side in (-1, 1)
                                 if abs(s['ends'][0][k] - s['ends'][1][k]) < 1e-3]      # a slot's note gives both its walls
    for sh in doc.sheets:
        views = {e.get('id'): e for e in sh.get('elements') or [] if e.get('type') == 'view'}
        for el in sh.get('elements') or []:
            view, pts = views.get(el.get('view')), el.get('anchors') or {}
            place = view_place(doc, sh, view) if el.get('type') == 'dim' and view is not None and pts else None
            for k in (0, 1) if place is not None else ():
                ax = _model_axis(place, k)
                if ax is not None:
                    cover[ax[0]] += [float(p['uv'[k]]) * (1 if ax[1] else -1) for p in pts.values()
                                     if isinstance(p, dict) and 'u' in p and 'v' in p]
    if not any(cover.values()):
        return []
    for a in {s[0] for s in steps} - set(low):
        low[a] = min(c for b, c in steps if b == a)
    if formedpart.flat_of(doc):         # the flat pattern gives the blank's own edges, the formed part what bending makes (rule 80)
        missing = [(a, c, c - low[a]) for a, c in formedpart.missing(doc, cover)]
    else:
        missing = [(a, c, c - low[a]) for a, c in steps if not any(abs(c - q) <= STEP_TOL for q in cover[a])]
    return _not_noted(doc, missing, cover) if missing else []


# a distance written in words: 5.0 DEEP, 2.00 IN THICK
_NOTED = re.compile(r'(?<![A-Z0-9.])(\d*\.?\d+) ?(?:MM|IN\.?|")? (?:DEEP|DP|THICK|THK|HIGH|TALL)(?![A-Z])')


def _not_noted(doc, missing, cover):
    """`missing` without the faces a note gives: words such as POCKET 5.0 DEEP, where 5.0 is the distance from that face
    to one that has its size (handbuilt-cad DRAWING-RULES 50b: a note may give a size). A distance that fits more than one
    of the faces says which one of them to nobody, so those stay listed."""
    noted = [float(t) for t in _NOTED.findall(_said(doc))]
    units = shown_units(doc.properties)
    fits = [[m for m in missing if any(abs(float(num(abs(m[1] - q), units)) - t) < 1e-6 for q in cover[m[0]])] for t in noted]
    given = [f[0] for f in fits if len(f) == 1]
    return [m for m in missing if m not in given]


def shows_face(doc, axis, at):
    """(sheet, view) with the longest solid straight line of the flat face at `at` mm along the model's X, Y or Z
    (axis 0 | 1 | 2): the view to put its size in. The Dimensions sheet's own views come first. None: every view shows it
    dashed or not at all."""
    from .anchors import snap_index, view_place
    best = None
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            place = view_place(doc, sheet, el) if el.get('type') == 'view' else None
            for k in (0, 1) if place is not None else ():
                ax = _model_axis(place, k)
                if ax is None or ax[0] != axis:
                    continue
                pos = at if ax[1] else -at
                lines = [(abs(e['b'][1 - k] - e['a'][1 - k]), e) for e in snap_index(place['geom']).edges if e['style'] == 'vis']
                long = max([n for n, e in lines if on_face(e['a'][k], e['b'][k], n, pos)] or [0.0])
                rank = (sheet.get('id') in SHEETS, long)
                if long > STEP_TOL and (best is None or rank > best[0]):
                    best = (rank, sheet, el)
    if best is None:            # a sharp corner or the outside of a bend has no line of its own: the view that gives it (ADR-320)
        for sheet in dims_sheets(doc):
            for _el, view, place, what in _sheet_parts(doc, sheet):
                for ax, sized in ((_model_axis(place, k), what['sized'][k]) for k in (0, 1)):
                    if ax and ax[0] == axis and any(abs(p - (at if ax[1] else -at)) <= STEP_TOL for p, _long in sized):
                        return sheet, view
    return best[1:] if best else None


def face_checks(doc, parts=None):
    """[(text, sheet or None, view or None, `edit` arguments or None)]: flat faces with no size (ADR-222), a line for each side of
    the part and view that shows them best (ADR-234), with the ordinates that would give them (ADR-249)."""
    units, rows, out = shown_units(doc.properties), {}, []
    what = ('an end, face or corner of a bent flange', 'ends, faces or corners of bent flanges') if formedpart.flat_of(doc) else ('a face', 'faces')
    for axis, at, off in missing_sizes(doc, parts):
        where, size = shows_face(doc, axis, at), size_for(doc, axis, at, parts)
        key = (axis, where[1]['id'] if where else None, (size['id'], size['axis']) if size else None)
        rows.setdefault(key, (where, []))[1].append((num(off, units), size))
    for (axis, _view, size), (where, faces) in rows.items():
        one, said = len(faces) == 1, [f[0] for f in faces]
        listed = ', '.join(said if len(said) <= 6 else said[:5] + ['and %d more' % (len(said) - 5)])
        how = 'dimension %s in the %s view on sheet %d' % ('it' if one else 'them', _view_name(where[1]), doc.sheets.index(where[0]) + 1) if where else (
            'no view shows %s with a solid line, so add a section or a detail' % ('it' if one else 'them'))
        out.append(('%s %s from the low %s side %s no size: %s, or write %s depth in a note, like %s DEEP'
                    % (what[0] if one else '%d %s' % (len(faces), what[1]), listed, 'XYZ'[axis], 'has' if one else 'have', how, 'its' if one else 'the',
                       num(5.0, units)),) + (where or (None, None)) + ({'id': size[0], 'axis': size[1], 'at': [f[1]['at'] for f in faces]} if size else None,))
    return out


def _view_name(el):
    return ' '.join(str(el.get('label') or el.get('id')).split()).lower()


def _said(doc):
    """Every text an engineer can write a size in: notes, and the own text of dimensions and hole callouts, in capitals."""
    from .annotate import TEXT_FIELDS
    from .richtext import plain_text
    said = [str(n.get('text') or '') for n in doc.notes]
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'text_note':
                said.append(plain_text(el.get('paras')))
            elif el.get('type') in ('dim', 'hole'):
                said += [str(el.get(k) or '') for k in TEXT_FIELDS]
    return ' ; '.join(said).upper()


def undrawn_radii(doc):
    """[(radius mm, True for an inside corner, how many)]: rounded corners along no X, Y or Z axis, so no front, top or
    right view draws their arc (handbuilt-cad DRAWING-RULES 54), that nothing on the drawing gives: no radius dimension
    of that size (on a view the engineer added along the corner) and no note, callout or dimension text that names it."""
    rows = doc.properties.get('tilted_radii') or []
    if not rows:
        return []
    from .sheetmetal import bend_radii
    units = shown_units(doc.properties)
    given = bend_radii(doc.properties)      # the bend note and table give a bend's inside radius, the sheet the rest (ADR-269)
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'dim' and el.get('measure') == 'radius':
                given += [float(a['r']) for a in (el.get('anchors') or {}).values() if isinstance(a, dict) and a.get('r')]
    named = [float(t) for t in re.findall(r'(?<![A-Z0-9.])R ?(\d*\.?\d+)', _said(doc))]
    out = []
    for r, inside, n in rows:
        text = float(num(r, units, kind='rad'))
        if not any(abs(t - text) < 1e-6 for t in named) and not any(abs(g - r) <= STEP_TOL for g in given):
            out.append((float(r), bool(inside), int(n)))
    return out


def unread_steps(doc):
    """What was found in a hole and its callout does not give: a taper, an undercut, a cone with no bore (handbuilt-cad
    `hole_step_not_called_out`, DRAWING-RULES 21b, 109; ADR-280). The engineer's own note on edges covers a broken edge."""
    from vieweng.holes import BROKEN_EDGE
    rows = doc.properties.get('hole_unread') or []
    said = _said(doc) if rows else ''
    edges = re.search(r'\b(BREAK|DEBUR|CHAMFER)', said)
    return ['%s%s is not called out (%s): add a note with its size' % ('%dX ' % n if n > 1 else '', what, why)
            for _axis, what, why, n in rows if not (edges and why == BROKEN_EDGE)]


def warnings(doc, faces=True):
    """Drawing checks: holes no view shows, names whose distance is gone, tables over a view. faces=False leaves out the
    faces with no size (face_checks), for a caller that lists them with their view."""
    out, missed = [], int(doc.properties.get('unseen_holes') or 0)
    parts = _all_parts(doc)
    missed += sum(what['missed'] for _e, _v, _p, what in parts)
    # a callout the engineer placed on a view they added takes care of its holes
    missed -= sum(int(e.get('count') or 1) for s in doc.sheets for e in s.get('elements') or []
                  if e.get('type') == 'hole' and e.get('view') not in IDENTS.values() and not (e.get('feature') or {}).get('angled'))
    if missed > 0:
        out.append('%d %s not dimensioned: no view on the Dimensions sheet shows %s from the open side. Add a view'
                   % ((missed, 'hole is', 'it') if missed == 1 else (missed, 'holes are', 'them')))
    angled = int(doc.properties.get('tilted_holes') or 0) - _angled_given(doc)
    if angled > 0:
        out.append('%d %s in an angled face %s no callout, because no view on the drawing looks square at %s: add a section along %s, or a note with the size'
                   % ((angled, 'hole', 'has', 'that face', 'it') if angled == 1 else (angled, 'holes', 'have', 'their faces', 'them')))
    out += ['VIEW %s: its viewing arrow has no clear place near the face. Give the sheet a smaller scale, or move what stands there' % c for c in auxview.unclear(doc)]
    out += [{'angle': 'VIEW %s: the angle of its face is nowhere on the drawing. Dimension it in the view with arrow %s',
             'places': 'VIEW %s: nothing says where its holes are. Dimension them in VIEW %s'}[what] % (c, c) for c, what in auxview.unsized(doc)]
    out += ['SECTION %s-%s gives the size of a hole no view shows, not its place: dimension it there and in the view it is cut from' % (c, c) for c in cutview.unplaced(doc)]
    out += unread_steps(doc)
    ords, units = ordinates(parts), shown_units(doc.properties)
    out += [text for text, _sheet, _view, _size in face_checks(doc, parts)] if faces else []
    for r, inside, n in undrawn_radii(doc):
        out.append('%sR%s %s has no view that looks straight at it: add a view square to it, or a note with the radius'
                   % ('%dX ' % n if n > 1 else '', num(r, units, kind='rad'), 'INSIDE' if inside else 'OUTSIDE'))
    for el, _v, _p, _w in parts:
        for e in el.get('edits') or []:
            if not any(abs(i['value'] - e['at']) < 0.05 for i in ords[(el['id'], e['axis'])]):
                out.append('the dimension you %s at %s is gone from the model'
                           % ('named %s' % e['name'] if e.get('name') else 'hid' if e.get('hidden') else 'added', num(e['at'], units)))
    for t, mine in [(t, mine) for sheet in dims_sheets(doc) for mine in [_sheet_parts(doc, sheet)] for t in _tables(doc, sheet, mine)]:
        if any(b[0] < v[2] and v[0] < b[2] and b[1] < v[3] and v[1] < b[3] for b in t['boxes'] for v in
               [_view_box(place) for _e, _v, place, _w in mine]):
            out.append('the hole table of the %s covers a view: move the view or give it a smaller scale'
                       % t['title'].split(', ')[-1].lower())
    return out
