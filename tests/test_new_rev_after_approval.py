"""New Rev after sparkCAD approved the last rev (ADR-176): the editor asks sparkCAD and writes the approval date."""
import pytest
from fake_vault import FakeVault

from drawing_editor.session import Session
from sheet2d.commands import execute
from sheet2d.sample import build_sample
from srdp_lifecycle import vault_client


def _session(tmp_path):
    doc = execute(build_sample(), 'new_rev', {'by': 'DG', 'desc': 'Clamp hole moved'})['document']
    doc['properties']['pn'] = 'PRT-0034'
    ses = Session(doc, path=str(tmp_path / 'PRT-0034.srdrawing'))
    ses.vault_client = FakeVault(str(tmp_path / 'vault'))
    return ses


def test_an_approved_rev_lets_new_rev_start_and_its_row_takes_the_approval_date(tmp_path):
    ses = _session(tmp_path)
    ses.vault_client.released = {'PRT-0034': {'C': '2026-12-01', 'D': '2026-12-21'}}
    info = ses.command('new_rev_info', {})
    assert info['next'] == 'E' and not info['blocked']
    rows = {r['rev']: r for r in ses.doc['revlog']}
    assert rows['D']['date'] == '21/12/26' and 'draft' not in rows['D']
    ses.command('new_rev', {'by': 'DG', 'desc': 'Hole added'})
    assert ses.doc['revlog'][-1]['rev'] == 'E' and ses.doc['revlog'][-1]['draft']


def test_a_rev_still_waiting_says_what_to_do(tmp_path):
    ses = _session(tmp_path)
    info = ses.command('new_rev_info', {})
    assert info['blocked'] and info['reason'].startswith('Rev D is not approved yet. Approve it in sparkCAD')
    with pytest.raises(ValueError, match='not approved yet'):
        ses.command('new_rev', {'by': 'DG'})


def test_no_answer_from_sparkcad_is_said_and_changes_nothing(tmp_path):
    ses = _session(tmp_path)

    def down(_pn):
        raise vault_client.VaultUnavailable('vault not reachable')
    ses.vault_client.release_dates = down
    info = ses.command('new_rev_info', {})
    assert info['blocked'] and 'could not be asked' in info['reason'] and 'not reachable' in info['reason']
    assert ses.doc['revlog'][-1]['draft']
