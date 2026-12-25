"""A bend's inside radius is on the drawing once, in the bend note (handbuilt-cad DRAWING-RULES 78, ADR-327)."""
import pytest

pytest.importorskip('OCP')

import bent_parts as B  # noqa: E402
import generate_sheet  # noqa: E402
from sheet2d import flatface, ownsize, partdims  # noqa: E402
from sheet2d import flatsheet as FS  # noqa: E402
from sheet2d import sheetmetal as SM  # noqa: E402
import test_formed_views  # noqa: E402
from test_formed_views import D, drawn  # noqa: E402
from vieweng.unfold import unfold  # noqa: E402


HAT = [30, 90, 20, -90, 40, -45, 25]       # its legs give the formed views sizes of their own


def radii(doc):
    d = D(doc)
    return sorted(t for el, _v, _p, what in partdims._all_parts(d) for t, *_x in partdims._round_notes(what, 'mm', None, el, d.properties) if t.endswith('SIDE'))


def notes(doc):
    return ' '.join(SM.part_notes(doc['properties']))


def items(doc):
    return [e for s in doc['sheets'] for e in s['elements'] if e.get('type') == 'part_dims' and e.get('flat')]


def test_one_radius_is_in_the_note_and_nowhere_else(tmp_path):
    doc, _step = drawn(tmp_path, B.strip([30, 90, 40, 90, 30]))
    assert radii(doc) == [] and 'R2.0 INSIDE UNLESS NOTED' in notes(doc)
    assert not any('radius' in w.lower() for w in partdims.warnings(D(doc)))


def test_bends_with_different_radii_each_have_their_inside_one(tmp_path):
    doc, _step = drawn(tmp_path, B.strip([30, 90, 40, 90, 30], r=[2.0, 5.0]))
    assert radii(doc) == ['R2.0 INSIDE', 'R5.0 INSIDE'] and 'UNLESS NOTED' not in notes(doc)


def test_a_radius_the_engineer_typed_a_tolerance_on_stays(tmp_path):
    doc, step = drawn(tmp_path, B.strip(HAT))
    for el in items(doc):
        ownsize.put(el, {'k': 'radius', 'p': [2.0, 1.0]}, lambda own: own.update(tol={'kind': 'dev', 'plus': .2, 'minus': 0}))
    doc = generate_sheet.place_part_dimensions(doc, step)
    (text,) = radii(doc)
    assert text.startswith('3X R2.0') and '+0.2' in text and text.endswith('INSIDE')


def test_a_drawing_from_before_keeps_its_radii_until_it_is_made_again(tmp_path):
    doc, step = drawn(tmp_path, B.strip(HAT))
    for e in items(doc):
        del e['flat']['inside']
        e['flat']['radii'] = [2.0, 2.0 + B.T]
    assert radii(doc) == ['3X R2.0 INSIDE', '3X R%.1f OUTSIDE' % (2.0 + B.T)]
    assert radii(generate_sheet.place_part_dimensions(doc, step)) == []


def _fusion(part):
    """The same blank as Fusion gives it: its bends have no radius of their own."""
    got = unfold(part, B.K)
    return {'loops': got['loops'], 'bends': [{k: v for k, v in b.items() if k != 'r'} for b in got['bends']]}


@pytest.mark.parametrize('order', ([2.0, 5.0], [5.0, 2.0]))
def test_each_bend_of_fusions_flat_pattern_has_its_own_radius(tmp_path, monkeypatch, order):
    """Fusion only lists the part's radii; which bend has which comes from the bent model (ADR-329, handbuilt-cad rules 78 and 83)."""
    part = B.strip([60, 90, 40, -45, 30], r=order)
    facts = test_formed_views._facts
    monkeypatch.setattr(test_formed_views, '_facts', lambda flat=None, **more: dict(facts(flat, **more), radii=[2.0, 5.0]))
    doc, _step = drawn(tmp_path, part, flat=_fusion(part))
    st = SM.state(doc['properties'])
    rows = FS.bend_rows(st)
    assert [r[3] for r in rows] == ['R%.1f' % r for r in order] and all('-' not in r[5:] for r in rows)
    assert 'BEND ANGLES PER BEND TABLE. INSIDE RADII PER BEND TABLE.' in notes(doc)
    assert radii(doc) == ['R2.0 INSIDE', 'R5.0 INSIDE']
    assert not [w for w in SM.warnings(doc['properties']) if 'SEE MODEL' in w]
    # another blank than the model's: nobody can tell which bend has which
    other = _fusion(B.strip([60, 90, 45, -45, 30], r=order))
    assert flatface.bend_radii_of(other, unfold(part, B.K)) == []
