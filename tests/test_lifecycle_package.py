"""Save to vault (lifecycle step 6): outputs checklist by part type, shop files, the package folder."""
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
                             ('print_3mf', 'model.3mf', 'PK'),
                             ('parts_list', 'parts.csv', 'item,qty')):
        p = src / name
        p.write_text(text, encoding='ascii')
        files[role] = str(p)
    files['step'] = str(step)
    return h, files


def test_default_outputs_and_file_types():
    assert package.default_outputs('part') == ['drawing_pdf']         # no engine DXF (ADR-127)
    assert package.default_outputs('assembly') == ['drawing_pdf', 'parts_list']
    assert not package.role_fits('drawing_pdf', 'x.dxf')
    assert package.role_fits('dxf', 'PLATE.DXF') and not package.role_fits('dxf', 'plate.pdf')
    assert package.role_fits('print_3mf', 'lid.3mf')


def test_no_role_takes_a_file_that_changes_every_run():
    """Daniel 2026-12-24 (ADR-306): sliced files, nests and machine programs stay at the machine."""
    for name in ('a.gcode', 'a.bgcode', 'a.gco', 'a.g', 'a.gcode.3mf', 'a.GCODE.3MF', 'a.nc', 'a.tap', 'a.lbrn2', 'noext'):
        assert not [r for r in package.ROLE_EXT if package.role_fits(r, name)], name


def test_build_package_copies_files_and_records_fingerprints(tmp_path):
    h, files = make(tmp_path)
    out = tmp_path / 'out'
    folder, rec = package.build_package(str(out), h, files, ['drawing_pdf', 'dxf'])
    assert os.path.basename(folder) == 'PRT-0001'
    names = sorted(os.listdir(folder))
    assert names == sorted(['PRT-0001.sparkcad.json', 'model.step', 'model.pdf', 'model.dxf'])
    fp = h['step_sha256']
    by_role = {f['role']: f for f in rec['files']}
    assert set(by_role) == {'step', 'drawing_pdf', 'dxf'}
    assert by_role['dxf'] == {'role': 'dxf', 'name': 'model.dxf', 'sha256': _sha(files['dxf']), 'made_from': fp}
    assert by_role['step']['made_from'] is None
    assert json.load(open(os.path.join(folder, 'PRT-0001.sparkcad.json'), encoding='utf-8')) == rec
    assert 'print_3mf' not in by_role                                  # not ticked, not copied


def test_build_package_refuses_missing_or_wrong_files(tmp_path):
    h, files = make(tmp_path)
    with pytest.raises(package.PackageError, match='3D print file .* was not made'):
        package.build_package(str(tmp_path / 'o1'), h, dict(files, print_3mf=''), ['drawing_pdf', 'print_3mf'])
    with pytest.raises(package.PackageError, match='is not a Cut file .*click Rebuild'):
        package.build_package(str(tmp_path / 'o2'), h, dict(files, dxf=files['print_3mf']), ['drawing_pdf', 'dxf'])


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
