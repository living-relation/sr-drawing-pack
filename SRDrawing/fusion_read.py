"""Read the open Fusion design's component list, in one short step (Fusion's hang detector fires when one call
runs too long).

  step 'list'  - every part, the visible bodies with their placement, the tapped holes and the title fields (fast).

The views are not read here: they are drawn from the STEP the flow exports (ADR-072, J4). Only the directions of the
design's Named Views (the engineer's custom views, ADR-120) are read: where each camera looks from and which way is
up, never a picture or Fusion's own drawing views. Nothing in the design is changed. The result goes to occurrences.json in out_dir, so the drawing work can run outside Fusion.

Never sleeps or polls. Fusion units are centimetres; the file keeps them.
"""
import json
import os
import sys
import time

from srdp_lifecycle.part_ids import ids_in


def _design():
    import adsk.core
    import adsk.fusion
    app = adsk.core.Application.get()
    doc = app.activeDocument
    if doc is None:
        raise RuntimeError('no open document')
    design = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
    if design is None:
        raise RuntimeError('the active document has no design')
    return doc, design


def design_length_units(design):
    """The design's length unit as the engineer set it (Document Settings > Units), e.g. 'mm' or 'in', or None
    when Fusion does not say (ADR-135). Fusion's internal unit (cm) is not it."""
    try:
        import adsk.fusion
        du = adsk.fusion.DistanceUnits
        names = {du.MillimeterDistanceUnits: 'mm', du.CentimeterDistanceUnits: 'cm', du.MeterDistanceUnits: 'm',
                 du.InchDistanceUnits: 'in', du.FootDistanceUnits: 'ft'}
        got = names.get(adsk.fusion.FusionUnitsManager.cast(design.unitsManager).distanceDisplayUnits)
        if got:
            return got
    except Exception:  # noqa: BLE001 - an older Fusion or a fake: try the plain units manager
        pass
    try:
        return design.unitsManager.defaultLengthUnits or None
    except Exception:  # noqa: BLE001
        return None


def _design_id(doc):
    """Fusion's id of the saved design file, the same in every version and after a rename; '' while it is unsaved."""
    try:
        return doc.dataFile.id if doc.isSaved else ''
    except Exception:  # noqa: BLE001 - no id: the drawing is found by its part number only
        return ''


def _visible_bodies(component):
    out = []
    for i in range(component.bRepBodies.count):
        body = component.bRepBodies.item(i)
        if body.isLightBulbOn and body.isVisible:
            out.append(i)
    return out


def pieces(component):
    """How many of a screw, nut or O-ring one component holds. A STEP import brings "2x screw" in as one component with two
    equal bodies (FH-200, 2026-12-22): that is two in the BOM. Any other part of several bodies is one part (ADR-172)."""
    from sheet2d.meshparts import is_hardware
    bodies = _items(component.bRepBodies)
    if len(bodies) < 2 or not is_hardware(component.name):
        return 1
    try:
        first = bodies[0]
        same = all(abs(b.volume - first.volume) <= 1e-3 * first.volume and abs(b.area - first.area) <= 1e-3 * first.area
                   for b in bodies)
    except Exception:  # noqa: BLE001 - a body without a volume: counted as one part, as before
        return 1
    return len(bodies) if same else 1


def design_fields(attrs, hub_project=''):
    """Company and project from names the design actually stores.

    `attrs` maps attribute names to values. `hub_project` is the cloud project
    name when the file is saved in one. Anything missing stays blank. The
    document file name is not a company or a project.
    """
    attrs = {str(key).strip().lower(): (value or '') for key, value in (attrs or {}).items()}

    def pick(*names):
        for name in names:
            value = str(attrs.get(name.lower()) or '').strip()
            if value:
                return value
        return ''

    return {
        'company': pick('company', 'company name', 'organization'),
        'project': pick('project', 'project name') or str(hub_project or '').strip(),
    }


def _attributes(entity):
    """Name -> value for one Fusion entity. Empty when the entity has none."""
    found = {}
    try:
        attrs = entity.attributes
        count = attrs.count
    except Exception:
        return found
    for i in range(count):
        try:
            item = attrs.item(i)
            name = (item.name or '').strip().lower()
            value = str(item.value or '').strip()
        except Exception:
            continue
        if name and value:
            found[name] = value
    return found


def _hub_project():
    """The cloud project name, or '' when this design is not in one."""
    try:
        import adsk.core
        project = adsk.core.Application.get().data.activeProject
        if project is not None:
            return str(project.name or '').strip()
    except Exception:
        return ''
    return ''


def _xyz(point):
    return [float(point.x), float(point.y), float(point.z)]


def named_view_cameras(design):
    """The design's own Named Views (Fusion's browser > Named Views) as [{'name', 'eye', 'target', 'up'}], model
    coordinates (cm; only the directions are used, ADR-120). Fusion's built-in HOME, FRONT, TOP and RIGHT views are
    left out: the collection lists them too (spike A, docs/RESEARCH.md), and the panel has its own standard views.
    A view that cannot be read is skipped; no Named Views gives []."""
    out = []
    try:
        views = design.namedViews
        count = views.count
    except Exception:  # noqa: BLE001 - an older Fusion or a product with no named views
        return out
    builtin = set()
    for attr in ('homeNamedView', 'frontNamedView', 'topNamedView', 'rightNamedView'):
        try:
            builtin.add(str(getattr(views, attr).name))
        except Exception:  # noqa: BLE001 - not offered: fall back to the names alone
            builtin.add(attr[:-len('NamedView')].upper())
    for i in range(count):
        try:
            view = views.item(i)
            if str(view.name) in builtin:
                continue
            cam = view.camera
            out.append({'name': str(view.name or ''), 'eye': _xyz(cam.eye), 'target': _xyz(cam.target),
                        'up': [float(cam.upVector.x), float(cam.upVector.y), float(cam.upVector.z)]})
        except Exception:  # noqa: BLE001 - skip one bad view, keep the rest
            continue
    return out


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _edge_2d(edge, to2d):
    """One flat pattern edge as {'kind': 'line' | 'circle' | 'arc' | 'curve', ...}, model mm in the sheet's plane.
    A circle or arc is worked out from points on the edge, so no angle convention of the API is relied on."""
    import math
    ev = edge.evaluator
    _ok, t0, t1 = ev.getParameterExtents()

    def at(q):
        # exact at both ends: t0 + (t1 - t0) can land a rounding step past t1, which Fusion refuses
        _ok2, p = ev.getPointAtParameter(t0 * (1.0 - q) + t1 * q)
        return to2d(p)
    kind = str(edge.geometry.objectType).split('::')[-1]
    a, b = at(0.0), at(1.0)
    if kind == 'Line3D':
        return {'kind': 'line', 'a': a, 'b': b}
    if kind in ('Circle3D', 'Arc3D'):
        c, r = to2d(edge.geometry.center), float(edge.geometry.radius) * 10.0
        if kind == 'Circle3D' or math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-4:
            return {'kind': 'circle', 'c': c, 'r': round(r, 5)}
        m = at(0.5)
        a0, am, a1 = (math.atan2(p[1] - c[1], p[0] - c[0]) for p in (a, m, b))
        turn = 2 * math.pi
        if (am - a0) % turn <= (a1 - a0) % turn:
            a1 = a0 + (a1 - a0) % turn          # counterclockwise through the middle point
        else:
            a1 = a0 - (a0 - a1) % turn
        return {'kind': 'arc', 'c': c, 'r': round(r, 5), 'a0': round(a0, 8), 'a1': round(a1, 8)}
    return {'kind': 'curve', 'pts': [at(i / 32.0) for i in range(33)]}


def _bend_radii(body, t):
    """The distinct inside bend radii of a folded sheet metal body, mm, most used first: each pair of cylinders on one
    axis whose radii differ by the thickness is a bend."""
    cyl = []
    for i in range(body.faces.count):
        g = body.faces.item(i).geometry
        if str(g.objectType).endswith('::Cylinder'):
            cyl.append((float(g.radius), _xyz(g.axis), _xyz(g.origin)))
    found = {}
    for r, axis, o in cyl:
        for r2, axis2, o2 in cyl:
            if abs(r2 - r - t) > 1e-4 or abs(abs(_dot(axis, axis2)) - 1.0) > 1e-6:
                continue
            d = [o2[k] - o[k] for k in range(3)]
            off = _cross(d, axis)
            if _dot(off, off) < 1e-8:
                key = round(r * 10.0, 3)
                found[key] = found.get(key, 0) + 1
                break
    return sorted(found, key=lambda k: (-found[k], k))


def _loop_box(edges):
    from sheet2d.sheetmetal import loop_points
    pts = loop_points(edges)
    return [f(p[k] for p in pts) for f in (min, max) for k in (0, 1)]


def _loop_size(edges):
    from sheet2d.sheetmetal import loop_points
    pts = loop_points(edges)
    return abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1]))) / 2.0


def _chained(edges):
    """Edges of a flat section sorted into closed loops by the ends they share."""
    import math

    def ends(e):
        if e['kind'] == 'line':
            return e['a'], e['b']
        if e['kind'] == 'curve':
            return e['pts'][0], e['pts'][-1]
        return tuple([e['c'][0] + e['r'] * math.cos(a), e['c'][1] + e['r'] * math.sin(a)] for a in (e['a0'], e['a1']))
    loops = [[e] for e in edges if e['kind'] == 'circle']
    left = [(e,) + tuple(ends(e)) for e in edges if e['kind'] != 'circle']
    while left:
        e, start, end = left.pop(0)
        loop = [e]
        while math.dist(start, end) > 0.005:
            k = next((i for i, (_e, a, b) in enumerate(left) if min(math.dist(end, a), math.dist(end, b)) < 0.005), None)
            if k is None:
                raise ValueError('the section of the flat pattern does not close')
            e, a, b = left.pop(k)
            loop.append(e)
            end = b if math.dist(end, a) <= math.dist(end, b) else a
        loops.append(loop)
    return loops


def _section_loops(body, o, n, down, to2d):
    """The outlines of the blank's metal `down` cm under its top face, each a list of edges, the outer one first."""
    import adsk.core
    import adsk.fusion
    at = adsk.core.Point3D.create(*[p - down * q for p, q in zip(o, n)])
    cut = adsk.fusion.TemporaryBRepManager.get().planeIntersection(body, adsk.core.Plane.create(at, adsk.core.Vector3D.create(*n)))
    return sorted(_chained([_edge_2d(e, to2d) for e in (_items(cut.edges) if cut else [])]), key=_loop_size, reverse=True)


def _full_metal(sections):
    """The loops of a blank whose faces are not alike (a chamfer, a countersink, a pocket): the shape to cut is the one with
    the most metal (ADR-278). sections: _section_loops at every depth between two edges. The outline is the largest; a
    cutout counts only where it goes right through, at its smallest. Raises where no one depth shows the whole outline."""
    outer = max((s[0] for s in sections), key=_loop_size)
    box = _loop_box(outer)
    for s in sections:
        b = _loop_box(s[0])
        if min(b[0] - box[0], b[1] - box[1], box[2] - b[2], box[3] - b[3]) < -0.01:
            raise ValueError('the edges of the flat pattern are cut back on both faces, so the size of its blank cannot be read')

    def over(a, b):
        p, q = _loop_box(a), _loop_box(b)
        return all(min(p[k + 2], q[k + 2]) - max(p[k], q[k]) > 0.0 for k in (0, 1))
    first = min(sections, key=lambda s: len(s))
    cutouts = []
    for lp in first[1:]:
        same = [[c for c in s[1:] if over(lp, c)] for s in sections]
        if all(same):
            cutouts.append(min((c for cs in same for c in cs), key=_loop_size))
    return [{'outer': i == 0, 'edges': edges} for i, edges in enumerate([outer] + cutouts)]


def _depths(body, o, n, t):
    """cm under the top face: the middle between every two levels where the blank's edges run."""
    levels = {0.0, t}
    for edge in _items(body.edges):
        ev = edge.evaluator
        _ok, t0, t1 = ev.getParameterExtents()
        for at in (t0, t1):
            _ok2, p = ev.getPointAtParameter(at)
            down = round(-_dot([a - b for a, b in zip(_xyz(p), o)], n), 5)
            if 1e-4 < down < t - 1e-4:
                levels.add(down)
    levels = sorted(levels)
    return [(a + b) / 2.0 for a, b in zip(levels, levels[1:]) if b - a > 1e-4]


def _flat_facts(flat, t):
    """{'loops', 'bends'} of a flat pattern in its own plane, model mm, seen from the top face. t: thickness, cm."""
    import math
    face = flat.topFace
    _ok, n = face.evaluator.getNormalAtPoint(face.pointOnFace)
    n = _xyz(n)
    plane = face.geometry
    u = _xyz(plane.uDirection)
    v = _cross(n, u)
    o = _xyz(plane.origin)

    def to2d(p):
        d = [x - y for x, y in zip(_xyz(p), o)]
        return [round(_dot(d, u) * 10.0, 5), round(_dot(d, v) * 10.0, 5)]
    loops = []
    for i in range(face.loops.count):
        loop = face.loops.item(i)
        loops.append({'outer': bool(loop.isOuter),
                      'edges': [_edge_2d(loop.edges.item(k), to2d) for k in range(loop.edges.count)]})
    solid = flat.flatBody
    if abs(float(face.area) * t - float(solid.volume)) > 1e-5 * float(solid.volume):     # some edge is not square to the sheet
        loops = _full_metal([s for s in (_section_loops(solid, o, n, d, to2d) for d in _depths(solid, o, n, t)) if s])
    bends = []
    body = flat.bendLinesBody       # Fusion draws each bend line on both faces of the blank: keep one
    for i in range(body.edges.count if body else 0):
        edge = body.edges.item(i)
        ok, up, angle = flat.getBendInfo(edge)
        if ok:
            line = _edge_2d(edge, to2d)
            p0, p1 = line.get('a') or line['pts'][0], line.get('b') or line['pts'][-1]
            if any(max(math.dist(p0, a), math.dist(p1, b)) < 0.01 for k in bends
                   for a, b in ((k['p0'], k['p1']), (k['p1'], k['p0']))):
                continue
            bends.append({'p0': p0, 'p1': p1, 'up': bool(up),
                          'angle': round(abs(math.degrees(float(angle))), 3)})
    return {'loops': loops, 'bends': bends}


def _flat_pattern(root):
    """The design's flat pattern or None. Once one is deleted, Fusion answers with an internal error instead of None until the
    design is opened again (seen in work Fusion, 2026-12-24; ADR-270)."""
    try:
        return root.flatPattern
    except RuntimeError:
        return None


def sheet_metal_facts(design):
    """What the drawing needs from a sheet metal part (ADR-158), or None when the open design is not one: a root
    component with no children and one visible body, that body sheet metal. Lengths in mm. 'flat' is None when the
    design has no flat pattern: the drawing says so, and this read never makes one (that would change the design)."""
    root = design.rootComponent
    if root.occurrences.count:
        return None
    shown = _visible_bodies(root)
    if len(shown) != 1:
        return None
    body = root.bRepBodies.item(shown[0])
    if not getattr(body, 'isSheetMetal', False):
        return None
    rule = root.activeSheetMetalRule
    t = float(rule.thickness.value)
    radii = _bend_radii(body, t)
    flat = _flat_pattern(root)
    return {'component': str(root.name or ''), 'material': str(body.material.name if body.material else ''),
            'rule': str(rule.name or ''), 'k': round(float(rule.kFactor), 5), 'thickness': round(t * 10.0, 5),
            'radii': radii, 'radius': radii[0] if radii else None,     # the rule's radius is not a bend's (ADR-313)
            'flat': _flat_facts(flat, t) if flat else None}


def _bore(face):
    """(end, end, radius) of a cylindrical face, cm in its component, or None for any other face."""
    g = face.geometry
    if not str(g.objectType).endswith('::Cylinder'):
        return None
    axis, origin = _xyz(g.axis), _xyz(g.origin)
    along = []
    for i in range(face.edges.count):
        ev = face.edges.item(i).evaluator
        _ok, t0, t1 = ev.getParameterExtents()
        for q in (0.0, 0.5, 1.0):
            _ok2, p = ev.getPointAtParameter(t0 * (1.0 - q) + t1 * q)
            along.append(_dot([a - b for a, b in zip(_xyz(p), origin)], axis))
    if not along:
        return None
    return tuple([origin[k] + t * axis[k] for k in range(3)] for t in (min(along), max(along))) + (float(g.radius),)


HIGH_END, LOW_END = 0, 1        # adsk.fusion.ThreadLocations: the far and the near end along the cylinder's own axis


def _started(bore, thread):
    """(end, end, whether the first one is where the thread starts). Fusion's Hole feature says which way it drills. A
    thread put on a plain bore has no hole: a part-length one says from which end of the cylinder it is measured. One that
    keeps a distance from that end, or a feature that does not say, leaves it open."""
    a, b, hole = bore[0], bore[1], thread.hole      # a: the low end, b: the high end of the face's axis
    if not hole:
        end = None if thread.isFullLength else getattr(thread, 'threadLocation', None)
        offset = getattr(thread, 'threadOffset', None)
        if end is None or int(end) not in (HIGH_END, LOW_END) or (offset and abs(float(offset.value)) > 1e-6):
            return a, b, False
        return (b, a, True) if int(end) == HIGH_END else (a, b, True)
    way = getattr(hole, 'direction', None)
    along = _dot([q - p for p, q in zip(a, b)], _xyz(way)) if way else 0.0
    return (b, a, True) if along < -1e-6 else (a, b, along > 1e-6)


def _moved(tap, m):
    """A tapped hole put through a 4 x 4 row-major matrix (cm)."""
    return dict(tap, **{k: [sum(m[4 * r + c] * tap[k][c] for c in range(3)) + m[4 * r + 3] for r in range(3)]
                        for k in ('a', 'b')})


def _items(collection):
    return [collection.item(i) for i in range(collection.count)] if collection else []


def _suppressed(feature):
    return bool(getattr(feature, 'isSuppressed', False))


def _component_taps(comp, part_id, inside=True):
    """({part id: [tapped hole]}, how many tapped holes could not be read) for the features of one component. A hole
    can cut a body of another component, so each goes to the component its face is on. inside=False: the threads on the
    outside of a shaft instead (ADR-319)."""
    taps, missed = {}, 0
    fs = comp.features

    def add(cid, tap):
        have = taps.setdefault(cid, [])
        middle = [p + q for p, q in zip(tap['a'], tap['b'])]        # either end may come first
        if not any(_span([p + q for p, q in zip(t['a'], t['b'])], middle) < 1e-4 for t in have):
            have.append(tap)
    for thread in _items(fs.threadFeatures):
        info = thread.threadInfo
        if _suppressed(thread) or bool(info.isInternal) != inside:
            continue
        hole = thread.hole
        faces = _items(hole.sideFaces if hole else thread.faces)    # inputCylindricalFaces needs the timeline rolled back
        bores = [(face, bore) for face, bore in ((f, _bore(f)) for f in faces) if bore]
        least = min([bore[2] for _f, bore in bores] or [0.0])
        for face, bore in bores:
            if hole and bore[2] > least + 1e-5:
                continue        # a counterbored hole: the thread is in its smallest bore
            start, end, known = _started(bore, thread)
            add(part_id(face.body.parentComponent), {
                'a': start, 'b': end, 'starts': known, 'r': bore[2], 'major': float(info.majorDiameter),
                'designation': str(info.threadDesignation), 'class': str(info.threadClass or ''),
                'length': None if thread.isFullLength else float(thread.threadLength.value),
                'left': not getattr(info, 'isRightHanded', True)})
        missed += not bores and not thread.isModeled      # a cut thread is in the STEP itself
    return taps, missed + _repeated(fs, taps, add, part_id)


def _repeated(fs, taps, add, part_id):
    """A pattern or a mirror repeats a tapped hole, but Fusion keeps the thread on the first one only, and says what was
    repeated only with the timeline rolled back, which a read must not do. So a repeated bore takes the thread of the
    tapped bore of its own size: Fusion gives a tapped bore the thread's minor diameter (M6x1: 5.035 mm), which no drilled
    hole has. Returns how many fit two different threads: those are not guessed."""
    unsure = 0
    known = {cid: list(rows) for cid, rows in taps.items()}
    for group in (fs.rectangularPatternFeatures, fs.circularPatternFeatures, fs.pathPatternFeatures, fs.mirrorFeatures):
        for feature in _items(group):
            for face in _items(feature.faces) if known and not _suppressed(feature) else []:
                cid = part_id(face.body.parentComponent)
                bore = _bore(face) if cid in known else None
                same = [t for t in known[cid] if abs(t['r'] - bore[2]) < 1e-5] if bore else []
                deep = [t for t in same if abs(_span(t['a'], t['b']) - _span(bore[0], bore[1])) < 1e-4]
                kinds = []
                for t in deep or same:
                    kind = {k: v for k, v in t.items() if k not in ('a', 'b', 'starts')}
                    if not any(all(kind[k] == other[k] for k in ('designation', 'class', 'length', 'left')) for other in kinds):
                        kinds.append(kind)
                if len(kinds) == 1:
                    add(cid, dict(kinds[0], a=bore[0], b=bore[1]))
                unsure += len(kinds) > 1
    return unsure


def _span(p, q):
    d = [a - b for a, b in zip(p, q)]
    return _dot(d, d) ** 0.5


def _placed_taps(root, occs, comps, part_id, inside=True):
    """(the record of every thread of the design in model mm, how many could not be read)."""
    taps, missed = {}, 0
    for comp in comps.values():
        got, lost = _component_taps(comp, part_id, inside)
        missed += lost
        for cid, rows in got.items():
            taps.setdefault(cid, []).extend(rows)
    placed = list(taps.get(root.id, []))
    for occ in occs:
        rows = taps.get(part_id(occ.component))
        if rows:
            matrix = occ.transform2.asArray()
            placed += [_moved(t, matrix) for t in rows]
    return [{'a': [round(v * 10.0, 5) for v in t['a']], 'b': [round(v * 10.0, 5) for v in t['b']],
             'dia': round(t['r'] * 20.0, 5), 'major': round(t['major'] * 10.0, 5), 'designation': t['designation'],
             'class': t['class'], 'length': None if t['length'] is None else round(t['length'] * 10.0, 5),
             **({'starts': 'a'} if t.get('starts') else {}), **({'left': True} if t['left'] else {})} for t in placed], missed


def tapped_holes(design):
    """({'holes': every tapped hole of the design in model mm, 'missed': tapped holes that could not be read}): what the
    STEP cannot say about a cosmetic thread (ADR-172; the record is in sheet2d.tapped). A part also gets 'studs', the threads
    on its outside, and 'studs_missed' (ADR-319); an assembly's are its screws."""
    root = design.rootComponent
    part_id = ids_in(root)
    occs = _items(root.allOccurrences)
    comps = {root.id: root}
    for occ in occs:
        comps.setdefault(part_id(occ.component), occ.component)
    holes, missed = _placed_taps(root, occs, comps, part_id)
    out = {'holes': holes, 'missed': missed}
    if sum(1 for c in comps.values() if c.bRepBodies.count) <= 1:
        out['studs'], out['studs_missed'] = _placed_taps(root, occs, comps, part_id, inside=False)
    return out


def _kind(thing):
    return str(getattr(thing, 'objectType', '')).rsplit('::', 1)[-1]


def _made_from(feature):
    """What a feature was made from: 'text', 'shape', or None when Fusion does not say (it can need the timeline rolled back, which a
    read must not do) or it is some of each."""
    try:
        got = feature.profile
        got = _items(got) if _kind(got) == 'ObjectCollection' else [got] if got else []
    except Exception:  # noqa: BLE001 - told from the text's own outline then
        return None
    kinds = {_kind(g) == 'SketchText' for g in got}
    return None if len(kinds) != 1 else 'text' if kinds.pop() else 'shape'


def _outlines(comp):
    """[(sketch, [x0, y0, x1, y1])]: where each text of a component stands in its sketch, cm, from the curves of its letters."""
    out = []
    for sketch in _items(comp.sketches):
        for text in _items(sketch.sketchTexts):
            pts = []
            for curve in text.asCurves():
                ev = curve.evaluator
                _ok, t0, t1 = ev.getParameterExtents()
                pts += [_xyz(ev.getPointAtParameter(t0 + (t1 - t0) * q / 8.0)[1]) for q in range(9)]
            if pts:
                out.append((sketch, [f(p[k] for p in pts) for f in (min, max) for k in (0, 1)]))
    return out


def _corners(face):
    lo, hi = face.boundingBox.minPoint, face.boundingBox.maxPoint
    return [[x, y, z] for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]


def _on_text(corners, texts):
    """True when a face stands within the outline of a text, seen square to its sketch."""
    import adsk.core
    for sketch, (x0, y0, x1, y1) in texts:
        flat = [sketch.modelToSketchSpace(adsk.core.Point3D.create(*c)) for c in corners]
        if all(x0 - TEXT_TOL <= p.x <= x1 + TEXT_TOL and y0 - TEXT_TOL <= p.y <= y1 + TEXT_TOL for p in flat):
            return True
    return False


TEXT_TOL = 0.005        # cm


def letter_boxes(design):
    """[[x0, y0, z0, x1, y1, z1]] in model mm: the box of each face that a sketch text made, by an extrude or an emboss (ADR-341). They
    get no sizes on the drawing. A feature that Fusion does not name the text of counts by its place on the text."""
    out, comps = [], _comps_with_places(design.rootComponent)
    if sum(1 for c, _moves in comps if c.bRepBodies.count) > 1:
        return []           # an assembly has no sizes of its parts' edges
    for comp, moves in comps:
        if not any(sk.sketchTexts.count for sk in _items(comp.sketches)):
            continue
        texts, fs = None, comp.features
        for feature in _items(fs.extrudeFeatures) + _items(getattr(fs, 'embossFeatures', None)):
            if _suppressed(feature):
                continue
            made = _made_from(feature) if _kind(feature) == 'ExtrudeFeature' else None
            if made == 'shape':
                continue
            if made is None and texts is None:
                texts = _outlines(comp)
            for face in _items(feature.faces):
                corners = _corners(face)
                if made == 'text' or _on_text(corners, texts):
                    for m in moves:
                        pts = corners if m is None else [[sum(m[4 * r + c] * p[c] for c in range(3)) + m[4 * r + 3] for r in range(3)] for p in corners]
                        out.append([round(f(p[k] for p in pts) * 10.0, 5) for f in (min, max) for k in range(3)])
    return out


def _comps_with_places(root):
    """[(component, [placement matrix, None for the design itself])], each component once."""
    part_id = ids_in(root)
    out = {root.id: (root, [None])}
    for occ in _items(root.allOccurrences):
        out.setdefault(part_id(occ.component), (occ.component, []))[1].append(occ.transform2.asArray())
    return list(out.values())


def _chain(occ):
    """The placement and every one it sits in, outermost first: one for each step of its path."""
    out = []
    while occ is not None:
        out.insert(0, occ)
        occ = getattr(occ, 'assemblyContext', None)
    return out


def _tell_apart(parts, chains):
    """Different parts can carry one description (every screw of a kind does), and one part can sit in the design and in a
    sub-assembly that is one row of the parts list (ADR-317), while the model file of the views knows a part by its
    description alone. Each placement of such a part gets 'boxes': where it and each assembly round it sit, model mm."""
    def in_file(chain):
        return next((i for i, occ in enumerate(chain[:-1]) if getattr(occ, 'isReferencedComponent', False)), None)
    ids = {}
    for part, chain in zip(parts, chains):
        at = in_file(chain)
        ids.setdefault(part['name'], set()).add((part['ids'][-1], None if at is None else part['ids'][at]))
    boxes = {}
    for part, chain in zip(parts, chains):
        if len(ids[part['name']]) > 1:
            for occ in chain:
                if occ.fullPathName not in boxes:
                    boxes[occ.fullPathName] = _box_mm(occ)
            part['boxes'] = [boxes[occ.fullPathName] for occ in chain]


def _box_mm(occ):
    try:
        box = occ.preciseBoundingBox
        return [round(10.0 * getattr(p, k), 4) for p in (box.minPoint, box.maxPoint) for k in 'xyz']
    except Exception:  # noqa: BLE001 - a hidden part has none, and no view shows it
        return None


def typed_sizes(design):
    """The sizes typed in a part's model with their decimals (ADR-295), read by SR Export's own code. An assembly has none."""
    root = design.rootComponent
    part_id = ids_in(root)
    comps = {part_id(c): c for c in [root] + [occ.component for occ in _items(root.allOccurrences)]}
    if sum(1 for c in comps.values() if c.bRepBodies.count) > 1:
        return []
    from lifecycle_fusion import bundled_srexport
    folder = bundled_srexport(os.path.dirname(os.path.abspath(__file__)))
    if not folder:
        raise RuntimeError('SR Export is missing from this SR Tools package')
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import sidecar_ops
    return sidecar_ops.typed_sizes(design, list(comps.values()), untyped=True)


def list_step(out_dir):
    """Write occurrences.json: unique bodies, every visible placement, every part (hidden ones too) and tapped hole."""
    t0 = time.perf_counter()
    doc, design = _design()
    fields = design_fields(_attributes(design.rootComponent), _hub_project())
    root = design.rootComponent
    part_id = ids_in(root)
    uniques = {}
    placements = []

    def add(component, occ_key, matrix):
        cid = part_id(component)
        for index in _visible_bodies(component):
            key = '%s#%d' % (cid, index)
            if key not in uniques:
                uniques[key] = {'key': key, 'comp': cid, 'body': index, 'name': component.name}
            placements.append({'key': key, 'occ': occ_key, 'xf': matrix})

    identity = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
    add(root, '', identity)
    parts, chains = [], []
    for occ in _items(root.allOccurrences):
        shown = bool(occ.isLightBulbOn and occ.isVisible)
        if occ.component.bRepBodies.count:
            chains.append(_chain(occ))
            parts.append({'occ': occ.fullPathName, 'name': occ.component.name, 'shown': shown,
                          'pieces': pieces(occ.component), 'ids': [part_id(o.component) for o in chains[-1]]})
        if not shown:
            continue
        add(occ.component, occ.fullPathName, list(occ.transform2.asArray()))
    _tell_apart(parts, chains)
    data = {
        'document': doc.name,
        'file': doc.name,      # the Fusion file: SOURCE on the sheet
        'design_id': _design_id(doc),
        'company': fields['company'],
        'project': fields['project'],
        'units': 'cm',
        'length_units': design_length_units(design),
        'bodies': list(uniques.values()),
        'placements': placements,
        'parts': parts,             # hiding a part never takes it out of the BOM (SPEC, ADR-172)
        'named_views': named_view_cameras(design),
    }
    try:
        data['sheet_metal'] = sheet_metal_facts(design)
    except Exception as error:  # noqa: BLE001 - the drawing is still made; its checks say what is missing
        data['sheet_metal_error'] = '%s: %s' % (type(error).__name__, error)
    try:
        data['tapped'] = tapped_holes(design)
    except Exception as error:  # noqa: BLE001 - the holes then print as drilled, and the checks say so
        data['tapped_error'] = '%s: %s' % (type(error).__name__, error)
    try:
        data['letters'] = letter_boxes(design)
    except Exception as error:  # noqa: BLE001 - letters then get sizes like any other edge
        data['letters_error'] = '%s: %s' % (type(error).__name__, error)
    try:
        data['typed_sizes'] = typed_sizes(design)
    except Exception as error:  # noqa: BLE001 - sizes then print the model's own decimals, and the checks say so
        data['typed_error'] = '%s: %s' % (type(error).__name__, error)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'occurrences.json'), 'w', encoding='utf-8') as handle:
        json.dump(data, handle)
    return {'bodies': len(uniques), 'placements': len(placements), 'seconds': time.perf_counter() - t0}
