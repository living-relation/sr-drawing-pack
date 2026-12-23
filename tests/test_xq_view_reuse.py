"""Finished views are reused (ADR-124): a view drawn before with the same build, display and engine code comes back
as it was drawn; a changed view is drawn again; once a model's build is saved its shape is not read again. The
same-math speed-ups (block depth test, one projection per sample for the cover, batched silhouette steps) give the
same results as the plain way."""
import os

import numpy as np
import pytest


def _plate_step(path):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    plate = BRepPrimAPI_MakeBox(60.0, 40.0, 8.0).Shape()
    hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(30.0, 20.0, -1.0), gp_Dir(0, 0, 1)), 6.0, 10.0).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(BRepAlgoAPI_Cut(plate, hole).Shape(), STEPControl_AsIs)
    assert writer.Write(str(path)) == 1
    return str(path)


@pytest.fixture
def xq(tmp_path, monkeypatch):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from vieweng import xq as mod
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    monkeypatch.delenv('SRDP_VIEW_REUSE', raising=False)
    for memo in ('_BUILD_MEMO', '_VIEW_MEMO', '_FACTS_MEMO', '_HASH_MEMO'):
        monkeypatch.setattr(mod, memo, {})
    return mod


def _lines(views):
    return {n: sorted(repr(ln) for ln in v['lines']) for n, v in views.items()}


def test_a_view_drawn_before_comes_back_with_the_same_lines(tmp_path, xq):
    step = _plate_step(tmp_path / 'plate.step')
    first, t1 = xq.XqEngine().project_views(('front', 'top'), step=step, mode='quick')
    assert t1['views_reused'] == []
    again, t2 = xq.XqEngine().project_views(('front', 'top'), step=step, mode='quick')
    assert t2['views_reused'] == ['front', 'top']
    assert _lines(first) == _lines(again)
    # a fresh copy: changing it does not change the stored view
    again['front']['lines'].clear()
    third, _t3 = xq.XqEngine().project_views(('front',), step=step, mode='quick')
    assert _lines(third)['front'] == _lines(first)['front']


def test_changing_one_views_display_draws_only_that_view(tmp_path, xq, monkeypatch):
    step = _plate_step(tmp_path / 'plate.step')
    xq.XqEngine().project_views(('front', 'top'), step=step, mode='quick')
    views, timing = xq.XqEngine().project_views(('front', 'top'), step=step, mode='quick',
                                                styles={'top': 'wireframe'})
    assert timing['views_reused'] == ['front']
    monkeypatch.setenv('SRDP_VIEW_REUSE', '0')
    fresh, _t = xq.XqEngine().project_views(('front', 'top'), step=step, mode='quick', styles={'top': 'wireframe'})
    assert _lines(views) == _lines(fresh)


def test_a_new_session_reuses_views_from_the_disk(tmp_path, xq):
    step = _plate_step(tmp_path / 'plate.step')
    first, _t = xq.XqEngine().project_views(('trimetric',), step=step, mode='quick')
    xq._VIEW_MEMO.clear()
    xq._BUILD_MEMO.clear()
    again, timing = xq.XqEngine().project_views(('trimetric',), step=step, mode='quick')
    assert timing['views_reused'] == ['trimetric']
    assert _lines(first) == _lines(again)


def test_other_engine_code_draws_the_view_again(tmp_path, xq, monkeypatch):
    step = _plate_step(tmp_path / 'plate.step')
    xq.XqEngine().project_views(('front',), step=step, mode='quick')
    monkeypatch.setattr(xq, '_CODE_STAMP', ['other-code'])
    _views, timing = xq.XqEngine().project_views(('front',), step=step, mode='quick')
    assert timing['views_reused'] == []


def test_reuse_can_be_turned_off(tmp_path, xq, monkeypatch):
    step = _plate_step(tmp_path / 'plate.step')
    xq.XqEngine().project_views(('front',), step=step, mode='quick')
    monkeypatch.setenv('SRDP_VIEW_REUSE', '0')
    _views, timing = xq.XqEngine().project_views(('front',), step=step, mode='quick')
    assert timing['views_reused'] == []


def test_a_saved_build_needs_no_model_read(tmp_path, xq, monkeypatch):
    step = _plate_step(tmp_path / 'plate.step')
    first, _t = xq.XqEngine().project_views(('front',), step=step, mode='quick')
    xq._BUILD_MEMO.clear()
    xq._FACTS_MEMO.clear()
    xq._HASH_MEMO.clear()

    def no_read(*_a, **_k):
        raise AssertionError('the model was read again')
    monkeypatch.setattr(xq, 'load_shape', no_read)
    monkeypatch.setenv('SRDP_VIEW_REUSE', '0')
    again, timing = xq.XqEngine().project_views(('front',), step=step, mode='quick')
    assert timing['read_s'] == 0.0 and timing['build_cached'] is True
    assert _lines(first) == _lines(again)


def test_block_depth_test_matches_nine_lookups(xq):
    rng = np.random.default_rng(3)
    image = rng.random((61, 47)).astype(np.float32)
    image[rng.random(image.shape) < 0.3] = 1.0
    pts = rng.uniform(-3, 64, size=(5000, 3))
    pts[:, 2] = rng.random(5000)

    def to_win(p):
        return p[:, 0] - 0.2, p[:, 1] + 0.3, p[:, 2]
    xq._NEAR.clear()
    few = xq._visible(pts[:10], image, to_win, 0.01)  # too few samples: nine lookups
    assert xq._NEAR[id(image)][1] is None
    many = xq._visible(pts, image, to_win, 0.01)  # enough: the block picture
    assert xq._NEAR[id(image)][1] is not None
    height, width = image.shape
    x, y, z = to_win(pts)
    xi = np.clip(np.rint(x).astype(int), 0, width - 1)
    yi = np.clip(np.rint(y).astype(int), 0, height - 1)
    best = np.zeros(len(pts))
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            best = np.maximum(best, image[np.clip(yi + dy, 0, height - 1), np.clip(xi + dx, 0, width - 1)])
    assert np.array_equal(many, z <= best + 0.01)
    assert np.array_equal(few, many[:10])
    xq._NEAR.clear()


def test_batched_silhouette_densify_matches_one_by_one(xq):
    rng = np.random.default_rng(5)
    chains = [np.cumsum(rng.normal(size=(int(rng.integers(2, 60)), 3)) * rng.uniform(0.01, 3), axis=0)
              for _ in range(300)]
    one = [xq._densify(c, 0.37) for c in chains]
    many = xq._densify_chains(chains, 0.37)
    assert len(one) == len(many) and all(np.array_equal(a, b) for a, b in zip(one, many))


def test_cover_with_pixels_given_matches_projecting_again(xq):
    rng = np.random.default_rng(7)
    image = np.ones((40, 50), np.float32)
    pts = rng.uniform(-5, 55, size=(3000, 3))

    def to_win(p):
        return p[:, 0], p[:, 1] * 0.8, p[:, 2]
    seen = rng.random(3000) < 0.4
    plain = xq._Cover(image, to_win)
    plain.add(pts[seen])
    fast = xq._Cover(image, to_win)
    xi, yi = fast.pixels(to_win(pts))
    fast.add(None, px=(xi[seen], yi[seen]))
    assert np.array_equal(plain.grid, fast.grid)
    assert np.array_equal(plain.hidden(pts, seen), fast.hidden(pts, seen, px=(xi, yi)))


def test_edges_on_a_thread_match_a_plain_test_of_every_sample(xq):
    rng = np.random.default_rng(11)
    threads = [(rng.uniform(-40, 40, 3), axis / np.linalg.norm(axis), 2.0, 3.0, 0.0, 12.0)
               for axis in [np.array(a, float) for a in ((0, 0, 1), (1, 0, 0), (1, 2, 0.5))]]
    edges = []
    for k in range(400):    # short edges: on a thread, across its end, and anywhere
        o, a, r0, r1, z0, z1 = threads[k % 3]
        side = np.cross(a, rng.normal(size=3))
        start = o + rng.uniform(z0 - 2, z1 + 2) * a + side / np.linalg.norm(side) * rng.uniform(1.5, 3.5)
        start = rng.uniform(-60, 60, 3) if k % 4 == 0 else start
        edges.append(start + np.linspace(0, rng.uniform(0.1, 4), int(rng.integers(2, 9)))[:, None] * a)
    counts = np.array([len(e) for e in edges])
    points = np.concatenate(edges)

    def on_a_thread(p):
        for o, a, r0, r1, z0, z1 in threads:
            pad, z = 0.04 * r1, (p - o) @ a
            r = np.linalg.norm(p - o - z * a)
            if z0 - pad <= z <= z1 + pad and r0 - pad <= r <= r1 + pad:
                return True
        return False
    want = np.array([all(on_a_thread(p) for p in e) for e in edges])
    assert 20 < want.sum() < 380
    assert np.array_equal(xq._edges_in_zone(points, counts, threads, [0, 1, 2]), want)
    assert not xq._edges_in_zone(points, counts, threads, []).any()


def test_outline_test_of_the_tangent_edges_alone_matches_all_edges(xq):
    rng = np.random.default_rng(13)
    image = np.ones((80, 80), np.float32)
    image[20:60, 20:60] = 0.5
    edges = [np.column_stack((np.linspace(22, 58, 30), np.full(30, y), np.full(30, 0.5)))
             for y in rng.choice([19.5, 20.0, 40.0, 59.4], 60)]
    counts, points = np.full(60, 30), np.concatenate(edges)
    keep = rng.random(len(points)) < 0.9

    def to_win(p):
        return p[:, 0], p[:, 1], p[:, 2]
    tangent = rng.random(60) < 0.5
    every = xq._tangent_on_outline(points, keep, counts, np.ones(60, bool), image, to_win)
    some = xq._tangent_on_outline(points, keep, counts, tangent, image, to_win)
    assert 0 < every.sum() < 60
    assert np.array_equal(some, every & tangent)
