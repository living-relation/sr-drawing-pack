"""Live trial of the shop files inside Fusion (ADR-311): does the temporary sketch of a plate leave the design as it was?
Run it from Fusion (Scripts and Add-Ins, or a Python bridge). It works in one NEW design of its own and closes that one
unsaved; the open documents are not touched. The answers go to shop-trial.json in a new temp folder, whose path it prints.
SHOP_TRIAL_ROOT is the clone when the file is run as text.
"""
import importlib.util
import json
import os
import sys
import tempfile
import time
import traceback
import zipfile

import adsk.core
import adsk.fusion

ROOT = (os.environ.get('SHOP_TRIAL_ROOT') or
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, 'SRDrawing')
COMMAND = 'SRDP_ShopTrial'
_handlers = []


def _load(name):
    """A module of the clone under a name of its own, so the installed SR Drawing keeps its modules."""
    spec = importlib.util.spec_from_file_location('srdp_trial_' + name, os.path.join(SCRIPT, name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _facts(design, stamp):
    root = design.rootComponent
    return {'stamp': stamp(design), 'sketches': root.sketches.count, 'timeline': design.timeline.count,
            'marker': design.timeline.markerPosition, 'bodies': root.bRepBodies.count,
            'words': sum(root.sketches.item(i).sketchTexts.count for i in range(root.sketches.count)),
            'modified': design.parentDocument.isModified}


def _dxf(path):
    """What a DXF holds: how many of each line type, its unit code and its size."""
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8', errors='replace') as f:
        rows = [r.strip() for r in f]
    pairs = list(zip(rows[0::2], rows[1::2]))
    out, inside, head, xs, ys = {}, False, {}, [], []
    for at, (code, value) in enumerate(pairs):
        if code == '9' and value in ('$INSUNITS', '$MEASUREMENT', '$ACADVER'):
            head[value] = pairs[at + 1][1]
        if code == '2' and pairs[at - 1] == ('0', 'SECTION'):
            inside = value == 'ENTITIES'
        elif inside and code == '0':
            out[value] = out.get(value, 0) + 1
        elif inside and code in ('10', '11'):
            xs.append(float(value))
        elif inside and code in ('20', '21'):
            ys.append(float(value))
    return {'lines': out, 'head': head, 'x': [min(xs), max(xs)] if xs else [], 'y': [min(ys), max(ys)] if ys else []}


def _failing_command(app, work):
    """The other way to take a sketch back: a hidden command that says it failed, so Fusion undoes all it did."""
    ui, state = app.userInterface, {}

    class Execute(adsk.core.CommandEventHandler):
        def notify(self, args):
            try:
                work()
            except Exception:  # noqa: BLE001 - written down
                state['error'] = traceback.format_exc()
            args.executeFailed = True
            args.executeFailedMessage = ''
            state['ran'] = True

    class Created(adsk.core.CommandCreatedEventHandler):
        def notify(self, args):
            handler = Execute()
            args.command.execute.add(handler)
            args.command.isRepeatable = False
            _handlers.append(handler)

    old = ui.commandDefinitions.itemById(COMMAND)
    if old:
        old.deleteMe()
    definition = ui.commandDefinitions.addButtonDefinition(COMMAND, 'SR Drawing trial', '')
    created = Created()
    definition.commandCreated.add(created)
    _handlers.append(created)
    definition.execute()
    end = time.time() + 15
    while 'ran' not in state and time.time() < end:
        adsk.doEvents()
    for _ in range(20):
        adsk.doEvents()
    definition.deleteMe()
    return state


def _try(res, name, work):
    try:
        res[name] = work()
    except Exception:  # noqa: BLE001 - written down, the next look goes on
        res[name] = {'error': traceback.format_exc()}


def main():
    app = adsk.core.Application.get()
    folder = tempfile.mkdtemp(prefix='shop-trial-')
    res = {'fusion': app.version, 'folder': folder, 'open_before': app.documents.count}
    before = set(sys.modules)
    sys.path.append(SCRIPT)
    doc = None
    try:
        export, stamp = _load('shop_export'), _load('model_stamp').stamp
        point, real = adsk.core.Point3D.create, adsk.core.ValueInput.createByReal
        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        # a plate of 100 x 60 x 3 mm with two holes of 10 mm: the DXF must show one closed outline and 2 circles, 100 x 60 mm
        sketch = root.sketches.add(root.xYConstructionPlane)
        sketch.sketchCurves.sketchLines.addTwoPointRectangle(point(0, 0, 0), point(10, 6, 0))
        for x in (2, 8):
            sketch.sketchCurves.sketchCircles.addByCenterRadius(point(x, 3, 0), 0.5)
        profile = max((sketch.profiles.item(i) for i in range(sketch.profiles.count)), key=lambda p: p.areaProperties().area)
        root.features.extrudeFeatures.addSimple(profile, real(0.3), adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        body = root.bRepBodies.item(0)

        def looked(name, work):
            was = _facts(design, stamp)
            said = work(os.path.join(folder, name + '.dxf'))
            for _ in range(10):
                adsk.doEvents()
            now = _facts(design, stamp)
            return {'said': said, 'same': was == now, 'changed': {k: [was[k], now[k]] for k in was if was[k] != now[k]},
                    'dxf': _dxf(os.path.join(folder, name + '.dxf'))}

        _try(res, 'plate_twice_1', lambda: looked('plate1', lambda p: export.cut_file(design, p)))
        _try(res, 'plate_twice_2', lambda: looked('plate2', lambda p: export.cut_file(design, p)))
        _try(res, 'print_file', lambda: _print(export, design, os.path.join(folder, 'one.3mf')))
        _try(res, 'undo_after_plate', lambda: _undo_and_back(app, design, stamp))
        body = root.bRepBodies.item(0)

        # a countersink: the reason, then the engineer's own sketch with an engraved word
        rim = next(e for f in (export.plate_face(body),) for e in export._items(f.edges)
                   if e.geometry.objectType.endswith('Circle3D'))
        edges = adsk.core.ObjectCollection.create()
        edges.add(rim)
        chamfer = root.features.chamferFeatures.createInput2()
        chamfer.chamferEdgeSets.addEqualDistanceChamferEdgeSet(edges, real(0.1), False)
        root.features.chamferFeatures.add(chamfer)
        _try(res, 'countersunk', lambda: _why(export, design, os.path.join(folder, 'no.dxf')))
        top = max((f for f in export._items(root.bRepBodies.item(0).faces) if f.geometry.objectType.endswith('::Plane')),
                  key=lambda f: f.area)
        own = root.sketches.addWithoutEdges(top)
        own.name = export.OWN_SKETCH
        own.project2([top], True)
        _try(res, 'engraved_word', lambda: _engrave(own))
        res['own_sketch_health'] = own.healthState
        _try(res, 'own_sketch', lambda: looked('own', lambda p: export.cut_file(design, p)))

        # the last thing Undo takes back must be the engineer's own step
        was = _facts(design, stamp)
        app.userInterface.commandDefinitions.itemById('UndoCommand').execute()
        for _ in range(30):
            adsk.doEvents()
        res['undo'] = [was, _facts(design, stamp)]
        # last, with the answers so far on disk: Fusion may put up a message when a command says it failed
        _write(res, folder)
        face = max((f for f in export._items(root.bRepBodies.item(0).faces) if f.geometry.objectType.endswith('::Plane')),
                   key=lambda f: f.area)
        _try(res, 'failing_command', lambda: looked('plate3', lambda p: _failing_command(
            app, lambda: export._face_dxf(design, root, face, p))))
    except Exception:  # noqa: BLE001 - written down
        res['error'] = traceback.format_exc()
    finally:
        if doc is not None:
            doc.close(False)
        sys.path.remove(SCRIPT)
        for name in set(sys.modules) - before:      # nothing of the clone stays loaded beside the installed add-in
            if str(getattr(sys.modules[name], '__file__', '') or '').startswith(SCRIPT):
                del sys.modules[name]
        res['open_after'] = app.documents.count
        _write(res, folder)
    print(json.dumps(res, indent=1, default=str))
    return res


def _write(res, folder):
    with open(os.path.join(folder, 'shop-trial.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, indent=1, default=str)


def _undo_and_back(app, design, stamp):
    """The first Undo must take back the plate's own extrusion: the export left nothing of its own in that list."""
    out = [_facts(design, stamp)]
    for name in ('UndoCommand', 'RedoCommand'):
        app.userInterface.commandDefinitions.itemById(name).execute()
        for _ in range(30):
            adsk.doEvents()
        out.append(_facts(design, stamp))
    return out


def _engrave(sketch):
    point = adsk.core.Point3D.create
    word = sketch.sketchTexts.createInput2('SPARK', 0.8)
    word.setAsMultiLine(point(3, 2.4, 0), point(7, 3.6, 0), adsk.core.HorizontalAlignments.CenterHorizontalAlignment,
                        adsk.core.VerticalAlignments.MiddleVerticalAlignment, 0)
    sketch.sketchTexts.add(word)
    return sketch.sketchTexts.count


def _why(export, design, path):
    try:
        return {'made': export.cut_file(design, path)}
    except export.NotMade as e:
        return {'why': str(e)}


def _print(export, design, path):
    said = export.print_file(design, path)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        model = z.read(next(n for n in names if n.endswith('.model'))).decode('utf-8', 'replace')
    return {'said': said, 'files': names, 'objects': model.count('<object '), 'unit': model[:600].partition('unit="')[2][:12]}


def run(context):
    main()


if __name__ == '__main__' and 'SHOP_TRIAL_ROOT' in os.environ:
    main()
