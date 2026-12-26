"""Fusion side of the BOM + model-data sidecar (see sidecar_core.py and docs/sidecar-schema.md).

Everything here only reads the design, except the optional per-component thumbnails, which briefly
isolate one occurrence at a time and then put isolation and the camera back. That option is off by
default because it touches view state; it also fails cleanly (a warning, no thumbnails) in a
read-only script context.
"""
import math
import os
import sys

import adsk.core
import adsk.fusion

try:
    from . import sidecar_core as core
    from .part_ids import ids_in
except ImportError:  # loaded as a plain module (tests, scripts)
    import sidecar_core as core
    from part_ids import ids_in

VERSION = '1.1.0'


def _val(p):
    """ModelParameter / ValueInput / plain number -> float (internal units) or None."""
    if p is None:
        return None
    v = getattr(p, 'value', p)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


# ---- source document --------------------------------------------------------------------------------

def source_info(design):
    doc = _safe(lambda: design.parentDocument)
    df = _safe(lambda: doc.dataFile) if doc else None
    proj = _safe(lambda: df.parentProject) if df else None
    return {
        'document_name': _safe(lambda: doc.name, ''),
        'design_name': _safe(lambda: design.rootComponent.name, ''),
        'version': _safe(lambda: df.versionNumber) if df else None,
        'latest_version': _safe(lambda: df.latestVersionNumber) if df else None,
        'data_file_name': _safe(lambda: df.name) if df else None,
        'data_file_id': _safe(lambda: df.id) if df else None,
        'folder': _safe(lambda: df.parentFolder.name) if df else None,
        'project': _safe(lambda: proj.name) if proj else None,
        'hub': _safe(lambda: proj.parentHub.name) if proj else None,
        'saved': bool(_safe(lambda: doc.isSaved, False)) if doc else False,
        'unsaved_changes': bool(_safe(lambda: doc.isModified, False)) if doc else False,
        'design_units': _safe(lambda: design.unitsManager.defaultLengthUnits),
    }


# ---- components -------------------------------------------------------------------------------------

def physical_of(comp, warnings):
    acc = adsk.fusion.CalculationAccuracy.HighCalculationAccuracy
    try:
        pp = comp.getPhysicalProperties(acc)
        com = pp.centerOfMass
        return core.physical(pp.mass, pp.volume, pp.area, pp.density,
                             (com.x, com.y, com.z) if com else None, 'high')
    except Exception as e:
        warnings.append('physical properties failed for %s: %s' % (comp.name, str(e).splitlines()[0] if str(e) else e))
        return None


def _linked_source(occ):
    ref = _safe(lambda: occ.documentReference)
    if not ref:
        return None
    df = _safe(lambda: ref.dataFile)
    return {'document': _safe(lambda: df.name) if df else None, 'version': _safe(lambda: ref.version)}


def is_assembly(comp):
    """True when the component holds other components. A part with one or many bodies is not an assembly."""
    return comp.occurrences.count > 0


def collect_components(scope_comp, warnings, fields=None, around=(), part_id=None):
    """[(component, record)] counted from scope_comp.allOccurrences (ExtractBOM rule). A design with no
    occurrences (a single part) gets one row for the scope component itself. fields: {component id: (name, part
    number, description)} already read by the caller (each read asks the cloud). around: ids of components that only hold one
    imported part; they get no row, and their part moves up into their place. part_id: gives a component its id (part_ids)"""
    part_id = part_id or ids_in(scope_comp)
    occs = scope_comp.allOccurrences
    order, comps, recs = [], {}, {}
    for i in range(occs.count):
        occ = occs.item(i)
        c = occ.component
        cid = part_id(c)
        order.append(cid)
        if cid not in comps:
            comps[cid] = c
            recs[cid] = {'is_linked': bool(_safe(lambda: occ.isReferencedComponent, False)),
                         'linked_source': _linked_source(occ) if _safe(lambda: occ.isReferencedComponent, False) else None,
                         'occurrences': []}
        recs[cid]['occurrences'].append(_safe(lambda: occ.fullPathName, occ.name))
    if not order:
        order = [part_id(scope_comp)]
        comps[order[0]] = scope_comp
        recs[order[0]] = {'is_linked': False, 'linked_source': None, 'occurrences': []}
    out = []
    core.lift_parts(recs, around)
    for cid, qty in core.count_components(order).items():
        if cid not in recs:
            continue
        c = comps[cid]
        r = recs[cid]
        shown, number, description = (fields or {}).get(cid) or (
            c.name, _safe(lambda: c.partNumber, ''), _safe(lambda: c.description, ''))
        bodies = _safe(lambda: c.bRepBodies.count, 0)
        body_mats = []
        for bi in range(bodies or 0):
            name = _safe(lambda: c.bRepBodies.item(bi).material.name)
            if name and name not in body_mats:
                body_mats.append(name)
        out.append((c, {
            'id': cid,
            'name': shown,
            'part_number': number or '',
            'description': description or '',
            'material': _safe(lambda: c.material.name, '') if _safe(lambda: c.material) else '',
            'quantity': qty,
            'is_linked': r['is_linked'],
            'linked_source': r['linked_source'],
            'is_assembly': _safe(lambda: c.occurrences.count, 0) > 0,
            'body_count': bodies,
            'body_materials': body_mats,
            'occurrences': r['occurrences'],
            'physical': physical_of(c, warnings),
            'thumbnail': None,
        }))
    return out


# ---- holes ------------------------------------------------------------------------------------------

def _depth(h):
    ext = _safe(lambda: h.extentDefinition)
    if ext is None:
        return {'kind': 'unknown', 'value_mm': None}
    d = adsk.fusion.DistanceExtentDefinition.cast(ext)
    if d:
        return {'kind': 'distance', 'value_mm': core.mm(_val(d.distance))}
    if adsk.fusion.ThroughAllExtentDefinition.cast(ext):
        return {'kind': 'through_all', 'value_mm': None}
    if adsk.fusion.ToEntityExtentDefinition.cast(ext):
        return {'kind': 'to_entity', 'value_mm': None}
    return {'kind': 'unknown', 'value_mm': None}


def _instances(h):
    pd = _safe(lambda: h.holePositionDefinition)
    pts = _safe(lambda: pd.sketchPoints) if pd else None
    n = _safe(lambda: pts.count) if pts is not None else None
    return int(n) if n else 1


def thread_record(info, thread_feature, tables):
    rec = {
        'type': _safe(lambda: info.threadType, ''),
        'designation': _safe(lambda: info.threadDesignation, ''),
        'class': _safe(lambda: info.threadClass, ''),
        'size': _safe(lambda: info.threadSize, ''),
        'right_handed': _safe(lambda: info.isRightHanded),
        'tapered': bool(_safe(lambda: info.isTapered, False)),
        'major_diameter_mm': core.mm(_safe(lambda: info.majorDiameter)),
        'pitch_diameter_mm': core.mm(_safe(lambda: info.pitchDiameter)),
        'minor_diameter_mm': core.mm(_safe(lambda: info.minorDiameter)),
        'full_length': _safe(lambda: thread_feature.isFullLength) if thread_feature else None,
        'thread_length_mm': core.mm(_val(_safe(lambda: thread_feature.threadLength))) if thread_feature else None,
    }
    if rec['tapered']:
        td = _safe(lambda: info.taperTapDrillDiameter)
        rec['tap_drill'] = {'diameter_mm': core.mm(td), 'diameter_native': td, 'unit': 'cm',
                            'source': 'thread_info_taper' if td else 'not_found', 'table_file': None, 'note': ''}
    else:
        rec['tap_drill'] = core.lookup_tap_drill(tables, rec['type'], rec['designation'], rec['class'])
    return rec


def _clearance(h):
    info = _safe(lambda: h.clearanceHoleInfo)
    if not info:
        return None
    out = {}
    for k in ('standard', 'fastenerType', 'size', 'fitType'):
        v = _safe(lambda: getattr(info, k))
        if v is not None:
            out[k] = v
    return out or None


def hole_record(h, comp_rec, n, tables):
    ht = core.HOLE_TYPES.get(_safe(lambda: int(h.holeType), -1), 'unknown')
    tt = core.TAP_TYPES.get(_safe(lambda: int(h.holeTapType), 0), 'simple')
    rec = {
        'id': '%s-H%d' % (comp_rec['item_hint'], n),
        'component_id': comp_rec['id'],
        'component_name': comp_rec['name'],
        'feature_name': _safe(lambda: h.name, ''),
        'type': ht,
        'tap_type': tt,
        'instances': _instances(h),
        'diameter_mm': core.mm(_val(_safe(lambda: h.holeDiameter))),
        'depth': _depth(h),
        'tip_angle_deg': core.deg(_val(_safe(lambda: h.tipAngle))),
        'counterbore': None,
        'countersink': None,
        'clearance': _clearance(h),
        'thread': None,
    }
    if ht == 'counterbore':
        rec['counterbore'] = {'diameter_mm': core.mm(_val(_safe(lambda: h.counterboreDiameter))),
                              'depth_mm': core.mm(_val(_safe(lambda: h.counterboreDepth)))}
    if ht == 'countersink':
        rec['countersink'] = {'diameter_mm': core.mm(_val(_safe(lambda: h.countersinkDiameter))),
                              'angle_deg': core.deg(_val(_safe(lambda: h.countersinkAngle)))}
    info = _safe(lambda: h.tappedHoleInfo)
    if info:
        rec['thread'] = thread_record(info, _safe(lambda: h.thread), tables)
    return rec


def collect_holes(comp_pairs, tables, warnings):
    holes = []
    for idx, (c, rec) in enumerate(comp_pairs, 1):
        hf = _safe(lambda: c.features.holeFeatures)
        if hf is None:
            continue
        n = 0
        rec = dict(rec, item_hint=idx)
        for i in range(hf.count):
            h = hf.item(i)
            if _safe(lambda: h.isSuppressed, False):
                continue
            n += 1
            try:
                holes.append(hole_record(h, rec, n, tables))
            except Exception as e:
                warnings.append('hole %s in %s skipped: %s' % (_safe(lambda: h.name, '?'), c.name, str(e).splitlines()[0]))
    return holes


# ---- thumbnails -------------------------------------------------------------------------------------

def assembly_thumbnail(app, step_path, size=256):
    """Current view, unchanged, saved as <base>.thumbs/_assembly.png. Returns the relative path or None."""
    try:
        d = core.thumb_dir(step_path)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, '_assembly.png')
        if app.activeViewport.saveAsImageFile(p, size, size) and os.path.isfile(p):
            return os.path.relpath(p, os.path.dirname(step_path)).replace('\\', '/')
    except Exception:
        pass
    return None


def component_thumbnails(app, scope_comp, comp_pairs, step_path, warnings, part_id, size=128):
    """Optional: isolate the first occurrence of each component, fit, save, then restore isolation and the
    camera. Fills record['thumbnail'] with a path relative to the STEP folder."""
    vp = app.activeViewport
    cam = vp.camera
    d = core.thumb_dir(step_path)
    os.makedirs(d, exist_ok=True)
    first = {}
    occs = scope_comp.allOccurrences
    for i in range(occs.count):
        o = occs.item(i)
        first.setdefault(part_id(o.component), o)
    try:
        for c, rec in comp_pairs:
            occ = first.get(rec['id'])
            if occ is None:
                continue
            p = os.path.join(d, core.safe_file_part(rec['id']) + '.png')
            try:
                occ.isIsolated = True
                vp.fit()
                if vp.saveAsImageFile(p, size, size) and os.path.isfile(p):
                    rec['thumbnail'] = os.path.relpath(p, os.path.dirname(step_path)).replace('\\', '/')
            finally:
                try:
                    occ.isIsolated = False
                except Exception:
                    pass
    except Exception as e:
        warnings.append('component thumbnails skipped: ' + (str(e).splitlines()[0] if str(e) else repr(e)))
    finally:
        try:
            vp.camera = cam
            vp.refresh()
        except Exception:
            pass


# ---- entry point ------------------------------------------------------------------------------------

def _mm(p):
    return [round(v * 10.0, 6) for v in (p.x, p.y, p.z)]


def _unit(v):
    n = math.sqrt(sum(c * c for c in v))
    return [round(c / n, 9) for c in v] if n > 1e-9 else None


def _point_of(sketch, entity):
    """A point of what a sketch dimension measures from, in the component's space: a point itself, a curve's start or centre."""
    g = entity.geometry
    for name in ('startPoint', 'center'):
        at = _safe(lambda: getattr(g, name))
        if at is not None:
            return sketch.sketchToModelSpace(at)
    return sketch.sketchToModelSpace(g)


def _dimension_place(d, size):
    """Where a sketch dimension's size is in the component: [{'at', 'axis'}] of a circle or arc, [{'from', 'to'}] of a distance."""
    sketch = d.parentSketch
    x, y = ([getattr(v, c) for c in 'xyz'] for v in (sketch.xDirection, sketch.yDirection))
    axis = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]
    kind = d.objectType.split('::')[-1]
    if kind in ('SketchDiameterDimension', 'SketchRadialDimension'):
        return [{'at': _mm(sketch.sketchToModelSpace(d.entity.geometry.center)), 'axis': _unit(axis)}]
    if kind == 'SketchLinearDimension':
        ends = d.entityOne, d.entityTwo
    elif kind == 'SketchOffsetDimension':
        ends = d.line, d.entityTwo
    else:
        return []
    p, q = (_mm(_point_of(sketch, e)) for e in ends)
    run = [b - a for a, b in zip(p, q)]
    ways = [w for w in (x, y, _unit(run)) if w]
    line = _safe(lambda: ends[0].geometry)
    if _safe(lambda: line.startPoint) is not None:                  # square to the line it is measured from
        a, b = (_mm(sketch.sketchToModelSpace(v)) for v in (line.startPoint, line.endPoint))
        t = _unit([w - v for v, w in zip(a, b)])
        ways.insert(0, [axis[1] * t[2] - axis[2] * t[1], axis[2] * t[0] - axis[0] * t[2], axis[0] * t[1] - axis[1] * t[0]])
    turned = {1: x, 2: y}.get(_safe(lambda: int(d.orientation)))    # DimensionOrientations: across or up, which two equal distances do not tell
    for way in [turned] * bool(turned) + ways:
        far = sum(a * b for a, b in zip(run, way))
        if abs(abs(far) - size) < 1e-3:
            return [{'from': p, 'to': [round(a + far * b, 6) for a, b in zip(p, way)]}]
    return []


def _one_axis(a, b):
    along = [sum(x * y for x, y in zip(p, b['axis'])) for p in (a['at'], b['at'])]
    off = [[v - t * c for v, c in zip(p, b['axis'])] for p, t in zip((a['at'], b['at']), along)]
    return abs(sum(x * y for x, y in zip(a['axis'], b['axis']))) > 0.9999 and math.dist(*off) < 0.01


def _axes_of(faces):
    """The axis of every hole among these faces: [{'at', 'axis'}]. A pattern's element gives a plain list, any other feature a collection."""
    out, n = [], _safe(lambda: faces.count)
    for face in [faces.item(i) for i in range(n)] if isinstance(n, int) else list(faces):
        g = _safe(lambda: face.geometry)
        if g is not None and g.objectType.endswith('::Cylinder'):
            hole = {'at': _mm(g.origin), 'axis': _unit([g.axis.x, g.axis.y, g.axis.z])}
            if not any(_one_axis(hole, r) for r in out):
                out.append(hole)
    return out


def _hole_place(h):
    """Every hole a Fusion hole feature made: [{'at', 'axis'}]."""
    return _axes_of(h.sideFaces)


def _moved(place, m):
    """A place moved by a Fusion matrix (its shift is in cm), kept in model mm."""
    return {k: [round(sum(m[4 * r + c] * v[c] for c in range(3)) + (0.0 if k == 'axis' else m[4 * r + 3] * 10.0), 6)
                for r in range(3)] for k, v in place.items()}


def _times(a, b):
    """The move b, then the move a."""
    return [sum(a[4 * r + k] * b[4 * k + c] for k in range(4)) for r in range(4) for c in range(4)]


def _back(m):
    """The move the other way (a turn, a shift or a mirroring)."""
    turn = [[m[4 * c + r] for c in range(3)] for r in range(3)]
    return [v for row in turn for v in row + [-sum(row[k] * m[4 * k + 3] for k in range(3))]] + [0.0, 0.0, 0.0, 1.0]


def _still(m):
    return all(abs(v - (i % 5 == 0)) < 1e-9 for i, v in enumerate(m))


def _across_plane(plane):
    """The mirroring at a plane (a planar face or a construction plane) as a Fusion matrix, shift in cm."""
    g = plane.geometry
    n, o = _unit([g.normal.x, g.normal.y, g.normal.z]), (g.origin.x, g.origin.y, g.origin.z)
    off = 2.0 * sum(a * b for a, b in zip(n, o))
    return [v for r in range(3) for v in [(r == c) - 2.0 * n[r] * n[c] for c in range(3)] + [off * n[r]]] + [0.0, 0.0, 0.0, 1.0]


def _turns(known):
    """Every move a pattern can have made, from the ones Fusion gives: there, back and one after the other."""
    out = []
    for m in known + [_back(m) for m in known] + [_times(a, b) for a in known for b in known]:
        if not _still(m) and not any(max(abs(x - y) for x, y in zip(m, o)) < 1e-6 for o in out):
            out.append(m)
    return out


def _bores(faces):
    """The holes among these faces with the radii of each: [{'at', 'axis', 'radii'}], to tell the holes of one element apart."""
    faces, out = [f for f in faces if _safe(lambda: f.geometry.objectType, '').endswith('::Cylinder')], []
    for hole in _axes_of(faces):
        own = [f for f in faces if _one_axis(_axes_of([f])[0], hole)]
        out.append(dict(hole, radii=sorted({round(_safe(lambda: f.geometry.radius, 0.0) * 10.0, 4) for f in own})))
    return out


def _copies(comp):
    """What the patterns and mirrors of a component repeat, in the order they were made: for each the holes of its elements (what was
    repeated is one of them) and the moves Fusion gives, with the mirroring of a mirror. A move is not always its own element's: a circular
    pattern mixes them up, a mirror gives none (work Fusion, 2026-12-25). An element that is off, or not in the part, has no faces."""
    made, features = [], _safe(lambda: comp.features)
    for name in ('rectangularPatternFeatures', 'circularPatternFeatures', 'pathPatternFeatures', 'mirrorFeatures'):
        group = _safe(lambda: getattr(features, name))
        for i in range(_safe(lambda: group.count, 0) if group else 0):
            pattern = _safe(lambda: group.item(i))
            items, spots, moves = _safe(lambda: pattern.patternElements), [], []
            for k in range(_safe(lambda: items.count, 0) if items else 0):
                if _safe(lambda: items.item(k).isSuppressed, False):
                    continue
                m, bores = _safe(lambda: list(items.item(k).transform.asArray())), _safe(lambda: _bores(list(items.item(k).faces)))
                moves += [m] if m else []
                spots += [bores] if bores else []
            plane = _safe(lambda: _across_plane(pattern.mirrorPlane)) if name == 'mirrorFeatures' else None
            if len(spots) > 1:
                made.append((_safe(lambda: pattern.timelineObject.index, 0), len(made), spots, _turns(moves + [plane] * bool(plane))))
    return [(spots, moves) for _at, _n, spots, moves in sorted(made, key=lambda r: r[:2])]


def _copy_of(place, source, element, moves):
    """The hole of `element` that is the copy of the one of `source` at `place`, or None when that is not certain: the only one of its
    radii in both, else the one that a move of the pattern puts there while it puts all the others of the element in their place too."""
    mine = next(b for b in source if _one_axis(b, place))
    alike = [b for b in element if b['radii'] == mine['radii']]
    if len(alike) == 1 and len([b for b in source if b['radii'] == mine['radii']]) == 1:
        return alike[0]
    found = []
    for m in moves:
        there = [dict(_moved({'at': b['at'], 'axis': b['axis']}, m), radii=b['radii']) for b in source]
        if all(any(_one_axis(t, b) and t['radii'] == b['radii'] for t in there) for b in element):
            hit = next((b for b in element if _one_axis(there[source.index(mine)], b)), None)
            found += [hit] if hit and hit not in found else []
    return found[0] if len(found) == 1 else None


def _repeated(places, copies):
    """A hole's places with its copies: the elements of the pattern that repeats it, without the one it stands in."""
    out = list(places)
    for spots, moves in copies:
        for place in [p for p in out if p.get('at')]:
            source = next((s for s in spots if any(_one_axis(b, place) for b in s)), None)
            found = [_copy_of(place, source, s, moves) for s in spots if s is not source] if source else []
            for b in [b for b in found if b]:       # moved whole where a move of the pattern does it, so a cut's depth goes along
                out.append(next((p for p in (_moved(place, m) for m in moves) if _one_axis(p, b)), {'at': b['at'], 'axis': b['axis']}))
    return out


def _extrude_place(f, size):
    """How far an extrude goes: [{'from', 'to'}], from its start face, or from its end face where a cut has no other; with the 'at' and
    'axis' of each round hole it makes. The corners of its sides say where it ends when a face is missing."""
    caps = [c for c in (_safe(lambda: faces.item(0).geometry) for faces in (f.startFaces, f.endFaces)) if c is not None]
    way, p = _unit([caps[0].normal.x, caps[0].normal.y, caps[0].normal.z]), _mm(caps[0].origin)
    sides = [f.sideFaces.item(i) for i in range(_safe(lambda: f.sideFaces.count, 0))]
    ends = [_mm(c.origin) for c in caps[1:]] or [_mm(s.vertices.item(k).geometry) for s in sides for k in range(_safe(lambda: s.vertices.count, 0))]
    far = next((d for d in (sum((b - a) * c for a, b, c in zip(p, q, way)) for q in ends) if abs(abs(d) - size) < 1e-3), None)
    if far is None:
        return []
    span = {'from': p, 'to': [round(a + far * b, 6) for a, b in zip(p, way)]}
    return [dict(span, **hole) for hole in _safe(lambda: _hole_place(f)) or [{}]]


def _places(p, size, dims, what):
    """Where a typed size is, for telling two features of one size apart (ADR-295); [{}] where Fusion does not say. dims: the
    component's sketch dimensions by parameter name (a sketch's parameter says only which sketch made it). what: its kind."""
    by, kind = p.createdBy, _safe(lambda: p.createdBy.objectType.split('::')[-1], '')
    if p.name in dims:
        return _safe(lambda: _dimension_place(dims[p.name], size)) or [{}]
    if kind == 'HoleFeature':
        return (_safe(lambda: _hole_place(by)) if what in ('diameter', 'depth') else None) or [{}]
    if kind == 'ExtrudeFeature':
        return _safe(lambda: _extrude_place(by, size)) or [{}]
    return [{}]


def _sketch_dimensions(comp):
    out = {}
    for i in range(_safe(lambda: comp.sketches.count, 0)):
        dims = _safe(lambda: comp.sketches.item(i).sketchDimensions)
        for k in range(_safe(lambda: dims.count, 0) if dims else 0):
            d = dims.item(k)
            name = _safe(lambda: d.parameter.name)      # a driven dimension has a value, not a typed size
            if name:
                out[name] = d
    return out


def _placed(places, comp, scope, root):
    """The places of a component in the exported file's space: its own for the exported component, moved with each occurrence of
    one inside the design; none where that is not known."""
    if comp.id == scope.id:
        return places
    if scope.id != root.id:
        return [{}]
    occs, out = root.allOccurrences, []
    for i in range(occs.count):
        if occs.item(i).component.id == comp.id:
            m = occs.item(i).transform2.asArray()
            for place in places:
                out.append(_moved(place, m))
    return out or [{}]


def typed_sizes(design, comps, untyped=False):
    """The sizes the engineer typed in these components, the exported one first (sketch dimensions, holes, extrudes, fillets, the
    sheet metal rule), with the decimals typed and the place of the feature: a row for each hole of one feature. Fusion keeps no tolerance on them; the decimals say which row of the drawing's tolerance block counts.
    untyped: also the diameters, depths, radii and round cuts nobody typed, 'decimals' None, so another one's do not stand for them."""
    length = _safe(lambda: design.unitsManager.defaultLengthUnits, '')
    named, found, dims, copies, part_id = {}, [], {}, [], ids_in(design.rootComponent)

    def unit_of(p):
        return _safe(lambda: p.unit) or length

    def take(comp, p, kind, name=None, placed=False):
        size = _val(p)
        named[name or p.name] = (p.expression, unit_of(p))
        if size is not None:
            size = math.degrees(size) if unit_of(p) == 'deg' else size * 10.0
        row = part_id(comp), kind, p.expression, size, unit_of(p)
        spots = _safe(lambda: _placed(_repeated(_places(p, abs(size), dims, kind), copies), comp, comps[0], design.rootComponent)) \
            if placed and size else None         # a cut that goes down has a negative size
        found.extend((row, spot) for spot in spots or [{}])
    users = _safe(lambda: design.userParameters)
    for i in range(users.count if users else 0):
        p = users.item(i)
        named[p.name] = (p.expression, unit_of(p))
    for comp in comps:
        rule = _safe(lambda: comp.activeSheetMetalRule)
        for attr, name, kind in (('thickness', 'Thickness', 'distance'), ('bendRadius', 'BendRadius', 'radius')) if rule else ():
            _safe(lambda: take(comp, getattr(rule, attr), kind, name))
        params, dims, copies = _safe(lambda: comp.modelParameters), _safe(lambda: _sketch_dimensions(comp), {}), _copies(comp)
        for i in range(params.count if params else 0):
            p = _safe(lambda: params.item(i))
            made_by = _safe(lambda: p.createdBy.objectType, '')
            _safe(lambda: take(comp, p, core.typed_kind(made_by.split('::')[-1], _safe(lambda: p.role, '')), placed=True))
    out = []
    for row, spot in found:
        r = core.typed_size(*row, named)
        if r is None and untyped and row[3] and (row[1] in ('diameter', 'depth', 'radius', 'chamfer') or spot.get('at')):
            r = {'component_id': row[0], 'kind': row[1], 'size_mm': round(abs(row[3]), 6), 'decimals': None, 'unit': 'mm', 'text': str(row[2])}
        if r:
            out.append(dict(r, **spot))
    return out


def thread_tables():
    start = [os.path.dirname(sys.executable)]
    return core.load_thread_tables(core.find_thread_data_dir(start))


def build(design, step_path, comp=None, occ=None, thumbnails=False, assembly_thumb=True, tables=None,
          fields=None, around=()):
    """Collect everything for one STEP export and return the sidecar dict (not written)."""
    app = adsk.core.Application.get()
    warnings = []
    scope = comp or design.rootComponent
    part_id = ids_in(design.rootComponent)
    pairs = collect_components(scope, warnings, fields, around, part_id)
    if tables is None:
        tables = thread_tables()
        if not tables:
            warnings.append('Fusion thread tables not found; tap drills are empty')
    holes = collect_holes(pairs, tables, warnings)
    src = source_info(design)
    if src.get('unsaved_changes'):
        warnings.append('document has unsaved changes; the STEP reflects the open state, not the saved version')
    if thumbnails:
        component_thumbnails(app, scope, pairs, step_path, warnings, part_id)
    asm = assembly_thumbnail(app, step_path) if assembly_thumb else None
    scope_rec = {'component': scope.name, 'is_root': part_id(scope) == design.rootComponent.id,
                 'selected_occurrence': _safe(lambda: occ.fullPathName) if occ else None}
    totals = physical_of(scope, warnings)
    own = [scope] + ([c for c, _r in pairs if c.id != scope.id] if len(pairs) == 1 else [])      # an assembly's parts have their own files
    return core.build_document(src, step_path, [r for _, r in pairs], holes, totals=totals, scope=scope_rec,
                               warnings=warnings, assembly_thumbnail=asm, generator_version=VERSION, typed=typed_sizes(design, own))


def write_sidecar(design, step_path, comp=None, occ=None, thumbnails=False, assembly_thumb=True, fields=None,
                  around=()):
    """Build and write <base>.bom.json next to step_path. Returns the JSON path."""
    doc = build(design, step_path, comp, occ, thumbnails, assembly_thumb, fields=fields, around=around)
    probs = core.validate(doc)
    if probs:
        doc['warnings'].extend('schema: ' + p for p in probs)
    return core.write_json(doc, core.sidecar_path(step_path))
