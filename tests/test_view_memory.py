"""Views drawn side by side never take more memory than the PC has free (ADR-186)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRDrawing'))

from vieweng import xq  # noqa: E402

AOI = 2396761       # triangles of the AOI enclosure
NAMES = list('abcdefgh')


@pytest.fixture(autouse=True)
def many_cores(monkeypatch):
    monkeypatch.delenv('SRDP_VIEW_WORKERS', raising=False)
    monkeypatch.setattr(xq.os, 'cpu_count', lambda: 20)


@pytest.mark.parametrize('free_mb, tris, views', [
    (15000, AOI, 3),            # the PC that ran out drew four
    (6000, AOI, 1),
    (500, AOI, 1),              # always one, however little is free
    (60000, AOI, 8),
    (18000, 60000, 8),          # a small model is not held back
])
def test_only_views_that_fit_are_drawn_at_once(monkeypatch, free_mb, tris, views):
    monkeypatch.setattr(xq, '_free_memory_mb', lambda: free_mb)
    assert xq._view_workers(NAMES, None, tris) == views


def test_a_system_that_does_not_say_draws_two(monkeypatch):
    monkeypatch.setattr(xq, '_free_memory_mb', lambda: None)
    assert xq._view_workers(NAMES, None, AOI) == 2


def test_the_free_memory_is_read_here():
    assert xq._free_memory_mb() > 0


def _boxes():
    np = pytest.importorskip('numpy')
    box = np.array([[x, y, z] for x in (0, 20) for y in (0, 20) for z in (0, 10)], float)
    sides = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    faces = np.array([t for a, b, c, d in sides for t in ((a, b, c), (a, c, d))])
    return np, np.vstack([box, box + (5, 30, 20)]), np.vstack([faces, faces + 8])


def test_the_samples_are_tested_in_slices_with_the_same_answer(monkeypatch):
    np, verts, faces = _boxes()
    depth = xq._Depth(verts, faces)
    view = (0, 0, 1), (1, 0, 0), (0, 1, 0), 60, 60, 400
    image, to_win, _dz, _px, _picture = depth.render(*view)
    points = np.random.default_rng(1).uniform((-5, -5, -5), (30, 55, 35), (5003, 3))
    whole, places = xq._visible(points, image, to_win, 1e-4), to_win(points)
    monkeypatch.setattr(xq, 'SAMPLES_AT_ONCE', 700)
    xq._NEAR.clear()
    assert 0 < whole.sum() < len(points)
    assert (xq._visible(points, image, to_win, 1e-4) == whole).all()
    assert (xq._visible(points, image, to_win, 1e-4, win=places) == whole).all()
    assert all((a == b).all() for a, b in zip(to_win(points), places))


def test_the_depth_window_is_closed_after_a_view_and_opens_again_for_the_next():
    np, verts, faces = _boxes()
    depth = xq._Depth(verts, faces)
    view = (0, 0, 1), (1, 0, 0), (0, 1, 0), 60, 60, 400
    first = depth.render(*view, shaded=True)
    assert not depth.win.GetInitialized()
    again = depth.render(*view, shaded=True)
    assert (first[0] == again[0]).all() and first[0].min() < 1.0 and first[4] == again[4]
