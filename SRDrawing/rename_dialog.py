"""The window that shows a part's new Fusion name for the engineer to approve (ADR-169). It opens by itself inside an
SR Drawing click, only when a name breaks ADR-090; it has no toolbar button. The vault number is shown and cannot be
changed; only the description can."""
import html

import adsk.core

from srdp_lifecycle import naming

CMD_ID = 'srDrawingRename'
_handlers = []          # the open window's event handlers, kept alive
_answer = None          # {component id: description} once approved


def ask(ui, rows, done):
    """Show the window. done(answer) runs once it closes: {component id: description}, or None when not approved."""
    global _answer
    _answer = None
    del _handlers[:]
    old = ui.commandDefinitions.itemById(CMD_ID)
    if old:
        old.deleteMe()
    cd = ui.commandDefinitions.addButtonDefinition(CMD_ID, 'Rename to match the vault', '')
    _on(cd.commandCreated, adsk.core.CommandCreatedEventHandler, lambda args: _build(args.command, rows, done))
    if not cd.execute():
        raise RuntimeError('Fusion did not open the rename window')


def _on(event, base, run):
    class Handler(base):
        def notify(self, args):
            run(args)
    handler = Handler()
    event.add(handler)
    _handlers.append(handler)


def _build(cmd, rows, done):
    cmd.okButtonText = 'Rename'
    cmd.cancelButtonText = 'Not now'
    cmd.isExecutedWhenPreEmpted = False
    inputs = cmd.commandInputs
    if len(rows) == 1:
        cmd.setDialogInitialSize(430, 330)
        _one(inputs, rows[0])
    else:
        cmd.setDialogInitialSize(640, 420)
        _many(inputs, rows)
    inputs.addTextBoxCommandInput('state', '', '', 3, True)
    _refresh(inputs, rows)
    _on(cmd.inputChanged, adsk.core.InputChangedEventHandler, lambda args: _refresh(inputs, rows))
    _on(cmd.validateInputs, adsk.core.ValidateInputsEventHandler,
        lambda args: setattr(args, 'areInputsValid', not _problem(inputs, rows)))

    def approved(_args):
        global _answer
        _answer = _typed(inputs, rows)
    _on(cmd.execute, adsk.core.CommandEventHandler, approved)
    _on(cmd.destroy, adsk.core.CommandEventHandler, lambda args: done(_answer))


def _one(inputs, row):
    inputs.addTextBoxCommandInput('old', 'Name now', html.escape(row['old']), 1, True)
    inputs.addTextBoxCommandInput('number', 'Part number', '<b>%s</b>' % html.escape(row['number']), 1, True)
    box = inputs.addStringValueInput('d0', 'Description', row['description'])
    box.tooltip = 'What the part is, generic to specific, like BRACKET, MOTOR. It also goes in the title block, the ' \
                  'BOM and the vault.'
    inputs.addTextBoxCommandInput('new', 'New name', '', 2, True)


def _many(inputs, rows):
    table = inputs.addTableCommandInput('names', 'Names', 3, '3:2:4')
    table.minimumVisibleRows = min(len(rows) + 1, 4)
    table.maximumVisibleRows = 12
    for col, title in enumerate(('Name now', 'Part number', 'Description')):
        table.addCommandInput(inputs.addTextBoxCommandInput('h%d' % col, '', '<b>%s</b>' % title, 1, True), 0, col)
    for i, row in enumerate(rows):
        table.addCommandInput(inputs.addTextBoxCommandInput('o%d' % i, '', html.escape(row['old']), 1, True), i + 1, 0)
        table.addCommandInput(inputs.addTextBoxCommandInput('n%d' % i, '', '<b>%s</b>' % html.escape(row['number']), 1,
                                                            True), i + 1, 1)
        table.addCommandInput(inputs.addStringValueInput('d%d' % i, '', row['description']), i + 1, 2)


def _typed(inputs, rows):
    return {row['id']: inputs.itemById('d%d' % i).value for i, row in enumerate(rows)}


def _problem(inputs, rows):
    typed = _typed(inputs, rows)
    for row in rows:
        why = naming.problem(row['number'], typed[row['id']], row['old'])
        if why:
            return '%s: %s.' % (row['number'], why)
    return ''


def _refresh(inputs, rows):
    if len(rows) == 1:
        typed = naming.tidy(inputs.itemById('d0').value)
        inputs.itemById('new').formattedText = '<b>%s</b>' % html.escape(naming.new_name(rows[0]['number'], typed))
    inputs.itemById('state').formattedText = html.escape(
        _problem(inputs, rows) or 'After Rename, save the design in Fusion so it keeps the new part numbers. '
                                  'Assemblies that use this keep working. Not now still makes a draft, but Save to '
                                  'vault needs the new name.')
