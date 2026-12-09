"""The cut outline of a flat part: what a laser, plasma or router table cuts (ADR-116).

A view's lines are made for paper: hidden-line pieces, thinned by size on paper, near and far edges on top of each
other. A cutting table needs something else: closed contours at true size. So the cut outline does not come from the
view lines. It comes from the solid itself: a section through the middle of the part's thickness, square to the
view that looks through the thickness. Every contour of that section is closed, by construction.

Each contour is one closed loop of points with a DXF bulge per segment (0 for a straight piece, tan(turn / 4) for an
arc, counter-clockwise positive as the viewer sees it), or a circle. Lines, circles and arcs of the model stay exact;
any other curve (ellipse, spline) is points within CURVE_TOL_MM of the true curve. Coordinates are model millimetres
in the view plane: x along the view's right, y along its up, as the view's own lines.

Only a part with one solid whose thinnest side is along the view direction gets an outline; a blind pocket, an
engraving or a counterbore that does not reach the middle of the thickness is not cut.
"""
import math

CURVE_TOL_MM = 0.005   # most a cut point list may stray from the true curve, model mm
JOIN_TOL_MM = 0.001    # section edges meet at shared vertices; this only absorbs rounding
THIN_RATIO = 0.9       # the thinnest side must be clearly thinner than the next one


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _tight_box(shape):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    p, q = box.CornerMin(), box.CornerMax()
    return (p.X(), p.Y(), p.Z()), (q.X(), q.Y(), q.Z())


def thin_axis(shape):
    """(axis index 0/1/2, thickness, middle along that axis) for a single flat solid, else None."""
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    solids = 0
    explorer = TopExp_Explorer(shape, TopAbs_SOLID)
    while explorer.More():
        solids += 1
        explorer.Next()
    if solids != 1:
        return None
    lo, hi = _tight_box(shape)
    sizes = [hi[i] - lo[i] for i in range(3)]
    order = sorted(range(3), key=lambda i: sizes[i])
    if sizes[order[0]] <= 0 or sizes[order[0]] > THIN_RATIO * sizes[order[1]]:
        return None
    axis = order[0]
    return axis, sizes[axis], (lo[axis] + hi[axis]) / 2.0


def looks_through(toward, axis):
    """True when the view direction runs along the model axis `axis`."""
    return abs(abs(toward[axis]) - 1.0) < 1e-9


def _section_edges(shape, axis, middle):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Dir, gp_Pln, gp_Pnt
    point = [0.0, 0.0, 0.0]
    point[axis] = middle
    normal = [0.0, 0.0, 0.0]
    normal[axis] = 1.0
    section = BRepAlgoAPI_Section(shape, gp_Pln(gp_Pnt(*point), gp_Dir(*normal)))
    section.Build()
    if not section.IsDone():
        return []
    as_edge = getattr(TopoDS, 'Edge_s', None) or TopoDS.Edge     # the name differs between OCP builds
    edges = []
    explorer = TopExp_Explorer(section.Shape(), TopAbs_EDGE)
    while explorer.More():
        edges.append(as_edge(explorer.Current()))
        explorer.Next()
    return edges


def _piece(edge, right, up):
    """One section edge as a 2D piece: {'pts': [...], 'bulge': [...]} from start to end (bulge per segment), or a
    {'circle'} for a whole circle."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Line
    from sheet2d.engines.curves import sweep_of
    curve = BRepAdaptor_Curve(edge)
    u0, u1 = curve.FirstParameter(), curve.LastParameter()

    def at(u):
        p = curve.Value(u)
        q = (p.X(), p.Y(), p.Z())
        return (_dot(q, right), _dot(q, up))

    kind = curve.GetType()
    if kind == GeomAbs_Line:
        return {'pts': [at(u0), at(u1)], 'bulge': [0.0]}
    if kind == GeomAbs_Circle:
        circ = curve.Circle()
        c = circ.Location()
        c2 = (_dot((c.X(), c.Y(), c.Z()), right), _dot((c.X(), c.Y(), c.Z()), up))
        r = circ.Radius()
        if abs(u1 - u0) >= 2.0 * math.pi - 1e-9:
            return {'circle': {'c': c2, 'r': r}}
        samples = [at(u0 + (u1 - u0) * k / 16.0) for k in range(17)]
        got = sweep_of([math.atan2(p[1] - c2[1], p[0] - c2[0]) for p in samples])
        if got is not None:
            turn = got[1] - got[0]
            return {'pts': [samples[0], samples[-1]], 'bulge': [math.tan(turn / 4.0)], 'arc': (c2, r, turn)}
    sampler = GCPnts_QuasiUniformDeflection(curve, CURVE_TOL_MM, u0, u1)
    if not sampler.IsDone() or sampler.NbPoints() < 2:
        pts = [at(u0 + (u1 - u0) * k / 64.0) for k in range(65)]
    else:
        pts = [at(sampler.Parameter(i)) for i in range(1, sampler.NbPoints() + 1)]
    pts[0], pts[-1] = at(u0), at(u1)
    return {'pts': pts, 'bulge': [0.0] * (len(pts) - 1)}


def _reverse(piece):
    return dict(piece, pts=piece['pts'][::-1], bulge=[-b for b in piece['bulge'][::-1]])


def _near(a, b, tol):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def _chain(pieces, tol):
    """Closed loops from the pieces, joined end to start. A piece that closes no loop is returned in `loose`."""
    left = list(pieces)
    loops, loose = [], []
    while left:
        run = [left.pop(0)]
        while not _near(run[-1]['pts'][-1], run[0]['pts'][0], tol):
            end = run[-1]['pts'][-1]
            for i, other in enumerate(left):
                if _near(other['pts'][0], end, tol):
                    run.append(left.pop(i))
                    break
                if _near(other['pts'][-1], end, tol):
                    run.append(_reverse(left.pop(i)))
                    break
            else:
                break
        if _near(run[-1]['pts'][-1], run[0]['pts'][0], tol):
            loops.append(run)
        else:
            loose.extend(run)
    return loops, loose


def _loop_item(run):
    """One closed contour: a circle when it is whole arcs of one circle, else points with a bulge per segment."""
    arcs = [p.get('arc') for p in run]
    if all(arcs):
        (c, r, _t) = arcs[0]
        same = all(_near(a[0], c, JOIN_TOL_MM) and abs(a[1] - r) <= JOIN_TOL_MM for a in arcs)
        if same and abs(abs(sum(a[2] for a in arcs)) - 2.0 * math.pi) < 1e-6:
            return {'kind': 'circle', 'c': c, 'r': r, 'style': 'cut'}
    pts, bulge = [], []
    for piece in run:
        pts.extend(piece['pts'][:-1])          # the next piece starts where this one ends
        bulge.extend(piece['bulge'])
    return {'kind': 'loop', 'pts': pts, 'bulge': bulge, 'closed': True, 'style': 'cut'}


def cut_outline(shape, toward, right, up):
    """{'thickness', 'loops': [...], 'open': n} for a flat single-solid part seen through its thickness, else None.
    'open' counts section pieces that closed no contour (0 for a sound solid)."""
    found = thin_axis(shape)
    if found is None:
        return None
    axis, thickness, middle = found
    if not looks_through(toward, axis):
        return None
    pieces, loops = [], []
    for edge in _section_edges(shape, axis, middle):
        piece = _piece(edge, right, up)
        if 'circle' in piece:
            loops.append(dict(piece['circle'], kind='circle', style='cut'))
        else:
            pieces.append(piece)
    runs, loose = _chain(pieces, JOIN_TOL_MM)
    loops.extend(_loop_item(run) for run in runs)
    if not loops:
        return None
    return {'thickness': thickness, 'loops': loops, 'open': len(loose)}
