"""Every ordinate's line runs to the feature it places (ADR-324, handbuilt-cad DRAWING-RULES 62a, 81a, 84, 98)."""
import math

import pytest

from sheet2d import ordlines as L
from sheet2d.canvas import DIM_GAP, Sheet


def _line(*pts):
    return {'kind': 'poly', 'pts': list(pts)}


def test_a_line_never_lies_on_an_edge():
    edges = L.Edges([_line((5, 10), (5, 30)), _line((0, 40), (10, 40))], 50)
    assert edges.beside(0, 5, .3, 1.0) == [(10, 30)]                            # the level edge only crosses it
    assert L.pieces(edges, 0, 5, 50, 0, 1.0, True) == [(50, 31), (9, 0)] and L.pieces(edges, 0, 5, 0, 50, 1.0, True) == [(0, 9), (31, 50)]
    assert L.pieces(edges, 0, 5, 30, 0, 1.0, False) == [(9, 0)] and L.pieces(edges, 0, 7, 30, 0, 1.0, True) == [(30, 0)]
    assert L.pieces(edges, 0, 5, 50, 0, 2.0, True) == [(50, 30.5), (9.5, 0)]    # the gaps are paper millimetres


def test_a_line_stays_off_the_side_of_a_round():
    edges = L.Edges([{'kind': 'circle', 'c': (0, 0), 'r': 50}], 100)
    (a, b), = L.pieces(edges, 0, -50, 0, -60, 1.0, False)
    assert b == -60 and -8 < a < -5                                             # where the round has left it by 0.3 mm, and the gap


def test_a_line_starts_on_a_centre_and_off_an_edge():
    sh = Sheet()
    for x, centre in ((10, True), (30, False)):
        L.draw(sh, lambda a, b: (a, b), L.Edges((), 1), 0, x, 50, 5, 1.0, centre, [(x, 0)])
    assert [it[1][0] for it in sh.items] == [(10, 50), (30, 50 - DIM_GAP)] and sh.ordinates == [0, 1]


def _with_words(rot=0):
    sh = Sheet()
    sh.line((0, 25), (20, 25), 'vis')
    sh.drawn = [(0, 'part'), (1, 'ordinate')]
    L.draw(sh, lambda a, b: (a, b), L.Edges((), 1), 0, 10, 50, 5, 1.0, True, [(10, 0)])
    sh.txt(10, -1, '10.0', h=2.3, rot=90, ha='right')
    sh.drawn += [(3, 'note')]
    sh.txt(10, 25, 'SLOT', h=2.5, rot=rot)
    return sh


@pytest.mark.parametrize('rot', (0, 90, 30))
def test_a_line_stops_either_side_of_words(rot):
    sh = _with_words(rot)
    L.stop_at_words(sh)
    mine = [it[1] for it in sh.items if it[0] == 'pl' and it[2] == 'dim']
    assert len(mine) == 2 and mine[0][0] == (10, 50) and mine[1][-1] == (10, 0) and mine[0][-1][1] > 26 and mine[1][0][1] < 24
    assert sh.items[0][2] == 'vis' and [sh.items[i][0] for i, _el in sh.drawn] == ['pl', 'pl', 'tx'] and sh.items[sh.drawn[2][0]][3] == 'SLOT'


pytest.importorskip('OCP')
pytest.importorskip('vtk')
import bent_parts as B  # noqa: E402
import generate_sheet  # noqa: E402
from sheet2d import flatsheet as FS  # noqa: E402
from sheet2d import partdims  # noqa: E402
from sheet2d import sheetmetal as SM  # noqa: E402
from sheet2d.anchors import to_model, view_place  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.render import render_sheets  # noqa: E402
from sheet2d.viewsheet import build_step_sheet  # noqa: E402
from test_flat_cutouts import slot_at  # noqa: E402
from test_unfold import _drawing, _flat_sheet, _step  # noqa: E402


def D(doc):
    return DrawingDocument.from_dict(doc)


def flat(tmp_path, *tools, size=(200, 100)):
    """The state of a drawing of a plate with these holes and cut-outs and a small flange at its right end."""
    doc = _drawing(tmp_path, B.cut(B.strip([size[0], 90, 20], size[1]), *tools))
    return doc, SM.state(D(doc).properties)


def test_every_line_on_the_flat_pattern_starts_on_its_feature(tmp_path):
    _doc, st = flat(tmp_path, B.drill(10, 10, 2.5), B.drill(10, 90, 2.5), *slot_at(40, 70, 7, 24), B.box(72, 40, -5, 36, 40, 20))
    across, up = ({round(r['v'], 1): r for r in rows if not r['name']} for rows in FS.ordinate_rows(st, 1.0))
    assert {10.0, 40.0, 72.0, 108.0} < set(across) and {10.0, 40.0, 70.0, 80.0, 90.0} < set(up)
    for v, r in list(across.items())[1:-1]:
        assert r['centre'] == (v in (10.0, 40.0)) and r['q'] == pytest.approx({10.0: 90, 40.0: 70}.get(v, 80 if not r['far'] else 40))
    assert [up[v]['centre'] for v in (10.0, 40.0, 70.0, 80.0, 90.0)] == [True, False, True, False, True]


def test_a_place_goes_above_or_right_only_when_its_line_is_clearer_there(tmp_path):
    _doc, st = flat(tmp_path, B.drill(185, 60, 2.5), B.box(70, 30, -5, 40, 60, 20), B.drill(20, 30, 2.5), B.drill(90, 96, 1.5))
    across, up = ({round(r['v'], 1): r for r in rows if not r['name']} for rows in FS.ordinate_rows(st, 1.0))
    assert up[60.0]['far'] and across[90.0]['far'] and not across[20.0]['far']
    assert not up[0.0]['far'] and not up[100.0]['far'] and not across[0.0]['far'] and not list(across.values())[-1]['far']      # by the 0,0 corner


def test_a_rectangle_gets_an_ordinate_to_each_side_and_one_radius(tmp_path):
    corners = [B.drill(x, y, 3, -5, 20) for x in (43, 57) for y in (33, 47)]
    doc, st = flat(tmp_path, B.box(43, 30, -5, 14, 20, 20), B.box(40, 33, -5, 20, 14, 20), *corners)
    text = _flat_sheet(doc)
    assert '4X R3.0' in text and 'CUTOUT' not in text.split('NOTES:')[0] and all(t in text for t in ('40.0', '60.0', '30.0', '50.0')) and 'CENTERS' not in text
    assert FS._marks_of(st) == []


def test_a_tolerance_stays_with_its_size_when_the_number_changes_sides(tmp_path):
    doc, st = flat(tmp_path, B.drill(185, 60, 2.5))
    item = next(e for e in doc['sheets'][-1]['elements'] if e.get('part') == 'marks')
    item['own'] = [{'k': 'left', 'p': [60.0], 'tol': {'kind': 'pm', 'value': .2}}]
    assert next(r for r in FS.ordinate_rows(st, 1.0)[1] if abs(r['v'] - 60) < .1)['far']
    assert '60.0 ±0.2' in _flat_sheet(doc)


def test_a_notch_is_sized_once(tmp_path):
    """Rule 84: the ordinates place its sides and its bottom; no width or depth is given again."""
    doc, st = flat(tmp_path, B.box(100, 80, -5, 20, 40, 20))
    texts = [it[3] for it in render_sheets(D(doc))[-1].items if it[0] == 'tx']
    assert [texts.count(t) for t in ('100.0', '120.0', '80.0')] == [2, 1, 1] and not any(t in ('20.0', 'R') for t in texts)     # 100.0 is the blank's height too
    row = next(r for r in FS.ordinate_rows(st, 1.0)[0] if abs(r['v'] - 100) < .1)
    assert row['far'] and row['q'] == pytest.approx(80)                         # to the notch, not to the edge under it


def test_a_later_sheets_scale_box_is_its_own(tmp_path):
    doc, _st = flat(tmp_path)
    from sheet2d.model import resolved_title
    d = D(doc)
    d.sheets[0]['scale'] = '2:1'
    assert [resolved_title(d, s, i, 2)['scale'] for i, s in enumerate(d.sheets, 1)] == ['2:1', d.sheets[1]['scale']] and d.sheets[1]['scale'] != '2:1'
    assert _flat_sheet(doc).count('SCALE') == 1                                 # none under the title


def plate(tmp_path):
    part = B.cut(B.box(0, 0, 0, 120, 70, 20), *(B.drill(x, y, 4, -5, 40) for x in (15, 105) for y in (15, 55)))
    doc, _r = build_step_sheet(_step(tmp_path, part), 'PLATE', key='lines-' + tmp_path.name, mode='exact', small_pct=0, units='mm')
    return generate_sheet.place_part_dimensions(doc, str(tmp_path / 'part.step'))


def _lines_of(doc, ident='pd_top'):
    """{(axis, value): the points of its line in the view's own units, from its feature out}."""
    d = D(doc)
    sheet = next(s for s in d.sheets if s['id'] == 'dims')
    el, view, _p, what = next(p for p in partdims._sheet_parts(d, sheet) if p[0]['id'] == ident)
    place, out = view_place(d, sheet, view), {}
    for axis in 'uv':
        items = partdims.ordinates(partdims._all_parts(d, sheet))[(ident, axis)]
        sh = Sheet()
        partdims._draw_row(sh, d, axis, place, items, what, 'mm', el)
        out.update({(axis, round(i['value'], 1)): [to_model(place, *p) for p in sh.items[n][1]] for i, n in zip(items, sh.ordinates)})
    return out, place


def test_a_plates_line_runs_through_both_holes(tmp_path):
    doc = plate(tmp_path)
    lines, place = _lines_of(doc)
    assert lines[('u', 15.0)][0] == pytest.approx((15, 55)) and lines[('v', 55.0)][0] == pytest.approx((105, 55))
    assert lines[('u', 0.0)][0] == pytest.approx((0, -DIM_GAP / place['s'])) and lines[('v', 70.0)][0] == pytest.approx((-DIM_GAP / place['s'], 70))
    doc['properties'].pop('lines_to_features')                                  # last issued before ADR-324
    lines, place = _lines_of(doc)
    assert lines[('u', 15.0)][0] == pytest.approx((15, -DIM_GAP / place['s']))
    assert DrawingDocument.from_dict(execute(doc, 'part_dimensions', {'step': str(tmp_path / 'part.step')})['document']).properties['lines_to_features']


def test_callouts_keep_off_the_lines(tmp_path):
    doc = plate(tmp_path)
    d = D(doc)
    for canvas in render_sheets(d):
        lines = [it[1] for it in canvas.items if it[0] == 'pl' and it[2] == 'dim']
        for it in (i for i in canvas.items if i[0] == 'tx' and 'THRU' in i[3]):
            corners = L._words(it)
            assert not any(L._inside(p, q, corners) for pts in lines for p, q in zip(pts, pts[1:]) if abs(p[1] - q[1]) > .01 and math.dist(p, q) > 30)
