"""Drafting practice on part drawings, stainless by default (handbuilt-cad template aeb2727eedfa; DRAWING-RULES 104, 109, ADR-263)."""
import math

import pytest

from drawing_editor.sheetchecks import drafting
from sheet2d import autodims, partdims
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.viewsheet import register_view_geometry
from test_part_dimensions import _drawing

LINE = {'kind': 'poly', 'style': 'vis'}
W, H = 120.0, 60.0
# the front view's 0,0 on the sheet
X0, Y0 = 60.0, 100.0
# an extension line runs down through the words under the view (rule 13a)
CAPTION = '"SCALE 1:1" has a line through it: put that size or leader on another side of the view'


def _poly(*pts):
    return [dict(LINE, pts=[a, b]) for a, b in zip(pts, pts[1:])]


def _front(more=()):
    """A 120 x 60 front view with a step (90, 60) - (90, 40) - (120, 40) and a 10 mm circle at (30, 30)."""
    return _poly((0, 0), (W, 0), (W, 40), (90, 40), (90, H), (0, H), (0, 0)) + [
        {'kind': 'circle', 'c': (30.0, 30.0), 'r': 5.0, 'style': 'vis'}] + list(more)


def _doc(tag, more=(), scale='1:1', kind=None):
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': 'mm', 'source': 'fusion'})['document']
    key = register_view_geometry('dp-%s:front' % tag, {'name': 'front', 'extent': (0.0, W, 0.0, H), 'lines': _front(more)})
    s = {'1:1': 1.0, '1:4': 0.25}[scale]
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v', 'x': X0, 'y': Y0, 'w': W * s, 'h': H * s, 'geom': key,
                                      'label': 'FRONT', 'scale': scale})['document']
    if kind:
        doc['sheets'][0]['elements'][0]['kind'] = kind
    return doc


def _dim(doc, p, q, at, ident='d1', s=1.0, **more):
    """A length dimension between two picks, all in the view's own mm."""
    def on(pt):
        return {'x': X0 + pt[0] * s, 'y': Y0 + pt[1] * s}
    got = execute(doc, 'smart_dimension', dict({'sheet': 's1', 'id': ident, 'picks': [on(p), on(q)], 'at': on(at)}, **more))
    return got['document']


def _note(doc, text, tip=None, at=(150.0, 30.0)):
    args = {'sheet': 's1', 'id': 'n1', 'x': X0 + at[0], 'y': Y0 + at[1], 'paras': [{'runs': [{'t': text}]}]}
    if tip:
        args.update(ax=X0 + tip[0], ay=Y0 + tip[1], view='v')
    return execute(doc, 'place_text_note', args)['document']


def _lines(doc):
    """What Checks says, but for the line that names the sizes nobody typed (ADR-331): no drawing here has typed ones."""
    return [c['text'] for c in drafting(DrawingDocument.from_dict(doc)) if not c['text'].startswith('The model does not say how many decimals')]


def test_a_good_dimension_is_not_listed():
    doc = _dim(_doc('good'), (0, 0), (W, 0), (60, -12))                     # the whole width, below
    doc = _dim(doc, (0, H), (90, H), (45, 72), 'd2')                        # the upper width, above
    assert _lines(doc) == []


# ---- rule 62: the side of the view
def test_a_size_on_the_far_side_or_across_the_part_names_the_better_side():
    line, = _lines(_dim(_doc('far'), (90, H), (W, 40), (105, -12)))         # the step at the top, given below
    assert line == 'Dimension 30 has an extension line along the edge it measures: start it at the end of that edge nearest the dimension'
    lines = _poly((10, 10), (110, 10)) + [{'kind': 'circle', 'c': (60.0, 45.0), 'r': 3.0, 'style': 'vis'}]
    line, caption = _lines(_dim(_doc('cross', lines), (30, 30), (60, 45), (45, -12)))
    assert caption == CAPTION
    assert line == 'Dimension 30 crosses more of its view than it has to: put it above the view'
    assert _lines(_dim(_doc('cross', lines), (30, 30), (60, 45), (45, 72))) == []


def test_a_far_side_size_with_nothing_to_cross_is_listed_too():
    doc = _doc('run')
    view = doc['sheets'][0]['elements'][0]
    pins = [{'kind': 'circle', 'c': (x, 50.0), 'r': 1.0, 'style': 'vis'} for x in (20.0, 60.0)]
    view['geom'] = register_view_geometry('dp-run2:front', {'name': 'front', 'extent': (0.0, W, 0.0, H), 'lines': _front(pins)})
    line, caption = _lines(_dim(doc, (20, 50), (60, 50), (40, -12)))
    assert caption == CAPTION
    assert line == 'Dimension 40 is on the far side from what it measures: put it above the view'
    assert _lines(_dim(doc, (20, 50), (60, 50), (40, 72))) == []


def test_a_size_between_two_edges_starts_at_their_near_ends():
    """Two edges clicked in their middle: the extension lines leave from the ends nearest the dimension, not along the edges."""
    doc = _dim(_doc('ends'), (0, 25), (W, 25), (60, -12))
    el = doc['sheets'][0]['elements'][-1]
    assert (el['y1'], el['y2']) == (Y0, Y0) and _lines(doc) == []
    doc = execute(doc, 'move_annotation', {'id': 'd1', 'x': X0 + 60, 'y': Y0 + 75})['document']
    el = doc['sheets'][0]['elements'][-1]
    assert (el['y1'], el['y2']) == (Y0 + H, Y0 + 40) and el['x2'] - el['x1'] == W
    assert max(el['y1'], el['y2']) + el['offset'] == pytest.approx(Y0 + 75)     # the line stays under the pointer


# ---- rules 48 and 49: pairs of sizes, text on the part
def test_a_longer_size_goes_outside_and_a_size_is_given_once():
    doc = _dim(_dim(_doc('order'), (0, H), (90, H), (45, 85)), (0, H), (30, 30), (15, 72), 'd2')
    assert _lines(doc) == []
    doc = _dim(_dim(_doc('order'), (0, H), (90, H), (45, 70)), (0, H), (30, 30), (15, 85), 'd2')
    assert _lines(doc) == ['Dimension 30 is outside the longer dimension 90: swap them']
    doc = _dim(_dim(_doc('twice'), (0, 0), (W, 0), (60, -12)), (0, 0), (W, 0), (60, -22), 'd2')
    assert _lines(doc) == ['Dimension 120 is already given in the front view on sheet 1: keep one']
    doc = execute(doc, 'set_dimension_tol', {'id': 'd2', 'tol': {'kind': 'ref'}})['document']      # a reference repeats it on purpose
    assert _lines(doc) == []


def test_two_sizes_that_cannot_be_told_apart_need_a_detail():
    step = _poly((0, 58), (88, 58))
    doc = _doc('near', step, '1:4')
    doc = _dim(doc, (0, 0), (0, H), (-40, 30), s=0.25)
    doc = _dim(doc, (W, 0), (88, 58), (160, 30), 'd2', s=0.25, orient='v')
    near = [t for t in _lines(doc) if 'too close to tell apart' in t]
    assert near == ['Dimension 58 and dimension 60 are too close to tell apart at this scale: show the small step in a detail']
    view = {'id': 'vd', 'type': 'view', 'kind': 'detail', 'parent': 'v', 'x': 250, 'y': 100, 'w': 40, 'h': 40,
            'detail': {'boundary': 'circle', 'cx': X0 + 11, 'cy': Y0 + 14.75, 'r': 4.0}}
    doc['sheets'][0]['elements'].append(view)
    assert not [t for t in _lines(doc) if 'too close to tell apart' in t]


def test_text_stays_off_the_part():
    line, = _lines(_note(_doc('on'), 'POLISH', at=(50.0, 35.0)))
    assert line == 'Note POLISH sits on the part in the front view: move its text off the view'
    assert _lines(_note(_doc('off'), 'POLISH', at=(100.0, 57.0))) == []      # in the notch beside the step
    assert _lines(_note(_doc('sec', kind='section'), 'POLISH', at=(50.0, 35.0))) == []


def test_automatic_callouts_keep_off_the_views():
    """The text of every callout SR Drawing places on the Dimensions sheet stands beside the views, not in an open face."""
    doc = _drawing('beside', step_x=119.0)
    d = DrawingDocument.from_dict(doc)
    sheet = next(s for s in d.sheets if s['id'] == 'dims')
    boxes = partdims._view_boxes(d, sheet)
    from sheet2d.layoutcheck import element_box
    text = [element_box(d, e) for e in sheet['elements'] if e['type'] == 'hole']
    for rows in partdims._callouts(d, sheet, partdims._sheet_parts(d, sheet)).values():
        text += [autodims._text_box([t], x, y, tip[0] <= x) for t, tip, (x, y), *_ in rows]
    assert len(text) == 4 and not [t for t in text for b in boxes if autodims._hits(t, b)]
    assert _lines(doc) == []


# ---- rules 50 and 53: the Dimensions sheet
def test_plain_sizes_do_not_mix_with_ordinates():
    doc = _drawing('mixed')
    view = next(e for s in doc['sheets'] if s['id'] == 'dims' for e in s['elements'] if e.get('id') == 'd_top')
    y = view['y'] + view['h']
    doc = execute(doc, 'smart_dimension', {'sheet': 'dims', 'picks': [{'x': view['x'], 'y': y}, {'x': view['x'] + view['w'], 'y': y}],
                                           'at': {'x': view['x'] + view['w'] / 2, 'y': y + 12}})['document']
    assert [t for t in _lines(doc) if 'ordinate' in t] == [
        'Dimension 120 is a plain dimension on a sheet of ordinates: give this size as an ordinate, one method per drawing (sheet 2)']


def test_a_slot_whose_place_was_hidden_is_listed():
    doc = _drawing('slot')
    assert _lines(doc) == []
    doc = execute(doc, 'part_dimensions', {'id': 'pd_top', 'axis': 'u', 'at': 92.0, 'hidden': True})['document']
    assert _lines(doc) == ['The slot 6 X 18 in the top view has no size to the center of each end: show its ordinates again (sheet 2)']


def test_a_slot_end_cut_into_two_faces_is_still_a_slot():
    half = math.pi / 2
    arcs = [{'c': (0.0, 0.0), 'r': 3.0, 'a0': half, 'a1': math.pi}, {'c': (0.0, 0.0), 'r': 3.0, 'a0': -math.pi, 'a1': -half},
            {'c': (12.0, 0.0), 'r': 3.0, 'a0': -half, 'a1': half}]
    joined = partdims._joined(arcs)
    assert sorted(round(a['a1'] - a['a0'], 6) for a in joined) == [round(math.pi, 6)] * 2
    (slot,), used = partdims._slots(joined, [((0, 3), (12, 3)), ((0, -3), (12, -3))])
    assert (slot['w'], slot['l']) == (6.0, 18.0) and used == {0, 1}
    ring = [{'c': (0.0, 0.0), 'r': 3.0, 'a0': 0.0, 'a1': math.pi}, {'c': (0.0, 0.0), 'r': 3.0, 'a0': math.pi, 'a1': 2 * math.pi}]
    assert len(partdims._joined(ring)) == 2


# ---- rules 63 and 72: leaders and angles
def test_a_leader_ends_on_what_its_text_names():
    big = [{'kind': 'circle', 'c': (60.0, 20.0), 'r': 8.0, 'style': 'vis'}]
    assert _lines(_note(_doc('lead', big), '\u230010.0 REAM', tip=(35, 30))) == []
    assert _lines(_note(_doc('lead', big), '\u230010.0 REAM', tip=(68, 20))) == [
        'Note \u230010.0 REAM ends on another size: end its leader on the \u230010.0 it names']
    line, = _lines(_note(_doc('lead', big), 'POLISH', tip=(110, 52)))        # in the notch, off the part
    assert line == 'Note POLISH points at nothing: end its leader on the feature it names'
    assert _lines(_note(_doc('lead', big), 'POLISH', tip=(45, 45))) == []    # on the open face


def test_text_keeps_clear_of_an_angle():
    doc = _doc('angle', _poly((90, 60), (120, 90)))
    doc['sheets'][0]['elements'].append({'id': 'a1', 'type': 'dim', 'measure': 'angle', 'cx': 230.0, 'cy': 60.0, 'tx': 245.0, 'ty': 65.0,
                                         'ends': [[230, 60, 260, 60], [230, 60, 250, 80]], 'bis': [1, 0.4], 'x1': 0, 'y1': 0, 'x2': 0, 'y2': 0})
    assert _lines(_note(doc, '5.0', at=(188.0, -30.0))) and 'too close to the angle' in _lines(_note(doc, '5.0', at=(188.0, -30.0)))[0]
    assert _lines(_note(doc, '5.0', at=(188.0, -60.0))) == []


# ---- rules 47 and 64: words
def test_a_snap_feature_needs_a_detail_and_no_size_over_the_bumps():
    doc = _note(_doc('snap'), 'SNAP TAB')
    assert _lines(doc) == ['"SNAP TAB" names a snap feature: add a detail of its face and a section of its profile']
    doc['sheets'][0]['elements'].append({'id': 'vd', 'type': 'view', 'kind': 'section', 'parent': 'v', 'x': 250, 'y': 100, 'w': 40, 'h': 40})
    assert _lines(doc) == []
    assert _lines(_note(_doc('bump'), '20.0 OVER BUMPS')) == ['"20.0 OVER BUMPS" gives a size over the bumps: size the bump itself in a detail']
    assert _lines(_note(_doc('word'), 'BUMPER SIDE')) == []


def test_sizes_left_to_the_model_need_a_note():
    doc = _doc('model')
    doc['properties']['tilted_holes'] = 2
    assert _lines(doc) == ['2 sizes are left to the 3D model: add a note that the 3D model defines every size not shown']
    assert _lines(_note(doc, 'THE 3D MODEL DEFINES EVERY SIZE NOT SHOWN')) == []


def _assembly(doc):
    return execute(doc, 'load_bom_components', {'components': [{'component_name': 'A', 'part_number': 'A', 'qty': 1}]})['document']


def test_an_assembly_is_looked_at_for_text_over_text_and_lines_through_it():
    """handbuilt-cad 75761c6f6eae: an assembly's report has rule 13a's lines too. Its sizes and leaders are not a part's."""
    doc = _assembly(_note(_doc('asm'), 'SNAP TAB'))
    assert _lines(doc) == []
    over = execute(doc, 'place_text_note', {'sheet': 's1', 'id': 'n2', 'x': X0 + 151, 'y': Y0 + 31, 'paras': [{'runs': [{'t': 'KEEP'}]}]})['document']
    assert _lines(over) == ['Note KEEP is printed over note SNAP TAB: move one of them, or draw the view larger']
    from sheet2d.draftcheck import _printed
    from sheet2d.render import render_sheets
    low, high = next(_printed(it)[1::2] for it in render_sheets(DrawingDocument.from_dict(doc))[0].items if it[0] == 'tx' and it[3] == 'SNAP TAB')
    row, y = doc['bom'][0]['key'], (low + high) / 2
    doc = execute(doc, 'place_balloon', {'sheet': 's1', 'id': 'b1', 'x': X0 + 200, 'y': y, 'ax': X0 + W - 5, 'ay': y, 'bom_key': row, 'view': 'v'})['document']
    line, = _lines(doc)
    assert line.startswith('Note SNAP TAB has a line through it: move the text or the leader clear')


def test_a_parts_list_with_text_too_large_for_its_columns_is_named():
    doc = execute(_assembly(_doc('asm-list')), 'place_bom', {'id': 'bom1', 'sheet': 's1', 'x1': 300, 'ytop': 230, 'max_height': 40, 'text_h': 3.2})['document']
    assert [t for t in _lines(doc) if t.startswith('The BOM table has a line through it') and t.endswith('make its text smaller')]


def test_a_broken_check_says_so(monkeypatch):
    doc = _doc('broken')
    from sheet2d import draftcheck
    monkeypatch.setattr(draftcheck, 'problems', lambda *a: 1 / 0)
    assert _lines(doc) == ['The drafting check did not run on this drawing (division by zero); report it']


# ---- rule 104: stainless by default
def test_a_fastener_in_another_finish_is_pointed_out():
    from drawing_editor.session import Session
    from srdp_lifecycle.hardware import other_finish
    screw = 'Socket Head Screw, M5 x 0.8, Steel'
    assert other_finish('SSH-M5-0.8 x 16 ALLOY-BO', screw, '') == 'ALLOY-BO'
    assert other_finish('NHX-1/4-20 ZN', 'Hex Nut, 1/4-20, Zinc-Plated Steel', '') == 'ZN'
    for pn, desc, mfr in (('SSH-M5-0.8 x 16 18-8 SS', screw, ''), ('SSH-M5-0.8 x 16 18-8 SS-BO', screw, ''), ('FHS-M5-12', 'Self-Clinching Stud', ''),
                          ('SSH-M5-0.8 x 16 ALLOY-BO', screw, '91290A242'), ('PRT-0036', 'Bracket', '')):
        assert other_finish(pn, desc, mfr) == ''
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    rows = [{'component_name': 'a', 'part_number': 'SSH-M5-0.8 x 16 18-8 SS', 'description': screw, 'qty': 2},
            {'component_name': 'b', 'part_number': 'NHX-M5-0.8 ZN', 'description': 'Hex Nut, M5 x 0.8, Zinc-Plated Steel', 'qty': 2}]
    doc = execute(doc, 'load_bom_components', {'components': rows})['document']
    line, = [c for c in Session(doc).scene()['sheet_checks'] if 'stainless' in c['text'].lower()]
    assert line['text'].startswith('BOM item 2 (ZN): not stainless.') and line['bom_key']


# ---- rule 19: no edge wording of ours, on assemblies and weldments either
def test_sr_drawing_writes_no_edge_note_itself():
    import os
    import re

    import sheet2d
    words = re.compile(r'DEBURR|BURRS|SHARP EDGE|BREAK (?:ALL |SHARP )?(?:EDGES?|CORNERS?)|CHAMFER ALL|ALL EDGES')
    folder = os.path.dirname(sheet2d.__file__)
    for name in os.listdir(folder):
        if name.endswith('.py'):
            with open(os.path.join(folder, name), encoding='utf-8') as f:
                assert not words.search(f.read()), name


# ---- an issued drawing keeps its callouts until its next issue (handbuilt-cad DRAWING-RULES 7a)


def _issued(tag):
    """A drawing saved before ADR-263: its slot callout stands on the plate."""
    from drawing_editor.session import Session
    doc = _drawing(tag, holes=[])
    doc['properties'].pop('callouts_beside')
    doc = execute(doc, 'new_rev', {'by': 'DG'})['document']
    return Session(doc)


def _own(doc):
    """Where the drawing's own slot and radius callouts stand."""
    d = DrawingDocument.from_dict(doc)
    return [partdims._callouts(d, s, partdims._sheet_parts(d, s)) for s in partdims.dims_sheets(d)]


def _on_view(doc):
    d, out = DrawingDocument.from_dict(doc), []
    for sheet in partdims.dims_sheets(d):
        views = partdims._view_boxes(d, sheet)
        for rows in partdims._callouts(d, sheet, partdims._sheet_parts(d, sheet)).values():
            out += [t for t, tip, (x, y), *_ in rows if any(autodims._hits(autodims._text_box([t], x, y, tip[0] <= x), v) for v in views)]
    return out


def test_an_issued_drawing_opens_as_it_was_and_changes_with_its_next_issue(tmp_path):
    from drawing_editor import docio
    ses = _issued('issued')
    was = _own(ses.doc)
    assert _on_view(ses.doc)                                                # the old placement, text on the part
    ses.command('set_sheet', {'sheet': 'dims'})
    ses._engine('approve_rev', {'rev': 'A', 'date': '2026-12-20'}, drawn=False)     # what sparkCAD's answer runs
    path = str(tmp_path / 'a.srdrawing')
    docio.save(ses.doc, path)
    again = docio.load(path)
    again = again[0] if isinstance(again, tuple) else again
    assert _own(ses.doc) == was == _own(again)                              # opened, approved, saved, opened: nothing moved
    ses.command('new_rev', {'by': 'DG', 'desc': 'LONGER'})
    assert not _on_view(ses.doc) and _own(ses.doc) != was
    ses.command('undo')
    assert _own(ses.doc) == was


def test_the_save_that_starts_rev_a_moves_no_callout():
    ses = _issued('first')
    ses.doc['revlog'], ses.doc['properties']['rev'], ses.doc['properties']['drawn'] = [], '', 'DG'
    was = _own(ses.doc)
    ses.initials = lambda: 'DG'
    ses._first_rev()
    assert ses.doc['revlog'] and _own(ses.doc) == was


def test_new_views_from_a_changed_model_take_the_current_placement():
    ses = _issued('newmodel')
    from test_part_dimensions import ROUNDS
    doc = execute(ses.doc, 'part_dimensions', {'features': {'holes': [], 'threads': []}, 'rounds': ROUNDS})['document']
    assert partdims.beside(DrawingDocument.from_dict(doc)) and not _on_view(doc)


# ---- rule 13a: text over text, a line through a text (template feccabf6836b, ADR-267)
def _two_notes(tag, at, tip=None):
    doc = _note(_doc(tag), 'POLISH THIS FACE', at=(150.0, 30.0))
    args = {'sheet': 's1', 'id': 'n2', 'x': X0 + at[0], 'y': Y0 + at[1], 'paras': [{'runs': [{'t': 'MASK BEFORE PAINT'}]}]}
    if tip:
        args.update(ax=X0 + tip[0], ay=Y0 + tip[1], view='v')
    return execute(doc, 'place_text_note', args)['document']


def test_text_over_text_is_listed_once():
    line, = _lines(_two_notes('over', (155.0, 31.0)))
    assert line == 'Note MASK BEFORE PAINT is printed over note POLISH THIS FACE: move one of them, or draw the view larger'
    assert _lines(_two_notes('beside', (150.0, 45.0))) == []


def test_a_leader_through_a_text_is_listed():
    line, = _lines(_two_notes('through', (215.0, 28.0), tip=(W, 29.0)))
    assert line == 'Note POLISH THIS FACE has a line through it: move the text or the leader clear, or draw the view larger'


def test_a_boxed_or_broken_line_value_is_no_overlap():
    doc = _dim(_doc('basic'), (0, H), (90, H), (45, 72))
    doc = execute(doc, 'set_dimension_tol', {'id': 'd1', 'tol': {'kind': 'basic'}})['document']
    assert _lines(doc) == []


def test_a_flat_of_a_faceted_curve_is_no_chamfer():
    """Rule 19: a rounded corner drawn as short flats (a scan or an import) gets no chamfer note; one real corner cut does."""
    from sheet2d.anchors import snap_index
    from sheet2d.features import chamfer

    def notes(n, r=6.0):
        arc = [(W - r + r * math.sin(math.pi / 2 * i / n), r - r * math.cos(math.pi / 2 * i / n)) for i in range(n + 1)]
        pts = [(0, 0)] + arc + [(W, H), (0, H), (0, 0)]
        idx = snap_index({'name': 'front', 'extent': (0.0, W, 0.0, H), 'lines': _poly(*pts)})
        return [c['text'] for c in (chamfer(idx, e) for e in idx.edges) if c]
    assert notes(1) == ['C6.0'] and not any(notes(n) for n in (2, 3, 4, 8, 16))
