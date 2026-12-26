"""The DIMENSIONS sheet of a part drawing (ADR-160): named ordinates, hole callouts and tables, slots, bosses and
corner radii, kept in step with the model."""
import json
import math

import pytest

from sheet2d import partdims as P
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.render import render_sheets
from sheet2d.symbols import line_width
from sheet2d.viewsheet import register_view_geometry

LINE = {'kind': 'poly', 'style': 'vis'}


def _box(u0, v0, u1, v1):
    return [dict(LINE, pts=[a, b]) for a, b in (((u0, v0), (u1, v0)), ((u1, v0), (u1, v1)), ((u1, v1), (u0, v1)),
                                               ((u0, v1), (u0, v0)))]


def _hole(x, y, dia, **more):
    rec = {'axis': 'Z', 'dir': [0, 0, 1], 'center': [x, y, 10.0], 'dia': dia, 'through': True, 'depth': None,
           'rmax': dia / 2, 'cbore': None, 'fcbore': None, 'csk': None, 'thread': None}
    return dict(rec, **more)


def _cyl(x, y, r, concave, full=False, d=(0.0, 0.0, 1.0)):
    return {'d': d, 'base': [x, y, 0.0], 'r': r, 'concave': concave, 'full': full}


HOLES = [_hole(20.0, 15.0, 6.6), _hole(100.0, 15.0, 6.6), _hole(60.0, 30.0, 10.0)]
SLOT = {'w': 6.0, 'a': (80.0, 40.0), 'b': (92.0, 40.0)}
ROUNDS = [_cyl(80.0, 40.0, 3.0, True), _cyl(92.0, 40.0, 3.0, True), _cyl(60.0, 30.0, 9.0, False, True)]


def _drawing(tag, holes=HOLES, rounds=ROUNDS, units='mm', step_x=45.0, projection=None, overall=False):
    """A 120 x 60 x 20 plate: a 10 high step from x = step_x on, holes, a slot and an 18 mm boss round one hole."""
    top = _box(0, 0, 120, 60) + [dict(LINE, pts=[(step_x, 0), (step_x, 60)])]
    top += [{'kind': 'circle', 'c': (h['center'][0], h['center'][1]), 'r': h['dia'] / 2, 'style': 'vis'} for h in holes]
    (ax, ay), (bx, by) = SLOT['a'], SLOT['b']
    top += [dict(LINE, pts=[(ax, ay + 3), (bx, by + 3)]), dict(LINE, pts=[(ax, ay - 3), (bx, by - 3)]),
            {'kind': 'arc', 'c': SLOT['a'], 'r': 3.0, 'a0': math.pi / 2, 'a1': 1.5 * math.pi, 'style': 'vis'},
            {'kind': 'arc', 'c': SLOT['b'], 'r': 3.0, 'a0': -math.pi / 2, 'a1': math.pi / 2, 'style': 'vis'},
            {'kind': 'circle', 'c': (60.0, 30.0), 'r': 9.0, 'style': 'vis'}]
    front = [dict(LINE, pts=[a, b]) for a, b in (((0, 0), (120, 0)), ((120, 0), (120, 20)), ((120, 20), (step_x, 20)),
                                                ((step_x, 20), (step_x, 10)), ((step_x, 10), (0, 10)), ((0, 10), (0, 0)))]
    # the sides of the boss show in front as lines, but are no edges
    front += [dict(LINE, pts=[(x, 20), (x, 24)]) for x in (51.0, 69.0)] + [dict(LINE, pts=[(51, 24), (69, 24)])]
    right = _box(0, 0, 60, 24) + [dict(LINE, pts=[(0, 10), (60, 10)])]
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': units, 'source': 'fusion'})['document']
    if projection:
        doc = execute(doc, 'set_projection', {'projection': projection})['document']
    for name, lines, w, h, at in (('front', front, 120, 24, (30, 90)), ('top', top, 120, 60, (30, 130)),
                                  ('right', right, 60, 24, (180, 90))):
        key = register_view_geometry('pd-%s:%s' % (tag, name), {'name': name, 'extent': (0.0, float(w), 0.0, float(h)),
                                                               'lines': lines})
        doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_' + name, 'x': at[0], 'y': at[1], 'w': w, 'h': h,
                                          'geom': key, 'label': name.upper()})['document']
    return execute(doc, 'part_dimensions', {'features': {'holes': holes, 'threads': []}, 'rounds': rounds,
                                            'overall': overall})['document']


def _sheet(doc):
    return next((s for s in doc['sheets'] if s['id'] == 'dims'), None)


def _ords(doc):
    d = DrawingDocument.from_dict(doc)
    sheet = next(s for s in d.sheets if s['id'] == 'dims')
    out = {}
    for o in P.readouts(d, sheet):
        if not o['hidden']:
            out.setdefault(o['view'][2:] + '.' + o['axis'], []).append(('%s %s' % (o['name'], o['text'])).strip())
    return out


def _callouts(doc):
    from sheet2d.annotate import hole_callout_lines
    return [hole_callout_lines(e, doc['properties']) for e in _sheet(doc)['elements'] if e['type'] == 'hole']


def _warnings(doc):
    return [w for w in execute(doc, 'check', {})['result']['warnings'] if 'dimension' in w or 'hole table' in w or 'touches' in w]


def test_each_distance_is_named_and_given_once():
    doc = _drawing('once')
    assert [s['id'] for s in doc['sheets']] == ['s1', 'dims']
    got = _ords(doc)
    assert got['top.u'] == ['HOLE 20.0', 'EDGE 45.0', 'HOLE/BOSS 60.0', 'SLOT 80.0', 'SLOT 92.0', 'HOLE 100.0', 'END (120.0)']
    assert got['top.v'] == ['HOLE 15.0', 'HOLE/BOSS 30.0', 'SLOT 40.0', 'END (60.0)']
    # the step at 45 shows longest in the top view, so the front view leaves it out; the boss's sides are no edges
    assert 'front.u' not in got
    assert got['front.v'] == ['EDGE 10.0', 'EDGE 20.0', 'TOP (24.0)']
    assert 'right.u' not in got                    # nothing of its own: the view is not repeated
    assert not any(e['type'] == 'hole' for e in doc['sheets'][0]['elements'])
    assert _warnings(doc) == []


def test_callouts_print_the_drawings_units():
    assert sorted(map(tuple, _callouts(_drawing('mm')))) == [('2X ⌀6.6 THRU',), ('⌀10.0 THRU',)]
    doc = _drawing('in', units='in')
    assert sorted(map(tuple, _callouts(doc))) == [('2X ⌀.26 THRU',), ('⌀.39 THRU',)]         # 2 places (ADR-221)
    assert _ords(doc)['front.v'] == ['EDGE .39', 'EDGE .79', 'TOP (.94)']


def test_a_tolerance_never_lengthens_the_size_it_stands_beside():
    """Until ADR-295 a hole with its own tolerance printed one more place, and so did its locations."""
    holes = [dict(h, center=[h['center'][0] + .04004, h['center'][1] + .06004, h['center'][2]]) for h in HOLES]
    doc = _drawing('places', holes=holes, step_x=31.39157)
    got = _ords(doc)
    assert {'EDGE 31.4', 'HOLE 20.0', 'HOLE 100.0'} <= set(got['top.u']) and 'HOLE 15.1' in got['top.v']
    small = next(e for e in _sheet(doc)['elements'] if e['type'] == 'hole' and abs(e['feature']['dia'] - 6.6) < .01)
    doc = execute(doc, 'set_dimension_tol', {'id': small['id'], 'tol': {'kind': 'pm', 'value': .05}})['document']
    got = _ords(doc)
    assert {'EDGE 31.4', 'HOLE 20.0', 'HOLE 100.0'} <= set(got['top.u']) and 'HOLE 15.1' in got['top.v']
    assert sorted(map(tuple, _callouts(doc))) == [('2X \u23006.6 \u00b10.05 THRU',), ('\u230010.0 THRU',)]
    inch = _drawing('places-in', holes=holes, units='in')
    small = next(e for e in _sheet(inch)['elements'] if e['type'] == 'hole' and abs(e['feature']['dia'] - 6.6) < .01)
    inch = execute(inch, 'set_dimension_tol', {'id': small['id'], 'tol': {'kind': 'pm', 'value': .002}})['document']
    assert 'HOLE .79' in _ords(inch)['top.u'] and '2X \u2300.26 \u00b1.002 THRU' in [c[0] for c in _callouts(inch)]


def test_the_places_of_every_kind_of_drawing():
    from sheet2d.features import num
    from sheet2d.units import shown_units, tight
    for more, plain, fit in (({}, '31.4', '31.39'), ({'weldment': {}}, '31.4', '31.39'), ({'sheet_metal': {'bend_names': True}}, '31.4', '31.39')):
        u = shown_units(dict(more, units='mm'))
        assert (num(31.39157, u), num(31.39157, tight(u))) == (plain, fit)
    assert num(17.0, shown_units({'units': 'mm'})) == '17.0' and num(31.39, 'mm') == '31.39'
    assert num(25.4, shown_units({'units': 'in', 'weldment': {}})) == '1.00'          # inch weldments as other inch drawings (ADR-279)
    assert num(25.4, shown_units({'units': 'in', 'sheet_metal': {'bend_names': True}})) == '1.00'       # sheet metal too (ADR-282)


def test_slot_boss_and_corner_radii_notes():
    lines = [{'kind': 'arc', 'c': (6.0, 6.0), 'r': 6.0, 'a0': math.pi, 'a1': 1.5 * math.pi, 'style': 'vis'},
             {'kind': 'arc', 'c': (40.0, 40.0), 'r': 2.0, 'a0': 0.0, 'a1': math.pi / 2, 'style': 'vis'}]
    d = DrawingDocument.from_dict(_drawing('notes'))
    parts = P._sheet_parts(d, d.sheets[1])
    what = next(w for el, _v, _p, w in parts if el['view'] == 'd_top')
    assert [t for t, _p, _r in P.round_notes(what, 'mm')] == ['SLOT 6.0 X 18.0', '⌀18.0']
    facts = {'groups': [], 'holes': [], 'sides': [[], []],
             'rounds': [[6.0, 6.0, 6.0, False, False], [40.0, 40.0, 2.0, True, False]]}
    what = P.shown({'extent': (0.0, 60.0, 0.0, 60.0), 'lines': lines}, facts)
    assert [t for t, _p, _r in P.round_notes(what, 'mm')] == ['R6.0 OUTSIDE', 'R2.0 INSIDE']


def test_a_raised_slot_shape_is_no_slot():
    rounds = [dict(r, concave=False) if not r['full'] else r for r in ROUNDS]
    d = DrawingDocument.from_dict(_drawing('raised', rounds=rounds))
    what = next(w for el, _v, _p, w in P._sheet_parts(d, d.sheets[1]) if el['view'] == 'd_top')
    assert what['slots'] == []


def test_six_of_one_size_go_to_a_hole_table():
    many = [_hole(10.0 + 6 * i, 50.0, 4.0) for i in range(5)]
    assert ['5X ⌀4.0 THRU'] in _callouts(_drawing('five', holes=many))
    doc = _drawing('six', holes=many + [_hole(100.0, 15.0, 4.0), _hole(20.0, 15.0, 6.6)])
    assert _callouts(doc) == [['⌀6.6 THRU']]                # the table's size line stands for the six
    assert 'HOLE 100.0' not in _ords(doc)['top.u'] and 'HOLE 20.0' in _ords(doc)['top.u']
    d = DrawingDocument.from_dict(doc)
    (table,) = P._tables(d, d.sheets[1], P._sheet_parts(d, d.sheets[1]))
    assert table['title'] == 'HOLE TABLE, TOP VIEW' and 'sizes' not in table       # no size lines under the table
    # every row carries its own SIZE, the hole's full callout (ADR-221, handbuilt-cad DRAWING-RULES 52)
    assert table['cols'][0][0] == ['A1', '100.0', '15.0', '⌀4.0 THRU']
    assert table['cols'][0][1] == ['A2', '10.0', '50.0', '⌀4.0 THRU']
    texts = [i[3] for i in render_sheets(d)[1].items if i[0] == 'tx']
    assert 'SIZE' in texts and texts.count('⌀4.0 THRU') >= 6


def test_long_hole_tables_flow_into_columns_and_tags_stay_apart():
    many = [_hole(4.0 + 4.0 * i, 4.0 + 6.0 * j, 2.0, cbore=[3.4, 1.0], rmax=1.7) for i in range(28) for j in range(3)]
    for i, h in enumerate(many):        # three sizes, each under the vent pattern limit
        h['dia'] = 2.0 + 0.2 * (i % 3)
    d = DrawingDocument.from_dict(_drawing('flow', holes=many, rounds=[]))
    parts = P._sheet_parts(d, d.sheets[1])
    (table,) = P._tables(d, d.sheets[1], parts)
    assert len(table['cols']) == 2 and sum(map(len, table['cols'])) == len(many)
    assert all(P.AREA[1] - 1.0 <= b[1] and b[2] <= P.AREA[2] + 2.0 for b in table['boxes'])
    assert abs(table['at'][1][0] - table['at'][0][0] - P.TABLE_W - table['size_w']) < 1e-6
    longest = max(line_width(r[3], 2.2) for rows in table['cols'] for r in rows)
    assert table['size_w'] >= longest + 3.0 - 1e-6           # the column is as wide as its longest callout
    assert not any('covers a view' in w for w in P.warnings(d))         # the view made room for both columns
    from sheet2d.font import text_width_mm
    boxes = [(x, y, x + text_width_mm(t, h), y + h) for t, x, y, h in P._tag_spots(table)]
    clash = [1 for i, a in enumerate(boxes) for b in boxes[:i] if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]
    assert not clash


def test_a_vent_pattern_is_one_callout():
    vent = [_hole(8.0 + 6.0 * i, 44.0 + 4.0 * j, 3.0) for i in range(14) for j in range(3)]
    doc = _drawing('vent', holes=vent + [_hole(100.0, 15.0, 6.6)])
    assert ['42X ⌀3.0 THRU', 'PLACES PER 3D MODEL'] in _callouts(doc)
    d = DrawingDocument.from_dict(doc)
    assert P._tables(d, d.sheets[1], P._sheet_parts(d, d.sheets[1])) == []
    assert [t for t in _ords(doc)['top.u'] if t.startswith('HOLE')] == ['HOLE 100.0']



def test_edge_breaks_and_tiny_radii_are_left_out():
    assert 'EDGE 19.8' not in _ords(_drawing('break', step_x=19.8))['top.u']      # beside the hole at 20
    assert 'EDGE 119.8' not in _ords(_drawing('end', step_x=119.8))['top.u']      # beside the end at 120
    what = {'slots': [], 'bosses': [], 'radii': [{'inside': False, 'r': r, 'at': [(0, 0)]} for r in (0.3, 2.0)]}
    assert [t for t, _p, _r in P.round_notes(what, 'mm', 1.0)] == ['R2.0 OUTSIDE']
    assert len(P.round_notes(what, 'mm', 5.0)) == 2


def test_rename_hide_and_restore_one_dimension():
    doc = _drawing('edit')
    doc = execute(doc, 'part_dimensions', {'id': 'pd_top', 'axis': 'u', 'at': 45.0, 'name': ' wall  a '})['document']
    doc = execute(doc, 'part_dimensions', {'id': 'pd_top', 'axis': 'u', 'at': 20.0, 'hidden': True})['document']
    assert _ords(doc)['top.u'][:2] == ['WALL A 45.0', 'HOLE/BOSS 60.0']
    doc = execute(doc, 'part_dimensions', {'id': 'pd_top', 'axis': 'u', 'at': 45.0, 'name': None})['document']
    doc = execute(doc, 'part_dimensions', {'id': 'pd_top', 'axis': 'u', 'at': 20.0, 'hidden': False})['document']
    assert _ords(doc)['top.u'][:2] == ['HOLE 20.0', 'EDGE 45.0']
    assert next(e for e in _sheet(doc)['elements'] if e['id'] == 'pd_top')['edits'] == []
    with pytest.raises(ValueError):
        execute(doc, 'part_dimensions', {'id': 'v_top', 'axis': 'u', 'at': 1.0})


def test_a_name_whose_edge_is_gone_is_flagged():
    doc = _drawing('gone')
    doc = execute(doc, 'part_dimensions', {'id': 'pd_top', 'axis': 'u', 'at': 45.0, 'name': 'WALL'})['document']
    later = _drawing('gone', step_x=50.0)       # the same views, drawn again from the changed model
    assert 'EDGE 50.0' in _ords(later)['top.u']
    assert 'EDGE 50.0' in _ords(doc)['top.u']   # the distance follows by itself
    assert _warnings(doc) == ['the dimension you named WALL at 45.0 is gone from the model']


def test_a_model_change_adds_new_callouts_and_keeps_deleted_ones_away():
    doc = _drawing('change')
    big = next(e['id'] for e in _sheet(doc)['elements'] if e['type'] == 'hole' and e['dia'] == 10.0)
    doc = execute(doc, 'delete_hole_callout', {'id': big})['document']
    _drawing('change', holes=HOLES + [_hole(30.0, 45.0, 5.0)])
    doc = execute(doc, 'part_dimensions', {'features': {'holes': HOLES + [_hole(30.0, 45.0, 5.0)], 'threads': []},
                                           'rounds': ROUNDS})['document']
    assert sorted(map(tuple, _callouts(doc))) == [('2X ⌀6.6 THRU',), ('⌀5.0 THRU',)]
    assert 'HOLE 30.0' in _ords(doc)['top.u']


def test_a_hole_no_view_shows_is_flagged_until_it_is_called_out():
    below = _hole(110.0, 50.0, 3.0, through=False, depth=4.0)
    doc = _drawing('below')
    doc = execute(doc, 'part_dimensions', {'features': {'holes': HOLES + [below], 'threads': []}, 'rounds': ROUNDS})['document']
    assert any(w.startswith('1 hole is not dimensioned') for w in _warnings(doc))
    doc = execute(doc, 'place_view', {'sheet': 'dims', 'id': 'v9', 'x': 250, 'y': 150, 'w': 60, 'h': 30})['document']
    doc = execute(doc, 'place_hole_callout', {'sheet': 'dims', 'id': 'mine', 'view': 'v9', 'x': 300, 'y': 200, 'ax': 280,
                                              'ay': 160, 'dia': 3.0, 'depth': 4.0})['document']
    assert not any('not dimensioned' in w for w in _warnings(doc))


def test_a_plain_block_gets_no_dimensions_sheet():
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': 'mm', 'source': 'fusion'})['document']
    for name in ('front', 'top', 'right'):
        key = register_view_geometry('pd-plain:' + name, {'name': name, 'extent': (0.0, 40.0, 0.0, 20.0), 'lines': _box(0, 0, 40, 20)})
        doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_' + name, 'x': 30, 'y': 90, 'w': 40, 'h': 20, 'geom': key})['document']
    out = execute(doc, 'part_dimensions', {'features': {'holes': [], 'threads': []}, 'rounds': []})
    assert out['result'] == {'sheet': None} and len(out['document']['sheets']) == 1


def test_first_angle_puts_the_top_view_below_and_the_views_stay_linked():
    views = {}
    for projection in ('third', 'first'):
        doc = _drawing(projection, projection=projection)
        views[projection] = {e['id']: e for e in _sheet(doc)['elements'] if e['type'] == 'view'}
    assert views['third']['d_top']['y'] > views['third']['d_front']['y']
    assert views['first']['d_top']['y'] < views['first']['d_front']['y']
    assert views['third']['d_top']['link'] == {'parent': 'd_front', 'side': 'top', 'linked': True}


def test_the_sheet_draws_and_survives_saving(tmp_path):
    doc = json.loads(json.dumps(_drawing('save')))
    out = execute(doc, 'export_pdf', {'path': str(tmp_path / 'p.pdf')})['result']
    assert out['pages'] == 2 if 'pages' in out else (tmp_path / 'p.pdf').stat().st_size > 1000


# --- the model side (feat.analyze, DRAWING-RULES 21a) ---------------------------------------------------------------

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


def test_holes_and_round_faces_come_from_the_model(tmp_path, monkeypatch):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    step = _plate_step(tmp_path)
    from sheet2d.features import hole_note
    from vieweng.features3d import model_features
    from vieweng.holes import round_faces_of
    notes = sorted(' / '.join(hole_note(h)) for h in model_features(step)['holes'])
    assert notes == ['⌀4.0 ↧ 5.0', '⌀6.6 THRU / ⌴ ⌀12.0 ↧ 3.0', '⌀6.6 THRU / ⌴ ⌀12.0 ↧ 3.0']
    faces = round_faces_of(step)
    assert len(faces) == 5 and all(f['concave'] and f['full'] for f in faces)


def test_slot_ends_in_two_walls_are_no_holes(tmp_path):
    pytest.importorskip('OCP')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from vieweng.holes import analyze

    def box(*a):
        return BRepPrimAPI_MakeBox(gp_Pnt(*a[:3]), gp_Pnt(*a[3:])).Shape()

    def cyl(x, y, r):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, -1.0), gp_Dir(0, 0, 1)), r, 50.0).Shape()
    shape = BRepAlgoAPI_Cut(box(0, 0, 0, 80, 40, 30), box(-1, -1, 2, 78, 41, 28)).Shape()     # two walls and a web
    slot = BRepAlgoAPI_Fuse(BRepAlgoAPI_Fuse(cyl(20, 20, 3), cyl(40, 20, 3)).Shape(), box(20, 17, -1, 40, 23, 49)).Shape()
    shape = BRepAlgoAPI_Cut(BRepAlgoAPI_Cut(shape, slot).Shape(), cyl(60, 20, 2)).Shape()
    assert [round(h['dia'], 2) for h in analyze(shape)] == [4.0]


def test_overall_sizes_are_the_far_ordinate_lines_on_a_new_drawing():
    """One dimensioning method per drawing (ADR-221): the far lines print plain, and sheet 1 leaves those sizes out."""
    old = _drawing('ov0')
    assert P.overall_given(DrawingDocument.from_dict(old)) == set()            # made before: parentheses stay
    doc = _drawing('ov1', overall=True)
    ords = _ords(doc)
    assert ords['front.v'][-1] == 'TOP 24.0'
    assert ords['top.u'][-1] == 'END 120.0' and ords['top.v'][-1] == 'END 60.0'
    assert P.overall_given(DrawingDocument.from_dict(doc)) == {'ad-w', 'ad-h', 'ad-d'}
    import generate_sheet
    placed = generate_sheet.place_overall_dims(doc, True)
    assert not [e for e in placed['sheets'][0]['elements'] if e.get('type') == 'dim']
    plain = generate_sheet.place_overall_dims(old, True)
    assert len([e for e in plain['sheets'][0]['elements'] if e.get('type') == 'dim']) == 3


def test_a_flat_face_with_no_size_is_listed():
    """handbuilt-cad DRAWING-RULES 50b (ADR-222): every flat face along X, Y or Z has an ordinate line or a dimension."""
    steps = [[0, 0.0], [0, 45.0], [0, 120.0], [1, 0.0], [1, 60.0], [2, 0.0], [2, 10.0], [2, 20.0]]
    args = {'features': {'holes': HOLES, 'threads': []}, 'rounds': ROUNDS}
    doc = execute(_drawing('steps'), 'part_dimensions', dict(args, steps=steps))['document']
    assert P.missing_sizes(DrawingDocument.from_dict(doc)) == []
    floor = execute(doc, 'part_dimensions', dict(args, steps=steps + [[2, 5.0]]))['document']       # a pocket floor
    assert P.missing_sizes(DrawingDocument.from_dict(floor)) == [(2, 5.0, 5.0)]
    said = [w for w in execute(floor, 'check', {})['result']['warnings'] if 'has no size' in w]
    assert said == ['a face 5.0 from the low Z side has no size: no view shows it with a solid line, so add a section or a '
                    'detail, or write its depth in a note, like 5.0 DEEP']
    hidden = execute(doc, 'part_dimensions', {'id': 'pd_front', 'axis': 'v', 'at': 10.0, 'hidden': True})['document']
    assert [m[:2] for m in P.missing_sizes(DrawingDocument.from_dict(hidden))] == [(2, 10.0)]        # its line was hidden
    assert P.missing_sizes(DrawingDocument.from_dict(_drawing('steps0'))) == []                       # model not read: silent


def test_a_face_with_no_size_names_the_view_that_shows_it():
    """ADR-234: the line says where the size goes, and a click selects that view."""
    from drawing_editor.session import Session
    steps = [[2, 0.0], [2, 10.0], [2, 20.0]]
    doc = execute(_drawing('where'), 'part_dimensions', {'features': {'holes': HOLES, 'threads': []}, 'rounds': ROUNDS,
                                                         'steps': steps})['document']
    doc = execute(doc, 'part_dimensions', {'id': 'pd_front', 'axis': 'v', 'at': 10.0, 'hidden': True})['document']
    # the right view's edge is longer, but the Dimensions sheet holds the sizes and its front view shows the step
    (text, sheet, view, size), = P.face_checks(DrawingDocument.from_dict(doc))
    assert size == {'id': 'pd_front', 'axis': 'v', 'at': [10.0]}
    assert (sheet['id'], view['id']) == ('dims', 'd_front') and 'dimension it in the front view on sheet 2' in text
    line, = [c for c in Session(doc).scene()['sheet_checks'] if 'has no size' in c['text']]
    assert (line['id'], line['kind']) == ('d_front', 'view')


def test_a_size_written_in_a_note_counts():
    """ADR-234 (handbuilt-cad DRAWING-RULES 50b: a note may give a size): the depth from a face that has its size."""
    def left(tag, steps, note):
        doc = execute(_drawing(tag), 'part_dimensions', {'features': {'holes': HOLES, 'threads': []}, 'rounds': ROUNDS,
                                                         'steps': steps})['document']
        doc = execute(doc, 'add_note', {'text': note})['document']
        return [m[1] for m in P.missing_sizes(DrawingDocument.from_dict(doc))]
    one = [[2, 0.0], [2, 10.0], [2, 13.0], [2, 20.0]]
    assert left('n1', one, 'POCKET 7.0 DEEP') == []                    # 20 - 13
    assert left('n2', one, 'pocket floor 3 mm thick') == []            # 13 - 10
    assert left('n3', one, 'POCKET 6.0 DEEP') == [13.0]                # another depth
    assert left('n4', one, 'BREAK EDGES 7.0 MAX') == [13.0]            # no depth
    assert left('n5', [[2, 0.0], [2, 10.0], [2, 17.0], [2, 20.0], [2, 7.0]], 'POCKET 3.0 DEEP') == [17.0, 7.0]   # which one?


def test_the_editors_checks_tab_lists_what_the_part_sheets_leave_open():
    from drawing_editor.session import Session
    steps = [[2, 0.0], [2, 5.0], [2, 10.0], [2, 20.0]]
    doc = execute(_drawing('tab'), 'part_dimensions', {'features': {'holes': HOLES, 'threads': []}, 'rounds': ROUNDS,
                                                       'steps': steps})['document']
    ses = Session(doc)
    assert ses.scene()['model_checks'] == []
    line = [c for c in ses.scene()['sheet_checks'] if 'has no size' in c['text']]
    assert [(c['sheet'], c['id']) for c in line] == [('dims', None)] and line[0]['text'].startswith('A face 5.0 from the low Z')
    assert ses.model_checks() == []                  # it only tells: Save to vault is not stopped by it


def _comb(tag, teeth=12):
    """A 200 x 60 x 24 plate with steps along X; the last four are 0.2 mm past another one, so they get no size by themselves."""
    xs = [10.0 + 11 * i for i in range(teeth)]
    xs += [x + 0.2 for x in xs[:4]]
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': 'mm', 'source': 'fusion'})['document']
    top = _box(0, 0, 200, 60) + [dict(LINE, pts=[(x, 0), (x, 50 if i < teeth else 40)]) for i, x in enumerate(xs)]
    for name, lines, w, h, at in (('front', _box(0, 0, 200, 24), 200, 24, (30, 90)), ('top', top, 200, 60, (30, 130)),
                                  ('right', _box(0, 0, 60, 24), 60, 24, (250, 90))):
        key = register_view_geometry('comb-%s:%s' % (tag, name), {'name': name, 'extent': (0.0, float(w), 0.0, float(h)), 'lines': lines})
        doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_' + name, 'x': at[0], 'y': at[1], 'w': w, 'h': h,
                                          'geom': key, 'label': name.upper()})['document']
    args = {'features': {'holes': [], 'threads': []}, 'rounds': [], 'steps': [[0, 0.0], [0, 200.0]] + [[0, x] for x in xs]}
    return execute(doc, 'part_dimensions', args)['document'], args


def test_one_click_adds_the_size_a_face_is_missing():
    """ADR-248: Add size in Checks gives the face its ordinate, one undo step; it stays when the model is read again and goes
    when the face does."""
    from drawing_editor.session import Session
    doc, args = _comb('click')
    ses = Session(doc)

    def lines():
        return [c for c in ses.scene()['sheet_checks'] if 'no size' in c['text']]
    line, = lines()
    size = line['size']
    assert line['text'].startswith('4 faces 10.2, 21.2, 32.2, 43.2 from the low X side have no size: dimension them in the top view')
    assert (size['id'], size['axis'], len(size['at'])) == ('pd_top', 'u', 4)
    ses.command('part_dimensions', dict(size, added=True))
    assert lines() == [] and {'EDGE 10.0', 'EDGE 10.2', 'EDGE 43.2'} <= set(_ords(ses.doc)['top.u'])
    again = execute(ses.doc, 'part_dimensions', args)['document']
    assert 'EDGE 10.2' in _ords(again)['top.u'] and _warnings(again) == _warnings(ses.doc)
    ses.command('part_dimensions', dict(size, at=size['at'][0], hidden=True))         # still the engineer's to hide, and to show again
    line, = lines()
    assert line['size']['at'] == size['at'][:1]
    ses.command('part_dimensions', dict(line['size'], added=True))
    assert lines() == []
    for _ in range(3):
        ses.command('undo')
    assert len(lines()[0]['size']['at']) == 4


def test_a_face_no_view_draws_has_no_size_to_add():
    doc, args = _comb('none')
    deep = execute(doc, 'part_dimensions', dict(args, steps=args['steps'] + [[2, 5.0]]))['document']
    rows = P.face_checks(DrawingDocument.from_dict(deep))
    assert [r[3] is None for r in rows] == [r[2] is None for r in rows] and rows[-1][3] is None
    two = execute(doc, 'part_dimensions', dict(args, steps=args['steps'] + [[2, 5.0], [2, 7.5]]))['document']
    assert P.face_checks(DrawingDocument.from_dict(two))[-1][0].startswith('2 faces 0.0, 2.5 from the low Z side have no size: no view shows them')


def test_a_line_a_hair_off_its_face_still_gives_the_faces_size():
    """ADR-249: the view engine can draw a face's edge aslant by hundredths of a mm; it lost its size, or printed one that was off."""
    front = [dict(LINE, pts=[a, b]) for a, b in (((0, 0), (120, 0)), ((120, 0), (120, 24)), ((120, 24), (45, 24)), ((44.98, 24), (45.0, 10)),
                                                ((45, 10), (0, 10)), ((0, 10), (0, 0)), ((80.0, 0), (80.0, 0.05)), ((60.0, 0), (60.4, 24)))]
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': 'mm', 'source': 'fusion'})['document']
    for name, lines, w, h, at in (('front', front, 120, 24, (30, 90)), ('top', _box(0, 0, 120, 60), 120, 60, (30, 130)),
                                  ('right', _box(0, 0, 60, 24), 60, 24, (250, 90))):
        key = register_view_geometry('hair:' + name, {'name': name, 'extent': (0.0, float(w), 0.0, float(h)), 'lines': lines})
        doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_' + name, 'x': at[0], 'y': at[1], 'w': w, 'h': h,
                                          'geom': key, 'label': name.upper()})['document']
    steps = [[0, 0.0], [0, 45.0], [0, 120.0], [2, 0.0], [2, 10.0], [2, 24.0]]
    doc = execute(doc, 'part_dimensions', {'features': {'holes': [], 'threads': []}, 'rounds': [], 'steps': steps})['document']
    d = DrawingDocument.from_dict(doc)
    rows = P.ordinates(P._sheet_parts(d, next(s for s in d.sheets if s['id'] == 'dims')))[('pd_front', 'u')]
    assert [m['at'] for m in rows] == [0.0, 45.0, 120.0]        # the model's own place; no scrap at 80, no slope at 60
    assert P.missing_sizes(d) == []


def test_a_bore_open_on_one_side_gets_its_center_and_radius():
    """A clamp's R15 bore had no center to measure to, and one open less than 160 degrees not even a radius (ADR-253)."""
    def look(a0, a1, r=15.0, **face):
        lines = _box(0, 0, 60, 50) + [{'kind': 'arc', 'c': (32.0, 24.0), 'r': r, 'a0': math.radians(a), 'a1': math.radians(b), 'style': 'vis'}
                                      for a, b in ((a0, 100), (100, a1))]
        geom = {'name': 'top', 'extent': (0.0, 60.0, 0.0, 50.0), 'lines': lines}
        facts = {'holes': [], 'groups': [], 'sides': ([], []), 'rounds': [[32.0, 24.0, r, face.get('inside', True), False]]}
        got = P.shown(geom, facts)
        return got['centers'], [(g['inside'], g['r']) for g in got['radii']]
    assert look(-30, 290) == ([(32.0, 24.0)], [(True, 15.0)])
    assert look(20, 160) == ([], [(True, 15.0)])                    # a corner or a shallow scoop: the radius alone
    assert look(-30, 290, r=1.0)[0] == [] == look(-30, 290, inside=False)[0]


def test_a_bore_that_a_face_cuts_far_open_gets_its_center_and_a_rounded_corner_does_not():
    """An R15 bore through the side of a block, its center outside the part and 141 degrees left, had a radius and no place (ADR-257)."""
    def look(c, a0, a1, *segs, cut=None):
        turns = ((a0, cut), (cut, a1)) if cut else ((a0, a1),)
        lines = [{'kind': 'arc', 'c': c, 'r': 15.0, 'a0': math.radians(a), 'a1': math.radians(b), 'style': 'vis'} for a, b in turns]
        lines += [dict(LINE, pts=list(s)) for s in segs]
        geom = {'name': 'top', 'extent': (0.0, 90.0, 0.0, 50.0), 'lines': lines}
        return P.shown(geom, {'holes': [], 'groups': [], 'sides': ([], []), 'rounds': [[c[0], c[1], 15.0, True, False]]})['centers']
    h = math.sqrt(15.0 ** 2 - 5.0 ** 2)
    side = [((90, 0), (90, 25 - h)), ((90, 25 + h), (90, 50))]
    a = math.degrees(math.atan2(h, -5.0))
    assert look((95.0, 25.0), a, 360 - a, *side) == [(95.0, 25.0)] == look((95.0, 25.0), a, 360 - a, *side, cut=200)
    # a corner of 90 degrees runs smoothly into its two walls: they give its place
    assert look((20.0, 20.0), 180, 270, ((5, 40), (5, 20)), ((20, 5), (60, 5))) == []


def test_a_long_line_may_be_off_its_face_by_more_than_a_short_one():
    """ADR-249: a straight wall of a real plate, 22.8 mm long, was drawn 0.03 mm off at one end and lost its size."""
    assert P.on_face(68.3, 68.27, 22.8, 68.27) and P.on_face(10.05, 10.0, 22.8, 10.0)
    assert not P.on_face(10.05, 10.0, 2.0, 10.0) and not P.on_face(10.1, 10.0, 100.0, 10.0)


def test_a_slots_note_gives_its_walls_and_a_flat_that_meets_a_round_has_a_size():
    """ADR-249: the walls of a slot were listed as faces with no size; a wall that ends in a rounded corner of a boss got none."""
    args = {'features': {'holes': HOLES, 'threads': []}, 'rounds': ROUNDS}
    doc = _drawing('walls')
    slot = P.ordinates(P._sheet_parts(DrawingDocument.from_dict(doc), DrawingDocument.from_dict(doc).sheets[1]))
    assert slot
    walls = [[1, SLOT['a'][1] - 3.0], [1, SLOT['a'][1] + 3.0]]
    doc = execute(doc, 'part_dimensions', dict(args, steps=[[1, 0.0], [1, 60.0]] + walls))['document']
    assert P.missing_sizes(DrawingDocument.from_dict(doc)) == []
    # the boss's side at x = 51 is no edge until the model has a flat face there
    geom = {'extent': (0.0, 120.0, 0.0, 24.0)}
    seg, sides = [((51.0, 0.0), (51.0, 24.0))], ([51.0], [])
    assert P._edge_positions(geom, seg, [], sides) == ([], []) and P._edge_positions(geom, seg, [], sides, ([51.0], [])) == ([(51.0, 24.0)], [])


def test_a_size_is_rounded_once_and_a_half_goes_up():
    """handbuilt-cad DRAWING-RULES 50a (template a090e62fb127, ADR-282): the same half never went the same way twice."""
    from sheet2d.annotate import dim_text
    from sheet2d.features import num
    from sheet2d.units import from_mm, shown_units
    mm, inch = shown_units({'units': 'mm'}), shown_units({'units': 'in'})
    # no exact number in the model: the normal places
    assert [num(v, mm) for v in (50.15004, 15.05004, 12.25004, 143.04712)] == ['50.2', '15.1', '12.3', '143.0']
    assert [num(v * 25.4, inch) for v in (6.77504, 1.00503, 6.77404)] == ['6.78', '1.01', '6.77']
    # an exact one prints whole, a 64th with 4 places and its half going up (ADR-295)
    assert [num(v, mm) for v in (50.15, 143.047, 10, 22.5)] == ['50.15', '143.047', '10.0', '22.5']
    assert [num(v * 25.4, inch) for v in (6.775, .125, 9 / 32, 1 / 64, 3 / 32, 1)] == ['6.775', '.125', '.2813', '.0156', '.0938', '1.00']
    assert num(6.77499997 * 25.4, inch) == '6.775'                  # a CAD kernel's 6.775
    assert num(3 / 16 * 25.4, mm) == '4.76' and num(5.41, inch) == '.213'       # exact in the other unit: that row of the block
    assert dim_text(from_mm(50.15, 'mm'), None, decimals=1) == '50.2'


def test_a_size_prints_the_decimals_typed_in_fusion():
    from sheet2d.features import num
    from sheet2d.units import primary_decimals, shown_units
    typed = [[2.15, 'mm', 3, 'dia'], [31.39157, 'mm', 2, ''], [25.4, 'in', 3, ''], [10.0, 'mm', 0, ''], [7.14375, 'in', 5, ''], [40.0, 'mm', 2, ''],
             [40.0, 'mm', 3, '']]
    typed = [r + [{}] * (r[3] == '') for r in typed]

    def at(_place):         # the feature it was typed on
        return True
    mm, inch = shown_units({'units': 'mm', 'typed_sizes': typed}), shown_units({'units': 'in', 'typed_sizes': typed})
    assert [num(v, mm, kind=k, where=at) for v, k in ((2.15, 'dia'), (31.39157, None), (10.0, None), (40.0, None))] == ['2.150', '31.39', '10.0', '40.00']       # typed two ways: the fewest
    assert [num(v * 25.4, inch, where=at) for v in (1.0, .28125)] == ['1.000', '.28125']
    assert num(25.4, mm, where=at) == '25.40'                                 # typed 1.000 in: the same row of the metric block
    assert [primary_decimals(40.0, mm, n, where=at) for n in (0, 2, 3, 5)] == [2, 2, 3, 5]     # the engineer adds to the fewest, and never takes away (ADR-326)
    assert primary_decimals(2.15, mm, 1, 'dia') == 3
