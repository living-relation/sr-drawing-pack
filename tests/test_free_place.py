"""A double-clicked view goes in the free place nearest the middle of the sheet (ADR-192)."""
from types import SimpleNamespace

import pytest

from drawing_editor import agent, freeplace


@pytest.fixture
def place(monkeypatch):
    def run(boxes, w=60.0, h=80.0):
        monkeypatch.setattr(agent, '_boxes', lambda ses, doc, sheet_id: boxes)
        el = {'id': 'new', 'type': 'view', 'x': 0, 'y': 0, 'w': w, 'h': h}
        doc = {'sheets': [{'id': 's1', 'size': 'B', 'elements': [el]}], 'properties': {}}
        return freeplace.free_centre(SimpleNamespace(), doc, el)
    return run


def test_an_empty_sheet_takes_it_near_the_middle(place):
    x, y = place([])
    assert abs(x - 215.9) <= freeplace.STEP and abs(y - 139.7) <= freeplace.STEP


def test_it_keeps_off_what_is_there(place):
    taken = (150.0, 60.0, 280.0, 220.0, 'view v1')
    x, y = place([taken])
    assert x + 30 <= taken[0] or x - 30 >= taken[2] or y + 40 <= taken[1] or y - 40 >= taken[3]


def test_its_own_box_does_not_count(place):
    assert place([(150.0, 60.0, 280.0, 220.0, 'view new')]) == place([])


def test_a_full_sheet_gives_the_least_covered_place(place):
    x, _y = place([(0.0, 0.0, 330.0, 280.0, 'view v1'), (425.0, 0.0, 432.0, 280.0, 'view v2')], w=100.0)
    assert x - 50 > 300
