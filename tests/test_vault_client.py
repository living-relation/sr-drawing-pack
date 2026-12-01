"""Vault client: the add-in talks to the vault only through this interface.

The fake HTTP server below copies the EasyPDM fork's V1 routes (research655/EasyPDM, TECHNICAL.md
"sparkCAD part numbers (V1)", AuthEndpoints.cs, PartNumberEndpoints.cs): the login answers with a
`pdm_session` cookie and the same token in the body; every other /api path answers 401 without it.
"""
import email.parser
import email.policy
import json
import os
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
    items = set()
    packages = []
    max_number = 9999
    refuse = None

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

    def _package(self, raw):
        msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(
            b'Content-Type: ' + self.headers['Content-Type'].encode() + b'\r\n\r\n' + raw)
        parts = [(p.get_param('name', header='content-disposition'), p.get_filename(), p.get_payload(decode=True))
                 for p in msg.iter_parts()]
        record = json.loads([p[2] for p in parts if p[0] == 'handover'][0])
        _Vault.packages.append({'parts': parts, 'record': record, 'cookie': self.headers.get('Cookie')})
        if _Vault.refuse:
            return self._send(400, _Vault.refuse)
        number = record['part_number']
        created = number not in _Vault.items
        _Vault.items.add(number)
        made = [c['part_number'] for c in record['children'] if c['source'] == 'made']
        return self._send(201 if created else 200, {
            'itemId': 'item-' + number, 'partNumber': number, 'created': created, 'files': len(parts),
            'contains': [{'partNumber': n, 'quantity': 1} for n in made if n in _Vault.items],
            'unknownChildren': [{'partNumber': n, 'quantity': 1, 'reason': 'no vault item yet'}
                                for n in made if n not in _Vault.items]})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers['Content-Length']))
        if self.path == '/api/packages':
            if not self._logged_in():
                return
            return self._package(raw)
        body = json.loads(raw or b'{}')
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
                                    'reservedAt': '2026-11-30T12:00:00Z', 'usedAt': None, 'itemId': ('item-' + pn) if pn in _Vault.items else None})
        self._send(404)


@pytest.fixture
def server():
    _Vault.seen, _Vault.counters, _Vault.issued, _Vault.max_number = [], {'PRT': 11}, {}, 9999
    _Vault.items, _Vault.packages, _Vault.refuse = set(), [], None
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


def _package(folder, number, children=(), files=None):
    """A package folder as build_package leaves it: the files and `<number>.sparkcad.json`."""
    files = files or {'step': ('%s.step' % number, b'STEP-' + number.encode()),
                      'drawing_pdf': ('%s.pdf' % number, b'%PDF-' + number.encode())}
    os.makedirs(folder)
    entries = []
    for role, (name, data) in files.items():
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(data)
        entries.append({'role': role, 'name': name, 'sha256': 'x', 'made_from': None})
    record = {'schema': 'sparkcad-handover', 'schema_version': 2, 'part_number': number, 'files': entries,
              'children': [{'part_number': c, 'qty': 1, 'source': 'made', 'kind': 'PRT', 'description': ''}
                           for c in children]
              + [{'part_number': '91292A111', 'qty': 4, 'source': 'bought', 'kind': None, 'description': 'Screw'}]}
    with open(os.path.join(folder, number + '.sparkcad.json'), 'w', encoding='utf-8') as f:
        json.dump(record, f)
    return str(folder), record


def _login(server):
    v = vc.HttpVault(server)
    v.login('dan', 'pw')
    return v


def test_upload_posts_the_handover_and_every_file_by_exact_name(server, tmp_path):
    v = _login(server)
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    result = v.upload(folder, record)
    sent = _Vault.packages[-1]
    assert sent['cookie'] and 'pdm_session=%s' % TOKEN in sent['cookie']
    assert [(f, n) for f, n, _d in sent['parts']] == [
        ('handover', 'ASY-0001.sparkcad.json'), ('files', 'ASY-0001.step'), ('files', 'ASY-0001.pdf')]
    assert dict((n, d) for _f, n, d in sent['parts'])['ASY-0001.step'] == b'STEP-ASY-0001'
    assert sent['record'] == record
    assert result['status'] == 'in work' and result['part_number'] == 'ASY-0001' and result['created']
    assert result['item_id'] == 'item-ASY-0001' and result['files'] == 3 and result['unknown_children'] == []


def test_upload_sends_several_files_of_one_role(server, tmp_path):
    v = _login(server)
    folder = tmp_path / 'PRT-0001'
    os.makedirs(folder)
    names = ['PRT-0001.step', 'PRT-0001-Front.dxf', 'PRT-0001-Top.dxf']
    for n in names:
        (folder / n).write_bytes(n.encode())
    record = {'part_number': 'PRT-0001', 'children': [], 'files': [
        {'role': 'step', 'name': names[0]}, {'role': 'drawing_dxf', 'name': names[1]},
        {'role': 'drawing_dxf', 'name': names[2]}]}
    (folder / 'PRT-0001.sparkcad.json').write_text(json.dumps(record))
    v.upload(str(folder), record)
    assert [n for f, n, _d in _Vault.packages[-1]['parts'] if f == 'files'] == names


def test_made_children_are_uploaded_before_the_parent(server, tmp_path):
    v = _login(server)
    _Vault.issued.update({'ASY-0001': 'ASY', 'SUB-0001': 'SUB', 'PRT-0001': 'PRT'})
    _package(tmp_path / 'PRT-0001', 'PRT-0001')
    _package(tmp_path / 'SUB-0001', 'SUB-0001', children=['PRT-0001'])
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001', children=['SUB-0001'])
    result = v.upload(folder, record)
    assert [p['record']['part_number'] for p in _Vault.packages] == ['PRT-0001', 'SUB-0001', 'ASY-0001']
    assert result['children_uploaded'] == ['SUB-0001', 'PRT-0001'] and result['unknown_children'] == []
    assert result['contains'] == ['SUB-0001']


def test_a_child_already_in_the_vault_is_not_sent_again(server, tmp_path):
    v = _login(server)
    _Vault.issued.update({'ASY-0001': 'ASY', 'PRT-0001': 'PRT'})
    _Vault.items.add('PRT-0001')
    _package(tmp_path / 'PRT-0001', 'PRT-0001')
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001', children=['PRT-0001'])
    result = v.upload(folder, record)
    assert [p['record']['part_number'] for p in _Vault.packages] == ['ASY-0001']
    assert result['children_uploaded'] == []


def test_a_child_with_no_package_folder_is_listed_not_invented(server, tmp_path):
    v = _login(server)
    _Vault.issued.update({'ASY-0001': 'ASY', 'PRT-0007': 'PRT'})
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001', children=['PRT-0007'])
    result = v.upload(folder, record)
    assert [p['record']['part_number'] for p in _Vault.packages] == ['ASY-0001']
    assert result['unknown_children'] == ['PRT-0007'] and result['contains'] == []


def test_a_listed_file_missing_from_the_folder_sends_nothing(server, tmp_path):
    v = _login(server)
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    os.remove(os.path.join(folder, 'ASY-0001.pdf'))
    with pytest.raises(vc.VaultError, match='ASY-0001.pdf'):
        v.upload(folder, record)
    assert _Vault.packages == []


def test_the_vaults_refusal_of_a_package_comes_back_in_its_words(server, tmp_path):
    v = _login(server)
    _Vault.refuse = 'Part number ASY-0001 was not issued by the vault.'
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    with pytest.raises(vc.VaultRefused, match='was not issued by the vault') as err:
        v.upload(folder, record)
    assert err.value.status == 400 and not isinstance(err.value, vc.VaultUnavailable)


def test_a_refused_child_stops_before_the_parent_is_sent(server, tmp_path):
    v = _login(server)
    _Vault.issued.update({'ASY-0001': 'ASY', 'PRT-0001': 'PRT'})
    _Vault.refuse = 'A draft cannot be saved to the vault.'
    _package(tmp_path / 'PRT-0001', 'PRT-0001')
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001', children=['PRT-0001'])
    with pytest.raises(vc.VaultRefused, match='made child PRT-0001 could not be saved first'):
        v.upload(folder, record)
    assert [p['record']['part_number'] for p in _Vault.packages] == ['PRT-0001']


def test_upload_before_login_says_log_in(server, tmp_path):
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    with pytest.raises(vc.VaultUnavailable, match='log in'):
        vc.HttpVault(server).upload(folder, record)


def test_upload_to_an_unreachable_vault_is_reported_not_guessed(tmp_path):
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    with pytest.raises(vc.VaultUnavailable):
        vc.HttpVault('http://127.0.0.1:9', timeout=2).upload(folder, record)


def test_an_answer_that_does_not_name_the_package_is_refused(server, tmp_path, monkeypatch):
    v = _login(server)
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    monkeypatch.setattr(v, '_call', lambda *a, **k: (201, {'partNumber': 'ASY-0002'}))
    with pytest.raises(vc.VaultError, match='does not name it'):
        v.upload(folder, record)


def test_settings_carry_the_packages_path_and_upload_timeout():
    v = vc.from_settings({'mode': 'http', 'url': 'http://x', 'packages_path': '/api/p', 'upload_timeout_s': 7})
    assert (v.packages_path, v.upload_timeout) == ('/api/p', 7)
    assert vc.DEFAULTS['packages_path'] == '/api/packages'