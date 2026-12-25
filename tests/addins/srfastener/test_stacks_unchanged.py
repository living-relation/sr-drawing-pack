"""Where a stack of screws, washers and nuts lands on a plain through hole. These results were right before the hole
reading changed (2026-12-24) and must stay the same."""
import types

import pytest

from test_place_reuse import fp

pytest.importorskip('OCP')
import occ_fusion as occ  # noqa: E402

fc = fp.fc
CAT = fc.load_catalog()


def item(code, size, length=None, side=None):
    fam = fc.family(CAT, code)
    row = fc.size_row(fam, size)
    out = fc.item(CAT, code, size, fc.finishes_for(CAT, fam, row)[0], length)
    return dict(out, side=side) if side else out


class Placed:
    """A placed part, as stack_offset() and hardware_at() read it."""

    def __init__(self, it, matrix):
        values = {'kind': it['kind'], 'family': it['fam']['code'], 'size': it['row']['size'], 'finish_key': it['finish'],
                  'length': str(it.get('length') or '')}
        if it['kind'] in ('nut', 'washer'):
            values['thickness'] = repr(fp._thickness(it))
        self.name, self.transform2 = it['fam']['code'], matrix
        self.component = types.SimpleNamespace(attributes=types.SimpleNamespace(
            itemByName=lambda group, name: types.SimpleNamespace(value=values[name]) if name in values else None))


def scene(monkeypatch, solid):
    """(design, body, joints): parts go where place_stack() says, and each joint is written down."""
    occ.patch(monkeypatch, fp)
    body = occ.Body(solid)
    root = types.SimpleNamespace(allOccurrences=[], entityToken='root', occurrences=[], bodies=[body])
    root.findBRepUsingPoint = lambda p, kind, reach, visible: occ.near(root.bodies, p, reach)
    design = types.SimpleNamespace(rootComponent=root, activeComponent=root, activeOccurrence=None)
    joints = []

    def make(app, design_, parent, cat, fam, row, length, finish, matrix, thread=True, notes=None):
        it = {'fam': fam, 'row': row, 'length': length, 'finish': finish, 'kind': fc.kind(fam)}
        part = Placed(it, matrix)
        root.allOccurrences.append(part)
        return part, notes

    def join(design_, parent, part, hole, world_m, local_m, notes, offset=0.0):
        joints.append((part, hole, offset))
    monkeypatch.setattr(fp, 'make_component', make)
    monkeypatch.setattr(fp, 'join', join)
    return design, body, joints


def seats(parts):
    """[(code, height of the seat over the top face in mm, 'up' or 'down')]"""
    out = []
    for p in parts:
        o, _x, _y, z = p.transform2.getAsCoordinateSystem()
        assert abs(o.x) < 1e-6 and abs(o.y) < 1e-6
        out.append((p.name, round(o.z * 10, 3), 'up' if z.z > 0.999 else 'down'))
    return out


def rim(body, z, dia):
    return next(e for e in body.edges if e.geometry.kind == 'circle' and abs(e.geometry.center.z * 10 - z) < 1e-6
                and abs(e.geometry.radius * 20 - dia) < 1e-6)


def test_screw_with_washers_and_nut(monkeypatch):
    design, body, joints = scene(monkeypatch, occ.cut(occ.plate(10), occ.rod(5.5, -20, 5)))
    rows = [item('WGP-M', 'M5', side='near'), item('WGP-M', 'M5', side='far'), item('NHX-M', 'M5', side='far'),
            item('NHX-M', 'M5', side='far')]
    parts, notes = fp.place_stack(None, design, CAT, item('SSH-M', 'M5', 25), rows, [rim(body, 0, 5.5)])
    assert notes == []
    assert seats(parts) == [('WGP-M', 0.0, 'up'), ('SSH-M', 1.0, 'up'), ('WGP-M', -10.0, 'down'), ('NHX-M', -11.0, 'down'),
                            ('NHX-M', -15.0, 'down')]
    assert [(p.name, round(offset * 10, 3)) for p, _hole, offset in joints] == [
        ('WGP-M', 0.0), ('SSH-M', 1.0), ('WGP-M', 0.0), ('NHX-M', 1.0), ('NHX-M', 5.0)]


def test_parts_put_down_one_at_a_time(monkeypatch):
    design, body, joints = scene(monkeypatch, occ.cut(occ.plate(10), occ.rod(5.5, -20, 5)))
    top, bottom = rim(body, 0, 5.5), rim(body, -10, 5.5)
    placed = []
    for it, edge in ((item('WGP-M', 'M5'), top), (item('WSL-M', 'M5'), top), (item('SSH-M', 'M5', 25), top),
                     (item('WGP-M', 'M5'), bottom), (item('NHX-M', 'M5'), bottom), (item('NHX-M', 'M5'), bottom)):
        parts, notes = fp.place_stack(None, design, CAT, it, [], [edge])
        assert notes == []
        placed += parts
    lock = round(fp._thickness(item('WSL-M', 'M5')) * 10, 3)
    assert seats(placed) == [('WGP-M', 0.0, 'up'), ('WSL-M', 1.0, 'up'), ('SSH-M', 1.0 + lock, 'up'), ('WGP-M', -10.0, 'down'),
                             ('NHX-M', -11.0, 'down'), ('NHX-M', -15.0, 'down')]


def test_flat_head_skips_near_washers_and_still_gets_its_nut(monkeypatch):
    design, body, joints = scene(monkeypatch, occ.cut(occ.plate(10), occ.rod(5.5, -20, 5), occ.rod(5.5, -2.85, 0, 11.2)))
    rows = [item('WGP-M', 'M5', side='near'), item('NHX-M', 'M5', side='far')]
    parts, notes = fp.place_stack(None, design, CAT, item('SFH-M', 'M5', 20), rows, [rim(body, 0, 11.2)])
    assert seats(parts) == [('SFH-M', 0.0, 'up'), ('NHX-M', -10.0, 'down')]
    assert notes == ['near-side nuts/washers skipped: a flat screw does not sit on a washer']


def test_blind_hole_has_no_far_side(monkeypatch):
    design, body, joints = scene(monkeypatch, occ.cut(occ.plate(10), occ.rod(5.5, -6, 5)))
    parts, notes = fp.place_stack(None, design, CAT, item('SSH-M', 'M5', 10), [item('NHX-M', 'M5', side='far')],
                                  [rim(body, 0, 5.5)])
    assert seats(parts) == [('SSH-M', 0.0, 'up')]
    assert notes == ['far-side nuts/washers skipped: no far side found (blind hole?)']


def test_bolt_through_two_walls_of_one_part(monkeypatch):
    box = occ.cut(occ.plate(30), occ.rod(36, -27, -3), occ.rod(5.5, -40, 5))
    design, body, joints = scene(monkeypatch, box)
    parts, notes = fp.place_stack(None, design, CAT, item('SSH-M', 'M5', 40), [item('NHX-M', 'M5', side='far')],
                                  [rim(body, 0, 5.5)])
    assert seats(parts) == [('SSH-M', 0.0, 'up'), ('NHX-M', -30.0, 'down')] and notes == []


def test_press_in_nut_with_its_screw(monkeypatch):
    design, body, joints = scene(monkeypatch, occ.cut(occ.plate(2), occ.rod(4.22, -20, 5)))
    nut = item('S', 'M3', fc.size_row(fc.family(CAT, 'S'), 'M3')['lengths'][0])
    parts, notes = fp.place_stack(None, design, CAT, nut, [item('SSH-M', 'M3', 10, side='near')], [rim(body, 0, 4.22)])
    height = round(fc.press_geometry(nut['fam'], nut['row'], nut['length'])['head_h'] * 10, 3)
    assert seats(parts) == [('S', 0.0, 'up'), ('SSH-M', height, 'up')] and notes == []


def test_standoff_and_stud_ends(monkeypatch):
    design, body, joints = scene(monkeypatch, occ.cut(occ.plate(2), occ.rod(4.22, -20, 5)))
    so = item('SO', 'M3', fc.size_row(fc.family(CAT, 'SO'), 'M3')['lengths'][-1])
    parts, _ = fp.place_stack(None, design, CAT, so, [item('SSH-M', 'M3', 6, side='far')], [rim(body, 0, 4.22)])
    assert seats(parts) == [('SO', 0.0, 'up'), ('SSH-M', round(-float(so['length']), 3), 'down')]
    design, body, joints = scene(monkeypatch, occ.cut(occ.plate(2), occ.rod(5.0, -20, 5)))
    stud = item('FHS', 'M5', fc.size_row(fc.family(CAT, 'FHS'), 'M5')['lengths'][-1])
    parts, _ = fp.place_stack(None, design, CAT, stud, [item('WGP-M', 'M5', side='far'), item('NHX-M', 'M5', side='far')],
                              [rim(body, 0, 5.0)])
    assert seats(parts) == [('FHS', 0.0, 'up'), ('WGP-M', -2.0, 'down'), ('NHX-M', -3.0, 'down')]
