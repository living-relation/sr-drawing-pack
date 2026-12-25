"""Reads the picked hole, makes or reuses the screw, nut or washer component, places it and joins it (Fusion API).

Every placed fastener is a real component with a solid body saved in the design, so anyone can open the design
without the add-in. data/catalog.json is only the size table the add-in builds new parts from.

Stacks: place_stack() puts a screw (or a lone nut or washer) plus any number of nuts and washers on the near side
(the picked side, under the screw head) and the far side (the other end of a through hole), in the order given,
each sitting on the one before. Parts already placed at that edge are stacked on too. A press-in part uses the
same stack: a mating screw on an internal thread, or a nut and washer on a stud. A mismatched thread is skipped."""
import re

import adsk.core
import adsk.fusion

from . import fastener_core as fc
from . import fastener_geom as geom
from . import fastener_hole as fh
from . import hole_shape as hs

ATTR = 'srfastener'
_TOL = 1e-4  # cm


class Hole:
    """centre (Point3D, world: the middle of the mouth), into (unit Vector3D pointing into the material), radius (cm)
    of the part the screw goes in, thread (str|None).
    frame: Matrix3D taking the edge's own geometry to world, or None when the edge is already in world space.
    shape: hole_shape.Shape when the whole hole was read. rims: [(height over the mouth, round edge)] a joint can hold
    on to. face: the wall a joint holds on to when the hole has no round edge."""

    def __init__(self, edge, centre, into, radius, thread, frame=None, shape=None, rims=None, face=None):
        self.edge, self.centre, self.into, self.radius, self.thread = edge, centre, into, radius, thread
        self.frame, self.shape, self.face = frame, shape, face
        self.rims = rims if rims is not None else [(0.0, edge)]

    @property
    def unclear(self):
        return self.shape.unclear if self.shape else None

    def rim_near(self, height):
        """(height, edge) of the round edge nearest a part that sits `height` over the mouth, or None."""
        return min(self.rims, key=lambda r: abs(r[0] - height)) if self.rims else None


def _hole_feature_thread(native, comp):
    """Designation from a tapped Hole feature whose side faces include this face (Fusion Hole command, Tapped)."""
    try:
        for hf in comp.features.holeFeatures:
            try:
                faces = hf.sideFaces
                hit = any(faces.item(i).tempId == native.tempId for i in range(faces.count))
                if not hit:
                    continue
                for name in ('tappedHoleInfo', 'threadInfo'):
                    try:
                        ti = getattr(hf, name, None)
                    except Exception:  # not a tapped hole
                        ti = None
                    if ti is not None and getattr(ti, 'threadDesignation', None):
                        return ti.threadDesignation
            except Exception:
                continue
    except Exception:
        pass
    return None


def _thread_designation(face):
    """Designation of a thread on this hole face, if any (e.g. 'M3x0.5'): a Thread feature, or a tapped Hole
    feature. None means a plain (untapped) hole."""
    try:
        native = face.nativeObject or face
        comp = native.body.parentComponent
        des = _hole_feature_thread(native, comp)
        if des:
            return des
        for tf in comp.features.threadFeatures:
            try:
                faces = tf.faces
                for i in range(faces.count):
                    if faces.item(i).tempId == native.tempId:
                        return tf.threadInfo.threadDesignation
            except Exception:
                continue
    except Exception:
        pass
    return None


def _tapped_bores(comp):
    """[(radius, designation)]: the narrowest bore of every tapped Hole feature and threaded face in the component."""
    out = []
    groups = [(hf, 'sideFaces') for hf in comp.features.holeFeatures] + [(tf, 'faces') for tf in comp.features.threadFeatures]
    for feature, where in groups:
        try:
            faces = getattr(feature, where)
            bores = [f for f in (faces.item(i) for i in range(faces.count))
                     if f.geometry.surfaceType == adsk.core.SurfaceTypes.CylinderSurfaceType]
            if bores:
                thin = min(bores, key=lambda f: f.geometry.radius)
                des = _thread_designation(thin)
                if des:
                    out.append((thin.geometry.radius, des))
        except Exception:
            continue
    return out


def _copied_thread(face):
    """Designation for a bore a pattern or mirror repeated: Fusion keeps the thread on the first one only. A tapped
    bore has its thread's minor diameter (M6x1: 5.035 mm), which no drilled hole has, so the tapped bore of the same
    size gives the thread; two different ones are not guessed."""
    try:
        comp = (face.nativeObject or face).body.parentComponent
        found = {des for radius, des in _tapped_bores(comp) if abs(radius - face.geometry.radius) < 1e-5}
        return found.pop() if len(found) == 1 else None
    except Exception:
        return None


def measure_mount(edge):
    """(sheet thickness mm, minimum centerline-to-edge mm) from the picked hole, or (None, None).
    Sheet thickness is the cylindrical wall's extent along the hole. Edge distance is the nearest
    other edge on a flat face of the hole. Hardness is not in the model."""
    curve = adsk.core.Circle3D.cast(edge.geometry) or adsk.core.Arc3D.cast(edge.geometry)
    if curve is None:
        return None, None
    normal = curve.normal.copy()
    normal.normalize()
    centre = curve.center
    sheet = None
    for i in range(edge.faces.count):
        face = edge.faces.item(i)
        if face.geometry.surfaceType != adsk.core.SurfaceTypes.CylinderSurfaceType:
            continue
        box = face.boundingBox
        lo, hi = box.minPoint, box.maxPoint
        dots = []
        for x in (lo.x, hi.x):
            for y in (lo.y, hi.y):
                for z in (lo.z, hi.z):
                    dots.append((x - centre.x) * normal.x + (y - centre.y) * normal.y + (z - centre.z) * normal.z)
        sheet = (max(dots) - min(dots)) * 10.0
        break
    nearest = None
    for i in range(edge.faces.count):
        face = edge.faces.item(i)
        if face.geometry.surfaceType != adsk.core.SurfaceTypes.PlaneSurfaceType:
            continue
        for other in face.edges:
            if other == edge:
                continue
            try:
                ok, point = other.evaluator.getClosestPointTo(centre)
            except Exception:
                continue
            if not ok:
                continue
            dist = point.distanceTo(centre) * 10.0
            if nearest is None or dist < nearest:
                nearest = dist
    return sheet, nearest


def _token(obj):
    try:
        return obj.entityToken
    except Exception:
        return None


def frame_to_world(design, edge):
    """Matrix taking `edge`'s geometry to world space, or None when it already is in world space.
    Fusion reports an entity in the frame of the component that owns it: the root frame is world, but an edge
    on the active sub-component's own body, or on a body of one of its children, is local to that sub-component.
    Reading those as world put the parts in the wrong place and the wrong way round (bug 2026-12-04: screw head
    and nut buried in the plate in a rotated sub-component)."""
    try:
        active = design.activeOccurrence
        if active is None:
            return None  # the root is active: everything is already world
        ctx = edge.assemblyContext
        if ctx is None:
            owner = edge.body.parentComponent
            in_root = _token(owner) == _token(design.rootComponent)
        else:
            while ctx.assemblyContext is not None:  # outermost occurrence of the proxy's path
                ctx = ctx.assemblyContext
            top = _token(ctx)
            in_root = any(_token(o) == top for o in design.rootComponent.occurrences)
        return None if in_root else active.transform2.copy()
    except Exception:
        return None


def _to_world_point(m, p):
    if m is None:
        return p
    out = p.copy()
    out.transformBy(m)
    return out


def _to_world_vector(m, v):
    if m is None:
        return v
    out = v.copy()
    out.transformBy(m)
    return out


def _picked(pick):
    """(edge or face, clicked point or None) of a pick: the entity alone, or the two together."""
    return pick if isinstance(pick, tuple) else (pick, None)


def read_hole(pick, flip=False, design=None):
    """The hole at a picked edge or face. Any edge or wall of a hole gives the same one (fastener_hole.read). A round
    edge that is on no hole wall is read by itself. flip: the part turns round in place, at the round edge that was
    picked, else at the mouth."""
    entity, point = _picked(pick)
    if design is None:
        design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
    m = frame_to_world(design, entity)
    if point is not None:
        back = m.copy() if m is not None else None
        point = fh.clicked(entity, [point] + ([_to_world_point(back, point)] if back is not None and back.invert() else []))
    got = fh.read(entity, point, _thread_designation, _copied_thread)
    if got is None:
        return None if fh.is_face(entity) else _read_edge(entity, flip, m)
    shape, centre, into, rims = got.shape, got.mouth, got.into, got.edges
    if flip:
        into.scaleBy(-1)
        ring = None if fh.is_face(entity) else fh.circle(entity)
        if ring is not None:
            centre, rims = ring.center, [(0.0, entity)]
        else:
            rims = rims[:1]
    return Hole(rims[0][1] if rims else None, _to_world_point(m, centre), _to_world_vector(m, into), shape.body_r,
                shape.thread, m, None if flip else shape, rims, got.face)


def _read_edge(edge, flip, m):
    """A round edge that belongs to no hole wall (the rim of a boss, the edge of a thin disc)."""
    circle = fh.circle(edge)
    if circle is None:
        return None
    centre, normal, radius = circle.center, circle.normal.copy(), circle.radius
    normal.normalize()
    into = None
    for i in range(edge.faces.count):
        face = edge.faces.item(i)
        if face.geometry.surfaceType in (adsk.core.SurfaceTypes.CylinderSurfaceType, adsk.core.SurfaceTypes.ConeSurfaceType):
            v = centre.vectorTo(face.pointOnFace).dotProduct(normal)
            if abs(v) > _TOL:
                into = normal.copy()
                if v < 0:
                    into.scaleBy(-1)
                break
    if into is None:  # no wall found: point away from the planar face's side we can't see; user can flip
        into = normal.copy()
        into.scaleBy(-1)
    if flip:
        into.scaleBy(-1)
    return Hole(edge, _to_world_point(m, centre), _to_world_vector(m, into), radius, None, m)


def world_matrix(hole, offset=0.0):
    """Part +z points out of the hole (head side); origin on the seat plane, moved `offset` cm outward."""
    z = hole.into.copy()
    z.scaleBy(-1)
    ref = adsk.core.Vector3D.create(1, 0, 0) if abs(z.x) < 0.9 else adsk.core.Vector3D.create(0, 1, 0)
    x = ref.crossProduct(z)
    x.normalize()
    y = z.crossProduct(x)
    origin = hole.centre.copy()
    if offset:
        v = z.copy()
        v.scaleBy(offset)
        origin.translateBy(v)
    m = adsk.core.Matrix3D.create()
    m.setWithCoordinateSystem(origin, x, y, z)
    return m


def _attr(comp, name):
    a = comp.attributes.itemByName(ATTR, name)
    return a.value if a else None


def stack_top(design, hole):
    """How far (cm) out of the hole's mouth the top of the SR nuts and washers already stacked there is, or None when
    there are none: those on the hole's axis that touch each other, the first one on the mouth or, in a counterbore
    or countersink, somewhere above the start of the hole's body."""
    out = hole.into.copy()
    out.scaleBy(-1)
    spans = []
    for occ in design.rootComponent.allOccurrences:
        comp = occ.component
        if _attr(comp, 'kind') not in ('nut', 'washer'):
            continue
        try:
            t = float(_attr(comp, 'thickness'))
        except (TypeError, ValueError):
            continue
        origin, _, _, z = occ.transform2.getAsCoordinateSystem()
        if z.dotProduct(out) < 0.999:
            continue
        v = hole.centre.vectorTo(origin)
        along = v.dotProduct(out)
        radial2 = max(v.dotProduct(v) - along * along, 0.0)
        if radial2 > 1e-6:
            continue
        spans.append((along, along + t))
    lowest = -(hole.shape.body_depth if hole.shape else 0.0) - 1e-3
    top = None
    for lo, hi in sorted(spans):
        if lo < lowest:
            continue
        if lo > (1e-3 if top is None else top + 1e-3):
            break
        top = hi if top is None else max(top, hi)
    return top


def stack_offset(design, hole):
    """Where the next part's seat is on a flat face: the top of the parts already stacked there, else 0."""
    return stack_top(design, hole) or 0.0


def _owned_by(design, comp):
    """True when `comp` belongs to this design file. design.allComponents also lists the components inside linked
    (referenced) designs; Fusion cannot add a new occurrence of those here."""
    try:
        return comp.parentDesign == design
    except Exception:
        return True


def _find_component(design, pn):
    """The SR component with this part number that this design owns, or None. A match inside a linked design is
    skipped: Fusion cannot add an occurrence of it here ('add operation failed'; bug 2026-11-25, linked holes)."""
    for comp in design.allComponents:
        if not _owned_by(design, comp):
            continue
        a = comp.attributes.itemByName(ATTR, 'part_number')
        if a and a.value == pn:
            return comp
    return None


def _library_material(app, name):
    for libname in ('Fusion Material Library',):
        lib = app.materialLibraries.itemByName(libname)
        if lib:
            m = lib.materials.itemByName(name)
            if m:
                return m
    return None


def _material(app, design, name, base, notes):
    """A design material called `name` (Daniel's plain material name, e.g. 'Stainless Steel'), copied from the
    library material `base` so mass and stiffness are right. Made once per design and reused."""
    try:
        m = design.materials.itemByName(name)
        if m:
            return m
    except Exception:
        pass
    src = _library_material(app, base)
    if src is None:
        notes.append('material not found: %s' % base)
        return None
    try:
        return design.materials.addByCopy(src, name)
    except Exception as e:
        notes.append('could not make material "%s" (%s); used %s' % (name, e, base))
        return src


APPEARANCE_FALLBACK = {'Steel - Galvanized (Small)': ['Steel - Galvanized (Small)', 'Steel - Satin']}


def _appearance(app, design, name):
    for want in APPEARANCE_FALLBACK.get(name, [name]):
        a = design.appearances.itemByName(want)
        if a:
            return a
        for libname in ('Fusion Appearance Library', 'Fusion Material Library'):
            lib = app.materialLibraries.itemByName(libname)
            if lib:
                src = lib.appearances.itemByName(want)
                if src:
                    return design.appearances.addByCopy(src, want)
    return None


def _tip_end_location(face, tip_z):
    """ThreadLocations value whose end of this cylindrical face is the screw tip (lowest z in the component)."""
    ev = face.evaluator
    rng = ev.parametricRange()
    best = None
    for axis in (0, 1):
        a0 = adsk.core.Point2D.create(rng.minPoint.x, rng.minPoint.y)
        a1 = adsk.core.Point2D.create(rng.maxPoint.x if axis == 0 else rng.minPoint.x,
                                      rng.maxPoint.y if axis == 1 else rng.minPoint.y)
        _, p0 = ev.getPointAtParameter(a0)
        _, p1 = ev.getPointAtParameter(a1)
        dz = p1.z - p0.z
        if best is None or abs(dz) > abs(best[1]):
            best = (axis, dz, p0.z, p1.z)
    _, dz, z_lo, z_hi = best
    low_is_tip = abs(z_lo - tip_z) < abs(z_hi - tip_z)
    return (adsk.fusion.ThreadLocations.LowEndThreadLocation if low_is_tip
            else adsk.fusion.ThreadLocations.HighEndThreadLocation)


def _apply_thread(comp, fam, row, length, notes):
    try:
        spec = fc.thread_spec(fam, row)
        if spec is None:
            return
        ttype, designation, tclass = spec
        query = comp.features.threadFeatures.threadDataQuery
        body = comp.bRepBodies.item(0)
        g = fc.press_geometry(fam, row, length) if fc.kind(fam) == 'press-in' else fc.geometry(fam, row, length)
        r = g['r']
        face = None
        for f in body.faces:
            if f.geometry.surfaceType == adsk.core.SurfaceTypes.CylinderSurfaceType:
                cyl = adsk.core.Cylinder.cast(f.geometry)
                if abs(cyl.radius - r) < _TOL:
                    if face is None or f.area > face.area:
                        face = f
        if face is None:
            notes.append('cosmetic thread skipped: no shank face found')
            return
        size_list = query.allSizes(ttype)
        nominal = None
        for s in size_list:
            for d in query.allDesignations(ttype, s):
                if d == designation:
                    nominal = s
        if nominal is None:
            notes.append('cosmetic thread skipped: Fusion has no %s %s' % (ttype, designation))
            return
        info = comp.features.threadFeatures.createThreadInfo(False, ttype, designation, tclass)
        faces = adsk.core.ObjectCollection.create()
        faces.add(face)
        ti = comp.features.threadFeatures.createInput(faces, info)
        ti.isModeled = False
        shank_len = g['shank'][0] - g['shank'][1]
        if g['thread_len'] < shank_len - 1e-4:
            ti.isFullLength = False
            ti.threadLength = adsk.core.ValueInput.createByReal(g['thread_len'])
            ti.threadOffset = adsk.core.ValueInput.createByReal(0.0)
            ti.threadLocation = _tip_end_location(face, -g['L'] + g.get('point_h', 0.0))
        else:
            ti.isFullLength = True
        comp.features.threadFeatures.add(ti)
    except Exception as e:  # cosmetic only; never block placing the screw
        notes.append('cosmetic thread skipped: %s' % e)


# True while the dialog's live preview is placing parts. Preview parts are tagged so hardware_at() does not
# mistake them for parts already in the hole (Fusion keeps the preview on screen while inputs change).
PREVIEW = False


def _mark_preview(occ):
    # on the occurrence: a preview often reuses a component that is already in the design
    if PREVIEW:
        try:
            occ.attributes.add(ATTR, 'preview', '1')
        except Exception:
            pass


def _is_preview(occ):
    try:
        native = occ.nativeObject or occ
        return native.attributes.itemByName(ATTR, 'preview') is not None
    except Exception:
        return False


def make_component(app, design, parent, cat, fam, row, length, finish_key, matrix, thread=True, notes=None):
    """Create (or reuse) the screw component and add an occurrence at `matrix` (parent-local)."""
    notes = notes if notes is not None else []
    bom = fc.bom_fields(cat, fam, row, length, finish_key)
    pn = bom['part_number']
    existing = _find_component(design, pn)
    if existing is not None:
        occ = parent.occurrences.addExistingComponent(existing, matrix)
        _mark_preview(occ)
        return occ, notes
    occ = parent.occurrences.addNewComponent(matrix)
    _mark_preview(occ)
    comp = occ.component
    comp.name = pn
    comp.partNumber = pn
    comp.description = bom['description']
    press = fc.kind(fam) == 'press-in'
    is_part = fc.kind(fam) not in ('screw', 'press-in')
    if press:
        built = geom.build_press_body(fam, row, length)
    elif is_part:
        built = geom.build_part_body(fam, row, length)[0]
    else:
        built = geom.build_body(fam, row, length)
    bodies = built if isinstance(built, (list, tuple)) else [built]
    if design.designType == adsk.fusion.DesignTypes.ParametricDesignType:
        bf = comp.features.baseFeatures.add()
        bf.startEdit()
        for one in bodies:
            comp.bRepBodies.add(one, bf)
        bf.finishEdit()
        bf.name = 'SR Fastener'
    else:
        for one in bodies:
            comp.bRepBodies.add(one)
    for i in range(comp.bRepBodies.count):
        comp.bRepBodies.item(i).name = pn if i == 0 else (pn + ' nut')
    b = comp.bRepBodies.item(0)
    mat = _material(app, design, bom['material'], bom['base_material'], notes)
    if mat:
        comp.material = mat
        for i in range(comp.bRepBodies.count):
            comp.bRepBodies.item(i).material = mat
    ap = _appearance(app, design, bom['appearance'])
    if ap:
        for i in range(comp.bRepBodies.count):
            comp.bRepBodies.item(i).appearance = ap
    else:
        notes.append('appearance not found: %s' % bom['appearance'])
    for k in ('part_number', 'description', 'finish', 'finish_key', 'grade'):
        comp.attributes.add(ATTR, k, str(bom[k]))
    comp.attributes.add(ATTR, 'family', fam['code'])
    comp.attributes.add(ATTR, 'size', row['size'])
    comp.attributes.add(ATTR, 'length', str(length) if length is not None else '')
    comp.attributes.add(ATTR, 'kind', fc.kind(fam))
    if is_part:
        comp.attributes.add(ATTR, 'thickness', repr(fc.part_geometry(fam, row, length)['thickness']))
    elif press:
        _press_properties(design, comp, fam, row, length, notes)
        if thread and fam.get('shape') == 'stud' and design.designType == adsk.fusion.DesignTypes.ParametricDesignType:
            _apply_thread(comp, fam, row, length, notes)
    elif thread and design.designType == adsk.fusion.DesignTypes.ParametricDesignType:
        _apply_thread(comp, fam, row, length, notes)
    return occ, notes


def _param_name(pn, suffix):
    safe = re.sub(r'[^A-Za-z0-9]', '_', pn)
    return 'pem_%s_%s' % (safe, suffix)


def _press_properties(design, comp, fam, row, length, notes):
    """Hole size, tolerance and minimum sheet as user parameters and attributes.
    They are not written into the description, so they are not a BOM column."""
    spec = fc.mount_spec(fam, row, length)
    comp.attributes.add(ATTR, 'mount_hole', '%g mm' % spec['hole'])
    comp.attributes.add(ATTR, 'mount_tol', '+%g/-%g mm' % (spec['hole_plus'], spec['hole_minus']))
    comp.attributes.add(ATTR, 'min_sheet', '%g mm' % spec['min_sheet'])
    comp.attributes.add(ATTR, 'citation', spec['citation'])
    try:
        params = design.userParameters
    except Exception as e:
        notes.append('user parameters not added: %s' % e)
        return
    # The PEM designation does not use the finish key; the family's finish still satisfies the call.
    pn = fc.part_number(fam, row, length, fam['finishes'][0])
    for suffix, mm, comment in fc.parameter_values(fam, row, length):
        name = _param_name(pn, suffix)
        try:
            if params.itemByName(name) is None:
                params.add(name, adsk.core.ValueInput.createByReal(mm / 10.0), 'mm', comment)
        except Exception as e:
            notes.append('user parameter %s not added: %s' % (name, e))


def _seat_edge(occ, matrix, prefer_radius, fallback=None):
    """Circular edge of the placed screw whose centre is the seat point; closest radius to the hole wins.
    `matrix` is the placement matrix in the frame the new occurrence's edges are reported in: local to the
    active component, because the occurrence is native to it (bug 2026-12-04: with a rotated sub-component
    active, the world seat point matched no edge, so 'seat edge not found' and no joint). `fallback` is the
    world matrix, tried only when nothing matches the local one (root active: the two are the same)."""
    for m in (matrix, fallback):
        if m is None:
            continue
        origin = m.translation
        seat = adsk.core.Point3D.create(origin.x, origin.y, origin.z)
        best = None
        for body in occ.bRepBodies:
            for e in body.edges:
                c = adsk.core.Circle3D.cast(e.geometry) or adsk.core.Arc3D.cast(e.geometry)  # arcs: split washer
                if c and c.center.distanceTo(seat) < 1e-3:
                    score = abs(c.radius - prefer_radius)
                    if best is None or score < best[0]:
                        best = (score, e)
        if best:
            return best[1]
    return None


def to_world(design, m):
    """`m`, a matrix local to the active component (what addNewComponent and a native occurrence's transform2
    use), expressed in the root (world) frame. With the root active it is a plain copy."""
    out = m.copy()
    active = design.activeOccurrence
    if active is not None:
        out.transformBy(active.transform2)
    return out


def world_pose(design, occ):
    """Where the part really is, as a world matrix. With a sub-component active, the native occurrence keeps the
    transform it was placed with: a joint moves it only as seen from the root, so transform2 stays stale and
    reads 'landed' however the joint came out (bug 2026-12-04: screw head and far-side nut buried in the plate
    with isFlipped False). The proxy in the root's context carries the solved pose."""
    active = design.activeOccurrence
    if active is None:
        return occ.transform2
    try:
        return occ.createForAssemblyContext(active).transform2
    except Exception:
        return to_world(design, occ.transform2)


def landed(design, occ, want_m, tol=1e-3):
    """True when the placed part sits where `want_m` (a WORLD matrix) says: seat point and +z. The part's own
    transform2 is local to the active component, so it is taken to world first. Comparing it raw against a
    world matrix picked the wrong joint flip whenever the sub-component was rotated (bug 2026-12-02: screws
    head-down and nuts on the wrong side in AOI Assembly, Prototype Fixture, DRG)."""
    now = world_pose(design, occ)
    want_z = want_m.getAsCoordinateSystem()[3]
    now_z = now.getAsCoordinateSystem()[3]
    return (now_z.dotProduct(want_z) > 0.999
            and now.translation.asPoint().distanceTo(want_m.translation.asPoint()) < tol)


def _put_back(design, occ, local_m, world_m):
    """Return the part to where it was placed. A native occurrence in the active sub-component refuses transform2
    once a joint has moved it ('transform overrides can only be set on Occurrence proxy from root component'), so
    the root-context proxy takes the world matrix instead."""
    try:
        occ.transform2 = local_m
        return
    except Exception:
        active = design.activeOccurrence
        if active is None:
            raise
    occ.createForAssemblyContext(active).transform2 = world_m


def _release_ground(occ):
    """Un-ground `occ` when Fusion grounded it to its parent; True if it did. Fusion grounds the first occurrence
    added to a component (isGroundToParent). A grounded part cannot take a rigid joint: the joint comes out
    'Can't resolve some component positions ... conflicts with assembly relationships (Compute Failed)' (bug
    2026-12-04: the first screw or nut placed in an empty design or sub-component)."""
    try:
        if occ.isGroundToParent:
            occ.isGroundToParent = False
            return True
    except Exception:
        pass
    return False


def _reground(occ):
    try:
        occ.isGroundToParent = True
    except Exception:
        pass


def join(design, parent, occ, hole, world_m, local_m, notes, offset=0.0):
    """Rigid joint (see _join). The part is un-grounded first, and grounded again if no joint was made."""
    released = False
    if design.designType == adsk.fusion.DesignTypes.ParametricDesignType:
        released = _release_ground(occ)
    joint = _join(design, parent, occ, hole, world_m, local_m, notes, offset)
    if joint is None and released:
        _reground(occ)
    return joint


def _join(design, parent, occ, hole, world_m, local_m, notes, offset=0.0):
    """Rigid joint between the part's seat edge and the nearest round edge of the hole. `offset`: how far out of the
    hole's mouth the seat is (stacking), cm, negative inside a counterbore or countersink.
    Tries both flip states and both offset signs and keeps the one that lands where world_m says."""
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        notes.append('no joint: design is in direct modeling mode')
        return None
    try:
        screw_edge = _seat_edge(occ, local_m, hole.radius, world_m)
        if screw_edge is None:
            notes.append('no joint: seat edge not found')
            return None
        key = adsk.fusion.JointKeyPointTypes.CenterKeyPoint
        g1 = adsk.fusion.JointGeometry.createByCurve(screw_edge, key)
        rim = hole.rim_near(offset)
        if rim is not None:
            offset -= rim[0]
            g2 = adsk.fusion.JointGeometry.createByCurve(rim[1], key)
        else:       # a hole through a slanted or curved face: no round edge, so its wall holds the part
            g2 = adsk.fusion.JointGeometry.createByNonPlanarFace(hole.face, adsk.fusion.JointKeyPointTypes.StartKeyPoint)
            held = _to_world_point(hole.frame, g2.origin)
            offset += hole.centre.vectorTo(held).dotProduct(hole.into)
        if abs(offset) < 1e-6:
            offset = 0.0
        joint = None
        tries = [(f, sg) for f in (False, True) for sg in ((1.0, -1.0) if offset else (1.0,))]
        for flipped, sign in tries:
            ji = parent.joints.createInput(g1, g2)
            ji.setAsRigidJointMotion()
            ji.isFlipped = flipped
            if offset:
                ji.offset = adsk.core.ValueInput.createByReal(sign * offset)
            joint = parent.joints.add(ji)
            if landed(design, occ, world_m):
                break
            joint.deleteMe()
            joint = None
            _put_back(design, occ, local_m, world_m)  # before the next try
            screw_edge = _seat_edge(occ, local_m, hole.radius, world_m)
            g1 = adsk.fusion.JointGeometry.createByCurve(screw_edge, key)
        if joint is None:
            notes.append('no joint: neither joint direction kept the screw in the hole')
            return None
        got = world_pose(design, occ).translation
        if got.asPoint().distanceTo(world_m.translation.asPoint()) > 1e-3:
            notes.append('joint moved the screw off the hole centre; check it')
        return joint
    except Exception as e:
        notes.append('no joint: %s' % e)
        return None


_STACKS = ('cap', 'button', 'flbutton', 'pan', 'cheese', 'hex')  # screw heads that sit on a washer (not flat or set screws)


def far_side(hole):
    """The other end of the hole (exit edge of a through hole), as a Hole whose `into` points back into the part.
    None for a blind hole."""
    axis = hole.into
    best = None
    try:
        edges = (hole.edge or hole.face).body.edges
    except Exception:
        return None
    for e in edges:
        c = adsk.core.Circle3D.cast(e.geometry)
        if c is None:
            continue
        n = _to_world_vector(hole.frame, c.normal).copy()
        n.normalize()
        if abs(n.dotProduct(axis)) < 0.999:
            continue
        centre = _to_world_point(hole.frame, c.center)
        v = hole.centre.vectorTo(centre)
        along = v.dotProduct(axis)
        if along <= _TOL:
            continue
        if max(v.dotProduct(v) - along * along, 0.0) > 1e-6:
            continue
        exit_face = False
        for i in range(e.faces.count):
            f = e.faces.item(i)
            if f.geometry.surfaceType != adsk.core.SurfaceTypes.PlaneSurfaceType:
                continue
            ok, normal = f.evaluator.getNormalAtPoint(f.pointOnFace)
            if ok and _to_world_vector(hole.frame, normal).dotProduct(axis) > 0.99:
                exit_face = True
        if not exit_face:
            continue
        key = (round(along, 5), c.radius)
        if best is None or key[0] > best[0][0] + 1e-5 or (abs(key[0] - best[0][0]) < 1e-5 and key[1] < best[0][1]):
            best = (key, e, c, centre)
    if best is None:
        return None
    _, e, c, centre = best
    into = axis.copy()
    into.scaleBy(-1)
    return Hole(e, centre, into, c.radius, hole.thread, hole.frame)


def _next_plate(design, far):
    """The hole that goes on in the part lying against this end of the hole, as a Hole seen from here, or None. Looked
    for in the active component, the one the new parts go in."""
    comp, active = design.activeComponent, design.activeOccurrence
    at, back = far.centre.copy(), active.transform2.copy() if active is not None else None
    if back is not None and back.invert():
        at.transformBy(back)
    faces = comp.findBRepUsingPoint(at, adsk.fusion.BRepEntityTypes.BRepFaceEntityType, 2.0 * far.radius, True)
    for i in range(faces.count):
        face = faces.item(i)
        if face.geometry.surfaceType != adsk.core.SurfaceTypes.PlaneSurfaceType:
            continue
        if _attr((face.nativeObject or face).body.parentComponent, 'kind'):     # an SR part on this hole already
            continue
        m = frame_to_world(design, face)
        ok, n = face.evaluator.getNormalAtPoint(face.pointOnFace)
        if not ok or _to_world_vector(m, n).dotProduct(far.into) < 0.999:
            continue
        for edge in face.edges:
            c = adsk.core.Circle3D.cast(edge.geometry)
            if c is not None and _to_world_point(m, c.center).distanceTo(far.centre) < 1e-3:
                into = far.into.copy()
                into.scaleBy(-1)
                return Hole(edge, _to_world_point(m, c.center), into, c.radius, far.thread, m)
    return None


def outer_side(design, hole):
    """far_side() of everything the hole goes through: past each part that lies against the last one with a hole on the
    same axis. None when the last one is blind. Read like a picked hole, so a nut goes down in its counterbore."""
    far = far_side(hole)
    for _ in range(50):
        plate = _next_plate(design, far) if far is not None else None
        if plate is None:
            break
        far = far_side(plate)
    seen = read_hole(far.edge, False, design) if far is not None else None
    if seen is not None and seen.into.dotProduct(far.into) > 0.999 and seen.centre.distanceTo(far.centre) < 1e-3:
        far.shape, far.rims = seen.shape, seen.rims
    return far


def _finish_from_pn(pn):
    for key, code in sorted(fc._FIN_CODE.items(), key=lambda kv: -len(kv[1])):
        if (pn or '').endswith(' ' + code):
            return key
    return None


def _hardware(comp):
    """What an SR part is, from what was written on its component: {'code', 'size', 'finish', 'length', 'kind'}."""
    fin = _attr(comp, 'finish_key') or _finish_from_pn(_attr(comp, 'part_number'))
    try:
        length = float(_attr(comp, 'length')) if _attr(comp, 'length') else None
    except ValueError:
        length = None
    return {'code': _attr(comp, 'family'), 'size': _attr(comp, 'size'), 'finish': fin, 'length': length,
            'kind': _attr(comp, 'kind')}


def _as_item(cat, h):
    """_hardware() as a fastener_core stack item, or None for a type this version does not know."""
    try:
        return fc.item(cat, h['code'], h['size'], h['finish'], h['length'])
    except (KeyError, TypeError):
        return None


def picked_part(cat, pick):
    """The SR screw, nut or washer the picked edge or face belongs to, as a stack item, or None."""
    try:
        entity = _picked(pick)[0]
        h = _hardware((entity.nativeObject or entity).body.parentComponent)
    except Exception:
        return None
    return _as_item(cat, h) if h['kind'] in ('screw', 'nut', 'washer') else None


def hardware_at(design, hole, reach=15.0):
    """SR screws, nuts and washers already on this hole's axis (either side, within `reach` cm):
    [{'code', 'size', 'finish', 'length', 'kind', 'along'}]."""
    out = []
    axis = hole.into
    for occ in design.rootComponent.allOccurrences:
        comp = occ.component
        k = _attr(comp, 'kind')
        if k not in ('screw', 'nut', 'washer') or _is_preview(occ):
            continue
        origin, _, _, z = occ.transform2.getAsCoordinateSystem()
        if abs(z.dotProduct(axis)) < 0.999:
            continue
        v = hole.centre.vectorTo(origin)
        along = v.dotProduct(axis)
        if abs(along) > reach or max(v.dotProduct(v) - along * along, 0.0) > 1e-6:
            continue
        out.append(dict(_hardware(comp), along=along))
    return out


def existing_items(cat, design, hole):
    """hardware_at() as fastener_core stack items (unknown types are skipped)."""
    items = []
    for h in hardware_at(design, hole):
        it = _as_item(cat, h)
        if it is not None:
            it['existing'] = True
            items.append(it)
    return items


def _local(design, wm):
    local = wm.copy()
    active_occ = design.activeOccurrence
    if active_occ is not None:
        inv = active_occ.transform2.copy()
        inv.invert()
        local.transformBy(inv)
    return local


def _place_one(app, design, cat, it, hole, off, thread, notes, join_hole=None, join_off=None):
    parent = design.activeComponent
    wm = world_matrix(hole, off)
    local = _local(design, wm)
    occ, notes = make_component(app, design, parent, cat, it['fam'], it['row'], it.get('length'), it['finish'],
                                local, thread and it['kind'] == 'screw', notes)
    join(design, parent, occ, join_hole or hole, wm, local, notes, off if join_off is None else join_off)
    _PLACED.append((occ, _matrix_key(wm)))
    return occ


# (occurrence, target) for each part the current place_stack() call placed; checked once the call is done.
_PLACED = []


def _matrix_key(m):
    """Seat origin and part +z of a placement matrix, as text (cm)."""
    o, _, _, z = m.getAsCoordinateSystem()
    return ' '.join('%.6f' % v for v in (o.x, o.y, o.z, z.x, z.y, z.z))


def off_target(target, now, tol=1e-3):
    """True when a part placed at `target` (seat origin + z, from _matrix_key) no longer sits there (`now`)."""
    try:
        a = [float(v) for v in target.split()]
        b = [float(v) for v in now.split()]
    except (AttributeError, ValueError):
        return False
    if len(a) != 6 or len(b) != 6:
        return False
    dist = sum((a[i] - b[i]) ** 2 for i in range(3)) ** 0.5
    dot = sum(a[i] * b[i] for i in range(3, 6))
    return dist > tol or dot < 0.999


def check_targets(placed, notes, design=None):
    """Note every placed part that a later step moved off its hole, so two parts never share a hole unnoticed.
    placed: [(occurrence, world target from _matrix_key)]; `design` reads each part's solved world pose."""
    for occ, target in placed:
        try:
            pose = world_pose(design, occ) if design is not None else occ.transform2
            if off_target(target, _matrix_key(pose)):
                notes.append('%s moved off its hole after placing; check it' % occ.name)
        except Exception:
            continue


def _hole_along(hole, distance_cm):
    """Same hole, with the seat moved `distance_cm` along `into` and the part's head pointing that way."""
    centre = hole.centre.copy()
    step = hole.into.copy()
    step.scaleBy(distance_cm)
    centre.translateBy(step)
    into = hole.into.copy()
    into.scaleBy(-1)
    return Hole(hole.edge, centre, into, hole.radius, hole.thread, hole.frame, None, hole.rims, hole.face)


def _place_press(app, design, cat, main, rows, hole, thread, notes, occs):
    """The PEM sits on the install face. Allowed mates then sit on the end the rule names."""
    base = seat_of(main, hole)[0]
    occs.append(_place_one(app, design, cat, main, hole, base, thread, notes))
    issues = fc.press_stack_issues(cat, main, rows)
    for _, msg in issues:
        notes.append(msg)
    far_hole = None
    far_base = 0.0
    for place in fc.press_mate_places(main, rows):
        mate = rows[place['index']]
        end = place['end']
        if end == 'out':
            occs.append(_place_one(app, design, cat, mate, hole, base + place['offset_cm'], thread, notes))
        elif end == 'tip':
            dist = place['distance_cm'] - base
            occs.append(_place_one(app, design, cat, mate, _hole_along(hole, dist), 0.0, thread, notes,
                                   join_hole=hole, join_off=-dist))
        else:
            if far_hole is None:
                far_hole = outer_side(design, hole)
                far_base = stack_offset(design, far_hole) if far_hole is not None else 0.0
            if far_hole is None:
                notes.append('nut or washer skipped: no far side found (blind hole?)')
                continue
            occs.append(_place_one(app, design, cat, mate, far_hole, far_base + place['offset_cm'], thread, notes))


def seat_of(it, hole):
    """(how far out of the hole's mouth the part's seat is, cm; what does not suit the hole, or None)."""
    return hs.seat(it, hole.shape)


def _thickness(it):
    return fc.part_geometry(it['fam'], it['row'], it.get('length'))['thickness']


def holes_at(cat, picks, flip=False, design=None, kind='screw'):
    """([Hole for every hole and side picked, once each], [what to say about the other picks]). A screw already in place
    is no hole: its head's width says nothing about the part that is wanted. kind: the part to place."""
    holes, seen, missed, notes = [], set(), 0, []
    for pick in picks:
        part = picked_part(cat, pick)
        if part is not None and part['kind'] == 'screw':
            notes.append(fc.on_screw_note(part, kind))
            continue
        hole = read_hole(pick, flip, design)
        if hole is None:
            missed += 1
            continue
        key = tuple(round(v, 4) + 0.0 for p in (hole.centre, hole.into) for v in (p.x, p.y, p.z))
        if key not in seen:
            seen.add(key)
            holes.append(hole)
    if missed:
        notes.append('skipped %d pick(s) that are not on a hole' % missed)
    return holes, notes


def place_stack(app, design, cat, main, rows, edges, flip=False, thread=True):
    """Place `main` (a screw, nut or washer item, or None) and the stack `rows` on every picked hole.
    edges: the picks, each an edge or a face, or (edge or face, clicked point); two picks on the same side of one
    hole count once.
    rows: items with 'side' 'near' (picked side, under the screw head) or 'far' (other end of the hole), each
    side listed from the part outward. Returns (occurrences, notes)."""
    occs, notes = [], []
    del _PLACED[:]
    holes, skipped = holes_at(cat, edges, flip, design, main['kind'] if main else rows[0]['kind'] if rows else 'screw')
    notes += skipped
    for hole in holes:
        if main is not None and main['kind'] == 'press-in':
            _place_press(app, design, cat, main, rows, hole, thread, notes, occs)
            continue
        near = [r for r in rows if r.get('side', 'near') == 'near']
        far = [r for r in rows if r.get('side') == 'far']
        top = stack_top(design, hole)
        if main is not None and main['kind'] == 'screw' and main['fam'].get('head') not in _STACKS and near:
            notes.append('near-side nuts/washers skipped: a %s screw does not sit on a washer' % main['fam']['head'])
            near = []
        for it in near + ([main] if main is not None else []):
            off, note = seat_of(it, hole)
            if note:
                notes.append(note)
            if top is not None and (it['kind'] != 'screw' or it['fam'].get('head') in _STACKS):
                off = max(off, top)
            occs.append(_place_one(app, design, cat, it, hole, off, thread, notes))
            if it is not main:
                top = off + _thickness(it)
        if far:
            other = outer_side(design, hole)
            if other is None:
                notes.append('far-side nuts/washers skipped: no far side found (blind hole?)')
            else:
                top2 = stack_top(design, other)
                for it in far:
                    off2, note = seat_of(it, other)
                    if note:
                        notes.append(note)
                    if top2 is not None:
                        off2 = max(off2, top2)
                    occs.append(_place_one(app, design, cat, it, other, off2, thread, notes))
                    top2 = off2 + _thickness(it)
    check_targets(_PLACED, notes, design)
    del _PLACED[:]
    return occs, notes


def place(app, design, cat, fam, row, length, finish_key, edges, flip=False, thread=True, stack=True):
    """One screw, nut or washer per picked edge, stacked on SR nuts/washers already at that edge (used by the
    smoke test). Returns (occurrences, notes)."""
    main = {'fam': fam, 'row': row, 'length': length, 'finish': finish_key, 'kind': fc.kind(fam)}
    return place_stack(app, design, cat, main, [], edges, flip, thread)
