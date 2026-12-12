"""Balloons on parts in any view, exploded views included (ADR-131, ADR-100): the part under the click finds its BOM
row, the balloon shows that row's item number, follows a renumbered BOM, and its leader stays on the part when the
part's explode steps change or the view moves."""
import numpy as np
import pytest

from sheet2d.commands import execute
from test_exploded_views import _boxes_step, _variant


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


@pytest.fixture(scope='module')
def boxes(tmp_path_factory):
    return _boxes_step(str(tmp_path_factory.mktemp('pb') / 'boxes.step'))


def _session(step, tmp_path, monkeypatch):
    from drawing_editor.session import Session
    from sheet2d.viewsheet import clear_view_geometry
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// test stand-in\n')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    clear_view_geometry()
    doc, sheet = _go(None, 'add_sheet')
    # The BOM as the SR Drawing flow makes it: one row per component name; Block and Pin have part numbers.
    doc, _ = _go(doc, 'bom_from_components', components=[
        {'component_name': 'Plate', 'description': 'Plate', 'qty': 1},
        {'component_name': 'Block', 'description': 'Machined block', 'part_number': 'PRT-0101', 'qty': 1},
        {'component_name': 'Pin', 'description': 'Pin', 'part_number': 'PRT-0102', 'qty': 1}])
    return Session(doc, step=step)


def _point_on(ses, vid, solid):
    """A sheet point well inside `solid` on view `vid`."""
    from drawing_editor import links
    from sheet2d.model import DrawingDocument
    from sheet2d.partpick import _frame, _geom, picture
    _s, el = links.find_view(ses.doc, vid)
    doc = DrawingDocument.from_dict(ses.doc)
    geom = _geom(el)
    ids, (u0, u1, v0, v1), _n = picture(ses.step, el, geom)
    rows, cols = np.nonzero(ids == solid)
    k = np.argmin((rows - rows.mean()) ** 2 + (cols - cols.mean()) ** 2)
    h, w = ids.shape
    u = u0 + (cols[k] + 0.5) / w * (u1 - u0)
    v = v1 - (rows[k] + 0.5) / h * (v1 - v0)
    return _frame(doc, el, geom)[1](u, v)


def _balloon(ses, bid):
    return next(el for s in ses.doc['sheets'] for el in s['elements'] if el.get('id') == bid)


def _drawn_tip(ses, bid):
    from sheet2d.model import DrawingDocument
    from sheet2d.partpick import balloon_tip
    return balloon_tip(DrawingDocument.from_dict(ses.doc), _balloon(ses, bid))


def test_bom_rows_keep_their_component_names():
    from sheet2d.callouts import rollup_components
    rows, _t = rollup_components([{'component_name': 'Pin', 'part_number': 'PRT-1', 'qty': 2},
                                  {'component_name': 'Pin B', 'part_number': 'PRT-1'}])
    assert len(rows) == 1 and rows[0]['names'] == ['Pin', 'Pin B'] and rows[0]['key'] == 'pn:PRT-1'


def test_a_part_name_finds_its_bom_row():
    from sheet2d.model import DrawingDocument
    from sheet2d.partpick import bom_key_of
    doc, _ = _go(None, 'bom_from_components', components=[
        {'component_name': 'Bracket', 'part_number': 'PRT-7'}, {'name': 'Nut'}])
    d = DrawingDocument.from_dict(doc)
    assert bom_key_of(d, 'Bracket:2') == 'pn:PRT-7'      # Fusion's instance number is not part of the name
    assert bom_key_of(d, 'Nut') == 'name:Nut' and bom_key_of(d, 'Washer') is None


def test_balloon_on_a_part_of_a_normal_view_takes_its_bom_item(boxes, tmp_path, monkeypatch):
    from sheet2d.model import DrawingDocument, item_of
    ses = _session(boxes, tmp_path, monkeypatch)
    ses.panel.start(wait=True)
    made = ses.command('place_model_view', {'view': 'trimetric', 'x': 200.0, 'y': 150.0})
    x, y = _point_on(ses, made['id'], 1)                   # solid 1 is the Block
    got = ses.command('part_at', {'view': made['id'], 'x': x, 'y': y})
    assert got['name'] == 'Block' and got['bom_key'] == 'pn:PRT-0101' and got['item'] == 2
    b = ses.command('balloon_part', {'view': made['id'], 'x': x, 'y': y})
    assert b['item'] == 2 and b['bom_key'] == 'pn:PRT-0101'
    el = _balloon(ses, b['id'])
    assert el['link']['solid'] == 1 and el['view'] == made['id']
    # A renumbered BOM renumbers the balloon (ADR-100): the Plate row goes, the Block becomes item 1.
    ses.doc = execute(execute(ses.doc, 'remove_bom_row', {'key': ses.doc['bom'][0]['key']})['document'], 'renumber_bom', {})['document']
    assert item_of(DrawingDocument.from_dict(ses.doc), _balloon(ses, b['id'])['bom_key']) == 1
    # The view moves: the leader tip moves with it, onto the same part.
    tip0 = _drawn_tip(ses, b['id'])
    ses.command('drag_view', {'id': made['id'], 'dx': 30.0, 'dy': -10.0})
    tip1 = _drawn_tip(ses, b['id'])
    assert abs(tip1[0] - tip0[0] - 30.0) < 1e-6 and abs(tip1[1] - tip0[1] + 10.0) < 1e-6
    # Empty paper is no part.
    with pytest.raises(ValueError, match='no part there'):
        ses.command('balloon_part', {'view': made['id'], 'x': 5.0, 'y': 5.0})


def test_balloon_on_an_exploded_view_follows_its_part_when_the_steps_change(boxes, tmp_path, monkeypatch):
    from drawing_editor import links
    from sheet2d.partpick import part_at
    from sheet2d.model import DrawingDocument
    ses = _session(boxes, tmp_path, monkeypatch)
    ses.explode.start(wait=True)
    ses.command('explode_plan', {'plan': {'version': 1, 'model': 'k', 'parts': 3, 'variants': [_variant()]}})
    made = ses.command('place_exploded_view', {'variant': 'all', 'x': 200.0, 'y': 150.0})
    x, y = _point_on(ses, made['id'], 2)                   # the Pin, lifted 20 and moved 30 along X
    b = ses.command('balloon_part', {'view': made['id'], 'x': x, 'y': y})
    assert b['item'] == 3 and b['name'] == 'Pin'
    assert abs(_drawn_tip(ses, b['id'])[0] - x) < 1e-3
    # The 3D window lifts the Pin 80 mm higher: the leader tip rides up with it and still lands on the Pin.
    data = ses.command('explode_editor_data', {'id': made['id']})
    paths = dict(data['paths'], **{'2': data['paths']['2'] + [[0, 0, 80]]})
    ses.command('set_explode_steps', {'id': made['id'], 'paths': paths, 'picks': {}, 'edited': {'2': 'Pin'},
                                      'lines': {'simple': [], 'all': []}})
    tx, ty = _drawn_tip(ses, b['id'])
    _s, el = links.find_view(ses.doc, made['id'])
    on = part_at(ses.step, DrawingDocument.from_dict(ses.doc), el, tx, ty)
    assert on['solid'] == 2 and on['bom_key'] == 'pn:PRT-0102'
