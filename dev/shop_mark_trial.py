"""Live trial inside Fusion (ADR-311): which way of making a plate's cut file leaves a just saved design unmarked as changed?
It works on the design in front and stops at once unless that one is saved, unchanged and carries a test number (TEST). Between
two ways it closes that design WITHOUT saving and opens it again, so each way starts clean; at the end the design is closed.
No other open document is touched. Run `import shop_mark_trial; shop_mark_trial.main()` in Fusion, with SRDrawing/shop_export.py
and what it imports beside this file, or from the clone. The answers go to shop-mark.json in a new temp folder, written again after every way.
"""
import hashlib
import importlib.util
import json
import os
import re
import sys
import tempfile
import time
import traceback

import adsk.core
import adsk.fusion

HERE = os.path.dirname(os.path.abspath(__file__))
TEST = re.compile(r'PRT-03[89]\d')
COMMAND = 'SRDP_ShopMarkTrial'
_handlers = []


def _export():
    """This clone's shop_export under a name of its own, so the installed SR Drawing keeps its modules."""
    folder = HERE if os.path.isfile(os.path.join(HERE, 'shop_export.py')) else os.path.join(os.path.dirname(HERE), 'SRDrawing')
    before = set(sys.modules)
    sys.path.insert(0, folder)
    try:
        spec = importlib.util.spec_from_file_location('srdp_trial_shop_export', os.path.join(folder, 'shop_export.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(folder)
        for name in set(sys.modules) - before:
            if str(getattr(sys.modules[name], '__file__', '') or '').startswith(folder):
                del sys.modules[name]


def _pump(turns=30):
    for _ in range(turns):
        adsk.doEvents()


def _design(doc):
    return adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))


def _facts(doc):
    design = _design(doc)
    root = design.rootComponent
    return {'marked': doc.isModified, 'sketches': root.sketches.count, 'timeline': design.timeline.count,
            'bodies': root.bRepBodies.count}


def _dxf(path):
    """The lines of the DXF without its handles, as one short number: two ways that write the same file show the same one."""
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8', errors='replace') as f:
        rows = [r.strip() for r in f]
    pairs = list(zip(rows[0::2], rows[1::2]))
    start = pairs.index(('2', 'ENTITIES')) if ('2', 'ENTITIES') in pairs else 0
    kept = [p for p in pairs[start:] if p[0] not in ('5', '330')]
    kinds = {}
    for code, value in kept:
        if code == '0':
            kinds[value] = kinds.get(value, 0) + 1
    return {'lines': kinds, 'print': hashlib.sha256(repr(kept).encode()).hexdigest()[:12], 'bytes': os.path.getsize(path)}


# ---- the ways ----
def _in_transaction(app, work, end='Abort'):
    app.executeTextCommand('PTransaction.Start "SR Drawing cut file"')
    try:
        work()
    finally:
        app.executeTextCommand('PTransaction.' + end)


def _then_undo(app, work):
    _in_transaction(app, work, 'Commit')
    app.userInterface.commandDefinitions.itemById('UndoCommand').execute()
    _pump(60)


def _in_command(app, work, preview):
    """Inside a command of our own that Fusion itself takes back: a preview that is then cancelled, or a command that says it failed."""
    ui, state = app.userInterface, {}

    def once(args):
        if 'ran' in state:
            return
        state['ran'] = True
        try:
            work()
        except Exception:  # noqa: BLE001 - written down
            state['error'] = traceback.format_exc()

    class Preview(adsk.core.CommandEventHandler):
        def notify(self, args):
            once(args)
            args.isValidResult = False

    class Execute(adsk.core.CommandEventHandler):
        def notify(self, args):
            once(args)
            args.executeFailed = True
            args.executeFailedMessage = ''

    class Destroyed(adsk.core.CommandEventHandler):
        def notify(self, args):
            state['closed'] = True

    class Created(adsk.core.CommandCreatedEventHandler):
        def notify(self, args):
            command = args.command
            command.isRepeatable = False
            if preview:
                command.isAutoExecute = False
                command.isExecutedWhenPreEmpted = False
                command.commandInputs.addBoolValueInput('one', 'Cut file', True, '', True)
            for event, handler in ((command.executePreview if preview else command.execute, Preview() if preview else Execute()),
                                   (command.destroy, Destroyed())):
                event.add(handler)
                _handlers.append(handler)

    old = ui.commandDefinitions.itemById(COMMAND)
    if old:
        old.deleteMe()
    definition = ui.commandDefinitions.addButtonDefinition(COMMAND, 'SR Drawing trial', '')
    created = Created()
    definition.commandCreated.add(created)
    _handlers.append(created)
    try:
        definition.execute()
        end = time.time() + 15
        while 'ran' not in state and time.time() < end:
            adsk.doEvents()
        if ui.activeCommand == COMMAND:
            ui.terminateActiveCommand()
        end = time.time() + 5
        while 'closed' not in state and time.time() < end:
            adsk.doEvents()
        _pump()
    finally:
        definition.deleteMe()
    return state


def _throwaway(app, export, doc, path):
    """In a new design that shows for a moment: a copy of the body, the sketch there, closed unsaved."""
    body = export._solids(_design(doc).rootComponent)[0]
    copy = adsk.fusion.TemporaryBRepManager.get().copy(body)
    view, camera = app.activeViewport, app.activeViewport.camera
    was = [camera.eye.asArray(), camera.target.asArray(), camera.viewExtents]
    other = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        design = _design(other)
        design.designType = adsk.fusion.DesignTypes.DirectDesignType
        root = design.rootComponent
        root.bRepBodies.add(copy)
        export._face_dxf(design, root, export.plate_face(root.bRepBodies.item(0)), path)
    finally:
        other.close(False)
        doc.activate()
        _pump()
    view = app.activeViewport
    camera = view.camera
    return {'back_in_front': app.activeDocument == doc,
            'camera_same': was == [camera.eye.asArray(), camera.target.asArray(), camera.viewExtents]}


def _ways(app, export):
    """Name, then what it does with (document, DXF path). The last one could put up a Fusion message, so it comes last."""
    def face(doc):
        design = _design(doc)
        root = design.rootComponent
        return design, root, export.plate_face(export._solids(root)[0])

    def outline(doc, path):
        design, root, flat = face(doc)
        return lambda: export._face_dxf(design, root, flat, path)

    def bare(doc, project):
        _d, root, flat = face(doc)

        def work():
            sketch = root.sketches.addWithoutEdges(flat)
            if project:
                sketch.project2([flat], False)
        return work

    return [
        ('nothing', lambda doc, path: _pump()),
        ('today', lambda doc, path: _in_transaction(app, outline(doc, path))),
        ('empty sketch taken back', lambda doc, path: _in_transaction(app, bare(doc, False))),
        ('projected sketch taken back', lambda doc, path: _in_transaction(app, bare(doc, True))),
        ('kept, then Undo', lambda doc, path: _then_undo(app, outline(doc, path))),
        ('throwaway design', lambda doc, path: _throwaway(app, export, doc, path)),
        ('cancelled preview', lambda doc, path: _in_command(app, outline(doc, path), True)),
        ('failed command', lambda doc, path: _in_command(app, outline(doc, path), False)),
    ]


def _known(app):
    """Read only: what this Fusion has for the mark, for undo steps and for a face as DXF."""
    out = {}
    for name in ('TextCommands.List /hidden', 'TextCommands.List'):
        try:
            rows = app.executeTextCommand(name).splitlines()
            out[name] = [r.strip()[:200] for r in rows if re.search(r'modif|dirty|transaction|undo|dxf', r, re.I)]
        except Exception as e:  # noqa: BLE001 - written down
            out[name] = str(e)
    found = app.userInterface.commandDefinitions
    out['commands'] = [d.id for d in (found.item(i) for i in range(found.count)) if 'dxf' in d.id.lower()]
    return out


def main():
    app = adsk.core.Application.get()
    folder = tempfile.mkdtemp(prefix='shop-mark-')
    out = os.path.join(folder, 'shop-mark.json')
    res = {'fusion': app.version, 'folder': folder, 'ways': {}}
    doc = app.activeDocument
    if not (doc and doc.isSaved and not doc.isModified and TEST.search(doc.name) and _design(doc)):
        print('STOPPED, nothing done: the design in front is not a saved, unchanged test plate: %s' % (doc and doc.name))
        return None
    export, file, res['design'], res['open_before'] = _export(), doc.dataFile, doc.name, app.documents.count
    try:
        if export.own_sketch(_design(doc).rootComponent) or len(export._solids(_design(doc).rootComponent)) != 1 or \
                export.plate_face(export._solids(_design(doc).rootComponent)[0]) is None:
            print('STOPPED, nothing done: %s is not a plate cut square through, or it has a "Cut file" sketch' % doc.name)
            doc = None
            return None
        res['known'] = _known(app)
        for at, (name, way) in enumerate(_ways(app, export)):
            if doc is None:
                doc = app.documents.open(file, True)
                _pump(200)
            row = res['ways'][name] = {'before': _facts(doc)}
            path, began = os.path.join(folder, 'way%d.dxf' % at), time.time()
            try:
                row['said'] = way(doc, path)
            except Exception:  # noqa: BLE001 - written down, the next way goes on
                row['error'] = traceback.format_exc()
            row['seconds'] = round(time.time() - began, 2)
            row['at_once'] = doc.isModified
            _pump(100)
            row['after'], row['dxf'] = _facts(doc), _dxf(path)
            _write(res, out)
            print('%-28s marked: %s' % (name, row['after']['marked']))
            if doc.isModified or row.get('error') or name in ('kept, then Undo', 'cancelled preview'):
                gone, doc = doc, None
                gone.close(False)
                _pump(50)
    except Exception:  # noqa: BLE001 - written down
        res['error'] = traceback.format_exc()
    finally:
        if doc is not None:
            doc.close(False)
        _pump(50)
        res['open_after'] = app.documents.count
        _write(res, out)
    print(json.dumps(res, indent=1, default=str))
    return res


def _write(res, path):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(res, f, indent=1, default=str)


def run(context):
    main()
