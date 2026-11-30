"""Vault client: the add-in talks to the vault only through this interface.

The fake HTTP server below copies the EasyPDM fork's V1 routes (research655/EasyPDM, TECHNICAL.md
"sparkCAD part numbers (V1)", AuthEndpoints.cs, PartNumberEndpoints.cs): the login answers with a
`pdm_session` cookie and the same token in the body; every other /api path answers 401 without it.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from srdp_lifecycle import vault_client as vc


def test_from_settings_modes(tmp_path):
    assert vc.from_settings({'mode': 'off'}) is None
    assert vc.from_settings({}) is None
    assert vc.from_settings({'mode': 'http', 'url': ''}) is None             # no address: no vault
    assert isinstance(vc.from_settings({'mode': 'fake', 'fake_folder': str(tmp_path)}), vc.FakeVault)
    http = vc.from_settings({'mode': 'http', 'url': 'http://vault.local:8080/'})
    assert isinstance(http, vc.HttpVault) and http.base_url == 'http://vault.local:8080'


def test_settings_paths_are_the_easypdm_v1_routes():
    assert vc.DEFAULTS['login_path'] == '/api/auth/login'
    assert vc.DEFAULTS['reserve_path'] == '/api/part-numbers/reserve'
    assert vc.DEFAULTS['lookup_path'] == '/api/part-numbers/'


def test_fake_vault_keeps_its_counter_on_disk(tmp_path):
    a = vc.FakeVault(str(tmp_path))
    assert a.reserve('PRT', 2, 'dan') == ['PRT-0001', 'PRT-0002']
    b = vc.FakeVault(str(tmp_path))                                       # a second session, same folder
    assert b.reserve('PRT', 1, 'amy') == ['PRT-0003']
    assert b.reserve('WIR', 1, 'amy') == ['WIR-0001']
    issued = b.issued()
    assert issued['PRT-0003']['by'] == 'amy' and issued['PRT-0001']['by'] == 'dan'
    with pytest.raises(vc.VaultError):
        a.reserve('MFR', 1, 'dan')
    with pytest.raises(vc.VaultError):
        a.reserve('PRT', 0, 'dan')


def test_fake_vault_looks_a_number_up_like_the_real_one(tmp_path):
    v = vc.FakeVault(str(tmp_path))
    v.reserve('ASY', 3, 'dan')
    info = v.part_number_info('ASY-0002')
    assert info['partNumber'] == 'ASY-0002' and info['kind'] == 'ASY' and info['number'] == 2
    assert info['reservedByName'] == 'dan' and info['usedAt'] is None
    assert v.part_number_info('ASY-0009') is None


TOKEN = 'A1B2C3'
USERS = {'dan': 'pw'}


class _Vault(BaseHTTPRequestHandler):
    """EasyPDM V1 as the add-in sees it. State is reset by the fixture."""
    seen = []
    counters = {}
    issued = {}
    max_number = 9999

    def log_message(self, *args):
        pass

    def _send(self, code, body=None, ctype='application/json; charset=utf-8', extra=None):
        raw = b'' if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(raw)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _logged_in(self):
        if ('pdm_session=%s' % TOKEN) in (self.headers.get('Cookie') or ''):
            return True
        self._send(401, 'Nie zalogowano.'.encode('utf-8'), 'text/plain; charset=utf-8')
        return False

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])) or b'{}')
        _Vault.seen.append(('POST', self.path, body, self.headers.get('Cookie')))
        if self.path == '/api/auth/login':
            if USERS.get(body.get('username')) != body.get('password'):
                return self._send(400, 'Nieprawidłowa nazwa użytkownika lub hasło.')   # Results.BadRequest(string)
            return self._send(200, {'id': 'u-1', 'username': 'dan', 'displayName': 'Daniel', 'role': 'user',
                                    'sessionToken': TOKEN},
                              extra={'Set-Cookie': 'pdm_session=%s; expires=Wed, 30 Dec 2099 00:00:00 GMT; path=/; '
                                                   'samesite=lax; httponly' % TOKEN})
        if not self._logged_in():
            return
        if self.path == '/api/part-numbers/reserve':
            kind, count = body.get('kind'), body.get('count')
            if kind not in ('PRT', 'SUB', 'ASY', 'CBL', 'WIR'):
                return self._send(400, 'Unknown kind. Allowed: PRT, SUB, ASY, CBL, WIR.')
            if not isinstance(count, int) or not 1 <= count <= 500:
                return self._send(400, 'Count must be between 1 and 500.')
            last = _Vault.counters.get(kind, 0)
            if last + count > _Vault.max_number:
                return self._send(409, 'Not enough %s numbers left (the last is %s-9999).' % (kind, kind))
            numbers = ['%s-%04d' % (kind, last + i + 1) for i in range(count)]
            _Vault.counters[kind] = last + count
            for n in numbers:
                _Vault.issued[n] = kind
            return self._send(201, {'kind': kind, 'partNumbers': numbers, 'reservedById': 'u-1',
                                    'reservedByName': 'Daniel', 'reservedAt': '2026-11-30T12:00:00Z'},
                              extra={'Location': '/api/part-numbers/' + numbers[0]})
        self._send(404)

    def do_GET(self):
        _Vault.seen.append(('GET', self.path, None, self.headers.get('Cookie')))
        if not self._logged_in():
            return
        prefix = '/api/part-numbers/'
        if self.path.startswith(prefix):
            pn = self.path[len(prefix):]
            if pn not in _Vault.issued:
                return self._send(404)
            return self._send(200, {'partNumber': pn, 'kind': _Vault.issued[pn], 'number': int(pn[-4:]),
                                    'reservedById': 'u-1', 'reservedByName': 'Daniel',
                                    'reservedAt': '2026-11-30T12:00:00Z', 'usedAt': None, 'itemId': None})
        self._send(404)


@pytest.fixture
def server():
    _Vault.seen, _Vault.counters, _Vault.issued, _Vault.max_number = [], {'PRT': 11}, {}, 9999
    srv = HTTPServer(('127.0.0.1', 0), _Vault)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield 'http://127.0.0.1:%d' % srv.server_port
    srv.shutdown()
    srv.server_close()


def test_reserve_before_login_says_log_in(server):
    with pytest.raises(vc.VaultUnavailable, match='log in'):
        vc.HttpVault(server).reserve('PRT', 2, 'dan')


def test_login_then_reserve_returns_the_vaults_numbers(server):
    v = vc.HttpVault(server)
    v.login('dan', 'pw')
    assert v.reserve('PRT', 3, 'dan') == ['PRT-0012', 'PRT-0013', 'PRT-0014']
    method, path, body, cookie = _Vault.seen[-1]
    assert (method, path, body) == ('POST', '/api/part-numbers/reserve', {'kind': 'PRT', 'count': 3})
    assert 'pdm_session=%s' % TOKEN in cookie
    assert v.reserve('PRT', 1, 'dan') == ['PRT-0015']                   # the session is kept between calls


def test_wrong_password_is_a_refusal_with_the_vaults_words(server):
    v = vc.HttpVault(server)
    with pytest.raises(vc.VaultError, match='user name or password') as err:
        v.login('dan', 'nope')
    assert not isinstance(err.value, vc.VaultUnavailable)


def test_bad_kind_or_count_passes_the_vaults_reason_through(server):
    v = vc.HttpVault(server)
    v.login('dan', 'pw')
    with pytest.raises(vc.VaultError, match='Count must be between 1 and 500'):
        v.reserve('PRT', 501, 'dan')


def test_not_enough_numbers_left_is_a_refusal_and_nothing_is_returned(server):
    _Vault.max_number = 12
    v = vc.HttpVault(server)
    v.login('dan', 'pw')
    with pytest.raises(vc.VaultError, match='not enough numbers left') as err:
        v.reserve('PRT', 2, 'dan')
    assert not isinstance(err.value, vc.VaultUnavailable)
    assert 'Not enough PRT numbers left' in str(err.value)


def test_an_answer_without_the_number_list_is_refused(server, monkeypatch):
    v = vc.HttpVault(server)
    v.login('dan', 'pw')
    monkeypatch.setattr(v, '_call', lambda *a, **k: (201, {'kind': 'PRT', 'numbers': ['PRT-0001']}))
    with pytest.raises(vc.VaultError, match='no number list'):
        v.reserve('PRT', 1, 'dan')
    monkeypatch.setattr(v, '_call', lambda *a, **k: (201, {'kind': 'SUB', 'partNumbers': ['SUB-0001']}))
    with pytest.raises(vc.VaultError, match='SUB'):
        v.reserve('PRT', 1, 'dan')


def test_part_number_lookup(server):
    v = vc.HttpVault(server)
    v.login('dan', 'pw')
    v.reserve('PRT', 1, 'dan')
    info = v.part_number_info('PRT-0012')
    assert info['partNumber'] == 'PRT-0012' and info['kind'] == 'PRT' and info['reservedByName'] == 'Daniel'
    assert _Vault.seen[-1][:2] == ('GET', '/api/part-numbers/PRT-0012')
    assert v.part_number_info('PRT-0999') is None                          # 404: the vault never issued it


def test_lookup_before_login_says_log_in(server):
    with pytest.raises(vc.VaultUnavailable, match='log in'):
        vc.HttpVault(server).part_number_info('PRT-0012')


def test_http_vault_unreachable_is_reported_not_guessed():
    v = vc.HttpVault('http://127.0.0.1:9', timeout=2)
    with pytest.raises(vc.VaultUnavailable):
        v.reserve('PRT', 1, 'dan')


def test_http_upload_is_not_there_yet(tmp_path):
    with pytest.raises(vc.VaultUnavailable, match='upload'):
        vc.HttpVault('http://127.0.0.1:9').upload(str(tmp_path), {})
