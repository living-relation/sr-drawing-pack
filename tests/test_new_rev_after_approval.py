"""New Rev after sparkCAD approved the last rev (ADR-178): the editor asks sparkCAD and writes the approval date."""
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


def _row(doc):
    return doc['revlog'][-1]


def test_a_released_rev_is_no_draft_from_the_moment_the_drawing_opens(tmp_path):
    """Work Fusion, 2026-12-25: after a release and Start change the last rev still said "(draft)" with a Remove button, and
    Checks advised to remove it."""
    ses = _session(tmp_path)
    ses._engine('set_title', {'field': 'title', 'value': 'CLAMP'})
    ses.vault_client.released = {'PRT-0034': {'D': '2026-12-21'}}
    ses.dirty = False
    ses.take_approvals()                        # the server, when the drawing opens
    assert _row(ses.doc) == dict(_row(ses.doc), rev='D', date='21/12/26') and 'draft' not in _row(ses.doc)
    assert not ses.dirty and len(ses.undo_stack) == 1        # nothing to save, and no step to undo
    with pytest.raises(ValueError, match='only a rev that is not approved yet'):
        ses.command('remove_rev', {'rev': 'D'})
    ses.command('undo')
    assert 'draft' not in _row(ses.doc) and ses.doc['properties'].get('title') != 'CLAMP'
    ses.command('redo')
    assert 'draft' not in _row(ses.doc) and ses.doc['properties']['title'] == 'CLAMP'


@pytest.mark.parametrize('how', ['look', 'open', 'sign_in'])
def test_every_way_to_a_drawing_asks_for_the_approval(tmp_path, how):
    from drawing_editor import docio
    ses = _session(tmp_path)
    ses.vault_client.released = {'PRT-0034': {'D': '2026-12-21'}}
    if how == 'look':
        ses._look_at_rev()                      # after a Rebuild, from the vault, and as the Save to vault window opens
    elif how == 'open':
        docio.save(ses.doc, ses.path)
        ses.command('open', {'path': ses.path})
    else:
        class Gate(object):
            client = ses.vault_client
            sign_in = can_edit = check = lambda self, *_a: True

            def vault_client(self):
                return self.client
        ses.access = Gate()
        ses._sign_in({})
    assert 'draft' not in _row(ses.doc)


def test_nobody_signed_in_is_no_error(tmp_path):
    from drawing_editor.access import AccessError
    ses = _session(tmp_path)

    class Gate(object):
        def vault_client(self):
            raise AccessError('Sign in first')
    ses.access = Gate()
    assert ses.take_approvals() == '' and _row(ses.doc)['draft']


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
