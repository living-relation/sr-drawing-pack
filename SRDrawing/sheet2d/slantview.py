"""Small round views that look straight into the holes at a slant (ADR-286; handbuilt-cad `drawing/slant.py`, DRAWING-RULES 21c).

No front, top or right view shows such a hole round, so none may size it. Each slanted direction gets its own view on the
Dimensions sheet: VIEW A, drawn again from the model at its own scale inside a circle round the holes, the same callouts as a
straight hole's beside it, and a viewing arrow A at the hole on the view that shows the lean. With no clear spot on the sheet the
callout goes on the oval instead (sheet2d.partdims, ADR-285) and Checks says so.

The view is a view element of kind 'auxiliary' with 'slant' {'toward', 'up', 'center': [u, v], 'r', 'at': the arrow's hole in model
mm, 'keys': the words of its callouts, 'shared': it stands for holes in other directions too} and 'look' {'view', 'gap', 'shaft', 'lead'}: its
arrow on that view. Its lines are kept under its geometry key and drawn again when the model, the scale or the display changes.

Plain Python; only `project` needs the model.
"""
import math

from .features import _dot, flat_sized, holes_in_view

LETTERS = 'ABCDEFGHJKLMNPRSTUVWXYZ'     # no I, O, Q: they read as digits
HOLE_MM = 7.0           # on paper: draw the smallest hole at least this wide where a standard scale allows
SMALLEST_MM = 2.5       # ... and never smaller than this
ALIKE = 3               # more directions than this with the very same callouts share one view, whose callouts count them all
VIEW_R = 30.0           # on paper: the view's circle at most
CAPTION = (12.0, 11.0)  # under the circle: half the width and the height of the name and scale
TEXT_OFF = 8.0          # from the circle to the callouts
NEAR = 3.0              # an arrow tip farther than this from its hole gets a centerline to it
STEP = 4.0              # how finely free paper is searched
PREFIX = 'slant:'
STANDARD = ((0, -1, 0), (1, 0, 0), (0, 0, 1))    # what the front, right and top views look at


def is_slant(el):
    return el.get('type') == 'view' and bool(el.get('slant'))


def basis_of(el):
    from .project import _frame
    return _frame(el['slant']['toward'], el['slant']['up'])


def on_flat(features):
    """The indexes of the holes the flat pattern sheet sizes (`features.flat_sized`)."""
    return {i for i, rec in enumerate((features or {}).get('holes') or []) if rec.get('rims') and flat_sized(rec)}


def directions(features, skip=()):
    """[(basis, [hole as `holes_in_view` gives it])]: every slanted hole once, in the view it is best seen from: a blind hole's
    open side; for the through holes of one direction the side with the most counterbores and countersinks, else the upper one."""
    from .project import _frame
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
        for side in (True, False):
            mine = {i for i, rec in holes if (up if rec['through'] else rec['rims'][1] is not None) == side}
            if mine:
                t = d if side else tuple(-c for c in d)
                basis = _frame(t, (0, 0, 1) if abs(t[2]) < 0.7 else (0, math.copysign(1, t[2]), 0))     # turned like the standard view it is nearest to
                out.append((basis, [h for h in holes_in_view(features, basis) if h['index'] in mine]))
    return out


def _groups(holes):
    out = {}
    for h in holes:
        out.setdefault(h['key'], []).append(h)
    return sorted(out.values(), key=lambda g: -g[0]['r'])


def _shared(dirs):
    """[(basis, [([holes of one callout in this direction], the model indexes its callout counts)], [every direction it stands
    for])]: holes all round a ring need one view, of the direction a standard view shows best, on the side the viewer sees."""
    same, out = {}, []
    for basis, holes in dirs:
        same.setdefault(tuple(sorted(g[0]['key'] for g in _groups(holes))), []).append((basis, holes))
    for rows in same.values():
        if len(rows) > ALIKE:
            total = {}
            for _b, holes in rows:
                for h in holes:
                    total.setdefault(h['key'], []).append(h['index'])
            basis, holes = min(rows, key=lambda row: min(abs(_dot(row[0][0], t)) + (_dot(row[0][0], t) < -1e-3) for t in STANDARD))
            out.append((basis, [(g, total[g[0]['key']]) for g in _groups(holes)], [b[0] for b, _h in rows]))
        else:
            out += [(basis, [(g, [h['index'] for h in g]) for g in _groups(holes)], [basis[0]]) for basis, holes in rows]
    return out


def told(features, el):
    """[the model indexes each callout of a view that also stands for other directions counts]"""
    if not el['slant'].get('shared'):
        return []
    rows = _shared(directions(features, on_flat(features) if el['slant'].get('flat') else ()))
    return [n for _b, groups, ways in rows if any(_dot(w, el['slant']['toward']) > 1 - 1e-4 for w in ways)
            for g, n in groups if list(g[0]['key']) in [list(k) for k in el['slant']['keys']]]


def shared_count(el, features, key, count):
    """How many holes a callout with these words (`hole_note`) in view `el` counts: more than the view shows when it stands for other
    directions too."""
    if not is_slant(el) or not el['slant'].get('shared'):
        return count
    for _basis, groups, ways in _shared(directions(features, on_flat(features) if el['slant'].get('flat') else ())):
        if any(_dot(w, el['slant']['toward']) > 1 - 1e-4 for w in ways):
            count = max([count] + [len(n) for g, n in groups if g[0]['key'] == key])
    return count


# ---------------------------------------------------------------- its lines
def signature(doc, el):
    """What the view's lines depend on, as text (sheet2d.detailview.detail_signature)."""
    from .drawingfile import as_saved
    from .engines import display_of, small_part_pct
    s = el['slant']
    spec = [as_saved(s[k]) for k in ('toward', 'up', 'center', 'r')]        # as a drawing file keeps them
    return '|'.join(['slant', str(spec), '%.6f' % _scale(doc, el), '%s,%s' % tuple(display_of(el)),
                     str(small_part_pct(doc.properties.get('small_part_pct')))])


def _scale(doc, el):
    from .annotate import scale_value
    from .model import find_element, resolved_view, sheet_scale
    sheet, _el = find_element(doc, el.get('id'))
    return float(scale_value(resolved_view(doc, sheet, el).get('scale') or sheet_scale(doc, sheet)) or 1.0)


def out_of_date(doc, el):
    from .viewsheet import view_geometry
    geom = view_geometry(el.get('geom'))
    return is_slant(el) and geom is not None and geom.get('detail_sig') != signature(doc, el)


def due(doc, el):
    from .viewsheet import view_geometry, view_stale
    return is_slant(el) and (view_geometry(el.get('geom')) is None or out_of_date(doc, el) or bool(view_stale(el.get('geom'))))


def project(step, doc, el, workers=None):
    """Draw the view from the model at its own scale, cut to its circle, and keep its lines. Returns its geometry key."""
    from vieweng.xq import render_detail
    from .detail import clip_lines
    from .detailview import PAD
    from .engines import display_of, small_part_pct
    from .viewsheet import mark_view_stale, register_view_geometry, view_geometry
    s, basis = el['slant'], basis_of(el)
    key = el['geom'] = el.get('geom') or PREFIX + el['id']
    mark_view_stale(key, 'view redraw')
    style, quality = display_of(el)
    (u, v), r = s['center'], float(s['r'])
    clip = {'boundary': 'circle', 'center': (u, v), 'r': r}
    view, _timing = render_detail(step, basis, {'center': (u, v), 'ext': (2 * r * PAD, 2 * r * PAD), 'scale': _scale(doc, el)},
                                  small_pct=small_part_pct(doc.properties.get('small_part_pct')), style=style, quality=quality, workers=workers)
    register_view_geometry(key, dict(view, name='slant', basis=basis, clip=clip, extent=(u - r, u + r, v - r, v + r),
                                     lines=clip_lines(view.get('lines') or [], clip)))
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
            if el.get('type') == 'view' and due(doc, el):
                project(step, doc, el, workers)
                done.append(el['id'])
    return done


# ---------------------------------------------------------------- the changed model
def follow_model(doc, step, features, workers=None):
    """After a model change: each view goes round its holes where they are now, and is drawn again. A view whose holes are gone
    goes too, with its callouts; one that stands for holes all round looks into another of them. Returns the ids drawn."""
    done, now = [], directions(features)
    for sheet in doc.sheets:
        for el in [e for e in sheet.get('elements') or [] if is_slant(e)]:
            spec = el['slant']
            basis, holes = next(((b, hs) for b, hs in now if _dot(b[0], spec['toward']) > 1 - 1e-4), (None, []))
            words_ = {tuple(k) for k in spec['keys']}
            moved = not holes and spec.get('shared')
            if moved:
                flat = on_flat(features) if spec.get('flat') else ()
                basis, groups = next(((b, g) for b, g, ways in _shared(directions(features, flat))
                                      if len(ways) > 1 and words_ & {g_[0]['key'] for g_, _n in g}), (None, []))
                holes = [h for g, _n in groups for h in g if h['key'] in words_]
                if holes:
                    spec['center'] = _circle(holes, _scale(doc, el))[0]
                else:       # too few are left to share a view: each direction gets its own again
                    told_ = doc.properties.get('slant_told') or []
                    doc.properties['slant_told'] = [t for t in told_ if t.split('|', 1)[1] not in {'|'.join(k) for k in words_}]
            here = [h for h in holes if math.dist((h['u'], h['v']), spec['center']) < 1.5 * spec['r']]
            near = [h for h in here if h['key'] in words_] or here
            if not near:
                sheet['elements'] = [e for e in sheet['elements'] if e is not el and
                                     (e.get('bind') or {}).get('view') != el['id']]
                continue
            s = _scale(doc, el)
            center, r = _circle(near, s)
            if moved:           # another hole of the part: its arrow finds its place again, on a view that shows that hole
                from .partdims import blocked
                spec.update(toward=list(basis[0]), up=list(basis[2]))
                el['look'] = None
                taken, _light, bounds = blocked(doc, sheet)
                _aim(doc, sheet, el, taken, bounds, near)
            spec.update(toward=list(basis[0]), up=list(basis[2]), center=center, r=r, at=min((h['mouth'] for h in near), key=lambda m: math.dist(m, spec['at'])),
                        keys=[list(k) for k in dict.fromkeys(h['key'] for h in near)])
            mid = (float(el['x']) + float(el['w']) / 2, float(el['y']) + float(el['h']) / 2)
            el['w'] = el['h'] = round(2 * r * s, 4)
            el['x'], el['y'] = round(mid[0] - el['w'] / 2, 4), round(mid[1] - el['h'] / 2, 4)
            project(step, doc, el, workers)
            done.append(el['id'])
    return done


# ---------------------------------------------------------------- placing
def _circle(holes, s):
    """([u, v], radius) in model mm of the circle round these holes with a rim of the part."""
    us, vs = [h['u'] for h in holes], [h['v'] for h in holes]
    mid = ((min(us) + max(us)) / 2, (min(vs) + max(vs)) / 2)
    wide = max(h.get('rmax') or h['r'] for h in holes)
    r = max(math.dist(mid, (h['u'], h['v'])) + (h.get('rmax') or h['r']) for h in holes) + max(wide, 3.0 / s)
    return [round(mid[0], 5), round(mid[1], 5)], round(r, 5)


def _beside(shown, lines, center, r, s, side):
    """([(hole, lines, text spot relative to the view's middle)], box) of the callouts stacked beside the circle; side: 1 right,
    -1 left, 0 each on the side its holes are nearest to. None when a leader would run over another hole."""
    from .autodims import _text_box
    from .canvas import DIM_TEXT_H
    R = r * s
    at = lambda h: ((h['u'] - center[0]) * s, (h['v'] - center[1]) * s)
    every = [(at(h), (h.get('rmax') or h['r']) * s) for holes, _n in shown for h in holes]
    rows = {1: [], -1: []}
    for (holes, _n), text in zip(shown, lines):
        k = side or (1 if sum(at(h)[0] for h in holes) >= -1e-6 else -1)
        h = max(holes, key=lambda q: k * q['u'])
        rows[k].append((h, text, at(h)))
    wide = max(R, CAPTION[0])
    out, box = [], [-wide, -R - CAPTION[1], wide, R]
    for k, mine in rows.items():
        mine.sort(key=lambda row: -row[2][1])
        tall = [len(t) * DIM_TEXT_H * 1.6 + 3.0 for _h, t, _p in mine]
        y = mine[0][2][1] + tall[0] / 2 if len(mine) == 1 else sum(tall) / 2
        for (h, text, p), high in zip(mine, tall):
            spot = (k * (R + TEXT_OFF), y - high + 1.5)
            y -= high
            run = math.dist(p, spot)
            e = ((spot[0] - p[0]) / run, (spot[1] - p[1]) / run)
            for q, wide in every:
                d = (q[0] - p[0], q[1] - p[1])
                if math.hypot(*d) > 0.1 and 0 < d[0] * e[0] + d[1] * e[1] < run and abs(d[1] * e[0] - d[0] * e[1]) < wide + 1.0:
                    return None
            out.append((h, text, spot))
            b = _text_box(text, spot[0], spot[1], k > 0)
            box = [min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3])]
    return out, box


def _spot(box, taken, bounds, near):
    """The middle nearest `near` where the box is clear of everything taken, or None."""
    grown = (box[0] - 2, box[1] - 2, box[2] + 2, box[3] + 2)
    nx, ny = int((bounds[2] - bounds[0]) / STEP) + 1, int((bounds[3] - bounds[1]) / STEP) + 1
    spots = [(bounds[0] - grown[0] + i * STEP, bounds[1] - grown[1] + j * STEP) for i in range(nx) for j in range(ny)]
    spots = [p for p in spots if p[0] + grown[2] <= bounds[2] and p[1] + grown[3] <= bounds[3]]
    spots.sort(key=lambda p: math.dist((p[0] + (box[0] + box[2]) / 2, p[1] + (box[1] + box[3]) / 2), near))
    return next(((x, y) for x, y in spots if not any(
        x + grown[0] < b[2] and b[0] < x + grown[2] and y + grown[1] < b[3] and b[1] < y + grown[3] for b in taken)), None)


def arrow(doc, el):
    """(view id, tip, tail, letter spot) on the sheet of the viewing arrow, or None: it follows its view."""
    from . import anchors as A
    look = el.get('look')
    hit = A.views_of(doc).get(look['view']) if look else None
    place = A.view_place(doc, hit[0], hit[1]) if hit else None
    basis = A.view_basis(place) if place else None
    if basis is None:
        return None
    return (look['view'],) + _arrow_at(place, basis, el['slant'], look['gap'], look['shaft'], look.get('lead', 4.0))


def _arrow_at(place, basis, slant, gap, shaft, lead=4.0):
    from . import anchors as A
    n = (_dot(slant['toward'], basis[1]), _dot(slant['toward'], basis[2]))
    size = math.hypot(*n) or 1.0
    n = (n[0] / size, n[1] / size)
    p = A.to_sheet(place, _dot(slant['at'], basis[1]), _dot(slant['at'], basis[2]))
    return tuple((p[0] + n[0] * g, p[1] + n[1] * g) for g in (gap, gap + shaft, gap + shaft + lead))


def arrow_boxes(doc, el):
    """The room a viewing arrow takes on the sheet: its letter, four pieces of its shaft, then its centerline to a hole farther off."""
    got = arrow(doc, el)
    if got is None:
        return []
    _v, tip, tail, at = got
    out = [(at[0] - 2.5, at[1] - 3.0, at[0] + 2.5, at[1] + 3.0)]
    gap, shaft = float(el['look']['gap']), float(el['look']['shaft'])
    n = math.ceil(gap / 3.0) if gap > NEAR else 0
    steps = [(shaft * k / 4, shaft * (k + 1) / 4) for k in range(4)] + [(-gap * k / n, -gap * (k + 1) / n) for k in range(n)]
    for ends in steps:
        a, b = [(tip[0] + (tail[0] - tip[0]) * q / shaft, tip[1] + (tail[1] - tip[1]) * q / shaft) for q in ends]
        out.append((min(a[0], b[0]) - 0.5, min(a[1], b[1]) - 0.5, max(a[0], b[0]) + 0.5, max(a[1], b[1]) + 0.5))
    return out


def draw_outline(canvas, el):
    """The circle the view is cut to."""
    from .detail import draw_detail_outline
    draw_detail_outline(canvas, {'boundary': 'circle', 'cx': 0.0, 'cy': 0.0, 'r': float(el['w']) / 2.0}, el, 1.0)


def draw_marks(doc, sheet, canvas):
    """The viewing arrows on this sheet."""
    from .canvas import leader
    ids = {e.get('id') for e in sheet.get('elements') or []}
    for other in doc.sheets:
        for el in other.get('elements') or []:
            got = arrow(doc, el) if is_slant(el) else None
            if got and got[0] in ids:
                _v, tip, tail, at = got
                leader(canvas, [tip, tail])
                gap = float(el['look']['gap'])
                if gap > NEAR:      # too far off to say which hole: a centerline from the hole to the tip does
                    k = gap / float(el['look']['shaft'])
                    canvas.line((tip[0] - (tail[0] - tip[0]) * k, tip[1] - (tail[1] - tip[1]) * k), tip, 'ctr')
                canvas.txt(at[0], at[1], el.get('letter') or '?', h=4.5, bold=True, ha='center', va='center')


def _aim(doc, sheet, el, taken, bounds, holes):
    """Put the viewing arrow of `el`, not on the sheet yet, on the standard view that shows the lean in its true direction, at the one of
    its `holes` where it reads best: its letter off everything drawn, its shaft off holes and the part's lines, its tip near the hole.
    What cannot be had everywhere costs, and the cheapest place wins: a letter over a line is the last resort."""
    from . import anchors as A
    from .partdims import _line_boxes, _view_box
    places = [A.view_place(doc, sheet, e) for e in sheet['elements'] if e.get('type') == 'view' and not e.get('slant')]
    rows = [(abs(_dot(el['slant']['toward'], A.view_basis(p)[0])), p, A.view_basis(p)) for p in places if p and A.view_basis(p) and not A.is_pictorial(p)]
    rows = sorted((r for r in rows if r[0] < 0.866), key=lambda r: r[0])
    rows = [r for r in rows if r[0] < rows[0][0] + 0.1]
    lines = [b for p in places if p for b in _line_boxes(p, room=None)]
    boxes = [_view_box(p) for p in places if p]
    hits = lambda b, rects: sum(b[0] < r[2] and r[0] < b[2] and b[1] < r[3] and r[1] < b[3] for r in rects)
    best = None
    for lead in (4.0, 5.0, 6.0):        # from the shaft to the letter
        if best and best[0] < 8:
            break       # near its hole and on nothing: no need for a longer one
        for _lean, place, basis in rows:
            for at in dict.fromkeys(tuple(h['mouth']) for h in holes):
                el['slant']['at'] = list(at)
                for k in range(2, 88):
                    for shaft in (10.0, 7.0, 5.0):
                        look = {'view': place['view'], 'gap': 0.5 * k, 'shaft': shaft, 'lead': lead}
                        _tip, _tail, spot = _arrow_at(place, basis, el['slant'], look['gap'], shaft, lead)
                        if best and look['gap'] >= best[0] or not (bounds[0] + 3 < spot[0] < bounds[2] - 3 and bounds[1] + 3 < spot[1] < bounds[3] - 3):
                            continue
                        el['look'] = look
                        letter, *line = arrow_boxes(doc, el)
                        cost = look['gap'] + (10.0 - shaft) / 3.0 + lead - 4.0 + 60 * (hits(letter, taken + lines) > 0) + 15 * (hits(letter, boxes) > 0) \
                            + 8 * sum(hits(b, taken + lines) > 0 for b in line[:4]) + sum(hits(b, taken) > 0 for b in line[4:]) \
                            + 8 * (_dot(el['slant']['toward'], basis[0]) < -1e-3)      # the hole is on the far side of that view
                        if best is None or cost < best[0]:
                            best = (cost, look, list(at))
    el['look'] = best[1] if best else None
    el['slant']['at'] = best[2] if best else list(holes[0]['mouth'])


def _told_key(toward, key):
    """A direction and the words of its callout, kept with the drawing: a view the engineer deleted stays deleted."""
    return '%s|%s' % (','.join('%.2f' % (round(c, 2) + 0.0) for c in toward), '|'.join(key))


def place(doc, sheet, step, features, done, flat=False, workers=None):
    """Draw the views straight into the slanted holes that have no callout yet (`done`: {hole index}) on this dimensions sheet, as many as
    there is room for. flat: a flat pattern sheet sizes its own (`on_flat`). Returns the hole indexes given a callout; what is left goes on the ovals."""
    seen = doc.properties.setdefault('slant_told', [])
    given = {h['index'] for basis, holes in directions(features) for h in holes if _told_key(basis[0], h['key']) in seen}
    done = set(done) | given
    for basis, groups, ways in _shared(directions(features, set(done) | (on_flat(features) if flat else set()))):
        one = [(g[:1], n) for g, n in groups]
        # all the holes in one view; else one hole of each size; else a view for each size
        for plan in ([groups], [one], [[q] for q in one]):
            drawn = [shown for shown in plan if _place_one(doc, sheet, step, basis, shown, len(ways) > 1, flat, workers)]
            if drawn:
                given.update(i for shown in drawn for _g, n in shown for i in n)
                seen += [_told_key(w, g[0]['key']) for w in ways for shown in drawn for g, _n in shown]
                break
    return given


def _letter(doc):
    used = {str(e.get('letter') or '').upper() for s in doc.sheets for e in s.get('elements') or [] if e.get('type') == 'view'}
    return next((c for c in LETTERS if c not in used), None)


def _place_one(doc, sheet, step, basis, shown, shared, flat, workers):
    """Draw one view with its callouts and arrow. False when no scale has room, or the view does not show the holes whole."""
    from . import anchors as A
    from .annotate import hole_callout_lines, scale_value
    from .model import sheet_scale
    from .partdims import _view_box, blocked
    from .smartdim import _center_mark, _hole_callout
    from .viewsheet import STD_SCALES
    s0 = scale_value(sheet_scale(doc, sheet)) or 1.0
    letter = _letter(doc)
    if letter is None:
        return False
    holes = [h for g, _n in shown for h in g]
    small = 2 * min(h['r'] for h in holes)
    want = min([s for s, _l in STD_SCALES if s >= s0 - 1e-9 and s * small >= HOLE_MM], default=STD_SCALES[0][0])
    lines = [hole_callout_lines({'feature': g[0]['rec'], 'count': len(n), 'dia': g[0]['rec']['dia']}, doc.hole_tol, doc.properties) for g, n in shown]
    taken, _light, bounds = blocked(doc, sheet)
    places = [p for p in (A.view_place(doc, sheet, e) for e in sheet['elements'] if e.get('type') == 'view') if p]
    room = taken + [_view_box(p) for p in places]
    std = [(p, A.view_basis(p)) for p in places if A.view_basis(p) and p['geom'].get('name') != 'slant']
    at = holes[0]['mouth']
    spots = [A.to_sheet(p, _dot(at, b[1]), _dot(at, b[2])) for p, b in std]
    near = (sum(p[0] for p in spots) / len(spots), sum(p[1] for p in spots) / len(spots)) if spots else (200.0, 150.0)
    slant = {'toward': list(basis[0]), 'up': list(basis[2]), 'at': list(at), 'keys': [list(g[0]['key']) for g, _n in shown], 'shared': shared,
             'flat': flat}
    marked = {'slant': slant}
    _aim(doc, sheet, marked, taken, bounds, holes)         # its arrow first: the view then keeps clear of it
    room += arrow_boxes(doc, marked)
    for s, label in STD_SCALES:
        if s > want + 1e-9 or s * small < SMALLEST_MM:
            continue
        center, r = _circle(holes, s)
        if r * s > VIEW_R:
            continue
        for side in (0, 1, -1):
            got = _beside(shown, lines, center, r, s, side)
            mid = _spot(got[1], room, bounds, near) if got else None
            if mid is None:
                continue
            size = round(2 * r * s, 4)
            el = {'id': 'sl_%s' % letter.lower(), 'type': 'view', 'kind': 'auxiliary', 'letter': letter, 'label': 'VIEW %s' % letter,
                  'x': round(mid[0] - size / 2, 4), 'y': round(mid[1] - size / 2, 4), 'w': size, 'h': size, 'scale': label,
                  'slant': dict(slant, center=center, r=r), 'look': marked.get('look')}
            sheet['elements'].append(el)
            project(step, doc, el, workers)
            here = A.view_place(doc, sheet, el)
            rims = [rim(here, h) for g, _n in shown for h in g]
            if not all(rims):
                sheet['elements'].remove(el)
                return False
            for (h, _text, (dx, dy)), (g, n) in ((row, next(q for q in shown if row[0] in q[0])) for row in got[0]):
                _hole_callout(doc, sheet, here, el, A.round_anchor(rim(here, h)), (h, len(n)), (mid[0] + dx, mid[1] + dy), {})
            for h in holes:
                _center_mark(doc, sheet, here, A.round_anchor(rim(here, h)))
            return True
    return False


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
