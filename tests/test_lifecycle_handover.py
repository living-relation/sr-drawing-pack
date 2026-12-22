"""Make drawing (lifecycle step 3): pre-flight list, STEP fingerprint and the hand-over JSON v2."""
import hashlib
import json
import os

from srdp_lifecycle import handover, preflight


def rec(name, part_number='', description='', material='', **kw):
    base = dict(id=name, name=name, part_number=part_number, description=description, material=material,
                material_soft=False, is_root=False, has_children=False, source_override='', kind_override='')
    base.update(kw)
    return base


# ---- pre-flight ------------------------------------------------------------------------------------

def test_preflight_lists_each_missing_field():
    probs = preflight.check([
        rec('Top', 'ASY-0001', 'Frame', is_root=True, has_children=True),   # assembly: no material needed
        rec('Bracket', '', 'Bracket', 'Aluminum 6061'),                     # no number
        rec('Plate', 'PRT-0002', '', 'Steel'),                              # no description
        rec('Pin', 'PRT-0003', 'Pin', ''),                                  # no material
        rec('Arm', 'PRT-0004', 'Arm', 'Steel', material_soft=True),         # Fusion's default material only
        rec('Collar', '6435K13', 'Shaft collar'),                           # bought: fine without material
        rec('SHCS M3x8', '', 'Screw'),                                      # bought, no maker number
        rec('Odd', 'X-12', 'Odd', 'Steel', source_override='made'),         # made but not a vault number
    ])
    got = sorted((p['component'], p['problem']) for p in probs if not p['problem'].startswith('file name'))
    assert got == sorted([
        ('Bracket', 'no part number'),
        ('Plate', 'no description'),
        ('Pin', 'no material'),
        ('Arm', 'no material'),
        ('SHCS M3x8', 'no maker number'),
        ('Odd', 'legacy part number X-12, not a vault number'),
    ])


def test_preflight_clean_design_has_no_problems():
    assert preflight.check([rec('PRT-0003 PIN, DOWEL', 'PRT-0003', 'Pin, dowel', 'Steel', is_root=True)]) == []


# ---- STEP fingerprint and schema --------------------------------------------------------------------

def _step(tmp_path, schema, body='DATA;\nENDSEC;\n'):
    p = tmp_path / 'm.step'
    p.write_text("ISO-10303-21;\nHEADER;\nFILE_SCHEMA (('%s'));\nENDSEC;\n%s" % (schema, body), encoding='ascii')
    return str(p)


def test_sha256_matches_hashlib(tmp_path):
    p = _step(tmp_path, 'AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }')
    assert handover.sha256_file(p) == hashlib.sha256(open(p, 'rb').read()).hexdigest()


def test_step_schema_is_read_from_the_file(tmp_path):
    assert handover.step_protocol(_step(tmp_path, 'AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }')) == 'AP242'
    assert handover.step_protocol(_step(tmp_path, 'AUTOMOTIVE_DESIGN { 1 0 10303 214 3 1 1 }')) == 'AP214'
    assert handover.step_protocol(_step(tmp_path, 'CONFIG_CONTROL_DESIGN')) == 'AP203'
    assert handover.step_protocol(_step(tmp_path, 'SOMETHING_ELSE')) is None
    (tmp_path / 'x.step').write_text('no header', encoding='ascii')
    assert handover.step_protocol(str(tmp_path / 'x.step')) is None


# ---- children from sr-export's bom.json -------------------------------------------------------------

def sidecar():
    """sr-export bom.json: quantities are totals over every level; occurrence paths show the level."""
    return {'schema': 'sr-bom-sidecar', 'schema_version': 1, 'components': [
        {'id': 'c1', 'name': 'Bracket', 'part_number': 'PRT-0001', 'description': 'Bracket', 'material': 'Al',
         'quantity': 3, 'is_assembly': False, 'occurrences': ['Bracket:1', 'Bracket:2', 'Arm:1+Bracket:1']},
        {'id': 'c2', 'name': 'Arm', 'part_number': 'SUB-0001', 'description': 'Arm', 'material': '',
         'quantity': 1, 'is_assembly': True, 'occurrences': ['Arm:1']},
        {'id': 'c3', 'name': 'SHCS M3x8', 'part_number': '91292A111', 'description': 'Screw', 'material': '',
         'quantity': 6, 'is_assembly': False,
         'occurrences': ['SHCS M3x8:1', 'SHCS M3x8:2', 'SHCS M3x8:3', 'SHCS M3x8:4', 'Arm:1+SHCS M3x8:1',
                         'Arm:1+SHCS M3x8:2']},
        {'id': 'c4', 'name': 'Their housing', 'part_number': 'ACME-77', 'description': 'Housing', 'material': '',
         'quantity': 1, 'is_assembly': False, 'occurrences': ['Their housing:1']},
        {'id': 'c5', 'name': 'Pin', 'part_number': 'PRT-0009', 'description': 'Pin', 'material': 'Steel',
         'quantity': 2, 'is_assembly': False, 'occurrences': ['Arm:1+Pin:1', 'Arm:1+Pin:2']},
    ]}


def test_children_are_direct_children_with_their_own_qty():
    kids = handover.children_from_sidecar(sidecar(), overrides={'c4': {'source': 'customer'}})
    assert kids == [
        {'part_number': 'PRT-0001', 'qty': 2, 'source': 'made', 'kind': 'PRT', 'description': 'Bracket'},
        {'part_number': 'SUB-0001', 'qty': 1, 'source': 'made', 'kind': 'SUB', 'description': 'Arm'},
        {'part_number': '91292A111', 'qty': 4, 'source': 'bought', 'kind': None, 'description': 'Screw'},
        {'part_number': 'ACME-77', 'qty': 1, 'source': 'customer', 'kind': None, 'description': 'Housing'},
    ]


def test_single_part_has_no_children():
    one = {'components': [{'id': 'r', 'name': 'Pin', 'part_number': 'PRT-0009', 'description': 'Pin',
                           'quantity': 1, 'is_assembly': False, 'occurrences': []}]}
    assert handover.children_from_sidecar(one) == []


# ---- the hand-over record -----------------------------------------------------------------------------

def test_build_handover_v2(tmp_path):
    step = _step(tmp_path, 'AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF')
    bom = tmp_path / 'm.bom.json'
    bom.write_text('{}', encoding='utf-8')
    item = rec('Top', 'ASY-0001', 'Frame', is_root=True, has_children=True)
    twice = handover.children_from_sidecar(sidecar(), {c['id']: {'pieces': 2} for c in sidecar()['components']})
    assert [k['qty'] for k in twice] == [2 * k['qty'] for k in handover.children_from_sidecar(sidecar())]
    kids = handover.children_from_sidecar(sidecar())
    h = handover.build(item, step, files={'bom_json': str(bom)}, children=kids, render_mode='Exact Lines')
    fp = hashlib.sha256(open(step, 'rb').read()).hexdigest()
    assert h['schema'] == 'sparkcad-handover' and h['schema_version'] == 2
    assert (h['kind'], h['part_number'], h['description'], h['rev']) == ('ASY', 'ASY-0001', 'Frame', '')
    assert h['status'] == 'ready'
    assert h['render_mode'] == 'Exact Lines'
    assert h['step_sha256'] == fp and h['step_protocol'] == 'AP242'
    assert h['files'] == [
        {'role': 'step', 'name': 'm.step', 'sha256': fp, 'made_from': None, 'protocol': 'AP242'},  # ADR-076
        {'role': 'bom_json', 'name': 'm.bom.json', 'sha256': hashlib.sha256(b'{}').hexdigest(), 'made_from': fp},
    ]
    assert h['children'] == kids
    assert h['drawing_source'] is None
    assert handover.validate(h) == []


def test_two_exports_of_one_model_carry_the_same_model_print(tmp_path):
    def record(name, stamp, size):
        step = tmp_path / name
        step.write_text("ISO-10303-21;\nHEADER;\nFILE_NAME('%s','%s');\nENDSEC;\nDATA;\n#1=PRODUCT('%s','','',());\n"
                        "#2=CARTESIAN_POINT('',(0.,0.,%s));\nENDSEC;\n" % (name, stamp, name, size), encoding='utf-8')
        return handover.build(rec('Top', 'PRT-0001', 'Plate', is_root=True), str(step))
    first, again = record('a.step', '2026-12-22T08:00:00', '5.'), record('b.step', '2026-12-22T09:00:00', '5.')
    assert first['step_sha256'] != again['step_sha256'] and first['model_sha256'] == again['model_sha256']
    assert record('c.step', '2026-12-22T08:00:00', '6.')['model_sha256'] != first['model_sha256']


def test_handover_is_draft_without_vault_numbers(tmp_path):
    step = _step(tmp_path, 'AUTOMOTIVE_DESIGN')
    no_number = handover.build(rec('Top', '', 'Frame', is_root=True, has_children=True), step)
    assert no_number['status'] == 'draft' and no_number['part_number'] == ''
    assert 'item has no vault part number' in no_number['draft_reasons']
    kid_missing = [{'part_number': '', 'qty': 1, 'source': 'made', 'kind': 'PRT', 'description': 'X'}]
    h = handover.build(rec('Top', 'ASY-0001', 'Frame', is_root=True, has_children=True), step, children=kid_missing)
    assert h['status'] == 'draft'
    assert 'a made child has no vault part number' in h['draft_reasons']


def test_validate_catches_broken_records(tmp_path):
    step = _step(tmp_path, 'AP242_X')
    h = handover.build(rec('Top', 'ASY-0001', 'Frame', is_root=True, has_children=True), step)
    bad = dict(h, step_sha256='abc', children=[{'part_number': 'PRT-0001', 'qty': 0, 'source': 'made'}])
    probs = handover.validate(bad)
    assert 'step_sha256 is not a sha256' in probs
    assert 'child PRT-0001 has a bad qty' in probs


def test_write_uses_part_number_name(tmp_path):
    step = _step(tmp_path, 'AP242_X')
    h = handover.build(rec('Top', 'ASY-0001', 'Frame', is_root=True, has_children=True), step)
    path = handover.write(h, str(tmp_path), 'ASY-0001')
    assert os.path.basename(path) == 'ASY-0001.sparkcad.json'
    assert json.load(open(path, encoding='utf-8')) == h
