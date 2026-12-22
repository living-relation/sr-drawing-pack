"""Balloons only on parts that show in the trimetric view, leader tip on the part (ADR-085)."""
import pytest

import generate_sheet
from sheet2d.commands import execute


def _hidden_box_step(tmp_path):
    """A big box with a small box fully inside it, and a second box beside it."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRep import BRep_Builder
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.TopoDS import TopoDS_Compound
    from OCP.gp import gp_Pnt
    comp = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(comp)
    builder.Add(comp, BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), gp_Pnt(60, 60, 60)).Shape())
    builder.Add(comp, BRepPrimAPI_MakeBox(gp_Pnt(20, 20, 20), gp_Pnt(40, 40, 40)).Shape())
    builder.Add(comp, BRepPrimAPI_MakeBox(gp_Pnt(80, 0, 0), gp_Pnt(100, 20, 20)).Shape())
    step = tmp_path / 'hidden.step'
    writer = STEPControl_Writer()
    writer.Transfer(comp, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def test_a_part_inside_another_does_not_show(tmp_path):
    from vieweng.owners import visible_parts
    parts = visible_parts(_hidden_box_step(tmp_path), 'trimetric')
    assert parts is not None
    shown = {p['index'] for p in parts}
    assert shown == {0, 2}
    assert all(p['px'] > 100 for p in parts)


def test_the_tip_is_inside_its_part(tmp_path):
    import numpy as np
    from sheet2d.project import _basis
    from vieweng.owners import visible_parts
    parts = {p['index']: p for p in visible_parts(_hidden_box_step(tmp_path), 'trimetric')}
    _t, right, up = (np.array(v, float) for v in _basis('trimetric'))
    corners = np.array([[x, y, z] for x in (80, 100) for y in (0, 20) for z in (0, 20)], float)
    u, v = corners @ right, corners @ up
    tip = parts[2]
    assert u.min() < tip['u'] < u.max() and v.min() < tip['v'] < v.max()


def _sheet_with_trimetric():
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    return execute(doc, 'place_view', {'id': 'v_trimetric', 'sheet': 's1', 'x': 220.0, 'y': 160.0, 'w': 120.0,
                                       'h': 80.0, 'label': 'TRIMETRIC'})['document']


def _rows():
    return [{'component_name': 'Shell', 'description': 'Shell', 'part_number': '', 'qty': 1},
            {'component_name': 'Board', 'description': 'Board', 'part_number': '', 'qty': 1},
            {'component_name': 'Screw', 'description': 'Screw', 'part_number': '', 'qty': 4}]


def test_skip_untargeted_balloons_only_parts_with_a_tip():
    doc = _sheet_with_trimetric()
    rows = _rows()
    rows[0]['at'] = {'x': 260.0, 'y': 200.0}
    rows[2]['at'] = {'x': 300.0, 'y': 180.0}
    doc = execute(doc, 'bom_from_components', {'sheet': 's1', 'components': rows})['document']
    doc = execute(doc, 'auto_balloons', {'sheet': 's1', 'components': rows, 'skip_untargeted': True})['document']
    balloons = [el for el in doc['sheets'][0]['elements'] if el.get('type') == 'balloon']
    assert len(balloons) == 2
    tips = sorted((round(b['ax'], 3), round(b['ay'], 3)) for b in balloons)
    assert tips == [(260.0, 200.0), (300.0, 180.0)]


def test_without_skip_every_row_gets_a_balloon():
    doc = _sheet_with_trimetric()
    doc = execute(doc, 'bom_from_components', {'sheet': 's1', 'components': _rows()})['document']
    doc = execute(doc, 'auto_balloons', {'sheet': 's1', 'components': _rows()})['document']
    assert len([el for el in doc['sheets'][0]['elements'] if el.get('type') == 'balloon']) == 3


def test_balloon_tips_maps_view_points_to_the_sheet(monkeypatch):
    from sheet2d import viewsheet
    doc = _sheet_with_trimetric()
    for el in doc['sheets'][0]['elements']:
        if el['id'] == 'v_trimetric':
            el['geom'] = 'g-test'
    monkeypatch.setattr(viewsheet, 'view_geometry', lambda key: {'extent': (0.0, 100.0, 0.0, 50.0)})
    import vieweng.owners as owners
    monkeypatch.setattr(owners, 'visible_parts', lambda step, name: [
        {'index': 0, 'name': 'Shell', 'px': 900, 'u': 50.0, 'v': 25.0},
        {'index': 1, 'name': 'Shell', 'px': 10, 'u': 0.0, 'v': 0.0},
        {'index': 2, 'name': 'Screw', 'px': 50, 'u': 60.0, 'v': 25.0}])
    doc = execute(doc, 'set_sheet_scale', {'sheet': 's1', 'scale': '1:2'})['document']
    tips = generate_sheet.balloon_tips(doc, 'x.step')
    assert tips['Shell'] == {'x': 280.0, 'y': 200.0, 'solid': 0}
    assert tips['Screw'] == {'x': 285.0, 'y': 200.0, 'solid': 2}


def test_balloon_tips_is_empty_when_the_picture_fails(monkeypatch):
    from sheet2d import viewsheet
    doc = _sheet_with_trimetric()
    doc['sheets'][0]['elements'][0]['geom'] = 'g-test'
    monkeypatch.setattr(viewsheet, 'view_geometry', lambda key: {'extent': (0.0, 1.0, 0.0, 1.0)})
    import vieweng.owners as owners

    def boom(step, name):
        raise RuntimeError('no window')
    monkeypatch.setattr(owners, 'visible_parts', boom)
    assert generate_sheet.balloon_tips(doc, 'x.step') == {}


def test_a_balloon_never_lands_on_a_blocker_when_there_is_room():
    from sheet2d.callouts import layout_balloons, _hits_rect, CLEAR
    blocker = (300.0, 230.0, 420.0, 270.0)
    placements, _lines = layout_balloons((220.0, 160.0, 120.0, 80.0), [None] * 24, 'square', False,
                                         [blocker], (431.8, 279.4), False)
    for x, y, _ax, _ay in placements:
        assert not _hits_rect(x, y, CLEAR, blocker)
