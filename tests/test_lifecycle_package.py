"""Save to vault (lifecycle step 6): outputs checklist by part type, outside maker files, the package folder."""
import hashlib
import json
import os

import pytest

from srdp_lifecycle import handover, package
from srdp_lifecycle.vault_client import VaultError
from fake_vault import FakeVault


def _sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def make(tmp_path, pn='PRT-0001', kind='PRT'):
    src = tmp_path / 'src'
    src.mkdir()
    step = src / 'model.step'
    step.write_text("ISO-10303-21;\nHEADER;\nFILE_SCHEMA (('AP242_X'));\nENDSEC;\n", encoding='ascii')
    item = dict(id='r', name='Bracket', part_number=pn, description='Bracket', material='Al', material_soft=False,
                is_root=True, has_children=kind in ('ASY', 'SUB'), source_override='', kind_override=kind)
    h = handover.build(item, str(step))
    files = {}
    for role, name, text in (('drawing_pdf', 'model.pdf', '%PDF'), ('dxf', 'model.dxf', '0\nEOF'),
                             ('nc', 'op1.nc', 'G0 X0'), ('gcode', 'part.gcode', 'G1 X1'),
                             ('parts_list', 'parts.csv', 'item,qty')):
        p = src / name
        p.write_text(text, encoding='ascii')
        files[role] = str(p)
    files['step'] = str(step)
    return h, files


def test_default_outputs_and_shop_file_roles():
    assert package.default_outputs('part') == ['drawing_pdf']         # no engine DXF (ADR-127)
    assert package.default_outputs('assembly') == ['drawing_pdf', 'parts_list']
    assert package.by_role(['p.DXF', 'a.tap', 'b.gcode', 'c.gcode.3mf', 'd.mpf', 'setup.pdf', 'noext']) == {
        'dxf': ['p.DXF'], 'nc': ['a.tap'], 'gcode': ['b.gcode'], 'print_3mf': ['c.gcode.3mf'],
        'shop_file': ['d.mpf', 'setup.pdf', 'noext']}
    assert package.by_role(None) == {}
    package.check_attached(['p.dxf', 'a.tap', 'b.gcode', 'c.gcode.3mf', 'd.mpf', 'e.txt', 'f.lbrn2'])     # one of each (ADR-261)
    for two in (['a.dxf', 'b.dwg'], ['a.mpf', 'b.MPF'], ['a.xlsx', 'b.csv'], ['noext', 'other']):
        with pytest.raises(package.PackageError, match='one file of a kind'):
            package.check_attached(two)
    assert set(package.ROLE_EXT['step'] + package.ROLE_EXT['f3d'] + package.ROLE_EXT['drawing_source']) < set(package.SENT_BY_ITSELF)
    assert set(package.OUTSIDE_ROLES) == {'dxf', 'nc', 'gcode', 'print_3mf', 'shop_file'}   # Fusion's DXF is attached, never made


def test_role_accepts_only_its_file_types():
    assert package.role_fits('nc', 'a.NC') and package.role_fits('gcode', 'b.gcode')
    assert not package.role_fits('gcode', 'b.nc')
    assert not package.role_fits('drawing_pdf', 'x.dxf')
    assert package.role_fits('dxf', 'PLATE.DXF') and not package.role_fits('dxf', 'plate.pdf')


def test_build_package_copies_files_and_records_fingerprints(tmp_path):
    h, files = make(tmp_path)
    out = tmp_path / 'out'
    folder, rec = package.build_package(str(out), h, files, ['drawing_pdf', 'dxf', 'nc'])
    assert os.path.basename(folder) == 'PRT-0001'
    names = sorted(os.listdir(folder))
    assert names == sorted(['PRT-0001.sparkcad.json', 'model.step', 'model.pdf', 'model.dxf', 'op1.nc'])
    fp = h['step_sha256']
    by_role = {f['role']: f for f in rec['files']}
    assert set(by_role) == {'step', 'drawing_pdf', 'dxf', 'nc'}
    assert by_role['nc'] == {'role': 'nc', 'name': 'op1.nc', 'sha256': _sha(files['nc']), 'made_from': fp}
    assert by_role['step']['made_from'] is None
    assert json.load(open(os.path.join(folder, 'PRT-0001.sparkcad.json'), encoding='utf-8')) == rec
    assert 'gcode' not in by_role                                  # not ticked, not copied


def test_a_3mf_or_sliced_gcode_3mf_attaches_as_a_print_file(tmp_path):
    """IAP Soft Goods pilot (2026-12-09): an MJF .3mf and a Bambu .gcode.3mf could not be attached."""
    assert package.role_fits('print_3mf', 'lid.3mf') and package.role_fits('print_3mf', 'lid.gcode.3MF')
    assert not package.role_fits('print_3mf', 'lid.gcode') and not package.role_fits('gcode', 'lid.gcode.3mf')
    h, files = make(tmp_path)
    for name in ('lid.3mf', 'lid.gcode.3mf'):
        printed = tmp_path / 'src' / name
        printed.write_bytes(b'PK\x03\x04')
        folder, rec = package.build_package(str(tmp_path / ('o-' + name)), h, dict(files, print_3mf=str(printed)),
                                            ['drawing_pdf', 'print_3mf'])
        entry = [f for f in rec['files'] if f['role'] == 'print_3mf']
        assert [f['name'] for f in entry] == [name] and entry[0]['made_from'] == h['step_sha256']
        assert name in os.listdir(folder)


def test_build_package_refuses_missing_or_wrong_files(tmp_path):
    h, files = make(tmp_path)
    with pytest.raises(package.PackageError, match='3D print G-code was not made'):
        package.build_package(str(tmp_path / 'o1'), h, dict(files, gcode=''), ['drawing_pdf', 'gcode'])
    with pytest.raises(package.PackageError, match='is not a CNC program .*attach the right file'):
        package.build_package(str(tmp_path / 'o2'), h, dict(files, nc=files['gcode']), ['drawing_pdf', 'nc'])


def test_build_package_refuses_a_draft(tmp_path):
    h, files = make(tmp_path, pn='')
    with pytest.raises(package.PackageError, match='draft'):
        package.build_package(str(tmp_path / 'o'), h, files, ['drawing_pdf'])


def test_build_package_refuses_a_changed_model(tmp_path):
    h, files = make(tmp_path)
    with open(files['step'], 'a', encoding='ascii') as f:
        f.write('DATA;\n')                                            # model re-exported after Make drawing
    with pytest.raises(package.PackageError, match='STEP changed'):
        package.build_package(str(tmp_path / 'o'), h, files, ['drawing_pdf'])


def test_upload_through_the_fake_vault(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    issued = vault.reserve('PRT', 1, 'dan')
    h, files = make(tmp_path, pn=issued[0])
    folder, rec = package.build_package(str(tmp_path / 'out'), h, files, ['drawing_pdf'])
    res = vault.upload(folder, rec)
    assert res['status'] == 'in work' and res['part_number'] == issued[0]
    stored = res['stored']
    assert sorted(os.listdir(stored)) == sorted(os.listdir(folder))


def test_fake_vault_refuses_numbers_it_did_not_issue(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    h, files = make(tmp_path, pn='PRT-0042')
    folder, rec = package.build_package(str(tmp_path / 'out'), h, files, ['drawing_pdf'])
    with pytest.raises(VaultError, match='not issued'):
        vault.upload(folder, rec)
