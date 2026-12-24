"""The blank and bend list worked out from the bent model (ADR-268, handbuilt-cad DRAWING-RULES 81, 83, 86a)."""
import pytest

from sheet2d import sheetmetal as SM
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from vieweng.unfold import UnfoldError, unfold, unfold_step

import bent_parts as B


def _size(got):
    pts = [p for lp in got['loops'] if lp['outer'] for e in lp['edges'] for p in (e['a'], e['b'])]
    return sorted(max(p[k] for p in pts) - min(p[k] for p in pts) for k in (0, 1))


def _step(tmp_path, shape, name='part.step'):
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    out = STEPControl_Writer()
    out.Transfer(shape, STEPControl_AsIs)
    path = str(tmp_path / name)
    out.Write(path)
    return path


def _facts(flat=None, **more):
    return dict({'component': 'P', 'material': 'Steel', 'rule': 'Steel', 'k': B.K, 'radius': B.R, 'radii': [B.R], 'thickness': B.T, 'flat': flat}, **more)


def _drawing(tmp_path, shape, flat=None, answers=(('cut', 'laser'),)):
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': 'mm', 'source': 'fusion'})['document']
    doc = execute(doc, 'sheet_metal', {'facts': _facts(flat), 'step': _step(tmp_path, shape)})['document']
    for key, value in answers:
        doc = execute(doc, 'sheet_metal', {'key': key, 'value': value})['document']
    return doc


def test_an_l_unfolds_to_its_legs_and_one_bend_allowance():
    got = unfold(B.strip([30, 90, 20]), B.K)
    assert _size(got) == pytest.approx([40.0, 50.0 + B.ba(90)], abs=.01)
    bend, = got['bends']
    assert bend['angle'] == pytest.approx(90) and bend['r'] == pytest.approx(B.R) and got['radii'] == pytest.approx([B.R])


def test_a_z_has_one_bend_each_way_and_a_hem_folds_flat():
    z = unfold(B.strip([30, 90, 20, -90, 25]), B.K)
    assert _size(z) == pytest.approx([40.0, 75.0 + 2 * B.ba(90)], abs=.01)
    assert sorted(b['up'] for b in z['bends']) == [False, True]
    hem = unfold(B.strip([30, 180, 12]), B.K)
    assert _size(hem) == pytest.approx([40.0, 42.0 + B.ba(180)], abs=.01)


def test_a_tray_keeps_its_holes_a_notched_bend_and_a_slanted_flange():
    got = unfold(B.tray(), B.K)
    assert sum(not lp['outer'] for lp in got['loops']) == 3
    slanted = [b for b in got['bends'] if abs((b['p1'][0] - b['p0'][0]) * (b['p1'][1] - b['p0'][1])) > 1.0]
    assert len(slanted) == 1 and slanted[0]['angle'] == pytest.approx(60.0)
    assert sorted(b['up'] for b in got['bends']) == [False, True, True]


def test_a_sharp_corner_says_why_it_cannot_be_laid_flat(tmp_path):
    sharp = B.join(B.box(0, 0, 0, 40, 40, B.T), B.box(0, 0, 0, B.T, 40, 30))
    with pytest.raises(UnfoldError):
        unfold(sharp, B.K)
    why = unfold_step(_step(tmp_path, sharp), B.K)['error']
    doc = _drawing(tmp_path, sharp)
    stop, = SM.release_problems(doc['properties'])
    assert why in stop and 'Create Flat Pattern' in stop and SM.summary(doc['properties'])['no_flat'] == why


def test_a_part_with_no_flat_pattern_gets_its_sheet_from_the_bent_model(tmp_path):
    doc = _drawing(tmp_path, B.tray())
    assert len(doc['sheets']) == 2 and SM.summary(doc['properties'])['flat']
    st = SM.state(doc['properties'])
    assert st['from_model'] and not SM.differences(st) and not any('no flat pattern' in p for p in SM.release_problems(doc['properties']))
    assert not SM.needs_unfolding(doc['properties'])
    assert not any('by hand' in w for w in SM.warnings(doc['properties']))


def test_a_slanted_bend_line_is_placed_by_both_ends_but_not_on_an_older_drawing(tmp_path):
    from sheet2d.render import render_sheets
    from sheet2d.features import num
    doc = DrawingDocument.from_dict(_drawing(tmp_path, B.tray()))
    b, = [b for b in SM.state(doc.properties)['bends'] if b['skew']]
    ends = {'%.1f %s %s' % (round(v, 9), b['id'], e) for p, e in ((b['p0'], 'LEFT'), (b['p1'], 'RIGHT')) for v in p}
    before = {num(v, 'mm') for p in (b['p0'], b['p1']) for v in p}

    def printed():
        return {it[3] for it in render_sheets(doc)[1].items if it[0] == 'tx'}
    assert ends <= printed()
    del doc.properties[SM.KEY]['bend_names']          # last issued before ADR-273
    assert before <= printed() and not ends & printed() and '0,0' in printed()
    del doc.properties[SM.KEY]['bend_ends']           # last issued before ADR-266
    assert not before <= printed()


def test_each_bend_prints_its_own_radius():
    facts = _facts({'loops': unfold(B.strip([30, 90, 20, 90, 30]), B.K)['loops'],
                    'bends': [dict(b, r=r) for b, r in zip(unfold(B.strip([30, 90, 20, 90, 30]), B.K)['bends'], (2.0, 5.0))]}, radii=[2.0, 5.0])
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': 'mm', 'source': 'fusion'})['document']
    doc = execute(doc, 'sheet_metal', {'facts': facts})['document']
    st = SM.state(doc['properties'])
    assert [SM.bend_radius(st, b) for b in st['bends']] == [2.0, 5.0] and not SM.mixed_radii(st)
    assert 'INSIDE RADII PER BEND TABLE.' in str(SM.part_notes(doc['properties'])) + str(SM.flat_notes(doc['properties']))


def test_fusions_flat_pattern_is_held_against_the_bent_model(tmp_path):
    part = B.cut(B.strip([30, 90, 20]), B.drill(10, 20, 3, -1, 5))
    good = unfold(part, B.K)
    same = _drawing(tmp_path, part, {'loops': good['loops'], 'bends': good['bends']})
    assert SM.differences(SM.state(same['properties'])) == []
    turned = [dict(b, up=not b['up']) for b in good['bends']]           # Fusion shows the other face
    assert SM.differences(SM.state(_drawing(tmp_path, part, {'loops': good['loops'], 'bends': turned})['properties'])) == []
    stale = unfold(B.strip([30, 60, 25]), B.K)
    doc = _drawing(tmp_path, part, {'loops': stale['loops'], 'bends': stale['bends']})
    said = ' '.join(SM.warnings(doc['properties']))
    assert 'its blank is' in said and 'cutouts' in said and '60' in said


def test_the_sheet_says_which_side_it_shows(tmp_path):
    from test_press_in_parts import _over
    from sheet2d.render import render_sheets
    part = B.cut(B.strip([30, 90, 20]), B.drill(10, 20, 3, -1, 5))
    good = {k: unfold(part, B.K)[k] for k in ('loops', 'bends')}

    def printed(flat):
        doc = DrawingDocument.from_dict(_drawing(tmp_path, part, flat))
        return ' '.join(' '.join(str(it[3]) for it in render_sheets(doc)[1].items if it[0] == 'tx').split())
    for flat, says in ((None, 'SAME SIDE AS'), (good, 'SAME SIDE AS'), (_over(good), 'OPPOSITE SIDE TO')):
        text = printed(flat)
        assert '(%s TOP VIEW)' % says in text and 'FORMED DIMENSIONS ON SHEET 1 GOVERN' in text


def _flat_sheet(doc):
    from sheet2d.render import render_sheets
    doc = DrawingDocument.from_dict(doc)
    return ' '.join(' '.join(str(it[3]) for it in render_sheets(doc)[-1].items if it[0] == 'tx').split())


def test_a_slanted_flange_says_where_zero_is_and_names_every_bend_location(tmp_path):
    """handbuilt-cad DRAWING-RULES 50a, 81, 83 (template 2213469b104b, ADR-273); the same numbers as its own test."""
    doc = _drawing(tmp_path, B.tray())
    text = _flat_sheet(doc)
    for want in ('0,0 (OFF PART)', 'TO ZERO ON METAL USE THE CORNER AT X 22.1, Y 0.0.', '20.0 B1', '27.0 B2', '113.0 B3 LEFT',
                 '143.0 B3 RIGHT', '110.0 B3 LEFT', '80.0 B3 RIGHT', 'B3 LINE RUNS (45\u00b0) FROM HORIZONTAL; ITS END LOCATIONS GOVERN.',
                 '3X \u23006.0 THRU', 'R2.00', '4.08', '2.92'):
        assert want in text, want
    plain = _flat_sheet(_drawing(tmp_path, B.strip([30, 90, 60, 90, 30])))
    assert '0,0' in plain and not any(w in plain for w in ('OFF PART', 'ZERO ON METAL', 'FROM HORIZONTAL'))


def test_the_note_and_the_title_name_the_sheets(tmp_path):
    doc = _drawing(tmp_path, B.tray())
    flat = doc['sheets'].pop()
    doc['sheets'] += [{'id': 'd', 'name': 'Dimensions', 'size': 'B', 'elements': [
        {'id': 't', 'type': 'view', 'name': 'top', 'x': 50, 'y': 100, 'w': 60, 'h': 40}, {'id': 'p', 'type': 'part_dims'}]}, flat]
    text = _flat_sheet(doc)
    assert 'FORMED DIMENSIONS ON SHEET 2 GOVERN' in text and '(SAME SIDE AS TOP VIEW, SHEET 2)' in text
    doc['sheets'][0]['elements'].append({'id': 'h', 'type': 'hole', 'x': 60, 'y': 200, 'ax': 50, 'ay': 190, 'dia': 5})
    assert 'FORMED DIMENSIONS ON SHEETS 1 AND 2 GOVERN' in _flat_sheet(doc)


def _sharp(tmp_path, bends=True):
    """A bent part with a sharp corner, which cannot be laid flat, and the flat pattern Fusion has for it: nobody can tell its side."""
    sharp = B.join(B.box(0, 0, 0, 40, 40, B.T), B.box(0, 0, 0, B.T, 40, 30))
    got = unfold(B.cut(B.strip([30, 90, 20]), B.drill(10, 20, 5.41 / 2, -1, 5)), B.K)
    flat = {'loops': got['loops'], 'bends': [dict(b, up=b['up'] if bends else None) for b in got['bends']]}
    doc = _drawing(tmp_path, sharp, flat)
    doc['sheets'][0]['elements'] = [{'id': 't', 'type': 'view', 'name': 'top', 'x': 50, 'y': 100, 'w': 60, 'h': 40}]
    return doc, flat, sharp


def _say(doc, side):
    return execute(doc, 'sheet_metal', {'key': 'flat_side', 'value': side})['document']


def test_a_side_nobody_can_tell_is_never_printed_as_known(tmp_path):
    """handbuilt-cad DRAWING-RULES 80, 83, 86b (template 8fd1bf9a4fb3, ADR-274)."""
    doc = execute(_sharp(tmp_path)[0], 'sheet_metal', {'hardware': {'d': 5.41, 'pn': 'S-M4-1ZI', 'side': 'near'}})['document']
    dashes = ('THE SIDE OF THE PART SHOWN HERE IS NOT CONFIRMED; THE FORMED VIEWS ON SHEET 1 GOVERN.',
              'DIRECTIONS NOT CONFIRMED. BEND AS SHOWN ON SHEET 1.', 'SIDE NOT CONFIRMED. ASK BEFORE PRESSING IN.', 'B1 - 90\u00b0')
    known = ('TOP VIEW', 'TOWARD VIEWER', ' UP ', ' DOWN ', ' NEAR ', ' FAR ')
    for doc in (doc, _say(doc, 'unknown')):
        text = _flat_sheet(doc)
        assert all(w in text for w in dashes) and not any(w in text for w in known)
        assert any('which side the flat pattern shows is not known' in w for w in SM.warnings(doc['properties']))
    assert SM.release_problems(doc['properties']) == []                   # said, not guessed: the sheet sends the shop to ask
    for side, title in (('same', 'SAME SIDE AS TOP VIEW, SHEET 1'), ('opposite', 'OPPOSITE SIDE TO TOP VIEW, SHEET 1')):
        said = _say(doc, side)
        text = _flat_sheet(said)
        assert title in text and 'B1 UP 90\u00b0' in text and ' NEAR ' in text and 'NOT CONFIRMED' not in text
        assert not SM.warnings(said['properties'])


def test_the_side_is_asked_only_when_it_cannot_be_told_and_again_for_a_changed_model(tmp_path):
    doc, flat, sharp = _sharp(tmp_path)
    assert SM.summary(doc['properties'])['open'] == 'flat_side' and 'which side' in SM.release_problems(doc['properties'])[0]
    doc = _say(doc, 'opposite')
    assert SM.summary(doc['properties'])['open'] is None and SM.release_problems(doc['properties']) == []
    again = {'facts': _facts(flat), 'step': _step(tmp_path, sharp, 'moved.step')}
    assert SM.summary(execute(doc, 'sheet_metal', again)['document']['properties'])['open'] is None
    assert SM.summary(execute(doc, 'sheet_metal', dict(again, unfold_again=True))['document']['properties'])['open'] == 'flat_side'
    told = _drawing(tmp_path, B.tray())
    assert 'flat_side' not in [q['key'] for q in SM.summary(told['properties'])['questions']]


def test_a_bend_with_no_direction_prints_none(tmp_path):
    from sheet2d.flatsheet import direction_lines
    doc = _say(_sharp(tmp_path, bends=False)[0], 'same')
    text = _flat_sheet(doc)
    assert 'B1 - 90\u00b0' in text and 'DIRECTIONS NOT CONFIRMED. BEND AS SHOWN ON SHEET 1.' in text and 'SAME SIDE AS' in text
    assert any('no direction for B1' in w for w in SM.warnings(doc['properties']))
    st = dict(SM.state(doc['properties']), bends=[{'id': 'B1', 'dir': 'UP'}, {'id': 'B2', 'dir': None}])
    assert direction_lines(st) == ['UP = TOWARD VIEWER.', '- = NOT CONFIRMED. BEND AS SHOWN ON SHEET 1.']


def test_sheet_metal_prints_the_places_of_the_other_drawings():
    from sheet2d.features import num
    from sheet2d.units import primary_decimals, shown_units
    metal, before = ({'units': 'mm', 'sheet_metal': d} for d in ({'bend_names': True}, {}))
    assert [num(17.0, shown_units(p)) for p in (metal, before, {'units': 'mm'})] == ['17.0', '17.0', '17.0']
    assert [num(31.39, shown_units(p)) for p in (metal, before)] == ['31.4', '31.39']         # as issued, till it is changed
    assert primary_decimals(31.39, shown_units(metal)) == 1 and primary_decimals(31.39, shown_units(before)) == 2
    assert [num(25.4, shown_units({'units': 'in', 'sheet_metal': d})) for d in ({'bend_names': True}, {})] == ['1.00', '1.000']


def test_a_size_added_by_hand_prints_as_the_drawings_own_on_metric_sheet_metal():
    """Sixth look in work Fusion, 2026-12-24: Smart dimension printed 75.0 and R3.0 beside the drawing's own 75.00 (ADR-273); now 1 place on both (ADR-282)."""
    from sheet2d.render import value_text
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc['sheets'][0]['scale'] = '1:1'
    drawing = DrawingDocument.from_dict(doc)
    el = {'type': 'dim', 'x1': 0, 'y1': 0, 'x2': 75.04, 'y2': 0}
    for metal, says in (({'bend_names': True}, '75.0'), ({}, '75.04')):
        drawing.properties.update(units='mm', sheet_metal=metal)
        assert value_text(drawing, drawing.sheets[0], el) == says
        assert value_text(drawing, drawing.sheets[0], dict(el, measure='chamfer', leg=2.0)) == 'C2.0'


def test_the_title_stays_inside_the_frame_over_long_bend_names(tmp_path):
    from sheet2d.render import render_sheets
    from sheet2d.flatsheet import TITLE_TOP
    tall = B.join(B.plate([(0, 0), (120, 0), (120, 90), (90, 120), (0, 120)]), B.flange((120, 90), (90, 120), 20, 60))
    doc = DrawingDocument.from_dict(_drawing(tmp_path, tall))
    title, = [it for it in render_sheets(doc)[1].items if it[0] == 'tx' and it[3] == 'FLAT PATTERN']
    assert title[2] + 3.8 <= TITLE_TOP + .1


def test_a_notch_in_a_bend_line_does_not_make_the_flange_short():
    """The flange is measured where the bend line has metal: a notch across its middle is not a short flange (rule 86)."""
    part = B.cut(B.strip([30, 90, 20]), B.box(24, 15, -5, 20, 10, 30))
    got = unfold(part, B.K)
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': 'mm', 'source': 'fusion'})['document']
    doc = execute(doc, 'sheet_metal', {'facts': _facts({'loops': got['loops'], 'bends': got['bends']})})['document']
    assert not any('flange' in p['what'] for p in SM.state(doc['properties'])['problems'])


def test_no_leader_runs_through_the_flat_patterns_title(tmp_path):
    from drawing_editor.sheetchecks import drafting
    for shape in (B.tray(), B.strip([120, 90, 20]), B.cut(B.strip([30, 90, 20]), B.drill(10, 20, 3, -1, 5))):
        doc = DrawingDocument.from_dict(_drawing(tmp_path, shape))
        assert not [c['text'] for c in drafting(doc) if 'printed over' in c['text'] or 'through it' in c['text']]


def test_a_moved_hole_is_laid_flat_again_when_the_drawing_is_opened(tmp_path):
    """Seen in work Fusion, 2026-12-24: a moved hole changes no fact, so the flat pattern sheet kept the old place (ADR-269)."""
    import json
    from drawing_editor.session import Session
    from sheet2d.drawingfile import model_fingerprint, step_fingerprint
    from srdp_lifecycle import flow

    def part(x):
        return B.cut(B.strip([60, 90, 20]), B.drill(x, 20, 3, -1, 5))
    doc = _drawing(tmp_path, part(20), answers=(('cut', 'laser'), ('mode', 'override')))
    old = _step(tmp_path, part(20), 'old.step')
    folder = tmp_path / 'read'
    folder.mkdir()
    (folder / 'occurrences.json').write_text(json.dumps({'document': 'P', 'bodies': [], 'placements': [], 'sheet_metal': _facts()}))
    flow.write_work(str(folder), {'records': [{'is_root': True, 'has_children': False}]})

    def opened(doc, step):
        return Session(doc, step=step, path=str(folder / 'P.json'), work=flow.load_work(str(folder)), source={
            'step_name': 'old.step', 'step_sha256': step_fingerprint(old), 'model_sha256': model_fingerprint(old)})

    def hole(doc):
        c, = [e['c'] for lp in SM.state(doc['properties'])['flat']['loops'] if not lp['outer'] for e in lp['edges']]
        return c
    same = opened(doc, old)
    assert hole(same.doc) == pytest.approx(hole(doc))
    ses = opened(same.doc, _step(tmp_path, part(35), 'new.step'))
    assert ses.dirty and max(abs(a - b) for a, b in zip(hole(ses.doc), hole(doc))) == pytest.approx(15, abs=.01)
    assert 'mode' not in SM.data_of(ses.doc['properties'])['answers']         # a new model is asked about anew
    again = opened(ses.doc, str(tmp_path / 'new.step'))
    assert not again.dirty and hole(again.doc) == pytest.approx(hole(ses.doc))


def test_a_hole_with_its_own_tolerance_prints_one_more_place_on_the_flat_pattern(tmp_path):
    """Size and location, and nothing else but the bend table's numbers (handbuilt-cad DRAWING-RULES 50a, template e43f2790d8b6)."""
    part = B.cut(B.strip([60, 90, 40]), B.drill(12.34, 20, 3.0, -1, 5), B.drill(40, 12.34, 2.0, -1, 5))
    for units, plain, tight, other in (('mm', '\u23006.0 THRU', '\u23006.00 \u00b10.02 THRU', '\u23004.0 THRU'), ('in', '\u2300.24 THRU', '\u2300.236 THRU', '\u2300.16 THRU')):
        doc = _drawing(tmp_path, part)
        doc['properties']['units'] = units
        assert plain in _flat_sheet(doc) and other in _flat_sheet(doc)
        doc['sheets'][0]['elements'].append({'id': 'h', 'type': 'hole', 'x': 60, 'y': 200, 'ax': 50, 'ay': 190, 'feature': {'dia': 6.0, 'through': True},
                                             'tol': {'kind': 'pm', 'value': .02}})
        text = _flat_sheet(doc)
        assert tight in text and plain not in text and other in text


def test_two_flat_pattern_locations_that_print_alike_are_one_line():
    from sheet2d.flatsheet import _printed
    from sheet2d.units import shown_units
    st = {'units': shown_units({'units': 'in', 'sheet_metal': {'bend_names': True}}), 'named': True, 'tight': (), 'blank': {'holes': [{'c': (25.5, 0), 'd': 5.0}]}}
    assert _printed(st, [0.0, 25.4, 25.5, 50.8], 0) == ([0.0, 25.4, 50.8], ['.00', '1.00', '2.00'])
    assert _printed(dict(st, tight=(5.0,)), [0.0, 25.4, 25.5], 0)[1] == ['.00', '1.00', '1.004']
