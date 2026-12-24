"""What a hole is and where a part sits in it, from the hole's outline alone. Plain Python, centimetres; no Fusion.

A hole is read along its axis as parts: (t0, r0, t1, r1), the radius r0 at t0 and r1 at t1, t0 < t1. describe() finds
the body (the threaded or narrowest part, where the screw goes), the side the head goes on, and turns the outline into
steps by depth from that side. seat() says how far out of the hole a part sits, and what does not suit the hole."""
import math

from . import fastener_core as fc

TOL = 1e-4          # cm
POCKET = 4.0        # a part this many times wider than the body is a pocket the hole starts in, not the hole
COUNTERSINK = 1.5   # a cone that widens at least this many times takes a flat head; a smaller one is a chamfer
COUNTERBORE = 1.2
GROOVE = 2.0        # a wide stretch between two equal bores is a groove up to this many bore radii long


class Part:
    """One stretch of the hole wall. kind: 'cylinder', 'cone' or 'round' (a fillet). thread: designation or None."""

    def __init__(self, t0, r0, t1, r1, kind='cylinder', thread=None):
        self.t0, self.r0, self.t1, self.r1, self.kind, self.thread = t0, r0, t1, r1, kind, thread

    low = property(lambda self: min(self.r0, self.r1))
    high = property(lambda self: max(self.r0, self.r1))
    mid = property(lambda self: (self.t0 + self.t1) / 2.0)


class Shape:
    """steps: [(depth0, r0, depth1, r1)] from the mouth inward. body_r, body_depth: the body's radius and start.
    recess: 'countersunk', 'counterbored' or None. floor: the counterbore's depth. half_angle: the countersink's,
    radians. unclear: why no size can be told from the hole, or None."""

    def __init__(self, steps, body_r, body_depth, thread=None, recess=None, floor=0.0, half_angle=None, unclear=None):
        self.steps, self.body_r, self.body_depth, self.thread = steps, body_r, body_depth, thread
        self.recess, self.floor, self.half_angle, self.unclear = recess, floor, half_angle, unclear


def tidy(parts):
    """Join the faces of one bore (a bore split in two, or cut by a groove), and drop what lies outside a narrower
    part: the groove itself, or the root of a modeled thread."""
    out = []
    for p in sorted(parts, key=lambda p: (p.kind != 'cylinder', p.r0, p.t0)):
        same = next((q for q in out if q.kind == p.kind and abs(q.r0 - p.r0) < TOL and abs(q.r1 - p.r1) < TOL and (
            p.t0 - q.t1 < GROOVE * p.r0 and q.t0 - p.t1 < GROOVE * p.r0 if p.kind == 'cylinder'
            else abs(q.t0 - p.t0) < TOL and abs(q.t1 - p.t1) < TOL)), None)
        if same is None:
            out.append(Part(p.t0, p.r0, p.t1, p.r1, p.kind, p.thread))
        else:
            same.t0, same.t1, same.thread = min(same.t0, p.t0), max(same.t1, p.t1), same.thread or p.thread
    keep = [p for p in out if not any(q is not p and q.high < p.high - TOL and q.t0 + TOL < p.mid < q.t1 - TOL for q in out)]
    return sorted(keep, key=lambda p: (p.t0, p.t1))


def body_of(parts, t):
    """The part the screw goes in: the threaded one, else the narrowest bore (the one nearest `t` when two are equal),
    else the small end of a cone."""
    bores = [p for p in parts if p.kind == 'cylinder']
    bores = [p for p in bores if p.thread] or bores
    if bores:
        r = min(p.r0 for p in bores)
        return min((p for p in bores if p.r0 < r + TOL), key=lambda p: max(p.t0 - t, t - p.t1, 0.0))
    if not parts:
        return None
    p = min(parts, key=lambda p: p.low)
    end = p.t0 if p.r0 < p.r1 else p.t1
    return Part(end, p.low, end, p.low, 'cylinder', p.thread)


def _beyond(parts, body, up):
    """(parts on one side of the body that belong to its hole, nearest first; True when something wider ends it)."""
    side = [p for p in parts if p is not body and (p.mid > body.mid if up else p.mid < body.mid)]
    side.sort(key=lambda p: p.mid, reverse=not up)
    out, widest = [], body.r0
    for p in side:
        near = p.r0 if up else p.r1
        if near > POCKET * body.r0:
            return out, True
        if p.low < widest - TOL and widest > body.r0 + TOL:     # wide, then narrow again: a room with another hole behind
            while out and out[-1].high > body.r0 + TOL:
                out.pop()
            return out, True
        out.append(p)
        widest = max(widest, p.high)
    return out, False


def _wide(side, body):
    return max([p.high for p in side] + [0.0]) >= COUNTERSINK * body.r0


def _mm(r):
    return '%g mm' % round(r * 20.0, 2)


def describe(parts, t, open_low=True, open_high=True, flip=False):
    """(Shape, mouth t, +1 when the hole goes in the way t grows, else -1), or None when there is no hole.
    t: where the engineer picked, along the axis. open_low, open_high: whether that end of the whole outline is open. The head goes on the side of the body that was picked; a hole open at one
    end only takes it there. flip: use the other end. Returns None for flip when the other end is closed."""
    parts = tidy(parts)
    body = body_of(parts, t)
    if body is None:
        return None
    low, stopped = _beyond(parts, body, False)
    open_low = open_low or stopped
    high, stopped = _beyond(parts, body, True)
    open_high = open_high or stopped
    if open_low != open_high:
        from_low = open_low
    elif body.t1 - body.t0 > TOL and t <= body.t0 + TOL:
        from_low = True
    elif body.t1 - body.t0 > TOL and t >= body.t1 - TOL:
        from_low = False
    elif t < body.t0 - TOL or t > body.t1 + TOL:
        from_low = t < body.t0
    elif _wide(low, body) != _wide(high, body):
        from_low = _wide(low, body)
    else:
        from_low = t - body.t0 <= body.t1 - t
    if flip:
        if not (open_high if from_low else open_low):
            return None
        from_low = not from_low
    head, tail = (low, high) if from_low else (high, low)
    row = list(reversed(head)) + [body] + tail
    mouth = (min if from_low else max)([p.t0 if from_low else p.t1 for p in head + [body]])
    sign = 1 if from_low else -1
    steps = []
    for p in row:
        a, b = ((p.t0, p.r0), (p.t1, p.r1)) if from_low else ((p.t1, p.r1), (p.t0, p.r0))
        steps.append((abs(a[0] - mouth), a[1], abs(b[0] - mouth), b[1]))
    depth = steps[len(head)][0]
    cones = [p for p in head if p.kind == 'cone' and p.high >= COUNTERSINK * p.low]
    bores = [p for p in head if p.kind == 'cylinder' and p.r0 >= COUNTERBORE * body.r0]
    recess = 'countersunk' if cones else 'counterbored' if bores else None
    half = math.atan2(cones[0].high - cones[0].low, cones[0].t1 - cones[0].t0) if cones else None
    floor = max([max(abs(p.t0 - mouth), abs(p.t1 - mouth)) for p in bores] + [0.0])
    return Shape(steps, body.r0, depth, body.thread, recess, floor, half, _unclear(parts, head, body)), mouth, sign


def _unclear(parts, head, body):
    threads = sorted({p.thread for p in parts if p.thread})
    if len(threads) > 1:
        return 'it has two threads (%s)' % ', '.join(threads)
    radii = [body.r0]
    for p in head:
        if p.kind == 'cylinder' and p.r0 > radii[-1] + TOL:
            radii.append(p.r0)
    if not body.thread and len(radii) > 2:
        return 'it has %d different diameters (%s)' % (len(radii), ', '.join(_mm(r) for r in reversed(radii)))
    return None


def stop_depth(steps, radius, tol=TOL):
    """How deep something this wide gets before it touches the wall or a floor, or None when it goes right through."""
    for d0, r0, d1, r1 in steps:
        if r0 < radius - tol:
            return d0
        if r1 < radius - tol:
            return d0 + (r0 - radius) / (r0 - r1) * (d1 - d0)
    return None


def outer_radius(it):
    """Widest radius of the part where it sits, cm, or None for one with no head (a set screw, a press-in part)."""
    if it['kind'] == 'screw':
        g = fc.geometry(it['fam'], it['row'], it['length'])
        if 'across_flats' in g:
            return g['across_flats'] / math.sqrt(3.0)
        return g.get('flange_r') or g.get('head_r')
    if it['kind'] == 'press-in':
        return None
    g = fc.part_geometry(it['fam'], it['row'], it.get('length'))
    if g['shape'] == 'square':
        return g['across_flats'] / math.sqrt(2.0)
    return g.get('flange_r') or g.get('base_r') or g.get('outer_r') or g['across_flats'] / math.sqrt(3.0)


def seat(it, shape):
    """(how far out of the hole's mouth the part's seat is, cm, negative inside it; what does not suit the hole, or
    None). A head, nut or washer goes in until it touches: the counterbore's floor, else the face. A flat head sits
    in the countersink. A set screw starts at the thread. A press-in part goes on the face or the counterbore's floor."""
    if shape is None or not shape.steps:
        return 0.0, None
    name = '%s %s' % (it['fam']['name'], it['row']['size'])
    head = it['fam'].get('head') if it['kind'] == 'screw' else None
    if head == 'flat':
        return _flat_seat(it, shape, name)
    radius = outer_radius(it)
    if radius is None:
        inside = head == 'set' or shape.recess == 'counterbored'
        return (-(shape.body_depth if head == 'set' else shape.floor) or 0.0) if inside else 0.0, None
    depth = stop_depth(shape.steps, radius) or 0.0
    note = None
    if shape.recess == 'countersunk' and depth < shape.body_depth - TOL:
        note = '%s does not suit a countersunk hole; check it' % name
    elif shape.recess == 'counterbored' and depth < shape.floor - TOL:
        note = '%s is too wide for the counterbore, so it sits above its floor' % name
    return -depth or 0.0, note


def _flat_seat(it, shape, name):
    g = fc.geometry(it['fam'], it['row'], it['length'])
    if shape.recess != 'countersunk':
        return -(stop_depth(shape.steps, g['head_r']) or 0.0) or 0.0, '%s: the hole has no countersink for its head' % name
    half = math.atan2(g['head_r'] - g['r'], g['cone_h'])
    # it touches first at its rim, or just outside one of the hole's own edges
    radii = {g['head_r']} | {r + 1e-6 for step in shape.steps for r in (step[1], step[3]) if g['r'] < r < g['head_r'] - 1e-6}
    stops = [(stop_depth(shape.steps, r, 1e-7), r) for r in radii]
    depth = min([d - (g['head_r'] - r) / math.tan(half) for d, r in stops if d is not None] or [0.0])
    if abs(depth) < 5 * TOL:
        depth = 0.0
    note = None
    if abs(half - shape.half_angle) > math.radians(0.5):
        note = '%s has a %.0f degree head and the countersink is %.0f degrees' % (
            name, 2 * math.degrees(half), 2 * math.degrees(shape.half_angle))
    elif depth < -0.01:
        note = '%s stands %.2f mm above the face: the countersink is small for it' % (name, -depth * 10.0)
    return -depth or 0.0, note
