"""First-draft auto layout ported from handbuilt-cad (ADR-121): balloon order and untangling, leader tips on drawn
lines, overall dimensions, hole callouts, centre marks, layout and balloon checks, DRAWN filled at generation."""
import math

import pytest

from sheet2d.autodims import overall_dims, place_text
from sheet2d.autodraft import PointGrid, choose_anchors, on_line_candidates
from sheet2d.callouts import balloon_counts, crosses, layout_balloons, untangle
from sheet2d.commands import execute


# --- balloons (DRAWING-RULES 27, asm.place_balloons) --------------------------------------------------------------

def _leaders(placements):
    return [((x, y), (ax, ay)) for x, y, ax, ay in placements]


def test_ring_leaders_do_not_cross():
    view = (100.0, 100.0, 80.0, 80.0)
    # tips scattered so the plain slot order would cross
    tips = [(170, 175), (110, 105), (175, 110), (105, 170), (140, 140), (120, 160), (160, 120), (150, 170)]
    placements, _lines = layout_balloons(view, tips, 'square', False, [], (432.0, 279.0), False)
    legs = _leaders(placements)
    for i in range(len(legs)):
        for j in range(i + 1, len(legs)):
            assert not crosses(legs[i][0], legs[i][1], legs[j][0], legs[j][1])
    counts = balloon_counts(placements, 5.2)
    assert counts['placed'] == 8 and counts['overlaps'] == 0 and counts['crossings'] == 0


def test_untangle_swaps_two_crossing_leaders():
    placed = [(0.0, 10.0, 10.0, 0.0, 'top'), (10.0, 10.0, 0.0, 0.0, 'top')]
    assert crosses((0, 10), (10, 0), (10, 10), (0, 0))
    out = untangle(placed)
    (x1, y1, ax1, ay1, _), (x2, y2, ax2, ay2, _) = out
    assert not crosses((x1, y1), (ax1, ay1), (x2, y2), (ax2, ay2))
    assert {(ax1, ay1), (ax2, ay2)} == {(10.0, 0.0), (0.0, 0.0)}


def test_balloon_counts_report_overlap_crowding_and_crossings():
    placed = [(0, 0, 50, 50), (5, 0, 51, 50), (50, 0, 0, 50)]
    c = balloon_counts(placed, 5.2)
    assert c['overlaps'] >= 1 and c['crowded'] >= 1 and c['crossings'] >= 1


# --- leader tips on drawn lines (DRAWING-RULES 24, asm.choose_anchors) --------------------------------------------

def test_candidates_snap_to_lines_and_anchors_keep_apart():
    line = [(x * 0.25, 0.0) for x in range(400)]          # a 100 mm line along y = 0
    grid = PointGrid(line, 1.0)
    near = [(10.0, 0.3), (50.0, -0.2), (90.0, 5.0)]      # the last one is off the line
    cands = on_line_candidates(near, grid, 0.6)
    assert len(cands) == 2 and all(abs(p[1]) < 1e-9 for p in cands)
    picks = choose_anchors({'a': [(10.0, 0.0), (11.0, 0.0)], 'b': [(10.5, 0.0), (60.0, 0.0)]}, 4.0)
    assert math.dist(picks['a'], picks['b']) >= 4.0


# --- dimensions (part.make_part, ADR-006 / ADR-086) ----------------------------------------------------------------

def test_metric_sizes_never_print_a_bare_whole_number():
    from sheet2d.features import num
    assert num(120.0, 'mm', 2) == '120.0'
    assert num(37.8, 'mm', 2) == '37.8'
    assert num(306.25, 'mm', 1) in ('306.2', '306.3')


def _doc_with_views():
    from sheet2d.viewsheet import register_view_geometry
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    key_f = register_view_geometry('autolayout:front', {'name': 'front', 'extent': (0.0, 120.0, 0.0, 40.0), 'lines': []})
    key_r = register_view_geometry('autolayout:right', {'name': 'right', 'extent': (0.0, 60.0, 0.0, 40.0), 'lines': []})
    doc = execute(doc, 'set_title', {'field': 'scale', 'value': '1:1'})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_front', 'x': 60, 'y': 90, 'w': 120, 'h': 40,
                                      'geom': key_f})['document']
    return execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_right', 'x': 200, 'y': 90, 'w': 60, 'h': 40,
                                       'geom': key_r})['document']


def test_part_gets_full_overall_dims_assembly_gets_reference_only():
    from sheet2d.model import DrawingDocument
    doc = _doc_with_views()
    d = DrawingDocument.from_dict(doc)
    part = overall_dims(d, d.sheets[0], reference=False)
    asm = overall_dims(d, d.sheets[0], reference=True)
    assert [a['id'] for a in part] == ['ad-w', 'ad-h', 'ad-d']
    assert all('tol' not in a for a in part)
    assert all(a['tol'] == {'kind': 'ref'} for a in asm)
    assert part[0]['value'] == '120.0' and part[0]['offset'] < 0       # width below the front view
    assert part[1]['orient'] == 'v' and part[1]['offset'] > 0          # height left of it


def test_overall_dims_print_inches_on_an_inch_drawing():
    from sheet2d.model import DrawingDocument
    doc = execute(_doc_with_views(), 'set_drawing_units', {'units': 'in', 'source': 'fusion'})['document']
    d = DrawingDocument.from_dict(doc)
    assert [a['value'] for a in overall_dims(d, d.sheets[0], reference=False)] == ['4.724', '1.575', '2.362']


def test_automatic_hole_callouts_print_the_drawings_units(tmp_path, monkeypatch):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    from sheet2d.autodims import hole_callout_jobs
    from sheet2d.model import DrawingDocument
    from sheet2d.viewsheet import register_view_geometry
    from vieweng.holes import hole_groups
    groups = hole_groups(_plate_step(tmp_path))
    circles = [{'kind': 'circle', 'c': c, 'r': r, 'style': 'vis'}
               for c, r in (((15.0, 20.0), 6.0), ((35.0, 20.0), 6.0), ((60.0, 20.0), 2.0))]
    key = register_view_geometry('autolayout:top', {'name': 'top', 'extent': (0.0, 80.0, 0.0, 40.0), 'lines': circles})
    got = {}
    for units in ('mm', 'in'):
        doc = execute(_doc_with_views(), 'place_view', {'sheet': 's1', 'id': 'v_top', 'x': 60, 'y': 150, 'w': 80, 'h': 40,
                                                        'geom': key})['document']
        doc = execute(doc, 'set_drawing_units', {'units': units, 'source': 'fusion'})['document']
        d = DrawingDocument.from_dict(doc)
        jobs, skipped = hole_callout_jobs(d, d.sheets[0], groups)
        assert not skipped
        got[units] = [(a['count'], a['dia'], a['depth'], a.get('extra')) for a, _tip, _right in jobs]
    assert got['mm'] == [(2, '6.6', 'THRU', ['⌴ ⌀12.0 ↧ 3.0']), (1, '4.0', '5.0', None)]
    assert got['in'] == [(2, '.260', 'THRU', ['⌴ ⌀.472 ↧ .118']), (1, '.157', '.197', None)]


def test_dimension_moves_to_the_free_side_when_blocked():
    from sheet2d.autodims import _pick_side
    box = (20.0, 80.0, 140.0, 120.0)
    assert _pick_side(box, ('below', 'above'), [], None) == 'below'
    assert _pick_side(box, ('below', 'above'), [(0.0, 60.0, 400.0, 75.0)], None) == 'above'
    assert _pick_side((40.0, 80.0, 140.0, 120.0), ('left', 'right'), [], (11.0, 11.0, 421.0, 268.0)) == 'left'
    assert _pick_side((14.0, 80.0, 140.0, 120.0), ('left', 'right'), [], (11.0, 11.0, 421.0, 268.0)) == 'right'


def test_callout_text_goes_where_nothing_is():
    occupied = [(100.0, 100.0, 140.0, 140.0)]
    x, y = place_text(['4X ⌀6.6 THRU'], (120.0, 120.0), True, occupied, (11.0, 11.0, 421.0, 268.0))
    from sheet2d.autodims import _hits, _text_box
    assert not any(_hits(_text_box(['4X ⌀6.6 THRU'], x, y, False), r) for r in occupied) or \
        not any(_hits(_text_box(['4X ⌀6.6 THRU'], x, y, True), r) for r in occupied)


# --- centre marks (DRAWING-RULES 15) -------------------------------------------------------------------------------

def test_center_marks_on_holes_and_big_arcs_only():
    from sheet2d.viewsheet import center_marks
    lines = [
        {'kind': 'circle', 'c': (10.0, 10.0), 'r': 3.0, 'style': 'vis'},
        {'kind': 'circle', 'c': (10.0, 10.0), 'r': 6.0, 'style': 'vis'},      # concentric: one mark
        {'kind': 'arc', 'c': (50.0, 10.0), 'r': 4.0, 'a0': 0.0, 'a1': math.radians(90), 'style': 'vis'},
        {'kind': 'arc', 'c': (80.0, 10.0), 'r': 4.0, 'a0': 0.0, 'a1': math.radians(200), 'style': 'vis'},
        {'kind': 'circle', 'c': (30.0, 30.0), 'r': 2.0, 'style': 'hid'},
    ]
    marks = center_marks(lines, 1.0)
    centres = sorted((round(c[0]), round(c[1])) for c, _r, _arc in marks)
    assert centres == [(10, 10), (80, 10)]


# --- title block (Daniel 2026-12-12) and part / assembly ------------------------------------------------------------

def test_drawn_is_filled_at_generation_and_approval_stays_blank():
    import generate_sheet
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = generate_sheet.sign_drawn(doc, today='2026-12-12', initials='dg')
    props = doc['properties']
    assert props['drawn'] == 'DG' and props['drawn_date'] == '2026-12-12'
    assert not props.get('approved') and not props.get('approved_date') and not props.get('rev')
    same = generate_sheet.sign_drawn(doc, initials='claude')                # agent names never sign
    assert same['properties']['drawn'] == 'DG'


def test_part_drawing_detection():
    import generate_sheet
    assert generate_sheet.is_part_drawing([])
    assert generate_sheet.is_part_drawing([{'qty': 1}])
    assert not generate_sheet.is_part_drawing([{'qty': 1}, {'qty': 2}])
    # the flow's root record decides: an assembly with one child is still an assembly
    assert not generate_sheet.is_part_drawing([{'qty': 1}], [{'is_root': True, 'has_children': True}])
    assert generate_sheet.is_part_drawing([{'qty': 1}], [{'is_root': True, 'has_children': False}])


def test_material_says_see_bom_only_with_a_bom():
    from sheet2d.model import DrawingDocument, resolved_title
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_title', {'field': 'material', 'value': ''})['document']   # as a part drawing does
    d = DrawingDocument.from_dict(doc)
    assert resolved_title(d, d.sheets[0], 1, 1)['material'] == ''
    d.bom = [{'key': 'a', 'qty': 1}]
    assert resolved_title(d, d.sheets[0], 1, 1)['material'] == 'SEE BOM'


def test_generic_step_names_fall_back_to_the_parent():
    from vieweng.xq import _generic
    assert _generic('COMPOUND') and _generic('COMPOUND:1') and _generic('SOLID (2):3')
    assert _generic('=>[0:1:1:2]')
    assert not _generic('HCLAMP_SAE24_304SS') and not _generic('Body1')


# --- holes (feat.analyze, part.hole_callouts, DRAWING-RULES 21a) ----------------------------------------------------

def _plate_step(tmp_path):
    pytest.importorskip('OCP')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    shape = BRepPrimAPI_MakeBox(80.0, 40.0, 10.0).Shape()
    down = gp_Dir(0.0, 0.0, -1.0)
    for x in (15.0, 35.0):   # two through holes 6.6 with a 12 x 3 counterbore from the top
        shape = BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 20.0, 11.0), down), 3.3, 12.0).Shape()).Shape()
        shape = BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 20.0, 11.0), down), 6.0, 4.0).Shape()).Shape()
    # one blind hole 5 deep, 4 across
    shape = BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(60.0, 20.0, 11.0), down), 2.0, 6.0).Shape()).Shape()
    step = tmp_path / 'plate.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def test_hole_groups_read_thru_cbore_and_blind_depth(tmp_path, monkeypatch):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    from vieweng.holes import hole_groups
    groups = hole_groups(_plate_step(tmp_path))
    by_dia = {g['dia']: g for g in groups}
    thru = by_dia[6.6]
    assert thru['axis'] == 'Z' and thru['depth'] == 'THRU' and len(thru['holes']) == 2
    assert any(e.startswith('⌴ ⌀12') and '3' in e for e in thru['extra'])   # ISO symbol, drawn as lines
    blind = by_dia[4.0]
    assert blind['depth'] == 5.0 and not blind['extra']
