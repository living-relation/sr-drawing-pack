"""ADR-140 (Daniel f1a 2026-12-14: SOLIDWORKS parity): the editor's section view tool. Stepped (offset) cuts are cut
on each leg's own plane with no line where the planes step; each section's cut line has its own arrow size, letter
height and line style; the editor places a section from a drawn cut and edits its cut, flip, letter and look."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d.canvas import Sheet  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.section import arrow_dir, draw_section_mark, mark_of, normalize_mark  # noqa: E402

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')


def plate():
    """80 x 40 x 20 plate: a 8 mm hole at (-20, -8) and a 6 mm hole counterbored 12 x 6 at (20, 8)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    s = BRepPrimAPI_MakeBox(gp_Pnt(-40, -20, 0), 80, 40, 20).Shape()
    for x, y, r in ((-20, -8, 4.0), (20, 8, 3.0)):
        s = BRepAlgoAPI_Cut(s, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1)), r, 22).Shape()).Shape()
    cb = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20, 8, 14), gp_Dir(0, 0, 1)), 6, 7).Shape()
    return BRepAlgoAPI_Cut(s, cb).Shape()


def _plate_step(tmp_path):
    import thread_parts as tp
    step = str(tmp_path / 'plate.step')
    tp.write_step(step, [(plate(), 'plate')])
    return step


def _xs(view):
    return sorted({round(p[0], 1) for h in view['hatch'] for loop in h['loops'] for p in loop})


@needs_screen
def test_a_stepped_cut_cuts_each_leg_on_its_own_plane_and_draws_no_step_line(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from vieweng import xq
    step = _plate_step(tmp_path)
    profile = [(-50, -8, 0), (0, -8, 0), (0, 8, 0), (50, 8, 0)]
    view, _t = xq.render_section(step, profile[0], (0, -1, 0), (0, 0, 1), small_pct=0, workers=1,
                                 profile=profile, sweep=(0, 0, 1))
    xs = _xs(view)
    # Both holes are cut through their middles: the 8 mm hole on the first leg, the counterbore on the second.
    for x in (-24.0, -16.0, 14.0, 17.0, 23.0, 26.0):
        assert x in xs
    # No line where the planes step (x = 0), though both hatched faces meet there.
    on_step = [line for line in view['lines'] if line.get('kind') == 'poly'
               and all(abs(float(p[0])) < 1e-3 for p in line['pts'])]
    assert not on_step
    straight, _t = xq.render_section(step, (0, -8, 0), (0, -1, 0), (0, 0, 1), small_pct=0, workers=1)
    assert 14.0 not in _xs(straight)   # a straight cut at y = -8 misses the counterbored hole


def test_the_arrows_are_square_to_the_first_leg_of_a_stepped_cut():
    el = {'cut': [[0, 0], [10, 0], [10, 5], [20, 5]]}
    assert arrow_dir(el) == (0.0, -1.0)
    assert arrow_dir(dict(el, flip=True)) == (-0.0, 1.0)


def test_mark_settings_are_checked_and_defaults_are_not_kept():
    assert normalize_mark({'arrow': 3.0, 'letter': 5, 'line': 'thick'}) == {'letter': 5.0, 'line': 'thick'}
    with pytest.raises(ValueError):
        normalize_mark({'line': 'wavy'})
    with pytest.raises(ValueError):
        normalize_mark({'arrow': 40})
    with pytest.raises(ValueError):
        normalize_mark({'colour': 'red'})


def _mark_items(el):
    sh = Sheet()
    draw_section_mark(sh, el, 'B')
    return sh.items


def test_the_cut_line_draws_thick_marks_at_its_ends_and_steps_and_follows_its_style():
    el = {'cut': [[0, 0], [30, 0], [30, 10], [60, 10]]}
    items = _mark_items(el)
    styles = [it[2] for it in items if it[0] == 'pl']
    assert styles.count('ctr') == 1                # the thin chain
    assert styles.count('cut') == 2 + 2            # two thick ends, a thick mark at each of the two steps
    texts = [it for it in items if it[0] == 'tx']
    assert [t[3] for t in texts] == ['B', 'B'] and texts[0][4] == pytest.approx(3.4)
    big = _mark_items(dict(el, mark={'arrow': 6.0, 'letter': 6.0, 'line': 'ends'}))
    assert 'ctr' not in [it[2] for it in big if it[0] == 'pl']   # thick ends only, no line between
    tri = [it[1] for it in big if it[0] == 'tri'][0]
    import math
    assert math.dist(tri[0], ((tri[1][0] + tri[2][0]) / 2, (tri[1][1] + tri[2][1]) / 2)) == pytest.approx(6.0)
    assert [t[4] for t in big if t[0] == 'tx'] == [6.0, 6.0]
    thick = _mark_items(dict(el, mark={'line': 'thick'}))
    assert [it[2] for it in thick if it[0] == 'pl'].count('cut') == 1   # one thick chain all along


def test_place_view_keeps_a_section_mark_and_merges_changes():
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v1', 'x': 10, 'y': 10, 'w': 50, 'h': 40})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v2', 'kind': 'section', 'parent': 'v1', 'x': 100,
                                      'y': 10, 'w': 50, 'h': 40, 'cut': [[0, 20], [70, 20]],
                                      'mark': {'arrow': 5}})['document']
    doc = execute(doc, 'place_view', {'id': 'v2', 'mark': {'line': 'ends'}})['document']
    el = next(e for e in doc['sheets'][0]['elements'] if e['id'] == 'v2')
    assert el['mark'] == {'arrow': 5.0, 'line': 'ends'}
    assert mark_of(el)['letter'] == 3.4
    doc = execute(doc, 'place_view', {'id': 'v2', 'mark': None})['document']
    el = next(e for e in doc['sheets'][0]['elements'] if e['id'] == 'v2')
    assert mark_of(el) == {'arrow': 3.0, 'letter': 3.4, 'line': 'chain'}


@needs_screen
def test_the_editor_places_a_stepped_section_and_edits_its_flip_letter_and_look(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from drawing_editor.session import Session
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, view_geometry
    clear_view_geometry()
    step = _plate_step(tmp_path)
    doc, _r = build_step_sheet(step, 'PLATE', key='tool', mode='exact', small_pct=0)
    ses = Session(doc, step=step)
    top = next(f for f in ses.scene()['frames'] if f['name'] == 'top')
    cx, cy = top['x'] + top['w'] / 2, top['y'] + top['h'] / 2
    s = top['w'] / 80.0   # sheet mm per model mm
    cut = [[top['x'] - 4, cy - 8 * s], [cx, cy - 8 * s], [cx, cy + 8 * s], [top['x'] + top['w'] + 4, cy + 8 * s]]
    # Arrows up on the top view: it looks toward the back, like the front view.
    made = ses.command('add_section_view', {'parent': top['id'], 'cut': cut, 'x': 300, 'y': 60, 'flip': True})
    assert made['letter'] == 'A' and ses.selected_view == made['id']
    frame = next(f for f in ses.scene()['frames'] if f['id'] == made['id'])
    assert frame['section']['cut'] == cut and frame['section']['letter'] == 'A'
    assert frame['x'] + frame['w'] / 2 == pytest.approx(300) and frame['w'] == pytest.approx(80 * s, rel=0.05)
    el = next(e for e in ses.doc['sheets'][0]['elements'] if e['id'] == made['id'])
    assert 14.0 in _xs(view_geometry(el['geom']))
    before = view_geometry(el['geom'])['cut_sig']
    ses.command('set_section', {'id': made['id'], 'flip': False})
    el = next(e for e in ses.doc['sheets'][0]['elements'] if e['id'] == made['id'])
    assert not el['flip'] and view_geometry(el['geom'])['cut_sig'] != before   # cut again, looking the other way
    assert -14.0 in _xs(view_geometry(el['geom']))                              # seen from the front: mirrored
    ses.command('set_section', {'id': made['id'], 'letter': 'c', 'mark': {'arrow': 5, 'line': 'thick'}})
    frame = next(f for f in ses.scene()['frames'] if f['id'] == made['id'])
    assert frame['section']['letter'] == 'C' and frame['label'] == 'Section C-C'
    assert frame['section']['mark'] == {'arrow': 5.0, 'letter': 3.4, 'line': 'thick'}
    ses.command('add_section_view', {'parent': top['id'], 'cut': cut[:2], 'x': 300, 'y': 200})
    with pytest.raises(ValueError):
        ses.command('set_section', {'id': made['id'], 'letter': 'A'})   # the second section took A
    ses.command('undo')
    assert not [f for f in ses.scene()['frames'] if f['section'] and f['section']['letter'] == 'A']


def test_a_section_needs_the_model():
    from drawing_editor.session import Session
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v1', 'x': 10, 'y': 10, 'w': 50, 'h': 40})['document']
    ses = Session(doc)
    with pytest.raises(ValueError, match='model'):
        ses.command('add_section_view', {'parent': 'v1', 'cut': [[0, 20], [70, 20]], 'x': 100, 'y': 50})


def test_the_page_has_the_section_tool():
    here = os.path.dirname(os.path.abspath(__file__))
    static = os.path.join(here, '..', 'SRDrawing', 'drawing_editor', 'static')
    page = open(os.path.join(static, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(static, 'editor.js'), encoding='utf-8').read()
    for mode in ('h', 'v', 'a', 's'):
        assert 'data-sec="%s"' % mode in page
    for needed in ("run('add_section_view'", "run('set_section'", 'secDraw', 'secFinish'):
        assert needed in js
