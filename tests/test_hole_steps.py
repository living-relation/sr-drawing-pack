"""Counterbores and countersinks print from the face they are cut from, at every countersink angle, and one that cannot be
printed is listed (ADR-280; handbuilt-cad DRAWING-RULES 21b and its `tests/test_countersinks.py`)."""
import math

import pytest

pytest.importorskip('OCP')

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf  # noqa: E402

import bent_parts as B  # noqa: E402
from sheet2d.features import hole_note, holes_in_view  # noqa: E402
from sheet2d.units import shown_units  # noqa: E402

VIEWS = {'top': ((0, 0, 1), (1, 0, 0), (0, 1, 0)), 'bottom': ((0, 0, -1), (1, 0, 0), (0, -1, 0)), 'front': ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
         'back': ((0, 1, 0), (-1, 0, 0), (0, 0, 1)), 'right': ((1, 0, 0), (0, 1, 0), (0, 0, 1)), 'left': ((-1, 0, 0), (0, -1, 0), (0, 0, 1))}


def plate(t):
    return B.box(-15, -15, 0, 30, 30, t)


def bore(d, z0, z1):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, z0), gp_Dir(0, 0, 1)), d / 2, z1 - z0).Shape()


def sink(big, d, deg, z, up=True):
    """A cone whose wide end is at z; up: it opens toward +Z."""
    way = gp_Dir(0, 0, -1 if up else 1)
    return BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0, 0, z), way), big / 2, d / 2, (big - d) / 2 / math.tan(math.radians(deg / 2))).Shape()


def turned(shape, axis, deg):
    t = gp_Trsf()
    t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*axis)), math.radians(deg))
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


@pytest.fixture
def read(tmp_path):
    """The callout of the one hole in a view, and what is listed as not called out, from a STEP file."""
    from test_unfold import _step
    from vieweng.features3d import model_features
    n = []

    def go(shape, view='top'):
        n.append(1)
        got = model_features(_step(tmp_path, shape, '%d.step' % len(n)))
        seen = holes_in_view(got, VIEWS[view])
        assert len(seen) <= 1
        return hole_note(seen[0]['rec'], shown_units({'units': 'mm'})) if seen else [], [(what, why) for _a, what, why, _n in got['unread']]
    return go


@pytest.mark.parametrize('deg', [60, 82, 90, 100, 110, 120])
def test_every_countersink_angle_prints_on_both_faces(read, deg):
    """100 and wider were left off; 90 printed as 9 and 100 as 1 (work Fusion, 2026-12-24)."""
    near, far = ['⌀5.0 THRU', '⌵ ⌀9.0 X %d°' % deg], ['⌀5.0 THRU', '⌵ ⌀9.0 X %d° FAR SIDE' % deg]
    part = B.cut(plate(6), bore(5, -1, 7), sink(9, 5, deg, 6))
    assert read(part) == (near, []) and read(part, 'bottom') == (far, [])
    part = B.cut(plate(6), bore(5, -1, 7), sink(9, 5, deg, 0, up=False))
    assert read(part) == (far, []) and read(part, 'bottom') == (near, [])


def test_both_faces(read):
    s = B.cut(plate(8), bore(5, -1, 9))
    assert read(B.cut(s, sink(9, 5, 90, 8), sink(8, 5, 100, 0, up=False)))[0] == ['⌀5.0 THRU', '⌵ ⌀9.0 X 90°', '⌵ ⌀8.0 X 100° FAR SIDE']
    assert read(B.cut(s, sink(9, 5, 90, 8), sink(9, 5, 90, 0, up=False)))[0] == ['⌀5.0 THRU', '⌵ ⌀9.0 X 90° BOTH SIDES']
    two = B.cut(s, bore(12, 6, 9), bore(10, -1, 3))
    assert read(two)[0] == ['⌀5.0 THRU', '⌴ ⌀12.0 ↧ 2.0', '⌴ ⌀10.0 ↧ 3.0 FAR SIDE']
    assert read(two, 'bottom')[0] == ['⌀5.0 THRU', '⌴ ⌀10.0 ↧ 3.0', '⌴ ⌀12.0 ↧ 2.0 FAR SIDE']
    assert read(B.cut(s, bore(9, 5, 9), sink(9, 5, 90, 0, up=False)))[0] == ['⌀5.0 THRU', '⌴ ⌀9.0 ↧ 3.0', '⌵ ⌀9.0 X 90° FAR SIDE']
    assert read(B.cut(s, bore(9, -1, 2)))[0] == ['⌀5.0 THRU', '⌴ ⌀9.0 ↧ 2.0 FAR SIDE']


def test_near_is_the_face_the_view_looks_at(read):
    s = B.cut(plate(4), bore(5, -1, 5), sink(9, 5, 90, 4))      # cut from its +Z face
    for axis, deg, view, behind in (((1, 0, 0), 90, 'front', 'back'), ((0, 1, 0), 90, 'right', 'left')):
        assert read(turned(s, axis, deg), view)[0][1] == '⌵ ⌀9.0 X 90°'
        assert read(turned(s, axis, -deg), view)[0][1] == '⌵ ⌀9.0 X 90° FAR SIDE'
        assert read(turned(s, axis, -deg), behind)[0][1] == '⌵ ⌀9.0 X 90°'


def test_steps_on_one_face_stay_on_that_face(read):
    s = B.cut(plate(12), bore(5, -1, 13), bore(9, 6, 13))
    assert read(B.cut(s, bore(12, 10, 13)))[0] == ['⌀5.0 THRU', '⌴ ⌀9.0 ↧ 6.0', '⌴ ⌀12.0 ↧ 2.0']       # the narrow one said FAR SIDE
    assert read(B.cut(s, sink(11, 9, 90, 12)))[0] == ['⌀5.0 THRU', '⌴ ⌀9.0 ↧ 6.0', '⌵ ⌀11.0 X 90°']
    assert read(B.cut(plate(8), bore(5, -1, 9), bore(12, 5, 9), sink(9, 5, 90, 5)))[0] == ['⌀5.0 THRU', '⌴ ⌀12.0 ↧ 3.0', '⌵ ⌀9.0 X 90°']


def test_drill_points_are_no_countersinks(read):
    blind = B.cut(plate(12), bore(5, 4, 13))
    for deg in (118, 135):
        tip = sink(5, .001, deg, 4)
        assert read(B.cut(blind, tip, sink(9, 5, 90, 12)))[0][1:] == ['⌵ ⌀9.0 X 90°']
        assert read(B.cut(blind, tip)) == (['⌀5.0 ↧ 8.0'], [])
        step = B.cut(plate(12), bore(5, -1, 13), bore(10, 6, 13), sink(10, 5, deg, 6))         # a wider drill's floor
        assert read(step) == (['⌀5.0 THRU', '⌴ ⌀10.0 ↧ 6.0'], [])


@pytest.mark.parametrize('cut, what, why', [
    ([sink(6, 5, 6, 12)], '⌀6 X 6° cone', 'a taper'),
    ([sink(9, 5, 140, 12)], '⌀9 X 140° cone', 'wider than any countersink'),
    ([sink(5.5, 5, 90, 12)], '⌀5.5 X 90° cone', 'a broken edge'),
    ([bore(9, 4, 6)], '⌀9 bore', 'it is inside the hole, not at either end'),
    ([bore(9, 4, 6), bore(7, 6, 13)], '⌀9 bore', 'an undercut: the bore above it is narrower'),
    ([bore(9, 6, 13), sink(9, 5, 90, 6)], '⌀9 X 90° cone', 'it is the floor of a wider bore')])
def test_what_cannot_be_read_is_listed(read, cut, what, why):
    lines, unread = read(B.cut(plate(12), bore(5, -1, 13), *cut))
    assert unread == [('%s in the ⌀5 hole' % what, why)] and not any('⌵' in x or 'FAR' in x for x in lines)


def test_a_cone_with_no_bore_is_listed(read):
    assert read(B.cut(plate(2), sink(9, 5, 90, 2))) == ([], [('⌀9 X 90° cone', 'it has no straight bore')])


def test_checks_says_what_is_not_called_out():
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument
    from sheet2d.partdims import warnings
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc['properties']['hole_unread'] = [['Z', '⌀6 X 6° cone in the ⌀5 hole', 'a taper', 2], ['Z', '⌀5.5 X 90° cone in the ⌀5 hole', 'a broken edge', 1]]
    assert warnings(DrawingDocument.from_dict(doc)) == ['2X ⌀6 X 6° cone in the ⌀5 hole is not called out (a taper): add a note with its size',
                                                        '⌀5.5 X 90° cone in the ⌀5 hole is not called out (a broken edge): add a note with its size']
    doc['notes'] = [{'text': 'BREAK ALL EDGES .25'}]
    assert len(warnings(DrawingDocument.from_dict(doc))) == 1


def test_a_callout_saved_before_keeps_its_words():
    old = {'dia': 6.6, 'through': True, 'cbore': [12.0, 2.8], 'fcbore': [9.0, 1.0], 'csk': None}
    assert hole_note(old, shown_units({'units': 'mm'})) == ['⌀6.6 THRU', '⌴ ⌀12.0 ↧ 2.8', '⌴ ⌀9.0 ↧ 1.0 FAR SIDE']


def test_a_depth_prints_the_models_own_number(tmp_path):
    """.375 in deep: by way of 9.5 mm it printed .37 (ADR-282), then .38 for want of a third place (ADR-326)."""
    from test_unfold import _step
    from vieweng.features3d import model_features
    got = model_features(_step(tmp_path, B.cut(plate(20), bore(6.35, 20 - 9.525, 21), bore(12.7, 20 - 3.175, 21))))
    seen, = holes_in_view(got, VIEWS['top'])
    assert hole_note(seen['rec'], shown_units({'units': 'in'})) == ['⌀.25 ↧ .375', '⌴ ⌀.50 ↧ .125']


def test_checks_says_when_a_cut_thread_starts_below_the_face(tmp_path):
    """The thread of a real saddle ran from 3 to 9 mm deep and its callout read as 6 mm from the face (2026-12-24)."""
    import thread_parts as tp
    from test_unfold import _step
    from vieweng.features3d import model_features

    def unread(shape, name):
        got = model_features(_step(tmp_path, shape, name))
        assert [h['thread'] is not None for h in got['holes']] == [True]
        return [(what, why) for _a, what, why, _n in got['unread']]
    low = tp.tapped_block(short=5.0)            # the bore is 12 deep; the thread stops well below the face
    (what, why), = unread(low, 'low.step')
    assert what == 'start of the thread in the ⌀4.92 hole' and why.endswith('mm below the face: check the model')
    assert float(why.split()[2]) == pytest.approx(4.0, abs=0.8)
    assert unread(turned(low, (0, 1, 0), 30), 'low30.step') == [(what, why)]
    assert unread(tp.tapped_block(short=1.0), 'high.step') == []
    sunk = B.BRepAlgoAPI_Cut(low, tp.moved(bore(9.0, 17.0, 25.0))).Shape()      # a 3 mm counterbore: about 1 mm is left
    assert unread(sunk, 'sunk.step') == []
