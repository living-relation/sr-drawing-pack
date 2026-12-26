"""After a model change every balloon is back on its own part, in every view (ADR-131). Seen in work Fusion 2026-12-25 on a machine
whose block was made thicker and whose spacer moved: the balloons of the exploded view kept their old spots, two of them in empty space."""
import copy
import math
import threading

import pytest

from drawing_editor import links
from sheet2d.drawingfile import step_fingerprint
from sheet2d.model import DrawingDocument
from sheet2d.partpick import _frame, picture
from sheet2d.render import out_of_date
from sheet2d.viewsheet import view_geometry
from vieweng.owners import on_a_part
from test_background_views import _wait
from test_part_balloons import _balloon, _drawn_tip, _point_on, _session


def _model(path, *parts):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    tp.write_step(str(path), [(BRepPrimAPI_MakeBox(gp_Pnt(*b[:3]), gp_Pnt(*b[3:])).Shape(), name) for name, b in parts])
    return str(path)


PLATE, BLOCK, PIN = ('Plate', (0, 0, 0, 80, 50, 10)), ('Block', (10, 10, 10, 40, 40, 30)), ('Pin', (55, 20, 10, 65, 30, 40))


@pytest.fixture(scope='module')
def models(tmp_path_factory):
    """The machine; then its parts in another order in the file, the block and the pin elsewhere; then the pin inside the block."""
    at = tmp_path_factory.mktemp('follow')
    return {'was': _model(at / 'was.step', PLATE, BLOCK, PIN),
            'moved': _model(at / 'moved.step', ('Pin', (5, 38, 10, 15, 48, 40)), ('Block', (45, 5, 10, 75, 35, 32)), PLATE),
            'lid': _model(at / 'lid.step', PLATE, BLOCK, PIN, ('Lid', (0, 0, 40, 80, 50, 50))),
            'inside': _model(at / 'inside.step', PLATE, BLOCK, ('Pin', (20, 20, 12, 24, 24, 20)))}


def _plan(ses, lifts):
    """The page's plan: each part moves up by its own height."""
    names = ses.explode.copy['names']
    paths = [['p%d' % i, [[0, 0, lifts[n]]]] for i, n in enumerate(names)]
    ses.command('explode_plan', {'plan': {'version': 1, 'model': ses.step, 'parts': len(names), 'variants': [
        {'id': 'all', 'label': 'Exploded', 'partIds': None, 'paths': paths, 'lines': {'simple': [], 'all': []}}]}})


def _on(ses, bid):
    """The BOM row of the part the balloon's leader ends on."""
    x, y = _drawn_tip(ses, bid)
    return ses.command('part_at', {'view': _balloon(ses, bid)['view'], 'x': x, 'y': y})['bom_key']


def _off(ses, bid):
    """How far the bubble is from its arrow."""
    return tuple(b - t for b, t in zip((_balloon(ses, bid)['x'], _balloon(ses, bid)['y']), _drawn_tip(ses, bid)))


def _drawing(models, tmp_path, monkeypatch, background):
    """A flat view and an exploded view with a balloon on every part, one of them placed by the program."""
    ses, lock = _session(models['was'], tmp_path, monkeypatch), threading.Lock()
    ses.panel.start(wait=True)
    ses.explode.start(wait=True)
    ses.doc['properties']['scale'] = '1:1'       # as every drawing SR Drawing makes has one
    top = ses.command('place_model_view', {'view': 'top', 'x': 90.0, 'y': 190.0})['id']
    _plan(ses, {'Plate': 0, 'Block': 40, 'Pin': 80})
    ex = ses.command('place_exploded_view', {'variant': 'all', 'x': 270.0, 'y': 170.0})['id']
    made = {}
    for vid in (top, ex):
        for solid in range(3):
            x, y = _point_on(ses, vid, solid)
            bid = ses.command('balloon_part', {'view': vid, 'x': x, 'y': y})['id']
            made[vid, _balloon(ses, bid)['bom_key']] = bid
    assert len({key for _v, key in made}) == 3
    _balloon(ses, made[ex, 'pn:PRT-0101'])['auto'] = _balloon(ses, made[top, 'pn:PRT-0101'])['auto'] = True
    if background:
        with lock:
            ses.views.start(lock)
    return ses, lock, top, ex, made


def _new_model(ses, lock, step, lifts):
    with lock:
        ses.step = step
        ses.explode.start(wait=True)
        ses.command('update_views')
    _wait(ses, lock) if ses.views.on() else None
    with lock:
        _plan(ses, lifts)
        ses.command('replan_exploded')
    _wait(ses, lock) if ses.views.on() else None


@pytest.mark.parametrize('background', [True, False])
def test_every_balloon_is_on_its_own_part_after_the_model_changed(models, tmp_path, monkeypatch, background):
    ses, lock, top, ex, made = _drawing(models, tmp_path, monkeypatch, background)
    try:
        _balloon(ses, made[top, 'pn:PRT-0101']).update(zip('xy', _point_on(ses, top, 2)))        # where the block will be
        spots = {bid: _off(ses, bid) for bid in made.values()}
        _new_model(ses, lock, models['moved'], {'Plate': 0, 'Block': 40, 'Pin': 80})
        with lock:
            assert {bid: _on(ses, bid) for bid in made.values()} == {bid: key for (_v, key), bid in made.items()}
            assert not [w for w in ses.model_checks() if 'alloon' in w]
            # a bubble the engineer placed keeps its distance from its arrow; the program's own finds a free spot by the part
            autos = {vid: made[vid, 'pn:PRT-0101'] for vid in (top, ex)}
            for b in set(spots) - set(autos.values()):
                if _drawn_tip(ses, b)[1] + spots[b][1] < 279.4 - 15.2:      # else it would hang over the top of the sheet
                    assert _off(ses, b) == pytest.approx(spots[b], abs=0.01)
                assert _balloon(ses, b)['y'] < 279.4 - 15.1
            assert not any(_off(ses, b) == pytest.approx(spots[b], abs=0.01) for b in autos.values())
            for vid, b in autos.items():
                assert ses.command('part_at', {'view': vid, 'x': _balloon(ses, b)['x'], 'y': _balloon(ses, b)['y']})['bom_key'] is None
            ses.command('undo')                 # the views and the new plan are one step
            ses.step = models['was']
            assert {bid: _on(ses, bid) for bid in made.values()} == {bid: key for (_v, key), bid in made.items()}
    finally:
        ses.views.stop()


@pytest.mark.parametrize('background', [True, False])
def test_a_balloon_the_program_made_and_the_engineer_moved_stays_by_its_part(models, tmp_path, monkeypatch, background):
    """In work Fusion 2026-12-25 a part moved 15 mm, and the balloon the engineer had dragged went back to a spot of the program's."""
    ses, lock, top, ex, made = _drawing(models, tmp_path, monkeypatch, background)
    try:
        mine = {}
        with lock:
            for vid in (top, ex):
                bid = made[vid, 'pn:PRT-0101']
                b, (ax, ay) = _balloon(ses, bid), _drawn_tip(ses, bid)
                ses.command('move_balloon', {'id': bid, 'x': ax + 9.0, 'y': ay + 61.0, 'ax': b['ax'], 'ay': b['ay']})
                mine[bid] = _off(ses, bid)
        _new_model(ses, lock, models['moved'], {'Plate': 0, 'Block': 40, 'Pin': 80})
        with lock:
            for bid, off in mine.items():
                assert _on(ses, bid) == 'pn:PRT-0101' and _off(ses, bid) == pytest.approx(off, abs=0.01)
    finally:
        ses.views.stop()


@pytest.mark.parametrize('background', [True, False])
def test_every_bubble_goes_along_when_only_the_exploded_view_has_other_distances(models, tmp_path, monkeypatch, background):
    """In work Fusion 2026-12-26 a part was put on top: no other part moved in the model, but each stood elsewhere in the exploded view.
    The arrows followed and the bubbles did not: a dragged one was 19.5 mm above its part and then 42.8."""
    ses, lock, _top, ex, made = _drawing(models, tmp_path, monkeypatch, background)
    try:
        mine = [i for (vid, _k), i in made.items() if vid == ex]
        with lock:
            bid, own = made[ex, 'pn:PRT-0102'], made[ex, 'pn:PRT-0101']
            b, (ax, ay) = _balloon(ses, bid), _drawn_tip(ses, bid)
            ses.command('move_balloon', {'id': bid, 'x': ax - 34.0, 'y': ay + 19.5, 'ax': b['ax'], 'ay': b['ay']})
            was = {i: _off(ses, i) for i in mine}
        for step, lifts in ((models['lid'], {'Plate': 0, 'Block': 50, 'Pin': 100, 'Lid': 140}), (models['was'], {'Plate': 0, 'Block': 40, 'Pin': 80})):
            _new_model(ses, lock, step, lifts)
            with lock:
                assert {i: _on(ses, i) for i in mine} == {i: key for (_v, key), i in made.items() if i in mine}
                for i in mine:
                    assert _off(ses, i) == pytest.approx(was[i], abs=0.02), i
        # and so it does when the engineer pulls a part farther out by hand
        with lock:
            data = ses.command('explode_editor_data', {'id': ex})
            pin = next(p for p, steps in data['paths'].items() if steps == [[0, 0, 80]])
            for up in (110, 80):
                ses.command('set_explode_steps', {'id': ex, 'paths': dict(data['paths'], **{pin: [[0, 0, up]]}), 'lines': {'simple': [], 'all': []}})
                ses.views.kick()
                lock.release()
                _wait(ses, lock) if background else None
                lock.acquire()
                assert _on(ses, bid) == 'pn:PRT-0102' and _off(ses, bid) == pytest.approx(was[bid], abs=0.02), up
        with lock:
            # the program's own takes another spot when its part goes where another balloon is
            b, (ax, ay) = _balloon(ses, bid), _drawn_tip(ses, own)
            ses.command('move_balloon', {'id': bid, 'x': ax + was[own][0] + 1.0, 'y': ay + was[own][1] + 20.0, 'ax': b['ax'], 'ay': b['ay']})
            stays = _off(ses, bid)
        _new_model(ses, lock, models['lid'], {'Plate': 0, 'Block': 63, 'Pin': 80, 'Lid': 140})
        with lock:
            assert _off(ses, bid) == pytest.approx(stays, abs=0.02) and _off(ses, own) != pytest.approx(was[own], abs=0.5)
            assert math.hypot(*_off(ses, own)) < 40.0
            ses.command('undo')
            assert _off(ses, bid) == pytest.approx(stays, abs=0.02) and _off(ses, own) == pytest.approx(was[own], abs=0.02)
    finally:
        ses.views.stop()


def _lines(ses, vid):
    return copy.deepcopy(view_geometry(links.find_view(ses.doc, vid)[1]['geom'])['lines'])


def _blank(ses):
    doc = DrawingDocument.from_dict(ses.doc)
    return [el['id'] for sheet in doc.sheets for el in sheet['elements'] if el.get('type') == 'view' and out_of_date(doc, el)]


@pytest.mark.parametrize('background', [True, False])
def test_undo_of_a_rebuild_brings_the_exploded_view_back_too(models, tmp_path, monkeypatch, background):
    """In work Fusion 2026-12-25 one Undo brought back the list and the plain views, and the exploded view came back empty."""
    ses, lock, top, ex, _made = _drawing(models, tmp_path, monkeypatch, background)
    try:
        with lock:
            was = {vid: _lines(ses, vid) for vid in (top, ex)}
            ses._drawn_from_model({'step_sha256': step_fingerprint(ses.step)})      # as every drawing made from Fusion records it
        _new_model(ses, lock, models['moved'], {'Plate': 0, 'Block': 40, 'Pin': 80})
        with lock:
            now = {vid: _lines(ses, vid) for vid in (top, ex)}
            assert now[top] != was[top] and now[ex] != was[ex] and not _blank(ses)
            ses.command('undo')
            ses.views.kick()                    # as the running editor does after every command
        _wait(ses, lock) if background else None
        with lock:
            assert not _blank(ses) and {vid: _lines(ses, vid) for vid in (top, ex)} == was
            assert [w for w in ses.model_checks() if 'model changed' in w]         # nothing is hidden: the save still waits
            ses.command('redo')
            ses.views.kick()
        _wait(ses, lock) if background else None
        with lock:
            assert not _blank(ses) and {vid: _lines(ses, vid) for vid in (top, ex)} == now
            ses.command('undo')
            ses.command('update_views')         # Rebuild with nothing new in Fusion: the plan is there already
        _wait(ses, lock) if background else None
        with lock:
            assert not _blank(ses) and {vid: _lines(ses, vid) for vid in (top, ex)} == now
            ses.command('undo')
            assert not _blank(ses) and {vid: _lines(ses, vid) for vid in (top, ex)} == was
    finally:
        ses.views.stop()


def test_no_part_of_an_exploded_view_is_missing_from_the_part_picture(models, tmp_path, monkeypatch):
    """In work Fusion 2026-12-25 a balloon's circle lay over its plate's edge: the picture was centred on the box round the parts, so
    one end of an exploded view was cut off it and counted as free paper."""
    ses, _lock, _top, ex, made = _drawing(models, tmp_path, monkeypatch, False)
    doc = DrawingDocument.from_dict(ses.doc)
    el = links.find_view(ses.doc, ex)[1]
    geom = view_geometry(el['geom'])
    ids, pic, _names = picture(ses.step, doc, el, geom)
    ends = geom['extent']
    assert pic[0] < ends[0] and pic[1] > ends[1] and pic[2] < ends[2] and pic[3] > ends[3]
    to_view, _to_sheet = _frame(doc, el, geom)
    plate = _balloon(ses, made[ex, 'mfr:PL-80x50'])
    (u, v), (edge, _v) = to_view(plate['x'], plate['y']), to_view(plate['x'] + 5.2, plate['y'])
    assert not on_a_part(ids, pic, u, v, edge - u)


def test_a_circle_that_touches_a_part_anywhere_is_on_it():
    import numpy as np
    ids = np.full((100, 100), -1)
    ids[60:, :] = 0                             # a part whose top edge runs along v = 40
    at = (0.0, 100.0, 0.0, 100.0)
    assert not on_a_part(ids, at, 50, 50.5, 10) and on_a_part(ids, at, 50, 49, 10)
    corner = np.full((100, 100), -1)
    corner[50:53, 57:] = 0                      # a thin edge that comes in between two of the eight points looked at before
    r, spots = 10.0, [(math.cos(math.pi * k / 4), math.sin(math.pi * k / 4)) for k in range(8)]
    u, v = 50.0, 52.5
    assert all(corner[int(100 - (v + r * j)), int(u + r * i)] < 0 for i, j in spots) and on_a_part(corner, at, u, v, r)
    assert not on_a_part(ids, at, 50, 200, 10)


def test_a_part_that_no_longer_shows_is_a_line_in_checks_until_its_balloon_points_at_a_part_again(models, tmp_path, monkeypatch):
    ses, lock, top, ex, made = _drawing(models, tmp_path, monkeypatch, True)
    try:
        _new_model(ses, lock, models['inside'], {'Plate': 0, 'Block': 40, 'Pin': 80})
        with lock:
            pin = made[top, 'pn:PRT-0102']         # the other two are on their parts, so Checks says nothing about them
            assert [w for w in ses.model_checks() if 'alloon' in w] == [
                'The balloon for BOM item 3 points at a part that does not show in its view: put one on another view or delete it']
            assert _balloon(ses, pin)['off'] and _on(ses, made[ex, 'pn:PRT-0102']) == 'pn:PRT-0102'       # pulled apart it does show
            x, y = _point_on(ses, top, 1)
            ses.command('move_balloon', {'id': pin, 'ax': x, 'ay': y, 'link': None})
            assert not [w for w in ses.model_checks() if 'alloon' in w]
    finally:
        ses.views.stop()
