"""Circle and ellipse fits, and closing small gaps between visible runs.

Pure Python so the checks can run without the XQ packages. A hexagon is not
a circle. A closed chain that is round becomes a circle. In a trimetric view
a closed chain that is an ellipse becomes an ellipse.
"""
import math


def _near(a, b, tol):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def bridge_gaps(polylines, tol, deep=None):
    """Join polylines whose ends lie within tol. Short breaks in a visible edge close up.

    A spatial hash finds the same neighbor the old scan found: the lowest
    unused index, and the same end-to-end order. The result matches that scan.
    A joined polyline leaves the hash, so a crowded corner (thousands of
    silhouette pieces) is not scanned again for every join.

    deep: the points carry more than x, y (their place in the model). Where two pieces meet on paper but lie farther
    apart than this in the model, both ends stay, so neither piece is pulled to the other's depth.
    """
    from collections import deque
    unused = [list(p) for p in polylines if len(p) >= 2]
    n = len(unused)
    cell = tol if tol > 0 else 1e-12
    floor = math.floor
    buckets = {}
    homes = []

    def _cell(p):
        return (int(floor(p[0] / cell)), int(floor(p[1] / cell)))

    for i, pts in enumerate(unused):
        c0 = _cell(pts[0])
        c1 = _cell(pts[-1])
        buckets.setdefault(c0, set()).add(i)
        if c1 != c0:
            buckets.setdefault(c1, set()).add(i)
        homes.append((c0, c1))

    def _take(i):
        for c in homes[i]:
            bucket = buckets.get(c)
            if bucket is not None:
                bucket.discard(i)

    def _first(head, tail):
        """The lowest index whose start or end lies within tol of head or tail (the old scan's pick)."""
        best = None
        hx, hy = head[:2]
        tx, ty = tail[:2]
        for end in (tail, head):
            cx, cy = _cell(end)
            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    bucket = buckets.get((cx + dx, cy + dy))
                    if not bucket:
                        continue
                    for j in bucket:
                        if best is not None and j >= best:
                            continue
                        other = unused[j]
                        ax, ay = other[0][:2]
                        bx, by = other[-1][:2]
                        if ((abs(tx - ax) <= tol and abs(ty - ay) <= tol)
                                or (abs(tx - bx) <= tol and abs(ty - by) <= tol)
                                or (abs(hx - bx) <= tol and abs(hy - by) <= tol)
                                or (abs(hx - ax) <= tol and abs(hy - ay) <= tol)):
                            best = j
        return best

    def _drop(p, q):
        """1 when the ends are one point and one of them goes, 0 when both stay."""
        return int(deep is None or all(abs(u - v) <= deep for u, v in zip(p[2:], q[2:])))

    out = []
    for i in range(n):
        if not homes[i]:
            continue  # joined into an earlier polyline
        _take(i)
        homes[i] = ()
        pts = deque(unused[i])
        while True:
            j = _first(pts[0], pts[-1])
            if j is None:
                break
            other = unused[j]
            if _near(pts[-1], other[0], tol):
                pts.extend(other[_drop(pts[-1], other[0]):])
            elif _near(pts[-1], other[-1], tol):
                pts.extend(reversed(other[:len(other) - _drop(pts[-1], other[-1])]))
            elif _near(pts[0], other[-1], tol):
                pts.extendleft(reversed(other[:len(other) - _drop(pts[0], other[-1])]))
            else:
                pts.extendleft(other[_drop(pts[0], other[0]):])
            _take(j)
            homes[j] = ()
        pts = list(pts)
        if _near(pts[0], pts[-1], tol) and len(pts) > 2 and _drop(pts[0], pts[-1]):
            pts[-1] = pts[0]
        out.append(pts)
    return out


def _solve3(rows, rhs):
    m = [list(rows[i]) + [rhs[i]] for i in range(3)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda row: abs(m[row][col]))
        m[col], m[pivot] = m[pivot], m[col]
        if abs(m[col][col]) < 1e-14:
            return None
        scale = m[col][col]
        for j in range(col, 4):
            m[col][j] /= scale
        for row in range(3):
            if row == col:
                continue
            factor = m[row][col]
            for j in range(col, 4):
                m[row][j] -= factor * m[col][j]
    return [m[i][3] for i in range(3)]


def _circle(pts):
    """Kasa circle fit. Returns (cx, cy, r) or None."""
    n = float(len(pts))
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sxx = sxy = sx = syy = sy = sz = sxz = syz = 0.0
    for x0, y0 in pts:
        x, y = x0 - mx, y0 - my
        xx, yy = x * x, y * y
        sx += x
        sy += y
        sxx += xx
        syy += yy
        sxy += x * y
        sz += xx + yy
        sxz += x * (xx + yy)
        syz += y * (xx + yy)
    sol = _solve3(((sxx, sxy, sx), (sxy, syy, sy), (sx, sy, n)), (-sxz, -syz, -sz))
    if not sol:
        return None
    d, e, f = sol
    cx, cy = -d / 2.0, -e / 2.0
    r2 = cx * cx + cy * cy - f
    if r2 <= 1e-8:
        return None
    return (cx + mx, cy + my, math.sqrt(r2))


def _flat(pts, tol):
    a = pts[0]
    b = max(pts, key=lambda p: (p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2)
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1.0
    return max(abs(dx * (p[1] - a[1]) - dy * (p[0] - a[0])) / length for p in pts) <= tol


def _sagitta_ok(pts, cx, cy, r, tol, closed):
    seq = list(pts)
    if closed:
        seq = seq + [seq[0]]
    for a, b in zip(seq, seq[1:]):
        mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        if abs(math.hypot(mx - cx, my - cy) - r) > tol:
            return False
        if abs(math.hypot(a[0] - cx, a[1] - cy) - r) > tol:
            return False
    return True


def fit_circle(pts, tol):
    """A full circle, or None. An open chain is never a circle. Flats stay polylines."""
    ring = list(pts)
    closed = len(ring) > 2 and _near(ring[0], ring[-1], tol)
    if not closed:
        return None
    ring = ring[:-1]
    if len(ring) < 6 or _flat(pts, tol):
        return None
    got = _circle(ring)
    if not got:
        return None
    cx, cy, r = got
    if r < 1e-3 or r > 1e6:
        return None
    # 0.11 of the radius: an octagon passes, a hexagon (0.134) does not.
    limit = max(tol, 0.11 * r)
    if not _sagitta_ok(ring, cx, cy, r, limit, True):
        return None
    if not _goes_around(ring, cx, cy):
        return None
    return {'kind': 'circle', 'c': (cx, cy), 'r': r}


def _goes_around(ring, cx, cy, max_gap=math.radians(75.0)):
    """True when the points go all the way around the center.

    A thin loop that folds back along a short curve can sit close to a big
    circle, but its points cover only a small part of it. That is not a circle.
    """
    angles = sorted(math.atan2(p[1] - cy, p[0] - cx) for p in ring)
    if len(angles) < 3:
        return False
    gaps = [b - a for a, b in zip(angles, angles[1:])]
    gaps.append(angles[0] + 2.0 * math.pi - angles[-1])
    return max(gaps) <= max_gap


def _wrap(d):
    """An angle step folded into (-pi, pi]: the short way round."""
    twopi = 2.0 * math.pi
    d = math.fmod(d, twopi)
    if d > math.pi:
        d -= twopi
    elif d <= -math.pi:
        d += twopi
    return d


def unwrapped(angles):
    """The angles in chain order, unwrapped: each step is the short way round from the one before, so the last
    value minus the first is the chain's real turn (counter-clockwise positive), however it zigzags."""
    out = [angles[0]]
    for a in angles[1:]:
        out.append(out[-1] + _wrap(a - out[-1]))
    return out


def sweep_of(angles, slack=0.0):
    """(start, end) of the one arc that runs through the angles in chain order, or None.

    The turn is the sum of the wrapped steps (the unwrapped extent), never a guess from one middle sample: a chain
    that zigzags back and forth still turns the way it goes overall. A chain that runs back past its own start or
    on past its own end by more than `slack` radians (out along an arc and back again) is not one arc: None."""
    if len(angles) < 2:
        return None
    run = unwrapped(angles)
    start, end = run[0], run[-1]
    lo, hi = min(start, end) - slack, max(start, end) + slack
    if min(run) < lo or max(run) > hi:
        return None
    return start, end


CHORD_TOL_MM = 0.005  # most a printed chord may stray from its true circle, mm on paper
MAX_SEGMENTS = 2048


def segments_for(r, sweep=2 * math.pi, tol=CHORD_TOL_MM):
    """Straight pieces needed so a curve of radius r (mm on paper) over `sweep` radians stays within tol of the
    true curve. A hole then prints round at any size and scale."""
    r = abs(float(r))
    sweep = abs(float(sweep))
    if r <= tol:
        return max(2, int(math.ceil(sweep / (math.pi / 4))))
    step = 2.0 * math.acos(1.0 - tol / r)
    return int(min(MAX_SEGMENTS, max(8, math.ceil(sweep / step))))


def arc_points(line, n=24):
    """Points along an arc from a0 to a1. a1 may be less than a0."""
    cx, cy = line['c']
    r = line['r']
    a0, a1 = line['a0'], line['a1']
    steps = max(2, int(n))
    pts = []
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return pts


def arc_box(line):
    """(x0, y0, x1, y1) of an arc, exactly: its ends and every top, bottom, left or right point it runs through. Evenly
    spaced points miss those, and a size read from them is short (a R8 clip printed 15.86 high, not 16)."""
    a0, a1 = sorted((line['a0'], line['a1']))
    quarter = math.pi / 2
    turns = [k * quarter for k in range(int(math.ceil(a0 / quarter)), int(math.floor(a1 / quarter)) + 1)]
    (cx, cy), r = line['c'], line['r']
    xs = [cx + r * math.cos(t) for t in [a0, a1] + turns]
    ys = [cy + r * math.sin(t) for t in [a0, a1] + turns]
    return (min(xs), min(ys), max(xs), max(ys))


def fit_arc(pts, tol):
    """An open arc, or None. A gentle curve is not a giant circle."""
    ring = list(pts)
    if len(ring) > 2 and _near(ring[0], ring[-1], tol):
        return None
    if len(ring) < 6 or _flat(ring, tol):
        return None
    got = _circle(ring)
    if not got:
        return None
    cx, cy, r = got
    diag = 0.0
    for p in ring:
        diag = max(diag, math.hypot(p[0] - ring[0][0], p[1] - ring[0][1]))
    if r < 1e-3 or r > max(50.0, 8.0 * max(diag, 1e-6)):
        return None
    residual = max(abs(math.hypot(p[0] - cx, p[1] - cy) - r) for p in ring)
    if residual > max(tol, 0.02 * max(diag, 1e-6)):
        return None
    if not _sagitta_ok(ring, cx, cy, r, max(tol, 0.11 * r), False):
        return None
    # The way the chain turns: the sum of its wrapped steps (sweep_of). A little back-step is sample noise; more
    # than that means the chain goes out and back, which no single arc draws.
    angles = [math.atan2(p[1] - cy, p[0] - cx) for p in ring]
    got = sweep_of(angles, slack=max(tol, 0.01 * diag) / r)
    if got is None:
        return None
    start, end = got
    if abs(end - start) < 1e-3 or abs(end - start) > 2.0 * math.pi - 0.05:
        return None
    return {'kind': 'arc', 'c': (cx, cy), 'r': r, 'a0': start, 'a1': end}


def fit_ellipse(pts, tol):
    """An ellipse dict for a closed chain that is not a circle, or None."""
    ring = list(pts)
    if not (len(ring) > 2 and _near(ring[0], ring[-1], tol)):
        return None
    ring = ring[:-1]
    if len(ring) < 8:
        return None
    n = float(len(ring))
    cx = sum(p[0] for p in ring) / n
    cy = sum(p[1] for p in ring) / n
    sxx = syy = sxy = 0.0
    for x, y in ring:
        dx, dy = x - cx, y - cy
        sxx += dx * dx
        syy += dy * dy
        sxy += dx * dy
    sxx /= n
    syy /= n
    sxy /= n
    tr = sxx + syy
    disc = math.sqrt(max(0.0, tr * tr / 4.0 - (sxx * syy - sxy * sxy)))
    l1 = tr / 2.0 + disc
    l2 = tr / 2.0 - disc
    if l2 <= 1e-9:
        return None
    if abs(sxy) < 1e-9 and abs(l1 - sxx) < 1e-9:
        phi = 0.0
    elif abs(sxy) < 1e-9:
        phi = math.pi / 2.0
    else:
        phi = math.atan2(l1 - sxx, sxy)
    rx, ry = math.sqrt(2.0 * l1), math.sqrt(2.0 * l2)
    if ry > rx:
        rx, ry = ry, rx
        phi += math.pi / 2.0
    if ry > 0.92 * rx or ry < 0.2 * rx:
        return None
    c, s = math.cos(phi), math.sin(phi)
    seq = ring + [ring[0]]
    for i, (x, y) in enumerate(ring):
        if abs(_rho(x, y, cx, cy, rx, ry, c, s) - 1.0) > 0.11:
            return None
        mx = (seq[i][0] + seq[i + 1][0]) / 2.0
        my = (seq[i][1] + seq[i + 1][1]) / 2.0
        if abs(_rho(mx, my, cx, cy, rx, ry, c, s) - 1.0) > 0.11:
            return None
    return {'kind': 'ellipse', 'c': (cx, cy), 'rx': rx, 'ry': ry, 'rot': phi}


def _major_angle(ax, ay, bx, by):
    """Angle of the long axis. The conjugate-radius formula's parameter is not that angle."""
    t = 0.5 * math.atan2(2.0 * (ax * bx + ay * by), (ax * ax + ay * ay) - (bx * bx + by * by))
    ct, st = math.cos(t), math.sin(t)
    px, py = ct * ax + st * bx, ct * ay + st * by
    qx, qy = -st * ax + ct * bx, -st * ay + ct * by
    if px * px + py * py < qx * qx + qy * qy:
        px, py = qx, qy
    if px * px + py * py < 1e-18:
        return 0.0
    return math.atan2(py, px)


def _rho(x, y, cx, cy, rx, ry, c, s):
    dx, dy = x - cx, y - cy
    u = c * dx + s * dy
    v = -s * dx + c * dy
    return math.hypot(u / rx, v / ry)


# A real circle turned a little is an oval with its true size, not a round of the mean size (ADR-265).
FACING = 0.9995         # short over long axis: rounder than this (2 degrees of turn) is a circle
EDGE_ON = 0.003         # flatter than this is a line


def analytic_curve(origin, xdir, ydir, radius, u0, u1, right, up, style, partial=False):
    """A circle, ellipse, or arc from the real edge, projected into the view.

    origin, xdir and ydir are the circle's center and two axis directions in
    model space. right and up are the view axes. A full circle facing the
    viewer stays a circle. Tilted, it is an ellipse. Edge-on, it is a line.
    A partial span that still looks round is an arc. A tilted partial span
    stays points on that true curve.
    """
    def dot(a, b):
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    cx, cy = dot(origin, right), dot(origin, up)
    ax, ay = radius * dot(xdir, right), radius * dot(xdir, up)
    bx, by = radius * dot(ydir, right), radius * dot(ydir, up)
    q = ax * ax + ay * ay + bx * bx + by * by
    area = ax * by - ay * bx
    disc = max(0.0, q * q - 4.0 * area * area)
    root = math.sqrt(disc)
    rx = math.sqrt(max(0.0, (q + root) / 2.0))
    ry = math.sqrt(max(0.0, (q - root) / 2.0))
    if rx < 1e-6:
        return None
    span = abs(u1 - u0)
    full = span >= 2.0 * math.pi - 0.25 and not partial
    if ry < max(EDGE_ON * rx, 0.005):
        # The circle is edge-on, so it draws as a line. A full circle spans the
        # diameter. A partial arc spans only where its own points land, so a short
        # piece of a big arc stays short.
        if ax * ax + ay * ay >= bx * bx + by * by:
            dx, dy = ax, ay
        else:
            dx, dy = bx, by
        if span >= 2.0 * math.pi - 1e-6:
            p0, p1 = (cx - dx, cy - dy), (cx + dx, cy + dy)
        else:
            length = math.hypot(dx, dy)
            ux, uy = dx / length, dy / length
            steps = max(8, int(span / 0.02) + 1)
            ts = []
            for k in range(steps + 1):
                u = u0 + (u1 - u0) * k / steps
                px = ax * math.cos(u) + bx * math.sin(u)
                py = ay * math.cos(u) + by * math.sin(u)
                ts.append(px * ux + py * uy)
            t0, t1 = min(ts), max(ts)
            p0, p1 = (cx + t0 * ux, cy + t0 * uy), (cx + t1 * ux, cy + t1 * uy)
        return {'kind': 'poly', 'pts': [p0, p1], 'style': style, 'closed': False, 'analytic': True}
    if full and ry > FACING * rx:
        return {'kind': 'circle', 'c': (cx, cy), 'r': (rx + ry) / 2.0, 'style': style, 'analytic': True}
    if full:
        return {
            'kind': 'ellipse', 'c': (cx, cy), 'rx': rx, 'ry': ry,
            'rot': _major_angle(ax, ay, bx, by),
            'style': style, 'analytic': True,
        }
    if ry > FACING * rx:
        def _ang(t):
            return math.atan2(
                math.cos(t) * ay + math.sin(t) * by,
                math.cos(t) * ax + math.sin(t) * bx)
        a0, a1 = sweep_of([_ang(u0 + (u1 - u0) * k / 8.0) for k in range(9)])
        return {
            'kind': 'arc', 'c': (cx, cy), 'r': (rx + ry) / 2.0, 'a0': a0, 'a1': a1,
            'style': style, 'analytic': True,
        }
    steps = max(8, int(span / (math.pi / 90.0)))      # every 2 degrees: at 5 the corners showed on a big view
    pts = []
    for i in range(steps + 1):
        t = u0 + (u1 - u0) * i / steps
        ct, st = math.cos(t), math.sin(t)
        pts.append((cx + ct * ax + st * bx, cy + ct * ay + st * by))
    closed = _near(pts[0], pts[-1], 1e-6)
    return {'kind': 'poly', 'pts': pts, 'style': style, 'closed': closed, 'analytic': True}


def _fits_view(item, max_r):
    """A circle or arc bigger than the view is not a real edge."""
    if not item or not max_r:
        return item
    if item.get('kind') in ('circle', 'arc') and item['r'] > max_r:
        return None
    if item.get('kind') == 'ellipse' and max(item['rx'], item['ry']) > max_r:
        return None
    return item


def fit_chain(pts, style, ellipses=False, tol=0.05, curves=True, max_r=None, not_circle=False, not_arc=False):
    """A circle, an ellipse, or a polyline. Hidden styles are not used.

    curves=False keeps the polyline. Quick Look uses that, so a coarse sample
    cannot turn into an extra ring. max_r is the view's long side. A fitted
    circle or arc larger than that stays the polyline it was fitted from.
    """
    if style in ('hid', 'hidden', 'dash'):
        return None
    style = 'thin' if style in ('tan', 'thin') else 'ctr' if style == 'ctr' else 'vis'
    if not curves:
        closed = len(pts) > 2 and _near(pts[0], pts[-1], tol)
        return {'kind': 'poly', 'pts': [tuple(p) for p in pts], 'style': style, 'closed': closed}
    # not_circle / not_arc: the caller already proved the chain is no circle / no arc (vieweng.xq._fit_chain_fast).
    circ = None if not_circle else _fits_view(fit_circle(pts, tol), max_r)
    if circ:
        circ['style'] = style
        return circ
    arc = None if not_arc else _fits_view(fit_arc(pts, tol), max_r)
    if arc:
        arc['style'] = style
        return arc
    if ellipses:
        ell = _fits_view(fit_ellipse(pts, tol), max_r)
        if ell:
            ell['style'] = style
            return ell
    closed = len(pts) > 2 and _near(pts[0], pts[-1], tol)
    return {'kind': 'poly', 'pts': [tuple(p) for p in pts], 'style': style, 'closed': closed}
