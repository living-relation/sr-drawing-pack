"""The first save to the vault starts the rev log by itself and signs with the sparkCAD user's initials (ADR-179)."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'SRDrawing'))

from drawing_editor.session import Session  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.formats import field_text  # noqa: E402
from sheet2d.model import DrawingDocument, resolved_title  # noqa: E402
from sheet2d.revmarks import vault_copy  # noqa: E402
from sheet2d.settings import initials_from  # noqa: E402


class Gate(object):
    def __init__(self, name='', email=''):
        self.name, self.email = name, email


@pytest.fixture(autouse=True)
def no_pc_setting(monkeypatch, tmp_path):
    monkeypatch.setattr('sheet2d.settings.read_initials', lambda *a, **k: '')


def test_initials_are_worked_out_as_sparkcad_does():
    assert initials_from('Dana R. Example') == 'DRE'
    assert initials_from('Intake Test', 'x.y@spark.test') == 'IT'
    assert initials_from('', 'jane.doe@spark.test') == 'JD'
    assert initials_from('Mary-Ann Lee Smith Jones') == 'MAL'
    assert initials_from('Cher') == '' and initials_from() == ''


def _ses(gate):
    ses = Session(execute(None, 'add_sheet', {'size': 'B'})['document'])
    ses.access = gate
    return ses


def test_the_first_save_writes_rev_a_and_who_drew_it():
    ses = _ses(Gate('Intake Test', 'it@spark.test'))
    ses._first_rev()
    row = ses.doc['revlog'][0]
    assert (row['rev'], row['desc'], row['by']) == ('A', 'Initial', 'IT')
    ses._first_rev()
    assert len(ses.doc['revlog']) == 1

    def drawn(doc):
        d = DrawingDocument.from_dict(doc)
        info = resolved_title(d, d.sheets[0], 1, 1)
        return info['drawn'], field_text('date', info)
    assert drawn(ses.doc) == drawn(vault_copy(ses.doc)) == ('IT', '')        # DATE waits for the approval (ADR-306)


def test_a_drawing_with_a_letter_but_no_rows_gets_its_rev_a_row():
    ses = _ses(Gate('Intake Test', 'it@spark.test'))
    ses.doc['properties']['rev'] = 'A'
    ses._first_rev()
    assert [r['rev'] for r in ses.doc['revlog']] == ['A']


def test_drawn_by_is_never_blank_in_the_vault():
    ses = _ses(Gate('Intake Test', 'it@spark.test'))
    ses._drawn_by()
    assert ses.doc['properties']['drawn'] == 'IT'
    nameless = _ses(Gate('Cher', 'cher@spark.test'))
    with pytest.raises(ValueError, match='DRAWN BY is blank'):
        nameless._drawn_by()


def test_new_rev_and_the_vaults_pdf_blank_the_last_approval():
    ses = _ses(Gate('Intake Test', 'it@spark.test'))
    ses._first_rev()
    doc = execute(ses.doc, 'approve_rev', {'rev': 'A', 'date': '2027-01-15'})['document']
    doc['properties'].update(approved='RB', approved_date='2027-01-15')
    vault, new = vault_copy(doc)['properties'], execute(doc, 'new_rev', {'by': 'IT'})['document']['properties']
    assert [p['approved'] + p['approved_date'] for p in (vault, new)] == ['', '']


def test_unknown_initials_are_asked_for_and_nothing_is_saved():
    ses = _ses(Gate('Cher', 'cher@spark.test'))
    with pytest.raises(ValueError, match='initials'):
        ses._first_rev()
    assert not ses.doc.get('revlog')


def test_rev_a_takes_the_approval_date_at_its_first_release():
    """ADR-148, picked 2026-12-19: the vault's PDF leaves the cell blank for sparkCAD's stamp, and the drawing keeps it."""
    from sheet2d.stampmap import stamp_map
    ses = _ses(Gate('Intake Test', 'it@spark.test'))
    ses._first_rev()
    assert vault_copy(ses.doc)['revlog'][0]['date'] == ''
    cell = stamp_map(DrawingDocument.from_dict(ses.doc))['pages'][0]['fields']['revdate']
    assert cell['blank'] and cell['rev'] == 'A'
    doc = execute(ses.doc, 'approve_rev', {'rev': 'A', 'date': '2027-01-15'})['document']
    assert doc['revlog'][0]['date'] == '15/01/27' and 'draft' not in doc['revlog'][0]
