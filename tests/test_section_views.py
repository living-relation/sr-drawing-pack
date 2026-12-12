"""ADR-117 (Daniel, 2026-12-09 review: a hidden feature gets a section, not a detail): section views are cut from
the model, hatched, linked to their parent's cut line, and blank with "Out of date" when the cut changes."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d.commands import execute  # noqa: E402
from sheet2d.render import OUT_OF_DATE, render_sheets  # noqa: E402
from sheet2d.section import arrow_dir, hatch_lines  # noqa: E402

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def test_hatch_fills_a_square_and_leaves_its_hole_clear():
    square = [(0, 0), (10, 0), (10, 10), (0, 10)]
    hole = [(4, 4), (6, 4), (6, 6), (4, 6)]
    lines = hatch_lines([{'part': 0, 'loops': [square, hole]}], 1.0)
    assert len(lines) > 5 and all(line['style'] == 'thin' for line in lines)
    for line in lines:
        (x0, y0), (x1, y1) = line['pts']
        assert abs(abs(x1 - x0) - abs(y1 - y0)) < 1e-6  # 45 degrees
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        assert not (4.05 < mx < 5.95 and 4.05 < my < 5.95)  # never across the hole's middle


def test_the_next_part_is_hatched_the_other_way():
    square = [(0, 0), (10, 0), (10, 10), (0, 10)]
    a, b = (hatch_lines([{'part': 0, 'loops': [square]}, {'part': 1, 'loops': [square]}], 1.0),) * 2
    first = [line for line in a[:len(a) // 2]]
    (x0, y0), (x1, y1) = first[0]['pts']
    (u0, v0), (u1, v1) = a[-1]['pts']
    assert (x1 - x0) * (y1 - y0) * (u1 - u0) * (v1 - v0) < 0
    del b


def test_arrows_point_square_to_the_cut_and_flip_turns_them():
    el = {'cut': [[0, 0], [10, 0]]}
    assert arrow_dir(el) == (0.0, -1.0)
    assert arrow_dir(dict(el, flip=True)) == (-0.0, 1.0)


@needs_screen
def test_a_tapped_hole_section_is_hatched_to_the_minor_diameter_with_the_symbol(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from vieweng import xq
    step = str(tmp_path / 'block.step')
    tp.write_step(step, [(tp.tapped_block(), 'tapped block')])
    off, _t = xq.render_section(step, (0, 0, 10), (0, -1, 0), (0, 0, 1), small_pct=0, workers=1)
    parts = [line.get('thread_part') for line in off['lines'] if 'thread' in line]
    assert parts.count('minor') == 2 and parts.count('major') == 2 and parts.count('end') >= 1
    xs = [abs(p[0]) for h in off['hatch'] for loop in h['loops'] for p in loop if 9.5 < p[1] < 18.5]
    assert xs and min(xs) == pytest.approx(2.459, abs=0.02)  # hatch stops at the minor diameter
    on, _t = xq.render_section(step, (0, 0, 10), (0, -1, 0), (0, 0, 1), small_pct=0, workers=1, real_threads=True)
    assert not [line for line in on['lines'] if 'thread' in line]
    # The cut teeth are drawn: far more line on paper (measured by length, since repeated tooth flanks are drawn
    # once since ADR-119).
    assert _drawn_length(on['lines']) > _drawn_length(off['lines']) + 100.0


def _drawn_length(lines):
    import math
    total = 0.0
    for line in lines:
        if line.get('kind') == 'poly':
            pts = line.get('pts') or []
            total += sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
        elif line.get('kind') == 'circle':
            total += 2 * math.pi * line['r']
        elif line.get('kind') == 'arc':
            total += abs(line['a1'] - line['a0']) * line['r']
    return total


@needs_screen
def test_a_section_is_cut_again_when_its_cut_moves_and_is_blank_until_then(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, refresh_sections, view_geometry
    clear_view_geometry()
    step = str(tmp_path / 'block.step')
    tp.write_step(step, [(tp.tapped_block(), 'tapped block')])
    doc, _report = build_step_sheet(step, 'SECTION TEST', key='sec', mode='exact', small_pct=0)
    top = next(el for el in doc['sheets'][0]['elements'] if el.get('type') == 'view' and 'top' in str(el.get('geom')))
    cx, cy = float(top['x']) + float(top['w']) / 2, float(top['y']) + float(top['h']) / 2
    doc, _ = _go(doc, 'place_view', id='v_sec', sheet='s1', kind='section', parent=top['id'], letter='A',
                 x=300, y=120, w=60, h=50, cut=[[cx - 20, cy], [cx + 20, cy]], flip=True)
    assert refresh_sections(doc, step) == ['v_sec']
    sec = next(el for el in doc['sheets'][0]['elements'] if el.get('id') == 'v_sec')
    geom = view_geometry(sec['geom'])
    assert geom['hatch'] and geom['cut_sig']
    texts = [item[3] for item in render_sheets(_doc(doc))[0].items if item[0] == 'tx']
    assert 'SECTION A-A' in texts and OUT_OF_DATE not in texts and texts.count('A') == 4  # 2 zone letters + 2 at the arrows
    doc, _ = _go(doc, 'place_view', id='v_sec', cut=[[cx - 20, cy + 3], [cx + 20, cy + 3]])
    texts = [item[3] for item in render_sheets(_doc(doc))[0].items if item[0] == 'tx']
    assert OUT_OF_DATE in texts  # never the old cut's lines
    assert refresh_sections(doc, step) == ['v_sec']
    texts = [item[3] for item in render_sheets(_doc(doc))[0].items if item[0] == 'tx']
    assert OUT_OF_DATE not in texts


def _doc(doc):
    from sheet2d.model import DrawingDocument
    return DrawingDocument.from_dict(doc)
