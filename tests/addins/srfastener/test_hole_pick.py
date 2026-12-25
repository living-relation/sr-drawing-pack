"""Wherever the engineer picks on a hole, SR Fastener finds the same size and the same seat (ADR-312)."""
import math
import types

import pytest

from test_place_reuse import fp

pytest.importorskip('OCP')
import holes  # noqa: E402
import occ_fusion as occ  # noqa: E402
from test_stacks_unchanged import CAT, item, scene, seats  # noqa: E402

fc = fp.fc
SOLIDS = holes.solids()
ROOT = types.SimpleNamespace(allOccurrences=[], entityToken='root', occurrences=[])
DESIGN = types.SimpleNamespace(rootComponent=ROOT, activeOccurrence=None)


def side_of(name, what, z):
    """'top' or 'bottom': the side of the plate a pick at height z means."""
    _solid, _thread, _dia, recess, both = SOLIDS[name]
    if not both or name == 'countersunk through a thin sheet':
        return 'top'
    if recess and what != 'edge':
        return 'top'
    return 'top' if z > (-9.9 if recess else -5.0) else 'bottom'


@pytest.mark.parametrize('name', SOLIDS)
def test_every_spot_gives_the_same_size_and_seat(monkeypatch, name):
    solid, thread, dia, recess, both = SOLIDS[name]
    occ.patch(monkeypatch, fp)
    part = holes.body(solid, thread)
    spots = holes.spots(part)
    assert len(spots) >= 3
    got = {}
    for what, pick, z in spots:
        if name == 'modeled thread' and -6.6 < z < -3.4:
            continue        # near the middle of the thread either end is right
        hole = fp.read_hole(pick, False, DESIGN)
        where = '%s at %.2f' % (what, z)
        assert hole is not None, where
        assert hole.radius * 20 == pytest.approx(dia, abs=1e-6), where
        assert hole.thread == thread and hole.unclear is None, where
        side = side_of(name, what, z)
        assert ('top' if hole.into.z < 0 else 'bottom') == side, where
        assert hole.shape.recess == (recess if side == 'top' else None), where
        size = fc.size_for(CAT, fc.family(CAT, 'SSH-M'), None, hole.thread, hole.radius * 2)
        assert size == ('M6' if thread else 'M5'), where
        off = fp.seat_of(item('SSH-M', size, 20), hole)[0]
        got.setdefault(side, set()).add((round(hole.centre.z * 10, 3), round(off * 10, 3)))
    assert all(len(v) == 1 for v in got.values()), got
    mouth, off = got['top'].pop()
    assert mouth == 0.0
    if recess != 'countersunk':
        assert off == {'counterbored': -5.4, 'counterbored and tapped': -4.0, 'counterbored, edges chamfered': -5.4}.get(name, 0.0)


def put(monkeypatch, name, code, size, length, z=0.0, rows=()):
    """(where the parts landed, notes) for a screw put in the test hole, picked at the round edge nearest z."""
    solid, thread = SOLIDS[name][:2]
    design, _body, joints = scene(monkeypatch, solid)
    part = holes.body(solid, thread)
    edge = min((e for e in part.edges if e.geometry.kind == 'circle' and e.geometry.radius < 1.4),
               key=lambda e: abs(e.geometry.center.z * 10 - z))
    parts, notes = fp.place_stack(None, design, CAT, item(code, size, length), list(rows), [edge])
    return seats(parts), notes, joints


@pytest.mark.parametrize('name, code, size, seat, note', [
    ('countersunk', 'SFH-M', 'M5', 0.0, None),
    ('countersunk', 'SFH-M', 'M4', -1.12, None),
    ('countersunk', 'SFH-M', 'M6', 1.12, 'stands 1.12 mm above the face'),
    ('countersunk and tapped', 'SFH-M', 'M6', 0.0, None),
    ('counterbored and countersunk', 'SFH-M', 'M5', -3.0, None),
    ('plain, through', 'SFH-M', 'M5', 0.0, 'no countersink'),
    ('chamfered and tapped', 'SFH-M', 'M6', 0.0, 'no countersink'),
    ('countersunk', 'SFH-I', '#10', None, '82 degree head and the countersink is 90 degrees'),
    ('counterbored', 'SSH-M', 'M5', -5.4, None),
    ('counterbored', 'SBH-M', 'M5', -5.4, None),
    ('counterbored', 'SSH-M', 'M8', 0.0, 'too wide for the counterbore'),
    ('counterbored and tapped', 'SSH-M', 'M6', -4.0, None),
    ('chamfered and tapped', 'SSH-M', 'M6', 0.0, None),
    ('modeled thread', 'SSH-M', 'M6', 0.0, None),
    ('chamfered and tapped', 'SSF-M', 'M6', -0.682, None),
    ('plain, through', 'SSF-M', 'M5', 0.0, None),
    ('countersunk', 'SSH-M', 'M5', -1.35, 'does not suit a countersunk hole'),
    ('in the floor of a wide pocket', 'HHB-M', 'M5', 0.0, None),
])
@pytest.mark.parametrize('pick', [0.0, -2.0, -5.4])
def test_each_head_sits_where_it_touches(monkeypatch, name, code, size, seat, note, pick):
    if SOLIDS[name][3] is None:
        pick /= 10.0        # on these the lower round edge is the far end's
    length = min(fc.size_row(fc.family(CAT, code), size)['lengths'], key=lambda x: abs(x - (0.75 if code.endswith('I') else 16)))
    got, notes, joints = put(monkeypatch, name, code, size, length, pick)
    assert got[0][2] == 'up'
    if seat is not None:
        assert got[0][1] == pytest.approx(seat, abs=2e-3)
    assert (notes == []) if note is None else (len(notes) == 1 and note in notes[0]), notes


def test_joint_holds_the_edge_the_head_sits_on(monkeypatch):
    _, _, joints = put(monkeypatch, 'counterbored', 'SSH-M', 'M5', 16)
    _part, hole, offset = joints[0]
    height, edge = hole.rim_near(offset)
    assert height == pytest.approx(offset) == pytest.approx(-0.54) and edge.geometry.radius == pytest.approx(0.275)


def test_washers_stack_on_the_counterbore_floor(monkeypatch):
    near = [item('WGP-M', 'M5', side='near')]       # 10 mm wide: it just goes in
    got, notes, _ = put(monkeypatch, 'counterbored', 'SSH-M', 'M5', 16, rows=near)
    assert got == [('WGP-M', -5.4, 'up'), ('SSH-M', -4.4, 'up')] and notes == []


def test_a_washer_put_down_before_the_screw_in_a_counterbore(monkeypatch):
    solid = SOLIDS['counterbored'][0]
    design, body, _ = scene(monkeypatch, solid)
    top = next(e for e in body.edges if e.geometry.kind == 'circle' and e.geometry.center.z == 0)
    first, _ = fp.place_stack(None, design, CAT, item('WGP-M', 'M5'), [], [top])
    then, _ = fp.place_stack(None, design, CAT, item('SSH-M', 'M5', 16), [], [top])
    assert seats(first + then) == [('WGP-M', -5.4, 'up'), ('SSH-M', -4.4, 'up')]


def test_two_picks_on_one_hole_place_one_screw(monkeypatch):
    solid = SOLIDS['countersunk'][0]
    design, body, _ = scene(monkeypatch, solid)
    edges = [e for e in body.edges if e.geometry.kind == 'circle' and e.geometry.center.z > -0.5]
    assert len(edges) == 2
    parts, _ = fp.place_stack(None, design, CAT, item('SFH-M', 'M5', 16), [], edges)
    assert len(parts) == 1


def test_a_tilted_hole_reads_the_same(monkeypatch):
    occ.patch(monkeypatch, fp)
    part = holes.body(occ.tilt(SOLIDS['counterbored'][0]))
    walls = [f for f in part.faces if fp.fh.selectable(f)]
    assert len(walls) == 3
    for f in walls:
        hole = fp.read_hole((f, f.pointOnFace), False, DESIGN)
        assert hole.radius * 20 == pytest.approx(5.5) and hole.shape.recess == 'counterbored'
        assert hole.centre.distanceTo(occ.V(3, -2, 5)) < 1e-6
        assert fp.seat_of(item('SSH-M', 'M5', 16), hole)[0] == pytest.approx(-0.54)


@pytest.mark.parametrize('name', ['countersunk', 'countersunk, blind', 'chamfered and tapped, blind', 'counterbored'])
def test_flip_turns_the_part_round_in_place(monkeypatch, name):
    """At every round edge, as before: a stud that stands out of a blind hole, for one. The size stays the hole's."""
    solid, thread, dia = SOLIDS[name][:3]
    occ.patch(monkeypatch, fp)
    for _what, pick, _z in holes.spots(holes.body(solid, thread)):
        straight, turned = (fp.read_hole(pick, flip, DESIGN) for flip in (False, True))
        assert turned.into.z == -straight.into.z and turned.radius * 20 == pytest.approx(dia) and turned.thread == thread
        ring = None if isinstance(pick, tuple) else fp.fh.circle(pick)
        assert turned.centre.z == pytest.approx(ring.center.z if ring else straight.centre.z)
        assert fp.seat_of(item('SSH-M', 'M5', 16), turned) == (0.0, None)
        assert fp.seat_of(item('SFH-M', 'M5', 16), turned) == (0.0, 'Hex-Drive Flat Head Screw M5: the hole has no countersink for its head')


def test_a_repeated_tapped_hole_has_the_thread_of_the_first(monkeypatch):
    occ.patch(monkeypatch, fp)
    solid = occ.cut(occ.plate(10), occ.rod(5.035, -20, 5, x=-8), occ.rod(5.035, -20, 5, x=8), occ.rod(5.0, -20, 5))
    part = holes.body(solid, 'M6x1')
    feature = part.parentComponent.features.holeFeatures[0]
    bores = {round(f.geometry.origin.x * 10): f for f in feature.sideFaces}
    feature.sideFaces = occ.List([bores[-8]])
    assert [fp.read_hole((bores[x], None), False, DESIGN).thread for x in (-8, 8, 0)] == ['M6x1', 'M6x1', None]


def test_unclear_holes_say_so(monkeypatch):
    occ.patch(monkeypatch, fp)
    part = holes.body(occ.cut(occ.plate(10), occ.rod(5.5, -20, 5), occ.rod(8, -6, 5), occ.rod(12, -3, 5)))
    for _what, pick, z in holes.spots(part):
        hole = fp.read_hole(pick, False, DESIGN)
        if hole.into.z < 0:
            assert hole.unclear == 'it has 3 different diameters (12 mm, 8 mm, 5.5 mm)'


def test_a_hole_through_a_round_tube(monkeypatch):
    occ.patch(monkeypatch, fp)
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    bar = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(-3, 0, 0), gp_Dir(1, 0, 0)), 1.0, 6.0).Shape()
    part = holes.body(occ.cut(bar, occ.rod(5.5, 0, 20)))
    wall = next(f for f in part.faces if f.geometry.surfaceType == 'cylinder' and fp.fh._is_wall(f))
    hole = fp.read_hole((wall, wall.pointOnFace), False, DESIGN)
    assert hole.into.z == -1.0 and hole.centre.z == pytest.approx(1.0, abs=1e-3)      # the crown of the tube
    assert hole.radius * 20 == pytest.approx(5.5)


def test_faces_that_are_no_hole_do_not_light_up(monkeypatch):
    occ.patch(monkeypatch, fp)
    part = holes.body(occ.join(occ.cut(occ.plate(10), occ.rod(5.5, -20, 5, x=10)), occ.rod(8, -1, 6, x=-10)))
    lit = [f for f in part.faces if fp.fh.selectable(f)]
    assert [round(f.geometry.radius * 20, 3) for f in lit] == [5.5]
    boss = next(f for f in part.faces if f.geometry.surfaceType == 'cylinder' and f is not lit[0])
    assert fp.read_hole((boss, None), False, DESIGN) is None
    rim = next(e for e in boss.edges if e.geometry.kind == 'circle' and e.geometry.center.z > 0.5)
    hole = fp.read_hole(rim, False, DESIGN)     # a round edge on no hole reads by itself, as before
    assert hole.radius * 20 == pytest.approx(8) and hole.into.z == -1.0


def test_a_click_in_the_frame_of_the_whole_design_is_taken_to_the_part(monkeypatch):
    occ.patch(monkeypatch, fp)
    part = holes.body(SOLIDS['plain, through'][0])
    wall = next(f for f in part.faces if f.geometry.surfaceType == 'cylinder')
    near_top = occ.V(0.275, 0, -0.1, True)
    assert fp.fh.clicked(wall, [occ.V(7, 0, 0, True), near_top]) is near_top
    assert fp.fh.clicked(wall, [occ.V(7, 0, 0, True)]) is None
    assert fp.read_hole((wall, near_top), False, DESIGN).centre.z == 0.0


def test_outline_rules_without_a_model():
    hs = fp.hs
    cap = item('SSH-M', 'M5', 16)
    shape, mouth, way = hs.describe([hs.Part(0, 0.275, 1, 0.275)], 1.0)
    assert (mouth, way, shape.body_depth) == (1, -1, 0)
    assert hs.seat(cap, shape) == (0.0, None) and hs.seat(cap, None) == (0.0, None)
    assert hs.describe([], 0.0) is None
    two = hs.describe([hs.Part(0, 0.3, 1, 0.3, thread='M6x1'), hs.Part(1, 0.4, 2, 0.4, thread='M8x1.25')], 0.0)[0]
    assert two.unclear == 'it has two threads (M6x1, M8x1.25)'
    assert hs.stop_depth([(0, 0.5, 0.2, 0.3), (0.2, 0.3, 1, 0.3)], 0.4) == pytest.approx(0.1)
    assert math.isclose(hs.outer_radius(item('HHB-M', 'M5', 16)) * 20, 8 / math.cos(math.pi / 6), rel_tol=1e-6)
