"""Views drawn in the background (ADR-176): the editor answers at once, lines land when ready, undo goes past them."""
import threading
import time

import pytest

from test_existing_drawing import _plate


def _session(tmp_path, background=True):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from drawing_editor.session import Session
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry
    clear_view_geometry()
    step = _plate(str(tmp_path / 'plate.step'), 30)
    doc, _r = build_step_sheet(step, 'PLATE', key=str(tmp_path))
    ses = Session(doc, step=step, out_dir=str(tmp_path))
    lock = threading.Lock()
    if background:
        with lock:
            ses.views.start(lock)
    return ses, lock


def _wait(ses, lock, timeout=120):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        with lock:
            if not ses.views.busy():
                return
        time.sleep(0.05)
    raise AssertionError('still drawing %s' % ses.views.busy())


def _view(ses, vid):
    from drawing_editor import links
    return links.find_view(ses.doc, vid)[1]


def _front(ses):
    v = _view(ses, 'v_top')
    return v['x'], v['y'] + v['h'] / 2, v['w'], v['h']


def _section(ses, lock, **more):
    x, y, w, _h = _front(ses)
    with lock:
        return ses.command('add_section_view', dict({'parent': 'v_top', 'cut': [[x - 5, y], [x + w + 5, y]],
                                                     'x': 200, 'y': 150}, **more))['id']


def test_a_section_and_a_detail_of_it_come_in_later_and_match_the_ones_drawn_at_once(tmp_path):
    from sheet2d.viewsheet import view_geometry
    ses, lock = _session(tmp_path)
    try:
        sid = _section(ses, lock)
        with lock:
            assert ses.views.busy() == ['Section A-A'] and ses.scene()['drawing']['waiting'] == [sid]
            assert _view(ses, sid)['w'] == 1.0
            with pytest.raises(ValueError, match='Still drawing Section A-A'):
                ses.command('export_pdf', {'path': str(tmp_path / 'a.pdf')})
            ses.command('place_text_note', {'text': 'MEANWHILE', 'x': 60, 'y': 60})      # the editor is free
            ses.command('drag_view', {'id': sid, 'dx': 10, 'dy': 0})                       # and the view can be moved
        _wait(ses, lock)
        el = _view(ses, sid)
        assert el['w'] > 10 and el['x'] + el['w'] / 2 == pytest.approx(210) and ses.dirty
        lines = view_geometry(el['geom'])['lines']
        with lock:
            did = ses.command('add_detail_view', {'parent': sid, 'cx': 210 + el['w'] / 2, 'cy': 150, 'r': 6, 'x': 330, 'y': 60})
            assert did['letter'] == 'B'
            assert ses.views.busy()
        _wait(ses, lock)
        assert view_geometry(_view(ses, did['id'])['geom'])['lines']
        assert not ses.views.summary()['failed']
    finally:
        ses.views.stop()
    now, lock = _session(tmp_path, background=False)
    sid = _section(now, lock)
    assert view_geometry(_view(now, sid)['geom'])['lines'] == lines


def test_undo_goes_back_past_lines_that_came_in(tmp_path):
    from sheet2d.viewsheet import view_geometry
    ses, lock = _session(tmp_path)
    try:
        sid = _section(ses, lock)
        with lock:
            ses.command('place_text_note', {'text': 'NOTE', 'x': 60, 'y': 60})
        _wait(ses, lock)
        with lock:
            ses.command('undo')                                    # the note: the section stays, at its real size
            assert _view(ses, sid)['w'] > 10 and not ses.views.busy()
            old = view_geometry(_view(ses, sid)['geom'])
            ses.command('set_section', {'id': sid, 'flip': True})
            assert ses.views.busy()
        _wait(ses, lock)
        assert view_geometry(_view(ses, sid)['geom'])['cut_sig'] != old['cut_sig']
        with lock:
            ses.command('undo')
            assert view_geometry(_view(ses, sid)['geom'])['cut_sig'] == old['cut_sig'] and not ses.views.busy()
            ses.command('undo')
            assert not ses.views.busy()
            with pytest.raises(ValueError):
                _view(ses, sid)
    finally:
        ses.views.stop()


def test_a_display_change_keeps_the_old_lines_until_the_new_ones_land(tmp_path):
    from sheet2d.viewsheet import view_geometry
    ses, lock = _session(tmp_path)
    try:
        with lock:
            ses.command('break_link', {'id': 'v_right'})
            ses.command('set_view_display', {'id': 'v_right', 'style': 'wireframe'})
            key = _view(ses, 'v_right')['geom']
            assert view_geometry(key)['style'] == 'visible' and ses.views.busy()
        _wait(ses, lock)
        assert view_geometry(key)['style'] == 'wireframe'
        with lock:
            ses.command('undo')
            assert view_geometry(key)['style'] == 'visible' and not ses.views.busy()
    finally:
        ses.views.stop()


def test_a_view_that_cannot_be_drawn_says_so_once_and_the_editor_goes_on(tmp_path, monkeypatch):
    ses, lock = _session(tmp_path)
    asked = []
    monkeypatch.setattr(ses.views, '_ask', lambda step, job: asked.append(1) or {'error': 'no memory'})
    sid = _section(ses, lock)
    _wait(ses, lock)
    with lock:
        ses.command('place_text_note', {'text': 'NOTE', 'x': 60, 'y': 60})
        assert ses.scene()['drawing']['failed'] == {sid: 'no memory'}
        assert asked == [1]
        ses.command('set_section', {'id': sid, 'flip': True})      # asked for something else: tried again
    _wait(ses, lock)
    assert asked == [1, 1]


def test_a_detail_is_drawn_twice_its_parents_scale_and_its_scale_can_be_changed(tmp_path):
    from sheet2d.annotate import scale_value
    from sheet2d.viewsheet import view_geometry
    ses, _lock = _session(tmp_path, background=False)
    x, y, w, _h = _front(ses)
    made = ses.command('add_detail_view', {'parent': 'v_top', 'cx': x + 0.3 * w, 'cy': y, 'r': 14, 'x': 300, 'y': 70})
    el = _view(ses, made['id'])
    frame = next(f for f in ses.scene()['frames'] if f['id'] == made['id'])
    top = scale_value(next(v for v in ses.scene()['views']['views'] if v['id'] == 'v_top')['shown'])
    assert scale_value(frame['detail']['scale']) == pytest.approx(2 * top) and el['w'] == pytest.approx(56)
    assert view_geometry(el['geom'])['lines'] and ses.selected_view == made['id']
    middle = (el['x'] + el['w'] / 2, el['y'] + el['h'] / 2)
    assert middle[0] == pytest.approx(300) and middle[1] > 70       # moved up, clear of the title block (ADR-190)
    ses.command('set_detail', {'id': made['id'], 'scale': '3:1'})
    el = _view(ses, made['id'])
    assert (el['x'] + el['w'] / 2, el['y'] + el['h'] / 2) == pytest.approx(middle)
    assert el['w'] == pytest.approx(28 * 3 / top, abs=1e-3)
    with pytest.raises(ValueError, match='too small'):
        ses.command('add_detail_view', {'parent': 'v_top', 'cx': x, 'cy': y, 'r': 0.2, 'x': 300, 'y': 70})


def test_update_views_runs_in_the_background_and_gives_the_same_drawing(tmp_path):
    from sheet2d.viewsheet import view_geometry
    from drawing_editor.server import source_of

    def run(background):
        ses, lock = _session(tmp_path, background)
        try:
            ses.source = source_of(ses.step)
            before = view_geometry(_view(ses, 'v_top')['geom'])['lines']
            _plate(ses.step, 45, stamp='2')
            with lock:
                assert ses.model_changed()
                ses.command('update_views')
                if background:
                    assert ses.scene()['drawing']['updating']
                    ses.command('select_view', {'id': 'v_top'})
                    with pytest.raises(ValueError, match='being drawn again'):
                        ses.command('place_text_note', {'text': 'X', 'x': 60, 'y': 60})
            _wait(ses, lock)
            with lock:
                assert not ses.model_changed()
                after = view_geometry(_view(ses, 'v_top')['geom'])['lines']
                doc = ses.doc
                assert background is False or ses.scene()['drawing']['report']['redrawn']
                ses.command('undo')
                assert view_geometry(_view(ses, 'v_top')['geom'])['lines'] == before != after
            return after, doc['sheets']
        finally:
            ses.views.stop()
    assert run(True) == run(False)


def test_a_rebuild_clicked_as_the_last_view_lands_is_drawn(tmp_path):
    """The drawing thread had looked for a Rebuild and was about to end when the click came: no other thread was started, and the
    editor said "drawing" for good."""
    ses, _lock = _session(tmp_path, background=False)

    class Late(object):
        """The editor's lock; the click gets it just before the thread's last look."""
        def __init__(self):
            self.lock, self.clicked = threading.Lock(), False

        def __enter__(self):
            self.lock.acquire()
            if threading.current_thread().name == 'view-jobs' and not self.clicked and not ses.views.due():
                self.clicked = True
                ses.views.update()
                ses.views.kick()

        def __exit__(self, *_exc):
            self.lock.release()
    lock = Late()
    try:
        with lock:
            ses.views.start(lock)
            ses.command('break_link', {'id': 'v_right'})
            ses.command('set_view_display', {'id': 'v_right', 'style': 'wireframe'})
        _wait(ses, lock)
        assert lock.clicked and ses.views.report and 'error' not in ses.views.report
    finally:
        ses.views.stop()
