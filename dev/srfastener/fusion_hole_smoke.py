"""Live test of the hole pick (ADR-312): holes made with Fusion's own Hole command, every edge and wall of each read,
and one screw put in each. Run inside Fusion holding the Fusion lock:

    import os; os.environ['SRFASTENER_DIR'] = r'<clone>\\SRFastener'; exec(open(r'<clone>\\dev\\srfastener\\fusion_hole_smoke.py').read()); main()

Opens a NEW scratch design and closes it WITHOUT saving (keep=True leaves it open for pictures; close it yourself
afterwards, never save it). Never touches other open documents."""
import importlib
import json
import os
import sys
import traceback

import adsk.core
import adsk.fusion

# name: (kind, bore cm, wide cm, countersink angle or counterbore depth, tapped, modeled, through, screw, seat under the face cm)
CASES = {
    'countersunk': ('csk', 0.55, 1.12, '90 deg', False, False, True, ('SFH-M', 'M5', 16), 0.0),
    'counterbored': ('cbore', 0.55, 1.0, 0.54, False, False, True, ('SSH-M', 'M5', 16), 0.54),
    'tapped': ('plain', 0.5, 0, 0, True, False, True, ('SSH-M', 'M6', 16), 0.0),
    'tapped and chamfered': ('chamfer', 0.5, 0, 0, True, False, True, ('SSH-M', 'M6', 16), 0.0),
    'countersunk and tapped, blind': ('csk', 0.5, 1.344, '90 deg', True, False, False, ('SFH-M', 'M6', 10), 0.0),
    'counterbored and tapped': ('cbore', 0.5, 1.1, 0.4, True, False, True, ('SSH-M', 'M6', 16), 0.4),
    'modeled thread': ('plain', 0.5, 0, 0, True, True, True, ('SSH-M', 'M6', 16), 0.0),
    'plain': ('plain', 0.55, 0, 0, False, False, True, ('SSH-M', 'M5', 16), 0.0),
}
PITCH = 2.5


def _load():
    d = os.environ['SRFASTENER_DIR']
    if os.path.dirname(d) not in sys.path:
        sys.path.insert(0, os.path.dirname(d))
    for m in [k for k in sys.modules if k == 'SRFastener' or k.startswith('SRFastener.')]:
        del sys.modules[m]
    importlib.import_module('SRFastener')
    return importlib.import_module('SRFastener.fastener_core'), importlib.import_module('SRFastener.fastener_place')


def _part(design):
    real, root = adsk.core.ValueInput.createByReal, design.rootComponent
    point = adsk.core.Point3D.create
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addTwoPointRectangle(point(-1.5, -1.5, 0), point(PITCH * len(CASES), 1.5, 0))
    body = root.features.extrudeFeatures.addSimple(sk.profiles.item(0), real(1.0),
                                                   adsk.fusion.FeatureOperations.NewBodyFeatureOperation).bodies.item(0)
    holes = root.features.holeFeatures
    for i, (kind, bore, wide, extra, tapped, modeled, through, _screw, _seat) in enumerate(CASES.values()):
        if kind == 'csk':
            hi = holes.createCountersinkInput(real(bore), real(wide), adsk.core.ValueInput.createByString(extra))
        elif kind == 'cbore':
            hi = holes.createCounterboreInput(real(bore), real(wide), real(extra))
        else:
            hi = holes.createSimpleInput(real(bore))
        top = max((f for f in body.faces if f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType),
                  key=lambda f: (round(f.pointOnFace.z, 4), f.area))
        hi.setPositionByPoint(top, point(i * PITCH, 0, 1.0))
        if through:
            hi.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
        else:
            hi.setDistanceExtent(real(0.8))
        if tapped:
            hi.setToTappedHole(root.features.threadFeatures.createThreadInfo(True, 'ISO Metric profile', 'M6x1', '6H'))
            hi.isModeled = modeled
        holes.add(hi)
        if kind == 'chamfer':
            rim = [e for e in body.edges if (c := adsk.core.Circle3D.cast(e.geometry)) and abs(c.center.z - 1) < 1e-6
                   and abs(c.center.x - i * PITCH) < 1e-6]
            edges = adsk.core.ObjectCollection.create()
            edges.add(rim[0])
            ci = root.features.chamferFeatures.createInput2()
            ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(edges, real(0.07), False)
            root.features.chamferFeatures.add(ci)
    return body


def _spots(fp, body, x):
    """Every edge and hole face of the hole at x: [(what, pick, height)]."""
    out = []
    near = lambda p: ((p.x - x) ** 2 + p.y ** 2) ** 0.5 < 0.8  # noqa: E731
    for e in body.edges:
        p = fp.fh._some_point(e)
        if near(p):
            c = adsk.core.Circle3D.cast(e.geometry)
            out.append(('edge' if c else 'curved edge', (e, p), c.center.z if c else p.z))
    for f in body.faces:
        p = f.pointOnFace
        if near(p) and fp.fh.selectable(f, p):
            out.append((f.geometry.objectType.split('::')[-1].lower(), (f, p), p.z))
    return out


def main(keep=False):
    app = adsk.core.Application.get()
    res = {'fails': [], 'table': []}

    def check(name, ok, got=None):
        if not ok:
            res['fails'].append('%s: %r' % (name, got))

    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        fc, fp = _load()
        cat = fc.load_catalog()
        design = adsk.fusion.Design.cast(app.activeProduct)
        body = _part(design)
        for i, (name, case) in enumerate(CASES.items()):
            tapped, through, (code, size, length), seat = case[4], case[6], case[7], case[8]
            fam, spots, answers = fc.family(cat, code), _spots(fp, body, i * PITCH), {}
            for what, pick, z in spots:
                hole = fp.read_hole(pick, False, design)
                where = '%s, %s at %.3f' % (name, what, z)
                if hole is None:
                    check(where, False, 'not read')
                    continue
                got = fc.size_for(cat, fam, None, hole.thread, hole.radius * 2)
                side = 'top' if hole.into.z < 0 else 'bottom'
                answers.setdefault(side, set()).add((got, hole.thread, round(hole.centre.z, 4)))
                check(where, got == size and bool(hole.thread) == tapped and hole.unclear is None, (got, hole.thread, hole.unclear))
            check('%s: one answer from each side' % name, all(len(v) == 1 for v in answers.values()), answers)
            check('%s: head side' % name, set(answers) == ({'top', 'bottom'} if through else {'top'}), sorted(answers))
            res['table'].append('%s: %d spots, %s' % (name, len(spots), {k: sorted(map(str, v)) for k, v in answers.items()}))
            pick = next(p for w, p, z in spots if z > 0.99 and w == 'edge')
            row = fc.size_row(fam, size)
            occs, notes = fp.place(app, design, cat, fam, row, length, 'SS', [pick])
            check('%s: notes' % name, notes == [], notes)
            check('%s: seat' % name, abs(occs[0].transform2.translation.z - (1.0 - seat)) < 1e-4, occs[0].transform2.translation.z)
        check('joints', design.rootComponent.joints.count == len(CASES), design.rootComponent.joints.count)
        # a screw head picked for a washer or a nut: the note, and nothing placed
        head = next(e for e in occs[0].bRepBodies.item(0).edges if adsk.core.Circle3D.cast(e.geometry) and fp.fh._some_point(e).z > 1.1)
        for late in ('WGP-M', 'NHX-M'):
            got, notes = fp.place_stack(app, design, cat, fc.item(cat, late, 'M5', 'SS'), [], [head])
            check('%s on a screw head' % late, got == [] and len(notes) == 1 and 'not its hole' in notes[0], notes)
        # two plates on each other, one hole: where does the far nut land? 0 is between them, -1 is the outside
        point, x = adsk.core.Point3D.create, (len(CASES) + 1) * PITCH
        for low in (0.0, -1.0):
            planes = design.rootComponent.constructionPlanes
            pi = planes.createInput()
            pi.setByOffset(design.rootComponent.xYConstructionPlane, adsk.core.ValueInput.createByReal(low))
            sk = design.rootComponent.sketches.add(planes.add(pi))
            sk.sketchCurves.sketchLines.addTwoPointRectangle(point(x - 1.2, -1, 0), point(x + 1.2, 1, 0))
            sk.sketchCurves.sketchCircles.addByCenterRadius(point(x, 0, 0), 0.275)
            ring = max((sk.profiles.item(i) for i in range(sk.profiles.count)), key=lambda p: p.areaProperties().area)
            plate = design.rootComponent.features.extrudeFeatures.addSimple(
                ring, adsk.core.ValueInput.createByReal(1.0), adsk.fusion.FeatureOperations.NewBodyFeatureOperation).bodies.item(0)
            top = plate if low == 0.0 else top
        rim = next(e for e in top.edges if (c := adsk.core.Circle3D.cast(e.geometry)) and abs(c.center.z - 1) < 1e-6)
        nut = dict(fc.item(cat, 'NHX-M', 'M5', 'SS'), side='far')
        got, res['two_plates_notes'] = fp.place_stack(app, design, cat, fc.item(cat, 'SSH-M', 'M5', 'SS', 30), [nut], [rim])
        res['two_plates_nut_z'] = got[1].transform2.translation.z if len(got) > 1 else None
    except Exception:
        res['fails'].append(traceback.format_exc())
    finally:
        if not keep:
            doc.close(False)
    res['pass'] = not res['fails']
    print(json.dumps(res, indent=1, default=str))
    return res
