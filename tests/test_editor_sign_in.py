"""The editor's sign-in gate (ADR-128, Daniel's X1a): only sparkCAD Engineers edit, save or send to the vault; Read-only
users only look; anyone else is told they have no access. The server decides the level; the sign-in lives in memory
and lasts until the editor closes or sign_in_hours pass. The fake platform is the one in test_vault_client.py."""
import json
import os
import time
import urllib.error
import urllib.request

import pytest

from drawing_editor import access as acc
from drawing_editor.session import Session
from sheet2d.sample import build_sample
from srdp_lifecycle import vault_client as vc
from test_vault_client import KEY, S, server  # noqa: F401  (server is the fake platform fixture)


class Clock(object):
    def __init__(self):
        self.now = 1000000.0

    def __call__(self):
        return self.now


def _gate(server, clock=None, hours=12):
    return acc.Access(lambda: vc.HttpVault(server, KEY), hours, clock=clock or time.time)


# ---- the vault client asks the server ----
def test_the_server_says_who_is_an_engineer_a_reader_or_neither(server):
    for email, level in (('dan@spark.test', 'engineer'), ('reader@spark.test', 'readonly'),
                         ('nobody@spark.test', 'none')):
        v = vc.HttpVault(server, KEY)
        v.login(email, 'pw')
        assert v.access() == level
        assert v.user_info == {'id': 'uid-' + email, 'email': email}
    names = [c for c in S.rpcs if c[0] == 'is_app_admin']
    assert names[0][1] == {'uid': 'uid-dan@spark.test', 'app_key': 'spark_cad'}


def test_a_hand_over_is_the_access_token_only_and_renewed_when_short(server):
    v = vc.HttpVault(server, KEY)
    v.login('dan@spark.test', 'pw')
    first = v.hand_over()
    assert set(first) == {'access_token', 'expires_at'}
    v.session['expires_at'] = time.time() + 600           # less than half an hour left: renewed first
    second = v.hand_over()
    assert second['access_token'] != first['access_token'] and second['expires_at'] > time.time() + 3000
    env = vc.hand_over_env(v, 123.0, 'dan@spark.test', environ={'PATH': 'x'})
    handed = json.loads(env[vc.SIGN_IN_ENV])
    assert handed['signed_in_at'] == 123.0 and handed['email'] == 'dan@spark.test' and 'refresh_token' not in handed
    assert env['PATH'] == 'x'
    assert vc.SIGN_IN_ENV not in vc.hand_over_env(None, 0, '', environ={vc.SIGN_IN_ENV: 'old'})


def test_reading_the_hand_over_takes_it_out_of_the_environment():
    env = {vc.SIGN_IN_ENV: json.dumps({'access_token': 't', 'expires_at': 5, 'signed_in_at': 1, 'email': 'e'})}
    assert vc.read_hand_over(env)['access_token'] == 't'
    assert vc.SIGN_IN_ENV not in env                      # the editor's own child processes never get it
    assert vc.read_hand_over({vc.SIGN_IN_ENV: 'not json'}) is None
    assert vc.read_hand_over({}) is None


def test_sign_in_hours_default_and_bad_values():
    assert vc.sign_in_hours({}) == 12
    assert vc.sign_in_hours({'sign_in_hours': 8}) == 8
    assert vc.sign_in_hours({'sign_in_hours': 'x'}) == 12
    assert vc.sign_in_hours({'sign_in_hours': 0}) == 12


# ---- the gate ----
def test_an_engineer_can_do_everything(server):
    gate = _gate(server)
    assert gate.state()['level'] == acc.SIGNED_OUT and not gate.can_view()
    with pytest.raises(acc.AccessError, match='Sign in'):
        gate.check('set_sheet')
    state = gate.sign_in('dan@spark.test', 'pw')
    assert state['level'] == 'engineer' and state['can_edit'] and state['email'] == 'dan@spark.test'
    gate.check('drag_view')
    gate.check('save_to_vault')
    assert gate.vault_client() is gate.client


def test_a_reader_gets_nothing_in_the_editor_only_a_link_to_sparkcad(server):
    # Daniel 2026-12-12 (ADR-130): compliance, Read-only users view and download drawings in sparkCAD only.
    gate = _gate(server)
    state = gate.sign_in('reader@spark.test', 'pw')
    assert state['level'] == 'readonly' and not state['can_view'] and not state['can_edit']
    assert 'for sparkCAD Engineers' in state['message'] and 'in sparkCAD' in state['message']
    assert state['sparkcad_url'].endswith('/spark_cad/') and state['sparkcad_url'].startswith('http')
    assert gate.client is None                            # no token kept for anyone but an Engineer
    for command in ('set_sheet', 'select_view', 'export_pdf', 'drag_view', 'save', 'save_to_vault',
                    'open_from_vault', 'undo'):
        with pytest.raises(acc.AccessError, match='for sparkCAD Engineers'):
            gate.check(command)


def test_no_sparkcad_access_is_told_so_and_sees_nothing(server):
    gate = _gate(server)
    state = gate.sign_in('nobody@spark.test', 'pw')
    assert not state['can_view'] and 'no sparkCAD access' in state['message']
    with pytest.raises(acc.AccessError, match='no sparkCAD access'):
        gate.check('set_sheet')


def test_a_wrong_password_is_refused(server):
    gate = _gate(server)
    with pytest.raises(acc.AccessError, match='did not accept'):
        gate.sign_in('dan@spark.test', 'nope')
    with pytest.raises(acc.AccessError, match='Type your'):
        gate.sign_in('dan@spark.test', '')
    assert gate.state()['level'] == acc.SIGNED_OUT


def test_the_sign_in_runs_out_after_the_time_limit(server):
    clock = Clock()
    gate = _gate(server, clock, hours=12)
    gate.sign_in('dan@spark.test', 'pw')
    clock.now += 12 * 3600 - 1
    assert gate.can_edit()
    clock.now += 2
    assert not gate.can_edit()
    state = gate.state()
    assert state['level'] == acc.SIGNED_OUT and 'ran out after 12 hours' in state['message']


def test_the_fusion_sign_in_is_taken_without_a_password(server):
    v = vc.HttpVault(server, KEY)
    v.login('dan@spark.test', 'pw')
    handed = json.loads(vc.hand_over_env(v, time.time(), 'dan@spark.test')[vc.SIGN_IN_ENV])
    gate = _gate(server)
    assert gate.adopt(handed)['level'] == 'engineer'
    old = dict(handed, signed_in_at=time.time() - 13 * 3600)        # signed in in Fusion 13 hours ago: too old
    assert _gate(server).adopt(old)['level'] == acc.SIGNED_OUT
    bad = dict(handed, access_token='forged')                        # the server does not accept it
    late = _gate(server)
    assert late.adopt(bad)['level'] == acc.SIGNED_OUT and 'could not be checked' in late.state()['message']


def test_a_handed_token_that_ran_out_asks_for_the_password_at_the_vault(server):
    v = vc.HttpVault(server, KEY)
    v.login('dan@spark.test', 'pw')
    handed = json.loads(vc.hand_over_env(v, time.time(), 'dan@spark.test')[vc.SIGN_IN_ENV])
    gate = _gate(server)
    gate.adopt(handed)
    gate.client.session['expires_at'] = time.time() - 1             # an hour later: the access token is over
    with pytest.raises(acc.AccessError, match='Sign in again'):
        gate.vault_client()
    assert gate.state()['level'] == acc.SIGNED_OUT


def test_no_online_vault_set_up_means_no_editing():
    gate = acc.Access(lambda: None, 12)
    state = gate.state()
    assert state['level'] == acc.UNSET and not state['can_sign_in'] and 'vault.json' in state['message']
    with pytest.raises(acc.AccessError, match='vault.json'):
        gate.check('drag_view')


GOOD = b'{"mode": "http", "url": "https://iap.example", "api_key": "k"}'


@pytest.mark.parametrize('name, content, says', [
    (None, b'', 'is missing'),
    ('vault.json.txt', GOOD, 'Rename it'),
    ('vault.json', b'{"mode": "http", ', 'cannot be read'),
    ('vault.json', b'{"mode": "off"}', 'does not hold'),
    ('vault.json', GOOD, ''),
    ('vault.json', b'\xef\xbb\xbf' + GOOD, ''),         # as Notepad and PowerShell save it
])
def test_a_new_pc_is_told_what_is_wrong_with_vault_json_and_where_it_goes(tmp_path, monkeypatch, name, content, says):
    monkeypatch.setenv('APPDATA', str(tmp_path))
    folder = tmp_path / 'SRDrawing'
    folder.mkdir()
    if name:
        (folder / name).write_bytes(content)
    problem = vc.setup_problem(str(folder))
    state = acc.from_settings().state()
    if not says:
        assert problem == '' and state['level'] == acc.SIGNED_OUT and state['can_sign_in']
        return
    assert says in problem and str(folder) in problem
    assert state['level'] == acc.UNSET and state['message'] == problem


def test_the_fusion_click_stops_with_that_message_before_reading_the_model():
    src = open(os.path.join(os.path.dirname(vc.__file__), '..', 'SRDrawing.py'), encoding='utf-8').read()
    click = src[src.index('class _Execute'):src.index('class _Step')]
    assert click.index('setup_problem') < click.index('return') < click.index('begin(note, info)')


# ---- the editor window ----
def _post(url, command, args=None):
    req = urllib.request.Request(url + 'api/command', data=json.dumps({'command': command, 'args': args or {}}).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url, path):
    try:
        with urllib.request.urlopen(url + path, timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


@pytest.fixture
def editor(server, tmp_path):
    import threading
    from drawing_editor.server import make_server
    ses = Session(build_sample(), out_dir=str(tmp_path), access=_gate(server))
    httpd = make_server(ses, port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield 'http://127.0.0.1:%d/' % httpd.server_address[1], ses
    httpd.shutdown()
    httpd.server_close()


def test_the_editor_shows_nothing_until_an_engineer_signs_in(editor):
    url, ses = editor
    code, body = _get(url, 'api/scene')
    scene = json.loads(body)
    assert code == 200 and scene['locked'] and 'svg' not in scene and scene['access']['level'] == acc.SIGNED_OUT
    assert _get(url, 'api/model-views')[0] == 403
    code, body = _post(url, 'add_sheet')
    assert code == 403 and body['locked'] and 'Sign in' in body['error']
    code, body = _post(url, 'sign_in', {'email': 'dan@spark.test', 'password': 'pw'})
    assert code == 200 and not body.get('locked') and body['svg'] and body['access']['can_edit']
    code, body = _post(url, 'add_sheet')
    assert code == 200 and len(body['sheets']) == 3


def test_a_reader_sees_no_drawing_and_can_do_nothing(editor):
    url, ses = editor
    before = json.dumps(ses.doc, sort_keys=True)
    code, body = _post(url, 'sign_in', {'email': 'reader@spark.test', 'password': 'pw'})
    assert code == 200 and body['locked'] and 'svg' not in body and body['access']['level'] == 'readonly'
    assert body['access']['sparkcad_url'].endswith('/spark_cad/')
    code, body = _get(url, 'api/scene')
    assert code == 200 and json.loads(body)['locked'] and 'svg' not in json.loads(body)
    for command in ('set_sheet', 'add_sheet', 'save', 'export_pdf', 'save_to_vault'):
        code, body = _post(url, command)
        assert code == 403 and body['locked'] and 'svg' not in body and 'for sparkCAD Engineers' in body['error']
    for path in ('api/file?kind=pdf', 'api/model-views'):
        assert _get(url, path)[0] == 403
    assert json.dumps(ses.doc, sort_keys=True) == before


def test_the_page_has_no_view_only_mode_and_links_to_sparkcad():
    here = os.path.join(os.path.dirname(__file__), '..', 'SRDrawing', 'drawing_editor', 'static')
    html = open(os.path.join(here, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(here, 'editor.js'), encoding='utf-8').read()
    assert 'view-only' not in html + js and 'viewOnly' not in js
    assert 'id="signin-sparkcad"' in html and 'sparkcad_url' in js


def test_no_access_sign_in_keeps_the_drawing_hidden(editor):
    url, _ses = editor
    code, body = _post(url, 'sign_in', {'email': 'nobody@spark.test', 'password': 'pw'})
    assert code == 200 and body['locked'] and 'no sparkCAD access' in body['access']['message']


def test_the_page_has_one_sign_in_and_no_password_boxes_in_the_vault_dialogs():
    here = os.path.join(os.path.dirname(__file__), '..', 'SRDrawing', 'drawing_editor', 'static')
    html = open(os.path.join(here, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(here, 'editor.js'), encoding='utf-8').read()
    assert html.count('type="password"') == 1 and 'id="signin-password"' in html
    assert 'vault-password' not in html + js and 'vault-user' not in html + js


def test_the_add_in_hands_its_sign_in_to_the_sheet_process(tmp_path, monkeypatch):
    import sheet_job
    monkeypatch.setattr(sheet_job, 'own_python', lambda *a, **k: 'own-python')
    seen = {}

    def popen(argv, env=None):
        seen['env'] = env
        return 'proc'
    sheet_job.spawn_background(str(tmp_path), popen=popen, env={vc.SIGN_IN_ENV: 'x'})
    assert seen['env'] == {vc.SIGN_IN_ENV: 'x'}


def test_every_panel_the_page_draws_is_defined():
    """draw() calls one function per panel; a missing one stops the page part way (6f7ef71 lost part() and list())."""
    import re
    here = os.path.join(os.path.dirname(__file__), '..', 'SRDrawing', 'drawing_editor', 'static')
    js = open(os.path.join(here, 'editor.js'), encoding='utf-8').read()
    body = js[js.index('function draw() {'):]
    body = body[:body.index('\n}\n')]
    called = re.findall(r'^\s+([A-Za-z_]\w*)\(\);$', body, re.M)
    assert {'part', 'list', 'status'} <= set(called)
    for more in ('arrange.js', 'notes.js'):
        js += open(os.path.join(here, more), encoding='utf-8').read()
    missing = [name for name in called if not re.search(r'^function %s\(' % name, js, re.M)]
    assert missing == []
