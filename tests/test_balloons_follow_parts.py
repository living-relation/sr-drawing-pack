"""After a model change every balloon is back on its own part, in every view (ADR-131). Seen in work Fusion 2026-12-25 on a machine
whose block was made thicker and whose spacer moved: the balloons of the exploded view kept their old spots, two of them in empty space."""
import threading

import pytest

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


def _drawing(models, tmp_path, monkeypatch, background):
    """A flat view and an exploded view with a balloon on every part, one of them placed by the program."""
    ses, lock = _session(models['was'], tmp_path, monkeypatch), threading.Lock()
    ses.panel.start(wait=True)
    ses.explode.start(wait=True)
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
        spots = {bid: (_balloon(ses, bid)['x'], _balloon(ses, bid)['y']) for bid in made.values()}
        _new_model(ses, lock, models['moved'], {'Plate': 0, 'Block': 40, 'Pin': 80})
        with lock:
            assert {bid: _on(ses, bid) for bid in made.values()} == {bid: key for (_v, key), bid in made.items()}
            assert not [w for w in ses.model_checks() if 'alloon' in w]
            # the engineer's own bubbles stay where they are; the program's own finds a free spot by the part
            autos = {vid: made[vid, 'pn:PRT-0101'] for vid in (top, ex)}
            assert {b for b in spots if (_balloon(ses, b)['x'], _balloon(ses, b)['y']) != spots[b]} == set(autos.values())
            for vid, b in autos.items():
                assert ses.command('part_at', {'view': vid, 'x': _balloon(ses, b)['x'], 'y': _balloon(ses, b)['y']})['bom_key'] is None
            ses.command('undo')                 # the views and the new plan are one step
            ses.step = models['was']
            assert {bid: _on(ses, bid) for bid in made.values()} == {bid: key for (_v, key), bid in made.items()}
    finally:
        ses.views.stop()


def test_a_part_that_no_longer_shows_is_a_line_in_checks_until_its_balloon_points_at_a_part_again(models, tmp_path, monkeypatch):
    ses, lock, top, ex, made = _drawing(models, tmp_path, monkeypatch, True)
    try:
        _new_model(ses, lock, models['inside'], {'Plate': 0, 'Block': 40, 'Pin': 80})
        with lock:
            pin = made[top, 'pn:PRT-0102']
            assert [w for w in ses.model_checks() if 'alloon' in w] == [
                'The balloon for BOM item 3 points at a part that does not show in its view: put one on another view or delete it']
            assert _balloon(ses, pin)['off'] and _on(ses, made[ex, 'pn:PRT-0102']) == 'pn:PRT-0102'       # pulled apart it does show
            x, y = _point_on(ses, top, 1)
            ses.command('move_balloon', {'id': pin, 'ax': x, 'ay': y, 'link': None})
            assert not [w for w in ses.model_checks() if 'alloon' in w]
    finally:
        ses.views.stop()
