"""ADR-170: after Save to vault the browser opens sparkCAD on that item, and only when the save reached the vault."""
import os

import pytest

from drawing_editor.session import Session
from fake_vault import FakeVault
from generate_sheet import build_drawing
from srdp_lifecycle import flow, vault_client
from test_drawing_job import Side, _run

BASE = 'https://vault.example'


class Vault(object):
    base_url = BASE
    item_url = vault_client.HttpVault.item_url

    def __init__(self, error=None):
        self.error = error

    def upload(self, folder, record):
        if self.error:
            raise self.error
        return {'status': 'in work'}


def editor(tmp_path, monkeypatch, vault):
    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))
    side = Side(tmp_path, client=FakeVault(str(tmp_path / 'fv')))
    side.renamed = True
    work = str(tmp_path / 'work')
    _run(work, side)
    ses = Session(build_drawing(work), path=os.path.join(work, 'drawing.json'), work=flow.load_work(work))
    ses.vault_client = vault
    ses.pages = []
    ses.open_web = lambda url: ses.pages.append(url) or True
    return ses


def test_a_save_opens_sparkcad_on_the_item(tmp_path, monkeypatch):
    ses = editor(tmp_path, monkeypatch, Vault())
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert ses.pages == [BASE + '/spark_cad/?item=ASY-0001'] == [out['sparkcad_url']]
    assert out['uploaded'] and out['opened'] is True


def test_nothing_opens_when_the_save_did_not_reach_the_vault(tmp_path, monkeypatch):
    ses = editor(tmp_path, monkeypatch, Vault(vault_client.VaultUnavailable('no vault today')))
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert not out['uploaded'] and ses.pages == [] and 'sparkcad_url' not in out
    ses.vault_client = Vault(vault_client.VaultError('the vault refused'))
    with pytest.raises(ValueError):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    assert ses.pages == []


def test_a_browser_that_does_not_open_leaves_the_save_done_and_the_button(tmp_path, monkeypatch):
    ses = editor(tmp_path, monkeypatch, Vault())

    def broken(url):
        raise OSError('no browser')
    ses.open_web = broken
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert out['uploaded'] and out['opened'] is False and out['sparkcad_url'].endswith('?item=ASY-0001')


def test_the_link_is_safe_text():
    assert Vault().item_url('A B&c=1') == BASE + '/spark_cad/?item=A+B%26c%3D1'
    assert Vault().item_url('') == ''
