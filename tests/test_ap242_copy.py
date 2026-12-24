"""ADR-076: next to Fusion's AP214 STEP an AP242 copy is written with the engine's STEP tools, and the hand-over records
both, the fingerprint still taken from the AP214 file."""
import os

import pytest


def _ap214_step(tmp_path):
    pytest.importorskip('OCP')
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    Interface_Static.SetCVal_s('write.step.schema', 'AP214IS')
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(10.0, 20.0, 30.0).Shape(), STEPControl_AsIs)
    path = tmp_path / 'ASY-0001.step'
    assert writer.Write(str(path)) == 1
    return str(path)


def test_the_ap242_copy_is_written_beside_the_ap214_step(tmp_path):
    from srdp_lifecycle import handover, stepcopy
    step = _ap214_step(tmp_path)
    assert handover.step_protocol(step) == 'AP214'
    before = handover.sha256_file(step)
    copy = stepcopy.ensure_ap242(step)
    assert copy == os.path.join(str(tmp_path), 'ASY-0001.ap242.step')
    assert handover.step_protocol(copy) == 'AP242'
    assert handover.sha256_file(step) == before  # the fingerprinted AP214 file is untouched
    from OCP.Interface import Interface_Static
    assert Interface_Static.CVal_s('write.step.schema') == 'AP214IS'  # the global setting is put back
    mtime = os.path.getmtime(copy)
    assert stepcopy.ensure_ap242(step) == copy and os.path.getmtime(copy) == mtime  # made once


def test_a_copy_that_is_not_ap242_is_refused(tmp_path, monkeypatch):
    from srdp_lifecycle import stepcopy
    step = _ap214_step(tmp_path)
    monkeypatch.setattr(stepcopy, 'SCHEMA', 'AP214IS')
    with pytest.raises(stepcopy.StepCopyError, match='AP242'):
        stepcopy.ensure_ap242(step)
    assert not os.path.exists(stepcopy.ap242_path(step))


def _vault_setup(tmp_path, monkeypatch):
    import test_drawing_job as tdj
    from srdp_lifecycle import flow
    from fake_vault import FakeVault
    side = tdj.Side(tmp_path, client=FakeVault(str(tmp_path / 'fv')))
    side.renamed = True     # named '<number> <description>' (ADR-090)
    work = str(tmp_path / 'work')
    tdj._run(work, side)
    return flow, flow.load_work(work), FakeVault(str(tmp_path / 'fv'))


def _pdf(tmp_path):
    pdf = tmp_path / 'x.pdf'
    pdf.write_bytes(b'%PDF-1.4\n')
    return {'drawing_pdf': str(pdf)}


def test_the_handover_records_both_steps_with_the_ap214_fingerprint(tmp_path, monkeypatch):
    from srdp_lifecycle import handover, stepcopy
    flow, work, vault = _vault_setup(tmp_path, monkeypatch)

    def fake_copy(step):
        out = stepcopy.ap242_path(step)
        with open(out, 'w', encoding='ascii') as f:
            f.write("ISO-10303-21;\nHEADER;\nFILE_SCHEMA (('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF'));\n")
        return out
    monkeypatch.setattr(stepcopy, 'ensure_ap242', fake_copy)
    res = flow.save_to_vault(work, _pdf(tmp_path), ['drawing_pdf'], {}, str(tmp_path / 'pk'), vault)
    rec = res['handover']
    files = {f['role']: f for f in rec['files']}
    assert rec['step_sha256'] == handover.sha256_file(work['step'])
    assert files['step']['name'] == 'ASY-0001.step' and files['step']['made_from'] is None
    assert files['step_ap242']['name'] == 'ASY-0001.ap242.step'
    assert files['step_ap242']['made_from'] == rec['step_sha256']
    assert files['step_ap242']['protocol'] == 'AP242'
    assert 'ASY-0001.ap242.step' in os.listdir(res['folder'])
    assert handover.validate(rec) == []


def test_without_the_step_tools_save_to_vault_still_works_and_says_so(tmp_path, monkeypatch):
    from srdp_lifecycle import stepcopy
    flow, work, vault = _vault_setup(tmp_path, monkeypatch)

    def no_tools(step):
        raise stepcopy.StepCopyError('the AP242 copy needs OCP (cadquery-ocp) in the Python SR Drawing uses')
    monkeypatch.setattr(stepcopy, 'ensure_ap242', no_tools)
    res = flow.save_to_vault(work, _pdf(tmp_path), ['drawing_pdf'], {}, str(tmp_path / 'pk'), vault)
    assert 'step_ap242' not in {f['role'] for f in res['handover']['files']}
    assert 'AP242 copy not written' in res['message'] and 'cadquery-ocp' in res['message']


def test_sr_drawing_starts_the_ap242_copy_in_the_background(tmp_path, monkeypatch):
    import sheet_job
    import test_draft_names as tdn
    from generate_sheet import generate
    monkeypatch.setattr(sheet_job, 'own_python', lambda *a, **k: 'own-python')   # set up (ADR-092)
    step = tmp_path / 'vault-inputs' / 'ASY-0007.step'
    step.parent.mkdir()
    step.write_text('ISO-10303-21;\n', encoding='ascii')
    tdn._read_folder(tmp_path, records=[tdn._root('ASY-0007')], step=str(step))
    calls = []
    generate(str(tmp_path), open_editor=True, popen=lambda argv: calls.append(argv) or 'proc')
    copy = [a for a in calls if a[1].endswith(os.path.join('srdp_lifecycle', 'stepcopy.py'))]
    assert copy and copy[0][2] == str(step)
