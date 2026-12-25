"""Reads the whole hole round the spot the engineer picked (Fusion API), so any edge or wall of it gives the same hole.

From the picked edge or face the walls on the same axis are followed through the body: bores, countersinks, chamfers,
fillets, the floor of a counterbore and the flanks of a modeled thread. hole_shape.py says what they make."""
import adsk.core

from . import hole_shape as hs

TOL = hs.TOL        # cm
_LIMIT = 200        # faces looked at for one hole
FLANK = 1.3         # a modeled thread's flanks stay within this many times its bore


def is_face(entity):
    return hasattr(entity, 'edges')


def face_key(face):
    return (getattr(face, 'nativeObject', None) or face).tempId


class _Axis:
    def __init__(self, origin, direction):
        self.o, self.d = origin, direction.copy()
        self.d.normalize()

    def along(self, p):
        return self.o.vectorTo(p).dotProduct(self.d)

    def off(self, p):
        """Vector from the axis to the point."""
        v = self.o.vectorTo(p)
        back = self.d.copy()
        back.scaleBy(-v.dotProduct(self.d))
        v.add(back)
        return v

    def radius(self, p):
        v = self.off(p)
        return max(v.dotProduct(v), 0.0) ** 0.5

    def holds(self, origin, direction):
        d = direction.copy()
        d.normalize()
        return abs(d.dotProduct(self.d)) > 0.999999 and self.radius(origin) < TOL


def edges_of(face):
    """The face's edges, without the one of no length Fusion keeps at a cone's tip (it has no curve to ask)."""
    return [e for e in face.edges if not e.isDegenerate]


def circle(edge):
    return adsk.core.Circle3D.cast(edge.geometry) or adsk.core.Arc3D.cast(edge.geometry)


def _round_kind(face):
    t, st = face.geometry.surfaceType, adsk.core.SurfaceTypes
    return {st.CylinderSurfaceType: 'cylinder', st.ConeSurfaceType: 'cone', st.TorusSurfaceType: 'round'}.get(t)


def _is_plane(face):
    return face.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType


def _normal(face, point):
    ok, n = face.evaluator.getNormalAtPoint(point)
    return n if ok else None


def _is_wall(face):
    """A round face whose metal is outside it: a hole's wall, not a shaft's."""
    if _round_kind(face) is None:
        return False
    p = face.pointOnFace
    n = _normal(face, p)
    return n is not None and n.dotProduct(_Axis(face.geometry.origin, face.geometry.axis).off(p)) < 0


def _others(face):
    """[(edge, the face on its other side)]"""
    me, out = face_key(face), []
    for edge in edges_of(face):
        for i in range(edge.faces.count):
            other = edge.faces.item(i)
            if face_key(other) != me:
                out.append((edge, other))
    return out


def _points(edge, axis):
    """[(t, r)] along the edge."""
    c = circle(edge)
    if c is not None and axis.holds(c.center, c.normal):
        return [(axis.along(c.center), c.radius)]
    ok, a, b = edge.evaluator.getParameterExtents()
    out = []
    for i in range(9 if ok else 0):
        good, p = edge.evaluator.getPointAtParameter(a + (b - a) * i / 8.0)
        if good:
            out.append((axis.along(p), axis.radius(p)))
    return out


def _some_point(edge):
    ok, a, b = edge.evaluator.getParameterExtents()
    return edge.evaluator.getPointAtParameter(a + (b - a) * 0.37)[1]


def _rings(face, axis):
    """[(edge, face on its other side)] for the round edges of a flat face that are centred on the axis."""
    out = []
    for edge, other in _others(face):
        c = circle(edge)
        if c is not None and axis.holds(c.center, c.normal):
            out.append((edge, other))
    return out


def floor_axis(face):
    """Axis of the counterbore this flat face is the floor of (a hole's wall rises from its rim), or None."""
    if not _is_plane(face) or face.edges.count > 12:
        return None
    n = _normal(face, face.pointOnFace)
    for edge, other in _others(face):
        c = circle(edge)
        if n is not None and c is not None and _is_wall(other) and c.center.vectorTo(other.pointOnFace).dotProduct(n) > TOL:
            return _Axis(c.center, c.normal)
    return None


def _start(entity, point=None):
    """(axis, the first walls) of the hole the picked edge or face belongs to, or None. Between the turns of a modeled
    thread the walls are one face further; `point` then says whether the pick is near that hole at all."""
    if is_face(entity):
        if _is_plane(entity):
            axis = floor_axis(entity)
            return (axis, [o for _, o in _rings(entity, axis) if _is_wall(o)]) if axis else None
        near = [entity] if _round_kind(entity) else [o for _, o in _others(entity)]
    else:
        near = [entity.faces.item(i) for i in range(entity.faces.count)]
    walls = [f for f in near if _is_wall(f)]
    if not walls and not is_face(entity) and circle(entity) is None:
        walls = [o for f in near if not _is_plane(f) and _round_kind(f) is None for _, o in _others(f) if _is_wall(o)]
    if not is_face(entity) or _round_kind(entity) is None:
        p = point or (entity.pointOnFace if is_face(entity) else _some_point(entity))
        walls = [f for f in walls if _round_kind(f) != 'cylinder'
                 or _Axis(f.geometry.origin, f.geometry.axis).radius(p) < FLANK * f.geometry.radius
                 or not is_face(entity) and any(e is entity or e == entity for e in f.edges)]
    if not walls:
        return None
    c = None if is_face(entity) else circle(entity)
    if c is not None:
        axis = _Axis(c.center, c.normal)
        walls = [f for f in walls if axis.holds(f.geometry.origin, f.geometry.axis)]
        return (axis, walls) if walls else None
    if not is_face(entity) or not _round_kind(entity):
        walls.sort(key=lambda f: _Axis(f.geometry.origin, f.geometry.axis).radius(f.pointOnFace))
    axis = _Axis(walls[0].geometry.origin, walls[0].geometry.axis)
    return axis, walls[:1]


def _follow(axis, walls):
    """(walls of the hole, flanks of its modeled thread, [(edge, face outside the hole)])."""
    found, flanks, outside, seen, todo = [], [], [], set(), [(None, None, w) for w in walls]
    while todo and len(seen) < _LIMIT:
        source, edge, face = todo.pop(0)
        if face_key(face) in seen:
            continue
        if _round_kind(face):
            if axis.holds(face.geometry.origin, face.geometry.axis) and _is_wall(face):
                seen.add(face_key(face))
                found.append(face)
                todo += [(face, e, o) for e, o in _others(face)]
                continue
        elif _is_plane(face):
            rings = _rings(face, axis)
            if any(e is edge or e == edge for e, _ in rings):
                todo += [(None, e, o) for e, o in rings if _is_wall(o)]
        elif source is not None:
            widest = max([r for e in edges_of(source) for _, r in _points(e, axis)] + [0.0])
            if all(r <= FLANK * widest for e in edges_of(face) for _, r in _points(e, axis)):
                seen.add(face_key(face))
                flanks.append(face)
                todo += [(face, e, o) for e, o in _others(face)]
                continue
        if source is not None:
            outside.append((edge, face))
    return found, flanks, [(e, f) for e, f in outside if face_key(f) not in seen]


def _part(face, axis, thread):
    pts = [p for e in edges_of(face) for p in _points(e, axis)]
    if not pts:
        return None
    kind = _round_kind(face)
    lo, hi = min(pts), max(pts)
    if kind == 'cone' and hi[0] - lo[0] < TOL:       # one edge only: the tip of a drilled hole
        p = face.pointOnFace
        t, r = axis.along(p), axis.radius(p)
        tip = (lo[0] + (t - lo[0]) * lo[1] / (lo[1] - r), 0.0) if lo[1] - r > TOL else (t, r)
        lo, hi = min(lo, tip), max(lo, tip)
    r0, r1 = (face.geometry.radius,) * 2 if kind == 'cylinder' else (lo[1], hi[1])
    return hs.Part(lo[0], r0, hi[0], r1, kind, thread)


def _open(axis, outside, t, way):
    """True when the hole's end at `t` opens to the outside there (`way` is +1 or -1 along the axis)."""
    for edge, face in outside:
        if any(abs(p[0] - t) < 10 * TOL for p in _points(edge, axis)):
            n = _normal(face, _some_point(edge))
            if n is not None and n.dotProduct(axis.d) * way > 0.1:
                return True
    return False


class Read:
    """axis, shape (hole_shape.Shape), mouth (Point3D on the axis), into (unit Vector3D), edges: [(height over the
    mouth, edge)] of the round edges a joint can hold on to, face: the body's wall."""

    def __init__(self, shape, mouth, into, edges, face):
        self.shape, self.mouth, self.into, self.edges, self.face = shape, mouth, into, edges, face


def read(entity, point=None, thread_of=lambda face: None, copied_thread=lambda face: None):
    """The hole round the picked edge or face, or None when it is no hole wall. point: where it was clicked.
    thread_of(face) gives the thread Fusion keeps on a face; copied_thread(face) the one a pattern lost."""
    start = _start(entity, point)
    if start is None:
        return None
    axis, walls = start
    walls, flanks, outside = _follow(axis, walls)
    threads = {face_key(f): thread_of(f) for f in walls + flanks}
    parts = {}
    for f in walls:
        part = _part(f, axis, threads[face_key(f)])
        if part is not None:
            parts[face_key(f)] = part
    if not parts:
        return None
    bores = [k for k, p in parts.items() if p.kind == 'cylinder']
    if bores and not any(parts[k].thread for k in bores):
        thin = min(bores, key=lambda k: parts[k].r0)
        parts[thin].thread = (next((t for t in threads.values() if t), None)
                              or copied_thread(next(f for f in walls if face_key(f) == thin)))
    c = None if is_face(entity) else circle(entity)
    if c is not None:
        t = axis.along(c.center)
    elif point is not None:
        t = axis.along(point)
    elif is_face(entity):
        t = axis.along(entity.pointOnFace)
    else:
        ts = [p[0] for p in _points(entity, axis)]
        t = (min(ts) + max(ts)) / 2.0
    low, high = min(p.t0 for p in parts.values()), max(p.t1 for p in parts.values())
    ends = _open(axis, outside, low, -1), _open(axis, outside, high, 1)
    out = hs.describe(parts.values(), t, *ends)
    if out is None:
        return None
    shape, mouth_t, sign = out
    into = axis.d.copy()
    into.scaleBy(sign)
    step = axis.d.copy()
    step.scaleBy(mouth_t)
    mouth = axis.o.copy()
    mouth.translateBy(step)
    rims, seen = [], []
    for f in walls:
        for e in edges_of(f):
            k = circle(e)
            if k is not None and axis.holds(k.center, k.normal) and not any(e is x or e == x for x in seen):
                seen.append(e)
                rims.append(((mouth_t - axis.along(k.center)) * sign, k.radius, e))
    rims.sort(key=lambda r: (r[0] < -shape.body_depth - TOL or r[0] > TOL, abs(r[0]), r[1]))
    good = [r for r in rims if -shape.body_depth - TOL <= r[0] <= TOL] or rims
    body = next((f for f in walls if _round_kind(f) == 'cylinder' and abs(f.geometry.radius - shape.body_r) < TOL), walls[0])
    return Read(shape, mouth, into, [(h, e) for h, _, e in good], body)


def _miss(entity, point):
    """How far the point is from the edge or face, cm."""
    try:
        ok, at = entity.evaluator.getParameterAtPoint(point)
        good, p = entity.evaluator.getPointAtParameter(at)
        return p.distanceTo(point) if ok and good else 1.0
    except Exception:
        return 1.0


def clicked(entity, points):
    """The one of the points that lies on the edge or face (Fusion may give the click in the frame of the whole design
    or of the open component), or None."""
    best = min(points, key=lambda p: _miss(entity, p), default=None)
    return best if best is not None and _miss(entity, best) < 0.01 else None


def selectable(face, point=None):
    """True for a face a hole can be read from. Asked while the mouse moves, so it stays cheap."""
    if _is_plane(face):
        return floor_axis(face) is not None
    if _round_kind(face):
        return _is_wall(face)
    return face.edges.count <= 40 and _start(face, point) is not None
