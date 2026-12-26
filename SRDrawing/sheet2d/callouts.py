"""BOM rows and balloons from an assembly component list.

Views are frames the caller already placed. This module does not look at
view lines. A leader tip is a point the component record supplies, or a
point spread inside the chosen view when the record has none.

Balloon layout follows the SOLIDWORKS Auto Balloon PropertyManager
(https://my.solidworks.com/reader/onlinehelp/2021%252Fenglish%252Fswconnected%252Fswdotworks%252Fhidd_dve_auto_balloon.htm/auto-balloon-propertymanager):
Square, Circular, Top, Bottom, Left, Right, Reverse direction, Ignore
multiple instances, and Insert magnetic line(s) (not offered for Circular).
"""
import math
from collections import Counter

from .canvas import BALLOON_R

LAYOUTS = ('square', 'circular', 'top', 'bottom', 'left', 'right')
# Circle plus a small gap, so neighbours do not touch.
CLEAR = BALLOON_R + 1.2
PAD = BALLOON_R + 2.5


def rollup_components(components):
    """(rows, targets). One BOM row per part number (`identity`). qty is how many times it appears.

    Part number and description are copied from the records. A missing part
    number stays blank. A missing description uses the component name when
    the record has one, and stays blank when it does not. Nothing else is filled in.

    targets[key] is the leader tip of each instance, in list order. A tip is
    (u, v) fractions of the view, (x, y) sheet millimetres when the record
    says so, or None when the record has no point.
    """
    groups = []
    index = {}
    for rec in components or []:
        ident = identity(rec)
        if ident is None:
            ident = 'row:%d' % len(groups)
        if ident not in index:
            index[ident] = len(groups)
            groups.append({
                'key': ident,
                'pn': _text(rec, 'part_number', 'pn'),
                'desc': _text(rec, 'description', 'desc') or _text(rec, 'name'),
                'mfr': _text(rec, 'mfr_pn', 'mfr'),
                'mat': _text(rec, 'material', 'mat'),
                'qty': 0,
                'shown': False,
                'component': rec.get('component') or ident,
                'name': _text(rec, 'component_name', 'name'),
                'thumbnail': rec.get('thumbnail'),
                'mat_default': _text(rec, 'mat_default'),
                'names': [],
                'boxes': [],
                'tips': [],
            })
        group = groups[index[ident]]
        # the model's own part names on this row, so a part picked in any view finds its row (ADR-131)
        for own in rec.get('names') or [_text(rec, 'component_name', 'name')]:
            if own and own not in group['names']:
                group['names'].append(own)
        group['boxes'] += rec.get('boxes') or []
        if rec.get('sub'):
            group['sub'] = True         # a sub-assembly that is its own file (ADR-317)
        group['qty'] += _qty(rec)
        if rec.get('shown', True):
            group['shown'] = True
        if not group['desc']:
            group['desc'] = _text(rec, 'description', 'desc') or _text(rec, 'name')
        if not group['mat']:
            group['mat'] = _text(rec, 'material', 'mat')
        if not group['mfr']:
            group['mfr'] = _text(rec, 'mfr_pn', 'mfr')
        if not group['thumbnail'] and rec.get('thumbnail'):
            group['thumbnail'] = rec.get('thumbnail')
        group['tips'].extend(_tips(rec))
    rows = []
    targets = {}
    times = Counter(n for group in groups for n in group['names'])
    for i, group in enumerate(groups, 1):
        tips = group.pop('tips')
        if not group['boxes'] or max(times[n] for n in group['names'] or ['']) < 2:
            del group['boxes']      # only for a description on more than one row: where each of its parts sits
        group['item'] = i
        if group['qty'] == int(group['qty']):
            group['qty'] = int(group['qty'])
        rows.append(group)
        targets[group['key']] = tips
    return rows, targets


def layout_balloons(view, tips, pattern, reverse, blockers, sheet, magnetic, radius=None):
    """(placements, lines). placements are (x, y, ax, ay) in sheet millimetres, in the order of `tips`.

    Balloons sit outside the view on the chosen pattern and move until they
    clear each other and the blockers (other views, the title block, the BOM).
    radius: the largest balloon drawn (a 3-digit item number is wider than BALLOON_R).

    Leaders do not cross (handbuilt-cad DRAWING-RULES 27, `asm.place_balloons`): each balloon takes the place on
    the pattern that follows the order of the leader tips round the view (Square: a ring round the view, each
    balloon pulled toward the point straight out from its tip, then spread so none touch; Top / Bottom: left to
    right; Left / Right: bottom to top; Circular: round the circle), and any two leaders that still cross after the
    blockers moved them swap places (`untangle`). Reverse turns the order round only when no tip is known.
    """
    clear = max(CLEAR, float(radius) + 1.2) if radius else CLEAR
    if pattern not in LAYOUTS:
        raise ValueError('layout must be one of %s' % ', '.join(LAYOUTS))
    x, y, w, h = (float(v) for v in view)
    n = len(tips)
    if n == 0:
        return [], []
    known = any(_known(tip) for tip in tips)
    anchors = [_tip_xy((x, y, w, h), tip, i, n) for i, tip in enumerate(tips)]
    if pattern == 'square' and known:
        slots = _ring_slots((x, y, w, h), anchors, clear, blockers, sheet)
    else:
        slots = _slots(x, y, w, h, n, pattern)
        if known:
            slots = _ordered(slots, anchors, pattern, (x + w / 2.0, y + h / 2.0))
        elif reverse:
            slots = list(reversed(slots))
    width, height = sheet
    placed = []
    centers = []
    for (sx, sy, side), (ax, ay) in zip(slots, anchors):
        px, py = _clear(sx, sy, (x, y, w, h), blockers, centers, (width, height), clear)
        placed.append((px, py, ax, ay, side))
        centers.append((px, py))
    if known:
        placed = off_bubbles(untangle(placed), clear)
    lines = []
    if magnetic and pattern != 'circular':
        lines = _magnetic_lines(placed)
    return [(px, py, ax, ay) for px, py, ax, ay, _side in placed], lines


def _known(tip):
    return isinstance(tip, dict) and 'x' in tip and 'y' in tip or isinstance(tip, (list, tuple)) and len(tip) == 2


def _ordered(slots, anchors, pattern, center):
    """The pattern's slots given to the tips in the same order the tips lie in, so leaders do not cross."""
    n = len(anchors)
    if pattern in ('top', 'bottom'):
        order = sorted(range(n), key=lambda i: anchors[i][0])
        spots = sorted(slots, key=lambda s: s[0])
    elif pattern in ('left', 'right'):
        order = sorted(range(n), key=lambda i: anchors[i][1])
        spots = sorted(slots, key=lambda s: s[1])
    else:
        cx, cy = center
        order = sorted(range(n), key=lambda i: math.atan2(anchors[i][1] - cy, anchors[i][0] - cx))
        spots = sorted(slots, key=lambda s: math.atan2(s[1] - cy, s[0] - cx))
        # Turn the ring of spots to the rotation that keeps the leaders shortest.
        best = min(range(n), key=lambda k: sum(math.hypot(spots[(j + k) % n][0] - anchors[order[j]][0],
                                                          spots[(j + k) % n][1] - anchors[order[j]][1])
                                               for j in range(n)))
        spots = [spots[(j + best) % n] for j in range(n)]
    out = [None] * n
    for j, i in enumerate(order):
        out[i] = spots[j]
    return out


def _ring_slots(view, anchors, clear, blockers, sheet):
    """One spot per tip on a ring round the view (handbuilt-cad `asm.place_balloons`, credit: handbuilt-cad, read
    only, ADR-009). Each tip is carried straight out from the ring's centre onto the ring; the spots are then spread
    along the ring, in tip order, until no two are closer than a balloon and its gap. More tips than one ring holds
    go onto nested rings further out. Returns (x, y, side) per tip, in tip order."""
    x, y, w, h = view
    pad = max(PAD, clear + 1.3)
    gap = 2.0 * clear
    cx, cy = x + w / 2.0, y + h / 2.0
    order = sorted(range(len(anchors)), key=lambda i: math.atan2(anchors[i][1] - cy, anchors[i][0] - cx))
    per0 = 2.0 * ((w + 2 * pad) + (h + 2 * pad))
    tiers = max(1, int(math.ceil(len(anchors) * gap * 1.45 / per0)))
    out = [None] * len(anchors)
    while True:
        spots = []
        for t in range(tiers):
            grow = pad + t * (gap + 1.0)
            ring = (x - grow, y - grow, x + w + grow, y + h + grow)
            members = order[t::tiers]
            spots += list(zip(members, _spread_on_ring(ring, [anchors[i] for i in members], gap * 1.45)))
        if tiers >= 8 or _spots_clear(spots, gap):
            break
        tiers += 1
    for i, (sx, sy, side) in spots:
        out[i] = (sx, sy, side)
    return out


def _spots_clear(spots, gap):
    pts = [(p[0], p[1]) for _i, p in spots]
    for a in range(len(pts)):
        for b in range(a + 1, len(pts)):
            if math.hypot(pts[a][0] - pts[b][0], pts[a][1] - pts[b][1]) < gap - 0.05:
                return False
    return True


def _spread_on_ring(ring, anchors, spacing):
    """Spots on the rectangle `ring` (x0, y0, x1, y1), one per anchor, each first where the line from the centre to
    its anchor meets the ring, then pushed apart along the ring (order kept) until each pair is `spacing` apart."""
    x0, y0, x1, y1 = ring
    W, H = x1 - x0, y1 - y0
    per = 2.0 * (W + H)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    if not anchors:
        return []

    def to_ring(p):
        dx, dy = p[0] - cx, p[1] - cy
        if abs(dx) < 1e-9 and abs(dy) < 1e-9:
            dx = 1.0
        t = min((W / 2.0) / abs(dx) if dx else 1e9, (H / 2.0) / abs(dy) if dy else 1e9)
        qx, qy = cx + dx * t, cy + dy * t
        if abs(qy - y0) < 1e-6:
            return qx - x0
        if abs(qx - x1) < 1e-6:
            return W + (qy - y0)
        if abs(qy - y1) < 1e-6:
            return W + H + (x1 - qx)
        return 2 * W + H + (y1 - qy)

    def from_ring(s):
        s %= per
        if s < W:
            return x0 + s, y0, 'bottom'
        s -= W
        if s < H:
            return x1, y0 + s, 'right'
        s -= H
        if s < W:
            return x1 - s, y1, 'top'
        s -= W
        return x0, y1 - s, 'left'

    pos = [to_ring(a) for a in anchors]
    ids = list(range(len(pos)))
    n = len(pos)
    for _pass in range(3000):
        pairs = sorted(zip(pos, ids))
        pos = [p for p, _i in pairs]
        ids = [i for _p, i in pairs]
        moved = False
        for k in range(n if n > 1 else 0):
            j = (k + 1) % n
            d = (pos[j] - pos[k]) % per
            if d < spacing - 1e-6:
                push = (spacing - d) / 2.0 + 0.01
                pos[k] -= push
                pos[j] += push
                moved = True
        pos = [p % per for p in pos]
        if not moved:
            break
    out = [None] * n
    for p, i in zip(pos, ids):
        out[i] = from_ring(p)
    return out


def crosses(p1, p2, p3, p4):
    """True when segment p1-p2 crosses segment p3-p4 (handbuilt-cad `asm._cross`)."""
    def o(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return o(p1, p2, p3) * o(p1, p2, p4) < 0 and o(p3, p4, p1) * o(p3, p4, p2) < 0


def untangle(placed, passes=200):
    """Swap the balloons of any two leaders that cross. Two crossing straight leaders swapped never cross and are
    shorter together, so this ends. placed: (x, y, ax, ay, side) tuples; the tips stay, the balloons move."""
    placed = list(placed)
    for _pass in range(passes):
        swapped = False
        for i in range(len(placed)):
            for j in range(i + 1, len(placed)):
                a, b = placed[i], placed[j]
                if crosses((a[0], a[1]), (a[2], a[3]), (b[0], b[1]), (b[2], b[3])):
                    placed[i] = (b[0], b[1], a[2], a[3], b[4])
                    placed[j] = (a[0], a[1], b[2], b[3], a[4])
                    swapped = True
        if not swapped:
            break
    return placed


def _through(p, q, r):
    """True when the leader of p runs through the circle of radius r round balloon q."""
    dx, dy = p[2] - p[0], p[3] - p[1]
    t = max(0.0, min(1.0, ((q[0] - p[0]) * dx + (q[1] - p[1]) * dy) / ((dx * dx + dy * dy) or 1.0)))
    return math.hypot(p[0] + t * dx - q[0], p[1] + t * dy - q[1]) < r


def off_bubbles(placed, r, passes=20):
    """Swap balloons while that leaves fewer leaders running through another balloon or across another leader."""
    placed = list(placed)

    def trouble(i, j):
        bad = 0
        for a in (i, j):
            for k, o in enumerate(placed):
                if k == a or (a == j and k == i):
                    continue
                p = placed[a]
                bad += _through(p, o, r) + _through(o, p, r) + crosses(p[:2], p[2:4], o[:2], o[2:4])
        return bad
    for _pass in range(passes):
        swapped = False
        for i in range(len(placed)):
            for j in range(i + 1, len(placed)):
                before = trouble(i, j)
                if not before:
                    continue
                a, b = placed[i], placed[j]
                placed[i], placed[j] = (b[0], b[1], a[2], a[3], b[4]), (a[0], a[1], b[2], b[3], a[4])
                if trouble(i, j) < before:
                    swapped = True
                else:
                    placed[i], placed[j] = a, b
        if not swapped:
            break
    return placed


_SETTLE_OFFSETS = sorted(((2.0 * dx, 2.0 * dy) for dx in range(-30, 31) for dy in range(-30, 31) if dx or dy),
                         key=lambda d: (d[0] * d[0] + d[1] * d[1], d))


LOOKS = 100     # how often a balloon of one view is looked at to make room for another, at most: a few seconds


def hull(points):
    """The convex outline round the points, corners in order."""
    pts = sorted(set((round(float(x), 3), round(float(y), 3)) for x, y in points))
    if len(pts) < 3:
        return pts

    def side(points):
        out = []
        for p in points:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return side(pts) + side(pts[::-1])


def _hits_hull(x, y, r, outline):
    """True when the circle at (x, y) touches the convex outline or lies in it."""
    inside, near = True, False
    for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1]):
        dx, dy = x1 - x0, y1 - y0
        inside = inside and dx * (y - y0) - dy * (x - x0) >= 0
        t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / ((dx * dx + dy * dy) or 1.0)))
        near = near or math.hypot(x0 + t * dx - x, y0 + t * dy - y) < r
    return near or inside


def _cuts(a, b, box):
    """True when the straight line a-b passes through the rectangle."""
    if any(box[0] < p[0] < box[2] and box[1] < p[1] < box[3] for p in (a, b)):
        return True
    c = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]
    return any(crosses(a, b, c[i], c[(i + 1) % 4]) for i in range(4))


def settle(placed, text, blockers, sheet, clear, frame=None, outline=None, fixed=(), only=None):
    """placed (x, y, ax, ay) with each balloon whose leader runs through the box `text` (the view's caption), another
    balloon or another leader moved the shortest way to a place where it does none of that. With no such place it takes
    one where a single neighbor is in the way, and that neighbor moves on, two of them at most (ADR-345); else it stays.
    frame, outline: the balloons' own view, its rectangle and the outline round its lines. With them a leader that runs
    over anything else on the sheet (another view, a dimension, a table) gets the place nearest its tip instead, which
    may be a free corner of its own view's rectangle (ADR-188).
    fixed: the engineer's own, (x, y, ax, ay): in the way like the others and never moved. only: the places in `placed` to look at;
    the others move for those alone."""
    fixed = [tuple(p) for p in fixed]
    others = [b for b in blockers if frame and tuple(b) != tuple(frame) and b != text]
    loose = others + ([text] if text else [])

    def clash(p, o):
        return _through(p, o, clear) or _through(o, p, clear) or crosses(p[:2], p[2:], o[:2], o[2:])

    def bad(p, rest):
        return bool(text and _cuts(p[:2], p[2:], text)) or any(clash(p, o) for o in rest)

    def over(p):
        return any(_cuts(p[:2], p[2:], box) for box in others)

    rooms, looks = {}, [LOOKS]

    def spots_of(p):
        """The spots round a balloon that are clear of all but the other balloons, nearest first."""
        if p not in rooms:
            spots = ((p[0] + dx, p[1] + dy, p[2], p[3]) for dx, dy in _SETTLE_OFFSETS)
            rooms[p] = [q for q in spots if _free(q[0], q[1], blockers, (), sheet[0], sheet[1], clear) and not bad(q, ()) and not over(q)]
        return rooms[p]

    def aside(placed, i, turns, held=()):
        """The balloons with number i at a clean place, a neighbor moved out of its way; None when that does not work out."""
        tries = {}
        looks[0] -= 1
        ax, ay = placed[i][2:]
        rest = [(k, o, min(o[0], o[2]) - 2 * clear, max(o[0], o[2]) + 2 * clear, min(o[1], o[3]) - 2 * clear, max(o[1], o[3]) + 2 * clear)
                for k, o in enumerate(placed + fixed) if k != i]
        for q in spots_of(placed[i]):
            x, y = q[:2]
            near = []
            for k, o, x0, x1, y0, y1 in rest:
                if x < x0 and ax < x0 or x > x1 and ax > x1 or y < y0 and ay < y0 or y > y1 and ay > y1:
                    continue            # nowhere near each other
                if (x - o[0]) ** 2 + (y - o[1]) ** 2 < 4 * clear * clear or clash(q, o):
                    near.append(k)
                    if len(near) > 1:
                        break
            if not near:
                return placed[:i] + [q] + placed[i + 1:]
            k = near[0]
            if len(near) == 1 and turns and k < len(placed) and k not in held and tries.get(k, 0) < 3 and looks[0] > 0:
                tries[k] = tries.get(k, 0) + 1
                new = aside(placed[:i] + [q] + placed[i + 1:], k, turns - 1, held + (i,))
                if new:
                    return new
        return None
    placed = [tuple(p) for p in placed]
    for i in range(len(placed)) if only is None else only:
        p = placed[i]
        rest = placed[:i] + placed[i + 1:] + fixed
        astray = over(p)
        if not astray and not bad(p, rest):
            continue
        centers = [o[:2] for o in rest]
        spots = [(p[0] + dx, p[1] + dy, p[2], p[3]) for dx, dy in _SETTLE_OFFSETS]
        if astray and outline:
            near = [(p[2] + dx, p[3] + dy, p[2], p[3]) for dx, dy in _SETTLE_OFFSETS]
            spots = [q for q in near if not _hits_hull(q[0], q[1], clear, outline)] + spots
        for n, q in enumerate(spots):
            room = loose if n < len(spots) - len(_SETTLE_OFFSETS) else blockers
            if _free(q[0], q[1], room, centers, sheet[0], sheet[1], clear) and not bad(q, rest) and not over(q):
                placed[i] = q
                break
        else:
            placed = aside(placed, i, 1) or aside(placed, i, 2) or placed
    return placed


TIP_MIN_SEP = 4.0  # leader tips at least this far apart on the page (mm), else "crowded" (handbuilt-cad asm.py)


def balloon_counts(placed, radius):
    """{'placed', 'overlaps', 'crowded', 'crossings'} for one view's balloons (handbuilt-cad `BalloonLog`,
    DRAWING-RULES 27 and 30). placed: (x, y, ax, ay) tuples; radius: the balloon radius."""
    out = {'placed': len(placed), 'overlaps': 0, 'crowded': 0, 'crossings': 0}
    for i in range(len(placed)):
        for j in range(i + 1, len(placed)):
            a, b = placed[i], placed[j]
            if math.hypot(a[0] - b[0], a[1] - b[1]) < 2 * radius + 0.5:
                out['overlaps'] += 1
            if math.hypot(a[2] - b[2], a[3] - b[3]) < TIP_MIN_SEP * 0.6:
                out['crowded'] += 1
            if crosses((a[0], a[1]), (a[2], a[3]), (b[0], b[1]), (b[2], b[3])):
                out['crossings'] += 1
    return out


def identity(rec):
    """What makes two components one part (Daniel 2026-12-24: "every fastener has the same name you have to look at just
    part numbers mainly", ADR-292): the part number, else the maker's number. What Fusion calls the component counts only
    for a part with neither, and what Fusion fills in by itself is no number."""
    from .bomlink import numberless
    for kind, value in (('pn:', _text(rec, 'part_number', 'pn')), ('mfr:', _text(rec, 'mfr_pn', 'mfr'))):
        if not numberless(value, ''):
            return kind + value
    name = _text(rec, 'name', 'component_name')
    if name:
        return 'name:' + name
    key = _text(rec, 'key')
    if key:
        return 'key:' + key
    return None


def _text(rec, *names):
    for name in names:
        value = rec.get(name)
        if value is not None and str(value).strip() != '':
            return str(value).strip()
    return ''


def _qty(rec):
    value = rec.get('qty', 1)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 1
    return number if number > 0 else 1


def _tips(rec):
    """One tip per instance. qty with no per-instance points repeats the record tip."""
    raw = rec.get('instances')
    if raw:
        out = []
        for item in raw:
            if isinstance(item, dict):
                out.append(item.get('at'))
            else:
                out.append(item)
        return out or [None]
    count = _qty(rec)
    count = int(count) if count == int(count) else 1
    return [rec.get('at') for _i in range(max(1, count))]


def _slots(x, y, w, h, n, pattern):
    pad = PAD
    if pattern == 'top':
        return [_row(x, y + h + pad, w, n, i, 'top', True) for i in range(n)]
    if pattern == 'bottom':
        return [_row(x, y - pad, w, n, i, 'bottom', True) for i in range(n)]
    if pattern == 'left':
        return [_row(x - pad, y, h, n, i, 'left', False) for i in range(n)]
    if pattern == 'right':
        return [_row(x + w + pad, y, h, n, i, 'right', False) for i in range(n)]
    if pattern == 'circular':
        cx, cy = x + w / 2.0, y + h / 2.0
        rad = math.hypot(w / 2.0, h / 2.0) + pad
        slots = []
        for i in range(n):
            ang = math.pi / 2.0 - 2.0 * math.pi * i / n
            slots.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang), 'circular'))
        return slots
    return _square_slots(x, y, w, h, n, pad)


def _row(origin, fixed, span, n, i, side, horizontal):
    t = (i + 0.5) / n
    if horizontal:
        return (origin + span * t, fixed, side)
    return (fixed, origin + span * t, side)


def _square_slots(x, y, w, h, n, pad):
    x0, y0 = x - pad, y - pad
    x1, y1 = x + w + pad, y + h + pad
    edges = (
        ('top', (x0, y1), (x1, y1)),
        ('right', (x1, y1), (x1, y0)),
        ('bottom', (x1, y0), (x0, y0)),
        ('left', (x0, y0), (x0, y1)),
    )
    lengths = [math.hypot(b[0] - a[0], b[1] - a[1]) for _side, a, b in edges]
    total = sum(lengths) or 1.0
    slots = []
    for i in range(n):
        dist = total * (i + 0.5) / n
        acc = 0.0
        for (side, a, b), length in zip(edges, lengths):
            if dist <= acc + length or side == 'left':
                t = 0.0 if length <= 0 else min(1.0, max(0.0, (dist - acc) / length))
                slots.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, side))
                break
            acc += length
    return slots


def _clear(x, y, view, blockers, centers, sheet, clear=CLEAR):
    vx, vy, vw, vh = view
    ox, oy = x - (vx + vw / 2.0), y - (vy + vh / 2.0)
    length = math.hypot(ox, oy) or 1.0
    outward = (ox / length, oy / length)
    along = (-outward[1], outward[0])
    width, height = sheet
    for step, shift in _CLEAR_OFFSETS:
        px = x + outward[0] * step * 2.0 + along[0] * shift * 2.0
        py = y + outward[1] * step * 2.0 + along[1] * shift * 2.0
        if _free(px, py, blockers, centers, width, height, clear):
            return px, py
    edge = _inset(clear)        # a view beside the border: the nearest clear place anywhere on the sheet
    grid = [(edge + i * 3.0, edge + j * 3.0) for i in range(int((width - 2 * edge) / 3.0) + 1)
            for j in range(int((height - 2 * edge) / 3.0) + 1)]
    for px, py in sorted(grid, key=lambda p: math.hypot(p[0] - x, p[1] - y)):
        if _free(px, py, blockers, centers, width, height, clear):
            return px, py
    return min(max(x, edge), width - edge), min(max(y, edge), height - edge)


def _inset(clear):
    """How far a balloon's middle stays from the edge of the paper: its own radius inside the sheet's border."""
    from .model import FRAME_MARGIN
    return FRAME_MARGIN + clear - 1.0


# Nearest first: out from the view up to 80 mm, along its side up to 120 mm either way.
_CLEAR_OFFSETS = sorted(((o, a) for o in range(0, 41) for a in range(-60, 61)),
                        key=lambda p: (p[0] * p[0] + p[1] * p[1], p[0], abs(p[1])))


def _free(x, y, blockers, centers, width, height, clear=CLEAR):
    margin = _inset(clear)
    if x < margin or y < margin or x > width - margin or y > height - margin:
        return False
    for rect in blockers:
        if _hits_rect(x, y, clear, rect):
            return False
    for cx, cy in centers:
        if math.hypot(x - cx, y - cy) < 2.0 * clear:
            return False
    return True


def _hits_rect(cx, cy, r, rect):
    x0, y0, x1, y1 = rect
    nx = min(max(cx, x0), x1)
    ny = min(max(cy, y0), y1)
    return math.hypot(cx - nx, cy - ny) < r


def _tip_xy(view, tip, index, n):
    x, y, w, h = view
    if isinstance(tip, dict) and 'x' in tip and 'y' in tip:
        return float(tip['x']), float(tip['y'])
    if isinstance(tip, (list, tuple)) and len(tip) == 2:
        return x + float(tip[0]) * w, y + float(tip[1]) * h
    cols = int(math.ceil(math.sqrt(n))) or 1
    rows = int(math.ceil(n / float(cols)))
    col = index % cols
    row = index // cols
    return (x + w * (col + 0.5) / cols, y + h * (row + 0.5) / rows)


def _magnetic_lines(placed):
    """One line per pattern side that holds at least two balloons."""
    by_side = {}
    for px, py, _ax, _ay, side in placed:
        by_side.setdefault(side, []).append((px, py))
    lines = []
    for side, pts in by_side.items():
        if len(pts) < 2 or side == 'circular':
            continue
        if side in ('top', 'bottom'):
            y = sum(p[1] for p in pts) / len(pts)
            xs = [p[0] for p in pts]
            lines.append((min(xs), y, max(xs), y))
        else:
            x = sum(p[0] for p in pts) / len(pts)
            ys = [p[1] for p in pts]
            lines.append((x, min(ys), x, max(ys)))
    return lines
