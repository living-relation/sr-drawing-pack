"""ADR-298: parts were added to an assembly and the engineer clicks Rebuild. Seen in work Fusion 2026-12-25: the views lay on top of
each other and the new parts had no balloon."""
import copy
import threading

import pytest

from drawing_editor import links
from sheet2d.commands import execute
from sheet2d.partpick import balloon_tip
from sheet2d.model import DrawingDocument
from test_background_views import _wait
from test_balloons_follow_parts import _model, _off, _on, _plan

PLATE, BLOCK, PIN = ('Plate', (0, 0, 0, 120, 80, 10)), ('Block', (10, 10, 10, 40, 40, 40)), ('Pin', (70, 20, 10, 80, 30, 40))
ELSEWHERE = ('Pin', (100, 60, 10, 110, 70, 40)), ('Plate', (0, 0, 0, 120, 80, 10)), ('Block', (45, 10, 10, 75, 40, 40))     # in another order in the file
TOWER, ARM = ('Tower', (90, 10, 10, 115, 70, 190)), ('Arm', (-110, 20, 0, 0, 50, 20))
NUMBERS = {'Plate': 'PRT-0001', 'Block': 'PRT-0002', 'Pin': 'PRT-0003', 'Tower': 'PRT-0004', 'Arm': 'PRT-0005', 'Inside': 'PRT-0006'}
LIFTS = dict(zip(NUMBERS, (0, 60, 120, 180, 240, 300)))


@pytest.fixture(scope='module')
def models(tmp_path_factory):
    at = tmp_path_factory.mktemp('grown')
    return {'was': _model(at / 'was.step', PLATE, BLOCK, PIN),
            'more': _model(at / 'more.step', PLATE, BLOCK, PIN, TOWER, ARM),
            'elsewhere': _model(at / 'elsewhere.step', *ELSEWHERE),
            'inside': _model(at / 'inside.step', PLATE, BLOCK, PIN, ('Inside', (15, 15, 15, 20, 20, 20)))}


def _rows(*names):
    return [{'component_name': n, 'description': n.upper(), 'part_number': NUMBERS[n], 'qty': 1} for n in names]


OLD, ALL = ('Plate', 'Block', 'Pin'), ('Plate', 'Block', 'Pin', 'Tower', 'Arm')


def _drawing(models, tmp_path, monkeypatch, exploded=False, background=False):
    """What SR Drawing makes of the first three parts, open in the editor."""
    from drawing_editor.first_explode import WANTED
    from drawing_editor.session import Session
    from generate_sheet import balloon_tips, place_overall_dims, tipped
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, parts_list_room
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// test stand-in\n')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    clear_view_geometry()
    rows, step = _rows(*OLD), models['was']
    doc, _report = build_step_sheet(step, 'FRAME', units='mm', keep=parts_list_room(rows))
    doc = execute(doc, 'bom_from_components', {'sheet': 's1', 'components': rows, 'anchor': 'above_title'})['document']
    doc = place_overall_dims(doc, False)
    doc = execute(doc, 'auto_balloons', {'sheet': 's1', 'components': tipped(rows, balloon_tips(doc, step)), 'layout': 'square',
                                         'skip_untargeted': True})['document']
    ses, lock = Session(doc, step=step), threading.Lock()
    if exploded:
        ses.doc['properties'][WANTED] = True
        ses.explode.start(wait=True)
        _plan(ses, LIFTS)
    if background:
        with lock:
            ses.views.start(lock)
    return ses, lock


def _rebuild(ses, lock, step, names):
    """The BOM and the model as a Rebuild brings them; then the page plans the exploded view."""
    with lock:
        ses.doc = execute(ses.doc, 'refresh_bom', {'components': _rows(*names)})['document']
        ses.step = step
        if ses.explode.sha:
            ses.explode.start(wait=True)
        ses.command('update_views')
    _wait(ses, lock) if ses.views.on() else None
    with lock:
        if ses.explode.sha:
            _plan(ses, LIFTS)
            ses.command('replan_exploded')
    _wait(ses, lock) if ses.views.on() else None


def _balloons(ses):
    """{part number: the views with a balloon on it}."""
    out = {}
    for sheet in ses.doc['sheets']:
        for b in sheet['elements']:
            if b['type'] == 'balloon':
                out.setdefault(b['bom_key'].replace('pn:', ''), []).append(b['view'])
    return out


def _middle(ses, vid):
    return links.centre(links.find_view(ses.doc, vid)[1])


def _wrong(ses):
    return [c['text'] for c in ses.scene()['sheet_checks'] if ' on top of ' in c['text'] or 'border' in c['text'] or ' is on ' in c['text']
            or 'alloon' in c['text']]


def test_views_that_ran_into_each_other_are_laid_out_again_and_new_parts_have_a_balloon(models, tmp_path, monkeypatch):
    ses, lock = _drawing(models, tmp_path, monkeypatch)
    assert _wrong(ses) == []
    before = copy.deepcopy(ses.doc)
    _rebuild(ses, lock, models['more'], ALL)
    assert _wrong(ses) == []
    assert _balloons(ses) == {pn: ['v_trimetric'] for pn in list(NUMBERS.values())[:5]}
    for b in [b for b in ses.doc['sheets'][0]['elements'] if b['type'] == 'balloon']:
        assert _on(ses, b['id']) == b['bom_key']            # each on its own part
    assert not any(row.get('balloon_new') for row in ses.doc['bom'])
    # a balloon the engineer deletes does not come back with the next Rebuild
    ses.command('delete_balloon', {'id': next(b['id'] for b in ses.doc['sheets'][0]['elements'] if b.get('bom_key') == 'pn:PRT-0005')})
    _rebuild(ses, lock, models['more'], ALL)
    assert 'PRT-0005' not in _balloons(ses)
    for _n in range(3):
        ses.command('undo')
    assert [_middle(ses, v) for v in ('v_front', 'v_trimetric')] == \
        [links.centre(links.find_view(before, v)[1]) for v in ('v_front', 'v_trimetric')] and len(_balloons(ses)) == 3


def test_a_size_that_ran_over_the_border_takes_the_other_side(models, tmp_path, monkeypatch):
    """Work Fusion, 2026-12-25: two parts more, the flat views moved to the left and the height printed over the border."""
    more = _model(tmp_path / 'taller.step', PLATE, BLOCK, PIN, ('Tower', (90, 10, 10, 115, 70, 56)), ('Arm', (-5, 20, 0, 0, 50, 16)))
    ses, lock = _drawing(models, tmp_path, monkeypatch)
    _rebuild(ses, lock, more, ALL)
    assert _wrong(ses) == [] and any('56' == str(e.get('value') or e.get('text')) for e in ses.doc['sheets'][0]['elements'] if e['id'] == 'ad-h')


def test_what_the_engineer_moved_stays(models, tmp_path, monkeypatch):
    ses, lock = _drawing(models, tmp_path, monkeypatch)
    ses.command('drag_view', {'id': 'v_trimetric', 'dx': 26, 'dy': -20})
    bid = next(b['id'] for b in ses.doc['sheets'][0]['elements'] if b.get('bom_key') == 'pn:PRT-0001')
    b, (ax, ay) = next(b for b in ses.doc['sheets'][0]['elements'] if b['id'] == bid), _tip(ses, bid)
    ses.command('move_balloon', {'id': bid, 'x': ax + 4.0, 'y': ay - 19.0, 'ax': b['ax'], 'ay': b['ay']})
    at, far = _middle(ses, 'v_trimetric'), _off(ses, bid)
    _rebuild(ses, lock, models['more'], ALL)
    assert _middle(ses, 'v_trimetric') == pytest.approx(at, abs=0.01) and _off(ses, bid) == pytest.approx(far, abs=0.01)
    assert not [t for t in _wrong(ses) if t.startswith(('FRONT', 'TOP', 'RIGHT is on top of FRONT', 'RIGHT is on top of TOP'))]
    ses.command('undo')
    # a flat view moved by hand: the flat views stay, and Checks says what lies on what
    ses.step = models['was']
    ses.command('move_items', {'ids': ['v_front'], 'dx': 3, 'dy': 2})
    where = [_middle(ses, v) for v in ('v_front', 'v_top', 'v_right')]
    _rebuild(ses, lock, models['more'], ALL)
    assert [_middle(ses, v) for v in ('v_front', 'v_top', 'v_right')] == [pytest.approx(w, abs=0.01) for w in where]
    assert any('TOP is on top of FRONT' in t for t in _wrong(ses)) and len(_balloons(ses)) == 5


def test_balloons_put_back_on_their_parts_go_along_with_their_view(models, tmp_path, monkeypatch):
    ses, lock = _drawing(models, tmp_path, monkeypatch)
    _rebuild(ses, lock, models['elsewhere'], OLD)
    ids = [b['id'] for b in ses.doc['sheets'][0]['elements'] if b['type'] == 'balloon']
    far = {b: _off(ses, b) for b in ids}
    ses.command('drag_view', {'id': 'v_trimetric', 'dx': 9.0, 'dy': -6.0})
    assert len(far) == 3 and all(_off(ses, b) == pytest.approx(far[b], abs=0.02) for b in far)


def _tip(ses, bid):
    return balloon_tip(DrawingDocument.from_dict(ses.doc), next(b for s in ses.doc['sheets'] for b in s['elements'] if b['id'] == bid))


@pytest.mark.parametrize('background', [True, False])
def test_an_exploded_view_that_outgrew_its_sheet_fits_again_and_takes_the_new_balloons(models, tmp_path, monkeypatch, background):
    ses, lock = _drawing(models, tmp_path, monkeypatch, exploded=True, background=background)
    try:
        view = next(el['id'] for el in links.views(ses.doc['sheets'][1]))
        assert _balloons(ses) == {pn: [view] for pn in list(NUMBERS.values())[:3]}
        _rebuild(ses, lock, models['more'], ALL)
        with lock:
            assert _balloons(ses) == {pn: [view] for pn in list(NUMBERS.values())[:5]} and _wrong(ses) == []
            ses.command('undo')                 # the BOM came in before, by the test's own hand
            ses.step = models['was']
            assert links.shown_scales(ses.doc)[view] == '1:1' and len(_balloons(ses)) == 3
    finally:
        ses.views.stop()


def _box(ses, vid):
    el = links.find_view(ses.doc, vid)[1]
    return el['x'], el['y'], el['x'] + el['w'], el['y'] + el['h']


def _exploded(models, tmp_path, monkeypatch):
    ses, lock = _drawing(models, tmp_path, monkeypatch, exploded=True)
    return ses, lock, next(el['id'] for el in links.views(ses.doc['sheets'][1]))


@pytest.mark.parametrize('dx, dy', [(10, 6), (-45, 0), (60, 25)])
def test_an_exploded_view_moved_by_hand_that_outgrew_its_sheet_fits_again_near_its_place(models, tmp_path, monkeypatch, dx, dy):
    """Work Fusion, 2026-12-26: moved by hand, two parts added, and it kept its scale, over the border and the title block."""
    ses, lock, view = _exploded(models, tmp_path, monkeypatch)
    middle = _middle(ses, view)
    ses.command('drag_view', {'id': view, 'dx': dx, 'dy': dy})
    at = _middle(ses, view)
    _rebuild(ses, lock, models['more'], ALL)
    now, box = _middle(ses, view), _box(ses, view)
    assert _wrong(ses) == [] and links.shown_scales(ses.doc)[view] != '1:1' and _balloons(ses) == {pn: [view] for pn in list(NUMBERS.values())[:5]}
    for k in (0, 1):            # where it was put, or against the edge of its room on that side
        assert now[k] == pytest.approx(at[k], abs=0.01) or (now[k] - at[k]) * (at[k] - middle[k]) < 0
    assert min(box) > 10


def test_a_scale_the_engineer_gave_an_exploded_view_stays(models, tmp_path, monkeypatch):
    ses, lock, view = _exploded(models, tmp_path, monkeypatch)
    ses.command('set_view_scale', {'id': view, 'scale': '1:1'})
    _rebuild(ses, lock, models['more'], ALL)
    assert links.shown_scales(ses.doc)[view] == '1:1' and any('border' in t for t in _wrong(ses))


def test_a_new_part_that_no_view_shows_is_a_line_in_checks_and_waits_for_nothing(models, tmp_path, monkeypatch):
    ses, lock = _drawing(models, tmp_path, monkeypatch)
    _rebuild(ses, lock, models['inside'], OLD + ('Inside',))
    assert _wrong(ses) == ['No balloon for BOM item 4'] and not any(row.get('balloon_new') for row in ses.doc['bom'])


def test_a_new_part_has_its_balloon_when_the_page_cannot_plan_the_exploded_view(models, tmp_path, monkeypatch):
    ses, lock = _drawing(models, tmp_path, monkeypatch, exploded=True)
    ses.doc = execute(ses.doc, 'refresh_bom', {'components': _rows(*ALL)})['document']
    ses.step = models['more']
    ses.explode.start(wait=True)
    ses.command('update_views')
    assert len(_balloons(ses)) == 3             # they wait for the exploded view
    ses.command('explode_plan', {'error': 'no plan'})
    got = _balloons(ses)
    assert set(got) == set(list(NUMBERS.values())[:5]) and all(v[0].startswith('v_') for k, v in got.items() if k in ('PRT-0004', 'PRT-0005'))


@pytest.mark.parametrize('dx, dy, most', [(12, -14, (7, 2)), (12, 20, (7, 36)), (40, 0, (0.01, 16)), (0, -60, (19, 25)), (-30, -20, (49, 0.01))])
def test_a_3d_view_moved_by_hand_goes_to_the_nearest_free_spot_when_it_grew(models, tmp_path, monkeypatch, dx, dy, most):
    """Work Fusion, 2026-12-26: it got the smaller scale and stayed on the revision table and over the border."""
    ses, lock = _drawing(models, tmp_path, monkeypatch)
    ses.command('drag_view', {'id': 'v_trimetric', 'dx': dx, 'dy': dy})
    at = _middle(ses, 'v_trimetric')
    _rebuild(ses, lock, models['more'], ALL)
    now = _middle(ses, 'v_trimetric')
    assert all(abs(now[k] - at[k]) <= most[k] for k in (0, 1))           # what lies in the way there, no more
    assert _wrong(ses) == [] and _balloons(ses) == {pn: ['v_trimetric'] for pn in list(NUMBERS.values())[:5]}


@pytest.mark.parametrize('kept', [False, True])         # True: a drawing whose sheet has the scale from before written down
def test_the_scale_box_follows_an_exploded_view_that_got_smaller(models, tmp_path, monkeypatch, kept):
    """Work Fusion, 2026-12-26: sheet 1 got a smaller scale too, and sheet 2's box kept the scale from before."""
    from sheet2d.model import sheet_scale
    ses, lock, view = _exploded(models, tmp_path, monkeypatch)
    before = links.shown_scales(ses.doc)
    if kept:
        ses.doc['sheets'][1]['scale'] = before[view]
    _rebuild(ses, lock, models['more'], ALL)
    now, doc = links.shown_scales(ses.doc), DrawingDocument.from_dict(ses.doc)
    assert now['v_front'] != before['v_front'] and now[view] != before[view]
    assert [sheet_scale(doc, s) for s in doc.sheets] == [now['v_front'], now[view]]
