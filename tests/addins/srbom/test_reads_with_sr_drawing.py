"""ADR-317: SR BOM reads the model by SR Drawing's own rules, and its window works on them from open to export."""
import csv
import importlib
import os
import sys
from types import SimpleNamespace as NS
from unittest.mock import MagicMock

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
URN = 'urn:adsk.wipprod:dm.lineage:'


class _Items(list):
    count = property(len)

    def item(self, i):
        return self[i]


class _Attributes(dict):
    def itemByName(self, group, name):
        return NS(value=self[group, name]) if (group, name) in self else None

    def add(self, group, name, value):
        self[group, name] = value


class _Part(NS):
    @property
    def material(self):         # Fusion shows one only when all the bodies share it
        found = {b.material.name: b.material for b in self.bRepBodies}
        return list(found.values())[0] if len(found) == 1 else None


def part(cid, name, number='', text='', file='HOST', inside=(), solids=1, material='Aluminum 6061'):
    mat = NS(name=material)
    comp = _Part(id=cid, name=name, partNumber=number, description=text, attributes=_Attributes(),
              occurrences=_Items(), meshBodies=_Items(), bRepBodies=_Items(
                  NS(name='Body%d' % i, material=mat, isSolid=True, volume=10.0 + len(name), area=5.0) for i in range(solids)))
    comp.occurrences.extend(place(c) for c in inside)
    comp.parentDesign = NS(rootComponent=comp, parentDocument=NS(name=name, isSaved=True, dataFile=NS(id=URN + file, name=name)))
    return comp


def place(comp):
    linked = not comp.parentDesign.parentDocument.dataFile.id.endswith('HOST')
    return NS(component=comp, name=comp.name + ':1', fullPathName=comp.name + ':1', isReferencedComponent=linked,
              assemblyContext=None, childOccurrences=comp.occurrences)


def design(*inside, **root):
    top = part('r', 'ASY-0001 MACHINE', 'ASY-0001', 'MACHINE', inside=inside, solids=root.get('solids', 0))
    every = _Items()

    def walk(occs, context):
        for o in occs:
            seen = NS(**dict(vars(o), assemblyContext=context))
            every.append(seen)
            walk(o.component.occurrences, seen)
    walk(top.occurrences, None)
    top.allOccurrences = every
    steel = NS(name='Steel, Mild')
    return NS(rootComponent=top, parentDocument=top.parentDesign.parentDocument, designIntent=1,
              materials=NS(count=0, itemByName=lambda name: steel if name == steel.name else None))


@pytest.fixture
def addin(monkeypatch, tmp_path):
    adsk = MagicMock()
    for name in ('CommandCreatedEventHandler', 'InputChangedEventHandler', 'CommandEventHandler'):
        setattr(adsk.core, name, object)
    app = NS(preferences=NS(materialPreferences=NS(defaultMaterial=NS(name='Steel'))), materialLibraries=_Items(),
             userInterface=NS(messageBox=lambda text, *a: app.said.append(text)), said=[], activeDocument=NS(name='MACHINE v3'))
    adsk.core.Application.get.return_value = app
    adsk.fusion.Design.cast.side_effect = lambda d: d
    for name, mod in (('adsk', adsk), ('adsk.core', adsk.core), ('adsk.fusion', adsk.fusion)):
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.syspath_prepend(ROOT)
    main = importlib.reload(importlib.import_module('SRBom.SRBom'))
    monkeypatch.setattr(main.settings, 'load', lambda name, defaults: dict(defaults, folder=str(tmp_path)))
    monkeypatch.setattr(main.settings, 'save', lambda name, values: app.said.append(values))
    return main, app


def machine():
    """A linked frame of four tubes from two files, a Save As copy that shows its original's id, screws and a bought motor."""
    left = part('t', 'PRT-0002 LEG', 'PRT-0002', 'LEG', file='LEFT')
    copy = part('t', 'PRT-0003 POST', 'PRT-0003', 'POST', file='POST')
    frame = part('f', 'ASY-0002 FRAME', 'ASY-0002', 'FRAME', file='FRAME', inside=[left, left, copy, copy], solids=0)
    motor = part('m', 'SGMXJ-08AWA6CA4', 'SGMXJ-08AWA6CA4', 'Servo motor', file='MOTOR')
    plate = part('p', 'Plate', '2026-12-24-09-10-11-120', '')
    return design(frame, plate, motor, motor, part('e', 'Sketches', solids=0))


def rows(ops, model, style):
    return [(r['item'], r['qty'], r['part_number'] or r['mfr_pn'], r['description']) for r in ops.rules().build_rows(ops.read(model)['tree'], style)]


def test_the_frame_is_one_row_on_the_machine_and_its_tubes_are_inside_it(addin):
    main, _app = addin
    assert rows(main.ops, machine(), 'top') == [('1', 1, 'ASY-0002', 'FRAME'), ('2', 1, '', ''), ('3', 2, 'SGMXJ-08AWA6CA4', 'Servo motor')]
    assert rows(main.ops, machine(), 'indented')[1:3] == [('1.1', 2, 'PRT-0002', 'LEG'), ('1.2', 2, 'PRT-0003', 'POST')]
    assert [r[1:3] for r in rows(main.ops, machine(), 'parts')] == [(2, 'PRT-0002'), (2, 'PRT-0003'), (1, ''), (2, 'SGMXJ-08AWA6CA4')]


class _Inputs(dict):
    """The window: every input by id, a table that forgets its rows when they are deleted."""

    def itemById(self, name):
        return self.get(name)

    def _add(self, name, value=None):
        self[name] = NS(id=name, value=value, formattedText='')
        return self[name]

    def addStringValueInput(self, name, label, value=''):
        return self._add(name, value)

    def addBoolValueInput(self, name, label, box, icon, value):
        return self._add(name, value)

    def addTextBoxCommandInput(self, name, label, text, lines, locked):
        return self._add(name, text)

    def addDropDownCommandInput(self, name, label, style):
        dd = self._add(name)
        dd.listItems = NS(add=lambda text, on: setattr(dd, 'selectedItem', NS(name=text)) if on else None)
        return dd

    def addGroupCommandInput(self, name, label):
        group = self._add(name)
        group.children = self
        return group

    def addTableCommandInput(self, name, label, n, ratio):
        table = self._add(name)
        table.rowCount, table.commandInputs, table.addCommandInput = 0, self, lambda *a: None
        return table


def _open(main, app, model):
    app.activeProduct = model
    inputs = _Inputs()
    command = NS(commandInputs=inputs, setDialogInitialSize=lambda *a: None, inputChanged=[], execute=[])
    command.inputChanged = command.execute = NS(add=lambda h: None)
    main._Created().notify(NS(command=command))
    return command, inputs


def test_the_window_opens_writes_only_what_changed_and_exports(addin, tmp_path):
    main, app = addin
    model = machine()
    plate = model.rootComponent.occurrences[1].component
    command, inputs = _open(main, app, model)
    assert app.said == []
    assert '1 without a part number' in inputs['count'].formattedText and '1 without a description' in inputs['count'].formattedText
    g = main._state['gen']
    inputs['c%d_1_description' % g].value = 'BASE PLATE'
    inputs['c%d_1_material' % g].value = 'Steel, Mild'
    inputs['c%d_2_description' % g].value = 'Motor'         # a linked file: refused and said
    main._Execute().notify(NS(command=command))
    assert (plate.description, plate.partNumber) == ('BASE PLATE', '2026-12-24-09-10-11-120')
    assert plate.bRepBodies[0].material.name == 'Steel, Mild'
    with open(tmp_path / 'MACHINE_BOM.csv', encoding='utf-8') as f:
        got = list(csv.reader(f))
    assert got[0] == ['Item', 'QTY', 'Part Number', 'Part Description', 'MFR P/N', 'Material']
    assert got[2][:4] == ['2', '1', '="NO PART NUMBER"', '="BASE PLATE"']
    assert got[3] == ['3', '2', '', '="Servo motor"', '="SGMXJ-08AWA6CA4"', '="Aluminum 6061"']
    report = (tmp_path / 'MACHINE_BOM_report.txt').read_text(encoding='utf-8')
    assert 'edit it in its own design' in report and 'Item 2, Plate: part number' in report
    assert 'Blocked: 1' in app.said[-1]
    assert 'SGMXJ-08AWA6CA4 (every change): linked (external) component - edit it in its own design' in app.said[-1]


def test_a_deleted_file_stops_the_list(addin):
    main, app = addin

    class Gone(object):
        name = 'SCREW:1'

        @property
        def component(self):
            raise RuntimeError('unavailable')
    model = machine()
    model.rootComponent.occurrences.append(Gone())
    _command, inputs = _open(main, app, model)
    assert 'SCREW, 1 time in ASY-0001 MACHINE' in app.said[0] and 'click SR BOM again' in app.said[0] and not inputs


def test_its_own_settings_folder_still_wins(addin):
    main, _app = addin
    main.ops.drawing()
    assert main.settings.APP_FOLDER == 'SRBom'


def test_without_sr_drawing_there_is_one_plain_message_and_no_list(addin, monkeypatch, tmp_path):
    """The folder is gone, or one file in it is damaged: nothing opens, nothing is read or written."""
    main, app = addin
    mine = ('fusion_read', 'lifecycle_fusion', 'srdp_lifecycle')
    broken = tmp_path / 'broken'
    broken.mkdir()
    (broken / 'lifecycle_fusion.py').write_text('def half(:')
    (broken / 'fusion_read.py').write_text('')
    for folder in (tmp_path / 'gone', broken):
        app.said.clear()
        with monkeypatch.context() as m:
            for name in [n for n in sys.modules if n.split('.')[0] in mine]:
                m.delitem(sys.modules, name)
            m.setattr(sys, 'path', [p for p in sys.path if os.path.basename(p) != 'SRDrawing'])
            m.setattr(main.ops, '_DRAWING', str(folder))
            _command, inputs = _open(main, app, machine())
            for name in [n for n in sys.modules if n.split('.')[0] in mine]:
                m.delitem(sys.modules, name)
        assert len(app.said) == 1 and app.said[0].startswith('SR BOM cannot make a list') and 'Traceback' not in app.said[0]
        assert not inputs and not list(tmp_path.glob('*_BOM*'))
