"""One tolerance block for every process (ADR-208, handbuilt-cad DRAWING-RULES 58)."""
import pytest

from sheet2d import annotate as A
from sheet2d import processes as P
from sheet2d.canvas import tol_lines, tol_max_lines
from sheet2d.commands import execute
from sheet2d.gauges import sheet_tol_block
from sheet2d.model import DrawingDocument, props_with_process


@pytest.mark.parametrize('note, keys, kind, cut', [
    ('PROCESS: MJF, PA12', ['mjf', 'printed'], 'printed', None), ('PROCESS: FFF, PLA', ['fdm'], 'printed', None),
    ('printed circuit board', ['pcb'], 'pcb', None), ('CABLE ASSEMBLY', ['harness'], 'harness', None),
    ('CNC ROUTED', ['router'], 'cut', 'router'), ('CO2 LASER CUT', ['co2_laser'], 'cut', 'co2_laser'),
    ('CNC PLASMA CUT', ['plasma'], 'cut', 'plasma'), ('TUBE LASER CUT', ['laser'], 'machined', None),
    ('LASER CUT, CNC MACHINED', ['laser', 'mill'], 'machined', None),
    ('CNC MACHINED, LASER ENGRAVED', ['mill', 'laser_engrave'], 'machined', None),
    ('LASER CUT, PRESS BRAKE', ['laser', 'press_brake'], 'bent', None),
    ('PLASMA CUT, BENT, WELDED', ['plasma', 'press_brake', 'weldment'], 'welded', None),
    ('LASER ENGRAVED', ['laser_engrave'], 'generic', None), ('INJECTION MOLDED', [], '', None), (None, [], '', None)])
def test_the_note_names_its_processes(note, keys, kind, cut):
    assert (P.keys(note), P.kind(note), P.cut_process(note)) == (keys, kind, cut)


@pytest.mark.parametrize('units, least, outline, wire', [
    ('in', '\u00b1.020', '\u00b1.008', 'TO 12 +1.00/-0'), ('mm', '\u00b10.5', '\u00b10.2', 'TO 300 +25/-0')])
def test_shop_blocks_name_no_standard_and_have_no_rows_by_decimals(units, least, outline, wire):
    for note, sign in (('FDM', '0.5% OF SIZE, NOT LESS THAN ' + least), ('PCB', outline), ('WIRE HARNESS', wire)):
        props = {'units': units, 'process': 'PROCESS: ' + note}
        text = A.block_text(props)
        assert sign in text and 'ISO' not in text and A.tol_units(text) == {units}
        assert A.block_tiers(props) == [] and A.block_value(props, 2) is None
        assert len(tol_lines(text)) <= tol_max_lines()
        assert '.XX ' in A.block_text(dict(props, tol_tiers=[{'decimals': 2, 'value': .02}])) or units == 'mm'
        assert 'ANGLES \u00b13\u00b0' in A.block_text(dict(props, tol_angle=3))


@pytest.mark.parametrize('units', ['in', 'mm'])
def test_machined_plastic_and_wood_get_the_coarse_class(units):
    metal = A.block_text({'units': units, 'process': 'CNC MACHINED', 'material': 'Aluminum 6061-T6'})
    assert metal == A.block_text({'units': units})
    for material in ('Nylon 6', 'ABS Plastic', 'Delrin', 'BIRCH PLYWOOD'):
        for note in ('CNC MACHINED', None):
            assert 'ISO 2768-c' in A.block_text({'units': units, 'process': note, 'material': material}), material


def test_engraved_marks_add_one_row():
    text = A.block_text({'units': 'in', 'process': 'CNC MACHINED, LASER ENGRAVED'}).split('\n')
    assert text[-2:] == ['ENGRAVED MARKS: POSITION \u00b1.020', A.ASME_LINE]
    assert 'ENGRAVED' not in A.block_text({'process': 'LASER ENGRAVED'})        # no unit read, no length


def test_router_and_co2_laser_cut_rows():
    router = sheet_tol_block('in', 12.0, 'router', bends=False)
    assert 'CUT PART TOLERANCES' in router and '(ROUTER)      \u00b1.005' in router      # as good through a thick sheet
    assert '(CO2 LASER)   \u00b1.015' in sheet_tol_block('in', 6.0, 'co2_laser', bends=False)
    assert 'SHEET METAL TOLERANCES' in sheet_tol_block('in', 2.0, 'laser', bends=False)


def test_an_assembly_keeps_the_general_block():
    def block(note, bom):
        doc = execute(None, 'add_sheet', {'id': 's1'})['document']
        doc = execute(doc, 'set_title', {'field': 'units', 'value': 'in'})['document']
        doc = dict(execute(doc, 'set_process', {'text': note})['document'], bom=bom)
        return A.block_text(props_with_process(DrawingDocument.from_dict(doc)))
    one = {'item': 1, 'pn': 'A', 'qty': 1}
    rows = [one, dict(one, item=2, pn='B')]
    assert 'ISO 2768-c' in block('MJF, PA12', [one]) and '.XXX' in block('MJF, PA12', [dict(one, qty=2)])
    assert 'ISO 2768-c' in block('MJF, PA12', []) and '.XXX' in block('MJF, PA12', rows)
    assert 'HARNESS TOLERANCES' in block('WIRE HARNESS', rows)
