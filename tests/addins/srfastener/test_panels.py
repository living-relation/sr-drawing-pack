"""SR Tools tab placement tests (no Fusion): one panel per button on the SR Tools tab, nowhere else."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'SRFastener'))

from fake_fusion import CmdDef, UI  # noqa: E402
import panels  # noqa: E402
def _builtin_ids_with(ui, cmd_id):
    return [p.id for p in ui.design.toolbarPanels._items if p.controls.itemById(cmd_id)]


def test_button_goes_only_on_its_own_panel_on_the_sr_tools_tab():
    ui = UI()
    pid = panels.add_command(ui, CmdDef('a', 'SR A'), 'a')
    tab = ui.design.toolbarTabs.itemById(panels.SR_TOOLS_TAB_ID)
    assert tab is not None and tab.name == 'SR Tools'
    assert [p.id for p in tab.toolbarPanels._items] == [pid] == ['a' + panels.PANEL_SUFFIX]
    panel = tab.toolbarPanels.itemById(pid)
    assert panel.name == 'SR A'                      # text shown under the icon
    ctl = panel.controls.itemById('a')
    assert ctl.isPromotedByDefault and not ctl.isPromoted   # default pin; the user's choice is kept
    assert _builtin_ids_with(ui, 'a') == []           # not on Add-Ins, Make or Insert


def test_label_overrides_panel_name_and_run_twice_keeps_one_button():
    ui = UI()
    panels.add_command(ui, CmdDef('a', 'SR A'), 'a', label='Alpha')
    panels.add_command(ui, CmdDef('a', 'SR A'), 'a', label='Alpha')
    tab = ui.design.toolbarTabs.itemById(panels.SR_TOOLS_TAB_ID)
    assert tab.toolbarPanels.count == 1
    panel = tab.toolbarPanels.item(0)
    assert panel.name == 'Alpha' and panel.controls.count == 1


def test_tab_is_shared_and_removed_only_when_empty():
    ui = UI()
    panels.add_command(ui, CmdDef('a', 'SR A'), 'a')
    panels.add_command(ui, CmdDef('b', 'SR B'), 'b')
    assert ui.design.toolbarTabs.count == 1
    panels.remove_command(ui, 'a')
    tab = ui.design.toolbarTabs.itemById(panels.SR_TOOLS_TAB_ID)
    assert [p.id for p in tab.toolbarPanels._items] == ['b' + panels.PANEL_SUFFIX]
    panels.remove_command(ui, 'b')
    assert ui.design.toolbarTabs.itemById(panels.SR_TOOLS_TAB_ID) is None


def test_old_placements_are_cleared():
    ui = UI()
    cd = CmdDef('a', 'SR A')
    for pid in ('SolidScriptsAddinsPanel', 'InsertPanel', 'SolidMakePanel'):
        ui.design.toolbarPanels.itemById(pid).controls.addCommand(cd)
    old_tab = ui.design.toolbarTabs.add(panels.SR_TOOLS_TAB_ID, 'SR Tools')
    old_tab.toolbarPanels.add('SRToolsPanel', 'SR Tools').controls.addCommand(cd)
    panels.add_command(ui, cd, 'a')
    assert _builtin_ids_with(ui, 'a') == []
    assert ui.allToolbarPanels.itemById('SRToolsPanel') is None
    panels.remove_command(ui, 'a')
    assert ui.design.toolbarTabs.count == 0


def test_remove_when_never_added_is_safe():
    ui = UI()
    panels.remove_command(ui, 'zz')
    assert ui.design.toolbarTabs.count == 0


def test_add_in_uses_only_the_sr_tools_placement():
    src = open(os.path.join(ROOT, 'SRFastener', 'SRFastener.py'), encoding='utf-8').read()
    assert 'sp.add_command(' in src and 'sp.remove_command(' in src
    assert 'panels.json' not in src and 'toolbarPanels' not in src and 'isPromoted' not in src
    assert not os.path.exists(os.path.join(ROOT, 'panels.example.json'))
