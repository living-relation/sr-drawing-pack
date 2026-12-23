"""The sheet the views go on: one-scale layout, per-view and sheet scales, view options, small lines, and the
hardware names. The views are exact lines from a STEP (XQ engine); the Fusion mesh reader is gone (ADR-072)."""
import math

import pytest

from sheet2d.scene import build_scene
from sheet2d.viewsheet import STD_SCALES, build_step_sheet, clear_view_geometry, layout


@pytest.fixture(scope='module')
def box_step(tmp_path_factory):
    """A 120 x 60 x 40 box as a STEP file."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    step = tmp_path_factory.mktemp('box') / 'box.step'
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(120.0, 60.0, 40.0).Shape(), STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def test_layout_one_scale_and_third_angle_alignment():
    ext = {'front': (0, 400, 0, 200), 'top': (0, 400, 0, 150), 'right': (0, 150, 0, 200),
           'trimetric': (0, 300, 0, 250)}
    plan = layout(ext, (253.8, 240.0, 421.8, 263.8))
    f, t, r = plan['frames']['front'], plan['frames']['top'], plan['frames']['right']
    assert plan['label'] in [label for _s, label in STD_SCALES]
    assert t[0] == f[0] and t[2] == f[2]  # top above front, same width
    assert t[1] > f[1] + f[3]
    assert r[1] == f[1] and r[3] == f[3]  # right beside front, same height
    assert r[0] > f[0] + f[2]
    # the next bigger standard scale would not fit
    bigger = [s for s, _l in STD_SCALES if s > plan['scale']]
    if bigger:
        s = min(bigger)
        assert 400 * s + 16 + 150 * s > 399.8 - 16 or 200 * s + 16 + 150 * s > 263.4 - 67
    tri = plan['trimetric']
    assert tri['frame'][0] >= r[0] - 1e-9
    assert tri['frame'][1] > f[1]  # never beside the front view


def test_layout_refuses_when_nothing_fits():
    big = (0, 1e6, 0, 1e6)
    with pytest.raises(ValueError):
        layout({'front': big, 'top': big, 'right': big, 'trimetric': big}, (253.8, 240.0, 421.8, 263.8))


def test_sheet_with_real_views_draws_lines_in_the_editor(tmp_path, box_step):
    doc, report = build_step_sheet(box_step, 'Box Test', key='t-box', mode='quick')
    views = [el for s in doc['sheets'] for el in s['elements'] if el.get('type') == 'view']
    assert sorted(v['label'] for v in views) == ['FRONT', 'RIGHT', 'TOP', 'TRIMETRIC']
    assert all(v.get('geom') for v in views)
    assert report['scale'] and len(report['views']) == 4
    with_lines = build_scene(doc)['svg'].count(' L ')
    clear_view_geometry('t-box')
    frames_only = build_scene(doc)['svg'].count(' L ')
    assert with_lines > frames_only  # the box outlines are drawn, not empty frames
    from sheet2d.model import DrawingDocument
    from sheet2d.render import export_pdf
    out = tmp_path / 'box.pdf'
    export_pdf(DrawingDocument.from_dict(doc), str(out))
    assert out.stat().st_size > 1000


# --- per-view scales -------------------------------------------------------

from sheet2d.commands import execute  # noqa: E402
from sheet2d.meshparts import component_name, is_hardware  # noqa: E402
from sheet2d.viewsheet import arrange, scale_label, thin_small_features  # noqa: E402


def _views(doc):
    return {el['id']: el for s in doc['sheets'] for el in s['elements'] if el.get('type') == 'view'}


def test_scale_label_names_standard_and_custom_ratios():
    assert scale_label(1.0 / 30.0) == '1:30'
    assert scale_label(2.0) == '2:1'
    assert scale_label(1.0 / 16.0) == '1:16'


def test_arrange_lists_what_does_not_fit():
    ext = {'front': (0, 400, 0, 200), 'top': (0, 400, 0, 150), 'right': (0, 150, 0, 200)}
    plan = arrange(ext, {'front': 2.0, 'top': 2.0, 'right': 2.0}, 2.0, (253.8, 240.0, 421.8, 263.8))
    assert plan['problems']
    ok = arrange(ext, {'front': 0.25, 'top': 0.25, 'right': 0.25}, 0.25, (253.8, 240.0, 421.8, 263.8))
    assert ok['problems'] == []


def test_set_view_scale_lays_out_again_and_prints_caption(box_step):
    doc, report = build_step_sheet(box_step, 'Box', key='t-scale', mode='quick')
    doc = execute(doc, 'place_view', {'id': 'v_right', 'link': None})['document']      # a view of its own (ADR-209)
    before = _views(doc)['v_right']
    out = execute(doc, 'set_view_scale', {'id': 'v_right', 'scale': '1:2' if report['scale'] != '1:2' else '1:4'})
    doc = out['document']
    after = _views(doc)['v_right']
    assert after['scale'] in ('1:2', '1:4')
    assert out['result']['caption'] == ['SCALE %s' % after['scale']]
    assert abs(after['w'] - before['w']) > 1.0  # the frame follows the new scale
    # back to the sheet scale: no own scale, no caption
    out = execute(doc, 'set_view_scale', {'id': 'v_right', 'scale': 'sheet'})
    assert _views(out['document'])['v_right'].get('scale') is None
    assert out['result']['caption'] == []
    with pytest.raises(ValueError):
        execute(doc, 'set_view_scale', {'id': 'v_right', 'scale': 'big'})


def test_set_sheet_scale_moves_views_that_follow_it(box_step):
    doc, report = build_step_sheet(box_step, 'Box', key='t-sheet', mode='quick')
    out = execute(doc, 'set_sheet_scale', {'scale': '1:5'})
    doc = out['document']
    assert doc['properties']['scale'] == '1:5'
    views = _views(doc)
    assert views['v_top'].get('scale') is None  # same as the sheet now
    assert views['v_front']['w'] == pytest.approx(120 * 0.2, rel=0.05)


def test_view_options_round_trip_and_custom_scale(box_step):
    doc, _report = build_step_sheet(box_step, 'Box', key='t-opt', mode='quick',
                                    sheet_scale='1:4', view_scales={'trimetric': '1:16'})
    assert doc['properties']['scale'] == '1:4'
    assert _views(doc)['v_trimetric']['scale'] == '1:16'
    out = execute(doc, 'set_view_options', {'min_line_mm': 0.5, 'small_feature_mm': 0})
    assert out['result'] == {'min_line_mm': 0.5, 'small_feature_mm': 0.0, 'small_part_pct': 2.0, 'update_needed': []}
    from sheet2d.model import DrawingDocument
    again = DrawingDocument.from_dict(out['document']).to_dict()
    assert again['properties']['min_line_mm'] == 0.5
    scene = build_scene(out['document'])
    assert scene['views']['sheet_scale'] == '1:4'
    assert '1:30' in scene['views']['options']
    row = next(v for v in scene['views']['views'] if v['id'] == 'v_trimetric')
    assert row['scale'] == '1:16' and row['generated']


# --- small lines and hardware outlines -------------------------------------

def _ring(cx, cy, r, n=24):
    pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    return {'kind': 'poly', 'pts': pts, 'style': 'vis'}


def test_small_feature_keeps_only_its_outline():
    head = [_ring(0, 0, 2.85), _ring(0, 0, 2.6), _ring(0, 0, 1.0),
            {'kind': 'poly', 'pts': [(-1.0, 0.0), (0.5, 0.8)], 'style': 'vis'}]
    plate = {'kind': 'poly', 'pts': [(-50, -50), (50, -50)], 'style': 'vis'}
    kept, dropped = thin_small_features(head + [plate], 1.0 / 3.0)
    assert dropped == 3
    assert head[0] in kept and plate in kept
    # at 2:1 the head is 11 mm on paper: nothing is thinned
    kept, dropped = thin_small_features(head + [plate], 2.0)
    assert dropped == 0
    # min line: a 0.6 mm stub is gone at 1:3 (0.2 mm on paper)
    stub = {'kind': 'poly', 'pts': [(80, 0), (80.6, 0)], 'style': 'vis'}
    kept, dropped = thin_small_features([stub, plate], 1.0 / 3.0, small_mm=0)
    assert stub not in kept and dropped == 1


def test_a_small_tapped_hole_prints_its_bore_and_center_mark():
    """At 1:4 an M6 hole is under 3 mm on paper: its thin thread arc lies outside the bore and took the bore's place."""
    from sheet2d.viewsheet import center_marks
    plate = {'kind': 'poly', 'pts': [(-50, -50), (50, -50)], 'style': 'vis'}
    bore = {'kind': 'circle', 'c': [0.0, 0.0], 'r': 2.517, 'style': 'vis', 'thread': 0, 'thread_part': 'rim'}
    arc = {'kind': 'poly', 'pts': _ring(0, 0, 3.07)['pts'][:19], 'style': 'thr', 'thread': 0, 'thread_part': 'arc'}
    socket = _ring(0, 0, 1.0)
    for scale in (1.0, 0.5, 0.4, 1.0 / 3.0, 0.25):
        kept, _dropped = thin_small_features([bore, arc, plate], scale)
        assert bore in kept and arc in kept, scale
        assert [m[0] for m in center_marks(kept, scale)] == [(0.0, 0.0)], scale
    # a screw's end keeps its outline only: the thread's thin arc lies inside it
    crest = dict(bore, r=3.07, thread_part=None)
    root = dict(arc, pts=_ring(0, 0, 2.517)['pts'][:19])
    kept, dropped = thin_small_features([crest, root, socket, plate], 0.25)
    assert kept == [crest, plate] and dropped == 2


def test_the_drawn_sheet_has_the_small_tapped_hole_whole():
    """The same hole on the drawn sheet at 1:4, not only in the view's lines (the trial drawing from work Fusion)."""
    from sheet2d.viewsheet import draw_view_lines
    circles, polys = [], []

    class Recorder:
        def __getattr__(self, _name):
            return lambda *a, **k: None

        def circle(self, c, r, style, n=None):
            circles.append((round(c[0], 3), round(c[1], 3), round(r, 3), style))

        def pl(self, pts, style=None):
            polys.append(style)

    lines = [{'kind': 'poly', 'pts': [(0, 0), (100, 0), (100, 50), (0, 50), (0, 0)], 'style': 'vis'},
             {'kind': 'circle', 'c': [75.0, 12.0], 'r': 2.517, 'style': 'vis', 'thread_part': 'rim'},
             {'kind': 'poly', 'pts': _ring(75, 12, 3.07)['pts'][:19], 'style': 'thr', 'thread_part': 'arc'}]
    geom = {'lines': lines, 'extent': (0.0, 100.0, 0.0, 50.0), 'name': 'top', 'px_per_model_mm': 10.0}
    draw_view_lines(Recorder(), {'type': 'view', 'x': 0, 'y': 0, 'w': 50, 'h': 30}, geom, 0.25)
    assert (31.25, 11.75, 0.629, 'vis') in circles, circles
    assert 'thr' in polys


def test_hardware_names():
    for name in ('SBH-M3-0.5 x 8', 'NHX-M3-0.5 18-8 SS', 'WSL-M2 x 4.4 18-8 SS',
                 'SO-M3-6ZI, Self-Clinching Thru-Thread Standoff M3x0.5 x 6mm, Steel Zinc, PEM',
                 'ISO 7045 M3x35 A2, Pan Head Phillips', 'M3X6mm v1', 'Standoff, Hex, M3 x 6mm F-F'):
        assert is_hardware(name), name
    for name in ('1827842, MC 1,5-16-STF-3,81, Screw Plug, Phoenix Contact', 'Lid', 'Main Shell',
                 'LP-16-J/TYPEC31/215/SX-42-401, Conn, Jam Nut, LP16, USB Type-C', 'COMPOUND (5)'):
        assert not is_hardware(name), name
    assert component_name('Assy:1+SBH-M3-0.5 x 8:4') == 'SBH-M3-0.5 x 8'
