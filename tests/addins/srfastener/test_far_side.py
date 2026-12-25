"""The far-side nut goes behind everything the hole goes through, not between two parts (seen in work Fusion, 2026-12-24)."""
import pytest

pytest.importorskip('OCP')
import occ_fusion as occ  # noqa: E402
from test_stacks_unchanged import CAT, fp, item, rim, scene, seats  # noqa: E402


def slab(top, thick, *holes):
    return occ.cut(occ.plate(thick, top=top), *holes)


def through(dia, x=0.0):
    return occ.rod(dia, -60, 5, x=x)


def nut_at(monkeypatch, *plates):
    design, body, _joints = scene(monkeypatch, slab(0, 10, through(5.5)))
    design.rootComponent.bodies += [occ.Body(p) for p in plates]
    parts, notes = fp.place_stack(None, design, CAT, item('SSH-M', 'M5', 30), [item('WGP-M', 'M5', side='far'),
                                  item('NHX-M', 'M5', side='far')], [rim(body, 0, 5.5)])
    return seats(parts)[1:], notes, design


@pytest.mark.parametrize('plates, height', [
    ([slab(-10, 6, through(5.5))], -16.0),
    ([slab(-10, 6, through(7.0))], -16.0),
    ([slab(-16, 4, through(5.5)), slab(-10, 6, through(6.0))], -20.0),
    ([slab(-10, 6, through(5.5), occ.rod(12.0, -60, -13))], -13.0),         # a pocket for the nut in the last plate
    ([slab(-10, 6, through(5.5, x=10.0))], -10.0),                          # its hole is somewhere else
    ([slab(-12, 6, through(5.5))], -10.0),                                  # it does not touch
])
def test_nut_goes_behind_the_last_plate(monkeypatch, plates, height):
    parts, notes, _ = nut_at(monkeypatch, *plates)
    assert parts == [('WGP-M', height, 'down'), ('NHX-M', height - 1.0, 'down')] and notes == []


def test_last_plate_blind(monkeypatch):
    parts, notes, _ = nut_at(monkeypatch, slab(-10, 20, occ.rod(5.5, -20, 5)))
    assert parts == [] and notes == ['far-side nuts/washers skipped: no far side found (blind hole?)']


def test_joint_holds_the_last_plate(monkeypatch):
    design, body, joints = scene(monkeypatch, slab(0, 10, through(5.5)))
    lower = occ.Body(slab(-10, 6, through(5.5)))
    design.rootComponent.bodies.append(lower)
    fp.place_stack(None, design, CAT, item('SSH-M', 'M5', 30), [item('NHX-M', 'M5', side='far')], [rim(body, 0, 5.5)])
    assert joints[-1][1].edge.body is lower and joints[-1][2] == 0.0
