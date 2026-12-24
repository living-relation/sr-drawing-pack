"""A hole reads the same on the flat pattern sheet as on the formed part's sheets (ADR-287, handbuilt-cad DRAWING-RULES 81)."""
import pytest

pytest.importorskip('OCP')
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import bent_parts as B  # noqa: E402
from sheet2d import flatsheet as FS  # noqa: E402
from sheet2d import sheetmetal as SM  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from test_press_in_parts import _over, _turned  # noqa: E402
from test_unfold import _drawing, _facts, _flat_sheet  # noqa: E402
from vieweng.unfold import unfold  # noqa: E402

SUNK, FAR = '⌀3.4 THRU\n⌵ ⌀6.0 X 90°', '⌀3.4 THRU\n⌵ ⌀6.0 X 90° FAR SIDE'


def angle(*tools):
    """A base plate 60 long and 40 wide with a flange 40 high bent up at its right end."""
    return B.cut(B.strip([60, 90, 40]), *tools)


def in_flange(d, big=0, inner=True):
    """A hole through the flange, 20 from one edge and 25 up, countersunk on its inner or its outer face."""
    x0 = 60 + B.R                                   # the flange's inner face, looking back at the base
    out = [BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x0 - 3, 20, 25), gp_Dir(1, 0, 0)), d / 2, B.T + 6).Shape()]
    if big:
        at, way = (x0, 1) if inner else (x0 + B.T, -1)
        out.append(BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(at, 20, 25), gp_Dir(way, 0, 0)), big / 2, d / 2, (big - d) / 2).Shape())
    return out


def says(doc):
    """{callout on the flat pattern sheet: how many holes}"""
    doc = DrawingDocument.from_dict(doc)
    st = SM.state(doc.properties)
    st = dict(st, said=FS.formed_words(st, doc), formed='SHEET 1')
    return {note: len(cs) for _l, note, cs in FS.hole_groups(st)}


def warned(doc):
    doc = DrawingDocument.from_dict(doc)
    return [w for w in SM.warnings(doc.properties, doc) if 'which hole is which' in w]


def callout(doc, rec, **words):
    doc['sheets'][0]['elements'].append(dict({'id': 'h', 'type': 'hole', 'x': 60, 'y': 200, 'ax': 50, 'ay': 190, 'feature': rec}, **words))
    return doc


def with_flat(doc, flat):
    return execute(doc, 'sheet_metal', {'facts': dict(_facts(), flat=flat)})['document']


def with_blank(tmp_path, part, change=lambda flat: flat):
    """The drawing with a flat pattern of its own in Fusion, and the bent model beside it."""
    return _drawing(tmp_path, part, flat=change({k: v for k, v in unfold(part, B.K).items() if k in ('loops', 'bends')}))


def test_the_engineers_tolerance_and_words_are_on_both(tmp_path):
    doc = _drawing(tmp_path, angle(B.drill(20, 20, 4.0), B.drill(8, 8, 2.5), B.drill(8, 32, 2.5)))
    assert says(doc) == {'⌀8.0 THRU': 1, '⌀5.0 THRU': 2}
    callout(doc, {'dia': 8.0, 'through': True}, tol={'kind': 'dev', 'plus': .1, 'minus': 0}, below='REAM')
    got = says(doc)
    assert got.pop('⌀5.0 THRU') == 2
    (text, n), = got.items()
    assert n == 1 and text.startswith('⌀8.00 +0.10') and text.endswith('THRU\nREAM')
    assert '2X ⌀5.0 THRU' in _flat_sheet(doc) and 'REAM' in _flat_sheet(doc)


@pytest.mark.parametrize('inner, text', ((True, SUNK), (False, FAR)))
def test_a_countersink_is_worded_from_the_side_the_sheet_shows(tmp_path, inner, text):
    """The flange's inner face goes on from the base's top face. A plain hole of the same size keeps its own callout."""
    doc = _drawing(tmp_path, angle(*in_flange(3.4, 6, inner), B.drill(20, 20, 1.7)))
    assert says(doc) == {text: 1, '⌀3.4 THRU': 1} and not warned(doc)
    assert ('FAR SIDE' in _flat_sheet(doc)) == (not inner)


def test_a_tapped_hole_gives_the_size_to_cut_first(tmp_path):
    doc = _drawing(tmp_path, angle(B.drill(20, 20, 1.65), B.drill(8, 8, 1.65)))
    data = doc['properties']['sheet_metal']
    hole = min(data['unfolded']['holes'], key=lambda h: h['c'][0] + h['c'][1])
    hole['rec']['thread'] = hole['back']['thread'] = {'major': 4.0, 'pitch': .7, 'length': 2.0, 'through': True, 'designation': 'M4x0.7', 'class': '6H', 'drill': 3.3}
    assert says(doc) == {'⌀3.3 THRU\nM4x0.7 - 6H THRU': 1, '⌀3.3 THRU': 1}


@pytest.mark.parametrize('change, text', ((lambda f: f, SUNK), (_turned, SUNK), (_over, FAR), (lambda f: _turned(_over(f)), FAR)))
def test_fusions_flat_pattern_may_show_the_other_side(tmp_path, change, text):
    """Laid any way round, each hole is found by its place."""
    part = angle(*in_flange(3.4, 6), B.drill(12, 12, 1.7))
    assert says(with_blank(tmp_path, part, change)) == {text: 1, '⌀3.4 THRU': 1}


def test_what_cannot_be_told_points_at_the_formed_sheet(tmp_path):
    """The flat pattern in Fusion is of an older shape: two holes of one size, one of them countersunk."""
    part, old = angle(*in_flange(3.4, 6), B.drill(12, 12, 1.7), B.drill(40, 20, 2.5)), angle(*in_flange(3.4), B.drill(20, 12, 1.7), B.drill(40, 20, 2.5))
    doc = _drawing(tmp_path, part, flat={k: v for k, v in unfold(old, B.K).items() if k in ('loops', 'bends')})
    assert says(doc) == {'⌀3.4 THRU, SEE SHEET 1': 2, '⌀5.0 THRU': 1}
    assert len(warned(doc)) == 1 and '⌀3.4' in warned(doc)[0]


def test_a_blank_that_looks_alike_from_both_sides_never_names_a_side(tmp_path):
    part = B.cut(B.plate([(0, 0), (60, 0), (60, 40), (0, 40)]), B.drill(30, 20, 1.7), B.sink(30, 20, 1.7, 3.0, B.T - 1.3, 1.3))
    doc = with_blank(tmp_path, part)
    assert says(doc) == {'⌀3.4 THRU, SEE SHEET 1': 1}
    assert says(_drawing(tmp_path, part)) == {SUNK: 1}          # the blank from the model shows the top view's side


def test_an_older_drawing_keeps_its_callouts(tmp_path):
    doc = _drawing(tmp_path, angle(*in_flange(3.4, 6)))
    del doc['properties']['sheet_metal']['unfolded']['holes']
    assert says(doc) == {'⌀3.4 THRU': 1} and not warned(doc)
