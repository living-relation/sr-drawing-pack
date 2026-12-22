"""A flat part that is only cut prints the sheet metal cut row for its process (Daniel, Y7a; ADR-168)."""
import pytest

from sheet2d import annotate as A
from sheet2d import processes as P
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument, props_with_process, thinnest_mm
from sheet2d.viewsheet import clear_view_geometry, register_view_geometry


@pytest.mark.parametrize('note, cut', [
    ('PROCESS: PLASMA CUT, A36', 'plasma'), ('PROCESS: LASER CUT', 'laser'), ('water jet', 'waterjet'),
    ('WATERJET CUT', 'waterjet'), ('PUNCHED', 'punch'), ('PROCESS: LASER CUT, CNC MACHINED', None),
    ('PROCESS: TUBE LASER CUT', None), ('PROCESS: MJF, PA12, LASER ENGRAVED', None), ('lasered', None), ('', None)])
def test_the_note_says_how_it_is_cut(note, cut):
    assert P.cut_process(note) == cut


def test_printed_words_match_handbuilt_cad():
    for note in ('MULTIJET', 'Printed part', '3D-printed', 'PA-12'):
        assert A.iso2768_class({'process': note}) == 'c', note
    for note in ('blueprint', 'SLAB', 'PA120', 'reprinted'):
        assert A.iso2768_class({'process': note}) == 'm', note


@pytest.fixture
def plate():
    """A 150 x 100 x 6.35 plate lying down: seen flat from the top, edge on from the front."""
    for name, w, h in (('front', 150, 6.35), ('top', 150, 100)):
        register_view_geometry('cut-only:' + name, {'lines': [], 'name': name, 'extent': (0.0, w, 0.0, h)})
    yield
    clear_view_geometry('cut-only:')


def _drawing(units, note, views=('front', 'top')):
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'set_title', {'field': 'units', 'value': units})['document']
    doc = execute(doc, 'set_process', {'text': note})['document']
    doc['sheets'][0]['elements'] += [{'id': 'v_' + n, 'type': 'view', 'kind': 'standard', 'geom': 'cut-only:' + n,
                                      'x': 0, 'y': 0, 'w': 1, 'h': 1} for n in views]
    return DrawingDocument.from_dict(doc)


def test_a_plasma_cut_plate_prints_the_plasma_row(plate):
    doc = _drawing('in', 'PROCESS: PLASMA CUT, A36')
    assert thinnest_mm(doc) == pytest.approx(6.35)
    assert A.block_text(props_with_process(doc)).split('\n') == [
        'DIMENSIONS ARE IN INCHES', 'SHEET METAL TOLERANCES (T > .13):', '  CUT FEATURES (PLASMA)      ±.030', A.ASME_LINE]
    assert '±0.8' in A.block_text(props_with_process(_drawing('mm', 'PROCESS: PLASMA CUT')))
    assert '±.015' in A.block_text(props_with_process(_drawing('in', 'PROCESS: LASER CUT')))     # thick: never tighter
    assert '.XXX' in A.block_text(props_with_process(_drawing('in', 'PROCESS: LASER CUT, CNC MACHINED')))


def test_no_thickness_known_keeps_the_machined_rows(plate):
    doc = _drawing('in', 'PROCESS: PLASMA CUT', views=('front',))
    assert thinnest_mm(doc) is None and '.XXX' in A.block_text(props_with_process(doc))


def test_the_engineers_own_rows_and_angle_win(plate):
    props = props_with_process(_drawing('in', 'PROCESS: LASER CUT'))
    assert '.XX' in A.block_text(dict(props, tol_tiers=[{'decimals': 2, 'value': 0.02}]))
    assert 'ANGLES ±0.5°' in A.block_text(dict(props, tol_angle=0.5))


def test_unread_units_print_no_length_rows():
    from sheet2d.gauges import sheet_tol_block
    from sheet2d.weldment import tol_text
    for text in (sheet_tol_block(None, 3.0, 'plasma'), sheet_tol_block(None, 3.0, 'plasma', bends=False),
                 tol_text({'weldment': {'on': True}})):
        assert text.startswith('UNITS NOT SET: SEE MODEL') and text.endswith(A.ASME_LINE)
        assert 'INCHES' not in text and '±.' not in text
