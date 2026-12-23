"""Made or bought is read from the part number alone, and every save tells sparkCAD which parts count as purchased
(Daniel 2026-12-23, ADR-228): no tick box, no mark an engineer can set."""
import json

from srdp_lifecycle import flow, handover, part_numbers


def _rec(cid, name, number='', **more):
    return dict(dict(id=cid, name=name, part_number=number, description=name.upper(), material='Steel',
                     material_soft=False, is_root=False, has_children=False, is_linked=True, in_file=False,
                     kind_override='', fastener_pn=''), **more)


ROOT = _rec('r', 'ASY-0001 FRAME', 'ASY-0001', is_root=True, has_children=True, is_linked=False, in_file=True)


def test_no_mark_on_a_part_changes_made_or_bought():
    for mark in ('made', 'bought', 'customer'):
        assert part_numbers.classify(_rec('a', 'Bracket', '', source_override=mark))['source'] == 'made'
        assert part_numbers.classify(_rec('b', 'Valve', '9452K12', source_override=mark))['source'] == 'bought'
        assert part_numbers.classify(_rec('c', 'PRT-0002 LID', 'PRT-0002', source_override=mark))['source'] == 'made'


def test_the_reader_no_longer_reads_or_writes_a_mark():
    import io
    import os
    here = os.path.join(os.path.dirname(__file__), '..', 'SRDrawing', 'lifecycle_fusion.py')
    text = io.open(here, encoding='utf-8').read()
    assert 'source_override' not in text and 'def save_choice' not in text


def test_a_marked_part_is_still_on_the_purchased_list():
    recs = [ROOT, _rec('m', 'Motor', 'ACME-7', source_override='bought'), _rec('p', 'PRT-0001 PLATE', 'PRT-0001'),
            _rec('s', 'Screw', fastener_pn='SSH-M5-16-SS', is_linked=False, in_file=True)]
    assert part_numbers.counted_as_bought(recs) == [{'name': 'Motor', 'number': 'ACME-7'}]


def test_the_save_record_carries_the_purchased_list(tmp_path):
    step = tmp_path / 'a.step'
    step.write_text('ISO-10303-21;')
    recs = [ROOT, _rec('m', 'Motor', 'ACME-7'), _rec('m2', 'Motor', 'ACME-7'), _rec('v', 'Valve', '9452K12'),
            _rec('p', 'PRT-0001 PLATE', 'PRT-0001')]
    record = flow.handover_record({'records': recs, 'step': str(step)})
    assert record['purchased'] == [{'name': 'Motor', 'number': 'ACME-7'}, {'name': 'Valve', 'number': '9452K12'}]
    json.dumps(record)


def test_an_empty_list_is_sent_so_sparkcad_knows_there_are_none(tmp_path):
    step = tmp_path / 'a.step'
    step.write_text('ISO-10303-21;')
    record = flow.handover_record({'records': [ROOT, _rec('p', 'PRT-0001 PLATE', 'PRT-0001')], 'step': str(step)})
    assert record['purchased'] == []
    assert 'purchased' not in handover.build(ROOT, str(step))          # an older caller sends nothing
