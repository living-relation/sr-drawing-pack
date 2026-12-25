"""SR Export: one toolbar button, a checkbox per file type, a remembered folder. Files overwrite in place."""
import os
import sys
import traceback

import adsk.core
import adsk.fusion

_HERE = os.path.dirname(os.path.abspath(__file__))


def _own_common(here):
    """Use this add-in's own sr_fusion_common. Fusion runs every SR add-in in one Python, and each ships its own copy
    of that package (its settings folder differs), so the first copy imported would win for all of them. Put this
    folder first and drop a copy another add-in loaded; modules that already imported keep theirs."""
    while here in sys.path:
        sys.path.remove(here)
    sys.path.insert(0, here)
    mine = os.path.join(os.path.normcase(os.path.abspath(here)), 'sr_fusion_common')
    for name in [n for n in sys.modules if n == 'sr_fusion_common' or n.startswith('sr_fusion_common.')]:
        path = os.path.normcase(os.path.abspath(getattr(sys.modules[name], '__file__', '') or ''))
        if not path.startswith(mine):
            del sys.modules[name]


_own_common(_HERE)
from sr_fusion_common import settings, panels  # noqa: E402
from . import export_core as core  # noqa: E402
from . import export_ops as ops  # noqa: E402
from .lost_parts import lost_message, lost_parts  # noqa: E402

CMD_ID = 'srExportCmd'
SETTINGS = 'export'
_handlers = []


def _ui():
    return adsk.core.Application.get().userInterface


class _Created(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            app = adsk.core.Application.get()
            design = adsk.fusion.Design.cast(app.activeProduct)
            cmd = args.command
            cmd.setDialogInitialSize(420, 420)
            inputs = cmd.commandInputs
            s = settings.load(SETTINGS, core.DEFAULTS)
            base = s.get('base_name') or (app.activeDocument.name if app.activeDocument else 'export')
            inputs.addStringValueInput('base', 'File name', core.safe_name(base))
            inputs.addStringValueInput('folder', 'Folder', s.get('folder') or os.path.expanduser('~'))
            inputs.addBoolValueInput('browse', 'Choose folder...', False, '', False)
            grp = inputs.addGroupCommandInput('types', 'File types').children
            for k, label, _ in core.FORMATS:
                grp.addBoolValueInput('t_' + k, label, True, '', k in s.get('checked', []))
            inputs.addBoolValueInput('sidecar', 'BOM JSON next to STEP (assemblies only)', True, '', bool(s.get('sidecar', True)))
            inputs.addBoolValueInput('thumbs', 'Part thumbnails (isolates each part briefly)', True, '',
                                     bool(s.get('thumbnails', False)))
            sel = inputs.addSelectionInput('target', 'Component (optional)', 'Leave empty to export the whole design')
            sel.addSelectionFilter('Occurrences')
            sel.setSelectionLimits(0, 1)
            dsel = inputs.addSelectionInput('dxfsrc', 'DXF source', 'A sketch or a flat face (only for DXF)')
            dsel.addSelectionFilter('Sketches')
            dsel.addSelectionFilter('PlanarFaces')
            dsel.setSelectionLimits(0, 1)
            inputs.addTextBoxCommandInput('note', '', 'IGES and SAT may be blocked on non-commercial Fusion plans; '
                                          'the result list says so if they are.', 2, True)
            for h, ev in ((_Changed(), cmd.inputChanged), (_Execute(), cmd.execute)):
                ev.add(h)
                _handlers.append(h)
            if design is None:
                _ui().messageBox('Open a design first.')
        except Exception:
            _ui().messageBox('SR Export failed to open:\n' + traceback.format_exc())


class _Changed(adsk.core.InputChangedEventHandler):
    def notify(self, args):
        try:
            if args.input.id != 'browse':
                return
            inputs = args.inputs
            dlg = _ui().createFolderDialog()
            dlg.title = 'Export folder'
            cur = inputs.itemById('folder').value
            if cur and os.path.isdir(cur):
                dlg.initialDirectory = cur
            if dlg.showDialog() == adsk.core.DialogResults.DialogOK:
                inputs.itemById('folder').value = dlg.folder
            args.input.value = False
        except Exception:
            _ui().messageBox(traceback.format_exc())


class _Execute(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            app = adsk.core.Application.get()
            design = adsk.fusion.Design.cast(app.activeProduct)
            inputs = args.command.commandInputs
            folder = inputs.itemById('folder').value.strip()
            base = inputs.itemById('base').value
            keys = [k for k in core.FORMAT_KEYS if inputs.itemById('t_' + k).value]
            if not folder:
                _ui().messageBox('Pick a folder first.')
                return
            occ = comp = None
            t = inputs.itemById('target')
            if t.selectionCount:
                occ = adsk.fusion.Occurrence.cast(t.selection(0).entity)
                comp = occ.component
            d = inputs.itemById('dxfsrc')
            dxf_ent = d.selection(0).entity if d.selectionCount else None
            side = inputs.itemById('sidecar').value
            thumbs = inputs.itemById('thumbs').value
            lost = lost_message(lost_parts(comp or design.rootComponent), 'SR Export')
            side = side and not lost        # Fusion cannot list the parts of such a design, so no BOM (ADR-292)
            res = ops.export(design, keys, folder, base, comp, occ, dxf_ent, sidecar=side, thumbnails=thumbs)
            settings.save(SETTINGS, {'folder': folder, 'checked': keys, 'base_name': '', 'sidecar': inputs.itemById('sidecar').value,
                                     'thumbnails': thumbs})
            _ui().messageBox(core.summarize(res) + ('\n\nNo BOM was written. ' + lost if lost else ''), 'SR Export')
        except Exception:
            _ui().messageBox('SR Export failed:\n' + traceback.format_exc())


def run(context):
    try:
        ui = _ui()
        _remove_ui(ui)  # old buttons first: a button left behind points at a deleted command and does nothing
        cd = ui.commandDefinitions.addButtonDefinition(CMD_ID, 'SR Export', 'Export checked file types to one folder',
                                                       os.path.join(_HERE, 'resources', 'icon'))
        h = _Created()
        cd.commandCreated.add(h)
        _handlers.append(h)
        panels.add_command(ui, cd, CMD_ID)
    except Exception:
        _ui().messageBox('SR Export run failed:\n' + traceback.format_exc())


def _remove_ui(ui):
    panels.remove_command(ui, CMD_ID)
    cd = ui.commandDefinitions.itemById(CMD_ID)
    if cd:
        cd.deleteMe()


def stop(context):
    try:
        _remove_ui(_ui())
        _handlers.clear()
    except Exception:
        pass
