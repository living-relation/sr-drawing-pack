"""A hole along no X, Y or Z axis gets a callout in the view that shows its rim as an oval (ADR-285; real parts checked
2026-12-24: a strut's four countersinks were left out)."""
import math
import os

import pytest

pytest.importorskip('OCP')
pytest.importorskip('vtk')

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import bent_parts as B  # noqa: E402
import thread_parts as tp  # noqa: E402
from sheet2d import partdims  # noqa: E402
from sheet2d.annotate import hole_callout_lines  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.anchors import anchor_warnings  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.viewsheet import build_step_sheet, clear_view_geometry  # noqa: E402
from test_hole_steps import sink, turned  # noqa: E402
from vieweng.features3d import model_features  # noqa: E402

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')
T, DEG = 8.0, -35.0


def _bore(x, y, d, z0=-5.0, z1=T + 5.0):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z0), gp_Dir(0, 0, 1)), d / 2, z1 - z0).Shape()


def _moved(shape, x, y):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf, gp_Vec
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(x, y, 0))
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def strut(extra=()):
    """A foot with one straight hole and an arm at 35 degrees: 2 countersunk from above, 2 from below, 2 plain."""
    arm = B.box(0, 0, 0, 100, 40, T)
    cuts = [_bore(x, y, d) for x, y, d in ((30, 10, 4.5), (30, 30, 4.5), (55, 10, 6.6), (55, 30, 6.6), (80, 10, 4.5), (80, 30, 4.5))]
    cuts += [_moved(sink(9.5, 4.5, 90, T), 30, y) for y in (10, 30)] + [_moved(sink(12.6, 6.6, 90, 0, up=False), 55, y) for y in (10, 30)]
    for cut in cuts + list(extra):
        arm = BRepAlgoAPI_Cut(arm, cut).Shape()
    foot = BRepAlgoAPI_Cut(B.box(-60, 0, 0, 64, 40, T), _bore(-40, 20, 5.0)).Shape()
    return BRepAlgoAPI_Fuse(foot, turned(arm, (0, 1, 0), DEG)).Shape()


def _callouts(doc, sheet='dims'):
    d = DrawingDocument.from_dict(doc)
    return sorted((e['view'], ' / '.join(hole_callout_lines(e, d.hole_tol, d.properties))) for s in doc['sheets'] if s['id'] == sheet
                  for e in s['elements'] if e['type'] == 'hole')


def _slanted(doc):
    return [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'no callout, because' in w]


def test_the_model_gives_each_slanted_hole_whole(tmp_path):
    step = str(tmp_path / 'strut.step')
    tp.write_step(step, [(strut([_bore(90, 20, 5.0, z0=3.0)]), 'strut')])
    got = model_features(step)
    holes = [h for h in got['holes'] if h['axis'] is None]
    assert got['tilted'] == len(holes) == 7 and len(got['holes']) == len(got['bores']) == 8
    assert sorted((round(h['dia'], 3), h['through'], [(s['kind'], s['dia'], s['value']) for s in h['steps']]) for h in holes) == [
        (4.5, True, []), (4.5, True, []), (4.5, True, [('csk', 9.5, 90)]), (4.5, True, [('csk', 9.5, 90)]), (5.0, False, []),
        (6.6, True, [('csk', 12.6, 90)]), (6.6, True, [('csk', 12.6, 90)])]
    assert next(h['depth'] for h in holes if not h['through']) == pytest.approx(5.0, abs=1e-4)
    assert not any(h['skew'] for h in holes) and not got['unread']


@needs_screen
def test_slanted_holes_get_their_callouts(tmp_path):
    clear_view_geometry()
    step = str(tmp_path / 'strut.step')
    tp.write_step(step, [(strut(), 'strut')])
    doc, _r = build_step_sheet(step, 'STRUT', key='strut', mode='exact', small_pct=0)
    want = [('2X ⌀4.5 THRU'), ('2X ⌀4.5 THRU / ⌵ ⌀9.5 X 90°'), ('2X ⌀6.6 THRU / ⌵ ⌀12.6 X 90° FAR SIDE'), ('⌀5.0 THRU')]
    for again in range(3):         # made, brought up to date, then every view drawn again from the model
        doc = execute(doc, 'part_dimensions' if again < 2 else 'update_views', {'step': step, 'overall': True} if again < 2 else {'step': step})['document']
        assert sorted(t for _v, t in _callouts(doc)) == want
        assert not _slanted(doc)
        # a centre mark on such a hole is found again too (lost on a real flange, ADR-290)
        assert not [w for w in anchor_warnings(DrawingDocument.from_dict(doc)) if 'lost' in w]
    # the arrow ends on the oval that is drawn, not on the circle the hole would be from straight above
    sheet = next(s for s in doc['sheets'] if s['id'] == 'dims')
    slanted = [e for e in sheet['elements'] if e['type'] == 'hole' and e['feature'].get('slanted')]
    assert len(slanted) == 3
    for el in slanted:
        a = el['anchors']['a']
        assert a['kind'] == 'ellipse' and min(a['rx'], a['ry']) < 0.95 * max(a['rx'], a['ry'])
    # one the engineer deletes stays deleted, and Checks says what is missing
    less = execute(doc, 'delete_hole_callout', {'id': slanted[0]['id']})['document']
    less = execute(less, 'part_dimensions', {'step': step})['document']
    assert len(_callouts(less)) == 3
    assert _slanted(less) == ['2 holes have no callout, because no view looks straight into them: add a note with the size']


@needs_screen
def test_a_step_in_a_face_that_is_not_square_gets_no_wrong_number(tmp_path):
    """A counterbore drilled at an angle into a flat face is deeper on one side: Checks asks for a note. A plain hole there is
    called out."""
    clear_view_geometry()
    block = B.box(0, 0, 0, 80, 40, 20)
    way = gp_Dir(math.sin(math.radians(25)), 0, math.cos(math.radians(25)))
    for x, r, z in ((20, 2.5, -20), (50, 2.5, -20), (50, 5.0, 14)):
        at = gp_Pnt(x + (z - 20) * math.tan(math.radians(25)), 20, z)
        block = BRepAlgoAPI_Cut(block, BRepPrimAPI_MakeCylinder(gp_Ax2(at, way), r, 60).Shape()).Shape()
    step = str(tmp_path / 'block.step')
    tp.write_step(step, [(block, 'block')])
    assert sorted(h['skew'] for h in model_features(step)['holes']) == [False, True]
    doc, _r = build_step_sheet(step, 'BLOCK', key='skew', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    for _again in range(2):         # its rim is drawn as short lines: the callout stays on it when the views are drawn again
        assert _callouts(doc) == [('d_top', '⌀5.0 THRU')]
        assert not [e for s in doc['sheets'] for e in s['elements'] if ((e.get('anchors') or {}).get('a') or {}).get('lost')]
        doc = execute(doc, 'update_views', {'step': step})['document']
    assert len(_slanted(doc)) == 1 and _slanted(doc)[0].startswith('1 hole has no callout, because no view')


@needs_screen
def test_a_slanted_tapped_hole_prints_its_thread(tmp_path):
    from sheet2d.tapped import unplaced
    clear_view_geometry()
    step = str(tmp_path / 'strut.step')
    tp.write_step(step, [(strut([_bore(92, 20, 2.5, z0=1.0)]), 'strut')])
    got = model_features(step)
    low, high = next(ends for h, ends in zip(got['holes'], got['bores']) if abs(h['dia'] - 2.5) < 0.01)
    doc, _r = build_step_sheet(step, 'STRUT', key='tap', mode='exact', small_pct=0)
    doc['properties']['tapped'] = [{'a': high, 'b': low, 'dia': 2.5, 'major': 3.0, 'designation': 'M3x0.5', 'class': '6H', 'length': 5.0,
                                    'drill': 2.5, 'starts': 'a'}]
    assert unplaced(got, doc['properties']) == 0
    doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    assert ('d_top', 'M3x0.5 - 6H ↧ 5.0 / ⌀2.5 ↧ 7.0') in _callouts(doc) and not _slanted(doc)


def test_a_cut_thread_does_not_hide_a_slanted_hole(tmp_path):
    """The edges of a thread cut in the model were taken for a mouth that is not square (a real flange and saddle, 2026-12-24)."""
    block = BRepAlgoAPI_Cut(tp.tapped_block(), _moved(sink(7.0, 4.0, 90, 20.0), 0, 0)).Shape()
    step = str(tmp_path / 'tapped.step')
    tp.write_step(step, [(turned(block, (0, 1, 0), 30), 'tapped')])
    hole, = [h for h in model_features(step)['holes'] if h.get('rims')]
    assert hole['thread'] and not hole['skew'] and not hole['through']
    assert [(s['kind'], s['dia'], s['value']) for s in hole['steps']] == [('csk', 7.0, 90)]


def test_a_countersink_in_a_curved_face_is_not_square(tmp_path):
    bar = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, -30, 0), gp_Dir(0, 1, 0)), 10.0, 60.0).Shape()
    for cut in (_bore(0, 0, 4.0, -20, 20), sink(12.0, 4.0, 90, 12.0)):
        bar = BRepAlgoAPI_Cut(bar, cut).Shape()
    step = str(tmp_path / 'bar.step')
    tp.write_step(step, [(turned(bar, (0, 1, 0), 30), 'bar')])
    assert [h['skew'] for h in model_features(step)['holes'] if h['axis'] is None] == [True]


def test_plain_holes_in_a_slanted_flange_stay_on_the_flat_pattern(tmp_path):
    """A flange at 30 degrees: its plain hole is round on the flat pattern sheet and sized there, not again on its oval
    (handbuilt-cad rules 21c, 81); its countersunk one keeps its callout."""
    import generate_sheet
    from sheet_metal_sample import facts
    clear_view_geometry()
    flange = B.box(0, 0, 0, 60, 40, T)
    for cut in (_bore(30, 10, 5.0), _bore(45, 30, 6.0), _moved(sink(10.0, 6.0, 90, T), 45, 30)):
        flange = BRepAlgoAPI_Cut(flange, cut).Shape()
    part = BRepAlgoAPI_Fuse(B.box(-60, 0, 0, 64, 40, T), turned(flange, (0, 1, 0), -30)).Shape()
    step = str(tmp_path / 'flange.step')
    tp.write_step(step, [(part, 'flange')])
    bare, _r = build_step_sheet(step, 'FLANGE', key='flange', mode='exact', small_pct=0)
    sunk, plain = '⌀6.0 THRU / ⌵ ⌀10.0 X 90°', '⌀5.0 THRU'
    assert sorted(t for _v, t in _callouts(generate_sheet.place_part_dimensions(bare, step))) == sorted([sunk, plain])
    doc = generate_sheet.place_part_dimensions(bare, step, flat=True)
    doc = generate_sheet.place_sheet_metal(doc, facts(), None)
    assert any(s['id'] == 'flat' for s in doc['sheets'])
    assert [t for _v, t in _callouts(doc)] == [sunk] and not _slanted(doc)
    again = execute(doc, 'part_dimensions', {'step': step})['document']         # a changed model
    assert [t for _v, t in _callouts(again)] == [sunk] and not _slanted(again)
    for s in doc['sheets']:
        s['elements'] = [e for e in s['elements'] if e['type'] != 'hole']
    assert _slanted(doc) == ['1 hole has no callout, because no view looks straight into it: add a note with the size']
