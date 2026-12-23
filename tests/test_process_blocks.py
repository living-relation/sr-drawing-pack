"""One simple tolerance block for every process (ADR-218, handbuilt-cad DRAWING-RULES 58)."""
import pytest

from sheet2d import annotate as A
from sheet2d import processes as P
from sheet2d.canvas import tol_lines, tol_max_lines
from sheet2d.commands import execute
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


@pytest.mark.parametrize('note, material, t_mm, rows', [
    (None, None, None, (.1, .01, .005)), ('ASSEMBLY', None, None, (.1, .01, .005)),
    ('CNC MILLED', '6061-T6', None, (.1, .01, .005)), ('CNC MILLED', 'DELRIN', None, (.1, .02, .010)),
    (None, 'BIRCH PLYWOOD', None, (.1, .02, .010)), ('PCB', None, None, (.1, .01, .008)),
    ('WATERJET', None, 2.0, (.1, .02, .010)), ('LASER CUT', None, 2.0, (.1, .01, .005)),
    ('LASER CUT', None, 6.0, (.1, .02, .015)), ('CNC ROUTED', None, 12.0, (.1, .01, .005)),
    ('LASER CUT, PRESS BRAKE', None, 2.0, (.1, .03, .015)), ('MJF, PA12', None, None, (.1, .02, .010)),
    ('FDM', None, None, (.1, .03, .020)), ('PLASMA CUT', None, 6.0, (.1, .04, .030)),
    ('WELDED', None, None, (.1, .08, .040)), ('PLASMA CUT, BENT, WELDED', None, None, (.1, .08, .040))])
def test_each_process_has_its_row_values_and_several_take_the_loosest(note, material, t_mm, rows):
    assert P.dec_rows(note, material, t_mm) == pytest.approx(rows)


def test_every_block_reads_the_same():
    assert A.block_text({'units': 'in'}).split('\n') == [
        'DIMENSIONS ARE IN INCHES', 'TOLERANCES:', '  .X    \u00b1.1', '  .XX   \u00b1.01', '  .XXX  \u00b1.005',
        '  ANGLES \u00b11\u00b0', A.ASME_LINE]
    assert A.block_text({'units': 'mm'}).split('\n') == [
        'DIMENSIONS ARE IN MILLIMETERS', 'TOLERANCES:', '  X     \u00b13', '  X.X   \u00b10.3', '  X.XX  \u00b10.13',
        '  ANGLES \u00b11\u00b0', A.ASME_LINE]
    assert A.block_text({'units': 'in', 'process': 'FDM'}).split('\n')[2:5] == [
        '  .X    \u00b1.1', '  .XX   \u00b1.03', '  .XXX  \u00b1.020']
    # handbuilt-cad 0105: the mm block is the inch block converted, each value with its row's decimals
    assert A.block_text({'units': 'mm', 'process': 'WELDED'}).split('\n')[2:5] == [
        '  X     \u00b13', '  X.X   \u00b12.0', '  X.XX  \u00b11.02']
    assert A.block_text({'units': 'mm', 'process': 'PCB'}).split('\n')[3:5] == ['  X.X   \u00b10.3', '  X.XX  \u00b10.20']
    for note in (None, 'FDM', 'PCB', 'MJF', 'WELDED', 'PLASMA CUT', 'LASER CUT, PRESS BRAKE', 'WATERJET'):
        for units in ('in', 'mm'):
            values = [t['value'] for t in A.block_tiers({'units': units, 'process': note})]
            assert values == sorted(set(values), reverse=True)          # no two rows share a value; finer is tighter
    for units in ('in', 'mm'):
        for note in (None, 'FDM', 'PCB', 'WIRE HARNESS', 'MJF', 'PLASMA CUT, BENT, WELDED', 'CNC MILLED, LASER ENGRAVED'):
            props = {'units': units, 'process': note}
            text = A.block_text(props)
            assert 'ISO' not in text and A.tol_units(text) == {units} and text.endswith(A.ASME_LINE)
            assert tol_lines(text) == text.split('\n') and len(tol_lines(text)) <= tol_max_lines()
            assert 'ANGLES \u00b13\u00b0' in A.block_text(dict(props, tol_angle=3)) or note == 'WIRE HARNESS'
            assert '  .XX   \u00b1.02\n  ANGLES' in A.block_text(dict(props, units='in', tol_tiers=[{'decimals': 2, 'value': .02}]))


def test_the_rows_in_force_follow_the_process():
    assert A.block_tiers({'units': 'in', 'process': 'FDM'}) == [
        {'decimals': 1, 'value': .1}, {'decimals': 2, 'value': .03}, {'decimals': 3, 'value': .02}]
    assert A.block_tiers({'units': 'mm', 'process': 'PLASMA CUT'}) == [
        {'decimals': 0, 'value': 3.0}, {'decimals': 1, 'value': 1.0}, {'decimals': 2, 'value': .76}]
    assert A.block_value({'units': 'mm'}, 1) == .3 and A.block_value({'units': 'mm'}, 0) == 3.0
    assert A.block_tiers({'process': 'FDM'}) == []          # no unit read: no rows, no guess
    assert A.block_tiers({'units': 'in', 'part_type': 'print_mjf'})[2]['value'] == .01     # an older drawing's part type


@pytest.mark.parametrize('units, first, last', [('in', 'TO 12 +1  TO 60 +2', 'OVER 300 +5%'),
                                                ('mm', 'TO 300 +25  TO 1500 +50', 'OVER 7500 +5%')])
def test_a_harness_has_its_own_length_rows(units, first, last):
    props = {'units': units, 'process': 'WIRE HARNESS'}
    text = A.block_text(props).split('\n')
    assert text[1:5] == ['HARNESS TOLERANCES:', '  LENGTH (NEVER SHORT): ' + first, text[3],
                         '  POSITIONS: \u00b1 HALF THE LENGTH TOLERANCE'] and text[3].endswith(last)
    assert not any('ANGLES' in line for line in text) and A.block_tiers(props) == []


def test_engraved_marks_add_one_row():
    text = A.block_text({'units': 'in', 'process': 'CNC MACHINED, LASER ENGRAVED'}).split('\n')
    assert text[-2:] == ['ENGRAVED MARKS: POSITION \u00b1.020', A.ASME_LINE]
    assert 'POSITION \u00b10.5' in A.block_text({'units': 'mm', 'process': 'LASER ENGRAVED'})
    assert 'ENGRAVED' not in A.block_text({'process': 'LASER ENGRAVED'})        # no unit read, no length
    assert 'ENGRAVED' not in A.block_text({'units': 'in', 'process': 'WIRE HARNESS, LASER MARKED'})


def test_an_assembly_keeps_the_general_block():
    def block(note, bom):
        doc = execute(None, 'add_sheet', {'id': 's1'})['document']
        doc = execute(doc, 'set_title', {'field': 'units', 'value': 'in'})['document']
        doc = dict(execute(doc, 'set_process', {'text': note})['document'], bom=bom)
        return A.block_text(props_with_process(DrawingDocument.from_dict(doc)))
    one = {'item': 1, 'pn': 'A', 'qty': 1}
    rows = [one, dict(one, item=2, pn='B')]
    assert '\u00b1.010' in block('MJF, PA12', [one]) and '\u00b1.005' in block('MJF, PA12', [dict(one, qty=2)])
    assert '\u00b1.010' in block('MJF, PA12', []) and '\u00b1.005' in block('MJF, PA12', rows)
    assert 'HARNESS TOLERANCES' in block('WIRE HARNESS', rows)
