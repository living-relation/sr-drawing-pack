"""The window that opens by itself inside an SR Drawing click when a part's Fusion name breaks ADR-090 (ADR-169) or a made
part has no material (ADR-201); it has no toolbar button. The engineer approves the new names and picks the materials.
The vault number is shown and cannot be changed; only the description can. A material changed on sparkCAD's Data Card is
shown and set on approval (ADR-224); it is not picked here."""
import html

import adsk.core

from srdp_lifecycle import naming

CMD_ID = 'srDrawingRename'
PICK = 'Choose'
MORE = 'More materials...'
WRITE_S, WORDS_S = 6, 3 # what Fusion needs per part for its number and description, and for the description alone (work Fusion 2026-12-26)
SAY_FROM = 5            # parts; fewer are done before anybody wonders
_handlers = []          # the open window's event handlers, kept alive
_answer = None          # {component id: {'description', 'material'}} once approved


def ask(ui, rows, materials, done):
    """Show the window. rows: srdp_lifecycle.materials.ask_rows. materials() -> {'short', 'all'}: the names to pick
    from, read only when a part needs one. done(answer) runs once it closes: {component id: {'description',
    'material'}}, or None when not approved."""
    global _answer
    _answer = None
    rows = sorted(rows, key=lambda row: not _why(row, row['description']))       # what must be changed is on top, never out of sight
    del _handlers[:]
    old = ui.commandDefinitions.itemById(CMD_ID)
    if old:
        old.deleteMe()
    names = any(row.get('rename', True) for row in rows)
    title = 'New part from a copy' if _copied(rows) else 'Rename to match the vault' if names else \
        'Choose the material' if any(row.get('needs_material') for row in rows) else 'Material from sparkCAD'
    cd = ui.commandDefinitions.addButtonDefinition(CMD_ID, title, '')
    lists = materials() if any(row.get('needs_material') for row in rows) else {'short': [], 'all': []}
    _on(cd.commandCreated, adsk.core.CommandCreatedEventHandler, lambda args: _build(args.command, rows, lists, done))
    if not cd.execute():
        raise RuntimeError('Fusion did not open the window for file names and materials')


def _copied(rows):
    """The part number in the vault that the design in front was copied from, or '' (ADR-337)."""
    return next((row['copy_of'] for row in rows if row.get('copy_of')), '')


def _copy_words(rows):
    """What the engineer confirms about a copy (ADR-337)."""
    row = next(row for row in rows if row.get('copy_of'))
    first, taken = '<b>%s</b>' % _plain(row['copy_of']), row.get('copy_taken')
    if row.get('copy_ready'):
        return 'This file is a copy of %s and becomes a new part. Check its number and description: they go into the file\'s ' \
               'properties in Fusion and on the drawing.' % first
    return 'This file is a copy of %s. To change that part, click Not now and check it out in sparkCAD. To make a new part from it, ' \
           'type what the new part is. Number and description go into the file\'s properties in Fusion.%s' % (
               first, ' <b>%s</b>, typed there, is not free, so it gets the next number.' % _plain(taken) if taken else '')


def _on(event, base, run):
    class Handler(base):
        def notify(self, args):
            run(args)
    handler = Handler()
    event.add(handler)
    _handlers.append(handler)


def _build(cmd, rows, lists, done):
    cmd.okButtonText = 'Make new part' if _copied(rows) else 'Rename' if any(row.get('rename', True) for row in rows) else \
        'Save' if any(row.get('needs_material') for row in rows) else 'Set material'
    cmd.cancelButtonText = 'Not now'
    cmd.isExecutedWhenPreEmpted = False
    inputs = cmd.commandInputs
    if _copied(rows):
        inputs.addTextBoxCommandInput('copied', '', _copy_words(rows), 5, True)
    if len(rows) == 1:
        cmd.setDialogInitialSize(430, 420 if _copied(rows) else 330)
        _one(inputs, rows[0], lists)
    else:
        cmd.setDialogMinimumSize(760, 360)      # in screen pixels: on a scaled screen 820 cut the names off (work Fusion)
        cmd.setDialogInitialSize(1150, 520)
        inputs.addTextBoxCommandInput('state', '', '', 5 if _others(rows) else 3, True)     # above the table: Fusion opens the window too short
        _many(inputs, rows, lists)                                  # for a line under it (work Fusion 2026-12-23)
    if len(rows) == 1:
        inputs.addTextBoxCommandInput('state', '', '', 3, True)
    _refresh(inputs, rows)
    _on(cmd.inputChanged, adsk.core.InputChangedEventHandler, lambda args: _changed(args.input, inputs, rows, lists))
    _on(cmd.validateInputs, adsk.core.ValidateInputsEventHandler,
        lambda args: setattr(args, 'areInputsValid', not _problem(inputs, rows)))

    def approved(_args):
        global _answer
        _answer = {row['id']: {'description': _typed(inputs, i, row), 'material': _picked(inputs, 'm%d' % i)}
                   for i, row in enumerate(rows)}
    _on(cmd.execute, adsk.core.CommandEventHandler, approved)
    _on(cmd.destroy, adsk.core.CommandEventHandler, lambda args: done(_answer))


def _drop_down(inputs, key, label, lists):
    box = inputs.addDropDownCommandInput(key, label, adsk.core.DropDownStyles.TextListDropDownStyle)
    box.maxVisibleItems = 16
    _fill(box, [PICK] + lists['short'] + ([MORE] if lists['all'] else []), PICK)
    return box


def _fill(box, names, chosen):
    box.listItems.clear()
    for name in names:
        box.listItems.add(name, name == chosen)


def _picked(inputs, key):
    """The material picked in a drop-down, or ''."""
    box = inputs.itemById(key)
    item = box.selectedItem if box else None
    return item.name if item and item.name not in (PICK, MORE) else ''


def _one(inputs, row, lists):
    inputs.addTextBoxCommandInput('old', 'File name now' if row.get('rename', True) else 'Part', _plain(row['old']), 1, True)
    if row.get('rename', True):
        inputs.addTextBoxCommandInput('number', 'Part number', '<b>%s</b>' % _plain(row['number']), 1, True)
        box = inputs.addStringValueInput('d0', 'Description', row['description'])
        box.tooltip = 'What the part is, generic to specific, like BRACKET, MOTOR. It also goes in the title block, ' \
                      'the BOM and the vault.'
        inputs.addTextBoxCommandInput('new', 'New file name', '', 2, True)
    if row.get('needs_material'):
        _drop_down(inputs, 'm0', 'Material', lists)
    if row.get('vault_material'):
        inputs.addTextBoxCommandInput('v0', 'Material', _told(row), 2, True)


def _told(row):
    """sparkCAD's material and the one it replaces."""
    return '<b>%s</b> (from sparkCAD; now %s)' % (_plain(row['vault_material']),
                                                _plain(row.get('material_now') or 'none'))


def _many(inputs, rows, lists):
    bare = [row for row in rows if row.get('needs_material')]
    if len(bare) > 1:
        _drop_down(inputs, 'all', 'Material for all', lists)
    column = bool(bare) or any(row.get('vault_material') for row in rows)
    titles = ('File name now', 'Part number', 'Description') + (('Material',) if column else ())
    table = inputs.addTableCommandInput('names', 'File names', len(titles), '3:2:4:4' if column else '3:2:4')
    table.minimumVisibleRows = min(len(rows) + 1, 4)
    table.maximumVisibleRows = 12
    for col, title in enumerate(titles):
        table.addCommandInput(inputs.addTextBoxCommandInput('h%d' % col, '', '<b>%s</b>' % title, 1, True), 0, col)
    for i, row in enumerate(rows):
        table.addCommandInput(inputs.addTextBoxCommandInput('o%d' % i, '', _plain(row['old']), 1, True), i + 1, 0)
        table.addCommandInput(inputs.addTextBoxCommandInput('n%d' % i, '', '<b>%s</b>' % _plain(row['number']), 1,
                                                            True), i + 1, 1)
        table.addCommandInput(inputs.addStringValueInput('d%d' % i, '', row['description']) if row.get('rename', True) else
                              inputs.addTextBoxCommandInput('t%d' % i, '', _plain(row['description']), 1, True),
                              i + 1, 2)
        if row.get('needs_material'):
            table.addCommandInput(_drop_down(inputs, 'm%d' % i, '', lists), i + 1, 3)
        elif row.get('vault_material'):
            table.addCommandInput(inputs.addTextBoxCommandInput('v%d' % i, '', _told(row), 2, True), i + 1, 3)


def _typed(inputs, i, row):
    return inputs.itemById('d%d' % i).value if row.get('rename', True) else row['description']


def _changed(changed, inputs, rows, lists):
    """MORE swaps a drop-down's short list for every material in Fusion; the one above the table sets every part."""
    key = changed.id if changed else ''
    if key == 'all' or key[:1] == 'm' and key[1:].isdigit():
        item = changed.selectedItem
        if item and item.name == MORE:
            _fill(changed, [PICK] + lists['all'], PICK)
        elif key == 'all' and _picked(inputs, 'all'):
            name = _picked(inputs, 'all')
            for i, row in enumerate(rows):
                if row.get('needs_material'):
                    _fill(inputs.itemById('m%d' % i), [PICK] + list(dict.fromkeys(lists['short'] + [name])) + [MORE], name)
    _refresh(inputs, rows)


def _plain(text):
    """Fusion's text boxes read < and &, but show &quot; as it stands."""
    return html.escape(text, quote=False)


def _why(row, text):
    return naming.problem(row['number'], text, row['old'], (row['copy_of'], row.get('copy_said')) if row.get('copy_of') else None) \
        if row.get('rename', True) else ''


def _problem(inputs, rows):
    said = []
    for i, row in enumerate(rows):
        why = _why(row, _typed(inputs, i, row))
        if not why and row.get('needs_material') and not _picked(inputs, 'm%d' % i):
            why = 'choose the material'
        if why:
            said.append('%s: %s.' % (row['number'] or row['old'], why))
    return ('%d parts still need a change. ' % len(said) if len(said) > 1 else '') + said[0] if said else ''


def _how_long(rows):
    """What the engineer reads before the click when the writing takes a while: Fusion does not answer meanwhile."""
    each = [WRITE_S if row.get('writes_number', True) else WORDS_S for row in rows if row.get('rename', True)]
    parts, seconds = len(each), sum(each)
    if parts < SAY_FROM:
        return ''
    return 'Writing %d parts takes about %s, and Fusion does not answer meanwhile. ' % (
        parts, '%d seconds' % seconds if seconds < 60 else '1 minute' if seconds < 90 else '%d minutes' % round(seconds / 60))


def _others(rows):
    """The parts that had another file's number (ADR-344): it came with that file's description, so theirs is suggested from the name."""
    had = ['%s is the number of the file "%s", so %s gets %s. ' % (row['others_number'], row['others_file'], row['old'], row['number'])
           for row in rows if row.get('others_number')]
    return ''.join(had[:2]) + ('%d more parts had another file\'s number. ' % (len(had) - 2) if len(had) > 2 else '') + (
        'Meant to be that part? Click Not now, delete it here and insert that file. ' if had else '')


def _refresh(inputs, rows):
    if inputs.itemById('new'):
        inputs.itemById('new').formattedText = '<b>%s</b>' % _plain(
            naming.new_name(rows[0]['number'], naming.tidy(inputs.itemById('d0').value)))
    inputs.itemById('state').formattedText = _plain(
        _problem(inputs, rows) or _others(rows) + _how_long(rows) + 'Save the design in Fusion afterwards so it keeps this. ' + (
            'Not now makes no drawing: %s stays as it is.' % _copied(rows) if _copied(rows) else
            'Not now still makes a draft, but it cannot go to the vault.' if any(row.get('stops', True) for row in rows) else
            'Not now keeps the model as it is; Save to vault then replaces what was typed in sparkCAD.'))
