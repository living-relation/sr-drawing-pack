"""The password is typed once (ADR-212, Daniel 2026-12-22): this PC remembers an Engineer's sparkCAD sign-in for its
Windows user, shared by Fusion and every editor window, until Sign out or until the platform no longer accepts it.
The fake platform is the one in test_vault_client.py; the protection here is a stand-in for Windows' own."""
import json
import os
import time

import pytest

from drawing_editor import access as acc
from srdp_lifecycle import kept_sign_in as kept
from srdp_lifecycle import vault_client as vc
from test_vault_client import KEY, S, server  # noqa: F401  (server is the fake platform fixture)

FAKE = (lambda raw: b'locked:' + raw[::-1], lambda raw: raw[len(b'locked:'):][::-1])


def _client(server, folder):
    return vc.HttpVault(server, KEY, store=kept.Store(str(folder), server, FAKE))


def _gate(server, folder):
    return acc.Access(lambda: _client(server, folder))


def _signed_in(server, folder, email='dan@spark.test'):
    v = _client(server, folder)
    v.login(email, 'pw')
    assert v.remember()
    return v


# ---- the file ----
def test_the_file_holds_no_password_and_nothing_readable(server, tmp_path):
    _signed_in(server, tmp_path)
    raw = open(os.path.join(str(tmp_path), kept.FILE_NAME), 'rb').read()
    for word in (b'dan@spark.test', b'refresh_token', b'access_token'):
        assert word not in raw                          # locked, not plain text
    import base64
    inside = json.loads(FAKE[1](base64.b64decode(raw)))
    assert set(inside) == {'vault', 'access_token', 'refresh_token', 'expires_at', 'email', 'signed_in_at'}
    assert 'pw' not in inside.values()                  # the password is never kept
    got = kept.Store(str(tmp_path), server, FAKE).load()
    assert got['email'] == 'dan@spark.test' and got['refresh_token']


def test_another_vault_address_or_a_broken_file_is_no_sign_in(server, tmp_path):
    _signed_in(server, tmp_path)
    assert kept.Store(str(tmp_path), 'https://other.example', FAKE).load() is None
    with open(os.path.join(str(tmp_path), kept.FILE_NAME), 'wb') as f:
        f.write(b'not the file')
    assert kept.Store(str(tmp_path), server, FAKE).load() is None
    assert not _client(server, tmp_path).resume()


def test_a_pc_that_cannot_protect_the_file_keeps_nothing(server, tmp_path, monkeypatch):
    monkeypatch.setattr(kept.sys, 'platform', 'linux')
    v = vc.HttpVault(server, KEY, store=kept.Store(str(tmp_path), server))
    v.login('dan@spark.test', 'pw')
    assert not v.remember() and os.listdir(str(tmp_path)) == []
    assert v.access() == 'engineer'                     # signed in until the program closes, as before
    gate = acc.Access(lambda: vc.HttpVault(server, KEY, store=kept.Store(str(tmp_path), server)))
    assert gate.state()['remembers'] is False


def test_the_settings_give_every_client_the_same_store(tmp_path):
    cfg = {'mode': 'http', 'url': 'https://iap.example/', 'api_key': 'k'}
    a, b = vc.from_settings(cfg, str(tmp_path)), vc.from_settings(cfg, str(tmp_path))
    assert a.store.path == b.store.path == os.path.join(str(tmp_path), kept.FILE_NAME)
    assert vc.from_settings(cfg).store is None
    assert 'sign_in_hours' not in vc.DEFAULTS            # no time limit any more


# ---- typed once ----
def test_after_a_restart_the_editor_opens_without_a_password(server, tmp_path):
    first = _gate(server, tmp_path)
    assert first.resume()['level'] == acc.SIGNED_OUT
    assert first.sign_in('dan@spark.test', 'pw')['level'] == 'engineer' and first.state()['remembers']
    later = _gate(server, tmp_path)                      # the editor, Fusion or the PC was closed in between
    state = later.resume()
    assert state['level'] == 'engineer' and state['email'] == 'dan@spark.test' and later.can_edit()
    assert later.vault_client().access() == 'engineer'
    assert 'hours' not in state and 'until' not in state


def test_it_still_works_days_later_when_the_hour_long_session_has_run_out(server, tmp_path):
    v = _signed_in(server, tmp_path)
    old = dict(v.session)
    store = kept.Store(str(tmp_path), server, FAKE)
    store.save(dict(old, expires_at=time.time() - 3 * 86400), 'dan@spark.test', time.time() - 4 * 86400)
    S.expired.add(old['access_token'])
    gate = _gate(server, tmp_path)
    assert gate.resume()['level'] == 'engineer'
    assert store.load()['refresh_token'] != old['refresh_token']         # renewed, and the new one is kept


def test_the_sign_in_from_fusion_covers_the_editor_and_the_other_way(server, tmp_path):
    fusion = _signed_in(server, tmp_path)                # the Fusion sign-in window
    editor = _gate(server, tmp_path)
    assert editor.resume()['level'] == 'engineer'
    assert fusion.live() and fusion.reserve('PRT', 1, '')
    # an editor that was open and signed out takes the sign-in when Fusion hands it a new read
    other = _gate(server, tmp_path / 'elsewhere')
    assert other.resume()['level'] == acc.SIGNED_OUT


def test_two_programs_never_sign_each_other_out(server, tmp_path):
    """The platform turns the renewal token over at each use; a second use of an old one ends the session there."""
    fusion, editor = _signed_in(server, tmp_path), _client(server, tmp_path)
    assert editor.resume()
    for _round in range(3):
        for mine, theirs in ((fusion, editor), (editor, fusion)):
            mine.session['expires_at'] = time.time() - 1         # an hour later
            S.expired.add(mine.session['access_token'])
            assert mine.access() == 'engineer'
            used = [c for c in S.calls if c[0] == '/auth/v1/token' and c[1].get('grant_type') == 'refresh_token']
            theirs.session['expires_at'] = time.time() - 1
            assert theirs.access() == 'engineer'                 # takes what the other kept: no renewal of its own
            assert used == [c for c in S.calls if c[0] == '/auth/v1/token'
                            and c[1].get('grant_type') == 'refresh_token']
    assert fusion.session['refresh_token'] == editor.session['refresh_token']


def test_the_lock_is_never_stuck(tmp_path):
    store = kept.Store(str(tmp_path), 'https://iap.example', FAKE)
    with store.lock():
        assert os.path.isfile(store.path + '.lock')
    assert not os.path.isfile(store.path + '.lock')
    open(store.path + '.lock', 'w').close()              # left by a program that died
    old = time.time() - kept.LOCK_STALE_S - 5
    os.utime(store.path + '.lock', (old, old))
    with store.lock(sleep=lambda s: pytest.fail('waited on a dead lock')):
        pass
    assert not os.path.isfile(store.path + '.lock')


# ---- until sign out, or access is removed ----
def test_sign_out_forgets_it_for_fusion_and_every_editor_window(server, tmp_path):
    fusion = _signed_in(server, tmp_path)
    editor = _gate(server, tmp_path)
    editor.resume()
    state = editor.sign_out()
    assert state['level'] == acc.SIGNED_OUT and 'signed out on this PC' in state['message']
    assert not os.path.isfile(os.path.join(str(tmp_path), kept.FILE_NAME))
    assert ('/auth/v1/logout', {'scope': 'local'}) in S.calls          # this PC's session only
    assert not fusion.live()                                            # Fusion asks for the password again
    assert _gate(server, tmp_path).resume()['level'] == acc.SIGNED_OUT


def test_a_user_who_is_no_longer_an_engineer_is_forgotten(server, tmp_path, monkeypatch):
    _signed_in(server, tmp_path, 'reader@spark.test')    # was an Engineer when the PC kept it
    gate = _gate(server, tmp_path)
    state = gate.resume()
    assert state['level'] == 'readonly' and not state['can_view'] and gate.client is None
    assert not os.path.isfile(os.path.join(str(tmp_path), kept.FILE_NAME))


def test_a_reader_who_signs_in_is_never_remembered(server, tmp_path):
    gate = _gate(server, tmp_path)
    assert gate.sign_in('reader@spark.test', 'pw')['level'] == 'readonly'
    assert os.listdir(str(tmp_path)) == []


def test_a_sign_in_the_platform_no_longer_accepts_asks_for_the_password(server, tmp_path):
    v = _signed_in(server, tmp_path)
    S.refresh.clear()                                    # the account was removed, or its password changed
    S.expired.add(v.session['access_token'])
    kept.Store(str(tmp_path), server, FAKE).save(dict(v.session, expires_at=time.time() - 1), 'dan@spark.test', 1.0)
    gate = _gate(server, tmp_path)
    state = gate.resume()
    assert state['level'] == acc.SIGNED_OUT and 'Sign in' in state['message']
    assert not os.path.isfile(os.path.join(str(tmp_path), kept.FILE_NAME))


def test_no_answer_from_sparkcad_forgets_nothing(tmp_path):
    dead = 'http://127.0.0.1:9'
    store = kept.Store(str(tmp_path), dead, FAKE)
    store.save({'access_token': 'a', 'refresh_token': 'r', 'expires_at': time.time() + 3000}, 'dan@spark.test', 1.0)
    gate = acc.Access(lambda: vc.HttpVault(dead, KEY, timeout=2, store=kept.Store(str(tmp_path), dead, FAKE)))
    state = gate.resume()
    assert state['level'] == acc.SIGNED_OUT and 'could not be checked' in state['message']
    assert store.load()['refresh_token'] == 'r'


# ---- the add-in and the page ----
def test_fusion_remembers_only_an_engineer_and_asks_nothing_when_remembered():
    src = open(os.path.join(os.path.dirname(vc.__file__), '..', 'SRDrawing.py'), encoding='utf-8').read()
    click = src[src.index('class _Execute'):src.index('class _Step')]
    assert click.index("client.access() == 'engineer'") < click.index('client.remember()')
    needs = src[src.index('def _needs_login'):src.index('def _after_sign_in')]
    assert 'client.resume()' in needs and 'hours' not in src
    assert 'SRDRAWING_SIGN_IN' not in src and '_editor_env' not in src
    import ast
    import re
    ast.parse(src)
    assert set(re.findall(r'_needs_login\(([^)]*)\)', src)) == {'client'}        # every caller, one argument


def test_the_page_has_a_sign_out_link_and_no_time_limit_text():
    here = os.path.join(os.path.dirname(__file__), '..', 'SRDrawing', 'drawing_editor', 'static')
    html = open(os.path.join(here, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(here, 'editor.js'), encoding='utf-8').read()
    assert 'id="signout"' in html and "run('sign_out'" in js
    assert 'hours pass' not in js and 'a.until' not in js


def test_sign_out_in_the_editor_window_hides_the_drawing(server, tmp_path):
    import threading
    import urllib.request
    from drawing_editor.server import make_server
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    gate = _gate(server, tmp_path)
    gate.sign_in('dan@spark.test', 'pw')
    ses = Session(build_sample(), out_dir=str(tmp_path / 'out'), access=gate)
    httpd = make_server(ses, port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        url = 'http://127.0.0.1:%d/api/command' % httpd.server_address[1]
        req = urllib.request.Request(url, data=json.dumps({'command': 'sign_out', 'args': {}}).encode(),
                                     headers={'Content-Type': 'application/json'}, method='POST')
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.loads(r.read())
        assert body['locked'] and 'svg' not in body and body['access']['level'] == acc.SIGNED_OUT
    finally:
        httpd.shutdown()
        httpd.server_close()
