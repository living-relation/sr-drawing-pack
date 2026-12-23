"""ADR-235: a tapped hole that is only marked in Fusion gets the thread symbol, and a cut thread that runs out through its
hole's mouth gets it too, without the scrap of arc it left there."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d import tapsymbol  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.render import render_sheets  # noqa: E402

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')

TOP = ((0, 0, 1), (1, 0, 0), (0, 1, 0))
BOTTOM = ((0, 0, -1), (-1, 0, 0), (0, 1, 0))
FRONT = ((0, -1, 0), (1, 0, 0), (0, 0, 1))
M6 = {'dia': 5.0, 'major': 6.0, 'designation': 'M6x1', 'class': '6H', 'drill': 5.0}


def _tap(length=None, a=(10, 10, 5), b=(10, 10, 20)):
    return dict(M6, a=list(a), b=list(b), length=length)


def _props(tap, mouth=None):
    return {'tapped': [tap], 'tapped_open': [mouth] if mouth else []}


def _rim(x=10.0, r=2.5, **more):
    return dict({'kind': 'circle', 'style': 'vis', 'c': (x, 10.0), 'r': r}, **more)


def _walls(style, z0=5.0, z1=20.0):
    return [{'kind': 'poly', 'style': style, 'pts': [(x, z0), (x, z1)]} for x in (7.5, 12.5)]


def test_the_end_view_gets_a_thin_three_quarter_circle_open_at_the_upper_right():
    line, = tapsymbol.symbols({'lines': [_rim()]}, TOP, _props(_tap()))
    assert (line['kind'], line['style'], line['r'], line['c']) == ('arc', 'thr', 3.0, (10, 10))
    assert line['a1'] - line['a0'] == pytest.approx(1.5 * math.pi) and line['a0'] == pytest.approx(math.pi / 2)


def test_no_symbol_where_the_rim_is_hidden_or_partly_hidden():
    assert tapsymbol.symbols({'lines': [_rim(style='hid')]}, TOP, _props(_tap())) == []
    half = {'kind': 'arc', 'style': 'vis', 'c': (10.0, 10.0), 'r': 2.5, 'a0': 0.0, 'a1': math.pi}
    line, = tapsymbol.symbols({'lines': [half]}, TOP, _props(_tap()))
    assert (line['a0'], line['a1']) == (pytest.approx(math.pi / 2), pytest.approx(math.pi))


def test_a_short_thread_shows_only_from_its_own_side_and_is_never_guessed():
    tap = _tap(8.0, a=(10, 10, 0))      # a through bore with 8 of 20 mm threaded
    geom = {'lines': [_rim()]}
    below = {'lines': [_rim(x=-10.0)]}
    assert tapsymbol.symbols(geom, TOP, _props(tap)) == []
    assert len(tapsymbol.symbols(geom, TOP, _props(tap, [10, 10, 20]))) == 1
    assert tapsymbol.symbols(below, BOTTOM, _props(tap, [10, 10, 20])) == []
    assert len(tapsymbol.symbols(below, BOTTOM, _props(tap, [10, 10, 0]))) == 1
    down = dict(_tap(8.0, a=(10, 10, 20), b=(10, 10, 0)), starts='a')       # Fusion's hole says it starts at the top
    assert len(tapsymbol.symbols(geom, TOP, _props(down))) == 1
    assert tapsymbol.symbols(below, BOTTOM, _props(down)) == []


def test_a_section_gets_thin_lines_and_a_thick_end_where_the_thread_stops():
    geom = {'lines': _walls('vis'), 'hatch': [{'part': 0, 'loops': []}]}
    lines = tapsymbol.symbols(geom, FRONT, _props(_tap(10.0), [10, 10, 20]))
    thin = sorted(line['pts'] for line in lines if line['style'] == 'thr')
    assert [sorted(p) for p in thin] == [[(7.0, 10.0), (7.0, 20.0)], [(13.0, 10.0), (13.0, 20.0)]]
    end, = [line['pts'] for line in lines if line['style'] == 'vis']
    assert sorted(end) == [(7.0, 10.0), (13.0, 10.0)]
    whole = tapsymbol.symbols(geom, FRONT, _props(_tap()))
    assert [line['style'] for line in whole] == ['thr', 'thr']      # threaded to the bore's end: no end line


def test_walls_that_are_part_of_a_longer_outline_count():
    outline = {'kind': 'poly', 'style': 'vis', 'closed': True,
               'pts': [(7.5, 20.0), (0.0, 20.0), (0.0, 0.0), (20.0, 0.0), (20.0, 20.0), (12.5, 20.0), (12.5, 5.0), (7.5, 5.0)]}
    lines = tapsymbol.symbols({'lines': [outline], 'hatch': [1]}, FRONT, _props(_tap()))
    assert len(lines) == 2


def test_hidden_walls_get_dashed_lines_and_a_view_without_them_gets_none():
    lines = tapsymbol.symbols({'lines': _walls('hid')}, FRONT, _props(_tap()))
    assert [line['style'] for line in lines] == ['hid', 'hid']
    assert tapsymbol.symbols({'lines': []}, FRONT, _props(_tap())) == []


def test_no_second_symbol_beside_a_cut_thread_a_chamfer_or_at_a_tiny_scale():
    cut = {'kind': 'poly', 'style': 'thr', 'thread': 0, 'pts': [(10.0, 13.0), (7.0, 10.0)]}
    assert tapsymbol.symbols({'lines': [_rim(), cut]}, TOP, _props(_tap())) == []
    assert tapsymbol.symbols({'lines': [_rim(), _rim(r=3.1)]}, TOP, _props(_tap())) == []
    assert tapsymbol.symbols({'lines': [_rim()]}, TOP, _props(_tap()), scale=0.2) == []
    assert tapsymbol.symbols({'lines': [_rim()]}, TOP, {}) == []


def test_the_mouth_of_a_blind_hole_comes_from_the_model_and_a_through_hole_has_none():
    hole = {'dia': 5.0, 'center': (10, 10, 20), 'dir': (0, 0, -1), 'depth': 15.0, 'through': False}
    features = {'holes': [hole], 'bores': [((10, 10, 20), (10, 10, 5))]}
    props = {'tapped': [_tap(10.0)]}
    tapsymbol.mark_open(props, features)
    assert props['tapped_open'] == [[10, 10, 20]]
    tapsymbol.mark_open(props, dict(features, holes=[dict(hole, through=True)]))
    assert props['tapped_open'] == []


def _plate(path):
    """An 80 x 50 x 20 plate: a through bore, and one blind from the top, 15 deep."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    import thread_parts as tp
    shape = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), gp_Pnt(80, 50, 20)).Shape()
    for x, z in ((15, -1), (55, 5)):
        bore = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 25, z), gp_Dir(0, 0, 1)), 2.5, 30.0).Shape()
        shape = BRepAlgoAPI_Cut(shape, bore).Shape()
    tp.write_step(path, [(shape, 'plate')])


@needs_screen
def test_a_drawing_prints_the_symbol_and_keeps_it_after_a_command(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, view_geometry
    from vieweng.features3d import model_features
    clear_view_geometry()
    step = str(tmp_path / 'plate.step')
    _plate(step)
    doc, _r = build_step_sheet(step, 'PLATE', key='tapsym', mode='exact', small_pct=0)
    plain = render_sheets(DrawingDocument.from_dict(doc))[0]
    doc['properties']['tapped'] = [_tap(None, (15, 25, 0), (15, 25, 20)), _tap(10.0, (55, 25, 5), (55, 25, 20))]
    tapsymbol.mark_open(doc['properties'], model_features(step))
    assert doc['properties']['tapped_open'] == [[55, 25, 20]]
    doc = execute(doc, 'set_view_preset', {'preset': 'high'})['document']
    assert doc['properties']['tapped_open'] == [[55, 25, 20]]
    marked = render_sheets(DrawingDocument.from_dict(doc))[0]
    top = next(e for e in doc['sheets'][0]['elements'] if e.get('type') == 'view' and 'top' in e['geom'])
    drawn = view_geometry(top['geom'])['_tapsymbols'][1]
    assert [(line['kind'], line['r']) for line in drawn] == [('arc', 3.0)] * 2
    assert len(marked.items) > len(plain.items)
    others = [e for e in doc['sheets'][0]['elements'] if e.get('type') == 'view' and e is not top]
    assert others and all(not (view_geometry(e['geom']).get('_tapsymbols') or [0, []])[1] for e in others)


@needs_screen
def test_a_cut_thread_that_runs_out_at_the_mouth_gets_the_symbol_and_leaves_no_scrap(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, view_geometry
    clear_view_geometry()
    step = str(tmp_path / 'block.step')
    tp.write_step(step, [(tp.mouth_tapped_block(), 'tapped block')])
    doc, _r = build_step_sheet(step, 'BLOCK', key='mouth', mode='exact', small_pct=0)
    top = next(e for e in doc['sheets'][0]['elements'] if e.get('type') == 'view' and 'top' in e['geom'])
    lines = view_geometry(top['geom'])['lines']
    assert [line['kind'] for line in lines if line['style'] == 'vis'] == ['circle', 'poly']     # the bore and the block
    arc = [line for line in lines if line.get('thread_part') == 'arc']
    turned = sum(math.dist(a, b) for line in arc for a, b in zip(line['pts'], line['pts'][1:])) / 3.0
    assert turned == pytest.approx(1.5 * math.pi, abs=0.1)


@needs_screen
def test_a_hole_cut_right_through_keeps_its_whole_rim_and_its_place(tmp_path):
    """Fusion's cut thread leaves about a quarter of the rim on each face; the drawing skipped such a hole (ADR-243)."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from sheet2d import partdims
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, view_geometry
    from vieweng.features3d import model_features
    from vieweng.holes import round_faces_of
    clear_view_geometry()
    step = str(tmp_path / 'block.step')
    tp.write_step(step, [(tp.through_tapped_block(), 'tapped block')])
    doc, _r = build_step_sheet(step, 'BLOCK', key='through', mode='exact', small_pct=0)
    top = next(e for e in doc['sheets'][0]['elements'] if e.get('type') == 'view' and 'top' in e['geom'])
    geom = view_geometry(top['geom'])
    rounds = [line for line in geom['lines'] if line['kind'] in ('circle', 'arc')]
    assert [(line['kind'], line['style'], round(line['r'], 2)) for line in rounds] == [('circle', 'vis', 2.46)]
    assert [line['thread_part'] for line in geom['lines'] if line['style'] == 'thr'] == ['arc']
    facts = partdims.view_facts(model_features(step), round_faces_of(step), ((0, 0, 1), (1, 0, 0), (0, 1, 0)))
    seen = partdims.shown(geom, facts)
    assert len(seen['holes']) == 1 and not seen['missed']
    # the slanted view: the whole rim inside the thread's own circle
    tri = view_geometry(next(e for e in doc['sheets'][0]['elements'] if e.get('type') == 'view' and 'trimetric' in e['geom'])['geom'])
    rim, thread = ([p for line in tri['lines'] if line.get('thread_part') == part for p in line['pts']] for part in ('rim', 'arc'))
    wide = [max(p[0] for p in pts) - min(p[0] for p in pts) for pts in (rim, thread)]
    assert wide[0] / wide[1] == pytest.approx(2.4587 / 3.0, abs=0.01)


@needs_screen
@pytest.mark.parametrize('projection', ['third', 'first'])
def test_a_hole_that_opens_only_at_the_bottom_gets_a_bottom_view(tmp_path, projection):
    """It was on no sheet, only in Checks (work Fusion, 2026-12-23; ADR-244)."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    import thread_parts as tp
    from sheet2d import partdims
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry
    clear_view_geometry()
    block = BRepPrimAPI_MakeBox(80.0, 40.0, 20.0).Shape()
    for x, z, depth, r in ((10, -1, 22, 3.0), (30, -1, 11, 2.0), (60, 10, 11, 4.0)):       # through, from below, from above
        block = BRepAlgoAPI_Cut(block, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 15, z), gp_Dir(0, 0, 1)), r, depth).Shape()).Shape()
    step = str(tmp_path / 'block.step')
    tp.write_step(step, [(block, 'block')])
    doc, _r = build_step_sheet(step, 'BLOCK', key='below', mode='exact', small_pct=0, projection=projection)
    for _again in range(2):         # made, then brought up to date
        doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
        sheet = next(s for s in doc['sheets'] if s['id'] == 'dims')
        at = {e['id']: e['y'] for e in sheet['elements'] if e['type'] == 'view'}
        assert sorted(at) == ['d_bottom', 'd_front', 'd_top']
        assert (at['d_top'] > at['d_front'] > at['d_bottom']) == (projection == 'third')
        notes = {(e['view'], round(e['dia'], 1)) for e in sheet['elements'] if e['type'] == 'hole'}
        assert notes == {('d_top', 6.0), ('d_top', 8.0), ('d_bottom', 4.0)}
        assert not [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'not dimensioned' in w]
        # every hole from the same edges of the block, whichever side it is drawn from (ADR-247)
        d = DrawingDocument.from_dict(doc)
        rows = partdims.ordinates(partdims._sheet_parts(d, next(q for q in d.sheets if q['id'] == 'dims')))
        got = {key: [round(m['value'], 2) for m in rows[key] if 'HOLE' in m['auto']] for key in rows}
        assert got[('pd_bottom', 'u')] == [30.0] and got[('pd_top', 'u')] == [10.0, 60.0]
        assert got[('pd_bottom', 'v')] == [15.0] == got[('pd_top', 'v')]
        ends = [(round(m['value'], 2), round(m['along'], 2)) for m in rows[('pd_bottom', 'v')] if m.get('end')]
        assert ends == [(40.0, 0.0), (0.0, 40.0)]
        assert partdims.overall_given(d) == {'ad-w', 'ad-d'}         # no right view here: the top view gives the depth


@needs_screen
def test_views_from_behind_get_their_own_sheet_when_they_crowd_the_first(tmp_path):
    """A 353 x 330 x 91 mm enclosure with holes on five sides was drawn at 1:20, too small to read (ADR-251)."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    import thread_parts as tp
    from sheet2d import partdims
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry
    clear_view_geometry()
    block = BRepPrimAPI_MakeBox(350.0, 330.0, 90.0).Shape()
    for at, way, r in (((60, 50, 80), (0, 0, 1), 5.0), ((90, 70, -1), (0, 0, 1), 4.0), ((-1, 100, 30), (1, 0, 0), 3.0),
                       ((340, 200, 40), (1, 0, 0), 6.0)):
        block = BRepAlgoAPI_Cut(block, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*at), gp_Dir(*way)), r, 11.0).Shape()).Shape()
    step = str(tmp_path / 'block.step')
    tp.write_step(step, [(block, 'block')])
    doc, _r = build_step_sheet(step, 'BLOCK', key='five', mode='exact', small_pct=0)
    for again in range(3):         # made, brought up to date, then every view drawn again from the model
        if again < 2:
            doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
        else:
            doc = execute(doc, 'update_views', {'step': step})['document']
        assert [s['id'] for s in doc['sheets'][:3]] == ['s1', 'dims', 'dims2']
        near, rear = doc['sheets'][1:3]
        assert {e['id'] for e in near['elements'] if e['type'] == 'view'} == {'d_top', 'd_right'} | (
            {e['id'] for e in near['elements'] if e['type'] == 'view'} & {'d_front'})
        assert {e['id'] for e in rear['elements'] if e['type'] == 'view'} == {'d2_front', 'd_bottom', 'd_left'}
        big = [max(max(e['w'], e['h']) for e in s['elements'] if e['type'] == 'view') for s in (near, rear)]
        assert min(big) > partdims.SMALL_MM
        notes = {(e['view'], round(e['dia'], 1)) for s in (near, rear) for e in s['elements'] if e['type'] == 'hole'}
        assert notes == {('d_top', 10.0), ('d_right', 12.0), ('d_bottom', 8.0), ('d_left', 6.0)}
        ids = [e['id'] for s in doc['sheets'] for e in s['elements']]
        assert len(ids) == len(set(ids))
        assert partdims.warnings(DrawingDocument.from_dict(doc)) == []


def test_a_rim_with_no_depth_is_no_counterbore():
    """The skin of a sheet round a cut thread printed as a counterbore 0.0 deep (AOI-057; ADR-252)."""
    from vieweng.holes import callout
    hole = {'d': (0.0, 0.0, 1.0), 'base': (0.0, 0.0, 0.0), 'axis': 'Z', 'lo': 0.0, 'hi': 2.0, 'through': True, 'open_lo': True,
            'open_hi': True, 'cones': [], 'segs': {1.264: (0.0, 1.97), 1.6: (1.97, 2.0)}}
    assert callout(hole)['extra'] == []
    assert callout(dict(hole, segs={1.264: (0.0, 1.5), 1.6: (1.5, 2.0)}))['extra'] == ['\u2334 \u23003.2 \u21a7 0.5']


def test_a_view_from_behind_measures_from_its_partners_edges():
    """One axis of it runs the other way: its 0 line is at the far end, in the ordinates and in a hole table (ADR-247)."""
    from sheet2d import partdims
    ext = (-80.0, 5.0, 2.0, 42.0)
    assert [partdims.zero_end(v, a, ext) for v in ('d_front', 'd_bottom', 'd_back', 'd_left') for a in 'uv'] == [
        (-80.0, False), (2.0, False), (-80.0, False), (42.0, True), (5.0, True), (2.0, False), (5.0, True), (2.0, False)]
    holes = [{'c': (-75.0 + 10 * i, 12.0), 'r': 2.0, 'g': 0} for i in range(6)]
    facts = {'groups': [{'dia': 4.0, 'through': True}]}
    specs, _n, _w = partdims._table_specs([('d_bottom', facts, {'holes': holes}, {'extent': ext})], 'mm')
    assert [row[1:3] for rows in specs[0]['cols'] for row in rows][:2] == [['5.0', '30.0'], ['15.0', '30.0']]


@needs_screen
def test_a_slanted_through_thread_shows_two_clean_ovals(tmp_path):
    """The last turn's leftover at the mouth goes once the whole rim is drawn (ADR-247; the plate in work Fusion)."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, view_geometry
    clear_view_geometry()
    step = str(tmp_path / 'block.step')
    tp.write_step(step, [(tp.with_run_out(tp.through_tapped_block()), 'tapped block')])
    doc, _r = build_step_sheet(step, 'BLOCK', key='runout', mode='exact', small_pct=0)
    tri = view_geometry(next(e for e in doc['sheets'][0]['elements'] if e.get('type') == 'view' and 'trimetric' in e['geom'])['geom'])
    rim = [p for line in tri['lines'] if line.get('thread_part') == 'rim' for p in line['pts']]
    cu, cv = ((min(p[k] for p in rim) + max(p[k] for p in rim)) / 2 for k in (0, 1))
    a, b = ((max(p[k] for p in rim) - min(p[k] for p in rim)) / 2 for k in (0, 1))
    near = [p for line in tri['lines'] if line['style'] == 'vis' for p in line.get('pts') or []
            if abs(p[0] - cu) < 3.5 and abs(p[1] - cv) < 2.0]
    assert near and max(math.hypot((p[0] - cu) / a, (p[1] - cv) / b) for p in near) < 1.05


def test_a_plain_hole_in_front_of_a_tapped_one_gets_no_thread_circle(tmp_path):
    """A channel with its lower plate tapped and a plain hole of the bore's size in line above it: the rim seen from above is
    the plain one's, from below the tapped one's."""
    pytest.importorskip('OCP')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    import thread_parts as tp
    from vieweng.features3d import model_features
    shape = BRepAlgoAPI_Cut(BRepPrimAPI_MakeBox(40.0, 30.0, 40.0).Shape(),
                            BRepPrimAPI_MakeBox(gp_Pnt(-1, -1, 10), gp_Pnt(35, 31, 30)).Shape()).Shape()
    for x, z, depth, r in ((10, -1, 42, 2.5), (25, -1, 12, 2.5), (25, 29, 12, 3.3)):    # in line; tapped under a clearance hole
        shape = BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 10, z), gp_Dir(0, 0, 1)), r, depth).Shape()).Shape()
    step = str(tmp_path / 'channel.step')
    tp.write_step(step, [(shape, 'channel')])
    features = model_features(step)
    props = {'tapped': [_tap(None, (10, 10, 0), (10, 10, 10)), _tap(None, (25, 10, 0), (25, 10, 10))]}
    tapsymbol.mark_open(props, features)
    assert props['tapped_behind'] == [[10, 10, 10]]

    def seen(basis):
        rims = [{'kind': 'circle', 'c': (x * basis[1][0], 10.0), 'r': 2.5, 'style': 'vis'} for x in (10, 25)]
        return sorted(abs(line['c'][0]) for line in tapsymbol.symbols({'lines': rims}, basis, props))
    assert seen(TOP) == [25.0] and seen(BOTTOM) == [10.0, 25.0]


def _section_at(y):
    return {'planes': [((0.0, float(y), 0.0), None, None)], 'along': None, 'pct': 0}


def test_in_a_section_only_a_hole_the_cut_goes_through_counts():
    """Two bores of the same size in line: the walls that show belong to the one the plane cuts (ADR-245)."""
    front = _tap(None, (10, 30, 0), (10, 30, 20))
    back = dict(_tap(8.0, (10, 10, 20), (10, 10, 0)), starts='a')
    geom = {'lines': _walls('vis', 0.0, 20.0), 'hatch': [1]}

    def runs(y):
        lines = tapsymbol.symbols(geom, FRONT, {'tapped': [front, back]}, section=_section_at(y))
        return sorted({tuple(sorted(p[1] for p in line['pts'])) for line in lines if line['style'] == 'thr'})
    assert runs(10) == [(12.0, 20.0)] and runs(30) == [(0.0, 20.0)] and runs(20) == []
    # a stepped cut: each leg cuts only its own stretch
    legs = {'planes': [((0.0, 30.0, 0.0), None, 5.0), ((0.0, 10.0, 0.0), 5.0, None)], 'along': (1.0, 0.0, 0.0), 'pct': 0}
    lines = tapsymbol.symbols(geom, FRONT, {'tapped': [front, back]}, section=legs)
    assert {tuple(sorted(p[1] for p in line['pts'])) for line in lines if line['style'] == 'thr'} == {(12.0, 20.0)}
    # looking along the bores: one the cut took away whole is not there
    rim = {'lines': [_rim()], 'hatch': [1]}
    for z, count in ((10.0, 1), (4.0, 0)):
        cut = {'planes': [((0.0, 0.0, z), None, None)], 'along': None, 'pct': 0}
        assert len(tapsymbol.symbols(rim, TOP, _props(_tap()), section=cut)) == count


@needs_screen
@pytest.mark.parametrize('flip', [True, False])
def test_sections_of_the_fusion_test_plate_show_only_the_threads_they_cut(tmp_path, flip):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from drawing_editor.session import Session
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, view_geometry
    clear_view_geometry()
    step = str(tmp_path / 'plate.step')
    shape, taps = tp.fusion_test_plate()
    tp.write_step(step, [(shape, 'plate')])
    doc, _r = build_step_sheet(step, 'PLATE', key='threads', mode='exact', small_pct=0)
    doc['properties']['tapped'] = taps
    ses = Session(doc, step=step)
    top = next(f for f in ses.scene()['frames'] if f['name'] == 'top')
    scale = top['w'] / 100.0
    runs = {}
    for y in (12, 25, 38):
        at = top['y'] + top['h'] / 2 + (y - 25) * scale
        made = ses.command('add_section_view', {'parent': top['id'], 'cut': [[top['x'] - 4, at], [top['x'] + top['w'] + 4, at]],
                                                'x': 300, 'y': 60, 'flip': flip})
        el = next(e for e in ses.doc['sheets'][0]['elements'] if e['id'] == made['id'])
        geom = view_geometry(el['geom'])
        assert geom['hatch'] and geom['section']['origin'][1] == pytest.approx(y, abs=0.01)
        render_sheets(DrawingDocument.from_dict(ses.doc))
        thin = [line for line in geom['lines'] + geom['_tapsymbols'][1] if line['style'] == 'thr' or 'thread' in line]
        runs[y] = sorted((round(abs(line['pts'][0][0])), round(min(p[1] for p in line['pts'])), round(max(p[1] for p in line['pts'])))
                         for line in thin if line['style'] == 'thr')
    assert runs[12] == [(22, 0, 20), (28, 0, 20), (72, 0, 20), (78, 0, 20)]
    assert runs[25] == []
    assert runs[38] == [(22, 12, 20), (28, 12, 20), (72, 0, 8), (78, 0, 8)]
