"""Cut lengths and end angles of a weldment's pieces, read from the model (ADR-161; handbuilt-cad DRAWING-RULES 93).

A piece is a length of stock when it is one profile pushed along a line: every flat face runs along that line or closes
an end, and it is at least twice as long as it is wide. Its length is long point to long point; an end angle is the
cut's angle from square (0 = square). Anything else gets no length or angles; a flat piece still
gets its thickness as plate, a bent or machined one nothing.
Plain OCP, no build123d.
"""
import math

LONG = 2.0              # at least this many times as long as wide
SAME = 1e-3


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _faces(solid):
    """([(unit outward normal, area, offset along it, holes in it)] of the flat faces, [(axis, radius, concave)] of the
    cylinders) of a solid."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_WIRE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast
    area_of = _cast(BRepGProp, 'SurfaceProperties')
    to_face = _cast(TopoDS, 'Face')
    out, round_ = [], []
    ex = TopExp_Explorer(solid, TopAbs_FACE)
    while ex.More():
        face = to_face(ex.Current())
        ex.Next()
        surf = BRepAdaptor_Surface(face)
        sign = -1.0 if face.Orientation() == TopAbs_REVERSED else 1.0
        if surf.GetType() == GeomAbs_Cylinder:
            c = surf.Cylinder()
            d = c.Axis().Direction()
            round_.append(((d.X(), d.Y(), d.Z()), c.Radius(), (sign < 0) == c.Position().Direct()))
            continue
        if surf.GetType() != GeomAbs_Plane:
            continue
        d = surf.Plane().Axis().Direction()
        if not surf.Plane().Direct():
            sign = -sign
        props = GProp_GProps()
        area_of(face, props)
        n, at = (sign * d.X(), sign * d.Y(), sign * d.Z()), surf.Plane().Location()
        wires, w = 0, TopExp_Explorer(face, TopAbs_WIRE)
        while w.More():
            wires += 1
            w.Next()
        out.append((n, props.Mass(), _dot(n, (at.X(), at.Y(), at.Z())), wires - 1))
    return out, round_


def _thickness(faces):
    """The least distance through the material between two flat faces that look opposite ways, or None."""
    best = None
    for i, (n, _a, o, _h) in enumerate(faces):
        for m, _b, q, _g in faces[i + 1:]:
            if _dot(n, m) < -1.0 + 1e-6 and o + q > 0.01:
                best = o + q if best is None else min(best, o + q)
    return best


def _plate(faces, pts):
    """{'shape': 'plate', 'dims': [thickness]} of a flat piece: its two biggest faces look opposite ways and nothing
    stands out past them (a folded part is no plate)."""
    big = sorted(faces, key=lambda f: -f[1])[:2]
    if len(big) < 2 or _dot(big[0][0], big[1][0]) > -1.0 + 1e-6 or big[1][1] < 0.8 * big[0][1]:
        return None
    t = big[0][2] + big[1][2]
    out = [_dot(p, big[0][0]) for p in pts]
    if max(out) - min(out) > t + 0.02:
        return None
    return {'shape': 'plate', 'dims': [round(t, 4)]} if 0.01 < t < 0.35 * math.sqrt(big[0][1]) else None


def _edges(solid):
    """([(unit direction, length)] of the straight edges, [points]) of a solid."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast
    to_edge = _cast(TopoDS, 'Edge')
    lines, pts = [], []
    ex = TopExp_Explorer(solid, TopAbs_EDGE)
    while ex.More():
        curve = BRepAdaptor_Curve(to_edge(ex.Current()))
        ex.Next()
        t0, t1 = curve.FirstParameter(), curve.LastParameter()
        n = 1 if curve.GetType() == GeomAbs_Line else 24
        run = [curve.Value(t0 + (t1 - t0) * i / n) for i in range(n + 1)]
        run = [(p.X(), p.Y(), p.Z()) for p in run]
        pts += run
        if n == 1:
            L = math.dist(run[0], run[1])
            if L > SAME:
                lines.append((tuple((b - a) / L for a, b in zip(*run)), L))
    return lines, pts


def cut_of(solid):
    """{'length': mm, 'angles': [a1, a2], 'shape', 'dims': [mm]} of a piece cut from a length of stock (shape and dims:
    its profile), {'shape': 'plate', 'dims': [thickness]} of a flat piece, or None."""
    lines, pts = _edges(solid)
    faces, cylinders = _faces(solid)
    return _stock(lines, pts, faces, cylinders) or _plate(faces, pts)


def _stock(lines, pts, faces, cylinders):
    if not pts or not faces:
        return None
    axes = []
    for d, L in lines:
        for row in axes:
            if abs(abs(_dot(row[0], d)) - 1.0) < 1e-6:
                row[1] += L
                break
        else:
            axes.append([d, L])
    for c, _r, _in in cylinders:            # a round bar or tube has no straight edge but its seam
        if not any(abs(abs(_dot(row[0], c)) - 1.0) < 1e-6 for row in axes):
            axes.append([c, 0.0])
    if not axes:
        return None
    d = max(axes, key=lambda r: r[1])[0]
    if next(c for c in d if abs(c) > 1e-6) < 0:
        d = tuple(-c for c in d)
    ends = {1: [], -1: []}
    for n, area, _o, holes in faces:
        k = _dot(n, d)
        if abs(k) > SAME:
            ends[1 if k > 0 else -1].append((area, abs(k), holes))
    if not ends[1] or not ends[-1]:
        return None
    along = [_dot(p, d) for p in pts]
    length = max(along) - min(along)
    sides = [f for f in faces if abs(_dot(f[0], d)) < SAME]
    along_round = [(rad, inside) for c, rad, inside in cylinders if abs(abs(_dot(c, d)) - 1.0) < 1e-6]
    if sides:
        u = max(sides, key=lambda f: f[1])[0]
    else:
        seed = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
        k = _dot(seed, d)
        u = tuple(a - k * b for a, b in zip(seed, d))
        u = tuple(c / math.sqrt(_dot(u, u)) for c in u)
    v = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
    size = [max(w) - min(w) for w in ([_dot(p, u) for p in pts], [_dot(p, v) for p in pts])]
    if length < LONG * max(size):
        return None
    if sides and not along_round:
        for w in (u, v):        # a triangular gusset has its long edge on one side only: not a mitred bar
            looks = {round(_dot(f[0], w)) for f in sides if abs(_dot(f[0], w)) > 1 - 1e-6}
            if len(looks) == 1:
                return None
    angles = []
    for side in (-1, 1):
        area, k, _holes = max(ends[side])
        if sum(e[0] for e in ends[side]) > area * 1.5:
            return None             # a stepped or coped end: no single cut angle
        angles.append(round(math.degrees(math.acos(min(1.0, k))), 1))
    out = {'length': round(length, 4), 'angles': angles}
    hollow = max(max(ends[side])[2] for side in (-1, 1)) > 0
    outer = max([rad for rad, inside in along_round if not inside] or [0.0])
    if not sides:
        if any(outer - rad > 0.02 for rad, inside in along_round if not inside):
            return None             # a turned part or a screw: more than one outside diameter
        bore = max([rad for rad, inside in along_round if inside] or [0.0])
        shape, dims = ('round_tube', [2 * outer, outer - bore]) if hollow and bore else ('round_bar', [2 * outer])
    else:
        t = _thickness(sides)
        w, h = max(size), min(size)
        if t is None:
            return out
        if hollow:
            shape, dims = 'square_tube' if w - h < 0.02 else 'tube', [w, h, t]
        elif t > h - 0.02:
            shape, dims = ('plate', [h, w]) if w > 10 * h else ('bar', [w, h])
        else:
            shape, dims = 'section', [w, h, t]
    return dict(out, shape=shape, dims=[round(x, 4) for x in dims])


def cuts_of(step):
    """{component name: what `cut_of` reads} for the pieces of an assembly. A component of more than one body, or whose
    copies differ, is left out."""
    from .xq import _hash, _solid_list, _solids, load_shape
    shape, _s, _f, names = load_shape(step, _hash(step))
    solids = _solid_list(_solids(shape))
    out, seen = {}, {}
    for i, solid in enumerate(solids):
        name = (names[i] if i < len(names) else '').strip()
        if not name:
            continue
        cut = cut_of(solid)
        if cut and cut.get('angles'):
            cut['angles'] = sorted(cut['angles'])
        if name in seen and not _alike(seen[name], cut):
            out.pop(name, None)
            seen[name] = None
            continue
        if name not in seen:
            seen[name] = cut
            if cut:
                out[name] = cut
    return out


def _alike(a, b):
    if not a or not b or a.get('shape') != b.get('shape') or abs((a.get('length') or 0) - (b.get('length') or 0)) > 0.05:
        return False
    both = list(zip((a.get('dims') or []) + (a.get('angles') or []), (b.get('dims') or []) + (b.get('angles') or [])))
    return all(abs(x - y) < 0.1 for x, y in both)
