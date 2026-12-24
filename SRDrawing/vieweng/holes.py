"""Holes of a part, found from its exact B-rep faces, and their ISO callout text (ADR-121).

Port of handbuilt-cad `drawing/feat.py` `analyze` and the text rules of `drawing/part.py` `hole_callouts`
(credit: handbuilt-cad, read-only source, ADR-009; DRAWING-RULES 21a, CAD-RULES 9). Plain OCP, no build123d.

- A hole is a set of coaxial, inward-facing (concave) full cylinders and cones on an X, Y or Z axis.
- Through when both ends open to the outside (a probe just past each end is outside the solid), else blind.
- The smallest bore is the hole; a larger bore at the entry is a counterbore, one at the far end a far-side
  counterbore; a cone at the entry of up to 120 deg (SINK_DEG a side) is a countersink.
- Through holes are THRU with no depth; blind holes give the depth from the entry face. Threads are never guessed:
  a plain hole prints its drilled size (rule 21a: never invent a thread or a depth).
"""
import math

from .inside import Inside

COAXIAL_MM = 0.1  # bores this close are one hole (handbuilt-cad uses 0.01; the FH-201 STEP drifts 0.05)
# Which end of each axis the drawing's view of it looks from: top from +Z, right from +X, front from -Y.
VIEWER_HI = {'X': True, 'Y': False, 'Z': True}
AXES = {'X': (1.0, 0.0, 0.0), 'Y': (0.0, 1.0, 0.0), 'Z': (0.0, 0.0, 1.0)}

SINK_DEG = 60.5         # a side: countersinks are 60, 82, 90, 100, 110 or 120 degrees (ADR-280)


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
            r, half = geom.Radius(), None
        else:
            geom = surf.Cone()
            r, half = geom.RefRadius(), geom.SemiAngle()
        ax = geom.Axis()
        loc = (ax.Location().X(), ax.Location().Y(), ax.Location().Z())
        name = _axname((ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z()))
        if (name is None) != tilted:
            continue
        d = AXES[name] if name else (ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z())
        base = tuple(loc[i] - _dot(loc, d) * d[i] for i in range(3))
        u0, u1, v0, v1 = BRepTools.UVBounds_s(face)
        box = Bnd_Box()
        BRepBndLib.AddOptimal_s(face, box, False, False)
        p0, p1 = box.CornerMin(), box.CornerMax()
        t0, t1 = sorted((_dot((p0.X(), p0.Y(), p0.Z()), d), _dot((p1.X(), p1.Y(), p1.Z()), d)))
        pnt, vec = gp_Pnt(), gp_Vec()
        BRepGProp_Face(face).Normal((u0 + u1) / 2.0, (v0 + v1) / 2.0, pnt, vec)
        p = (pnt.X(), pnt.Y(), pnt.Z())
        rel = tuple(p[i] - base[i] for i in range(3))
        radial = tuple(rel[i] - _dot(rel, d) * d[i] for i in range(3))
        concave = _dot((vec.X(), vec.Y(), vec.Z()), radial) < 0
        out.append({'kind': 'cyl' if half is None else 'cone', 'r': r, 'axis': name, 'd': d, 'base': base,
                    't0': t0, 't1': t1, 'span': u1 - u0, 'half': half, 'concave': concave})
    return out


def analyze(solid):
    """[hole dict] for one solid (handbuilt-cad `feat.analyze`): axis, d, base, segs {radius: (t0, t1)},
    cones [(t0, t1, half)], lo, hi, open_lo, open_hi, through, dia."""
    groups = []
    for face in _round_faces(solid):
        for g in groups:
            if g[0]['axis'] == face['axis'] and math.dist(g[0]['base'], face['base']) < COAXIAL_MM:
                g.append(face)
                break
        else:
            groups.append([face])
    holes = []
    inside = None
    for g in groups:
        inward = [f for f in g if f['concave']]     # a cone facing out is a chamfer on the boss round the hole
        cyls = [f for f in inward if f['kind'] == 'cyl']
        if not cyls:
            continue
        segs = {}
        for f in cyls:
            k = round(f['r'], 3)
            s = segs.setdefault(k, [f['t0'], f['t1'], 0.0])
            mid = (f['t0'] + f['t1']) / 2.0         # how far round it goes there: two slot ends in two walls are no hole
            around = sum(o['span'] for o in cyls if round(o['r'], 3) == k and o['t0'] <= mid <= o['t1'])
            s[0], s[1], s[2] = min(s[0], f['t0']), max(s[1], f['t1']), max(s[2], around)
        if not all(v[2] > 2 * math.pi - 0.05 for v in segs.values()):
            continue  # a part-round (a slot end or a fillet), not a hole
        cones = [(f['t0'], f['t1'], f['half']) for f in inward if f['kind'] == 'cone']
        h = {'axis': g[0]['axis'], 'd': g[0]['d'], 'base': g[0]['base'],
             'segs': {k: (v[0], v[1]) for k, v in segs.items()}, 'cones': cones}
        rmin = min(h['segs'])
        lo = min([v[0] for v in h['segs'].values()] + [c[0] for c in cones])
        hi = max([v[1] for v in h['segs'].values()] + [c[1] for c in cones])
        d = h['d']
        seed = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
        perp = (d[1] * seed[2] - d[2] * seed[1], d[2] * seed[0] - d[0] * seed[2], d[0] * seed[1] - d[1] * seed[0])
        n = math.sqrt(_dot(perp, perp)) or 1.0
        off = tuple(perp[i] / n * 0.5 * rmin for i in range(3))
        probe = 0.35 * rmin + 0.1
        b = h['base']
        inside = inside or Inside(solid, 0.01)
        h['open_lo'] = not inside(tuple(b[i] + off[i] + (lo - probe) * d[i] for i in range(3)))
        h['open_hi'] = not inside(tuple(b[i] + off[i] + (hi + probe) * d[i] for i in range(3)))
        h['lo'], h['hi'] = lo, hi
        h['through'] = h['open_lo'] and h['open_hi']
        h['dia'] = 2 * rmin
        holes.append(h)
    return holes


def tilted_holes(solid):
    """How many holes run along no X, Y or Z axis: no flat view shows one round, so none gets a callout. Steps of one
    hole count once; an inside corner is no hole."""
    found = []
    for f in _round_faces(solid, tilted=True):
        if f['kind'] != 'cyl' or not f['concave']:
            continue
        for g in found:
            off = [f['base'][i] - g['base'][i] for i in range(3)]
            if abs(_dot(f['d'], g['d'])) > 1 - 1e-6 and math.sqrt(_dot(off, off)) < COAXIAL_MM:
                g['span'][round(f['r'], 3)] = g['span'].get(round(f['r'], 3), 0.0) + f['span']
                break
        else:
            found.append({'d': f['d'], 'base': f['base'], 'span': {round(f['r'], 3): f['span']}})
    return sum(1 for g in found if max(g['span'].values()) > 2 * math.pi - 0.05)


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


def step_faces_of(step, min_area=0.5):
    """[[axis 0 | 1 | 2, position mm]]: where a part has a flat face square to X, Y or Z (its ends, a step, a pocket
    floor), each position once: the positions a drawing has to give a size for (handbuilt-cad `feat.steps`,
    DRAWING-RULES 50b). A face bounded only by circles (a hole or counterbore floor, the end ring of a boss) is left
    out: the hole callout gives it."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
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
            at = plane.Location()
            found.add(('XYZ'.index(name), round(_dot((at.X(), at.Y(), at.Z()), AXES[name]), 3)))
    return [list(row) for row in sorted(found)]


def _fmt(v, dec):
    text = ('%.*f' % (dec, v)).rstrip('0').rstrip('.')
    return text or '0'


def callout(h):
    """{'dia', 'depth', 'extra', 'entry_hi', 'center', 'rmax'} for one hole (handbuilt-cad `part.hole_callouts`
    text rules, no thread map: plain holes only). A through hole is read from the side its view looks from, so a
    counterbore on the other side says FAR SIDE; a blind hole is read from its open end."""
    ks = sorted(h['segs'])
    r0 = ks[0]
    t0, t1 = h['segs'][r0]
    entry_hi = VIEWER_HI[h['axis']] if h['through'] else h['open_hi']
    entry = h['hi'] if entry_hi else h['lo']
    far = t0 if entry_hi else t1
    depth = abs(entry - far)
    cb = fcb = csk = None
    for k in ks[1:]:
        a, b = h['segs'][k]
        if b - a < 0.05:        # it would print as 0.0 deep: the rim of a cut thread or a sheet's skin, no counterbore
            continue
        at_entry = abs((b if entry_hi else a) - entry) < 0.05
        if at_entry and cb is None:
            cb = (2 * k, b - a)
        elif not at_entry and fcb is None:
            fcb = (2 * k, b - a)
    for a, b, half in h['cones']:
        at_entry = abs((b if entry_hi else a) - entry) < 0.05
        if at_entry and math.degrees(half) < SINK_DEG and (b - a) > 0.3:
            rr = r0 if not cb else cb[0] / 2
            csk = (2 * (rr + (b - a) * math.tan(half)), 2 * math.degrees(half))
    extra = []
    if cb:
        extra.append('⌴ ⌀%s ↧ %s' % (_fmt(cb[0], 2), _fmt(cb[1], 1)))
    if fcb:
        extra.append('⌴ ⌀%s ↧ %s FAR SIDE' % (_fmt(fcb[0], 2), _fmt(fcb[1], 1)))
    if csk:
        extra.append('⌵ ⌀%s X %s°' % (_fmt(csk[0], 1), _fmt(csk[1], 0)))
    d = h['d']
    center = tuple(h['base'][i] + entry * d[i] for i in range(3))
    rmax = max(ks) if not csk else csk[0] / 2
    rec = {'dia': 2 * r0, 'through': h['through'], 'depth': None if h['through'] else depth, 'cbore': cb, 'fcbore': fcb,
           'csk': csk}
    return {'rec': rec, 'dia': round(2 * r0, 2), 'depth': 'THRU' if h['through'] else round(depth, 1), 'extra': extra,
            'entry_hi': entry_hi, 'center': center, 'rmax': rmax, 'r0': r0, 'axis': h['axis'],
            'through': h['through']}
