"""Automatic dimensions and hole callouts for the first draft (ADR-121).

Ported from handbuilt-cad (read-only source, ADR-009; credit: handbuilt-cad `drawing/part.py` `make_part`
overall dims, `hole_callouts` placement and `place_leaders`; `drawing/asm.py` overall reference dims). The rules:

- Parts get full dimensions (ADR-006): overall width below the front view, height left of it, depth below the right
  view (handbuilt-cad `make_part`, `side_pos` 9 mm out), two decimals with trailing zeros dropped (`dwg.fmt`).
- Assemblies get overall sizes only, as reference dimensions in parentheses, one decimal (ADR-006, `asm.py`).
- Each hole group is called out once, in the view that looks down its axis (top for Z, front for Y, right for X),
  with an nX count (CAD-RULES 9 and 10), THRU with no depth or the real blind depth (DRAWING-RULES 21a). The leader
  starts on the hole drawn farthest up and right; the text goes to the nearest free spot (`place_leaders`).
- A hole that does not show as a circle in that view gets no callout (no leader to a hidden feature).
Plain Python: the hole finder that needs OCP is `vieweng.holes`.
"""
import math

from .annotate import scale_value
from .features import hole_note, num
from .model import resolved_view, sheet_scale

DIM_OFF = 9.0          # first dimension line this far from the view (handbuilt-cad `side_pos`)
LEADER_DX = range(8, 150, 5)
LEADER_DY = range(-100, 101, 4)
AXIS_VIEW = {'Z': 'v_top', 'Y': 'v_front', 'X': 'v_right'}
TEXT_H = 2.5


def _view(doc, sheet, vid):
    from .viewsheet import view_geometry
    el = next((e for e in sheet.get('elements') or [] if e.get('id') == vid and e.get('type') == 'view'), None)
    geom = view_geometry(el.get('geom')) if el else None
    if el is None or geom is None:
        return None
    shown = resolved_view(doc, sheet, el)
    s = float(scale_value(shown.get('scale') or sheet_scale(doc, sheet)) or 1.0)
    return el, shown, geom, s


def drawn_box(shown, geom, s):
    """(x0, y0, x1, y1) of a view's lines on the sheet: the extent centred in the frame at the view's scale."""
    u0, u1, v0, v1 = geom['extent']
    cx = float(shown['x']) + float(shown['w']) / 2.0
    cy = float(shown['y']) + float(shown['h']) / 2.0
    hw, hh = (u1 - u0) / 2.0 * s, (v1 - v0) / 2.0 * s
    return (cx - hw, cy - hh, cx + hw, cy + hh)


def _band(side, box, off):
    """The strip a dimension line and its text take on `side` of a view box, `off` mm out."""
    x0, y0, x1, y1 = box
    t = TEXT_H + 2.0
    if side == 'below':
        return (x0 - 1, y0 - off - 1, x1 + 1, y0 - off + t)
    if side == 'above':
        return (x0 - 1, y1 + off - 1, x1 + 1, y1 + off + t)
    if side == 'left':
        return (x0 - off - t, y0 - 1, x0 - off + 1, y1 + 1)
    return (x1 + off - 1, y0 - 1, x1 + off + t, y1 + 1)


def _free(rect, blocked, bounds):
    if bounds and (rect[0] < bounds[0] or rect[1] < bounds[1] or rect[2] > bounds[2] or rect[3] > bounds[3]):
        return False
    return not any(_hits(rect, b) for b in blocked)


def _pick_side(box, sides, blocked, bounds):
    """The first side (handbuilt's own first) whose strip is clear; the first one when none is."""
    for side in sides:
        if _free(_band(side, box, DIM_OFF), blocked, bounds):
            return side
    return sides[0]


def _dim_args(ident, side, box, el, value, dec, tol, units):
    x0, y0, x1, y1 = box
    if side in ('below', 'above'):
        y = y0 if side == 'below' else y1
        off = -DIM_OFF if side == 'below' else DIM_OFF
        args = dict(id=ident, x1=x0, y1=y, x2=x1, y2=y, orient='h', offset=off)
    else:
        x = x0 if side == 'left' else x1
        off = DIM_OFF if side == 'left' else -DIM_OFF
        args = dict(id=ident, x1=x, y1=y0, x2=x, y2=y1, orient='v', offset=off)
    args.update(view=el['id'], value=num(value, units, dec))
    if tol:
        args['tol'] = tol
    return args


def overall_dims(doc, sheet, reference, blocked=(), bounds=None):
    """[place_dimension args]: overall width and height on the front view and depth on the right view.
    reference: an assembly (sizes in parentheses, one decimal); else a part (two decimals).
    Sides follow handbuilt `part.make_part` (width below the front view, height left of it, depth below the right
    view); a side whose strip runs into `blocked` rectangles or out of `bounds` gives way to the opposite side."""
    dec = 1 if reference else 2
    units = (doc.properties or {}).get('units') or 'mm'      # the view lines are model mm, the text the drawing's units
    tol = {'kind': 'ref'} if reference else None
    out = []
    front = _view(doc, sheet, 'v_front')
    if front:
        el, shown, geom, s = front
        box = drawn_box(shown, geom, s)
        u0, u1, v0, v1 = geom['extent']
        out.append(_dim_args('ad-w', _pick_side(box, ('below', 'above'), blocked, bounds), box, el, u1 - u0, dec, tol, units))
        out.append(_dim_args('ad-h', _pick_side(box, ('left', 'right'), blocked, bounds), box, el, v1 - v0, dec, tol, units))
    right = _view(doc, sheet, 'v_right')
    if right:
        el, shown, geom, s = right
        box = drawn_box(shown, geom, s)
        u0, u1, _v0, _v1 = geom['extent']
        out.append(_dim_args('ad-d', _pick_side(box, ('below', 'above'), blocked, bounds), box, el, u1 - u0, dec, tol, units))
    return out


def _drawn_circle(geom, c, radii, tol):
    """The largest drawn circle (or arc of 150 deg or more) centred on c, of one of `radii`, or None."""
    best = None
    for line in geom.get('lines') or []:
        if str(line.get('style') or '').startswith('hid') or line.get('kind') not in ('circle', 'arc'):
            continue
        if line['kind'] == 'arc' and abs(line['a1'] - line['a0']) < math.radians(150):
            continue
        lc = line['c']
        if abs(lc[0] - c[0]) > tol or abs(lc[1] - c[1]) > tol:
            continue
        if any(abs(line['r'] - r) <= max(tol, 0.02 * r) for r in radii):
            if best is None or line['r'] > best:
                best = line['r']
    return best


def hole_callout_jobs(doc, sheet, groups):
    """([(place_hole_callout args without x, y), tip], skipped): one callout per hole group that shows in its view.
    groups: `vieweng.holes.hole_groups`. skipped: groups with no hole drawn as a circle in their view."""
    from .project import basis_of
    units = (doc.properties or {}).get('units') or 'mm'
    jobs, skipped = [], []
    for n, g in enumerate(groups):
        found = _view(doc, sheet, AXIS_VIEW.get(g['axis']))
        if not found:
            skipped.append(g)
            continue
        el, shown, geom, s = found
        name = geom.get('name') or el['id'][2:]
        _t, right, up = basis_of(name)
        u0, u1, v0, v1 = geom['extent']
        cx = float(shown['x']) + float(shown['w']) / 2.0
        cy = float(shown['y']) + float(shown['h']) / 2.0
        seen = []
        for hole in g['holes']:
            p = hole['center']
            u = sum(p[i] * right[i] for i in range(3))
            v = sum(p[i] * up[i] for i in range(3))
            r = _drawn_circle(geom, (u, v), (hole['r0'], hole['rmax']), 0.05)
            if r is not None:
                seen.append(((cx + (u - (u0 + u1) / 2.0) * s, cy + (v - (v0 + v1) / 2.0) * s), r * s))
        if not seen:
            skipped.append(g)
            continue
        dx0, dy0, dx1, dy1 = drawn_box(shown, geom, s)
        mid = ((dx0 + dx1) / 2.0, (dy0 + dy1) / 2.0)
        (px, py), rr = max(seen, key=lambda q: (q[0][0] - mid[0]) + 0.6 * (q[0][1] - mid[1])
                           + 0.001 * math.hypot(q[0][0] - mid[0], q[0][1] - mid[1]))
        dirx, diry = px - mid[0], py - mid[1]
        if math.hypot(dirx, diry) < 1e-6:
            dirx, diry = 1.0, 1.0
        ang = math.radians(45 if dirx >= 0 else 135)
        tip = (px + rr * math.cos(ang), py + rr * math.sin(ang))
        rec = g['rec']
        args = dict(id='ah-%d' % (n + 1), dia=num(rec['dia'], units), count=len(seen), view=el['id'],
                    depth='THRU' if rec['through'] else num(rec['depth'], units, 1))
        extra = hole_note(rec, units)[1:]
        if extra:
            args['extra'] = extra
        jobs.append((args, tip, dirx >= 0))
    return jobs, skipped


def _text_box(lines, x, y, left):
    from .font import text_width_mm
    w = max([text_width_mm(t, TEXT_H) for t in lines] or [0]) + 2.0
    tall = 0.6 + TEXT_H * 1.6 * max(1, len(lines))
    return (x, y, x + w, y + tall) if left else (x - w, y, x, y + tall)


def _hits(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _seg_hits(p, q, r):
    """True when segment p-q passes through rectangle r."""
    x0, y0, x1, y1 = r
    if x0 <= p[0] <= x1 and y0 <= p[1] <= y1 or x0 <= q[0] <= x1 and y0 <= q[1] <= y1:
        return True
    edges = (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)))
    from .callouts import crosses
    return any(crosses(p, q, a, b) for a, b in edges)


def place_text(lines, tip, right, occupied, bounds, min_dy=0.0):
    """(x, y) of a callout's shelf start: the cheapest free spot near the tip (handbuilt-cad `place_leaders`:
    distance, a 10 mm penalty for the other side, 0.2 per mm up or down, 1000 per item the text covers, 150 per
    item the leader crosses). occupied: rectangles; bounds: (x0, y0, x1, y1) the text must stay inside. min_dy: the
    text sits at least this far above or below the tip, so the leader slants."""
    spots = sorted(((math.hypot(dx, dy) + (0 if go_right == right else 10) + abs(dy) * 0.2, dx, dy, go_right)
                    for dx in LEADER_DX for dy in LEADER_DY if abs(dy) >= min_dy for go_right in (True, False)),
                   key=lambda spot: spot[0])
    blocks = [r for r in occupied if r[2] - r[0] < 200 and not (r[0] <= tip[0] <= r[2] and r[1] <= tip[1] <= r[3])]
    best = None
    for cost, dx, dy, go_right in spots:       # nearest first, so nothing after the best one needs a look
        if best is not None and cost >= best[0]:
            break
        tx = tip[0] + (dx if go_right else -dx)
        ty = tip[1] + dy
        box = _text_box(lines, tx, ty, go_right)
        if box[0] < bounds[0] or box[1] < bounds[1] or box[2] > bounds[2] or box[3] > bounds[3]:
            continue
        grown = (box[0] - 1.5, box[1] - 1.5, box[2] + 1.5, box[3] + 1.5)
        cost += 1000 * sum(1 for r in occupied if _hits(grown, r))
        if best is not None and cost >= best[0]:
            continue
        leader = (min(tip[0], tx), min(tip[1], ty), max(tip[0], tx), max(tip[1], ty))
        cost += 150 * sum(1 for r in blocks if r[0] <= leader[2] and leader[0] <= r[2] and r[1] <= leader[3]
                          and leader[1] <= r[3] and _seg_hits(tip, (tx, ty), r))
        if best is None or cost < best[0]:
            best = (cost, tx, ty)
    return (best[1], best[2]) if best else (tip[0] + 10.0, tip[1] + 10.0)
