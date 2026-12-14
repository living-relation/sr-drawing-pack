"""Toolbar placement for SR Fusion add-ins (same rules as sr_fusion_common/panels.py in sr-bom, sr-export, sr-drawing-pack).

Pure Python (no adsk import) so it can be unit tested.

Every SR button goes in one place only: the SR Tools tab in the Design workspace. Each button gets
its own panel on that tab, named after the button, so the button's name shows under its icon
(Fusion has no text option for toolbar buttons; it shows only the panel name). Nothing is placed
while the add-in is not running: run() adds the button and stop() removes it, then removes its
panel and, when no SR panel is left, the tab. No other panel, tab or toolbar is touched.
"""

SR_TOOLS_TAB_ID = 'SRToolsTab'
SR_TOOLS_TAB_NAME = 'SR Tools'
DESIGN_WORKSPACE_ID = 'FusionSolidEnvironment'
PANEL_SUFFIX = '_SRToolsPanel'

# Places older versions put SR buttons. stop() and run() clear a button out of these too, so an
# upgrade in a running Fusion leaves nothing behind. SRToolsPanel is the old shared panel.
LEGACY_PANEL_IDS = ('SolidScriptsAddinsPanel', 'SolidMakePanel', 'InsertPanel', 'SRToolsPanel')


def panel_id(cmd_id):
    """The id of the one panel that holds cmd_id on the SR Tools tab."""
    return cmd_id + PANEL_SUFFIX


def _tab(ui, create):
    ws = ui.workspaces.itemById(DESIGN_WORKSPACE_ID)
    if not ws:
        return None
    tab = ws.toolbarTabs.itemById(SR_TOOLS_TAB_ID)
    if not tab and create:
        tab = ws.toolbarTabs.add(SR_TOOLS_TAB_ID, SR_TOOLS_TAB_NAME)
    return tab


def _delete_controls(panel, cmd_id):
    ctl = panel.controls.itemById(cmd_id)
    while ctl:
        ctl.deleteMe()
        ctl = panel.controls.itemById(cmd_id)


def _clear_legacy(ui, cmd_id):
    for pid in LEGACY_PANEL_IDS:
        panel = ui.allToolbarPanels.itemById(pid)
        if panel:
            _delete_controls(panel, cmd_id)
    old = ui.allToolbarPanels.itemById('SRToolsPanel')
    if old and old.controls.count == 0:
        try:
            old.deleteMe()
        except Exception:
            pass


def add_command(ui, cmd_def, cmd_id, label=None):
    """Put cmd_def on its own panel on the SR Tools tab, pinned by default so the icon shows.

    label is the text shown under the icon (the panel name); defaults to the command's name.
    Returns the panel id, or None when the Design workspace is missing.
    """
    _clear_legacy(ui, cmd_id)
    tab = _tab(ui, create=True)
    if tab is None:
        return None
    pid = panel_id(cmd_id)
    panel = tab.toolbarPanels.itemById(pid)
    if not panel:
        panel = tab.toolbarPanels.add(pid, label or cmd_def.name)
    _delete_controls(panel, cmd_id)
    ctl = panel.controls.addCommand(cmd_def)
    # Default pin only; never set isPromoted, so Fusion keeps the user's own pin or unpin choice.
    ctl.isPromotedByDefault = True
    return pid


def remove_command(ui, cmd_id):
    """Remove cmd_id's button and its panel; remove the SR Tools tab when no panel is left on it."""
    _clear_legacy(ui, cmd_id)
    tab = _tab(ui, create=False)
    if tab is None:
        return
    panel = tab.toolbarPanels.itemById(panel_id(cmd_id))
    if panel:
        _delete_controls(panel, cmd_id)
        if panel.controls.count == 0:
            try:
                panel.deleteMe()
            except Exception:
                pass
    if tab.toolbarPanels.count == 0:
        try:
            tab.deleteMe()
        except Exception:
            pass
