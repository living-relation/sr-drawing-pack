"""Auxiliary views: holes that go into an angled face (ADR-305; handbuilt-cad `drawing/auxview.py`, DRAWING-RULES 21c, 49).

No front, top or right view is parallel to such a face, so none may size its holes. Each angled face with holes gets its own view, square to
the face: VIEW A, projected square off the edge the face shows as in a standard view (the parent), lined up with it, turned with it, at the
parent's scale. Only the face is drawn. It holds the same hole callouts as a straight hole's and the hole places, ordinates from the corner of
the face. The parent gets a viewing arrow A at the face, the angle of the face and an ordinate to its end.

No room lined up: the view moves on the sheet, still turned the same way, then goes down in scale. No room on the sheet: it goes on an
added sheet with a copy of its parent. A hole not square to the face it goes into, or in a round face, gets a view straight into the hole
instead, and nothing but the hole is sized there. Holes in more than ALIKE directions with the same callouts share one view, whose callouts
count them all. What no view can show is listed in Checks; it never goes on the ellipse a standard view shows.

The view is a view element of kind 'auxiliary' with
    aux      {toward, up: its basis in the model; loops: the outlines drawn, in its own model units; level: how far along toward each one lies;
             flat: they are flat faces square to the holes; turn: degrees from level to the face's own edges on the page; parent: the view it
             is projected from, or None; called: the hole sizes it has, or had, a callout for; shared: it stands for other directions too}
    arrow    {view, at: a model point on the face, gap, shaft, lead (sheet mm)}, or None when no place was found
    angle    the id of the dimension with the angle of the face
and a part_dims element 'pd_<view id>' with its hole places. Its lines are kept under its geometry key and drawn again when the model,
the scale or the display changes. Plain Python; only `project` needs the model.
"""
import hashlib
import math

from .features import _dot, hole_key, holes_in_view

LETTERS = 'ABCDEFGHJKLMNPRSTUVWXYZ'     # no I, O, Q: they read as digits
MIN_HOLE = 2.5          # sheet mm: a hole drawn smaller than this cannot be read
ALIKE = 3               # more directions than this with the very same callouts share one view
NAME_ROOM = 12.0        # sheet mm kept free under a view's name, so that it is not read as the name of a view below it
ARROW_ROOM = 20.0       # sheet mm between the face and its view, for the viewing arrow and its letter
FAR_TIP = 8.0           # sheet mm: an arrow tip farther than this from its face is listed in Checks
STEP = 4.0              # how finely free paper is searched
PREFIX = 'aux:'
STANDARD = ((0, -1, 0), (1, 0, 0), (0, 0, 1))    # what the front, right and top views look at


def is_aux(el):
    return el.get('type') == 'view' and bool(el.get('aux'))


def basis_of(el):
    from .project import _frame
    return _frame(el['aux']['toward'], el['aux']['up'])


def _unit(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def page_basis(d, seen_from):
    """((toward, right, up), n, edge_on) of a view that looks at a face facing d, turned as it is when projected square off that face in a view
    with the basis `seen_from`: n is the page direction the face looks in, edge_on True when that view shows the face as one line."""
    toward, right, up = seen_from
    n = (_dot(d, right), _dot(d, up))
    size = math.hypot(*n) or 1.0
    n = (n[0] / size, n[1] / size)
    k = _dot(toward, d)
    deep = _unit([k * a - b for a, b in zip(d, toward)])        # out from the face on the page is away from that view's viewer
    along = (deep[1] * d[2] - deep[2] * d[1], deep[2] * d[0] - deep[0] * d[2], deep[0] * d[1] - deep[1] * d[0])
    return (tuple(d), tuple(n[1] * a + n[0] * b for a, b in zip(along, deep)),
            tuple(-n[0] * a + n[1] * b for a, b in zip(along, deep))), n, abs(k) < 1e-3


# ---------------------------------------------------------------- which holes, from which side
def directions(features, skip=()):
    """[(toward, {index of each hole in the model's list})]: every hole along no axis once, on the side it is best seen from: a blind hole's open
    side; for the through holes of one direction the side with the most counterbores and countersinks, else the upper one."""
    found = []
    for i, rec in enumerate((features or {}).get('holes') or []):
        if not rec.get('rims') or i in skip:
            continue
        same = next((g for g in found if _dot(g[0], rec['dir']) > 1 - 1e-6), None)
        if same is None:
            same = (tuple(rec['dir']), [])
            found.append(same)
        same[1].append((i, rec))
    out = []
    for d, holes in found:
        up = sum(1 if s['hi'] else -1 for _i, rec in holes if rec['through'] for s in rec['steps']) >= 0
        told = {h['index'] for h in holes_in_view(features, _any_basis(d)) if h.get('twin')}        # its equal on the near side gives it: BOTH SIDES
        for side in (True, False):
            mine = {i for i, rec in holes if i not in told and (up if rec['through'] else rec['rims'][1] is not None) == side}
            if mine:
                out.append((d if side else tuple(-c for c in d), mine))
    return out


def _holes(features, basis, which):
    return [h for h in holes_in_view(features, basis) if h['index'] in which]


def _any_basis(d):
    from .project import _frame
    return _frame(d, (0, 0, 1) if abs(d[2]) < 0.7 else (0, math.copysign(1, d[2]), 0))


def _by_size(holes):
    """[[holes of one callout]], the biggest first."""
    out = {}
    for h in holes:
        out.setdefault(h['key'], []).append(h)
    return sorted(out.values(), key=lambda g: -g[0]['r'])


def jobs(features, skip=(), looks=()):
    """[{'toward', 'holes': {index}, 'ways': [every direction it stands for], 'counts': {key: [index]}}]: one for each view. Holes all round a
    part need one view, of the direction a standard view shows best (looks: the ways the ones on the drawing face; none: any), on the side its viewer sees."""
    same, out = {}, []
    for toward, which in directions(features, skip):
        groups = _by_size(_holes(features, _any_basis(toward), which))
        same.setdefault(tuple(sorted(g[0]['key'] for g in groups)), []).append(
            {'toward': toward, 'holes': which, 'ways': [toward], 'counts': {g[0]['key']: [h['index'] for h in g] for g in groups}})
    for rows in same.values():
        if len(rows) > ALIKE:
            one = min(rows, key=lambda row: min(abs(_dot(row['toward'], t)) + (_dot(row['toward'], t) < -1e-3) for t in looks or STANDARD))
            out.append(dict(one, ways=[row['toward'] for row in rows], counts={k: [i for row in rows for i in row['counts'][k]] for k in one['counts']}))
        else:
            out += rows
    return out


def _told(doc, features):
    """The holes the flat pattern sheet sizes."""
    from .formedpart import is_told
    return {i for i, rec in enumerate((features or {}).get('holes') or []) if rec.get('rims') and is_told(doc, rec)}


def shared_count(doc, el, features, key, count):
    """How many holes a callout of view `el` counts: more than the view shows when it stands for other directions too."""
    if not is_aux(el) or not el['aux'].get('shared'):
        return count
    return max([count] + [len(job['counts'].get(key, ())) for job in jobs(features, _told(doc, features))
                          if any(_dot(w, el['aux']['toward']) > 1 - 1e-4 for w in job['ways'])])


def parents(doc, features, views):
    """The names of the standard views these views are projected from. views: {name: basis}."""
    return {min(views, key=lambda n: round(abs(_dot(job['toward'], views[n][0])), 3)) for job in jobs(features, _told(doc, features))} if views else set()


# ---------------------------------------------------------------- what it shows
def _outline(features, basis, holes):
    """(loops, levels, flat) of `aux`: the faces these holes go square into, else a rectangle round them."""
    toward, right, up = basis
    faces = []
    for h in holes:
        rec = features['holes'][h['index']]
        face = (rec.get('face') or [None, None])[1 if _dot(rec['dir'], toward) > 0 else 0]
        if face is None:
            faces = None
            break
        if not any(f is face or f == face for f in faces):
            faces.append(face)
    if faces:
        return [[[round(_dot(p, right), 5), round(_dot(p, up), 5)] for p in f] for f in faces], [round(_dot(f[0], toward), 5) for f in faces], True
    room = [(h['u'], h['v'], 2 * (h.get('rmax') or h['r'])) for h in holes]
    x0, x1 = min(u - r for u, _v, r in room), max(u + r for u, _v, r in room)
    y0, y1 = min(v - r for _u, v, r in room), max(v + r for _u, v, r in room)
    return [[[round(x, 5), round(y, 5)] for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]], [round(_dot(holes[0]['mouth'], toward), 5)], False


def _with_mouths(loop, mouths):
    """An outline that goes round the part of each mouth [u, v, radius] that reaches past the face's edge (ADR-328)."""
    if mouths and sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1])) < 0:
        return _with_mouths(loop[::-1], mouths)[::-1]
    for x, y, r in mouths:
        pts = []
        for a, b in zip(loop, loop[1:] + loop[:1]):         # its points, and where an edge goes into the mouth or out of it
            d, e = (b[0] - a[0], b[1] - a[1]), (a[0] - x, a[1] - y)
            q, h, c = d[0] ** 2 + d[1] ** 2, d[0] * e[0] + d[1] * e[1], e[0] ** 2 + e[1] ** 2 - r * r
            deep = h * h - q * c
            pts.append(a)
            if deep > 1e-9 * q:
                pts += [[a[0] + d[0] * k, a[1] + d[1] * k] for k in ((-h - math.sqrt(deep)) / q, (-h + math.sqrt(deep)) / q) if 1e-6 < k < 1 - 1e-6]
        within = [math.dist(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), (x, y)) < r - 1e-4 for a, b in zip(pts, pts[1:] + pts[:1])]
        if not any(within) or all(within):
            continue
        first, out = next(i for i in range(len(pts)) if within[i - 1] and not within[i]), []
        order = list(range(first, len(pts))) + list(range(first))
        for i in order:
            if not within[i - 1] or not within[i]:
                out.append(pts[i])
            if within[i] and not within[i - 1]:             # round the mouth to where the outline comes out of it again
                end = next(j for j in order[order.index(i):] + order[:1] if not within[j])
                a0, a1 = (math.atan2(p[1] - y, p[0] - x) for p in (pts[i], pts[end]))
                turn = (a1 - a0) % (2 * math.pi)
                out += [[x + r * math.cos(a0 + turn * k / 24), y + r * math.sin(a0 + turn * k / 24)] for k in range(1, 24)]
        loop = out
    return loop


def _spec(features, basis, n, holes, parent, shared):
    loops, levels, flat = _outline(features, basis, holes)
    t = math.degrees(math.atan2(n[1], n[0])) % 90
    past = [c for c in ([round(h['u'], 5), round(h['v'], 5), round(h.get('rmax') or h['r'], 5)] for h in holes) if any(_with_mouths(p, [c]) != p for p in loops)] if flat else []
    return {**({'past': past} if past else {}), 'toward': [round(c, 9) for c in basis[0]], 'up': [round(c, 9) for c in basis[2]], 'loops': loops, 'level': levels, 'flat': flat,
            'turn': round(t - 90 if t > 45 else t, 6), 'parent': parent, 'shared': shared}


def _box(el):
    pts = [p for loop in el['aux']['loops'] for p in loop]
    return min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)


def _world(basis, u, v, level):
    toward, right, up = basis
    return tuple(u * r + v * q + level * t for r, q, t in zip(right, up, toward))


# ---------------------------------------------------------------- its lines
def scale_of(doc, el):
    from .annotate import scale_value
    from .model import find_element, resolved_view, sheet_scale
    sheet, _el = find_element(doc, el.get('id'))
    return float(scale_value(resolved_view(doc, sheet, el).get('scale') or sheet_scale(doc, sheet)) or 1.0)


def signature(doc, el):
    """What the view's lines depend on, as text (sheet2d.detailview.detail_signature)."""
    from .engines import display_of, small_part_pct
    a = el['aux']
    spec = [['%.4f' % c for c in a[k]] for k in ('toward', 'up')] + [['%.3f,%.3f' % tuple(p) for p in loop] for loop in a['loops']] + [['%.3f' % c for c in m] for m in a.get('past') or []]
    return '|'.join(['aux', hashlib.sha1(str(spec).encode()).hexdigest(), '%.6f' % scale_of(doc, el), '%s,%s' % tuple(display_of(el)),
                     str(small_part_pct(doc.properties.get('small_part_pct')))])


def out_of_date(doc, el):
    from .viewsheet import view_geometry
    geom = view_geometry(el.get('geom')) if is_aux(el) else None
    return geom is not None and geom.get('detail_sig') != signature(doc, el)


def due(doc, el):
    from .viewsheet import view_geometry, view_stale
    return is_aux(el) and (view_geometry(el.get('geom')) is None or out_of_date(doc, el) or bool(view_stale(el.get('geom'))))


def _grown(loop, by):
    """The outline a hair bigger, so that its own edges are inside it."""
    n = len(loop)
    way = 1.0 if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1])) > 0 else -1.0
    out = []
    for i, p in enumerate(loop):
        a, b = ((q[0] - o[0], q[1] - o[1]) for o, q in ((loop[i - 1], p), (p, loop[(i + 1) % n])))
        a, b = (_unit((way * v[1], -way * v[0])) for v in (a, b))
        k = by / max(0.2, (1 + a[0] * b[0] + a[1] * b[1]))
        out.append((p[0] + k * (a[0] + b[0]), p[1] + k * (a[1] + b[1])))
    return out


def project(step, doc, el, workers=None):
    """Draw the face from the model at the view's own scale and keep its lines. Returns its geometry key."""
    from vieweng.xq import render_detail
    from .detail import clip_lines
    from .detailview import PAD
    from .engines import display_of, small_part_pct
    from .viewsheet import mark_view_stale, register_view_geometry, view_geometry
    basis, grown = basis_of(el), [_grown(_with_mouths(loop, el['aux'].get('past') or []), 0.03) for loop in el['aux']['loops']]
    u0, u1, v0, v1 = (f(p[k] for loop in grown for p in loop) for k in (0, 1) for f in (min, max))
    key = el['geom'] = el.get('geom') or PREFIX + el['id']
    mark_view_stale(key, 'view redraw')
    style, quality = display_of(el)
    view, _timing = render_detail(step, basis, {'center': ((u0 + u1) / 2, (v0 + v1) / 2), 'ext': ((u1 - u0) * PAD, (v1 - v0) * PAD), 'scale': scale_of(doc, el)},
                                  small_pct=small_part_pct(doc.properties.get('small_part_pct')), style=style, quality=quality, workers=workers)
    lines = [line for loop in grown for line in clip_lines(view.get('lines') or [], {'boundary': 'profile', 'points': loop})]
    register_view_geometry(key, dict(view, name='auxiliary', basis=basis, extent=_box(el), lines=lines,
                                     clip={'boundary': 'profile', 'points': _hull([p for loop in grown for p in loop])}))
    view_geometry(key)['detail_sig'] = signature(doc, el)
    return key


def refresh(doc, step, workers=None):
    """Draw again every one of these views whose lines are missing or out of date. Returns their ids."""
    from .model import DrawingDocument
    if isinstance(doc, dict):
        doc = DrawingDocument.from_dict(doc)
    done = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if due(doc, el):
                project(step, doc, el, workers)
                done.append(el['id'])
    return done


def rim(place, h):
    """The widest circle this view draws whole round the hole; None when it does not show the hole whole."""
    from . import anchors as A
    from .features import rims
    best = None
    for r in A.snap_index(place['geom']).rounds:
        if r['kind'] == 'circle' and (r.get('style') or 'vis') == 'vis' and math.dist(r['c'], (h['u'], h['v'])) < 0.05 \
                and any(abs(x - r['r']) <= max(0.05, 0.03 * r['r']) for x in rims(h['rec'])) and (best is None or r['r'] > best['r']):
            best = r
    return best


# ---------------------------------------------------------------- convex shapes on the paper
def _hull(pts):
    pts = sorted(set((float(p[0]), float(p[1])) for p in pts))
    if len(pts) < 3:
        return pts

    def half(rows):
        out = []
        for p in rows:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(pts) + half(pts[::-1])


def _corners(b, room=0.0):
    x0, y0, x1, y1 = b[0] - room, b[1] - room, b[2] + room, b[3] + room
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _bounds(poly):
    return min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly)


def _meet(a, b):
    """True when two convex shapes overlap (a line is a shape of two points)."""
    for poly in (a, b):
        for p, q in zip(poly, poly[1:] + poly[:1]):
            n = (p[1] - q[1], q[0] - p[0])
            if abs(n[0]) + abs(n[1]) < 1e-9:
                continue
            ra, rb = ([n[0] * c[0] + n[1] * c[1] for c in s] for s in (a, b))
            if max(ra) <= min(rb) + 1e-9 or max(rb) <= min(ra) + 1e-9:
                return False
    if len(a) > 2 and len(b) > 2:
        return True
    return _bounds(a)[0] < _bounds(b)[2] and _bounds(b)[0] < _bounds(a)[2] and _bounds(a)[1] < _bounds(b)[3] and _bounds(b)[1] < _bounds(a)[3]


def _cells(poly, size=5.0):
    """Upright boxes that cover a convex shape."""
    x0, y0, x1, y1 = _bounds(poly)
    nx, ny = max(1, math.ceil((x1 - x0) / size)), max(1, math.ceil((y1 - y0) / size))
    w, h = (x1 - x0) / nx, (y1 - y0) / ny
    boxes = [(x0 + i * w, y0 + j * h, x0 + (i + 1) * w, y0 + (j + 1) * h) for i in range(nx) for j in range(ny)]
    return [b for b in boxes if _meet(_corners(b), poly)]


# ---------------------------------------------------------------- the hole places, along the face's own edges
def _axes(turn):
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return (c, s), (-s, c)


def rows(view, el):
    """{'u' | 'v': the ordinates (partdims.ordinates) of a part_dims element of one of these views}, from the low corner of its face: a hole
    whose middle is past that corner gives its distance on the other side of the 0."""
    from . import ownsize
    from .partdims import SAME, edit_of
    from .units import along as typed_along
    a, out = view['aux'], {}
    pts = [p for loop in a['loops'] for p in loop]
    _toward, right, up = basis_of(view)
    for axis, e in zip('uv', _axes(a['turn'])):
        at = lambda p: p[0] * e[0] + p[1] * e[1]
        zero = min(at(p) for p in pts)
        items = [{'at': zero, 'value': 0.0, 'along': 0.0, 'auto': '', 'name': '', 'end': True, 'own': {}, 'hidden': False, 'plain': True}]
        for q in sorted(at(h) for h in el['holes']):
            if any(abs(q - i['at']) < 2 * SAME for i in items):
                continue
            value = abs(q - zero)
            edit = edit_of(el, axis, value)
            items.append({'at': q, 'value': value, 'along': q - zero, 'auto': 'HOLE', 'own': ownsize.find(el, axis, (value,)), 'plain': True,
                          'name': 'HOLE' if edit is None or edit.get('name') is None else edit['name'], 'hidden': bool(edit and edit.get('hidden')),
                          'where': typed_along([e[0] * r + e[1] * v for r, v in zip(right, up)], zero, q)})
        out[axis] = sorted(items, key=lambda i: i['at']) if len(items) > 1 else []
    return out


def draw_rows(sh, view, el, mid, s, units, props=None, pick=False):
    """Draw the hole places of a view with its middle at `mid` on the sheet at scale s, each line from the farthest hole it places
    (`ordlines`). Returns [(axis, item, text shape)]."""
    from . import ordlines, ownsize
    from .flatsheet import ORD_H, ORD_OFF, ORD_STEP, spread
    from .font import text_width_mm
    from .partdims import SAME, _row_text
    e = _axes(view['aux']['turn'])
    u0, u1, v0, v1 = _box(view)
    c = ((u0 + u1) / 2, (v0 + v1) / 2)
    turned = lambda p: tuple(p[0] * q[0] + p[1] * q[1] for q in e)          # along the face's own edges
    loops, centre = [[turned(p) for p in loop] for loop in view['aux']['loops']], turned(c)
    low = [min((p[k] - centre[k]) * s for loop in loops for p in loop) for k in (0, 1)]
    edges = ordlines.Edges([{'pts': loop, 'closed': True} for loop in loops], max(u1 - u0, v1 - v0))
    turn, hits = view['aux']['turn'], []
    for k, (axis, items) in enumerate(sorted(rows(view, el).items())):
        on = lambda a, b: tuple(mid[i] + (a * e[k][i] + b * e[1 - k][i]) for i in (0, 1))      # a: along the row, b: across it
        items = [i for i in items if not i['hidden']]
        at = low[1 - k] - ORD_OFF
        where = [low[k] + i['along'] * s for i in items]
        for item, pos in zip(items, spread(where, ORD_STEP)):
            text = ' '.join(t for t in reversed(_row_text(item, units, props)) if t)
            wide, half = text_width_mm(text, ORD_H), ORD_STEP / 2
            mine = [h[1 - k] for h in map(turned, el['holes']) if item['value'] > 0 and abs(h[k] - item['at']) < 2 * SAME]
            ordlines.draw(sh, lambda p, q: on((p - centre[k]) * s, (q - centre[1 - k]) * s), edges, k, item['at'],
                          max(mine) if mine else min(p[1 - k] for loop in loops for p in loop if abs(p[k] - item['at']) < 2 * SAME),
                          (at + 5.0) / s + centre[1 - k], s, bool(mine), [on(pos, at + 1.5), on(pos, at)])
            rot, end = turn + (90 if axis == 'u' else 0), 'right'
            if rot > 90 + 1e-6:
                rot, end = rot - 180, 'left'
            sh.txt(*on(pos, at - 0.8), text, h=ORD_H, rot=rot, ha=end)
            shape = [on(pos - half, at - 0.8 - wide), on(pos + half, at - 0.8 - wide), on(pos + half, at), on(pos - half, at)]
            hits.append((axis, item, shape))
            if pick and item['value'] > 0:
                ownsize.hit(sh, el, axis, (item['value'],), text, _bounds(shape))
    return hits


def _row_shapes(view, el, mid, s, units, props):
    """(the texts, the lines from the face to them) of its hole places as convex shapes."""
    from .canvas import Sheet
    sheet, lines = Sheet(), {}
    hits, n = draw_rows(sheet, view, el, mid, s, units, props), 0
    for item in sheet.items:
        if item[0] == 'pl':
            lines.setdefault(hits[n][0], []).extend(item[1])
        else:               # its number ends one ordinate
            n += 1
    return [shape for _axis, _item, shape in hits], [_hull(pts) for pts in lines.values()]


def middle(el):
    return float(el['x']) + float(el['w']) / 2, float(el['y']) + float(el['h']) / 2


def places(doc, view, el):
    """[(axis, item, its text's box on the sheet or None)] of its hole places, for the editor."""
    from .canvas import Sheet
    from .units import shown_units
    boxes_ = {(axis, item['at']): _bounds(shape) for axis, item, shape in draw_rows(Sheet(), view, el, middle(view), scale_of(doc, view),
                                                                                       shown_units(doc.properties), doc.properties)}
    return [(axis, item, boxes_.get((axis, item['at']))) for axis, items in rows(view, el).items() for item in items if item['value'] > 0]


def dims_of(sheet, view):
    return next((e for e in sheet.get('elements') or [] if e.get('type') == 'part_dims' and e.get('view') == view['id']), None)


def shapes(doc, sheet, el):
    """The paper one of these views takes besides its callouts, as convex shapes: the face, its hole places and its name."""
    from .units import shown_units
    s, mid = scale_of(doc, el), middle(el)
    u0, u1, v0, v1 = _box(el)
    at = lambda p: (mid[0] + (p[0] - (u0 + u1) / 2) * s, mid[1] + (p[1] - (v0 + v1) / 2) * s)
    out = [_hull([at(p) for loop in el['aux']['loops'] for p in loop])]
    dims = dims_of(sheet, el)
    if dims:
        texts, lines = _row_shapes(el, dims, mid, s, shown_units(doc.properties), doc.properties)
        out += texts + lines
    under = float(el['y']) - float(el.get('caption_drop') or 0.0)
    return out + [_corners((mid[0] - 12, under - 12, mid[0] + 12, under))]


def boxes(doc, sheet, el):
    """`shapes` as upright boxes, with the viewing arrow of every one of these views that stands on this sheet."""
    return [b for shape in shapes(doc, sheet, el) for b in _cells(shape)] + arrow_boxes(doc, el)


# ---------------------------------------------------------------- placing
def place(doc, step, features, workers=None):
    """Give every hole in an angled face that has no callout yet its view: on the Dimensions sheets, else on an added one. Returns the
    holes a view did not show whole."""
    from .partdims import dims_sheets
    covered = set()
    if not any(h.get('rims') for h in (features or {}).get('holes') or []):
        return covered
    skip, told = _told(doc, features), doc.properties.setdefault('aux_told', [])
    todo, turned = jobs(features, skip, _looks(doc, dims_sheets(doc))), set()
    for job in todo:                # grows: a through hole covered on this side is looked at from its other one
        old = next((e for s in doc.sheets for e in s['elements'] if is_aux(e) and any(_dot(w, e['aux']['toward']) > 1 - 1e-4 for w in job['ways'])), None)
        if old is not None:
            _add_callouts(doc, old, features, job)
            continue
        job = dict(job, counts={k: v for k, v in job['counts'].items() if _told_key(job['toward'], k) not in told})
        job['holes'] = job['holes'] & {i for v in job['counts'].values() for i in v}
        if not job['holes']:        # the engineer deleted its view: it stays deleted
            continue
        hidden = _place_job(doc, dims_sheets(doc), step, features, job, workers)
        covered |= hidden
        told += [_told_key(w, k) for w in job['ways'] for k in job['counts']]
        back = {i for i in hidden if features['holes'][i]['through']} - turned
        if back:
            turned |= back
            way = tuple(-c for c in job['toward'])
            groups = _by_size(_holes(features, _any_basis(way), back))
            todo.append({'toward': way, 'holes': back, 'ways': [way], 'counts': {g[0]['key']: [h['index'] for h in g] for g in groups}})
    return covered


def _told_key(toward, key):
    """A direction and the words of a callout, kept with the drawing: a view the engineer deleted stays deleted."""
    return '%s|%s' % (','.join('%.2f' % (round(c, 2) + 0.0) for c in toward), '|'.join(str(k) for k in key))


def _standard(doc, sheet):
    """[(view element, place, basis)] of the front, top, right views and their opposites on a sheet."""
    from . import anchors as A
    out = []
    for el in sheet['elements']:
        p = A.view_place(doc, sheet, el) if el.get('type') == 'view' and el.get('kind') in (None, 'standard') else None
        b = A.view_basis(p) if p else None
        if b and max(abs(c) for c in b[0]) > 0.9999:
            out.append((el, p, b))
    return out


def _looks(doc, sheets):
    return [b[0] for sheet in sheets for _e, _p, b in _standard(doc, sheet)]


def _place_job(doc, sheets, step, features, job, workers):
    """Draw one view. Returns the holes of the job that it does not show whole."""
    looks = [(abs(_dot(job['toward'], b[0])), sheet, el, p, b) for sheet in sheets for el, p, b in _standard(doc, sheet)]
    if not looks:
        return set()
    _lean, sheet, parent, _p, _b = min(looks, key=lambda row: round(row[0], 3))
    done, hidden = _place_on(doc, sheet, parent, step, features, job, workers)
    if done or hidden >= job['holes']:
        return hidden
    title = parent.get('label') or 'VIEW'
    for sheet in [s for s in doc.sheets if str(s.get('id')).startswith('aux')]:
        for el, _q, _r in _standard(doc, sheet):
            if el.get('label') == title and _place_on(doc, sheet, el, step, features, job, workers)[0]:
                return hidden
    _added_sheet(doc, sheets[0], parent, step, features, job, workers)
    return hidden


def _added_sheet(doc, sheet, parent, step, features, job, workers):
    """A sheet of its own for a view that found no room, with a copy of its parent."""
    from .annotate import scale_value
    from .model import sheet_scale
    from .viewsheet import STD_SCALES, view_geometry
    used = {s.get('id') for s in doc.sheets}
    ident = next(i for i in ['aux'] + ['aux%d' % n for n in range(2, 99)] if i not in used)
    made = {'id': ident, 'name': 'Auxiliary views', 'size': sheet.get('size') or 'B', 'elements': []}
    at = max(i for i, s in enumerate(doc.sheets) if s is sheet or str(s.get('id')).startswith(('dims', 'aux')))
    doc.sheets.insert(at + 1, made)
    first = scale_value(sheet_scale(doc, sheet)) or 1.0
    u0, u1, v0, v1 = view_geometry(parent['geom'])['extent']
    for s, label in STD_SCALES:
        w, h = (u1 - u0) * s, (v1 - v0) * s
        if s > first + 1e-9 or w > 200 or h > 150:
            continue
        el = {'id': '%s_%s' % (ident, str(parent.get('label') or 'view').lower()), 'type': 'view', 'label': parent.get('label'), 'geom': parent['geom'], 'w': round(w, 4), 'h': round(h, 4)}
        el.update({k: parent[k] for k in ('style', 'quality') if k in parent})
        _basis, n, _on = page_basis(job['toward'], _look(doc, parent))
        n = tuple(-c for c in n) if _first_angle(doc) else n
        el['x'], el['y'] = round(215 - n[0] * 80 - w / 2, 4), round(155 - n[1] * 45 - h / 2, 4)
        made.update(scale=label, elements=[el])
        if _place_on(doc, made, el, step, features, job, workers, lower=False)[0]:
            return True
    doc.sheets.remove(made)
    return False


def _look(doc, el):
    from . import anchors as A
    sheet = next(s for s in doc.sheets if any(e is el for e in s['elements']))
    return A.view_basis(A.view_place(doc, sheet, el))


def _first_angle(doc):
    from .model import projection_of
    return projection_of(doc) == 'first'


def _place_on(doc, sheet, parent, step, features, job, workers, lower=True):
    """(True when the view found room on this sheet, the holes it does not show whole). lower: smaller scales than the parent's may be tried."""
    from . import anchors as A
    from .annotate import hole_callout_lines, scale_value
    from .model import sheet_scale
    from .partdims import PATTERN, PATTERN_FROM, _view_box, blocked
    from .smartdim import _center_mark, _hole_callout
    from .units import shown_units
    from .viewsheet import STD_SCALES
    letter = _letter(doc)
    if letter is None:
        return False, set()
    where = A.view_place(doc, sheet, parent)
    basis, n, edge_on = page_basis(job['toward'], A.view_basis(where))
    holes = _holes(features, basis, job['holes'])
    s0 = scale_value(sheet_scale(doc, sheet)) or 1.0
    taken, _light, bounds = blocked(doc, sheet)
    taken = taken + [_view_box(p) for p in (A.view_place(doc, sheet, e) for e in sheet['elements'] if e.get('type') == 'view' and not is_aux(e)) if p]
    el = {'id': 'ax_%s' % letter.lower(), 'type': 'view', 'kind': 'auxiliary', 'letter': letter, 'label': 'VIEW %s' % letter, 'x': 0.0, 'y': 0.0, 'w': 1.0, 'h': 1.0}
    el.update({k: parent[k] for k in ('style', 'quality') if k in parent})
    el['aux'] = _spec(features, basis, n, holes, parent['id'], len(job['ways']) > 1)
    sheet['elements'].append(el)
    project(step, doc, el, workers)
    here = A.view_place(doc, sheet, el)
    seen = [h for h in holes if rim(here, h)]
    hidden = {h['index'] for h in holes} - {h['index'] for h in seen}
    if not seen:
        sheet['elements'].remove(el)
        return False, hidden
    if hidden:          # only the faces of the holes it shows
        el['aux'] = _spec(features, basis, n, seen, parent['id'], len(job['ways']) > 1)
    shown = [(g, len(job['counts'][g[0]['key']]) if len(job['ways']) > 1 else len(g)) for g in _by_size(seen)]
    lines = [hole_callout_lines({'feature': g[0]['rec'], 'count': c, 'dia': g[0]['rec']['dia']}, doc.properties) + ([PATTERN] if len(g) >= PATTERN_FROM else [])
             for g, c in shown]
    dims = {'id': 'pd_' + el['id'], 'type': 'part_dims', 'view': el['id'],
            'holes': [[round(h['u'], 5), round(h['v'], 5)] for g, _c in shown if len(g) < PATTERN_FROM for h in g]} if el['aux']['flat'] else None
    u0, u1, v0, v1 = _box(el)
    face = A.to_sheet(where, *_onto(where, basis, ((u0 + u1) / 2, (v0 + v1) / 2), el['aux']['level'][0]))
    out = tuple(-c for c in n) if _first_angle(doc) else n
    small = 2 * min(h['r'] for h in seen)
    scales = [(s0, None)] + [row for row in STD_SCALES if row[0] < s0 - 1e-9 and lower]
    big = [row for row in scales if row[0] * small >= MIN_HOLE] or [min((r for r in STD_SCALES if r[0] * small >= MIN_HOLE), default=STD_SCALES[0])]
    for s, label in big:
        for side, room in ((1, NAME_ROOM), (-1, NAME_ROOM), (1, 0.0), (-1, 0.0)):
            got = _layout(el, dims, shown, lines, s, side, shown_units(doc.properties), doc.properties, 1 if label else 0, room)
            if got is None:
                continue
            spots, hull, drop = got
            mid = _in_line(hull, face, out, taken + arrow_lane(face, n), bounds) if edge_on else None
            mid = mid or _free(_bounds(hull), taken + arrow_lane(face, n), bounds, (face[0] + 40 * out[0], face[1] + 40 * out[1]))
            if mid is None:
                continue
            el.update({'scale': label} if label else {}, w=round((u1 - u0) * s, 4), h=round((v1 - v0) * s, 4), caption_drop=round(drop, 3))
            el['x'], el['y'] = round(mid[0] - el['w'] / 2, 4), round(mid[1] - el['h'] / 2, 4)
            if due(doc, el):
                project(step, doc, el, workers)
            here = A.view_place(doc, sheet, el)
            if dims:
                sheet['elements'].append(dims)
            for (g, c), text, (h, (dx, dy)) in zip(shown, lines, spots):
                made = _hole_callout(doc, sheet, here, el, A.round_anchor(rim(here, h)), (h, c), (mid[0] + dx, mid[1] + dy), {})
                if text[-1] == PATTERN:
                    next(e for e in sheet['elements'] if e.get('id') == made['id'])['extra'] = [PATTERN]
            for h in seen:
                _center_mark(doc, sheet, here, A.round_anchor(rim(here, h)))
            el['aux']['called'] = ['|'.join(str(k) for k in g[0]['key']) for g, _c in shown]
            if edge_on and el['aux']['flat']:
                _face_angle(doc, sheet, parent, el)
            aim(doc, sheet, parent, el, seen)
            return True, hidden
    sheet['elements'].remove(el)
    return False, hidden


def _letter(doc):
    used = {str(e.get('letter') or '').upper() for s in doc.sheets for e in s.get('elements') or [] if e.get('type') == 'view'}
    return next((c for c in LETTERS if c not in used), None)


def _onto(where, basis, uv, level):
    """A point of one of these views on another view, in that view's model units."""
    from . import anchors as A
    p, other = _world(basis, uv[0], uv[1], level), A.view_basis(where)
    return _dot(p, other[1]), _dot(p, other[2])


def arrow_lane(face, n):
    """Paper kept free in front of the face for its viewing arrow."""
    a, b = face, (face[0] + n[0] * ARROW_ROOM, face[1] + n[1] * ARROW_ROOM)
    w = (-n[1] * 5, n[0] * 5)
    return _cells(_hull([(p[0] + k * w[0], p[1] + k * w[1]) for p in (a, b) for k in (1, -1)]))


OFFSETS = {side: sorted((math.hypot(dx, dy) + 10 * (k != side) + 0.3 * abs(dy), k, dx, dy) for k in (1, -1) for dx in range(8, 130, 4)
                        for dy in range(-60, 61, 5)) for side in (1, -1)}


def _spot(lines, p, side, full, words, every, under=None):
    """(cost, place, its box) of the callout of the hole at p: off every shape of `full`, its leader over none of `words` and through no
    other hole [(middle, radius)] of `every`; or None when nothing costs less than `under`."""
    from .autodims import _text_box
    near = [(q[0] - p[0], q[1] - p[1], r) for q, r in every if math.dist(q, p) > 1e-6]
    for cost, k, dx, dy in OFFSETS[side]:
        if under is not None and cost >= under:
            return None
        spot, run = (p[0] + k * dx, p[1] + dy), math.hypot(dx, dy)
        e = (k * dx / run, dy / run)
        if any(-r < x * e[0] + y * e[1] < run + r and abs(y * e[0] - x * e[1]) < r + 1.0 for x, y, r in near):
            continue
        box = _corners(_text_box(lines, spot[0], spot[1], k > 0), 1.0)
        if not any(_meet(box, q) for q in full) and not any(_meet([p, spot], q) for q in words):
            return cost, spot, box
    return None


def _layout(el, dims, shown, lines, s, side, units, props, scale_lines, room=0.0):
    """([(hole, its callout's place)], the hull of all it takes, how far its name goes down), round the view's middle at (0, 0). None when a
    callout finds no place where its leader crosses no other hole and no text."""
    from .partdims import TRY
    u0, u1, v0, v1 = _box(el)
    c = ((u0 + u1) / 2, (v0 + v1) / 2)
    at = lambda u, v: ((u - c[0]) * s, (v - c[1]) * s)
    face = _hull([at(*p) for loop in el['aux']['loops'] for p in loop])
    texts, runs = _row_shapes(el, dims, (0.0, 0.0), s, units, props) if dims else ([], [])
    every = [(at(h['u'], h['v']), (h.get('rmax') or h['r']) * s) for g, _n in shown for h in g]
    out, words, full = {}, list(texts), [face] + texts + runs
    for i in sorted(range(len(shown)), key=lambda i: -max(h['v'] for h in shown[i][0])):
        best = None
        for h in shown[i][0][:TRY]:
            got = _spot(lines[i], at(h['u'], h['v']), side, full, words, every, best and best[0])
            if got:
                best = (got[0], h) + got[1:]
        if best is None:
            return None
        out[i] = best[1:3]
        words.append(best[3])
        full.append(best[3])
    under = min(p[1] for q in full for p in q)
    drop = max(0.0, -(v1 - v0) / 2 * s - under)
    name = _corners((-12, under - 8 - 4.2 * scale_lines - room, 12, under))
    hull = _hull([p for q in full + [name] for p in q])
    mid = (sum(p[0] for p in hull) / len(hull), sum(p[1] for p in hull) / len(hull))
    grow = lambda p: (p[0] + 2 * (p[0] - mid[0]) / (math.dist(p, mid) or 1), p[1] + 2 * (p[1] - mid[1]) / (math.dist(p, mid) or 1))
    return [out[i] for i in range(len(shown))], [grow(p) for p in hull], drop


def _in_line(hull, face, out, taken, bounds):
    """The nearest middle straight out from the face where the view and its texts are clear, or None."""
    near = ARROW_ROOM - min(p[0] * out[0] + p[1] * out[1] for p in hull)
    k = near
    while k < near + 260:
        c = (face[0] + out[0] * k, face[1] + out[1] * k)
        k += 3.0
        b = _bounds(hull)
        b = (b[0] + c[0], b[1] + c[1], b[2] + c[0], b[3] + c[1])
        if b[0] < bounds[0] or b[1] < bounds[1] or b[2] > bounds[2] or b[3] > bounds[3]:
            continue
        here = [(p[0] + c[0], p[1] + c[1]) for p in hull]
        if not any(b[0] < r[2] and r[0] < b[2] and b[1] < r[3] and r[1] < b[3] and _meet(here, _corners(r)) for r in taken):
            return c
    return None


def _free(box, taken, bounds, near):
    """The middle nearest `near` where the upright box is clear of everything taken, or None."""
    nx, ny = int((bounds[2] - bounds[0]) / STEP), int((bounds[3] - bounds[1]) / STEP)
    if box[2] - box[0] > nx * STEP or box[3] - box[1] > ny * STEP:
        return None
    full = [[0] * (nx + 1) for _j in range(ny + 1)]         # how many cells left of and under this corner are taken
    cells = [bytearray(nx) for _j in range(ny)]
    for r in taken:
        i0, i1 = max(0, int((r[0] - bounds[0]) / STEP)), min(nx - 1, int((r[2] - bounds[0]) / STEP))
        for j in range(max(0, int((r[1] - bounds[1]) / STEP)), min(ny - 1, int((r[3] - bounds[1]) / STEP)) + 1):
            for i in range(i0, i1 + 1):
                cells[j][i] = 1
    for j in range(ny):
        run = 0
        for i in range(nx):
            run += cells[j][i]
            full[j + 1][i + 1] = full[j][i + 1] + run
    w, h = math.ceil((box[2] - box[0]) / STEP), math.ceil((box[3] - box[1]) / STEP)
    best = None
    for j in range(ny - h + 1):
        for i in range(nx - w + 1):
            if full[j + h][i + w] - full[j][i + w] - full[j + h][i] + full[j][i] == 0:
                c = (bounds[0] + i * STEP - box[0], bounds[1] + j * STEP - box[1])
                far = math.dist((c[0] + (box[0] + box[2]) / 2, c[1] + (box[1] + box[3]) / 2), near)
                if best is None or far < best[0]:
                    best = (far, c)
    return best and best[1]


def clear_callouts(doc):
    """After a view went along with its changed face (`follow`): a callout that now lies on a text, a line or the face, or whose leader runs over
    a text or another hole, goes to the nearest clear place. The others stay where they are."""
    from . import anchors as A
    from .annotate import hole_callout_lines
    from .autodims import _text_box
    from .partdims import blocked
    from .units import shown_units
    for sheet in doc.sheets:
        for view in [e for e in sheet['elements'] if is_aux(e) and e['aux'].pop('went', None)]:
            here, dims = A.view_place(doc, sheet, view), dims_of(sheet, view)
            if here is None:
                continue
            rows_ = _row_shapes(view, dims, middle(view), here['s'], shown_units(doc.properties), doc.properties)[0] if dims else []
            every = [(A.to_sheet(here, *r['c']), r['r'] * here['s']) for r in A.snap_index(here['geom']).rounds if r['kind'] == 'circle']
            for el in [e for e in sheet['elements'] if e.get('type') == 'hole' and (e.get('bind') or {}).get('view') == view['id']]:
                a = (el.get('anchors') or {}).get('a') or {}
                if a.get('lost') or 'u' not in a:
                    continue
                at = sheet['elements'].index(el)
                sheet['elements'].remove(el)
                taken, _light, bounds = blocked(doc, sheet)
                sheet['elements'].insert(at, el)
                (x0, y0, x1, y1), p = bounds, A.to_sheet(here, a['u'], a['v'])
                full = [_corners(r) for r in taken] + shapes(doc, sheet, view) + [_corners(r) for r in (
                    (x0 - 99, y0 - 99, x1 + 99, y0), (x0 - 99, y1, x1 + 99, y1 + 99), (x0 - 99, y0 - 99, x0, y1 + 99), (x1, y0 - 99, x1 + 99, y1 + 99))]
                words = rows_ + [_corners(_text_box(hole_callout_lines(e, doc.properties), float(e['x']), float(e['y']), float(e['ax']) <= float(e['x'])))
                                 for e in sheet['elements'] if e.get('type') == 'hole' and e is not el]
                lines, others = hole_callout_lines(el, doc.properties), [(q, r) for q, r in every if math.dist(q, p) > 0.05]
                now = (float(el['x']), float(el['y']))
                box = _corners(_text_box(lines, now[0], now[1], float(el['ax']) <= now[0]))
                if not any(_meet(box, q) for q in full) and not any(_meet([p, now], q) for q in words) \
                        and not any(_far(q, p, now) < r for q, r in others):
                    continue
                got = min((g for g in (_spot(lines, p, side, full, words, others) for side in (1, -1)) if g), default=None, key=lambda g: g[0])
                if got:
                    el['x'], el['y'] = (round(c, 4) for c in got[1])
                    A._write(el, here, here)
            low = [p[1] for shape in rows_ for p in shape] + [_text_box(hole_callout_lines(e, doc.properties), float(e['x']), float(e['y']), float(e['ax']) <= float(e['x']))[1]
                                                              for e in sheet['elements'] if e.get('type') == 'hole' and (e.get('bind') or {}).get('view') == view['id']]
            view['caption_drop'] = round(max(0.0, float(view['y']) - min(low, default=float(view['y']))), 3)       # its name below all of them, as `_layout` puts it


def _far(q, a, b):
    """How far a point is from the line a - b."""
    from .anchors import _seg_distance
    return _seg_distance(a, b, *q)[0]


def _add_callouts(doc, el, features, job):
    """A size the changed model brought to a view that is there already gets its callout, on free paper beside it."""
    from . import anchors as A
    from .annotate import hole_callout_lines
    from .partdims import _on_hole, _place, _tips, blocked
    from .smartdim import _center_mark, _hole_callout
    sheet = next(s for s in doc.sheets if any(e is el for e in s['elements']))
    here = A.view_place(doc, sheet, el)
    if here is None:
        return
    holes = [h for h in _holes(features, A.view_basis(here), job['holes']) if rim(here, h)]
    for g in _by_size(holes):
        key = '|'.join(str(k) for k in g[0]['key'])
        have = [e for e in sheet['elements'] if e.get('type') == 'hole' and (e.get('bind') or {}).get('view') == el['id']]
        if key in el['aux'].setdefault('called', []):
            continue
        el['aux']['called'].append(key)
        if any(_on_hole(e, [{'c': (h['u'], h['v'])} for h in g]) for e in have):
            continue
        count = len(job['counts'][g[0]['key']]) if len(job['ways']) > 1 else len(g)
        lines = hole_callout_lines({'feature': g[0]['rec'], 'count': count, 'dia': g[0]['rec']['dia']}, doc.properties)
        taken, light, bounds = blocked(doc, sheet)
        (tip, _right, _rad), spot = _place(lines, _tips([(h['u'], h['v']) for h in g], g[0]['r'], here), taken, light, bounds)
        h = min(g, key=lambda q: math.dist((q['u'], q['v']), A.to_model(here, *tip)))
        _hole_callout(doc, sheet, here, el, A.round_anchor(rim(here, h)), (h, count), spot, {})
        for h in g:
            _center_mark(doc, sheet, here, A.round_anchor(rim(here, h)))


# ---------------------------------------------------------------- what the parent view gets
def _edge(where, el):
    """The two ends of the face in its parent view, where it is one line, in that view's model units."""
    basis, a = basis_of(el), el['aux']
    pts = [_onto(where, basis, p, level) for loop, level in zip(a['loops'][:1], a['level'][:1]) for p in loop]
    from . import anchors as A
    other = A.view_basis(where)
    t = (-_dot(a['toward'], other[2]), _dot(a['toward'], other[1]))
    along = lambda p: p[0] * t[0] + p[1] * t[1]
    return min(pts, key=along), max(pts, key=along)


def _angle_deg(where, el):
    """(degrees between the face and the nearer axis of its parent view, that axis: 0 across, 1 up, the way the face runs), None when it is no line there."""
    a, b = _edge(where, el)
    size = math.dist(a, b)
    if size < 1e-3:
        return None
    t = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
    k = 0 if abs(t[0]) >= abs(t[1]) else 1
    return math.degrees(math.acos(min(1.0, abs(t[k])))), k, t


def _angle_given(doc, sheets, deg, view=None):
    """True when an angle dimension of these sheets (on view id `view`) says `deg`, from either axis."""
    from . import anchors as A
    for sheet in sheets:
        for e in sheet['elements']:
            if e.get('type') == 'dim' and e.get('measure') == 'angle' and (view is None or (e.get('bind') or {}).get('view') == view):
                d = A.measure(doc, sheet, e)
                if d is not None and min(abs(d % 90 - deg), abs(90 - d % 90 - deg)) < 0.1:
                    return True
    return False


def _face_angle(doc, sheet, parent, el):
    """Dimension the angle between the face and the view's nearer axis in the parent view, against the nearest straight edge along that axis. A view
    that has this angle already gets no second one."""
    from . import anchors as A
    from .draftcheck import _inside, on_part
    from .model import alloc_id
    from .partdims import blocked
    from .smartdim import _angle
    where = A.view_place(doc, sheet, parent)
    found = _angle_deg(where, el)
    if found is None or _angle_given(doc, [sheet], found[0], parent['id']):
        return
    _deg, k, t = found          # the nearer axis: across or up
    a = _edge(where, el)[0]
    edges = [q for q in A.snap_index(where['geom']).edges if q['style'] == 'vis' and not q.get('curved')]
    off = lambda p: (p[0] - a[0]) * t[1] - (p[1] - a[1]) * t[0]
    along = [q for q in edges if math.dist(q['a'], q['b']) > 0.1 and abs(off(q['a']) - off(q['b'])) < 0.03]     # a view's lines can be 0.02 mm off the model
    mine = [q for q in along if abs(off(q['a'])) < 0.03]
    flat = [q for q in edges if abs(q['a'][1 - k] - q['b'][1 - k]) < min(0.03, 0.02 * abs(q['a'][k] - q['b'][k])) and abs(q['a'][k] - q['b'][k]) > 0.1]
    if not mine or not flat:
        return
    longest = lambda these: max(these, key=lambda q: math.dist(q['a'], q['b']))
    taken, best = blocked(doc, sheet)[0], None
    lines = [longest(mine)] + ([longest(rest)] if (rest := [q for q in along if q not in mine]) else [])     # the far side of a flange: the same angle
    for m, q in ((m, q) for m in lines for q in flat):
        run = (q['a'][1 - k] - m['a'][1 - k]) / t[1 - k]       # where the two lines cross
        cross = (m['a'][0] + t[0] * run, m['a'][1] + t[1] * run)
        lo, hi = sorted((q['a'][k], q['b'][k]))
        away = (min(math.dist(cross, p) for p in (m['a'], m['b'])) + max(0.0, lo - cross[k], cross[k] - hi)) * where['s'] + 10 * (m is not lines[0])
        if best and away > best[0] + 15:
            continue
        c = A.to_sheet(where, *cross)
        for way in (1, -1):         # the two sides that hold the sharp angle
            side = [way * t[0] * math.copysign(1, t[k]), way * t[1] * math.copysign(1, t[k])]
            mid = [side[i] + way * (i == k) for i in (0, 1)]
            n = math.hypot(*mid)
            near = [.85 * side[i] + .15 * mid[i] / n for i in (0, 1)]
            for r in (12.0, 16.0, 20.0, 26.0, 32.0, 40.0):
                p = (c[0] + mid[0] / n * r, c[1] + mid[1] / n * r)
                q_ = (p[0] + mid[0] / n * 5, p[1] + mid[1] / n * 3)
                box = (q_[0] - 5, q_[1] - 2, q_[0] + 5, q_[1] + 2)
                cost = away + r + 100 * sum(box[0] < o[2] and o[0] < box[2] and box[1] < o[3] and o[1] < box[3] for o in taken) + 40 * on_part(where, box)
                cost += 15 * _inside(where, c[0] + near[0] * r, c[1] + near[1] * r)      # the arc runs over the part to its line
                if best is None or cost < best[0]:
                    best = (cost, m, q, p)
    if best is None:
        return
    hit = lambda q: {'u': (q['a'][0] + q['b'][0]) / 2, 'v': (q['a'][1] + q['b'][1]) / 2, 'kind': 'edge', 'a': list(q['a']), 'b': list(q['b']), 't': 0.5, 'style': 'vis'}
    el['angle'] = _angle(doc, sheet, where, {'id': alloc_id(doc, 'dim'), 'view': parent['id']}, hit(best[1]), hit(best[2]), best[3], {})['id']


def mark_ends(doc, features):
    """Note on the Dimensions sheets' views where an angled face with holes ends: the angle alone does not say where the face starts. Of its two
    ends the one on the part's outer edge gets an ordinate, so that one new ordinate does it (partdims.ordinates)."""
    from .partdims import dims_sheets
    looks = [(s, el, p, b) for s in dims_sheets(doc) for el, p, b in _standard(doc, s)]
    ends, told = {}, doc.properties.get('aux_told') or []
    for job in jobs(features, _told(doc, features)) if looks else []:
        _s, view, where, seen_from = min(looks, key=lambda row: round(abs(_dot(job['toward'], row[3][0])), 3))
        basis, n, edge_on = page_basis(job['toward'], seen_from)
        el = {'aux': _spec(features, basis, n, _holes(features, basis, job['holes']), view['id'], False)}
        there = any(is_aux(e) and any(_dot(w, e['aux']['toward']) > 1 - 1e-4 for w in job['ways']) for s in doc.sheets for e in s['elements'])
        if not edge_on or not el['aux']['flat'] or not there and any(_told_key(job['toward'], k) in told for k in job['counts']):
            continue
        x = where['geom']['extent']
        outer = lambda p: (min(abs(p[1] - x[2]), abs(p[1] - x[3])) < 0.01, min(abs(p[0] - x[0]), abs(p[0] - x[1])) < 0.01, -p[0])
        end = [round(c, 5) for c in max(_edge(where, el), key=outer)]
        if end not in ends.setdefault(view['id'], []):
            ends[view['id']].append(end)
    for sheet in dims_sheets(doc):
        for el in sheet['elements']:
            if el.get('type') == 'part_dims':
                el.pop('ends', None)
                if el.get('view') in ends:
                    el['ends'] = ends[el['view']]


# ---------------------------------------------------------------- the viewing arrow
def arrow(doc, el):
    """(view id, tip, tail, letter spot) on the sheet of the viewing arrow, or None: it follows its parent view."""
    from . import anchors as A
    look = el.get('arrow')
    hit = A.views_of(doc).get(look['view']) if look else None
    where = A.view_place(doc, hit[0], hit[1]) if hit else None
    basis = A.view_basis(where) if where else None
    return None if basis is None else (look['view'],) + _arrow_at(where, basis, el['aux']['toward'], look)


def _arrow_at(where, basis, toward, look):
    from . import anchors as A
    n = (_dot(toward, basis[1]), _dot(toward, basis[2]))
    size = math.hypot(*n) or 1.0
    p = A.to_sheet(where, _dot(look['at'], basis[1]), _dot(look['at'], basis[2]))
    return tuple((p[0] + n[0] / size * g, p[1] + n[1] / size * g) for g in (look['gap'], look['gap'] + look['shaft'], look['gap'] + look['shaft'] + look['lead']))


def _arrow_boxes(tip, tail, at):
    out = [(at[0] - 2.5, at[1] - 3.0, at[0] + 2.5, at[1] + 3.0)]
    for k in range(4):
        a, b = [(tip[0] + (tail[0] - tip[0]) * q / 4, tip[1] + (tail[1] - tip[1]) * q / 4) for q in (k, k + 1)]
        out.append((min(a[0], b[0]) - 0.5, min(a[1], b[1]) - 0.5, max(a[0], b[0]) + 0.5, max(a[1], b[1]) + 0.5))
    return out


def arrow_boxes(doc, el):
    """The room a viewing arrow takes on the sheet: its letter, then four pieces of its shaft."""
    got = arrow(doc, el)
    return _arrow_boxes(*got[1:]) if got else []


def draw_marks(doc, sheet, canvas):
    """The viewing arrows on this sheet."""
    from .canvas import leader
    ids = {e.get('id') for e in sheet.get('elements') or []}
    for other in doc.sheets:
        for el in other.get('elements') or []:
            got = arrow(doc, el) if is_aux(el) else None
            if got and got[0] in ids:
                leader(canvas, [got[1], got[2]])
                canvas.txt(*got[3], el.get('letter') or '?', h=4.5, bold=True, ha='center', va='center')


def aim(doc, sheet, parent, el, holes):
    """Put the viewing arrow on the parent view, square to the face and close to it: its letter off everything drawn, its shaft off the part's lines.
    What cannot be had everywhere costs, and the cheapest place wins: a letter over a line is the last resort."""
    from . import anchors as A
    from .partdims import _line_boxes, _view_box, blocked
    el['arrow'] = None
    taken, _light, bounds = blocked(doc, sheet)
    basis, a = basis_of(el), el['aux']
    views = [(e, A.view_place(doc, sheet, e)) for e in sheet['elements'] if e.get('type') == 'view' and not is_aux(e)]
    where = next(p for e, p in views if e['id'] == parent['id'])
    look_from = A.view_basis(where)
    if a['flat']:       # along the edge the face shows as
        loop, level = max(zip(a['loops'], a['level']), key=lambda row: abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(row[0], row[0][1:] + row[0][:1]))))
        ends = [_onto(where, basis, p, level) for p in loop]
        t = (-_dot(a['toward'], look_from[2]), _dot(a['toward'], look_from[1]))
        i, j = (f(range(len(ends)), key=lambda k: ends[k][0] * t[0] + ends[k][1] * t[1]) for f in (min, max))
        points = [_world(basis, *(p + (q - p) * k for p, q in zip(loop[i], loop[j])), level) for k in (0.5, 0.35, 0.65, 0.2, 0.8, 0.08, 0.92)]
    else:
        points = list(dict.fromkeys(tuple(h['mouth']) for h in holes))
    lines = [b for _e, p in views if p for b in _line_boxes(p, room=None)]
    frames = [_view_box(p) for e, p in views if p and e['id'] != parent['id']]
    hits = lambda b, rects: sum(b[0] < r[2] and r[0] < b[2] and b[1] < r[3] and r[1] < b[3] for r in rects)
    best = None
    for lead in (4.0, 5.0, 6.0):
        if best and best[0] < 8:
            break           # near the face and on nothing: no need for a longer one
        for at in points:
            for k in range(3, 88):
                for shaft in (10.0, 7.0, 5.0):
                    look = {'view': parent['id'], 'at': [round(c, 5) for c in at], 'gap': 0.5 * k, 'shaft': shaft, 'lead': lead}
                    got = _arrow_at(where, look_from, a['toward'], look)
                    spot = got[2]
                    if best and look['gap'] >= best[0] or not (bounds[0] + 3 < spot[0] < bounds[2] - 3 and bounds[1] + 3 < spot[1] < bounds[3] - 3):
                        continue
                    letter, *line = _arrow_boxes(*got)
                    cost = look['gap'] + (10.0 - shaft) / 3.0 + lead - 4.0 + 60 * (hits(letter, taken + lines) > 0) + 15 * (hits(letter, frames) > 0) \
                        + 8 * sum(hits(b, taken + lines) > 0 for b in line)
                    if best is None or cost < best[0]:
                        best = (cost, look)
    if best:
        el['arrow'] = dict(best[1], **({'poor': True} if best[0] >= 60 or best[1]['gap'] > FAR_TIP else {}))


def unclear(doc):
    """[letter] of the views whose viewing arrow has no clear place near its face."""
    return [e.get('letter') or '?' for s in doc.sheets for e in s.get('elements') or [] if is_aux(e) and (not e.get('arrow') or e['arrow'].get('poor'))]


def unsized(doc):
    """[(letter, 'angle' | 'places')]: what a view square to an angled face stands for and the drawing gives nowhere."""
    from . import anchors as A
    out = []
    for sheet in doc.sheets:
        for el in [e for e in sheet.get('elements') or [] if is_aux(e)]:
            parent = next((e for e in sheet['elements'] if e.get('id') == el['aux'].get('parent')), None)
            where = parent and A.view_place(doc, sheet, parent)
            if where and el['aux']['flat'] and page_basis(el['aux']['toward'], A.view_basis(where))[2]:
                found = _angle_deg(where, el)
                if found and not _angle_given(doc, doc.sheets, found[0]):
                    out.append((el.get('letter') or '?', 'angle'))
            own = [e for e in sheet['elements'] if e.get('type') == 'dim' and (e.get('bind') or {}).get('view') == el['id']]
            if not own and not (dims_of(sheet, el) or {}).get('holes') and el['aux'].get('called'):
                out.append((el.get('letter') or '?', 'places'))
    return out


# ---------------------------------------------------------------- the changed model
def drop(doc, el):
    """Take one of these views off with all that belongs to it: its callouts, centre marks and hole places, and the angle of its face."""
    for sheet in doc.sheets:
        sheet['elements'] = [e for e in sheet['elements'] if e is not el and e.get('id') != el.get('angle') and not (
            e.get('type') in ('hole', 'center_mark', 'dim', 'part_dims') and el['id'] in ((e.get('bind') or {}).get('view'), e.get('view')))]
    doc.sheets[:] = [s for s in doc.sheets if not str(s.get('id')).startswith('aux') or any(is_aux(e) for e in s['elements'])]


def _shift(doc, el, du, dv):
    """Move what is measured on a view with its face: the anchors are in the view's own coordinates."""
    for sheet in doc.sheets:
        for e in sheet['elements']:
            for a in (e.get('anchors') or {}).values() if (e.get('bind') or {}).get('view') == el['id'] else ():
                if isinstance(a, dict) and 'u' in a:
                    a['u'], a['v'] = round(a['u'] + du, 5), round(a['v'] + dv, 5)
                    for k in ('a', 'b'):
                        if isinstance(a.get(k), (list, tuple)):
                            a[k] = [a[k][0] + du, a[k][1] + dv]


def _new_angle(doc, sheet, parent, el, edge_on):
    """The angle of a face that turned, with the engineer's own tolerance and decimals. One that was deleted stays deleted."""
    was = next((e for e in sheet['elements'] if e.get('id') == el.get('angle')), None)
    if was is None:
        return
    sheet['elements'].remove(was)
    el.pop('angle')
    if edge_on and el['aux']['flat']:
        _face_angle(doc, sheet, parent, el)
        now = next((e for e in sheet['elements'] if e.get('id') == el.get('angle')), None)
        if now is not None:
            now.update({k: v for k, v in was.items() if k not in now or k in ('tol', 'decimals')})


def _forget(doc, waiting):
    """These jobs get a view after all: the one that stood for them, not the engineer, went."""
    told = doc.properties.get('aux_told') or []
    told[:] = [t for t in told if not any(t == _told_key(w, k) for j in waiting for w in j['ways'] for k in j['counts'])]


def follow(doc, step, features, workers=None):
    """After a model change: each view goes to its face where it is now, and is drawn again. A view whose holes are gone goes too, with its
    callouts; one that stands for holes all round looks into another of them. Returns the ids drawn."""
    from . import anchors as A
    views = [e for s in doc.sheets for e in s['elements'] if is_aux(e)]
    if not views:
        return []
    now, done = jobs(features, _told(doc, features), _looks(doc, [s for s in doc.sheets if any(is_aux(e) for e in s['elements'])])), []
    same = lambda job, el: any(_dot(w, el['aux']['toward']) > 1 - 1e-6 for w in job['ways'])
    left = [job for job in now if not any(same(job, el) for el in views)]
    for el in views:
        job = next((j for j in now if same(j, el)), None)
        if job is None:         # its face turned: the nearest one no other view has, that holds one of its callouts
            called = set(el['aux'].get('called') or [])
            near = [j for j in left if called & {'|'.join(str(k) for k in key) for key in j['counts']} and _dot(j['toward'], el['aux']['toward']) > 0.5]
            job = max(near, key=lambda j: _dot(j['toward'], el['aux']['toward']), default=None)
            if job is None:
                if el['aux']['shared']:
                    _forget(doc, left)
                drop(doc, el)
                continue
            left.remove(job)
        sheet = next(s for s in doc.sheets if any(e is el for e in s['elements']))
        toward = el['aux']['toward'] if same(job, el) and not (len(job['ways']) > 1 and _dot(job['toward'], el['aux']['toward']) < 1 - 1e-6) else job['toward']
        was, called = el['aux'], el['aux'].get('called')
        turned = _dot(toward, was['toward']) < 1 - 1e-9
        parent = min(_standard(doc, sheet), key=lambda row: (round(abs(_dot(toward, row[2][0])), 3) if turned else 0, row[0]['id'] != was['parent']), default=None)
        basis, n, edge_on = page_basis(toward, parent[2] if parent else _any_basis(toward))
        holes = _holes(features, basis, {i for i, rec in enumerate(features['holes']) if rec.get('rims')} - _told(doc, features))
        s, mid, old = scale_of(doc, el), middle(el), _box(el)
        el['aux'] = dict(_spec(features, basis, n, holes, parent[0]['id'] if parent else was['parent'], len(job['ways']) > 1), called=called)
        u0, u1, v0, v1 = _box(el)
        if turned:              # what is measured on the face goes along with its corner
            k = 0.0 if was['flat'] and el['aux']['flat'] else 0.5
            _shift(doc, el, *(k * (b1 - a1) + (1 - k) * (b0 - a0) for a0, a1, b0, b1 in ((old[0], old[1], u0, u1), (old[2], old[3], v0, v1))))
        if was['shared'] and not el['aux']['shared']:           # it stood for holes that now get a view each
            _forget(doc, left)
        el['w'], el['h'] = round((u1 - u0) * s, 4), round((v1 - v0) * s, 4)
        el['x'], el['y'] = round(mid[0] - el['w'] / 2, 4), round(mid[1] - el['h'] / 2, 4)
        project(step, doc, el, workers)
        here = A.view_place(doc, sheet, el)
        seen = [h for h in holes if rim(here, h)]
        dims = dims_of(sheet, el)
        old_holes = dims and dims.get('holes')
        if dims and el['aux']['flat']:
            dims['holes'] = [[round(h['u'], 5), round(h['v'], 5)] for h in seen]
        if was.get('went') or turned or was['loops'] != el['aux']['loops'] or old_holes != (dims and dims.get('holes')):
            el['aux']['went'] = True        # `clear_callouts` looks at its callouts
        if parent and (was['loops'], was['toward']) != (el['aux']['loops'], el['aux']['toward']):
            if turned:
                _new_angle(doc, sheet, parent[0], el, edge_on)
            aim(doc, sheet, parent[0], el, seen or holes)
        done.append(el['id'])
    return done
