"""ADR-227 (Daniel 2026-12-23): "Every part must have a part number and must be listed on bom. No exceptions ... It must
have spark part number, or mfr part number at least." A BOM row with neither is marked in the editor, listed in Checks
and stops Save to vault; one rule says what blank is."""
import pytest

from sheet2d.bomlink import numberless, rows_without_number
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument


def test_one_rule_says_what_a_blank_number_is():
    assert numberless('', '') and numberless(None, '  ')
    assert not numberless('PRT-0101', '') and not numberless('', '91290A115')
    assert not numberless('SHCS_M4x0.7x14_A2-70_SS', '')            # an SR Fastener's hardware number is a number
    # what Fusion or a STEP import writes by itself is not one
    assert numberless('2026-11-30-08-01-52-630', '') and numberless('', '2026-11-30-08-01-52-630_2')
    assert numberless('SOLID', '') and numberless('', 'COMPOUND_3')
    assert numberless('', 'Open CASCADE STEP translator 8.0 1')


def _doc():
    doc = execute(None, 'add_sheet', {})['document']
    return execute(doc, 'bom_from_components', {'sheet': doc['sheets'][0]['id'], 'components': [
        {'component_name': 'Plate', 'description': 'Plate', 'part_number': 'PRT-0101', 'qty': 1},
        {'component_name': 'Bearing', 'description': 'Ball bearing', 'mfr_pn': '6204-2RS', 'qty': 2},
        {'component_name': 'Spring', 'description': 'Spring', 'qty': 1},
        {'component_name': 'Cover', 'description': 'Cover', 'qty': 1, 'shown': False}]})['document']


def test_every_part_has_a_row_and_the_ones_without_a_number_are_found_hidden_ones_too():
    doc = DrawingDocument.from_dict(_doc())
    assert len(doc.bom) == 4
    assert [row['desc'] for row in rows_without_number(doc)] == ['Spring', 'Cover']


def test_the_editor_marks_the_row_lists_it_and_stops_save_to_vault_until_it_has_a_number(tmp_path):
    from drawing_editor.session import Session
    ses = Session(_doc(), path=str(tmp_path / 'd.json'), work={'folder': str(tmp_path)})
    scene = ses.scene()
    assert [row['no_number'] for row in scene['bom']] == [False, False, True, True]
    assert scene['svg'].count('data-no-number=') == 2 and 'NO PART NUMBER' in scene['svg']
    lines = [c for c in scene['sheet_checks'] if 'has no part number' in c['text']]
    assert [c['bom_key'] for c in lines] == [row['key'] for row in scene['bom'][2:]]
    assert 'BOM item 3 (Spring)' in lines[0]['text']
    assert [b for b in scene['vault']['blocked'] if b.startswith('BOM items 3, 4: no part number')]
    with pytest.raises(ValueError, match='Not saved to the vault: BOM items 3, 4: no part number'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    # the maker's number typed on the drawing counts (ADR-134)
    for row in scene['bom'][2:]:
        ses.command('edit_bom_mfr', {'key': row['key'], 'mfr': 'LC-042'})
    scene = ses.scene()
    assert not any(row['no_number'] for row in scene['bom']) and 'data-no-number=' not in scene['svg']
    assert not [c for c in scene['sheet_checks'] if 'no part number' in c['text']]
    assert not [b for b in scene['vault']['blocked'] if 'no part number' in b]


def test_the_printed_sheet_is_not_marked():
    from sheet2d.render import render_sheets
    text = repr(render_sheets(DrawingDocument.from_dict(_doc()))[0].items)
    assert 'NO PART NUMBER' not in text


def test_many_rows_without_a_number_share_one_line():
    """ADR-238: on the AOI enclosure, 160 such lines hid every other problem."""
    from drawing_editor.sheetchecks import NUMBER_LINES, no_number
    def lines(n):
        doc = execute(None, 'add_sheet', {'id': 's1'})['document']
        parts = [{'component_name': 'P%d' % i, 'description': 'P%d' % i, 'qty': 1} for i in range(n)]
        return no_number(DrawingDocument.from_dict(execute(doc, 'load_bom_components', {'components': parts})['document']))
    assert len(lines(NUMBER_LINES)) == NUMBER_LINES
    one, = lines(20)
    assert one['text'].startswith('20 BOM items have no part number (1, 2, 3, 4, 5, 6, 7, 8 and 12 more)') and one['bom_key']


@pytest.mark.parametrize('n', [3, 9])
def test_a_missing_number_is_said_once_with_fusions_records(tmp_path, n):
    """ADR-246, seen in work Fusion 2026-12-23: the shared line showed, and each part kept its own entry beside it."""
    from drawing_editor.session import Session
    from srdp_lifecycle import preflight
    from srdp_lifecycle.part_numbers import bom_cells
    recs = [{'id': 'p%d' % i, 'name': 'BLOCK %d' % i, 'part_number': '', 'description': 'Block, size %d' % i, 'material': '',
             'material_soft': False, 'is_root': False, 'has_children': False} for i in range(n)]
    cells = [bom_cells(r) for r in recs]
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'load_bom_components', {'components': [
        {'component_name': r['name'], 'description': c['desc'], 'part_number': c['pn'], 'mfr_pn': c['mfr'], 'qty': 1}
        for r, c in zip(recs, cells)]})['document']
    ses = Session(doc, path=str(tmp_path / 'd.json'),
                  work={'folder': str(tmp_path), 'records': recs, 'checks': preflight.check(recs)})
    scene = ses.scene()
    flags = scene['vault']['flags']
    assert not [f for f in flags if 'no part number' in f]
    assert len([f for f in flags if f.endswith(': no material')]) == n         # its other problems stay
    assert len([c for c in scene['sheet_checks'] if 'no part number' in c['text']]) == (n if n < 7 else 1)
    assert [b for b in scene['vault']['blocked'] if 'no part number' in b]     # Save to vault still stops
    # a maker's number typed on the drawing only: the row is right, Fusion's part still has none, and that is said
    ses.command('edit_bom_mfr', {'key': ses.doc['bom'][0]['key'], 'mfr': 'LC-042'})
    assert [f for f in ses.scene()['vault']['flags'] if 'no part number' in f] == ['BLOCK 0: no part number']
