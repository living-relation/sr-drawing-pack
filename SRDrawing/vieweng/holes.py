"""Holes of a part, found from its exact B-rep faces, and their ISO callout text (ADR-121).

Port of handbuilt-cad `drawing/feat.py` `analyze` and the text rules of `drawing/part.py` `hole_callouts`
(credit: handbuilt-cad, read-only source, ADR-009; DRAWING-RULES 21a, CAD-RULES 9). Plain OCP, no build123d.

- A hole is a set of coaxial, inward-facing (concave) full cylinders and cones on an X, Y or Z axis.
- Through when both ends are open: an exact line inside the smallest bore meets no metal past either end, else blind. Holes on one line
  with solid metal between them are separate holes (ADR-288).
- The smallest bore is the hole; a larger bore that opens on an outside face is a counterbore, a cone of 60 to 120 deg
  there a countersink, each kept with the face it is cut from (`steps`). Which face is near depends on the view a callout
  stands on (sheet2d.features); what is found and cannot be printed is listed (`unread_steps`; DRAWING-RULES 21b, ADR-280).
- Through holes are THRU with no depth; blind holes give the depth from the entry face. Threads are never guessed:
  a plain hole prints its drilled size (rule 21a: never invent a thread or a depth).
"""
import math

from .inside import Inside

COAXIAL_MM = 0.1  # bores this close are one hole (handbuilt-cad uses 0.01; the FH-201 STEP drifts 0.05)
# Which end of each axis the drawing's view of it looks from: top from +Z, right from +X, front from -Y.
VIEWER_HI = {'X': True, 'Y': False, 'Z': True}
AXES = {'X': (1.0, 0.0, 0.0), 'Y': (0.0, 1.0, 0.0), 'Z': (0.0, 0.0, 1.0)}

SINK_DEG = (59.0, 121.0)        # full angle: countersinks are 60, 82, 90, 100, 110 or 120 degrees; a narrower cone is a taper
DRILL_DEG = (116.0, 142.0)      # drill points, also where a drill steps to a wider bore: never called out
BROKEN_EDGE = 'a broken edge'
CHORD_MM = 0.005         # a curved edge of a face drawn as short lines stays this near it
NOT_SQUARE = 'its mouth is not square to the hole, so it differs round the rim'
SINK_MIN = 0.3                  # mm deep or wide: a cone smaller than this both ways is a broken edge


def _axname(d):
    for name, v in AXES.items():
        if abs(abs(d[0] * v[0] + d[1] * v[1] + d[2] * v[2]) - 1.0) < 1e-4:
            return name
    return None


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _round_faces(solid, tilted=False):
    """Cylinder and cone faces on an X, Y or Z axis (tilted: on any other axis, axis None): dict per face (kind, r, axis, d, base, t0, t1, span, half,
    concave)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.BRepTools import BRepTools
    from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt, gp_Vec
    from .xq import _cast
    to_face = _cast(TopoDS, 'Face')
    out = []
    explorer = TopExp_Explorer(solid, TopAbs_FACE)
    while explorer.More():
        face = to_face(explorer.Current())
        explorer.Next()
        surf = BRepAdaptor_Surface(face)
        kind = surf.GetType()
        if kind not in (GeomAbs_Cylinder, GeomAbs_Cone):
            continue
        if kind == GeomAbs_Cylinder:
            geom = surf.Cylinder()
            r, half, ends = geom.Radius(), None, None
        else:
            geom = surf.Cone()
            r, half = geom.RefRadius(), abs(geom.SemiAngle())      # OCC signs it by which way the cone opens
        ax = geom.Axis()
        loc = (ax.Location().X(), ax.Location().Y(), ax.Location().Z())
        name = _axname((ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z()))
        if (name is None) != tilted:
            continue
        d = AXES[name] if name else (ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z())
        if name is None and next(c for c in reversed(d) if abs(c) > 1e-3) < 0:
            d = tuple(-c for c in d)            # both ends of one hole along the same way, the high end up
        base = tuple(loc[i] - _dot(loc, d) * d[i] for i in range(3))
        u0, u1, v0, v1 = BRepTools.UVBounds_s(face)
        if half is not None:        # its place along the axis and its radius, at the low and the high end
            sa = geom.SemiAngle()
            way = 1.0 if _dot((ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z()), d) > 0 else -1.0
            ends = sorted((_dot(loc, d) + way * v * math.cos(sa), abs(r + v * math.sin(sa))) for v in (v0, v1))
        if name:
            box = Bnd_Box()
            BRepBndLib.AddOptimal_s(face, box, False, False)
            p0, p1 = box.CornerMin(), box.CornerMax()
            t0, t1 = sorted((_dot((p0.X(), p0.Y(), p0.Z()), d), _dot((p1.X(), p1.Y(), p1.Z()), d)))
        elif half is None:      # a box of a slanted face says nothing about its length
            way = _dot((ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z()), d)
            t0, t1 = sorted(_dot(loc, d) + way * v for v in (v0, v1))
        else:
            t0, t1 = ends[0][0], ends[1][0]
        pnt, vec = gp_Pnt(), gp_Vec()
        BRepGProp_Face(face).Normal((u0 + u1) / 2.0, (v0 + v1) / 2.0, pnt, vec)
        p = (pnt.X(), pnt.Y(), pnt.Z())
        rel = tuple(p[i] - base[i] for i in range(3))
        radial = tuple(rel[i] - _dot(rel, d) * d[i] for i in range(3))
        concave = _dot((vec.X(), vec.Y(), vec.Z()), radial) < 0
        out.append({'kind': 'cyl' if half is None else 'cone', 'r': r, 'axis': name, 'd': d, 'base': base,
                    't0': t0, 't1': t1, 'span': u1 - u0, 'half': half, 'ends': ends, 'concave': concave,
                    'rims': [] if name else _rims_of(face, d)})
    return out


def _rims_of(face, d):
    """[{'t', 'c', 'x', 'y', 'square'}]: the round edges of a face of a hole along no axis: where along d the middle is, the middle
    and the two half axes in model space, and whether the edge is a circle square to d. A bent edge of any other shape, as in a
    curved face, is only {'span': [least, most] along d}."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Ellipse, GeomAbs_Line
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast
    to_edge, out = _cast(TopoDS, 'Edge'), []
    edges = TopExp_Explorer(face, TopAbs_EDGE)
    while edges.More():
        edge = to_edge(edges.Current())
        edges.Next()
        if BRep_Tool.Degenerated_s(edge):       # the tip of a drill point
            continue
        curve = BRepAdaptor_Curve(edge)
        kind = curve.GetType()
        if kind not in (GeomAbs_Circle, GeomAbs_Ellipse):
            if kind != GeomAbs_Line:
                a, b = curve.FirstParameter(), curve.LastParameter()
                at = [curve.Value(a + (b - a) * k / 24.0) for k in range(25)]
                at = [_dot((p.X(), p.Y(), p.Z()), d) for p in at]
                out.append({'span': [min(at), max(at)]})
            continue
        g = curve.Circle() if kind == GeomAbs_Circle else curve.Ellipse()
        a, b = (g.Radius(), g.Radius()) if kind == GeomAbs_Circle else (g.MajorRadius(), g.MinorRadius())
        at, x, y, n = g.Location(), g.XAxis().Direction(), g.YAxis().Direction(), g.Axis().Direction()
        c = (at.X(), at.Y(), at.Z())
        out.append({'t': _dot(c, d), 'c': c, 'x': (a * x.X(), a * x.Y(), a * x.Z()), 'y': (b * y.X(), b * y.Y(), b * y.Z()),
                    'square': kind == GeomAbs_Circle and abs(_dot((n.X(), n.Y(), n.Z()), d)) > 1 - 1e-6})
    return out


def _sinks(cones):
    """The inward cones of one axis, the faces of one cone joined: {'t0', 't1', 'r0', 'r1' (the radius at each end), 'angle'
    (full, degrees), 'up' (it opens toward the high end), 'span'}."""
    out = []
    for f in cones:
        (t0, r0), (t1, r1) = f['ends']
        same = next((o for o in out if all(abs(o[k] - v) < 0.01 for k, v in (('t0', t0), ('t1', t1), ('r0', r0), ('r1', r1)))), None)
        if same:
            same['span'] += f['span']
        else:
            out.append({'t0': t0, 't1': t1, 'r0': r0, 'r1': r1, 'angle': 2 * math.degrees(f['half']), 'up': r1 > r0, 'span': f['span']})
    return out


def lone_cones(solid, tilted=False):
    """[(axis, sink)]: full round cones that face inward with no straight bore on their axis (a countersink through the whole
    sheet, a spot-drilled point): `analyze` finds no hole there."""
    groups = []
    for f in _round_faces(solid, tilted):
        if f['concave']:
            g = next((g for g in groups if g[0]['axis'] == f['axis'] and _dot(g[0]['d'], f['d']) > 1 - 1e-6 and math.dist(g[0]['base'], f['base']) < COAXIAL_MM), None)
            if g is None:
                groups.append([f])
            else:
                g.append(f)
    return [(g[0]['axis'], c) for g in groups if all(f['kind'] == 'cone' for f in g) for c in _sinks(g) if c['span'] > 2 * math.pi - 0.05]


def _bored(faces):
    """True when these faces hold a cylinder that goes all the way round."""
    cyls = [f for f in faces if f['kind'] == 'cyl']
    return any(sum(o['span'] for o in cyls if abs(o['r'] - f['r']) < 1e-3) > 2 * math.pi - 0.05 for f in cyls)


def _apart(faces, inside):
    """The faces of one line of holes, split where solid metal closes the line: two blind holes drilled toward each other are two holes,
    never one through hole (handbuilt-cad `feat._apart`). Air between them (a clevis, a slot, a cross bore) keeps them one."""
    faces = sorted(faces, key=lambda f: (f['t0'], f['t1']))
    out, end = [[]], None
    for k, f in enumerate(faces):
        if end is not None and f['t0'] > end + 1e-3 and _bored(out[-1]) and _bored(faces[k:]) and inside.metal(f['base'], f['d'], end, f['t0']):
            out.append([])
        out[-1].append(f)
        end = f['t1'] if end is None else max(end, f['t1'])
    return out


def _air(h, faces, inside):
    """(offset off the middle, t along it) of a point in the air of the hole's smallest bore: on it `_open` starts. Half way out is clear of a
    drill's point; close to the wall when a core stands in the middle, however thin the groove round it (handbuilt-cad PR 234). None: metal all through, faces buried in the solid and no hole."""
    d, r = h['d'], min(h['segs'])
    seed = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
    e = (d[1] * seed[2] - d[2] * seed[1], d[2] * seed[0] - d[0] * seed[2], d[0] * seed[1] - d[1] * seed[0])
    n = math.sqrt(_dot(e, e))
    e = tuple(c / n for c in e)
    g = (d[1] * e[2] - d[2] * e[1], d[2] * e[0] - d[0] * e[2], d[0] * e[1] - d[1] * e[0])
    at = [sum(h['segs'][r]) / 2.0] + [(f['t0'] + f['t1']) / 2.0 for f in faces if f['kind'] == 'cyl' and abs(f['r'] - r) < 1e-3]
    for out in (0.5, 0.97, 0.999):
        off = tuple(out * r * (0.8 * e[i] + 0.6 * g[i]) for i in range(3))        # clear of any seam
        for t in dict.fromkeys(at):
            if not inside(tuple(h['base'][i] + off[i] + t * d[i] for i in range(3))):
                return off, t
    return None


def _open(h, high, inside, air):
    """Is a hole open at its high or low end (handbuilt-cad `feat._open`)? Followed on a line inside its smallest bore, from a point in its air
    (`_air`) to a little past the end: metal there is a floor, however thin. So is a ball end, which lies farther off on that line."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Sphere
    r = min(h['segs'])
    sign = 1.0 if high else -1.0
    d, end = tuple(sign * c for c in h['d']), sign * h['hi' if high else 'lo']
    p = tuple(h['base'][i] + air[0][i] for i in range(3))
    if inside.metal(p, d, sign * air[1], end + 0.35 * r + 0.1, air=True):
        return False
    for _t, face in inside.cuts(p, d, end, end + 1.1 * r)[:1]:
        surface = BRepAdaptor_Surface(face)
        if surface.GetType() == GeomAbs_Sphere:
            c = surface.Sphere().Location()
            q = [v - b for v, b in zip((c.X(), c.Y(), c.Z()), h['base'])]
            along = _dot(q, d)
            if math.dist(q, [along * v for v in d]) < COAXIAL_MM:
                return False
    return True


def analyze(solid, tilted=False):
    """[hole dict] for one solid (handbuilt-cad `feat.analyze`): axis, d, base, segs {radius: (t0, t1)}, runs {radius: [(t0, t1)]} (`_runs`),
    sinks (`_sinks`), lo, hi, open_lo, open_hi, through, dia. tilted: the holes along no X, Y or Z axis instead (axis None),
    each with rims [the outermost round edge at lo, at hi] (`_rims_of`, None when it is no circle or ellipse) square [at lo,
    at hi], False where it is cut into a face that is not square to it, so a depth or a step's width differs round the rim, and
    face [at lo, at hi], the outline of the flat face it goes square into (`_face_of`)."""
    groups = []
    for face in _round_faces(solid, tilted):
        for g in groups:
            if g[0]['axis'] == face['axis'] and _dot(g[0]['d'], face['d']) > 1 - 1e-6 and math.dist(g[0]['base'], face['base']) < COAXIAL_MM:
                g.append(face)
                break
        else:
            groups.append([face])
    holes = []
    inside = Inside(solid, 1e-6) if groups else None
    # a cone facing out is a chamfer on the boss round the hole
    for inward in (part for g in groups for part in _apart([f for f in g if f['concave']], inside)):
        cyls = [f for f in inward if f['kind'] == 'cyl']
        if not cyls:
            continue
        segs = {}
        for f in cyls:
            k = next((o for o in segs if abs(o - f['r']) < .001), f['r'])      # the model's own size: it is rounded once, when printed
            s = segs.setdefault(k, [f['t0'], f['t1'], 0.0])
            mid = (f['t0'] + f['t1']) / 2.0         # how far round it goes there: two slot ends in two walls are no hole
            around = sum(o['span'] for o in cyls if abs(o['r'] - k) < .001 and o['t0'] <= mid <= o['t1'])
            s[0], s[1], s[2] = min(s[0], f['t0']), max(s[1], f['t1']), max(s[2], around)
        if not all(v[2] > 2 * math.pi - 0.05 for v in segs.values()):
            continue  # a part-round (a slot end or a fillet), not a hole
        sinks = _sinks([f for f in inward if f['kind'] == 'cone'])
        h = {'axis': inward[0]['axis'], 'd': inward[0]['d'], 'base': inward[0]['base'],
             'segs': {k: (v[0], v[1]) for k, v in segs.items()}, 'sinks': sinks,
             'runs': {k: _runs([f for f in cyls if abs(f['r'] - k) < .001]) for k in segs}}
        rmin = min(h['segs'])
        lo = min([v[0] for v in h['segs'].values()] + [c['t0'] for c in sinks])
        hi = max([v[1] for v in h['segs'].values()] + [c['t1'] for c in sinks])
        h['lo'], h['hi'] = lo, hi
        air = _air(h, inward, inside)
        if air is None:
            continue
        h['open_lo'], h['open_hi'] = _open(h, False, inside, air), _open(h, True, inside, air)
        h['through'] = h['open_lo'] and h['open_hi']
        h['dia'] = 2 * rmin
        if tilted:
            _mouths(h, inward)
        holes.append(h)
    if any(any(h.get('square') or ()) for h in holes):
        flats = [_whole(face, holes) for face in _angled_faces(solid)]
        for h in holes:
            h['face'] = [_face_of(h, end, flats) if ok else None for end, ok in zip(('lo', 'hi'), h['square'])]
    return holes


def _runs(faces):
    """[(t0, t1)] of the faces of one size: equal counterbores on both ends of a hole are two, not one as long as the part (ADR-309)."""
    out = []
    for t0, t1 in sorted((f['t0'], f['t1']) for f in faces):
        if out and t0 < out[-1][1] + 0.05:
            out[-1] = (out[-1][0], max(out[-1][1], t1))
        else:
            out.append((t0, t1))
    return out


def _angled_faces(solid):
    """[(outward normal, distance from the origin, outline)]: the flat faces square to no axis, each with the points round its outer
    edge in model space; a curved edge as short lines within CHORD_MM of it."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepTools import BRepTools, BRepTools_WireExplorer
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Line, GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast
    out, walk = [], TopExp_Explorer(solid, TopAbs_FACE)
    while walk.More():
        face = _cast(TopoDS, 'Face')(walk.Current())
        walk.Next()
        surf = BRepAdaptor_Surface(face)
        if surf.GetType() != GeomAbs_Plane:
            continue
        d = surf.Plane().Axis().Direction()
        way = -1.0 if face.Orientation() == TopAbs_REVERSED else 1.0
        way = way if surf.Plane().Direct() else -way
        n = (way * d.X(), way * d.Y(), way * d.Z())
        if _axname(n) is not None:
            continue
        pts, edges = [], BRepTools_WireExplorer(BRepTools.OuterWire_s(face), face)
        while edges.More():
            edge = edges.Current()
            curve = BRepAdaptor_Curve(edge)
            a, b = curve.FirstParameter(), curve.LastParameter()
            kind = curve.GetType()
            steps = 1 if kind == GeomAbs_Line else 96
            if kind == GeomAbs_Circle:
                steps = max(2, math.ceil(abs(b - a) / (2 * math.acos(max(0.0, 1 - CHORD_MM / curve.Circle().Radius())))))
            row = [curve.Value(a + (b - a) * k / steps) for k in range(steps + 1)]
            row = [(p.X(), p.Y(), p.Z()) for p in (reversed(row) if edge.Orientation() == TopAbs_REVERSED else row)]
            pts += row[:-1]
            edges.Next()
        if len(pts) > 2:
            out.append((n, _dot(n, pts[0]), pts))
    return out


def _whole(face, holes):
    """One of `_angled_faces` with its outline as it was before a hole's mouth, square to it, cut through its edge (ADR-328)."""
    n, at, pts = face
    for h in holes:
        for k, end in enumerate(('lo', 'hi')):
            sign = 2.0 * k - 1.0
            if not h['square'][k] or sign * _dot(n, h['d']) < 1 - 1e-6 or abs(at - sign * h[end]) > 0.02:
                continue
            c, r = h['rims'][k]['c'], math.sqrt(_dot(h['rims'][k]['x'], h['rims'][k]['x']))
            on, after = [abs(math.dist(p, c) - r) < 0.01 for p in pts], pts[1:] + pts[:1]
            arc = [p and q and math.dist(u, v) < r / 2 for p, q, u, v in zip(on, on[1:] + on[:1], pts, after)]     # the mouth's own edge, in short lines
            if not any(arc) or all(arc):
                continue
            first = next(i for i in range(len(pts)) if arc[i - 1] and not arc[i])
            runs = []           # what is left of the outline, in order: points with an edge between each two
            for i in list(range(first, len(pts))) + list(range(first)):
                if not arc[i]:
                    if arc[i - 1]:
                        runs.append([pts[i]])
                    runs[-1].append(after[i])
            pts = []
            for run, then in zip(runs, runs[1:] + runs[:1]):
                q = _crossing(run[-2], run[-1], then[1], then[0])
                pts += run + ([q] if q and math.dist(q, c) < r else [])         # the face's corner, when the mouth took that too
    return n, at, pts


def _crossing(a, b, p, q):
    """Where the lines a-b and p-q of one plane cross, or None when they run the same way."""
    u, v, w = ([y - x for x, y in zip(*row)] for row in ((a, b), (p, q), (a, p)))
    uu, vv, uv = _dot(u, u), _dot(v, v), _dot(u, v)
    det = uu * vv - uv * uv
    if det < 1e-9 * uu * vv:
        return None
    t = (_dot(w, u) * vv - _dot(w, v) * uv) / det
    return tuple(x + t * y for x, y in zip(a, u))


def _face_of(h, end, flats):
    """The outline (`_angled_faces`) of the flat face this end of a hole goes square into, or None. The middle of a mouth that goes through
    the face's edge can be on that edge or past it."""
    sign = 1.0 if end == 'hi' else -1.0
    d = tuple(sign * c for c in h['d'])
    rim = h['rims'][end == 'hi']
    c, near = tuple(h['base'][q] + h[end] * h['d'][q] for q in range(3)), (math.sqrt(_dot(rim['x'], rim['x'])), None)
    for n, at, pts in flats:
        if _dot(n, d) < 1 - 1e-6 or abs(at - sign * h[end]) > 0.02:
            continue
        k = max(range(3), key=lambda i: abs(n[i]))
        i, j = [q for q in range(3) if q != k]
        x, y = c[i], c[j]
        within = False
        for a, b in zip(pts, pts[1:] + pts[:1]):
            if (a[j] > y) != (b[j] > y) and x < a[i] + (y - a[j]) * (b[i] - a[i]) / (b[j] - a[j]):
                within = not within
        if within:
            return pts
        for a, b in zip(pts, pts[1:] + pts[:1]):
            u, w = ([q - p for p, q in zip(a, to)] for to in (b, c))
            k = max(0.0, min(1.0, _dot(w, u) / (_dot(u, u) or 1.0)))
            near = min(near, (math.dist(c, [p + k * q for p, q in zip(a, u)]) + 1e-3, pts), key=lambda row: row[0])
    return near[1]


def _circle_at(h, t):
    """A rim as `_rims_of` gives it: the hole's own circle at t along it."""
    d, r = h['d'], min(h['segs'])
    k = min(range(3), key=lambda i: abs(d[i]))
    x = [(1.0 if i == k else 0.0) - d[k] * d[i] for i in range(3)]
    n = math.sqrt(_dot(x, x))
    x = [r * c / n for c in x]
    y = (d[1] * x[2] - d[2] * x[1], d[2] * x[0] - d[0] * x[2], d[0] * x[1] - d[1] * x[0])
    return {'t': t, 'c': tuple(h['base'][i] + t * d[i] for i in range(3)), 'x': tuple(x), 'y': y, 'square': False}


def _mouths(h, faces):
    """Add 'rims' and 'square' [at lo, at hi] to a hole along no axis (`analyze`). A mouth is square when a circle square to the hole lies at its very
    end; one in a face not square to it, or a curved one, reaches past its rim's middle. What a cut thread or another hole leaves inside is no mouth. When the only
    round edges are at the hole's other end (its floor), the mouth is in a curved face: a circle square to the hole at its middle stands for it."""
    edges = [e for f in faces for e in f['rims'] if 'span' not in e]
    spans = [e['span'] for f in faces for e in f['rims'] if 'span' in e]
    size = lambda e: math.sqrt(_dot(e['x'], e['x']))
    h['rims'], square = [], []
    for end, sign in (('lo', -1.0), ('hi', 1.0)):
        far = max((sign * e['t'] for e in edges), default=None)
        last = [e for e in edges if sign * e['t'] > far - 0.01]
        here = [e for e in edges if e['square'] and abs(e['t'] - h[end]) < 0.01]      # the mouth, when it goes through the edge of its face too
        rim = max(here or last, key=size) if edges and h['open_' + end] else None
        half = (h['lo'] + h['hi']) / 2.0
        if h['open_' + end] and (rim is None or sign * (rim['t'] - half) < 0):
            here = [p for p in spans if sign * (sum(p) / 2.0 - half) > 0]
            t = (min(p[0] for p in here) + max(p[1] for p in here)) / 2.0 if here else h[end]
            rim = _circle_at(h, t)
        h['rims'].append(rim)
        square.append(bool(rim) and rim['square'] and abs(rim['t'] - h[end]) < 0.01)
    h['square'] = square


def tilted_radii(solid):
    """[[radius mm, True for an inside corner, how many]]: the rounded corners and bends of a part that run along no X, Y
    or Z axis, so no front, top or right view draws their arc (handbuilt-cad DRAWING-RULES 54). A full cylinder is a
    hole or a pin, not a corner; pieces of one round count once."""
    found = []
    for f in _round_faces(solid, tilted=True):
        if f['kind'] != 'cyl':
            continue
        for g in found:
            off = [f['base'][i] - g['base'][i] for i in range(3)]
            along = _dot(off, g['d'])
            if (g['concave'] == f['concave'] and abs(g['r'] - f['r']) < 1e-3 and abs(_dot(f['d'], g['d'])) > 1 - 1e-6
                    and math.sqrt(max(_dot(off, off) - along * along, 0.0)) < COAXIAL_MM):
                g['span'] += f['span']
                break
        else:
            found.append({'d': f['d'], 'base': f['base'], 'r': f['r'], 'concave': f['concave'], 'span': f['span']})
    count = {}
    for g in found:
        if g['span'] < 2 * math.pi - 0.05:
            key = (round(g['r'], 2), bool(g['concave']))
            count[key] = count.get(key, 0) + 1
    return [[r, inside, n] for (r, inside), n in sorted(count.items())]


def slopes(solid):
    """([[start, end]], [[normal, distance from the origin]]): the straight edges along no X, Y or Z axis and the flat faces
    square to none, so that an angle on a view can be told from the model's own (handbuilt-cad DRAWING-RULES 49)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Line, GeomAbs_Plane
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast
    edges, planes = {}, {}
    walk = TopExp_Explorer(solid, TopAbs_EDGE)
    while walk.More():
        curve = BRepAdaptor_Curve(_cast(TopoDS, 'Edge')(walk.Current()))
        walk.Next()
        if curve.GetType() != GeomAbs_Line:
            continue
        d = curve.Line().Direction()
        if _axname((d.X(), d.Y(), d.Z())) is None:
            ends = [curve.Value(t) for t in (curve.FirstParameter(), curve.LastParameter())]
            pts = sorted([round(p.X(), 5), round(p.Y(), 5), round(p.Z(), 5)] for p in ends)     # an edge belongs to two faces
            edges[tuple(map(tuple, pts))] = pts
    walk = TopExp_Explorer(solid, TopAbs_FACE)
    while walk.More():
        surf = BRepAdaptor_Surface(_cast(TopoDS, 'Face')(walk.Current()))
        walk.Next()
        if surf.GetType() != GeomAbs_Plane:
            continue
        n, o = surf.Plane().Axis().Direction(), surf.Plane().Location()
        n, o = (n.X(), n.Y(), n.Z()), (o.X(), o.Y(), o.Z())
        if _axname(n) is None:
            row = [[round(c, 7) for c in n], round(_dot(n, o), 5)]
            planes[str(row)] = row
    return list(edges.values()), list(planes.values())


def round_faces_of(step):
    """[{'d', 'base', 'r', 'concave', 'full'}]: every cylinder of a part on an X, Y or Z axis (faces of one cylinder
    joined): concave for a hole, slot end or inside corner, full when it goes all the way round."""
    from .xq import _hash, _solid_list, _solids, load_shape
    shape, _s, _f, _names = load_shape(step, _hash(step))
    out = []
    for solid in _solid_list(_solids(shape)) or [shape]:
        rows = []
        for f in _round_faces(solid):
            if f['kind'] != 'cyl':
                continue
            same = next((g for g in rows if g['axis'] == f['axis'] and g['concave'] == f['concave']
                         and abs(g['r'] - f['r']) < 1e-3 and math.dist(g['base'], f['base']) < 1e-2), None)
            if same is None:
                rows.append(dict(f, spans=[(round(f['t0'], 2), round(f['t1'], 2), f['span'])]))
            else:
                same['spans'].append((round(f['t0'], 2), round(f['t1'], 2), f['span']))
        for g in rows:
            around = {}
            for a, b, span in g['spans']:
                around[(a, b)] = around.get((a, b), 0.0) + span
            out.append({'d': g['d'], 'base': [float(c) for c in g['base']], 'r': float(g['r']),
                        'concave': bool(g['concave']), 'full': max(around.values()) > 2 * math.pi - 0.05})
    return out


def step_faces_of(step, min_area=0.5, letters=()):
    """[[axis 0 | 1 | 2, position mm]]: where a part has a flat face square to X, Y or Z (its ends, a step, a pocket
    floor), each position once: the positions a drawing has to give a size for (handbuilt-cad `feat.steps`,
    DRAWING-RULES 50b). A face bounded only by circles (a hole or counterbore floor, the end ring of a boss) is left
    out: the hole callout gives it. letters: the boxes of a text's faces, which get no sizes (ADR-341)."""
    from sheet2d.letters import inside
    from OCP.Bnd import Bnd_Box
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepGProp import BRepGProp
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Plane
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast, _hash, _solid_list, _solids, load_shape
    to_face, to_edge = _cast(TopoDS, 'Face'), _cast(TopoDS, 'Edge')
    shape, _s, _f, _names = load_shape(step, _hash(step))
    found = set()
    for solid in _solid_list(_solids(shape)) or [shape]:
        explorer = TopExp_Explorer(solid, TopAbs_FACE)
        while explorer.More():
            face = to_face(explorer.Current())
            explorer.Next()
            surf = BRepAdaptor_Surface(face)
            if surf.GetType() != GeomAbs_Plane:
                continue
            plane = surf.Plane()
            d = plane.Axis().Direction()
            name = _axname((d.X(), d.Y(), d.Z()))
            if name is None:
                continue
            props = GProp_GProps()
            BRepGProp.SurfaceProperties_s(face, props)
            if props.Mass() < min_area:
                continue
            edges, round_only = TopExp_Explorer(face, TopAbs_EDGE), True
            while edges.More() and round_only:
                round_only = BRepAdaptor_Curve(to_edge(edges.Current())).GetType() == GeomAbs_Circle
                edges.Next()
            if round_only:
                continue
            if letters:
                box = Bnd_Box()
                BRepBndLib.AddOptimal_s(face, box, False, False)
                lo, hi = box.CornerMin(), box.CornerMax()
                if inside([lo.X(), lo.Y(), lo.Z(), hi.X(), hi.Y(), hi.Z()], letters):
                    continue
            at = plane.Location()
            found.add(('XYZ'.index(name), round(_dot((at.X(), at.Y(), at.Z()), AXES[name]), 3)))
    return [list(row) for row in sorted(found)]


def steps(h):
    """([{'kind': 'cbore' | 'csk', 'hi', 'dia', 'value'}], [(what, why)]) of one hole (handbuilt-cad `part._hole_steps`,
    DRAWING-RULES 21b): its counterbores (value: depth from the outside face) and countersinks (value: full angle), narrow to
    wide, each with the end it is cut from; then the bores and cones found that no callout can give."""
    r0 = min(h['segs'])
    t0, t1 = h['segs'][r0]
    bores, sinks, unread = [], [], []
    for k, (a, b) in ((k, run) for k in sorted(h['segs'])[1:] for run in (h.get('runs') or {}).get(k) or [h['segs'][k]]):
        if b - a < 0.05:        # it would print as 0.0 deep: the rim of a cut thread or a sheet's skin, no counterbore
            continue
        hi, what = a + b > t0 + t1, '\u2300%s bore' % _fmt(2 * k, 2)
        depth = h['hi'] - a if hi else b - h['lo']
        if a > t0 - 0.05 and b < t1 + 0.05:
            unread.append((what, 'it is inside the hole, not at either end'))
        elif not h['through'] and hi != h['open_hi']:
            unread.append((what, 'it is at the closed end of a blind hole'))
        elif any(s['hi'] == hi and depth > s['value'] - 0.05 for s in bores):
            unread.append((what, 'an undercut: the bore above it is narrower'))
        else:
            bores.append({'kind': 'cbore', 'hi': bool(hi), 'dia': round(2 * k, 5), 'value': round(depth, 5)})
    for c in sorted(h.get('sinks') or [], key=lambda c: max(c['r0'], c['r1'])):
        hi = c['up']
        big, small, mouth = (c['r1'], c['r0'], c['t1']) if hi else (c['r0'], c['r1'], c['t0'])
        if small < r0 - 0.05:
            continue            # the point of a blind hole
        angle, what = c['angle'], '\u2300%s X %s\u00b0 cone' % (_fmt(2 * big, 1), _fmt(c['angle'], 0))
        meets = [k for k, seg in h['segs'].items() for a, b in (h.get('runs') or {}).get(k) or [seg] if abs((a if hi else b) - mouth) < 0.05 and k > big - 0.02]
        if any(k < big + 0.02 for k in meets):
            if not DRILL_DEG[0] <= angle <= DRILL_DEG[1]:
                unread.append((what, 'it is the floor of a wider bore'))
        elif not meets and abs(mouth - (h['hi'] if hi else h['lo'])) > 0.05:
            unread.append((what, 'it opens inside the part, not on an outside face'))
        elif max(c['t1'] - c['t0'], big - small) <= SINK_MIN:
            unread.append((what, BROKEN_EDGE))
        elif not SINK_DEG[0] <= angle <= SINK_DEG[1]:
            unread.append((what, 'a taper' if angle < SINK_DEG[0] else 'wider than any countersink'))
        elif c['span'] < math.pi:
            unread.append((what, 'less than half of it is there'))
        else:
            sinks.append({'kind': 'csk', 'hi': bool(hi), 'dia': round(2 * big, 5), 'value': round(angle)})
    return bores + sinks, unread


def _fmt(v, dec):
    text = '%.*f' % (dec, v)
    return text.rstrip('0').rstrip('.') if '.' in text else text        # 90, never 9: that is how a 90 degree sink printed as 9


def callout(h):
    """{'dia', 'depth', 'steps', 'unread', 'extra', 'entry_hi', 'center', 'rmax', 'r0', 'axis', 'through'} for one hole. A
    through hole is read here from the side its own view looks from (a blind one from its open end); a view from the other
    side turns it over (sheet2d.features). extra: the lines of `steps` as that side prints them."""
    r0 = min(h['segs'])
    t0, t1 = h['segs'][r0]
    entry_hi = VIEWER_HI.get(h['axis'], True) if h['through'] else h['open_hi']
    entry = h['hi'] if entry_hi else h['lo']
    depth = abs(entry - (t0 if entry_hi else t1))
    found, unread = steps(h)
    extra = [('\u2334 \u2300%s \u21a7 %s' if s['kind'] == 'cbore' else '\u2335 \u2300%s X %s\u00b0') % (_fmt(s['dia'], 2), _fmt(s['value'], 1))
             + ('' if s['hi'] == entry_hi else ' FAR SIDE') for s in sorted(found, key=lambda s: s['hi'] != entry_hi)]
    d = h['d']
    center = tuple(h['base'][i] + entry * d[i] for i in range(3))
    return {'dia': round(2 * r0, 5), 'depth': 'THRU' if h['through'] else round(depth, 5), 'steps': found, 'unread': unread,
            'extra': extra, 'entry_hi': entry_hi, 'center': center, 'r0': r0, 'axis': h['axis'], 'through': h['through'],
            'rmax': max([r0] + [s['dia'] / 2.0 for s in found if s['hi'] == entry_hi])}
