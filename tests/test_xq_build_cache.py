"""The saved build (triangles and edges) of a STEP: a second click reuses it, and the disk keeps only a few."""
import os

import pytest


def _box_step(path, size=(40.0, 20.0, 10.0)):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(*size).Shape(), STEPControl_AsIs)
    assert writer.Write(str(path)) == 1
    return str(path)


@pytest.fixture
def cache(tmp_path, monkeypatch):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from vieweng import xq
    folder = tmp_path / 'cache'
    monkeypatch.setenv('SRDP_CACHE', str(folder))
    monkeypatch.setattr(xq, '_BUILD_MEMO', {})
    return folder


def _lines(views):
    return {n: sorted(repr(ln) for ln in v['lines']) for n, v in views.items()}


def test_second_build_comes_from_the_disk_with_the_same_lines(tmp_path, cache):
    from vieweng import xq
    step = _box_step(tmp_path / 'box.step')
    first, t1 = xq.XqEngine().project_views(('front', 'top'), step=step, mode='quick')
    assert t1['build_cached'] is False
    assert [n for n in os.listdir(str(cache)) if n.endswith('.pkl')]
    xq._BUILD_MEMO.clear()  # a new SR Drawing click: nothing in memory, the file on disk
    second, t2 = xq.XqEngine().project_views(('front', 'top'), step=step, mode='quick')
    assert t2['build_cached'] is True
    assert _lines(first) == _lines(second)


def test_the_disk_keeps_only_the_newest_builds(tmp_path, cache):
    from vieweng import xq
    for i in range(xq.BUILD_DISK_KEEP + 2):
        step = _box_step(tmp_path / ('b%d.step' % i), (40.0 + i, 20.0, 10.0))
        xq.XqEngine().project_views(('front',), step=step, mode='quick')
    builds = [n for n in os.listdir(str(cache)) if n.endswith('.pkl')]
    assert len(builds) == xq.BUILD_DISK_KEEP


def test_a_build_in_an_old_layout_is_deleted(tmp_path, cache):
    from vieweng import xq
    os.makedirs(str(cache), exist_ok=True)
    old = cache / 'abc.0.1.0.2.b0.pkl'
    old.write_bytes(b'x')
    xq._trim_builds()
    assert not old.exists()


def test_a_damaged_build_file_counts_as_missing(tmp_path, cache):
    from vieweng import xq
    step = _box_step(tmp_path / 'box.step')
    xq.XqEngine().project_views(('front',), step=step, mode='quick')
    for name in os.listdir(str(cache)):
        if name.endswith('.pkl'):
            (cache / name).write_bytes(b'not a pickle')
    xq._BUILD_MEMO.clear()
    views, timing = xq.XqEngine().project_views(('front',), step=step, mode='quick')
    assert timing['build_cached'] is False and views['front']['lines']


def test_a_cache_file_in_use_never_stops_a_view(cache, tmp_path, monkeypatch):
    """Windows refuses to replace a file another view has open (seen live 2026-12-22: "Access is denied" in the panel)."""
    from vieweng import xq
    step, real, tried = _box_step(tmp_path / 'box.step'), os.replace, []

    def busy_twice(tmp, path):
        tried.append(path)
        if len(tried) < 3:
            raise PermissionError(13, 'Access is denied', path)
        return real(tmp, path)
    monkeypatch.setattr(xq.time, 'sleep', lambda s: None)
    monkeypatch.setattr(xq.os, 'replace', busy_twice)
    assert xq.load_shape(step)[2] and not xq.load_shape(step)[2]           # read once, then from the cache

    def always_busy(tmp, path):
        raise PermissionError(13, 'Access is denied', path)
    monkeypatch.setattr(xq.os, 'replace', always_busy)
    other = _box_step(tmp_path / 'other.step', (30.0, 20.0, 10.0))
    assert xq.load_shape(other)[2] and xq.load_shape(other)[2]             # nothing cached, but the shape is there
    assert not [n for n in os.listdir(str(cache)) if n.endswith('.tmp')]


def test_the_exploded_views_panel_shows_no_file_path():
    from drawing_editor.explode_panel import plain
    assert 'x.json' not in plain(PermissionError(13, 'Access is denied', 'x.json'))
    assert plain(RuntimeError('no solids')) == 'no solids'
