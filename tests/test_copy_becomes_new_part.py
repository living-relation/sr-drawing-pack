"""ADR-337: a copy of a vault item becomes a new part. Fusion's own properties are the home of its number and description: what was
changed there is shown to confirm or edit, and the answer is written into the same properties."""
import importlib
import sys
import types

import pytest

import drawing_job
import lifecycle_fusion as lf
from fake_vault import FakeVault
from srdp_lifecycle import copies, flow, naming, own_record
from test_number_from_another_vault import LidSide, _lid


class Vault(FakeVault):
    """PRT-0034 is saved from the file urn:first; `other`: numbers saved from other files."""
    other = {}

    def descriptions(self):
        return {'PRT-0034': 'Plate'}

    def checkout_state(self, number):
        file = {'PRT-0034': 'urn:first', **self.other}.get(number, '')
        return {'known': bool(file), 'mine': False, 'fusion_file': file}


@pytest.fixture
def vault(tmp_path, monkeypatch):
    monkeypatch.setattr(own_record, 'look', lambda *_a: ('own', 'm1', '', ''))
    monkeypatch.setattr(own_record, '_used', lambda *_a: '')
    monkeypatch.setattr(own_record, '_hub', lambda: 'hub')
    made = Vault(str(tmp_path / 'v'), ['PRT-0034'])
    made.reserve('PRT', 1, 'dan')           # PRT-0001: given out, nothing saved under it
    made.calls.clear()
    return made


def _copy(number, description, name='PRT-0034 PLATE'):
    copy = _lid(number, name, vault_file='urn:first', vault_number='PRT-0034')
    copy.rootComponent.description = description
    return copy


def _click(tmp_path, vault, copy, typed='PLATE, LONG'):
    """(the window's rows, the work record or None after Not now)"""
    state, work, side, asked = drawing_job.fresh_state(), str(tmp_path / 'work'), LidSide(tmp_path, vault, copy), []
    while state['phase'] != 'done':
        if state['phase'] == 'approve':
            asked += state['rows']
            assert drawing_job.a_copy(state)
            state = drawing_job.answered(state, {r['id']: {'description': typed or r['description']} for r in state['rows']})
        else:
            state = drawing_job.step(state, work, side)
    return asked, flow.load_work(work)


def _properties(copy):
    root = copy.rootComponent
    return root.partNumber, root.description, root.name, lf.file_note(copy)['number']


@pytest.mark.parametrize('number, taken', [('PRT-0001', 0), ('PRT-0002', 1), ('', 1), ('PLATE-NEW', 1)])
def test_what_was_changed_in_fusion_is_shown_to_confirm(tmp_path, vault, number, taken):
    """A number the vault gave out, the next one it gives, none, or words of the engineer's own. Dan: "The pop-up should appear
    regardless. So you can confirm what's there and edit if needed"."""
    copy = _copy(number, 'Plate, long')
    (row,), data = _click(tmp_path, vault, copy, typed=None)
    new = 'PRT-0001' if number == 'PRT-0001' else 'PRT-0002'
    assert row['copy_ready'] and row['number'] == new and row['description'] == 'PLATE, LONG' and len(vault.calls) == taken
    assert _properties(copy) == (new, 'PLATE, LONG', new + ' PLATE, LONG', new)
    assert data['records'][0]['part_number'] == new and data['records'][0]['description'] == 'PLATE, LONG'
    assert not lf.is_copy(copy)


@pytest.mark.parametrize('number, description, taken', [
    ('PRT-0034', 'Plate', ''),              # nothing changed
    ('PRT-0034', 'Plate, long', ''),        # still the first part's number
    ('PRT-0001', 'PLATE', ''),              # still the first part's description
    ('PRT-0100', 'Plate, long', 'PRT-0100'),        # another part's number
    ('PRT-0900', 'Plate, long', 'PRT-0900')])       # never given out, and not the next one
def test_what_is_missing_is_asked_and_goes_into_the_properties(tmp_path, vault, number, description, taken):
    vault.other = {'PRT-0100': 'urn:else'}
    vault.given = list(vault.given) + ['PRT-0100']
    copy = _copy(number, description)
    (row,), data = _click(tmp_path, vault, copy)
    new = 'PRT-0001' if number == 'PRT-0001' else 'PRT-0002'
    assert (row['copy_of'], row['number'], row['copy_said'], row['copy_taken']) == ('PRT-0034', new, 'PLATE', taken)
    assert _properties(copy) == (new, 'PLATE, LONG', new + ' PLATE, LONG', new)
    assert data['records'][0]['part_number'] == new


class Stubborn:
    """The top component of a file whose properties do not take what is written into `field`."""

    def __init__(self, root, field):
        self.__dict__.update(root=root, field=field)

    def __getattr__(self, name):
        return getattr(self.root, name)

    def __setattr__(self, name, value):
        if name != self.field:
            setattr(self.root, name, value)


@pytest.mark.parametrize('field, says', [('partNumber', 'shows part number PRT-0034'), ('description', 'is "Plate", not "PLATE, LONG"')])
def test_the_save_waits_until_the_properties_read_back_right(tmp_path, vault, field, says):
    copy = _copy('PRT-0034', 'Plate')
    copy.rootComponent = Stubborn(copy.rootComponent, field)
    _asked, data = _click(tmp_path, vault, copy)
    assert [b for b in flow.vault_blockers(data) if says in b], flow.vault_blockers(data)


def test_the_first_parts_description_is_not_taken_again():
    copied = ('PRT-0034', 'Bracket, motor')
    assert 'PRT-0034' in naming.problem('PRT-0050', 'bracket,motor', 'x', copied)
    assert naming.problem('PRT-0050', 'BRACKET, MOTOR, LONG', 'x', copied) == ''
    assert naming.problem('PRT-0050', 'BRACKET, MOTOR', 'x', ('PRT-0034', '')) == ''        # sparkCAD did not say


def test_only_a_copy_is_marked_and_a_number_from_sr_bom_is_left_alone():
    rec = {'id': 'a', 'part_number': 'PRT-0050', 'description': 'PLATE', 'is_root': True}
    for one in (rec, dict(rec, copy_of='PRT-0034', numbered_here=True), dict(rec, copy_of='PRT-0034', part_number='')):
        assert copies.mark([one], {'PRT-0034': 'PLATE'}) == [one]
    assert copies.typed_number(dict(rec, copy_of='PRT-0034', copy_shows='PRT-0051'), None, 'urn:lid') == ''


@pytest.fixture
def window(monkeypatch):
    fake = types.ModuleType('adsk.core')
    monkeypatch.setitem(sys.modules, 'adsk', types.ModuleType('adsk'))
    sys.modules['adsk'].core = fake
    monkeypatch.setitem(sys.modules, 'adsk.core', fake)
    monkeypatch.delitem(sys.modules, 'rename_dialog', raising=False)
    yield importlib.import_module('rename_dialog')
    sys.modules.pop('rename_dialog', None)


def test_the_window_says_what_the_file_was_copied_from(window):
    row = {'copy_of': 'PRT-0034', 'copy_said': 'PLATE', 'copy_taken': '', 'copy_ready': False}
    text = window._copy_words([{}, row])
    assert 'copy of <b>PRT-0034</b>' in text and 'check it out' in text and 'not free' not in text
    assert '<b>PRT-0100</b>, typed there, is not free' in window._copy_words([dict(row, copy_taken='PRT-0100')])
    assert 'Check its number and description' in window._copy_words([dict(row, copy_ready=True)])


@pytest.mark.parametrize('state, typed', [(('own', 'm1', '', ''), True), (('copy', 'm1', '', ''), False), (('own', '', '', ''), False)])
def test_the_holder_types_another_vault_number_for_a_new_part(monkeypatch, state, typed):
    """A number that came along from a file that shares the record was typed by nobody here."""
    monkeypatch.setattr(own_record, 'look', lambda *_a: state)
    assert lf.typed_anew(_copy('PRT-0050', '')) is typed and not lf.typed_anew(_copy('PRT-0034', ''))
