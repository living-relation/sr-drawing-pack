"""Two blind holes drilled toward each other are two holes, and a hole with a thin floor is blind: neither prints THRU (ADR-288)."""
import os

import pytest

pytest.importorskip('OCP')

from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import bent_parts as B  # noqa: E402
import thread_parts as tp  # noqa: E402
from sheet2d import partdims  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.features import hole_note, holes_in_view, view_holes  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.viewsheet import build_step_sheet, clear_view_geometry  # noqa: E402
from test_hole_steps import VIEWS  # noqa: E402
from test_angled_faces import _callouts  # noqa: E402
from vieweng.features3d import model_features  # noqa: E402

needs_screen = pytest.mark.skipif(os.name != 'nt' and not os.environ.get('DISPLAY'), reason='needs a display')
H = 40.0        # the block is this tall


def drill(d, deep, top=False, point=False, x=20.0):
    """The tools of one hole drilled from the top or the bottom face; point: with a drill's point past its depth."""
    z, way = (H, -1) if top else (0.0, 1)
    out = [BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 20, z), gp_Dir(0, 0, way)), d / 2, deep).Shape()]
    if point:
        out.append(BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(x, 20, z + way * deep), gp_Dir(0, 0, way)), d / 2, 0, d * 0.3).Shape())
    return out


def block(tmp_path, tools, name='block', long=40.0):
    step = str(tmp_path / (name + '.step'))
    tp.write_step(step, [(B.cut(B.box(0, 0, 0, long, 40, H), *tools), name)])
    return step


def seen(features, view):
    return sorted(' / '.join(hole_note(h['rec'])) for h in view_holes(features, VIEWS[view]))


@pytest.mark.parametrize('low,high,point', [((8, 10), (8, 10), False), ((8, 10), (8, 10), True), ((6, 10), (8, 12), False),
                                            ((6, 10), (8, 12), True), ((8, 19.75), (8, 19.75), False)])
def test_two_holes_drilled_toward_each_other_are_two_holes(tmp_path, low, high, point):
    got = model_features(block(tmp_path, drill(*low, point=point) + drill(*high, top=True, point=point)))
    assert len(got['holes']) == 2 and not any(h['through'] for h in got['holes'])
    for view, (d, deep) in (('top', high), ('bottom', low)):
        same = ' BOTH SIDES' if low == high else ''
        assert seen(got, view) == ['⌀%.1f ↧ %.1f%s' % (d, deep + 1e-6, same)]     # each from its own side
        assert len(holes_in_view(got, VIEWS[view])) == 2                                # and the other one is known to be behind


def test_each_keeps_its_own_counterbore(tmp_path):
    got = model_features(block(tmp_path, drill(6, 10) + drill(10, 4) + drill(6, 14, top=True) + drill(12, 5, top=True)))
    assert (seen(got, 'top'), seen(got, 'bottom')) == (['⌀6.0 ↧ 14.0 / ⌴ ⌀12.0 ↧ 5.0'], ['⌀6.0 ↧ 10.0 / ⌴ ⌀10.0 ↧ 4.0'])


@pytest.mark.parametrize('d,deep,top,point', [(8, 39.0, False, False), (8, 39.7, False, False), (8, 39.7, True, False), (8, 39.95, False, False),
                                              (8, 39.995, False, False), (8, 37.0, False, True), (8, 37.55, True, True)])
def test_a_thin_floor_closes_the_hole(tmp_path, d, deep, top, point):
    hole, = model_features(block(tmp_path, drill(d, deep, top=top, point=point)))['holes']
    assert not hole['through'] and abs(hole['depth'] - deep) < 0.01


@pytest.mark.parametrize('tools,note', [(drill(8, H), '⌀8.0 THRU'), (drill(6, H) + drill(8, 10, top=True), '⌀6.0 THRU / ⌴ ⌀8.0 ↧ 10.0')])
def test_a_through_hole_stays_one(tmp_path, tools, note):
    got = model_features(block(tmp_path, tools))
    assert len(got['holes']) == 1 and seen(got, 'top') == [note]


def test_a_ball_end_closes_the_hole(tmp_path):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
    hole, = model_features(block(tmp_path, drill(8, 20, top=True) + [BRepPrimAPI_MakeSphere(gp_Pnt(20, 20, 20), 4.0).Shape()]))['holes']
    assert not hole['through'] and abs(hole['depth'] - 20.0) < 0.01


def across(d, z=20.0):
    """A hole right through the block from side to side."""
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(-5, 20, z), gp_Dir(1, 0, 0)), d / 2, 60).Shape()


@pytest.mark.parametrize('d', [8, 8.5, 12])
def test_a_hole_that_breaks_into_another_one_is_through(tmp_path, d):
    got = model_features(block(tmp_path, drill(8, 20, top=True) + [across(d)]))
    assert len(got['holes']) == 2 and all(h['through'] for h in got['holes'])


def test_a_hole_out_of_a_slanted_face_or_into_a_slot_is_through(tmp_path):
    from test_hole_steps import turned
    lean = turned(B.box(-40, -10, 0, 120, 60, 30), (0, 1, 0), 25)
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf, gp_Vec
    up = gp_Trsf()
    up.SetTranslation(gp_Vec(0, 0, 38))
    slanted = model_features(block(tmp_path, [BRepBuilderAPI_Transform(lean, up, True).Shape()] + drill(8, H + 5), 'slanted'))
    slot = model_features(block(tmp_path, [B.box(5, -1, 30, 30, 42, 2)] + drill(8, 30), 'slot'))
    assert [[h['through'] for h in f['holes']] for f in (slanted, slot)] == [[True], [True]]


def test_a_plate_between_two_drilled_plates_parts_them(tmp_path):
    slots = [B.box(5, -1, 8, 50, 42, 8), B.box(5, -1, 24, 50, 42, 8)]
    got = model_features(block(tmp_path, slots + drill(8, 12) + drill(8, 12, top=True)))
    assert [h['through'] for h in got['holes']] == [True, True]


def test_a_film_with_no_thickness_is_no_floor(tmp_path):
    """The bore of a real tapped hole ends 0.00015 mm short of the face it comes out of: a slip of the model, not a floor."""
    hole, = model_features(block(tmp_path, drill(8, H - 0.0002)))['holes']
    assert hole['through']


@pytest.mark.parametrize('height,deep', [(20.0, 12.0), (12.3, 12.0)])
def test_two_holes_tapped_toward_each_other_keep_their_own_thread(tmp_path, height, deep):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from test_hole_steps import turned
    half = tp.tapped_block(depth=deep, height=height)
    step = str(tmp_path / 'tapped.step')
    tp.write_step(step, [(BRepAlgoAPI_Fuse(half, turned(half, (1, 0, 0), 180)).Shape(), 'tapped')])
    got = model_features(step)
    want = ['THREAD ⌀6.0 X 1 PITCH ↧ %.1f / ⌀4.92 ↧ 12.0 / BOTH SIDES' % h['thread']['length'] for h in got['holes']]
    assert len(got['holes']) == 2 and not any(h['through'] or h['thread']['through'] for h in got['holes'])
    assert [seen(got, 'top'), seen(got, 'bottom')] == [[w] for w in want]


def test_a_tapped_hole_with_a_thin_floor_is_blind(tmp_path):
    step = str(tmp_path / 'tapped.step')
    tp.write_step(step, [(tp.tapped_block(depth=12.0, height=12.3), 'tapped')])
    hole, = model_features(step)['holes']
    assert hole['thread'] and not hole['through'] and not hole['thread']['through']


@pytest.mark.parametrize('core', [5.0, 6.5, 6.95])
def test_a_groove_round_a_core_opens_at_its_own_face(tmp_path, core):
    """The middle of the bore is metal there (the rings on both ends of a real capacitor): it is still open where it was cut."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    ring = lambda deep, top: BRepAlgoAPI_Cut(drill(14, deep, top=top)[0], drill(2 * core, deep, top=top)[0]).Shape()
    got = model_features(block(tmp_path, [ring(0.7, True), ring(0.2, False)]))
    assert (seen(got, 'top'), seen(got, 'bottom')) == (['⌀14.0 ↧ 0.7'], ['⌀14.0 ↧ 0.2'])


def test_a_face_buried_in_metal_is_no_hole(tmp_path):
    from vieweng import holes

    class Metal:
        def __call__(self, p):
            return True
    faces = [{'kind': 'cyl', 'r': 1.0, 't0': 0.0, 't1': 4.0}]
    assert holes._air({'d': (0.0, 0.0, 1.0), 'base': (0.0, 0.0, 0.0), 'segs': {1.0: (0.0, 4.0)}}, faces, Metal()) is None


def test_walls_with_air_between_them_stay_one_hole(tmp_path):
    """A hole through both sides of a channel is drilled in one go."""
    got = model_features(block(tmp_path, [B.box(5, -1, 10, 40, 42, 20)] + drill(8, H)))
    assert len(got['holes']) == 1 and seen(got, 'top') == ['⌀8.0 THRU']


@needs_screen
def test_each_side_of_the_part_calls_out_its_own_holes(tmp_path):
    clear_view_geometry()
    tools = (drill(8, 10, point=True) + drill(8, 10, top=True, point=True) + drill(6, 12, x=45) + drill(6, 8, top=True, x=45)
             + drill(6, 10, x=65) + drill(8, 15, top=True, x=65) + drill(8, 39, x=85))
    step = block(tmp_path, tools, long=100.0)
    doc, _r = build_step_sheet(step, 'FACING', key='facing', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    for _again in range(2):
        text = {v: sorted(t for w, t in _callouts(doc) if w == v) for v in ('d_top', 'd_bottom')}
        assert text['d_top'] == ['⌀6.0 ↧ 8.0', '⌀8.0 ↧ 10.0 BOTH SIDES', '⌀8.0 ↧ 15.0']
        assert text['d_bottom'] == ['⌀6.0 ↧ 10.0', '⌀6.0 ↧ 12.0', '⌀8.0 ↧ 39.0']
        assert not [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'hole' in w.lower()]
        doc = execute(doc, 'update_views', {'step': step})['document']


@needs_screen
def test_a_hole_cut_later_from_the_other_side_is_listed(tmp_path):
    """The drawing has no view from below yet: Checks says a hole has no size, and the hole on top keeps its own words."""
    clear_view_geometry()
    one = block(tmp_path, drill(8, 10, top=True), 'one')
    doc, _r = build_step_sheet(one, 'LATER', key='later', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': one, 'overall': True})['document']
    assert not [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'hole' in w.lower()]
    two = block(tmp_path, drill(8, 10, top=True) + drill(8, 12), 'two')
    doc = execute(doc, 'update_views', {'step': two})['document']
    assert _callouts(doc) == [('d_top', '⌀8.0 ↧ 10.0')]
    assert [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'hole' in w.lower()]


@needs_screen
def test_a_blind_hole_that_becomes_a_through_hole_is_called_out_once(tmp_path):
    """Seen in work Fusion: its callout from below stayed beside the one on top, both for the same holes (ADR-290)."""
    clear_view_geometry()
    base = drill(8, H, x=20) + drill(8, H, x=45) + drill(6, 12, x=85)
    blind, through = (block(tmp_path, base + drill(8, deep, x=65), 'b%d' % deep, long=100.0) for deep in (30, 40))
    doc, _r = build_step_sheet(blind, 'ONCE', key='once', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': blind, 'overall': True})['document']
    before = [('d_bottom', '⌀6.0 ↧ 12.0'), ('d_bottom', '⌀8.0 ↧ 30.0'), ('d_top', '2X ⌀8.0 THRU')]
    assert sorted(_callouts(doc)) == before
    doc = execute(doc, 'update_views', {'step': through})['document']
    assert sorted(_callouts(doc)) == [('d_bottom', '⌀6.0 ↧ 12.0'), ('d_top', '3X ⌀8.0 THRU')]
    doc = execute(doc, 'update_views', {'step': blind})['document']
    assert sorted(_callouts(doc)) == before


@pytest.mark.parametrize('tools,note', [
    (drill(8, 10) + drill(8, 10, top=True), '⌀8.0 ↧ 10.0 BOTH SIDES'),
    (drill(6, 12) + drill(10, 4) + drill(6, 12, top=True) + drill(10, 4, top=True), '⌀6.0 ↧ 12.0 / ⌴ ⌀10.0 ↧ 4.0 / BOTH SIDES'),
    (drill(6, H) + drill(12, 3) + drill(12, 3, top=True), '⌀6.0 THRU / ⌴ ⌀12.0 ↧ 3.0 BOTH SIDES'),
    (drill(6, H) + drill(12, 3) + drill(12, 3, top=True) + drill(16, 1), '⌀6.0 THRU / ⌴ ⌀12.0 ↧ 3.0 BOTH SIDES / ⌴ ⌀16.0 ↧ 1.0 FAR SIDE'),
    (drill(6, H) + drill(12, 3) + drill(12, 4, top=True), '⌀6.0 THRU / ⌴ ⌀12.0 ↧ 4.0 / ⌴ ⌀12.0 ↧ 3.0 FAR SIDE')])
def test_what_is_the_same_on_both_faces_is_said_once(tmp_path, tools, note):
    """handbuilt-cad DRAWING-RULES 21d (ADR-309)."""
    got = model_features(block(tmp_path, tools))
    assert seen(got, 'top') == [note]


@needs_screen
def test_equal_holes_from_both_sides_get_one_callout_and_no_view_from_behind(tmp_path):
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry
    clear_view_geometry()
    step = block(tmp_path, drill(8, 10, x=20) + drill(8, 10, top=True, x=20) + drill(8, 10, top=True, x=60), long=80.0)
    other = block(tmp_path, drill(8, 10, x=20) + drill(8, 12, top=True, x=20) + drill(8, 10, top=True, x=60), 'other', long=80.0)
    doc, _r = build_step_sheet(step, 'BLOCK', key='both', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    assert sorted(_callouts(doc)) == [('d_top', '⌀8.0 ↧ 10.0'), ('d_top', '⌀8.0 ↧ 10.0 BOTH SIDES')]
    assert not any(e.get('id') == 'd_bottom' for s in doc['sheets'] for e in s['elements'])
    assert not [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'hole' in w.lower()]
    # a drawing with a view from behind: when the two become equal, one callout is left
    doc, _r = build_step_sheet(other, 'BLOCK', key='both', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': other, 'overall': True})['document']
    assert ('d_bottom', '⌀8.0 ↧ 10.0') in [c for s in doc['sheets'] for c in _callouts(doc, s['id'])]
    doc = execute(doc, 'update_views', {'step': step})['document']
    left = [c for s in doc['sheets'] for c in _callouts(doc, s['id'])]
    assert sorted(left) == [('d_top', '⌀8.0 ↧ 10.0'), ('d_top', '⌀8.0 ↧ 10.0 BOTH SIDES')], left
    # and when they differ again, the one behind is not told by the callout in front: it has its own, or Checks lists it
    doc = execute(doc, 'update_views', {'step': other})['document']
    left = sorted(c for s in doc['sheets'] for c in _callouts(doc, s['id']))
    assert not any('BOTH' in t for _v, t in left), left
    assert ('d_bottom', '⌀8.0 ↧ 10.0') in left or [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'hole' in w.lower()], left


@needs_screen
def test_a_second_leader_on_a_hole_is_listed(tmp_path):
    from sheet2d.draftcheck import problems
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry
    clear_view_geometry()
    step = block(tmp_path, drill(8, H))
    doc, _r = build_step_sheet(step, 'BLOCK', key='two', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    told = lambda d: [w for w, _s, _e in problems(DrawingDocument.from_dict(d), lambda _s, e: e['id']) if 'second leader' in w]
    assert not told(doc)
    sheet = next(s for s in doc['sheets'] if s['id'] == 'dims')
    hole = next(e for e in sheet['elements'] if e['type'] == 'hole')
    pick = {'x': hole['ax'], 'y': hole['ay']}
    more = execute(doc, 'smart_dimension', {'sheet': 'dims', 'picks': [pick], 'at': {'x': pick['x'] + 25, 'y': pick['y'] - 20}, 'measure': 'diameter', 'step': step})['document']
    assert len(told(more)) == 1
    note = execute(doc, 'place_text_note', {'sheet': 'dims', 'x': pick['x'] + 25, 'y': pick['y'] - 20, 'ax': pick['x'], 'ay': pick['y'], 'text': '⌀8 REAM', 'view': hole['view']})['document']
    assert len(told(note)) == 1
