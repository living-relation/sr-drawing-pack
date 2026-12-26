"""The automatic overall sizes follow a changed model (ADR-183): a round part's outline box has no line at its corners,
so its sizes used to come loose at every update of the views and Save to vault refused the drawing."""
import pytest

import generate_sheet
from sheet2d import anchors
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument


def _disc(path, radius, hole=False):
    """A 10 mm thick disc seen round from the front."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    shape = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)), radius, 10.0).Shape()
    if hole:
        shape = BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(8, -1, 0), gp_Dir(0, 1, 0)), 3.0,
                                                                12.0).Shape()).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(path) == 1
    return path


@pytest.fixture()
def disc(tmp_path):
    from sheet2d.viewsheet import build_step_sheet
    step = _disc(str(tmp_path / 'a.step'), 20.0)
    doc = build_step_sheet(step, 'DISC')[0]
    return generate_sheet.place_overall_dims(doc if isinstance(doc, dict) else doc.to_dict(), True)


def _sizes(doc):
    return {e['id']: e for e in doc['sheets'][0]['elements'] if str(e.get('id')).startswith('ad-')}


def _update(doc, step):
    out = execute(doc, 'update_views', {'step': step})
    return out['document'], out['result']


def test_a_new_hole_leaves_the_overall_sizes_where_they_are(disc, tmp_path):
    before = _sizes(disc)
    assert [before[k]['value'] for k in ('ad-w', 'ad-h', 'ad-d')] == ['40.0', '40.0', '10.0']
    doc, got = _update(disc, _disc(str(tmp_path / 'b.step'), 20.0, hole=True))
    assert not got['lost'] and {'ad-w', 'ad-h', 'ad-d'} <= set(got['kept'])
    assert anchors.anchor_warnings(DrawingDocument.from_dict(doc)) == []
    assert [(round(e['x1'], 1), round(e['y1'], 1), e['value']) for e in _sizes(doc).values()] == \
        [(round(e['x1'], 1), round(e['y1'], 1), e['value']) for e in before.values()]


def test_a_bigger_part_moves_the_sizes_and_prints_the_new_numbers(disc, tmp_path):
    doc, got = _update(disc, _disc(str(tmp_path / 'b.step'), 25.0))
    after = _sizes(doc)
    assert {'ad-w', 'ad-h', 'ad-d'} <= set(got['moved'] + got['kept']) and not got['lost']
    assert [after[k]['value'] for k in ('ad-w', 'ad-h', 'ad-d')] == ['50.0', '50.0', '10.0']
    assert after['ad-w']['x2'] - after['ad-w']['x1'] > _sizes(disc)['ad-w']['x2'] - _sizes(disc)['ad-w']['x1']


def test_a_size_typed_over_the_models_goes(disc, tmp_path):
    """ADR-319: only the model says how large the part is."""
    _sizes(disc)['ad-w']['value'] = '40 MAX'
    doc, _got = _update(disc, _disc(str(tmp_path / 'b.step'), 25.0))
    assert _sizes(doc)['ad-w'].get('value') in (None, '50.0') and _sizes(doc)['ad-h']['value'] == '50.0'


def test_an_end_that_sits_on_a_line_near_the_corner_follows_too(disc, tmp_path):
    """The fuel hanger: one end was on the flange's chamfer, half a millimetre from the outline's corner."""
    size = _sizes(disc)['ad-w']
    size['anchors']['p1'] = {'kind': 'vertex', 'dirs': [0.0, 90.0, 315.0], 'u': size['anchors']['p1']['u'],
                             'v': size['anchors']['p1']['v'] + 0.05}
    doc, got = _update(disc, _disc(str(tmp_path / 'b.step'), 20.0, hole=True))
    assert not got['lost'] and _sizes(doc)['ad-w']['value'] == '40.0'
