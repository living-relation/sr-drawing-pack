"""The formed views of a bent part leave its holes to the flat pattern sheet and give every size bending makes (ADR-304,
handbuilt-cad DRAWING-RULES 80, 81)."""
import pytest

pytest.importorskip('OCP')
pytest.importorskip('vtk')
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import bent_parts as B  # noqa: E402
import generate_sheet  # noqa: E402
from drawing_editor.sheetchecks import drafting  # noqa: E402
from sheet2d import anchors, formedpart, partdims  # noqa: E402
from sheet2d import flatsheet as FS  # noqa: E402
from sheet2d import sheetmetal as SM  # noqa: E402
from sheet2d.annotate import hole_callout_lines  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.tapped import KEY  # noqa: E402
from sheet2d.viewsheet import build_step_sheet  # noqa: E402
from test_unfold import _facts, _step  # noqa: E402

X0 = 60 + B.R                   # the inner face of the flange of `angle`


def across(d, y, z, x0=-5.0, length=120.0):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x0, y, z), gp_Dir(1, 0, 0)), d / 2, length).Shape()


def angle(*tools):
    """A base plate 60 long and 40 wide with a flange 40 high at its right end."""
    return B.cut(B.strip([60, 90, 40]), *tools)


SEVERAL = (B.drill(20, 20, 4.0), B.drill(8, 8, 2.5), across(5.0, 12, 30, 50, 30), across(5.0, 28, 30, 50, 30))


def bare(tmp_path, part, units='mm', name='part'):
    step = _step(tmp_path, part, name + '.step')
    return build_step_sheet(step, name.upper(), key='formed-%s-%s' % (tmp_path.name, name), mode='exact', small_pct=0, units=units)[0], step


def drawn(tmp_path, part, flat=None, taps=None, units='mm', name='part'):
    """The part drawing as a click in Fusion makes it, sheet metal questions answered."""
    doc, step = bare(tmp_path, part, units, name)
    if taps:
        doc['properties'][KEY] = taps
    doc = generate_sheet.place_sheet_metal(doc, _facts(flat), step)
    doc = generate_sheet.place_part_dimensions(doc, step)
    doc = generate_sheet.place_overall_dims(doc, True)
    return execute(doc, 'sheet_metal', {'key': 'cut', 'value': 'laser'})['document'], step


def D(doc):
    return DrawingDocument.from_dict(doc)


def callouts(doc):
    d = D(doc)
    return sorted(' / '.join(hole_callout_lines(e, d.properties)) for s in d.sheets for e in s['elements'] if e['type'] == 'hole')


def on_flat(doc):
    d = D(doc)
    el = next(e for s in d.sheets for e in s['elements'] if e.get('part') == 'marks')
    return {note: len(cs) for _l, note, cs in FS.hole_groups(SM.state(d.properties), el, d.properties)}


def lines(doc, word):
    return [c['text'] for c in drafting(D(doc)) if word in c['text']]


def test_holes_are_sized_and_placed_on_the_flat_pattern_only(tmp_path):
    doc, _s = drawn(tmp_path, angle(*SEVERAL))
    assert callouts(doc) == [] and on_flat(doc) == {'⌀8.0 THRU': 1, '⌀5.0 THRU': 3}
    d = D(doc)
    for _el, _v, _p, what in partdims._all_parts(d):
        assert not what['holes'] and not what['slots']
    assert [w for w in partdims.warnings(d) if 'hole' in w] == []
    assert len(formedpart.told(d)) == 4


def test_the_same_part_without_a_flat_pattern_keeps_its_callouts(tmp_path):
    """A corner with no bend in it cannot be laid flat, so the formed views still give the holes."""
    part = B.cut(B.join(B.box(0, 0, 0, 60, 40, B.T), B.box(0, 0, 0, B.T, 40, 30)), B.drill(40, 20, 4.0))
    doc, _s = drawn(tmp_path, part)
    assert not any(s['id'] == 'flat' for s in doc['sheets']) and callouts(doc) == ['⌀8.0 THRU']


def test_a_part_with_no_bend_has_no_second_set_of_sizes(tmp_path):
    slot = (B.box(30, 25, -5, 14, 6, 20), B.drill(30, 28, 3.0), B.drill(44, 28, 3.0))
    doc, _s = drawn(tmp_path, B.cut(B.plate([(0, 0), (80, 0), (80, 40), (0, 40)]), B.drill(12, 12, 2.5), *slot))
    assert [s['id'] for s in doc['sheets']] == ['s1', 'flat'] and callouts(doc) == []
    assert on_flat(doc) == {'⌀5.0 THRU': 1, 'SLOT 6.0 X 20.0 OVERALL THRU': 1}


def test_a_slot_whose_round_ends_come_in_pieces_is_a_slot():
    arc = lambda c, a0, a1: {'kind': 'arc', 'c': c, 'r': 3.0, 'a0': a0, 'a1': a1, 'a': [0, 0], 'b': [0, 0]}
    side = lambda y: {'kind': 'line', 'a': [0.0, y], 'b': [14.0, y]}
    whole = [side(-3.0), arc([14.0, 0.0], -1.5707963, 1.5707963), side(3.0), arc([0.0, 0.0], 1.5707963, 4.7123890)]
    halves = whole[:3] + [arc([0.0, 0.0], 1.5707963, 3.1415927), arc([0.0, 0.0], 3.1415927, 4.7123890)]
    got = [SM._slot_of(e) for e in (whole, halves)]
    assert got[0] and got[0]['l'] == pytest.approx(20.0) and got[1]['l'] == pytest.approx(got[0]['l']) and got[1]['w'] == pytest.approx(6.0)
    assert SM._slot_of(whole[:3] + [arc([0.0, 0.0], 1.5707963, 3.1415927)]) is None


def test_every_bent_size_is_on_the_formed_views(tmp_path):
    """A hat with legs of two heights and a flange at 45 degrees: where each flat stands and how far it reaches."""
    doc, _s = drawn(tmp_path, B.cut(B.strip([30, 90, 20, -90, 40, -45, 25]), B.drill(10, 20, 2.0)))
    d = D(doc)
    assert partdims.missing_sizes(d) == [] and formedpart.flat_of(d)['unfolded']['sizes']
    for s in doc['sheets']:                 # with the ordinates of one view gone, the sizes only it gives are listed
        for e in s['elements']:
            if e.get('type') == 'part_dims':
                e['flat'] = dict(e['flat'], sizes=e['flat']['sizes'][:1])
    assert partdims.missing_sizes(D(doc)) and 'bent flange' in partdims.face_checks(D(doc))[0][0]


def test_a_hole_through_two_walls_of_a_channel_is_two_holes_of_the_flat_pattern(tmp_path):
    doc, _s = drawn(tmp_path, B.cut(B.strip([30, 90, 50, 90, 30]), B.drill(12, 20, 3.0, -20, 120)))
    assert callouts(doc) == [] and on_flat(doc) == {'⌀6.0 THRU': 2}


def test_a_tapped_and_a_countersunk_hole_in_a_flange_have_all_their_words_there(tmp_path):
    cone = BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(X0, 28, 30), gp_Dir(1, 0, 0)), 3.0, 1.7, 1.3).Shape()
    part = angle(across(3.3, 12, 30, 50, 30), across(3.4, 28, 30, 50, 30), cone)
    tap = {'a': [X0, 12.0, 30.0], 'b': [X0 + B.T, 12.0, 30.0], 'dia': 3.3, 'major': 4.0, 'designation': 'M4x0.7', 'class': '6H', 'length': B.T}
    doc, _s = drawn(tmp_path, part, taps=[tap])
    got = on_flat(doc)
    assert callouts(doc) == [] and got.pop('⌀3.4 THRU\n⌵ ⌀6.0 X 90°') == 1
    (text, n), = got.items()
    assert n == 1 and text.startswith('⌀3.3 THRU\nM4x0.7')


def test_an_inch_drawing_prints_the_same_holes_in_inches(tmp_path):
    doc, _s = drawn(tmp_path, angle(B.drill(20, 20, 3.175)), units='in')
    assert callouts(doc) == [] and list(on_flat(doc)) == ['⌀.25 THRU']


def _spot(doc, sheet, view, u, v):
    d = D(doc)
    sh = next(s for s in d.sheets if s['id'] == sheet)
    place = anchors.view_place(d, sh, next(e for e in sh['elements'] if e['id'] == view))
    return anchors.to_sheet(place, u, v)


def test_a_second_callout_by_hand_on_a_formed_view_is_refused(tmp_path):
    doc, _s = drawn(tmp_path, angle(*SEVERAL))
    x, y = _spot(doc, 's1', 'v_top', 20.0 + 4.0, 20.0)
    with pytest.raises(ValueError, match='sized on the flat pattern'):
        execute(doc, 'smart_dimension', {'sheet': 's1', 'picks': [{'x': x, 'y': y}], 'at': {'x': x + 20, 'y': y + 20}})
    got = execute(doc, 'smart_preview', {'sheet': 's1', 'picks': [{'x': x, 'y': y}], 'at': {'x': x + 20, 'y': y + 20}})['result']
    assert got['svg'] == '' and 'flat pattern' in got['wait']


def _older(tmp_path):
    """A drawing whose Dimensions sheet was made before the flat pattern gave the holes."""
    doc, step = bare(tmp_path, angle(*SEVERAL))
    doc = generate_sheet.place_part_dimensions(doc, step)
    assert callouts(doc) == ['2X ⌀5.0 THRU', '⌀5.0 THRU', '⌀8.0 THRU']
    return doc, step


def test_an_older_drawings_callouts_move_to_the_flat_pattern_with_their_words(tmp_path):
    doc, step = _older(tmp_path)
    own = next(e for s in doc['sheets'] for e in s['elements'] if e['type'] == 'hole' and e['feature']['dia'] == 8.0)
    own.update(tol={'kind': 'dev', 'plus': .1, 'minus': 0}, below='REAM')
    doc = generate_sheet.place_sheet_metal(doc, _facts(), step)
    assert callouts(doc) == []
    got = on_flat(doc)
    assert got.pop('⌀5.0 THRU') == 3
    (text, n), = got.items()
    assert n == 1 and '+0.1' in text and text.endswith('REAM')


@pytest.mark.parametrize('segs, back', (([60, 90, 40], ['⌀8.0 THRU']), ([60, 90, 30, 90, 20], [])))
def test_the_holes_are_not_lost_when_the_flat_pattern_goes(tmp_path, segs, back):
    """The next model cannot be laid flat. The formed views give the hole again, or Checks asks for it when the Dimensions sheet the drawing
    already has shows it in no view."""
    doc, _s = drawn(tmp_path, B.cut(B.strip(segs), B.drill(20, 20, 4.0, -5, 10)))
    sharp = _step(tmp_path, B.cut(B.join(B.box(0, 0, 0, 60, 40, B.T), B.box(0, 0, 0, B.T, 40, 30)), B.drill(20, 20, 4.0)), 'next.step')
    doc = execute(doc, 'sheet_metal', {'facts': _facts(), 'step': sharp, 'unfold_again': True})['document']
    doc = execute(doc, 'part_dimensions', {'step': sharp})['document']
    assert not any(s['id'] == 'flat' for s in doc['sheets']) and callouts(doc) == back
    assert len([w for w in partdims.warnings(D(doc)) if '1 hole' in w]) == 1 - len(back)


def test_checks_lists_a_size_to_a_hole_the_flat_pattern_gives(tmp_path):
    doc, _s = drawn(tmp_path, angle(*SEVERAL))
    assert lines(doc, 'gives: the hole is cut before bending') == []
    a, b = _spot(doc, 's1', 'v_top', 20.0, 20.0), _spot(doc, 's1', 'v_top', 8.0, 8.0)
    doc = execute(doc, 'smart_dimension', {'sheet': 's1', 'picks': [dict(zip('xy', a)), dict(zip('xy', b))], 'at': {'x': a[0], 'y': a[1] + 40}})['document']
    line, = lines(doc, 'gives: the hole is cut before bending')
    assert '(sheet %d)' % len(doc['sheets']) in line
