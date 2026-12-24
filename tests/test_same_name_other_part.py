"""Two parts may share a name, never a number (Daniel 2026-12-24, ADR-294): a maker's number typed on the drawing stays
with its own part and never moves to another part that has the same name."""
import pytest

from sheet2d.bomlink import refresh, set_mfr
from sheet2d.model import DrawingDocument


def _row(pn='', mfr='', name='Motor', key='k1', **kw):
    return dict({'key': key, 'item': 1, 'qty': 1, 'pn': pn, 'mfr': mfr, 'desc': 'Motor', 'mat': '', 'shown': True, 'name': name}, **kw)


def _drawing(*rows, typed='TYPED-1'):
    doc = DrawingDocument.from_dict({'bom': [dict(r) for r in rows],
                                     'sheets': [{'id': 's1', 'elements': [{'type': 'balloon', 'id': 'b1', 'bom_key': 'k1'}]}]})
    set_mfr(doc.bom[0], typed)
    return doc


@pytest.mark.parametrize('old,new', [
    ({'pn': 'PRT-0007'}, {'pn': 'PRT-0011'}),                # two made parts
    ({'mfr': 'SGMXJ-08'}, {'mfr': 'SGMXJ-04'}),              # two bought parts
    ({'mfr': 'SGMXJ-08'}, {'pn': 'PRT-0011'}),               # a bought part, then one we make
])
def test_another_number_is_another_part(old, new):
    doc = _drawing(_row(**old))
    report = refresh(doc, [_row(**new)])
    assert [r['mfr'] for r in doc.bom] == [new.get('mfr', '')] and 'mfr_edited' not in doc.bom[0]
    assert doc.bom[0]['review']['state'] == 'added' and doc.bom[0]['item'] == 1
    assert len(report['added']) == len(report['removed']) == 1       # both are in the list the engineer checks
    assert report['removed'][0]['mfr'] == 'TYPED-1' and report['balloons_removed'] == 1


@pytest.mark.parametrize('old,new', [
    ({}, {'pn': 'PRT-0011'}),                                              # its first number
    ({}, {'mfr': 'SGMXJ-04'}),
    ({'pn': '2026-12-24-08-01-52-630'}, {'pn': 'PRT-0011'}),               # what Fusion fills in is no number
    ({'mfr': 'PRT-TBD (vault)'}, {'pn': 'PRT-0011'}),                      # nor is a stand-in
    ({'pn': 'FH-201'}, {'pn': 'PRT-0011'}),                                # the vault replaces an old number of ours
    ({'pn': 'PRT-0011'}, {}),                                              # Fusion lost it
    ({'mfr': 'sgmxj-04 '}, {'mfr': 'SGMXJ-04'}),
])
def test_a_part_that_gets_its_number_keeps_its_row(old, new):
    doc = _drawing(_row(**old))
    refresh(doc, [_row(**new)])
    row, = doc.bom
    assert row['mfr'] == 'TYPED-1' and row['mfr_linked'] == new.get('mfr', '') and row['key'] == 'k1'
    assert doc.sheets[0]['elements']                                       # its balloon too


def test_screws_that_share_a_name_are_told_apart_by_their_hardware_number():
    sizes = ['SHCS-M4x0.7x12-18-8 SS', 'SHCS-M4x0.7x16-18-8 SS', 'SHCS-M5x0.8x16-18-8 SS']
    rows = [_row(pn, name='SR Fastener', key='pn:' + pn, item=n) for n, pn in enumerate(sizes, 1)]
    doc = DrawingDocument.from_dict({'bom': rows, 'sheets': []})
    set_mfr(doc.bom[1], 'TYPED-16')
    longer = 'SHCS-M4x0.7x20-18-8 SS'
    refresh(doc, [_row(pn, name='SR Fastener', key='pn:' + pn, qty=n) for n, pn in ((8, sizes[2]), (4, longer), (6, sizes[1]))])
    assert {r['pn']: (r['qty'], r['mfr']) for r in doc.bom} == {sizes[2]: (8, ''), longer: (4, ''), sizes[1]: (6, 'TYPED-16')}
    assert [r['pn'] for r in doc.bom if (r.get('review') or {}).get('state') == 'added'] == [longer]


def test_a_renamed_part_keeps_its_row_by_its_number():
    for number in ({'pn': 'PRT-0007'}, {'mfr': 'SGMXJ-08'}):
        doc = _drawing(_row(**number))
        refresh(doc, [_row(name='Servo motor', key='k9', **number)])
        assert [r['mfr'] for r in doc.bom] == ['TYPED-1'] and doc.sheets[0]['elements']


def test_a_part_with_no_number_never_takes_the_row_of_a_twin_that_has_one():
    doc = _drawing(_row('PRT-0007'))
    refresh(doc, [_row(key='k2'), _row('PRT-0007')])
    assert {r['pn']: r['mfr'] for r in doc.bom} == {'': '', 'PRT-0007': 'TYPED-1'}


def test_a_moved_part_with_a_twin_name_keeps_its_own_typed_number():
    doc = _drawing(_row('PRT-0007'), _row('PRT-0008', key='k2', item=2))
    refresh(doc, [_row('PRT-0008', key='k2'), _row('PRT-0007')])
    assert {r['pn']: r['mfr'] for r in doc.bom} == {'PRT-0007': 'TYPED-1', 'PRT-0008': ''}
