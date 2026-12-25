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
        {'component_name': 'Plate', 'description': 'Plate', 'mfr_pn': 'PL-80x50', 'qty': 1},    # bought: its maker's number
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
    ids, (u0, u1, v0, v1), _n = picture(ses.step, doc, el, geom)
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


def test_a_balloon_goes_beside_the_automatic_ones(boxes, tmp_path, monkeypatch):
    ses = _session(boxes, tmp_path, monkeypatch)
    ses.panel.start(wait=True)
    made = ses.command('place_model_view', {'view': 'trimetric', 'x': 200.0, 'y': 150.0})
    x, y = _point_on(ses, made['id'], 0)
    tips = {ses.doc['bom'][0]['key']: {'x': x, 'y': y}}
    ses.doc = execute(ses.doc, 'auto_balloons', {'sheet': ses.doc['sheets'][0]['id'], 'view': made['id'], 'tips': tips, 'skip_untargeted': True})['document']
    x, y = _point_on(ses, made['id'], 1)
    mine = _balloon(ses, ses.command('balloon_part', {'view': made['id'], 'x': x, 'y': y})['id'])
    auto = next(e for e in ses.doc['sheets'][0]['elements'] if e['type'] == 'balloon' and e.get('auto'))
    assert np.hypot(mine['x'] - auto['x'], mine['y'] - auto['y']) > 10.0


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


def _made_section(ses, cut, flip=False):
    """A section of the top view along `cut`, given in model (x, y)."""
    from drawing_editor import links
    from sheet2d.model import DrawingDocument
    from sheet2d.partpick import _frame, _geom
    ses.panel.start(wait=True)
    ses.doc['sheets'][0]['scale'] = '1:1'
    top = ses.command('place_model_view', {'view': 'top', 'x': 120.0, 'y': 180.0})
    _s, el = links.find_view(ses.doc, top['id'])
    to_sheet = _frame(DrawingDocument.from_dict(ses.doc), el, _geom(el))[1]
    made = ses.command('add_section_view', {'parent': top['id'], 'cut': [list(to_sheet(*p)) for p in cut],
                                            'x': 300.0, 'y': 150.0, 'flip': flip})
    return made


def _spot(ses, vid, point):
    """The sheet point where model point (x, y, z) lies on view `vid`."""
    from drawing_editor import links
    from sheet2d.model import DrawingDocument
    from sheet2d.partpick import _frame, _geom, view_basis
    _s, el = links.find_view(ses.doc, vid)
    doc, geom = DrawingDocument.from_dict(ses.doc), _geom(el)
    _t, right, up = view_basis(doc, el, geom)
    return _frame(doc, el, geom)[1](float(np.dot(point, right)), float(np.dot(point, up)))


def _name_at(ses, vid, point):
    x, y = _spot(ses, vid, point)
    return ses.command('part_at', {'view': vid, 'x': x, 'y': y})['name']


def test_a_section_view_takes_balloons_on_what_the_cut_shows(boxes, tmp_path, monkeypatch):
    ses = _session(boxes, tmp_path, monkeypatch)
    made = _made_section(ses, [(-5, 25), (85, 25)])         # through the Plate, the Block and the Pin
    assert _name_at(ses, made['id'], (25, 25, 20)) == 'Block'        # on the cut faces, hatched on the sheet
    assert _name_at(ses, made['id'], (60, 25, 25)) == 'Pin'
    assert _name_at(ses, made['id'], (48, 25, 5)) == 'Plate'
    assert _name_at(ses, made['id'], (48, 25, 25)) == ''
    x, y = _spot(ses, made['id'], (60, 25, 25))
    b = ses.command('balloon_part', {'view': made['id'], 'x': x, 'y': y})
    assert b['item'] == 3 and b['bom_key'] == 'pn:PRT-0102'
    tip = _drawn_tip(ses, b['id'])
    ses.command('drag_view', {'id': made['id'], 'dx': 20.0, 'dy': 5.0})
    moved = _drawn_tip(ses, b['id'])
    assert abs(moved[0] - tip[0] - 20.0) < 1e-6 and abs(moved[1] - tip[1] - 5.0) < 1e-6


@pytest.mark.parametrize('flip', [False, True])
def test_a_part_on_the_side_taken_away_takes_no_balloon(boxes, tmp_path, monkeypatch, flip):
    ses = _session(boxes, tmp_path, monkeypatch)
    made = _made_section(ses, [(-5, 45), (85, 45)], flip)   # behind the Block and the Pin, through the Plate only
    seen = _name_at(ses, made['id'], (25, 25, 20)), _name_at(ses, made['id'], (60, 25, 25))
    assert _name_at(ses, made['id'], (48, 45, 5)) == 'Plate'
    assert seen in (('', ''), ('Block', 'Pin'))
    from drawing_editor import links
    from sheet2d.viewsheet import view_geometry
    toward = view_geometry(links.find_view(ses.doc, made['id'])[1]['geom'])['section']['toward']
    assert (seen == ('', '')) == (toward[1] < 0)            # looking along +Y the two are taken away


def test_a_stepped_section_reads_each_leg_at_its_own_depth(boxes, tmp_path, monkeypatch):
    from drawing_editor import links
    from sheet2d.viewsheet import view_geometry
    for flip in (False, True):
        ses = _session(boxes, tmp_path, monkeypatch)
        made = _made_section(ses, [(-5, 25), (47, 25), (47, 45), (85, 45)], flip)
        toward = view_geometry(links.find_view(ses.doc, made['id'])[1]['geom'])['section']['toward']
        assert _name_at(ses, made['id'], (25, 25, 20)) == 'Block'
        assert _name_at(ses, made['id'], (70, 45, 5)) == 'Plate'
        assert _name_at(ses, made['id'], (60, 25, 25)) == ('' if toward[1] < 0 else 'Pin')


def test_a_detail_view_takes_balloons_inside_its_circle(boxes, tmp_path, monkeypatch):
    from drawing_editor import links
    ses = _session(boxes, tmp_path, monkeypatch)
    made = _made_section(ses, [(-5, 25), (85, 25)])
    cx, cy = _spot(ses, made['id'], (60, 25, 12))
    det = ses.command('add_detail_view', {'parent': made['id'], 'cx': cx, 'cy': cy, 'r': 6.0, 'x': 300.0, 'y': 60.0})
    assert _name_at(ses, det['id'], (60, 25, 14)) == 'Pin' and _name_at(ses, det['id'], (60, 25, 8)) == 'Plate'
    assert _name_at(ses, det['id'], (25, 25, 20)) == ''     # outside the circle, though the source shows it
    x, y = _spot(ses, det['id'], (60, 25, 14))
    b = ses.command('balloon_part', {'view': det['id'], 'x': x, 'y': y})
    assert b['item'] == 3
    # The bubble stands outside the detail's circle.
    _s, el = links.find_view(ses.doc, det['id'])
    ball = _balloon(ses, b['id'])
    mid = float(el['x']) + float(el['w']) / 2.0, float(el['y']) + float(el['h']) / 2.0
    assert np.hypot(ball['x'] - mid[0], ball['y'] - mid[1]) > float(el['w']) / 2.0


def test_new_balloons_on_one_view_do_not_tangle(boxes, tmp_path, monkeypatch):
    from sheet2d.callouts import balloon_counts, _through
    ses = _session(boxes, tmp_path, monkeypatch)
    made = _made_section(ses, [(-5, 25), (85, 25)])
    for point in ((25, 25, 20), (25, 25, 5), (30, 25, 15), (60, 25, 25), (60, 25, 5), (20, 25, 15)):
        x, y = _spot(ses, made['id'], point)
        ses.command('balloon_part', {'view': made['id'], 'x': x, 'y': y})
    placed = [(e['x'], e['y'], e['ax'], e['ay']) for e in ses.doc['sheets'][0]['elements'] if e.get('type') == 'balloon']
    counts = balloon_counts(placed, 5.2)
    assert counts['placed'] == 6 and counts['overlaps'] == 0 and counts['crossings'] == 0
    assert not [1 for a in placed for b in placed if a is not b and _through(a, b, 5.2)]


def test_the_detail_outline_is_where_its_lines_end():
    from sheet2d.detail import draw_detail_outline

    class Paper(object):
        def pl(self, pts, style, closed=False):
            self.pts = pts
    paper = Paper()
    d = {'boundary': 'circle', 'cx': 50.0, 'cy': 50.0, 'r': 14.0}
    draw_detail_outline(paper, d, {'x': 100.0, 'y': 100.0, 'w': 56.0, 'h': 56.0}, 2.0)
    assert max(p[0] for p in paper.pts) == pytest.approx(156.0)


def test_a_balloon_keeps_off_the_circle_that_marks_a_detail(boxes, tmp_path, monkeypatch):
    from sheet2d.model import DrawingDocument, find_element
    from sheet2d.partpick import bubble_spot
    ses = _session(boxes, tmp_path, monkeypatch)
    made = _made_section(ses, [(-5, 25), (85, 25)])
    x, y = _spot(ses, made['id'], (25, 25, 20))
    doc = DrawingDocument.from_dict(ses.doc)
    sheet, view = find_element(doc, made['id'])
    bx, by = bubble_spot(ses.step, doc, view, x, y)
    r = ((bx - x) ** 2 + (by - y) ** 2) ** 0.5                  # a mark that runs right through that bubble
    sheet['elements'].append({'id': 'mark1', 'type': 'view', 'kind': 'detail', 'parent': made['id'], 'letter': 'B',
                              'x': 300.0, 'y': 150.0, 'w': 40.0, 'h': 40.0,
                              'detail': {'boundary': 'circle', 'cx': x, 'cy': y, 'r': r}})
    bx, by = bubble_spot(ses.step, doc, view, x, y)
    assert abs(((bx - x) ** 2 + (by - y) ** 2) ** 0.5 - r) >= 6.2


def test_a_new_detail_moves_the_balloons_its_circle_lands_on(boxes, tmp_path, monkeypatch):
    """BACKLOG 2026-12-22 (ADR-234): the circle goes where the engineer drew it, so the balloon makes room."""
    from sheet2d.partpick import on_detail_mark
    ses = _session(boxes, tmp_path, monkeypatch)
    made = _made_section(ses, [(-5, 25), (85, 25)])
    ids = []
    for point in ((25, 25, 5), (60, 25, 5)):
        x, y = _spot(ses, made['id'], point)
        ids.append(ses.command('balloon_part', {'view': made['id'], 'x': x, 'y': y})['id'])
    hit, far = dict(_balloon(ses, ids[0])), dict(_balloon(ses, ids[1]))
    r = 5.0
    det = ses.command('add_detail_view', {'parent': made['id'], 'cx': hit['x'] - r, 'cy': hit['y'], 'r': r, 'x': 300.0, 'y': 60.0})
    assert det['balloons_moved'] == [ids[0]]
    now = _balloon(ses, ids[0])
    mark = [e for s in ses.doc['sheets'] for e in s['elements'] if e['id'] == det['id']]
    assert on_detail_mark(mark, hit['x'], hit['y'], 5.2) and not on_detail_mark(mark, now['x'], now['y'], 5.2)
    assert (now['ax'], now['ay'], now.get('link')) == (hit['ax'], hit['ay'], hit.get('link'))      # the same part
    assert _balloon(ses, ids[1]) == far
    ses.command('undo')                                                 # one step, with the detail
    assert _balloon(ses, ids[0]) == hit
