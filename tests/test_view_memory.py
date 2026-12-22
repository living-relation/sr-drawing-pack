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
