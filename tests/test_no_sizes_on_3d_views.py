"""Sizes only where the feature is parallel to the screen (handbuilt-cad DRAWING-RULES 49, template e80420183fc2; ADR-302)."""
import math

import pytest

from drawing_editor.sheetchecks import drafting
from sheet2d import anchors
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.project import basis_of
from sheet2d.viewsheet import register_view_geometry

BOX = [(0, 0), (60, 0), (60, 40), (0, 40), (0, 0)]


def _doc(tag, name='front', pts=BOX, bom=False, **geom):
    lines = [{'kind': 'poly', 'style': 'vis', 'pts': [a, b]} for a, b in zip(pts, pts[1:])]
    lines.append({'kind': 'circle', 'c': (20.0, 20.0), 'r': 5.0, 'style': 'vis'})
    key = register_view_geometry('no3d-%s' % tag, dict({'name': name, 'extent': (0.0, 60.0, 0.0, 40.0), 'lines': lines}, **geom))
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    if bom:
        doc = execute(doc, 'add_bom_row', {'key': 'p1', 'pn': 'PRT-0001', 'desc': 'Box', 'qty': 1})['document']
    return execute(doc, 'place_view', {'sheet': 's1', 'id': 'v', 'x': 100.0, 'y': 100.0, 'w': 60.0, 'h': 40.0, 'geom': key, 'scale': '1:1'})['document']


def _lines(doc, slopes=None):
    return [c['text'] for c in drafting(DrawingDocument.from_dict(doc), slopes=slopes) if '3D view' in c['text'] or 'angle in the model' in c['text']]


SIZES = {
    'a length': ('smart_dimension', {'picks': [{'x': 100, 'y': 100}, {'x': 160, 'y': 100}], 'at': {'x': 130, 'y': 90}}),
    'an angle': ('smart_dimension', {'picks': [{'x': 130, 'y': 100}, {'x': 100, 'y': 130}], 'at': {'x': 110, 'y': 110}}),
    'a circle': ('smart_dimension', {'picks': [{'x': 125, 'y': 120}], 'at': {'x': 170, 'y': 150}}),
    'a length by its ends': ('place_dimension', {'x1': 100, 'y1': 100, 'x2': 160, 'y2': 100, 'offset': -10}),
    'a hole callout': ('place_hole_callout', {'dia': 10, 'x': 170, 'y': 150, 'ax': 125, 'ay': 120}),
}


@pytest.mark.parametrize('what', SIZES)
@pytest.mark.parametrize('name', ('trimetric', 'isometric'))
def test_no_size_goes_on_a_3d_view_by_hand_either(what, name):
    command, args = SIZES[what]
    with pytest.raises(ValueError, match='no sizes on a 3D view.*front, top or side view'):
        execute(_doc('%s-%s' % (name, what), name), command, dict(args, sheet='s1'))
    execute(_doc('front-%s' % what), command, dict(args, sheet='s1'))      # the same picks on the front view are fine


def test_the_live_preview_says_why():
    command, args = SIZES['a length']
    got = execute(_doc('preview', 'trimetric'), 'smart_preview', dict(args, sheet='s1'))
    assert got['result']['svg'] == '' and 'no sizes on a 3D view' in got['result']['wait']


def test_a_section_cut_at_an_angle_is_no_3d_view():
    c, s = math.cos(math.radians(35)), math.sin(math.radians(35))
    sec = {'origin': (0, 0, 0), 'toward': (s, 0, c), 'up': (0, 1, 0)}
    doc = _doc('cut', 'section', section=sec)
    command, args = SIZES['a length']
    got = execute(doc, command, dict(args, sheet='s1'))
    assert got['result']['value'] == pytest.approx(60.0)


def _old_size(doc):
    """A drawing from before the rule: a length on its 3D view."""
    doc['sheets'][0]['elements'].append(
        {'id': 'd1', 'type': 'dim', 'measure': 'linear', 'orient': 'aligned', 'view': 'v', 'x1': 100.0, 'y1': 100.0, 'x2': 160.0, 'y2': 100.0, 'offset': -10.0})
    return doc


@pytest.mark.parametrize('bom', (False, True))
def test_checks_lists_a_size_an_older_drawing_has_there(bom):
    doc = _old_size(_doc('old-%s' % bom, 'trimetric', bom=bom))
    assert len(_lines(doc)) == 1 and 'is on a 3D view: give it in a view that looks straight at its feature' in _lines(doc)[0]
    execute(doc, 'move_annotation', {'id': 'd1', 'x': 130, 'y': 80})            # its text can still be dragged


def test_notes_and_flags_stay_the_engineers_call_with_a_line_in_checks():
    doc = _doc('note', 'trimetric')
    doc = execute(doc, 'add_note', {'key': 'n1', 'text': 'DEBURR'})['document']
    doc = execute(doc, 'place_note_flag', {'sheet': 's1', 'id': 'f1', 'note_key': 'n1', 'x': 180, 'y': 150, 'ax': 160, 'ay': 140})['document']
    doc = execute(doc, 'place_text_note', {'sheet': 's1', 'id': 't1', 'text': 'THIS FACE', 'x': 180, 'y': 120, 'ax': 160, 'ay': 120})['document']
    assert len(_lines(doc)) == 2 and all('points at a 3D view' in line for line in _lines(doc))
    asm = execute(_doc('asm', 'trimetric', bom=True), 'add_note', {'key': 'n1', 'text': 'GREASE'})['document']
    asm = execute(asm, 'place_note_flag', {'sheet': 's1', 'id': 'f1', 'note_key': 'n1', 'x': 180, 'y': 150, 'ax': 160, 'ay': 140})['document']
    assert _lines(asm) == []


# ---------------------------------------------------------------- angles
WEDGE = [(0, 0), (60, 0), (60, 10), (30, 40), (0, 40), (0, 0)]       # its sloping side runs (60, 10) to (30, 40)


def _angle(tag):
    doc = _doc(tag, 'front', WEDGE)
    return execute(doc, 'smart_dimension', {'sheet': 's1', 'id': 'a1', 'picks': [{'x': 145, 'y': 125}, {'x': 115, 'y': 140}],
                                            'at': {'x': 140, 'y': 145}})['document']


def _at(u, v, depth):
    toward, right, up = basis_of('front')
    return [u * right[i] + v * up[i] + depth * toward[i] for i in range(3)]


def test_an_angle_is_listed_only_when_its_side_runs_into_the_view():
    doc = _angle('true')
    deep, flat = [_at(60, 10, 0), _at(30, 40, 25)], [_at(60, 10, 5), _at(30, 40, 5)]
    assert _lines(doc, ([deep], [])) == ['Dimension 135\u00b0 is not the angle in the model, because its sides are not parallel to this view: '
                                         'give it in a view or section that looks straight at it']
    assert _lines(doc, ([flat], [])) == [] and _lines(doc, ([deep, flat], [])) == []        # one of the edges there is parallel
    toward, right, up = basis_of('front')
    n = [(right[i] + up[i]) / math.sqrt(2) for i in range(3)]
    assert _lines(doc, ([deep], [[n, 70 / math.sqrt(2)]])) == []        # a face seen on its edge shows its own slope
    assert _lines(doc, None) == [] and _lines(doc, ([], [])) == []


def test_the_model_gives_its_sloping_edges_and_faces(tmp_path):
    pytest.importorskip('OCP')
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeWedge
    from vieweng.holes import slopes
    edges, planes = slopes(BRepPrimAPI_MakeWedge(40.0, 20.0, 30.0, 10.0, 5.0, 30.0, 25.0).Shape())
    assert len(edges) == 4 and len(planes) == 4            # a cut-off pyramid: four leaning corners, four leaning sides
    assert all(sum(abs(p - q) > 1e-6 for p, q in zip(*e)) >= 2 for e in edges)
    n, d = planes[0]
    assert sum(c * c for c in n) == pytest.approx(1.0) and anchors.NO_SIZE.startswith('no sizes')
