"""Steps for a look at SR Fastener in Fusion with its own dialog open. Each step is one script run inside Fusion, holding
the Fusion lock; answers go to <clone>/_look/<step>.json (never committed) and are printed.

    import os; os.environ['SRFASTENER_DIR'] = r'<clone>\\SRFastener'
    g = {}; exec(open(r'<clone>\\dev\\srfastener\\fusion_look.py').read(), g); g['step']('holes')

Order: docs, swap_in, holes, stack, smoke, pictures, new_part, then the dialog, close_mine, swap_out. Fusion refuses a script
while a dialog is open, so everything done in the dialog goes in one list, which runs by itself after the script has ended:

    g['play']('csk', [('dialog', 'screw', 'SFH-M', 'M4', 10), ('pick', 'countersunk', 0), ('cancel',)])

Its answers are in _look/csk.log; the last line is END. Only unsaved scratch designs this file opened are ever closed. The dialog's saved settings go to
<clone>/_look, so the engineer's own are neither read nor changed."""
import importlib.util
import json
import os
import sys
import threading
import time
import traceback

import adsk.core
import adsk.fusion

ADDIN = os.path.abspath(os.environ['SRFASTENER_DIR'])
CLONE = os.path.dirname(ADDIN)
OUT = os.path.join(CLONE, '_look')
os.makedirs(OUT, exist_ok=True)
if not hasattr(sys, '_srf_look'):
    sys._srf_look = {'docs': [], 'was': None}
KEEP = sys._srf_look
app = adsk.core.Application.get()
ui = app.userInterface


def _script(name):
    spec = importlib.util.spec_from_file_location('srf_look_' + name, os.path.join(CLONE, 'dev', 'srfastener', name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fasteners():
    return [s for s in app.scripts if s.isAddIn and s.name == 'SRFastener']


def _dialog():
    """The running copy's own module: the one that holds the open command."""
    for m in list(sys.modules.values()):
        f = getattr(m, '__file__', None) or ''
        if f and os.path.basename(f) == 'SRFastener.py' and os.path.normcase(os.path.abspath(f)).startswith(os.path.normcase(CLONE)) \
                and ui.commandDefinitions.itemById('srFastenerInsertCmd') and getattr(m, '_handlers', None):
            return m
    raise RuntimeError('the copy of SR Fastener is not running')


def _inputs():
    return _dialog()._last['cmd'].commandInputs


def docs():
    return [{'name': d.name, 'saved': d.isSaved, 'changed': d.isModified, 'front': d == app.activeDocument,
             'mine': any(d == x for x in KEEP['docs'])} for d in app.documents]


def swap_in():
    """Stops the installed SR Fastener and runs this clone's; the installed one is not unlinked or changed."""
    was = [s for s in _fasteners() if os.path.normcase(s.folder) != os.path.normcase(ADDIN) and s.isRunning]
    KEEP['was'] = [s.folder for s in was] or KEEP['was']
    for s in was:
        s.stop()
    mine = app.scripts.itemByPath(ADDIN) or app.scripts.addExisting(ADDIN)
    if mine.isRunOnStartup:
        mine.isRunOnStartup = False
    mine.run()
    return {'stopped': KEEP['was'], 'running': [(s.folder, s.isRunning, s.isRunOnStartup) for s in _fasteners()]}


def swap_out():
    mine = app.scripts.itemByPath(ADDIN)
    if mine:
        mine.stop()
        mine.unlink()
    for k in [k for k, m in sys.modules.items() if CLONE.lower() in (getattr(m, '__file__', None) or '').lower()]:
        del sys.modules[k]
    sys.path[:] = [p for p in sys.path if not os.path.normcase(os.path.abspath(p or '.')).startswith(os.path.normcase(CLONE))]
    for folder in KEEP['was'] or []:
        s = app.scripts.itemByPath(folder)
        if s and not s.isRunning:
            s.run()
    return {'running': [(s.folder, s.isRunning, s.isRunOnStartup) for s in _fasteners()]}


def _own(run):
    before = [d for d in app.documents]
    res = run()
    KEEP['docs'] += [d for d in app.documents if not any(d == b for b in before)]
    return res


def holes():
    return _own(lambda: _script('fusion_hole_smoke').main(keep=True))


def stack():
    return _script('fusion_stack_smoke').main()


def smoke():
    return _script('fusion_smoke').main()       # the linked file case is left out: it needs a saved file


def pictures(tag='holes'):
    """The design in front from two sides, whole and cut open through the holes."""
    vp, design, made = app.activeViewport, adsk.fusion.Design.cast(app.activeProduct), []
    if not any(app.activeDocument == d for d in KEEP['docs']):
        raise RuntimeError('the design in front is not mine')

    def shot(name, eye):
        cam = vp.camera
        box = design.rootComponent.boundingBox
        mid = adsk.core.Point3D.create(*[(getattr(box.minPoint, a) + getattr(box.maxPoint, a)) / 2 for a in 'xyz'])
        cam.isSmoothTransition = False
        cam.cameraType = adsk.core.CameraTypes.OrthographicCameraType
        cam.target, cam.eye = mid, adsk.core.Point3D.create(mid.x + eye[0], mid.y + eye[1], mid.z + eye[2])
        cam.upVector = adsk.core.Vector3D.create(0, 0, 1)
        cam.isFitView = True
        vp.camera = cam
        adsk.doEvents()
        path = os.path.join(OUT, '%s-%s.png' % (tag, name))
        made.append((path, vp.saveAsImageFile(path, 2400, 900)))
    shot('above', (-15, -40, 40))
    try:
        cuts = design.analyses.sectionAnalyses
        cut = cuts.add(cuts.createInput(design.rootComponent.xZConstructionPlane, 0.0))
        shot('cut', (0, 40, 6))
        cut.deleteMe()
    except Exception:
        made.append(traceback.format_exc())
    return made


def new_part():
    """A fresh plate with the hole kinds of fusion_hole_smoke and no screws, for the dialog."""
    def make():
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        _script('fusion_hole_smoke')._part(adsk.fusion.Design.cast(app.activeProduct))
    _own(make)
    return docs()


def dialog(kind='screw', code='SSH-M', size='M3', length=16, finish='SS', stack_on=False, stack_rows=()):
    """Opens the dialog on a wrong size, so a size read from the hole is seen. It is on screen after this step ends."""
    m = _dialog()
    m.SETTINGS_DIR, m.SETTINGS_FILE = OUT, os.path.join(OUT, 'settings.json')
    m._save_settings({'system': 'metric', 'kind': kind, 'family': code, 'size': size, 'length': length, 'finish': finish,
                      'thread': True, 'stack_on': stack_on, 'stack_rows': list(stack_rows)})
    return ui.commandDefinitions.itemById(m.CMD_ID).execute()


def _case(name):
    hs = _script('fusion_hole_smoke')
    return list(hs.CASES).index(name) * hs.PITCH


def _spots(name):
    body = adsk.fusion.Design.cast(app.activeProduct).rootComponent.bRepBodies.item(0)
    return _script('fusion_hole_smoke')._spots(_dialog().fp, body, _case(name))


def spots(name):
    """Every spot of a hole and where it is on screen, for a click with the real mouse."""
    vp, out = app.activeViewport, []
    for i, (what, (_entity, p), z) in enumerate(_spots(name)):
        s = vp.viewToScreen(vp.modelToViewSpace(p))
        out.append({'n': i, 'what': what, 'z_mm': round(z * 10, 3), 'screen': (s.x, s.y)})
    return out


def pick(name, n, clear=True):
    """Puts spot n of a hole in the open dialog's Holes box without the mouse."""
    sel = _inputs().itemById('holes')
    if clear:
        sel.clearSelection()
    ok = sel.addSelection(_spots(name)[n][1][0])
    adsk.doEvents()
    return {'taken': ok, 'dialog': read()}


def pick_screw():
    """Picks the head of the first placed screw."""
    sel = _inputs().itemById('holes')
    sel.clearSelection()
    for occ in adsk.fusion.Design.cast(app.activeProduct).rootComponent.occurrences:
        for f in occ.bRepBodies.item(0).faces if occ.bRepBodies.count else ():
            if f.geometry.surfaceType == adsk.core.SurfaceTypes.CylinderSurfaceType and sel.addSelection(f):
                adsk.doEvents()
                return {'picked': occ.name, 'dialog': read()}
    return 'no screw'


def set_flip(on):
    _inputs().itemById('flip').value = on
    adsk.doEvents()
    return read()


def read():
    """What the dialog says now. 'reread' is what it says when asked again, to see that every pick was noticed."""
    m, inputs = _dialog(), _inputs()

    def words():
        out = {k: inputs.itemById(k).text for k in ('holeinfo', 'warn', 'pn', 'desc')}
        out.update({k: (inputs.itemById(k).selectedItem.name if inputs.itemById(k).selectedItem else None)
                    for k in ('kind', 'family', 'size', 'finish')})
        out['picks'] = inputs.itemById('holes').selectionCount
        return out
    now = words()
    m._hole_note(inputs)
    again = words()
    return {'now': now, 'reread': 'same' if again == now else again}


def insert():
    return _dialog()._last['cmd'].doExecute(True)


def cancel():
    return ui.commandDefinitions.itemById('SelectCommand').execute()


def placed():
    root = adsk.fusion.Design.cast(app.activeProduct).rootComponent
    return {'joints': root.joints.count, 'parts': [
        {'number': o.component.partNumber, 'description': o.component.description,
         'at_mm': [round(v * 10, 3) for v in o.transform2.translation.asArray()],
         'up': round(o.transform2.getCell(2, 2), 3)} for o in root.occurrences]}


def close_mine():
    """Closes, unsaved, only the scratch designs this file opened."""
    for d in KEEP['docs']:
        if d.isValid and not d.isSaved:
            d.close(False)
    KEEP['docs'] = []
    return docs()


def step(name, *args, **kw):
    try:
        res = globals()[name](*args, **kw)
    except Exception:
        res = {'ERROR': traceback.format_exc()}
    text = json.dumps(res, indent=1, default=str)
    with open(os.path.join(OUT, name + '.json'), 'a', encoding='utf-8') as f:
        f.write('%s %s\n%s\n' % (args, kw, text))
    print(text)
    return text


class _Tick(adsk.core.CustomEventHandler):
    def notify(self, args):
        todo = KEEP['play']
        if todo['steps']:
            name, *rest = todo['steps'].pop(0)
            text = '%s %s\n%s' % (name, rest, step(name, *rest))
        elif not todo['done']:
            todo['done'], text = True, 'END'
        else:
            return
        with open(todo['log'], 'a', encoding='utf-8') as f:
            f.write(text + '\n')


def play(name, steps, every=2.0):
    """Runs the steps one by one from Fusion's own event loop, `every` seconds apart, dialog open or not."""
    if KEEP.get('play') and not KEEP['play']['done']:
        raise RuntimeError('the last list is still running')
    app.unregisterCustomEvent('srfLookTick')
    KEEP['play'] = {'steps': list(steps), 'done': False, 'log': os.path.join(OUT, name + '.log')}
    KEEP['tick'] = _Tick()
    app.registerCustomEvent('srfLookTick').add(KEEP['tick'])

    def beat(count):
        for _ in range(count):
            time.sleep(every)
            app.fireCustomEvent('srfLookTick')
    threading.Thread(target=beat, args=(len(steps) + 1,), daemon=True).start()
