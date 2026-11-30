"""Fusion buttons for lifecycle steps 2, 3 and 6 (docs/SPEC.md): Get part numbers, Make drawing, Save to vault.

The rules live in srdp_lifecycle (plain Python, unit-tested); this file only builds the dialogs and passes the
user's picks on. Nothing here sleeps or polls. Every result is shown in one message box at the end.
"""
import getpass
import os
import traceback

from sr_fusion_common import panels, settings
from srdp_lifecycle import flow, package, part_numbers, preflight, vault_client

TITLE = 'SR Drawing Pack'
HERE = os.path.dirname(os.path.abspath(__file__))
ICONS = os.path.join(HERE, 'resources')
LIFECYCLE = 'lifecycle'
LIFECYCLE_DEFAULTS = {'out_folder': '', 'srexport_dir': '', 'render_mode': 'Exact Lines', 'last_handover': '',
                      'package_folder': ''}
RENDER_MODES = ('Exact Lines', 'Quick Look')                # ADR-052
PICKS = list(part_numbers.KINDS) + ['Bought', 'Customer']
CMDS = (
    ('srGetPartNumbersCmd', 'Get part numbers', 'Take vault part numbers for made components with a blank number',
     'part_numbers'),
    ('srMakeDrawingCmd', 'Make drawing', 'Check the design, export STEP + bom.json and write the hand-over record',
     'make_drawing'),
    ('srSaveToVaultCmd', 'Save to vault', 'Pick outputs, attach maker files and build the vault package',
     'save_vault'),
)

_handlers = []
_state = {}


# ---- helpers (no Fusion import at module level) ---------------------------------------------------------

def _app():
    import adsk.core
    return adsk.core.Application.get()


def _message(text):
    _app().userInterface.messageBox(text, TITLE)


def _design():
    import adsk.fusion
    return adsk.fusion.Design.cast(_app().activeProduct)


def _cfg():
    return settings.load(LIFECYCLE, LIFECYCLE_DEFAULTS)


def _vault():
    cfg = settings.load(vault_client.SETTINGS_NAME, vault_client.DEFAULTS)
    return cfg, vault_client.from_settings(cfg, settings.settings_dir())


def _vault_note(cfg):
    mode = cfg.get('mode')
    if mode == 'fake':
        return 'Vault: TEST vault on this PC (numbers are not real). Settings: vault.json'
    if mode == 'http' and cfg.get('url'):
        return 'Vault: %s' % cfg['url']
    return 'Vault: not set up, so no numbers can be taken (set it in vault.json in %s)' % settings.settings_dir()


def _out_folder(cfg):
    return cfg.get('out_folder') or os.path.join(os.path.expanduser('~'), 'SR Drawing Pack')


def _pick_of(rec):
    c = part_numbers.classify(rec)
    return c['kind'] if c['source'] == 'made' else c['source'].capitalize()


def _source_kind(pick):
    return ('made', pick) if pick in part_numbers.KINDS else (pick.lower(), '')


# ---- Get part numbers -----------------------------------------------------------------------------------

def _numbers_created(cmd):
    import adsk.core
    design = _design()
    inputs = cmd.commandInputs
    if design is None:
        inputs.addTextBoxCommandInput('note', '', 'Open a design first.', 1, True)
        return
    from lifecycle_fusion import component_records
    records = component_records(design)
    rows = [r for r in records if part_numbers.classify(r)['blank']]
    _state['rows'] = rows
    cfg, _client = _vault()
    inputs.addTextBoxCommandInput('note', '', '%s<br>%d components have no part number. Pick what each one is; '
                                  'made ones get the next vault number.' % (_vault_note(cfg), len(rows)), 3, True)
    if cfg.get('mode') == 'http':
        inputs.addStringValueInput('user', 'Vault user', getpass.getuser())
        pw = inputs.addStringValueInput('password', 'Vault password', '')
        pw.isPassword = True
    if not rows:
        return
    table = inputs.addTableCommandInput('rows', 'Components', 2, '3:2')
    table.maximumVisibleRows = 12
    sub = table.commandInputs
    for i, rec in enumerate(rows):
        label = rec['name'] + ('  (linked)' if rec.get('is_linked') else '')
        name_in = sub.addStringValueInput('n%d' % i, '', label)
        name_in.isReadOnly = True
        dd = sub.addDropDownCommandInput('k%d' % i, '', adsk.core.DropDownStyles.TextListDropDownStyle)
        current = _pick_of(rec)
        for pick in PICKS:
            dd.listItems.add(pick, pick == current)
        table.addCommandInput(name_in, i, 0)
        table.addCommandInput(dd, i, 1)


def _numbers_execute(cmd):
    from lifecycle_fusion import component_records, components_by_id, save_choice, write_numbers
    design = _design()
    if design is None:
        return
    inputs = cmd.commandInputs
    rows = _state.get('rows') or []
    comps = components_by_id(design)
    changed = 0
    for i, rec in enumerate(rows):
        dd = inputs.itemById('k%d' % i)
        pick = dd.selectedItem.name if dd and dd.selectedItem else _pick_of(rec)
        if pick != _pick_of(rec) and rec['id'] in comps:
            source, kind = _source_kind(pick)
            save_choice(comps[rec['id']], source, kind)
            changed += 1
    cfg, client = _vault()
    try:
        if isinstance(client, vault_client.HttpVault):
            client.login(inputs.itemById('user').value, inputs.itemById('password').value)
        result = flow.get_part_numbers(component_records(design), client, getpass.getuser(),
                                       lambda numbers: write_numbers(design, numbers))
    except vault_client.VaultError as e:
        _message('No part numbers were written.\n\n%s\n\nThe drawing stays DRAFT until numbers are taken.' % e)
        return
    lines = ['%d choices saved, %d numbers written.' % (changed, len(result['numbers']))]
    names = {r['id']: r['name'] for r in component_records(design)}
    lines += ['  %s  %s' % (n, names.get(cid, cid)) for cid, n in result['numbers'].items()]
    if result['problems']:
        lines += ['', 'Not numbered:'] + ['  %s: %s' % p for p in result['problems']]
    _message('\n'.join(lines))


# ---- Make drawing ---------------------------------------------------------------------------------------

def _make_created(cmd):
    import adsk.core
    design = _design()
    inputs = cmd.commandInputs
    if design is None:
        inputs.addTextBoxCommandInput('note', '', 'Open a design first.', 1, True)
        return
    from lifecycle_fusion import component_records
    problems = preflight.check(component_records(design))
    _state['problems'] = problems
    cfg = _cfg()
    inputs.addTextBoxCommandInput('pre', 'Pre-flight', preflight.summary(problems).replace('\n', '<br>'), 8, True)
    inputs.addStringValueInput('out', 'Output folder', _out_folder(cfg))
    inputs.addBoolValueInput('browse_out', 'Choose folder...', False, '', False)
    dd = inputs.addDropDownCommandInput('mode', 'Render mode', adsk.core.DropDownStyles.TextListDropDownStyle)
    for m in RENDER_MODES:
        dd.listItems.add(m, m == cfg.get('render_mode'))
    if problems:
        inputs.addBoolValueInput('anyway', 'Make it anyway (stays DRAFT if numbers are missing)', True, '', False)


def _make_execute(cmd):
    from lifecycle_fusion import component_records, export_step, find_srexport, srexport_candidates, write_sidecar
    inputs = cmd.commandInputs
    design = _design()
    if design is None:
        return
    if _state.get('problems') and not (inputs.itemById('anyway') and inputs.itemById('anyway').value):
        _message('Fix the pre-flight list first, or tick "Make it anyway".')
        return
    cfg = _cfg()
    srexport = find_srexport(srexport_candidates(HERE, cfg.get('srexport_dir')))
    if not srexport:
        _message('sr-export was not found, so bom.json cannot be written. Install the SR Export add-in beside this '
                 'one, or set "srexport_dir" in lifecycle.json in %s.' % settings.settings_dir())
        return
    out = inputs.itemById('out').value.strip() or _out_folder(cfg)
    mode = inputs.itemById('mode').selectedItem.name
    result = flow.make_drawing(component_records(design), out, lambda p: export_step(design, p),
                               lambda step: write_sidecar(design, step, srexport), render_mode=mode)
    settings.save(LIFECYCLE, dict(cfg, out_folder=out, render_mode=mode, last_handover=result['handover_path']))
    h = result['handover']
    lines = ['Made in %s:' % result['folder'], '  ' + os.path.basename(result['step']),
             '  ' + os.path.basename(result['bom_json']), '  ' + os.path.basename(result['handover_path']), '',
             'Status: %s%s' % (h['status'].upper(), ' (%s)' % '; '.join(h['draft_reasons']) if h['draft_reasons'] else ''),
             'STEP: %s, fingerprint %s...' % (h['step_protocol'] or 'schema not stated', h['step_sha256'][:12]),
             'Children: %d BOM rows' % len(h['children'])]
    if h['step_protocol'] != 'AP242':
        lines.append('Note: Fusion wrote %s, not AP242.' % (h['step_protocol'] or 'an unknown STEP schema'))
    _message('\n'.join(lines))


def _make_changed(args):
    import adsk.core
    if args.input.id != 'browse_out':
        return
    dlg = _app().userInterface.createFolderDialog()
    dlg.title = 'Output folder'
    if dlg.showDialog() == adsk.core.DialogResults.DialogOK:
        args.input.parentCommand.commandInputs.itemById('out').value = dlg.folder
    args.input.value = False


# ---- Save to vault --------------------------------------------------------------------------------------

def _set_ticks(inputs, part_type):
    wanted = package.default_outputs(part_type)
    for role in package.CHECKLIST_ROLES:
        box = inputs.itemById('out_' + role)
        if box:
            box.value = role in wanted


def _save_created(cmd):
    import adsk.core
    inputs = cmd.commandInputs
    cfg = _cfg()
    vcfg, _client = _vault()
    inputs.addTextBoxCommandInput('note', '', _vault_note(vcfg), 2, True)
    inputs.addStringValueInput('handover', 'Hand-over file', cfg.get('last_handover') or '')
    inputs.addBoolValueInput('browse_handover', 'Choose hand-over file...', False, '', False)
    kind = ''
    try:
        from srdp_lifecycle import handover
        kind = handover.load(cfg.get('last_handover'))['kind'] if cfg.get('last_handover') else ''
    except (OSError, ValueError, KeyError):
        kind = ''
    dd = inputs.addDropDownCommandInput('ptype', 'Part type', adsk.core.DropDownStyles.TextListDropDownStyle)
    first = package.default_part_type(kind)
    for t in package.PART_TYPES:
        dd.listItems.add(t, t == first)
    group = inputs.addGroupCommandInput('outputs', 'Outputs')
    for role in package.CHECKLIST_ROLES:
        group.children.addBoolValueInput('out_' + role, package.ROLE_LABELS[role], True, '', False)
    _set_ticks(group.children, first)
    for role in package.OUTSIDE_ROLES:
        inputs.addStringValueInput('file_' + role, 'Attached %s' % package.ROLE_LABELS[role], '')
        inputs.addBoolValueInput('attach_' + role, 'Attach %s...' % package.ROLE_LABELS[role], False, '', False)
    inputs.addStringValueInput('pkg', 'Package folder',
                               cfg.get('package_folder') or os.path.join(_out_folder(cfg), 'packages'))


def _save_changed(args):
    import adsk.core
    inp = args.input
    inputs = inp.parentCommand.commandInputs
    ui = _app().userInterface
    if inp.id == 'ptype':
        _set_ticks(inputs, inp.selectedItem.name)
    elif inp.id == 'browse_handover' or inp.id.startswith('attach_'):
        dlg = ui.createFileDialog()
        role = inp.id[len('attach_'):] if inp.id.startswith('attach_') else ''
        dlg.title = 'Choose a file'
        dlg.filter = ('Hand-over (*.sparkcad.json)' if not role else
                      '%s (%s)' % (role, ';'.join('*' + e for e in package.ROLE_EXT[role])))
        if dlg.showOpen() == adsk.core.DialogResults.DialogOK:
            inputs.itemById('file_' + role if role else 'handover').value = dlg.filename
        inp.value = False


def _save_execute(cmd):
    inputs = cmd.commandInputs
    path = inputs.itemById('handover').value.strip()
    if not path or not os.path.isfile(path):
        _message('Pick the hand-over file that Make drawing wrote (<name>.sparkcad.json).')
        return
    wanted = [r for r in package.CHECKLIST_ROLES if inputs.itemById('out_' + r).value]
    attachments = {r: inputs.itemById('file_' + r).value.strip() for r in package.OUTSIDE_ROLES}
    pkg = inputs.itemById('pkg').value.strip()
    cfg = _cfg()
    _vcfg, client = _vault()
    try:
        result = flow.save_to_vault(path, wanted, attachments, pkg, client)
    except (package.PackageError, vault_client.VaultError) as e:
        _message('Nothing was saved to the vault.\n\n%s' % e)
        return
    settings.save(LIFECYCLE, dict(cfg, package_folder=pkg))
    files = '\n'.join('  %s  (%s)' % (f['name'], f['role']) for f in result['handover']['files'])
    _message('Package: %s\n%s\n\n%s' % (result['folder'], files, result['message']))


# ---- Fusion wiring --------------------------------------------------------------------------------------

STEPS = {
    'srGetPartNumbersCmd': (_numbers_created, _numbers_execute, None),
    'srMakeDrawingCmd': (_make_created, _make_execute, _make_changed),
    'srSaveToVaultCmd': (_save_created, _save_execute, _save_changed),
}


def _bind():
    import adsk.core

    class Created(adsk.core.CommandCreatedEventHandler):
        def __init__(self, cmd_id):
            super().__init__()
            self.cmd_id = cmd_id

        def notify(self, args):
            try:
                created, execute, changed = STEPS[self.cmd_id]
                cmd = args.command
                cmd.setDialogInitialSize(520, 520)
                created(cmd)
                ex = Execute(execute)
                cmd.execute.add(ex)
                _handlers.append(ex)
                if changed:
                    ch = Changed(changed)
                    cmd.inputChanged.add(ch)
                    _handlers.append(ch)
            except Exception:
                _message('%s failed to open:\n%s' % (self.cmd_id, traceback.format_exc()))

    class Execute(adsk.core.CommandEventHandler):
        def __init__(self, fn):
            super().__init__()
            self.fn = fn

        def notify(self, args):
            try:
                self.fn(args.command)
            except Exception:
                _message('Failed:\n' + traceback.format_exc())

    class Changed(adsk.core.InputChangedEventHandler):
        def __init__(self, fn):
            super().__init__()
            self.fn = fn

        def notify(self, args):
            try:
                self.fn(args)
            except Exception:
                _message('Failed:\n' + traceback.format_exc())

    return Created


def install(ui):
    """Add the three buttons to the SR Tools tab, each with its own icon. Safe to call again."""
    created_cls = _bind()
    for cmd_id, name, tip, icon in CMDS:
        old = ui.commandDefinitions.itemById(cmd_id)
        if old:
            old.deleteMe()
        cd = ui.commandDefinitions.addButtonDefinition(cmd_id, name, tip, os.path.join(ICONS, icon))
        h = created_cls(cmd_id)
        cd.commandCreated.add(h)
        _handlers.append(h)
        panels.add_command(ui, cd, cmd_id)


def stop(ui):
    for cmd_id, _name, _tip, _icon in CMDS:
        panels.remove_command(ui, cmd_id)
        cd = ui.commandDefinitions.itemById(cmd_id)
        if cd:
            cd.deleteMe()
    _handlers.clear()
    _state.clear()
