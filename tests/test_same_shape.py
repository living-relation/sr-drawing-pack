"""ADR-342: a model is compared by its measured shape. An unchanged copy, also one with another color, never becomes a second part, and a color alone never asks
for a new rev letter. Any physical change, down to 0.01 mm, is another shape."""
import pytest

from fake_vault import FakeVault
from sheet2d.drawingfile import model_fingerprint, same_model
from srdp_lifecycle import flow, twins, vault_client
from test_confirm_before_save import Named, _press, _saved, _window, part  # noqa: F401
from vieweng import shapeprint
from vieweng.shapeprint import same_shape, shape_print

OCP = pytest.importorskip('OCP')


def _cylinder(x, y, radius, height=20.0, tilt=0.0, z=-5.0):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z), gp_Dir(tilt, 0, 1)), radius, height).Shape()


def _plate(thick=9.525, radius=3.175, x=12.7, fillet=0.0, undone=False, mirrored=False):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from vieweng.xq import _cast
    shape = BRepPrimAPI_MakeBox(50.8, 25.4, thick).Shape()
    if fillet:
        make = BRepFilletAPI_MakeFillet(shape)
        make.Add(fillet, _cast(TopoDS, 'Edge')(TopExp_Explorer(shape, TopAbs_EDGE).Current()))
        shape = make.Shape()
    for hole in (_cylinder(x, 7.9375, radius), _cylinder(38.1, 12.7, 2.0, 40.0, 0.3, -10.0)):
        shape = BRepAlgoAPI_Cut(shape, hole).Shape()
    if undone:
        shape = BRepAlgoAPI_Fuse(BRepAlgoAPI_Cut(shape, _cylinder(30, 18, 2.0)).Shape(), _cylinder(30, 18, 2.0, thick, z=0.0)).Shape()
        one = ShapeUpgrade_UnifySameDomain(shape, True, True, True)
        one.Build()
        shape = one.Shape()
    if mirrored:
        flip = gp_Trsf()
        flip.SetMirror(gp_Ax2(gp_Pnt(25.4, 0, 0), gp_Dir(1, 0, 0)))
        shape = BRepBuilderAPI_Transform(shape, flip, True).Shape()
    return shape


def _twisted(turn):
    """A square bar twisted to one side: left and right have the same faces, and only the way they turn differs."""
    import math
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    from OCP.gp import gp_Pnt
    bar = BRepOffsetAPI_ThruSections(True)
    for level in (-1, 0, 1):
        wire = BRepBuilderAPI_MakePolygon()
        for corner in range(4):
            at = math.radians(45 + 90 * corner + level * turn)
            wire.Add(gp_Pnt(10 * math.cos(at), 10 * math.sin(at), 20.0 * level))
        wire.Close()
        bar.AddWire(wire.Wire())
    return bar.Shape()


def _step(path, color=None, name='PRT-0001 PLATE', shape=None, **size):
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_AsIs
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_ColorSurf, XCAFDoc_DocumentTool
    doc = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    XCAFApp_Application.GetApplication_s().NewDocument(TCollection_ExtendedString('MDTV-XCAF'), doc)
    label = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()).AddShape(shape or _plate(**size), False)
    TDataStd_Name.Set_s(label, TCollection_ExtendedString(name))
    if color:
        XCAFDoc_DocumentTool.ColorTool_s(doc.Main()).SetColor(label, Quantity_Color(*color, Quantity_TOC_RGB), XCAFDoc_ColorSurf)
    writer = STEPCAFControl_Writer()
    writer.SetColorMode(True)
    writer.SetNameMode(True)
    writer.Transfer(doc, STEPControl_AsIs)
    writer.Write(str(path))
    return str(path)


@pytest.mark.parametrize('other', [{}, {'color': (1, 0, 0)}, {'undone': True}])
def test_a_color_or_a_cut_taken_back_is_the_same_shape(tmp_path, other):
    a, b = _step(tmp_path / 'a.step'), _step(tmp_path / 'b.step', **other)
    assert shape_print(a) and same_shape(a, b)
    assert not other or model_fingerprint(a) != model_fingerprint(b) and not same_model(a, b)


@pytest.mark.parametrize('other', [{'mirrored': True}, {'radius': 3.18}, {'x': 12.71}, {'thick': 9.535}, {'fillet': 2.0}])
def test_any_physical_change_is_another_shape(tmp_path, other):
    assert not same_shape(_step(tmp_path / 'a.step'), _step(tmp_path / 'b.step', **other))


def test_left_and_right_hand_and_the_opposite_place_are_other_shapes(tmp_path):
    left, right = _step(tmp_path / 'l.step', shape=_twisted(20)), _step(tmp_path / 'r.step', shape=_twisted(-20))
    assert shape_print(left) and shape_print(left) != shape_print(right)
    assert not same_shape(_step(tmp_path / 'a.step'), _step(tmp_path / 'b.step', x=50.8 - 12.7))        # the hole at the other end, as far in


def test_a_fillet_that_grew_by_a_hundredth_is_another_shape(tmp_path):
    assert not same_shape(_step(tmp_path / 'a.step', fillet=2.0), _step(tmp_path / 'b.step', fillet=2.01))


def test_other_words_are_another_model_unless_they_are_the_parts_own(tmp_path):
    a, b = _step(tmp_path / 'a.step'), _step(tmp_path / 'b.step', color=(1, 0, 0), name='PRT-0001 BRACKET')
    assert not same_shape(a, b) and same_shape(a, b, 'PRT-0001') and not same_shape(a, b, 'PRT-0002')


def test_in_doubt_there_is_no_value(tmp_path):
    """Counted as changed for the letter and as no duplicate."""
    a = _step(tmp_path / 'a.step')
    with open(a, encoding='utf-8') as f:
        text = f.read()
    bad = tmp_path / 'b.step'
    bad.write_text(text.replace('DATA;', "DATA;\n#99999 = ADVANCED_FACE('',(),#1,.T.);", 1), encoding='utf-8')     # one face the reader leaves out
    empty = tmp_path / 'c.step'
    empty.write_text('ISO-10303-21;\nDATA;\nENDSEC;\n', encoding='utf-8')
    assert shape_print(str(bad)) == '' and shape_print(str(empty)) == '' and not same_shape(str(bad), str(bad))


class Released(object):
    """sparkCAD with one released STEP."""

    def __init__(self, step):
        self.step = step

    def released_model(self, _number):
        return {'rev': 'A', 'sha256': vault_client.sha256_file(self.step), 'path': self.step}

    def download(self, path, dest):
        import os
        import shutil
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(path, dest)


def test_a_color_alone_sends_the_released_model_again(tmp_path):
    first, red = _step(tmp_path / 'a.step'), _step(tmp_path / 'b.step', color=(1, 0, 0))
    work = {'folder': str(tmp_path / 'w'), 'step': red, 'records': [{'id': 'r', 'part_number': 'PRT-0001', 'is_root': True}]}
    was = flow.released_model(work, Released(first))
    assert was['same'] and was['colors'] and was['step'] != red
    bigger = _step(tmp_path / 'c.step', color=(1, 0, 0), radius=3.18)
    assert not flow.released_model(dict(work, step=bigger), Released(first))['same']


def test_new_words_and_a_color_are_asked_with_the_shape(tmp_path, monkeypatch):
    first, red = _step(tmp_path / 'a.step', name='PRT-0001 PLATE'), _step(tmp_path / 'b.step', color=(1, 0, 0), name='PRT-0001 PLATE, LONG')
    client, asked = Released(first), []
    client.next_rev = asked.append
    monkeypatch.setattr(flow, 'handover_record', lambda work, finished=True: {'part_number': 'PRT-0001', 'children': []})
    work = {'folder': str(tmp_path / 'w'), 'step': red, 'records': [{'id': 'r', 'part_number': 'PRT-0001', 'is_root': True}]}
    was = flow.released_model(work, client)
    assert was['renamed'] and not was['same']
    flow.next_rev(work, client, was)
    assert asked[0]['shape_sha256'] == shape_print(first)


@pytest.fixture
def twin(part, monkeypatch):  # noqa: F811
    """PRT-0002 is in the vault already; the editor holds PRT-0001, a new part with the same shape."""
    ses, _fusion, vault = part
    monkeypatch.setattr(shapeprint, 'shape_print', lambda _step: 'a' * 64)
    record = dict(flow.handover_record(ses.work), part_number='PRT-0002', description='PLATE, FIRST', shape_sha256='a' * 64, files=[])
    monkeypatch.setattr(vault, 'saved', [record], raising=False)
    monkeypatch.setattr(vault, 'same_model', lambda r: next(({'part_number': t['part_number'], 'description': t['description'], 'state': 'released', 'rev': 'B'}
                        for t in vault.saved if all(t.get(k) == r.get(k) for k in ('shape_sha256', 'material', 'threads'))), None))
    return ses, vault, record


def test_an_unchanged_copy_is_stopped_and_names_the_first_part(twin):
    ses, vault, record = twin
    _window(ses)
    blocked = ses.scene()['vault']['blocked']
    assert any('This is the same model as PRT-0002 PLATE, FIRST, released as Rev B' in line for line in blocked)
    with pytest.raises(ValueError, match='the same model as PRT-0002'):
        _press(ses, number='PRT-0001', description='PLATE')
    assert _saved(vault, 'PRT-0001') is None
    record['material'] = 'Aluminum 6061, black anodized'           # only the material's name tells them apart
    _window(ses)
    assert not any('same model' in line for line in ses.scene()['vault']['blocked'])
    assert _press(ses, number='PRT-0001', description='PLATE')['uploaded']
    assert _saved(vault, 'PRT-0001')[0]['shape_sha256'] == 'a' * 64
    record.pop('material')
    record.update({k: v for k, v in _saved(vault, 'PRT-0001')[0].items() if k in ('material', 'threads')})
    assert _press(ses, number='PRT-0001', description='PLATE')['uploaded']         # in the vault already: its own next save


def test_a_vault_that_does_not_answer_or_compare_stops_nothing(twin, monkeypatch):
    ses, vault, _record = twin
    monkeypatch.setattr(vault, 'same_model', lambda _r: (_ for _ in ()).throw(vault_client.VaultUnavailable('no answer')))
    assert _press(ses, number='PRT-0001', description='PLATE')['uploaded']


def test_no_shape_is_no_duplicate(twin, monkeypatch):
    ses, vault, _record = twin
    monkeypatch.setattr(shapeprint, 'shape_print', lambda _step: '')
    assert _press(ses, number='PRT-0001', description='PLATE')['uploaded'] and 'shape_sha256' not in _saved(vault, 'PRT-0001')[0]


def test_the_words_say_what_to_do():
    there = {'part_number': 'PRT-0034', 'description': 'FLANGE', 'state': 'obsolete', 'rev': 'A'}
    assert 'PRT-0034 FLANGE, which is obsolete' in twins.words(there) and 'recover it in sparkCAD' in twins.words(there)
    assert 'PRT-0034 FLANGE, checked out by Ana' in twins.words(dict(there, state='saved', held_by='Ana'))


def test_a_bought_part_is_not_compared_by_shape(tmp_path):
    assert twins.duplicate({'kind': 'PUR', 'part_number': 'PUR-0001'}, 'none.step', FakeVault(str(tmp_path))) == ''
