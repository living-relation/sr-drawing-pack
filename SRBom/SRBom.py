"""SR BOM: count parts, edit fields by hand, write them back, export CSV/Excel + a report."""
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
from sr_fusion_common.names import safe_name  # noqa: E402
from . import bom_core as core  # noqa: E402
from . import bom_ops as ops  # noqa: E402

CMD_ID = 'srBomCmd'
SETTINGS = 'bom'
_handlers = []
_state = {'rows': [], 'tree': [], 'linked': set(), 'gen': 0}
_last = {}  # the open command (live tests drive the dialog through it)


def _ui():
    return adsk.core.Application.get().userInterface


def _cell(table, r, k):
    if table is None:
        return None
    return table.commandInputs.itemById('c%d_%d_%s' % (_state['gen'], r, k))


def _root_inputs(args):
    """The command's top-level inputs. args.inputs is only the changed input's own collection, so for the
    column check boxes (inside the Columns group) it has no 'bom' table: that was the AttributeError."""
    try:
        return args.firingEvent.sender.commandInputs
    except Exception:
        return args.inputs


def _columns(inputs):
    return core.pick_columns([k for k in core.KEYS if inputs.itemById('col_' + k).value])


def _style(inputs):
    name = inputs.itemById('style').selectedItem.name
    return next(k for k, n in core.STYLES if n == name)


def _build_table(inputs, rows, cols):
    """(Re)build the BOM grid."""
    _state['gen'] += 1
    g = _state['gen']
    widths = {'item': 1, 'qty': 1, 'part_number': 3, 'description': 4, 'mfr_pn': 2, 'material': 3}
    ratio = ':'.join(str(widths[k]) for k in cols)
    # Rebuild in place. A table deleted and re-added while the dialog is open stays hidden (seen live in
    # Fusion), so the column check boxes looked like they did nothing.
    table = inputs.itemById('bom')
    if table is None:
        table = inputs.addTableCommandInput('bom', 'BOM', len(widths), ratio)
        table.maximumVisibleRows = 15
    while table.rowCount > 0:
        table.deleteRow(0)
    table.columnRatio = ratio
    ci = table.commandInputs
    for c, k in enumerate(cols):
        table.addCommandInput(ci.addTextBoxCommandInput('h%d_%d' % (g, c), '', '<b>%s</b>' % core.HEADERS[k], 1, True), 0, c)
    for r, row in enumerate(rows):
        for c, k in enumerate(cols):
            iid = 'c%d_%d_%s' % (g, r, k)
            if k in core.EDITABLE:
                inp = ci.addStringValueInput(iid, '', str(row.get(k, '')))
            else:
                val = str(row.get(k, ''))
                if k == 'item' and row.get('level'):
                    val = '&nbsp;' * 2 * row['level'] + val
                inp = ci.addTextBoxCommandInput(iid, '', val, 1, True)
            table.addCommandInput(inp, r + 1, c)
    return table


def _read_table(inputs):
    table = inputs.itemById('bom')
    if table is None:
        return _state['rows']
    for r, row in enumerate(_state['rows']):
        for k in core.EDITABLE:
            c = _cell(table, r, k)
            if c:
                row[k] = c.value.strip()
    return _state['rows']



def _refresh(inputs, new_rows=False):
    """Rebuild rows for the chosen style (keeping typed edits) and redraw the grid."""
    if new_rows:
        merged = core.merge_edits(_read_table(inputs))
        _state['rows'] = core.spread_edits(ops.rules().build_rows(_state['tree'], _style(inputs)), merged)
        for r in _state['rows']:
            m = next((x for x in merged if x.get('id') == r['id']), None)
            if m:
                r['_orig'] = dict(m['_orig'])
    rows = _state['rows']
    pieces = sum(r['qty'] for r in rows if r.get('top'))
    lacks = [what for _row, what in ops.rules().missing(rows)]
    text = '%d rows, %d top-level pieces' % (len(rows), pieces)
    for what in ('part number', 'description'):
        if what in lacks:
            text += ' &nbsp; <b>%d without a %s</b>' % (lacks.count(what), what)
    inputs.itemById('count').formattedText = text
    _build_table(inputs, rows, _columns(inputs))


class _Created(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            app = adsk.core.Application.get()
            design = adsk.fusion.Design.cast(app.activeProduct)
            if design is None:
                _ui().messageBox('Open a design first.')
                return
            gone = ops.lost(design)
            if gone:
                _ui().messageBox(gone, 'SR BOM')
                return
            cmd = args.command
            _last['cmd'] = cmd
            cmd.setDialogInitialSize(900, 600)
            cmd.okButtonText = 'Apply + export'
            inputs = cmd.commandInputs
            s = settings.load(SETTINGS, core.DEFAULTS)
            inputs.addStringValueInput('folder', 'Output folder', s.get('folder') or os.path.expanduser('~'))
            inputs.addBoolValueInput('browse', 'Choose folder...', False, '', False)
            inputs.addBoolValueInput('csv', 'Export CSV', True, '', True)
            inputs.addBoolValueInput('xlsx', 'Export Excel (.xlsx)', True, '', True)
            dd = inputs.addDropDownCommandInput('style', 'BOM style', adsk.core.DropDownStyles.TextListDropDownStyle)
            for k, n in core.STYLES:
                dd.listItems.add(n, k == s.get('style', 'top'))
            cols = core.pick_columns(s.get('shown_columns'))
            grp = inputs.addGroupCommandInput('cols', 'Columns')
            grp.isExpanded = False
            for k, head in core.COLUMNS:
                grp.children.addBoolValueInput('col_' + k, head, True, '', k in cols)
            _state.update(ops.read(design))
            _state['rows'] = ops.rules().build_rows(_state['tree'], _style(inputs))
            inputs.addTextBoxCommandInput('count', 'Part count', '', 1, True)
            _refresh(inputs)
            inputs.addTextBoxCommandInput('note', '', 'What you change in the table is written to the parts in '
                                          'the model.', 1, True)
            for h, ev in ((_Changed(), cmd.inputChanged), (_Execute(), cmd.execute)):
                ev.add(h)
                _handlers.append(h)
        except ops.NoRules as e:
            _ui().messageBox(str(e), 'SR BOM')
        except Exception:
            _ui().messageBox('SR BOM failed to open:\n' + traceback.format_exc())


class _Changed(adsk.core.InputChangedEventHandler):
    def notify(self, args):
        try:
            inp, inputs = args.input, _root_inputs(args)
            if inp.id == 'style' or inp.id.startswith('col_'):
                _read_table(inputs)
                _refresh(inputs, new_rows=inp.id == 'style')
            elif inp.id == 'browse' and inp.value:
                inp.value = False
                dlg = _ui().createFolderDialog()
                dlg.title = 'BOM output folder'
                if dlg.showDialog() == adsk.core.DialogResults.DialogOK:
                    inputs.itemById('folder').value = dlg.folder
        except Exception:
            _ui().messageBox(traceback.format_exc())


class _Execute(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            app = adsk.core.Application.get()
            design = adsk.fusion.Design.cast(app.activeProduct)
            inputs = args.command.commandInputs
            folder = inputs.itemById('folder').value.strip()
            rows = _read_table(inputs)
            blocked = ops.apply_rows(design, rows, _state['linked'])
            style, cols = _style(inputs), _columns(inputs)
            typed = core.merge_edits(rows)
            now = ops.read(design)          # what Fusion actually holds now
            rows = ops.rules().build_rows(now['tree'], style)
            for r in rows:  # keep typed text for fields Fusion refused
                old = core.edits(next((t for t in typed if t.get('id') == r['id']), {}))
                if r['part_number'] or r['mfr_pn']:         # one number: it shows in the column it belongs to
                    old = {k: v for k, v in old.items() if k not in ('part_number', 'mfr_pn')}
                r.update((k, v) for k, v in old.items() if not r[k])
            lacks = ops.rules().missing(rows)
            out = run_exports(folder, app.activeDocument.name, rows, blocked, inputs.itemById('csv').value,
                              inputs.itemById('xlsx').value, cols, lacks, now['checks'])
            settings.save(SETTINGS, {'folder': folder, 'style': style, 'shown_columns': cols})
            said = ''.join('\n\n' + line for line in core.not_written(blocked) + now['checks'][:5])
            _ui().messageBox('Written: %s\nBlocked: %d   Still empty: %d   Checks: %d\nDetails in the report file.%s'
                             % (', '.join(os.path.basename(p) for p in out), len(blocked), len(lacks), len(now['checks']), said),
                             'SR BOM')
        except ops.NoRules as e:
            _ui().messageBox(str(e), 'SR BOM')
        except Exception:
            _ui().messageBox('SR BOM failed:\n' + traceback.format_exc())


def run_exports(folder, doc_name, rows, blocked, csv=True, xlsx=True, columns=None, missing=(), checks=()):
    os.makedirs(folder, exist_ok=True)
    shown = ops.rules().shown(rows)
    base = os.path.join(folder, safe_name(doc_name) + '_BOM')
    out = []
    if csv:
        with open(base + '.csv', 'w', encoding='utf-8', newline='') as f:
            f.write(core.to_csv(shown, columns))
        out.append(base + '.csv')
    if xlsx:
        out.append(core.write_xlsx(base + '.xlsx', shown, columns=columns))
    with open(base + '_report.txt', 'w', encoding='utf-8') as f:
        f.write(core.report(rows, blocked, missing, checks))
    out.append(base + '_report.txt')
    return out


def run(context):
    try:
        ui = _ui()
        _remove_ui(ui)  # old buttons first: a button left behind points at a deleted command and does nothing
        cd = ui.commandDefinitions.addButtonDefinition(CMD_ID, 'SR BOM', 'Count parts, fill properties, export BOM',
                                                       os.path.join(_HERE, 'resources', 'icon'))
        h = _Created()
        cd.commandCreated.add(h)
        _handlers.append(h)
        panels.add_command(ui, cd, CMD_ID)
    except Exception:
        _ui().messageBox('SR BOM run failed:\n' + traceback.format_exc())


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
