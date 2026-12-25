"""The shop files Fusion writes itself, from the open design in the same read as the STEP and the F3D (ADR-311).

A cut file is Fusion's own DXF: of the flat pattern of a sheet metal part, or of one face of a plate that is cut square
through, which is the whole part. Any other shape gets none by itself, because one outline would leave something out: there
the engineer draws a sketch named "Cut file" in the model, and Fusion writes that one. A print file is Fusion's own 3MF,
never sliced. A plate needs a sketch for it, so the add-in runs this inside `dropped`: nothing stays in the design.
"""
import os

from fusion_read import _dot, _flat_pattern, _items, _visible_bodies, _xyz

OWN_SKETCH = 'Cut file'      # the engineer's own pick of what the machine cuts, by the sketch's name in Fusion
CMD_ID = 'srDrawingShopFiles'
_handlers = []          # the running command's event handlers, kept alive
CLOSE = 1e-5        # how near two areas or volumes must be to count as equal


class NotMade(Exception):
    """This design has no such file; the message says why, for the engineer."""


def not_made(why):
    """The answer of export_shop when it could not run at all."""
    return {role: {'why': why} for role in ('dxf', 'print_3mf')}


def export_shop(design, folder, name):
    """{'dxf': ..., 'print_3mf': ...}, each {'path', 'from'} or {'why'}. Both are tried: how the part is made is only
    settled later, in the drawing editor."""
    from srdp_lifecycle.shopfiles import ENDINGS
    out = {}
    for role, make in (('dxf', cut_file), ('print_3mf', print_file)):
        path = os.path.join(folder, name + ENDINGS[role])
        try:
            made_from = make(design, path)
            out[role] = {'path': path, 'from': made_from} if os.path.isfile(path) else {
                'why': 'Fusion wrote no file'}
        except NotMade as e:
            out[role] = {'why': str(e)}
        except Exception as e:  # noqa: BLE001 - said in the Save to vault window; the drawing is still made
            out[role] = {'why': 'Fusion could not write it (%s)' % ((str(e).strip().splitlines() or [type(e).__name__])[0])}
    return out


def _solids(root):
    return [root.bRepBodies.item(i) for i in _visible_bodies(root) if root.bRepBodies.item(i).isSolid]


def _write(design, options):
    if not design.exportManager.execute(options):
        raise RuntimeError('the export was refused')


def cut_file(design, path):
    root = design.rootComponent
    own = own_sketch(root)
    if own is not None:
        _sketch_dxf(design, own, path)
        return 'the sketch "%s" in the model' % OWN_SKETCH
    solids = _solids(root)
    if len(solids) != 1:
        raise NotMade('the design shows %d solid bodies, and a cut file is of one' % len(solids))
    flat = _flat_pattern(root)
    if flat:
        _write(design, design.exportManager.createDXFFlatPatternExportOptions(path, flat))
        return "Fusion's flat pattern"
    face = plate_face(solids[0])
    if face is None:
        raise NotMade('the model has no flat pattern. In Fusion, click Create Flat Pattern on the Sheet Metal tab, save, '
                      'then click Rebuild' if getattr(solids[0], 'isSheetMetal', False) else
                      'the part is not a plate cut square through (a countersink, a pocket or an engraving takes metal '
                      'away), so one outline would leave something out. In Fusion, draw a sketch on the face, project what '
                      'the machine has to cut or engrave, name the sketch "%s", then click Rebuild' % OWN_SKETCH)
    _face_dxf(design, root, face, path)
    return "the plate's outline in Fusion"


def own_sketch(root):
    """The sketch the engineer named "Cut file", or None. It is part of the model, so it goes with the model's version."""
    import adsk.fusion
    named = [s for s in _items(root.sketches) if s.name.strip().lower() == OWN_SKETCH.lower()]
    if len(named) > 1:
        raise NotMade('%d sketches are named "%s". Keep that name on one, then click Rebuild' % (len(named), OWN_SKETCH))
    states = adsk.fusion.FeatureHealthStates
    if named and named[0].healthState in (states.WarningFeatureHealthState, states.ErrorFeatureHealthState):
        raise NotMade('the sketch "%s" lost its link to the model (Fusion marks it yellow or red). Fix it, then click Rebuild'
                      % OWN_SKETCH)
    return named[0] if named else None


def plate_face(body):
    """A face whose outline is the whole part, or None: a flat face with an equal one opposite, and all the metal straight
    between the two. A countersink, a pocket or a chamfer takes metal away, so such a part has none. Of the two it is always
    the one seen from the top, the front or the right: from the other side the outline is mirrored, which is the same part
    turned over but puts the other side of the sheet up."""
    flats = sorted(((float(f.area), f, _xyz(f.geometry.origin), _xyz(f.geometry.normal)) for f in _items(body.faces)
                    if str(f.geometry.objectType).endswith('::Plane')), key=lambda f: -f[0])
    volume = float(body.volume)
    for at, (area, face, origin, normal) in enumerate(flats):
        for other_area, other, there, facing in flats[at + 1:]:
            if other_area < area * (1.0 - CLOSE):
                break
            between = abs(_dot([b - a for a, b in zip(origin, there)], normal))
            if abs(abs(_dot(normal, facing)) - 1.0) < CLOSE and abs(area * between - volume) <= CLOSE * volume:
                axis = max((2, 1, 0), key=lambda k: abs(normal[k]))
                ahead = origin[axis] > there[axis]
                return face if ahead != (axis == 1) else other      # the front is the side with the smaller Y
    return None


def _face_dxf(design, root, face, path):
    sketch = root.sketches.addWithoutEdges(face)
    sketch.project2([face], False)
    _sketch_dxf(design, sketch, path)


def _sketch_dxf(design, sketch, path):
    options = design.exportManager.createDXFSketchExportOptions(path, sketch)
    options.isPointsExported = False        # a laser would mark every sketch point
    options.isConstructionExported = False
    _write(design, options)


def dropped(ui, work, done):
    """Run work() inside a command of our own that then says it failed: Fusion takes back all it did, the "changed" mark of a
    just saved design too. A transaction taken back keeps that mark (tried in work Fusion 2026-12-25, `dev/shop_mark_trial.py`).
    Nobody sees the command: it has no button, no window and no message. done(what work() gave) runs once it has closed, or
    done(None) when Fusion closed it before it ran."""
    import adsk.core
    old = ui.commandDefinitions.itemById(CMD_ID)
    if old:
        old.deleteMe()
    del _handlers[:]
    got = []

    def on(event, base, run):
        class Handler(base):
            def notify(self, args):
                run(args)
        handler = Handler()
        event.add(handler)
        _handlers.append(handler)

    def execute(args):
        args.executeFailed = True
        args.executeFailedMessage = ''
        got.append(work())

    def created(args):
        args.command.isRepeatable = False
        on(args.command.execute, adsk.core.CommandEventHandler, execute)
        on(args.command.destroy, adsk.core.CommandEventHandler, lambda _args: done(got[0] if got else None))
    definition = ui.commandDefinitions.addButtonDefinition(CMD_ID, 'SR Drawing shop files', '')
    on(definition.commandCreated, adsk.core.CommandCreatedEventHandler, created)
    if not definition.execute():
        done(None)


def print_file(design, path):
    import adsk.fusion
    root = design.rootComponent
    solids = _solids(root)
    if not solids:
        raise NotMade('the design shows no solid body')
    if len(solids) > 1 and len(solids) != root.bRepBodies.count:
        raise NotMade('the design holds hidden bodies beside the %d that are shown. Delete the ones that are not the part, '
                      'then click Rebuild' % len(solids))
    options = design.exportManager.createC3MFExportOptions(solids[0] if len(solids) == 1 else root, path)
    options.sendToPrintUtility = False
    options.isOneFilePerBody = False
    options.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementHigh
    _write(design, options)
    return "Fusion's 3MF of the model"
