"""First-draft helpers: leader tips on drawn lines, spread apart (ADR-121).

Ported from handbuilt-cad (read-only source, ADR-009; credit: handbuilt-cad `drawing/asm.py`
`visible_candidates` and `choose_anchors`, DRAWING-RULES 24 and 27). handbuilt-cad samples exact B-rep edges and
ray-tests them; here the candidates come from the flat-colour ID picture (`vieweng.owners`, the rim of each part's
colour) and are kept only where a line of the view is drawn, so the leader ends on that part's own visible line.
Plain Python (sheet2d imports nothing Fusion cannot bundle).
"""
import math

TIP_MIN_SEP = 4.0   # leader tips at least this far apart on the page (mm) where the part allows
SNAP_MM = 0.6       # a candidate this close to a drawn line (paper mm) is on the line
BAL_MIN_PTS = 4     # on-line candidates a part needs before its tip is taken from them
SAMPLE_MM = 0.25    # paper spacing of the points sampled along the view's lines


def view_transform(el, geom, scale):
    """(model (u, v) -> sheet (x, y)) for a placed view: the lines are centred in the frame at `scale`."""
    u0, u1, v0, v1 = geom['extent']
    cx = float(el['x']) + float(el['w']) / 2.0
    cy = float(el['y']) + float(el['h']) / 2.0
    uc, vc = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    s = float(scale)

    def to_sheet(u, v):
        return cx + (u - uc) * s, cy + (v - vc) * s
    return to_sheet


def line_points(geom, scale, step_mm=SAMPLE_MM):
    """[(u, v), ...]: model points every `step_mm` of paper along every drawn line of a view (hidden lines left out)."""
    from .engines.curves import arc_points
    from .viewsheet import _ellipse_pts
    step = step_mm / max(float(scale), 1e-9)
    out = []
    for line in geom.get('lines') or []:
        if str(line.get('style') or '').startswith('hid'):
            continue
        kind = line.get('kind')
        if kind == 'circle':
            n = max(8, int(2 * math.pi * line['r'] / step))
            (cu, cv), r = line['c'], line['r']
            out.extend((cu + r * math.cos(2 * math.pi * i / n), cv + r * math.sin(2 * math.pi * i / n))
                       for i in range(n))
            continue
        if kind == 'arc':
            pts = arc_points(line, max(4, int(abs(line['a1'] - line['a0']) * line['r'] / step)))
        elif kind == 'ellipse':
            pts = _ellipse_pts(line, max(8, int(2 * math.pi * max(line['rx'], line['ry']) / step)))
        else:
            pts = line.get('pts') or []
        if len(pts) < 2:
            continue
        for a, b in zip(pts[:-1], pts[1:]):
            k = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / step))
            out.extend((a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k) for i in range(k))
        out.append((pts[-1][0], pts[-1][1]))
    return out


class PointGrid:
    """Nearest-point lookups on a fixed set of 2D points, bucketed in square cells."""

    def __init__(self, pts, cell):
        self.pts = [(float(p[0]), float(p[1])) for p in pts]
        self.cell = float(cell)
        self.buckets = {}
        for i, (x, y) in enumerate(self.pts):
            self.buckets.setdefault((int(math.floor(x / self.cell)), int(math.floor(y / self.cell))), []).append(i)

    def nearest(self, p, radius):
        """(distance, point) of the nearest point within `radius` of p, or None."""
        if not len(self.pts):
            return None
        ka, kb = int(math.floor(p[0] / self.cell)), int(math.floor(p[1] / self.cell))
        reach = int(math.ceil(radius / self.cell))
        best = None
        for a in range(ka - reach, ka + reach + 1):
            for b in range(kb - reach, kb + reach + 1):
                for i in self.buckets.get((a, b), ()):
                    q = self.pts[i]
                    d = math.hypot(q[0] - p[0], q[1] - p[1])
                    if d <= radius and (best is None or d < best[0]):
                        best = (d, q)
        return best


def on_line_candidates(points, grid, snap=SNAP_MM):
    """The points that lie on a drawn line, each moved onto it (sheet mm). Duplicates are dropped."""
    out = []
    seen = set()
    for p in points:
        hit = grid.nearest(p, snap)
        if hit is None:
            continue
        key = (round(hit[1][0], 2), round(hit[1][1], 2))
        if key not in seen:
            seen.add(key)
            out.append(hit[1])
    return out


def choose_anchors(cands, min_sep=TIP_MIN_SEP):
    """{key: (x, y)}: one leader tip per part from its candidate points (handbuilt-cad `asm.choose_anchors`): near
    the middle of the part's visible edges, spread apart from the tips already chosen so leaders do not bunch on one
    spot. Parts with the fewest candidates choose first. cands: {key: [(x, y), ...]} (sheet mm)."""
    chosen = {}
    for key in sorted(cands, key=lambda k: (len(cands[k]), str(k))):
        c = [(float(p[0]), float(p[1])) for p in cands[key]]
        if not c:
            continue
        mx = sum(p[0] for p in c) / len(c)
        my = sum(p[1] for p in c) / len(c)
        med = min(c, key=lambda p: math.hypot(p[0] - mx, p[1] - my))
        if chosen:
            others = list(chosen.values())

            def score(p):
                dmin = min(math.hypot(p[0] - o[0], p[1] - o[1]) for o in others)
                return min(dmin, 2 * min_sep) - 0.15 * math.hypot(p[0] - med[0], p[1] - med[1])
            chosen[key] = max(c, key=score)
        else:
            chosen[key] = med
    return chosen
