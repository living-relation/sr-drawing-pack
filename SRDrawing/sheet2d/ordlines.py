"""The lines of the ordinates: every one runs to the feature it places (ADR-324; handbuilt-cad DRAWING-RULES 62a, its `dwg.ordinate`,
`ext_runs`, `break_at_text`).

A line starts on the centre mark of a hole or slot, or DIM_GAP off an edge or corner. Of several features at one place it starts at the
one farthest from its number and runs through the others. It crosses the part's lines, never lies along one, and stops either side of
words that found no place clear of it. Plain Python.

Places are in a view's own model units; k is the axis an ordinate measures along (0 = u, 1 = v), c its place there, and the line runs
along the other axis.
"""
import math

from .canvas import DIM_GAP

ON_EDGE = 0.3       # sheet mm: this close to an edge, a line lies on it
ALONG = 1.0         # sheet mm: for at least this far; less is a crossing
CLEAR = 0.8         # sheet mm between a line and words
STEEP = 0.7         # a piece that leans more than this only crosses


def points_of(line):
    """The points of one line of a view."""
    from .engines.curves import arc_points
    kind = line.get('kind')
    if kind in ('circle', 'arc'):
        return arc_points(line if kind == 'arc' else dict(line, a0=0.0, a1=2 * math.pi), 72)
    if kind == 'ellipse':
        from .viewsheet import _ellipse_pts
        return _ellipse_pts(line, 72)
    pts = [tuple(p) for p in line.get('pts') or []]
    return pts + pts[:1] if line.get('closed') else pts


class Edges:
    """The pieces of a view's drawn lines that run nearly along each axis, in strips, so that the ones beside a place are found fast."""
    def __init__(self, lines, size):
        self.cell = max(size, 1e-6) / 200.0
        self.strips = ({}, {})
        for line in lines:
            pts = points_of(line)
            for a, b in zip(pts, pts[1:]):
                for k in (0, 1):
                    if abs(b[k] - a[k]) <= STEEP * abs(b[1 - k] - a[1 - k]):
                        lo, hi = sorted((a[k], b[k]))
                        for i in range(int(lo // self.cell), int(hi // self.cell) + 1):
                            self.strips[k].setdefault(i, []).append((a, b))

    def near(self, k, c, by):
        return {row for i in range(int((c - by) // self.cell), int((c + by) // self.cell) + 1) for row in self.strips[k].get(i, ())}

    def beside(self, k, c, near, least):
        """[(from, to)] where an edge runs no farther than near from the place c, for least or more."""
        got, j = [], 1 - k
        for a, b in self.near(k, c, near):
            d, t0, t1 = b[k] - a[k], 0.0, 1.0
            if abs(d) < 1e-9:
                if abs(a[k] - c) > near:
                    continue
            else:
                t0, t1 = sorted(((c - near - a[k]) / d, (c + near - a[k]) / d))
                t0, t1 = max(t0, 0.0), min(t1, 1.0)
                if t0 >= t1:
                    continue
            got.append(sorted((a[j] + t0 * (b[j] - a[j]), a[j] + t1 * (b[j] - a[j]))))
        out = []
        for lo, hi in sorted(got):
            if out and lo <= out[-1][1] + 0.05:
                out[-1][1] = max(out[-1][1], hi)
            else:
                out.append([lo, hi])
        return [(lo, hi) for lo, hi in out if hi - lo >= least]

    def ends(self, k, c, tol):
        """Where the edges at the place c begin and end on the other axis."""
        return [p[1 - k] for a, b in self.near(k, c, tol) if max(abs(a[k] - c), abs(b[k] - c)) <= tol for p in (a, b)]


def edges_of(geom):
    """The Edges of a view, kept on its lines record (a key starting with _ is never saved)."""
    if '_edges' not in geom:
        u0, u1, v0, v1 = geom['extent']
        geom['_edges'] = Edges([ln for ln in geom.get('lines') or [] if ln.get('style') != 'bend'], max(u1 - u0, v1 - v0))
    return geom['_edges']


def pieces(edges, k, c, start, end, s, centre):
    """[(from, to)] along the other axis: the line at place c from its feature at `start` to `end`, without what lies along an edge."""
    way = 1 if end > start else -1
    gap = DIM_GAP / s
    at, out = start if centre else start + way * gap, []
    for lo, hi in sorted(edges.beside(k, c, ON_EDGE / s, ALONG / s), reverse=way < 0):
        first, last = (lo - gap, hi + gap) if way > 0 else (hi + gap, lo - gap)
        if way * (last - at) <= 0 or way * (end - first) <= 0:
            continue
        if way * (first - at) > 0.2 / s:
            out.append((at, first))
        at = last
    return out + [(at, end)] if way * (end - at) > 0 or not out else out


def draw(sh, on, edges, k, c, start, end, s, centre, last):
    """One line. on(a, b): the sheet point at a along the row and b across it, in model units; last: the sheet points that carry it on
    to its number."""
    rows = pieces(edges, k, c, start, end, s, centre)
    for i, (a, b) in enumerate(rows):
        sh.ordinates.append(len(sh.items))
        sh.pl([on(c, a), on(c, b)] + (last if i == len(rows) - 1 else []), 'dim')


def boxes(sh, first=0):
    """Thin rectangles over the lines drawn from item `first` on, for what looks for a free place."""
    out = []
    for i in sh.ordinates:
        for p, q in zip(sh.items[i][1], sh.items[i][1][1:]) if i >= first else ():
            out.append((min(p[0], q[0]) - 0.2, min(p[1], q[1]) - 0.2, max(p[0], q[0]) + 0.2, max(p[1], q[1]) + 0.2))
    return out


# ---------------------------------------------------------------- words in the way
def _inside(p, q, corners):
    """(from, to) of the piece of p-q inside a rectangle that may be turned, as parts of its length, or None."""
    t0, t1 = 0.0, 1.0
    for a, b in zip(corners, corners[1:] + corners[:1]):
        n = (a[1] - b[1], b[0] - a[0])                  # into the rectangle, its corners go round to the left
        at, d = (n[0] * (p[0] - a[0]) + n[1] * (p[1] - a[1])), (n[0] * (q[0] - p[0]) + n[1] * (q[1] - p[1]))
        if abs(d) < 1e-12:
            if at <= 0:
                return None
        elif d > 0:
            t0 = max(t0, -at / d)
        else:
            t1 = min(t1, -at / d)
    return (t0, t1) if t1 - t0 > 1e-9 else None


def _words(it):
    """The corners of the room a text takes, CLEAR round it, each line of it."""
    from .font import text_width_mm
    _tx, x, y, text, h, ha, va, rot, bold = it[:9]
    rows = text.split('\n')
    tall = h + 1.6 * h * (len(rows) - 1)
    wide = max(text_width_mm(t, h, bold) for t in rows)
    x0 = {'left': 0.0, 'right': -wide}.get(ha, -wide / 2)
    y0 = {'top': -tall, 'bottom': 0.0}.get(va, -tall / 2)
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return [(x + a * c - b * s, y + a * s + b * c) for a, b in (
        (x0 - CLEAR, y0 - CLEAR), (x0 + wide + CLEAR, y0 - CLEAR), (x0 + wide + CLEAR, y0 + tall + CLEAR), (x0 - CLEAR, y0 + tall + CLEAR))]


def _cut(pts, words):
    """The line in the pieces that are left outside the words."""
    out, now = [], [pts[0]]
    for p, q in zip(pts, pts[1:]):
        gone = sorted(got for got in (_inside(p, q, w) for w in words) if got)
        at = lambda t: (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
        end = 0.0
        for t0, t1 in gone:
            if t0 > end:
                now.append(at(t0))
            if t0 >= end and len(now) > 1:
                out.append(now)
            end = max(end, t1)
            now = [at(end)]
        if end < 1.0:
            now.append(q)
    if len(now) > 1:
        out.append(now)
    return [r for r in out if sum(math.dist(a, b) for a, b in zip(r, r[1:])) > 0.5]


def stop_at_words(sh):
    """The lines of the ordinates stop either side of any other words they would run through. Called once a sheet is drawn."""
    if not sh.ordinates:
        return
    mine, words = set(sh.ordinates), []
    numbers = {i + 1 for i in mine}         # each line's own number follows it
    for i, it in enumerate(sh.items):
        if it[0] == 'tx' and it[3].strip() and i not in numbers:
            corners = _words(it)
            words.append((min(p[0] for p in corners), min(p[1] for p in corners), max(p[0] for p in corners), max(p[1] for p in corners), corners))
    items, moved = [], {}
    for i, it in enumerate(sh.items):
        moved[i] = len(items)
        if i in mine:
            xs, ys = [p[0] for p in it[1]], [p[1] for p in it[1]]
            near = [w[4] for w in words if w[0] < max(xs) and min(xs) < w[2] and w[1] < max(ys) and min(ys) < w[3]]
            if near:
                items += [('pl', r) + it[2:] for r in _cut(it[1], near)]
                continue
        items.append(it)
    moved[len(sh.items)] = len(items)
    sh.drawn = [(moved[i], el) for i, el in sh.drawn]
    sh.ordinates, sh.items = [], items
