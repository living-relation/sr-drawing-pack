"""Vault client: the add-in talks to the vault only through this interface (EasyPDM V1 / V2, not built yet)."""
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


class _Handler(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])) or b'{}')
        _Handler.seen.append((self.path, body, self.headers.get('Cookie')))
        if self.path == '/api/auth/login':
            self.send_response(200)
            self.send_header('Set-Cookie', 'session=abc; Path=/')
            self.end_headers()
            self.wfile.write(b'{}')
            return
        if self.headers.get('Cookie') != 'session=abc':
            self.send_response(401)
            self.end_headers()
            return
        n = body['count']
        out = {'numbers': ['%s-%04d' % (body['kind'], 100 + i) for i in range(n)]}
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(out).encode())


@pytest.fixture
def server():
    _Handler.seen = []
    srv = HTTPServer(('127.0.0.1', 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield 'http://127.0.0.1:%d' % srv.server_port
    srv.shutdown()


def test_http_vault_needs_a_login_then_reserves(server):
    v = vc.HttpVault(server)
    with pytest.raises(vc.VaultUnavailable, match='log in'):
        v.reserve('PRT', 2, 'dan')
    v.login('dan', 'pw')
    assert v.reserve('PRT', 2, 'dan') == ['PRT-0100', 'PRT-0101']
    path, body, cookie = _Handler.seen[-1]
    assert path == vc.DEFAULTS['reserve_path'] and body == {'kind': 'PRT', 'count': 2} and cookie == 'session=abc'


def test_http_vault_unreachable_is_reported_not_guessed():
    v = vc.HttpVault('http://127.0.0.1:9', timeout=2)
    with pytest.raises(vc.VaultUnavailable):
        v.reserve('PRT', 1, 'dan')


def test_http_upload_is_not_there_yet(tmp_path):
    with pytest.raises(vc.VaultUnavailable, match='upload'):
        vc.HttpVault('http://127.0.0.1:9').upload(str(tmp_path), {})
