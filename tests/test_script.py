"""Checks for the SR Drawing add-in that do not need Fusion."""
import json
import os
import re
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDIN = os.path.join(ROOT, 'SRDrawing')


def test_manifest_valid():
    with open(os.path.join(ADDIN, 'SRDrawing.manifest'), encoding='utf-8') as f:
        m = json.load(f)
    assert m['type'] == 'addin' and m['autodeskProduct'] == 'Fusion'
    assert m['author'] == 'Spark Robotic'
    assert 'SR Drawing' in m['description']['']
    assert m.get('runOnStartup') is True


def test_one_button_and_our_engine_only():
    """ADR-072: SR Drawing is the add-in's only toolbar button; no Fusion-drawing path, no step buttons."""
    src = open(os.path.join(ADDIN, 'SRDrawing.py'), encoding='utf-8').read()
    assert src.count('def run(') == 1
    assert "CMD_ID = 'srDrawingCmd'" in src and "CMD_NAME = 'SR Drawing'" in src
    assert src.count('addButtonDefinition(') == 1
    for gone in ('adsk.drawing', 'DrawingProductType', 'createPDFExportOptions', 'setup_drawing', 'start_export'):
        assert gone not in src, gone
    every = ''
    for dirpath, _, files in os.walk(ADDIN):
        for name in files:
            if name.endswith('.py'):
                every += open(os.path.join(dirpath, name), encoding='utf-8').read()
    # Fusion opens a window only through a command definition: the rename to approve (ADR-168) has one, never on a toolbar.
    dialog = open(os.path.join(ADDIN, 'rename_dialog.py'), encoding='utf-8').read()
    assert every.count('addButtonDefinition(') == 2 and dialog.count('addButtonDefinition(') == 1
    assert every.count('add_command(ui') == 2 and 'add_command' not in dialog and 'addCommand(' not in dialog
    for gone in ('sheet_command', 'lifecycle_commands', 'srSheetJobCmd', 'srGetPartNumbersCmd', 'srMakeDrawingCmd',
                 'srSaveToVaultCmd'):
        assert gone not in every, gone
    assert 'time.sleep' not in src


def test_no_machine_paths_in_script_tree():
    banned = re.compile(r'[A-Za-z]:\\?Users\\?[A-Za-z]', re.I)
    for dirpath, _, files in os.walk(ADDIN):
        for name in files:
            if name.endswith(('.png', '.svg', '.pyc', '.pyo')) or name == '.DS_Store':
                continue
            try:
                text = open(os.path.join(dirpath, name), encoding='utf-8').read()
            except UnicodeDecodeError:
                continue
            assert not banned.search(text), name


def _png_size(path):
    with open(path, 'rb') as f:
        assert f.read(8) == b'\x89PNG\r\n\x1a\n'
        length, typ = struct.unpack('>I4s', f.read(8))
        assert typ == b'IHDR'
        w, h = struct.unpack('>II', f.read(8))
        return w, h


def test_icon_present():
    d = os.path.join(ADDIN, 'resources', 'drawing')
    for name, n in (('16x16', 16), ('16x16@2x', 32), ('32x32', 32), ('32x32@2x', 64), ('64x64', 64)):
        assert _png_size(os.path.join(d, name + '.png')) == (n, n)
    assert os.listdir(os.path.join(ADDIN, 'resources')) == ['drawing']

