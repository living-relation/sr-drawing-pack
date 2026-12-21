"""ADR-114 (Daniel T7a, T8a, Q4a): real threads in detail views, and linked detail / section views that draw blank
with "Out of date" instead of old lines."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.render import OUT_OF_DATE, render_sheets  # noqa: E402
from sheet2d.threads import coarse_pitch, real_thread_lines, visible_span, with_real_threads  # noqa: E402
from sheet2d.viewsheet import clear_view_geometry, mark_view_stale, register_view_geometry, view_stale  # noqa: E402


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def _texts(canvas):
    return [item[3] for item in canvas.items if item[0] == 'tx']


def _polys(canvas):
    return [item for item in canvas.items if item[0] == 'pl']


# A screw seen from the side, axis up the page from (0, 0) to (0, 10): M6x1, major radius 3, minor 2.39.
INFO = {'thread': 0, 'internal': False, 'r0': 2.39, 'r1': 3.0, 'pitch': 1.0, 'ends': [True, False],
        'p0': (0.0, 0.0), 'p1': (0.0, 10.0), 'n': (1.0, 0.0)}
SYMBOL = [
    {'kind': 'poly', 'style': 'vis', 'thread': 0, 'thread_part': 'major', 'pts': [(3.0, 0.0), (3.0, 10.0)]},
    {'kind': 'poly', 'style': 'vis', 'thread': 0, 'thread_part': 'major', 'pts': [(-3.0, 0.0), (-3.0, 10.0)]},
    {'kind': 'poly', 'style': 'thr', 'thread': 0, 'thread_part': 'minor', 'pts': [(2.39, 0.0), (2.39, 10.0)]},
    {'kind': 'poly', 'style': 'thr', 'thread': 0, 'thread_part': 'minor', 'pts': [(-2.39, 0.0), (-2.39, 10.0)]},
    {'kind': 'poly', 'style': 'vis', 'thread': 0, 'thread_part': 'end', 'pts': [(-3.0, 0.0), (3.0, 0.0)]},
    {'kind': 'poly', 'style': 'vis', 'pts': [(-5.0, -6.0), (5.0, -6.0)]},  # the head: not a thread line
]


def test_real_threads_replace_the_symbol_and_keep_the_rest():
    out = with_real_threads(SYMBOL, [INFO])
    parts = [line.get('thread_part') for line in out]
    assert 'major' not in parts and 'minor' not in parts
    assert parts.count('end') == 1 and None in parts
    real = [line for line in out if line.get('thread_part') == 'real']
    crest = [line for line in real if line['style'] == 'vis' and len(line['pts']) == 2]
    root = [line for line in real if line['style'] == 'thr']
    assert 8 <= len(crest) <= 10 and 8 <= len(root) <= 10  # one of each per pitch over 10 mm
    for line in crest:  # slanted half a pitch across the major diameter
        (x0, y0), (x1, y1) = line['pts']
        assert abs(abs(x1 - x0) - 6.0) < 1e-9 and abs((y1 - y0) - 0.5) < 1e-9
    xs = [abs(p[0]) for line in real for p in line['pts']]
    assert max(xs) <= 3.0 + 1e-9 and min(x for x in xs if x > 0) >= 2.39 - 1e-9


def test_real_thread_flanks_are_sixty_degrees():
    deep = dict(INFO, r0=3.0 - 0.6134)
    profile = [line for line in real_thread_lines(deep, (0.0, 10.0)) if len(line['pts']) > 2][0]['pts']
    import math
    slopes = []
    for (x0, y0), (x1, y1) in zip(profile, profile[1:]):
        if abs(x1 - x0) > 1e-6 and abs(y1 - y0) > 1e-6:
            slopes.append(math.degrees(math.atan2(abs(y1 - y0), abs(x1 - x0))))
    assert slopes and all(abs(s - 30.0) < 0.5 for s in slopes)  # 30 deg from the radial: a 60 deg V


def test_real_threads_only_where_the_symbol_was_visible():
    half = [dict(line, pts=[(p[0], min(p[1], 4.0)) for p in line['pts']]) if line.get('thread_part') in
            ('major', 'minor') else line for line in SYMBOL]
    assert visible_span(INFO, half) == (0.0, 4.0)
    real = [line for line in with_real_threads(half, [INFO]) if line.get('thread_part') == 'real']
    assert max(p[1] for line in real for p in line['pts']) <= 4.0 + 1e-9


def test_a_hidden_thread_stays_a_dashed_symbol():
    hidden = [dict(line, style='hid') for line in SYMBOL[:4]]
    assert with_real_threads(hidden, [INFO]) == hidden


def test_no_pitch_falls_back_to_iso_coarse():
    assert coarse_pitch(6.0) == 1.0 and coarse_pitch(10.0) == 1.5 and coarse_pitch(3.1) == 0.5
    lines = real_thread_lines(dict(INFO, pitch=None), (0.0, 10.0))
    assert lines


def _detail_doc(key):
    clear_view_geometry(key)
    register_view_geometry(key, {'name': 'front', 'extent': (-6.0, 6.0, -6.0, 10.0), 'lines': SYMBOL,
                                 'threads': [INFO], 'small_pct': 2.0})
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'set_title', field='scale', value='1:1')
    doc, _ = _go(doc, 'place_view', id='v_front', sheet='s1', x=40, y=100, w=60, h=80, geom=key)
    doc, _ = _go(doc, 'add_detail_view', id='v_det', sheet='s1', parent='v_front', x=250, y=100, w=80, h=80,
                 cx=70, cy=140, r=10, scale_mode='custom', scale='4:1')
    return doc


def _drawn_detail(doc, key):
    """The detail as project_detail keeps it (ADR-165): here the parent's symbol lines stand in for its own."""
    from sheet2d.detailview import detail_signature, detail_window
    from sheet2d.viewsheet import view_geometry
    d = DrawingDocument.from_dict(doc)
    el = [e for e in d.sheets[0]['elements'] if e['id'] == 'v_det'][0]
    info = detail_window(d, el)
    register_view_geometry(key, {'name': 'front', 'extent': info['extent'], 'lines': SYMBOL, 'threads': [INFO],
                                 'small_pct': 2.0, 'clip': info['boundary']})
    el['geom'] = key
    view_geometry(key)['detail_sig'] = detail_signature(d, el)
    return d.to_dict()


def test_show_real_threads_is_per_view_and_off_by_default():
    doc = _drawn_detail(_detail_doc('rt:front'), 'rt:det')
    assert 'real_threads' not in doc['sheets'][0]['elements'][1]
    off = len(_polys(render_sheets(DrawingDocument.from_dict(doc))[0]))
    doc, res = _go(doc, 'add_detail_view', id='v_det', real_threads=True)
    assert res['real_threads'] is True
    doc = _drawn_detail(doc, 'rt:det')    # the switch is part of what the detail is drawn for
    on = len(_polys(render_sheets(DrawingDocument.from_dict(doc))[0]))
    assert on > off + 10


def test_a_detail_view_draws_blank_with_a_warning_when_its_parent_is_out_of_date():
    doc = _detail_doc('ood:front')
    sheet = render_sheets(DrawingDocument.from_dict(doc))[0]
    assert OUT_OF_DATE not in _texts(sheet)
    lines_before = len(_polys(sheet))

    mark_view_stale('ood:front')  # a redraw is running, or failed
    assert view_stale('ood:front')
    sheet = render_sheets(DrawingDocument.from_dict(doc))[0]
    assert OUT_OF_DATE in _texts(sheet)
    assert len(_polys(sheet)) < lines_before  # no detail lines at all, never the old ones
    assert 'A' in _texts(sheet)  # the detail circle's letter stays on the parent view

    register_view_geometry('ood:front', {'name': 'front', 'extent': (-6.0, 6.0, -6.0, 10.0), 'lines': SYMBOL,
                                         'threads': [INFO], 'small_pct': 2.0})
    assert view_stale('ood:front') is None
    assert OUT_OF_DATE not in _texts(render_sheets(DrawingDocument.from_dict(doc))[0])


def test_a_parent_display_or_cutoff_change_blanks_the_detail_until_redrawn():
    doc = _detail_doc('disp:front')
    doc, res = _go(doc, 'set_view_style', id='v_front', style='hidden_dashed')
    assert res['update_needed']
    assert OUT_OF_DATE in _texts(render_sheets(DrawingDocument.from_dict(doc))[0])
    doc, _ = _go(doc, 'set_view_style', id='v_front', style='visible')
    assert OUT_OF_DATE not in _texts(render_sheets(DrawingDocument.from_dict(doc))[0])
    doc, res = _go(doc, 'set_view_options', small_part_pct=4)
    assert res['update_needed'] == ['v_front']
    assert OUT_OF_DATE in _texts(render_sheets(DrawingDocument.from_dict(doc))[0])


def test_a_section_view_stores_its_parent_and_cut_line_and_follows_the_same_rule():
    doc = _detail_doc('sec:front')
    doc, _ = _go(doc, 'place_view', id='v_sec', sheet='s1', x=150, y=100, w=60, h=80, kind='section',
                 letter='B', parent='v_front', cut=[[70, 90], [70, 190]])
    sec = [el for el in doc['sheets'][0]['elements'] if el['id'] == 'v_sec'][0]
    assert sec['parent'] == 'v_front' and sec['cut'] == [[70.0, 90.0], [70.0, 190.0]]
    with pytest.raises(ValueError):
        _go(doc, 'place_view', id='v_sec', parent='v_sec')
    mark_view_stale('sec:front')
    texts = _texts(render_sheets(DrawingDocument.from_dict(doc))[0])
    assert texts.count(OUT_OF_DATE) == 2  # the detail and the section
    clear_view_geometry('sec:front')


def test_threads_and_cutoff_survive_the_drawing_file(tmp_path):
    from sheet2d.drawingfile import read_drawing_file, write_drawing_file
    from sheet2d.viewsheet import view_geometry
    doc = _detail_doc('file:front')
    path = str(tmp_path / 'd.srdwg')
    write_drawing_file(path, doc)
    clear_view_geometry('file:front')
    read_drawing_file(path)
    geom = view_geometry('file:front')
    assert geom['threads'][0]['pitch'] == 1.0 and geom['small_pct'] == 2.0
    assert geom['lines'][0]['thread'] == 0


@pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')
def test_a_modeled_screw_draws_the_symbol_not_its_teeth(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from sheet2d.engines import get_engine
    step = str(tmp_path / 'screw.step')
    tp.write_step(step, [(tp.screw(), 'M6 screw')])
    views, _timing = get_engine('xq').project_views(('front',), step=step, small_pct=0)
    view = views['front']
    assert len(view['threads']) == 1 and abs(view['threads'][0]['pitch'] - 1.0) < 0.01
    parts = [line.get('thread_part') for line in view['lines'] if 'thread' in line]
    # Two end lines: the thread's end on the shank and the tip's outline (Dan, 2026-12-09).
    assert parts.count('major') == 2 and parts.count('minor') == 2 and parts.count('end') == 2
    # No teeth: nothing else drawn between the major lines over the threaded length.
    for line in view['lines']:
        if 'thread' in line or line['kind'] != 'poly':
            continue
        inside = [p for p in line['pts'] if abs(p[0]) < 2.9 and 2.0 < p[1] < 14.0]
        assert not inside, line
