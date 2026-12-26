"""ADR-331: a size prints with the decimals the model shows, and the drawing adds no zero (handbuilt-cad rules 50a and 50c)."""
import pytest

from drawing_editor.sheetchecks import drafting
from sheet2d import units
from sheet2d.commands import execute
from sheet2d.drawingfile import read_drawing_file, write_drawing_file
from sheet2d.features import num
from sheet2d.model import DrawingDocument, find_element
from sheet2d.render import dimension_text
from sheet2d.units import shown_units
from test_drafting_practice import W, _dim, _doc

IN = 25.4
MM, INCH = shown_units({'units': 'mm'}), shown_units({'units': 'in'})


@pytest.mark.parametrize('unit, mm, want', [
    (MM, 10, '10'), (MM, 2.15, '2.15'), (MM, 2.125, '2.125'), (MM, 143.04698, '143.0'), (MM, 12.3499, '12.3'), (MM, 0, '0'),
    (MM, 5.25 * IN, '133.35'), (MM, .1875 * IN, '4.76'), (MM, IN / 3, '8.5'),
    (INCH, .5 * IN, '.5'), (INCH, IN, '1'), (INCH, 0, '0'), (INCH, .201 * IN, '.201'), (INCH, .1875 * IN, '.1875'), (INCH, IN / 64, '.0156'),
    (INCH, 5.41, '.213'), (INCH, 5, '.20'), (INCH, 1.23456 * IN, '1.23'), (INCH, IN / 3, '.33')])
def test_a_size_nobody_typed_prints_the_models_number(unit, mm, want):
    assert num(mm, unit) == want


@pytest.mark.parametrize('unit, mm, typed_in, places, want', [
    ('mm', 10, 'mm', 0, '10'), ('mm', 10, 'mm', 1, '10.0'), ('mm', 10, 'mm', 2, '10.00'), ('mm', 2.15, 'mm', 3, '2.150'), ('mm', 2.15, 'mm', 1, '2.15'),
    ('in', 12.7, 'in', 3, '.500'), ('in', IN, 'in', 0, '1'), ('mm', 12.7, 'in', 3, '12.70'), ('in', 127, 'mm', 0, '5.0'), ('in', 10, 'mm', 0, '.39')])
def test_a_typed_size_prints_the_decimals_it_was_typed_with(unit, mm, typed_in, places, want):
    assert num(mm, shown_units({'units': unit, 'typed_sizes': [[mm, typed_in, places, 'dia']]}), kind='dia') == want


def _checks(doc):
    return [c['text'] for c in drafting(DrawingDocument.from_dict(doc))]


def _width(doc):
    drawing = DrawingDocument.from_dict(doc)
    return dimension_text(drawing, *find_element(drawing, 'd1'))


def _inch(width=5.0):
    """An inch drawing with a dimension of `width` inches."""
    doc = execute(_doc('plain'), 'set_drawing_units', {'units': 'in', 'source': 'fusion'})['document']
    doc = _dim(doc, (0, 0), (W, 0), (60, -12))
    for el in doc['sheets'][0]['elements']:
        for spot in (el.get('anchors') or {}).values() if el['id'] == 'd1' else ():
            spot['u'] = width * IN if spot['u'] else 0.0
    return doc


def test_a_whole_number_on_an_inch_sheet_has_no_row_and_checks_says_so():
    doc = _inch()
    assert _width(doc) == '5'
    assert _checks(doc) == ['5 has no decimals and the tolerance block has no row for that, so no tolerance applies: add zeros in Decimals, give it a tolerance, '
                            'or type the decimals in Fusion']
    more = execute(doc, 'set_dimension_units', {'id': 'd1', 'decimals': 2})['document']
    assert _width(more) == '5.00' and _checks(more) == []
    own = execute(doc, 'set_dimension_tol', {'id': 'd1', 'tol': {'kind': 'pm', 'value': .01}})['document']
    assert _checks(own) == []
    typed = dict(doc, properties=dict(doc['properties'], typed_sizes=[[5 * IN, 'in', 2, '', {'from': [0, 0, 0], 'to': [5 * IN, 0, 0]}]]))
    assert _width(typed) == '5.00' and _checks(typed) == []


@pytest.fixture
def before_331(monkeypatch):
    """The rule until ADR-331: an exact number took at least the drawing's normal decimals."""
    was = units.exact_places

    def padded(value_mm, unit):
        n = was(value_mm, unit)
        return None if n is None else max(n, 2 if units.units_of(unit) == 'in' else 1)
    monkeypatch.setattr(units, 'exact_places', padded)
    return lambda: monkeypatch.setattr(units, 'exact_places', was)


def test_a_saved_drawing_keeps_its_zeros_until_it_takes_the_new_words(before_331, tmp_path):
    path = str(tmp_path / 'part.srdrawing')
    doc = _inch()
    assert _width(doc) == '5.00'
    write_drawing_file(path, doc)
    before_331()
    old = read_drawing_file(path)['document']
    assert _width(old) == '5.00'
    assert _checks(old) == []                                       # judged by the 5.00 it prints, not by the 5 of today
    new = {k: v for k, v in old.items() if k != 'words'}            # as Rebuild does (ADR-330)
    assert _width(new) == '5'
    assert [t for t in _checks(new) if t.startswith('5 has no decimals')]
