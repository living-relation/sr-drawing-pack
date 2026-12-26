"""Vault client: the add-in talks to the vault only through this interface.

The fake HTTP server below copies the sparkCAD calls the add-in uses (Spark-Robotic/internal-apps-platform, migrations
0204 and 0211, apps/spark_pdm_files): the platform login (/auth/v1/token), PostgREST calls (/rest/v1/rpc/...) that
need the public API key and the session's bearer token, and the file service upload. Errors come back as PostgREST
and the file service send them.
"""
import hashlib
import json
import os
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from srdp_lifecycle import vault_client as vc
from fake_vault import FakeVault  # noqa: E402


def test_from_settings_modes(tmp_path):
    assert vc.from_settings({'mode': 'off'}) is None
    assert vc.from_settings({}) is None
    assert vc.from_settings({'mode': 'http', 'url': ''}) is None             # no address: no vault
    assert vc.from_settings({'mode': 'fake', 'fake_folder': str(tmp_path)}) is None    # U1: tests only, not a mode
    assert not hasattr(vc, 'FakeVault')
    http = vc.from_settings({'mode': 'http', 'url': 'https://iap.local/', 'api_key': 'k', 'upload_timeout_s': 7})
    assert isinstance(http, vc.HttpVault) and http.base_url == 'https://iap.local'
    assert (http.api_key, http.files_path, http.upload_timeout) == ('k', '/spark_pdm_files', 7)


def test_fake_vault_keeps_its_counter_on_disk(tmp_path):
    a = FakeVault(str(tmp_path))
    assert a.reserve('PRT', 2, 'dan') == ['PRT-0001', 'PRT-0002']
    b = FakeVault(str(tmp_path))                                       # a second session, same folder
    assert b.reserve('PRT', 1, 'amy') == ['PRT-0003']
    assert b.reserve('WIR', 1, 'amy') == ['WIR-0001']
    issued = b.issued()
    assert issued['PRT-0003']['by'] == 'amy' and issued['PRT-0001']['by'] == 'dan'
    with pytest.raises(vc.VaultError):
        a.reserve('MFR', 1, 'dan')
    with pytest.raises(vc.VaultError):
        a.reserve('PRT', 0, 'dan')


KEY = 'anon-key'
USERS = {'dan@spark.test': 'pw', 'reader@spark.test': 'pw', 'nobody@spark.test': 'pw'}
# sparkCAD levels as the platform keeps them (app_memberships.role for app spark_cad; ADR-128)
LEVELS = {'dan@spark.test': 'appadmin', 'reader@spark.test': 'user'}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


class _Vault(BaseHTTPRequestHandler):
    """sparkCAD as the add-in sees it. State is reset by the fixture."""

    def log_message(self, *args):
        pass

    def _send(self, code, body=None):
        raw = b'' if body is None else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _pgerr_open(self, message):
        return self._send(400, {'code': '22023', 'message': message, 'hint': 'open_item'})

    def _pgerr(self, code, message, status=400):
        return self._send(status, {'code': code, 'details': None, 'hint': None, 'message': message})

    def _user(self):
        """The signed-in user, or None after answering 401 as PostgREST does."""
        if self.headers.get('apikey') != KEY:
            self._send(401, {'message': 'Invalid API key'})
            return None
        auth = self.headers.get('Authorization') or ''
        token = auth[7:] if auth.startswith('Bearer ') else ''
        if token in S.expired:
            self._pgerr('PGRST301', 'JWT expired', 401)
            return None
        user = S.tokens.get(token)
        if user is None:
            self._pgerr('42501', 'Not signed in', 401)
        return user

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        S.calls.append((url.path, q))
        if url.path == '/spark_cad_files/healthz' and S.own_files:       # ADR-230: asked without a sign-in
            return self._send(200, S.own_files)
        user = self._user()
        if user is None:
            return
        if url.path == '/auth/v1/user':
            return self._send(200, {'id': 'uid-' + user, 'email': user, 'aud': 'authenticated'})
        if url.path == '/rest/v1/app_memberships':
            # PostgREST with the platform's row rule: a user reads only their own rows.
            if q.get('app') != 'eq.spark_cad' or q.get('user_id') != 'eq.uid-' + user:
                return self._send(200, [])
            role = LEVELS.get(user)
            return self._send(200, [{'role': role}] if role else [])
        path = q.get('path') or ''
        raw = S.stored_bytes.get(path[4:]) if url.path == S.files + '/download' and path.startswith('cad/') else None
        if raw is None:
            return self._send(404, {'error': 'File not found'})
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        S.calls.append((url.path, q))
        if url.path == '/auth/v1/token':
            if self.headers.get('apikey') != KEY:
                return self._send(401, {'message': 'Invalid API key'})
            body = json.loads(raw)
            if q.get('grant_type') == 'password':
                if USERS.get(body.get('email')) != body.get('password'):
                    return self._send(400, {'code': 400, 'error_code': 'invalid_credentials',
                                            'msg': 'Invalid login credentials'})
                user = body['email']
            elif q.get('grant_type') == 'refresh_token' and body.get('refresh_token') in S.refresh:
                user = S.refresh.pop(body['refresh_token'])     # the platform turns it over: one use only
            else:
                return self._send(400, {'error': 'invalid_grant', 'error_description': 'Invalid Refresh Token'})
            S.n += 1
            token, refresh = 'tok%d' % S.n, 'ref%d' % S.n
            S.tokens[token], S.refresh[refresh] = user, user
            return self._send(200, {'access_token': token, 'refresh_token': refresh, 'expires_in': S.expires_in,
                                    'token_type': 'bearer', 'user': {'id': 'uid-' + user, 'email': user}})
        user = self._user()
        if user is None:
            return
        if url.path == '/auth/v1/logout':
            S.tokens.pop((self.headers.get('Authorization') or '')[7:], None)
            return self._send(204)
        if url.path in ('/spark_pdm_files/upload', '/spark_cad_files/upload') and url.path != S.files + '/upload':
            return self._send(400, {'error': 'Invalid path'})            # the other copy refuses sparkCAD's paths
        if url.path == S.files + '/upload':
            if q.get('prefix') != 'cad' or q.get('path') not in S.pending:
                return self._send(400, {'error': 'Invalid path'})
            S.stored_bytes[q['path']] = raw
            return self._send(200, {'path': 'cad/' + q['path'], 'filename': q['path'].rsplit('/', 1)[-1]})
        name = url.path[len('/rest/v1/rpc/'):] if url.path.startswith('/rest/v1/rpc/') else ''
        args = json.loads(raw or b'{}')
        S.rpcs.append((name, args))
        if name in S.missing:
            return self._pgerr('PGRST202', 'Could not find the function public.%s' % name, 404)
        if name == 'scad_reserve_numbers':
            kind, count = args.get('p_kind'), args.get('p_count')
            if kind not in vc.KINDS:
                return self._pgerr('P0001', 'Kind must be PRT, SUB, ASY, CBL or WIR')
            if not isinstance(count, int) or not 1 <= count <= 50:
                return self._pgerr('P0001', 'Reserve 1 to 50 numbers at a time')
            last = S.counters.get(kind, 0)
            if last + count > S.max_number:
                return self._pgerr('P0001', 'No part numbers left for %s' % kind)
            out = ['%s-%04d' % (kind, last + i + 1) for i in range(count)]
            S.counters[kind] = last + count
            S.issued.update(dict.fromkeys(out, kind))
            return self._send(200, out)
        if name == 'scad_addin_save':
            rec = args['p_handover']
            S.records.append(rec)
            if S.refuse.get(rec['part_number']):
                return self._pgerr('22023', S.refuse[rec['part_number']])
            pn = rec['part_number']
            if pn not in S.issued:
                return self._pgerr('22023', '%s was not issued by the vault' % pn)
            created = pn not in S.items
            if not created and pn not in S.opened:
                return self._pgerr_open('%s is not checked out to you. In sparkCAD, check it out, then save again.' % pn)
            S.opened.add(pn)
            have = S.items.setdefault(pn, {})
            send, same = [], []
            for f in rec['files']:
                if have.get(f['name']) == f['sha256']:
                    same.append(f['name'])
                    continue
                S.n += 1
                path = 'makers/item-%s/up/%d/%s' % (pn, S.n, f['name'])
                S.pending[path] = (pn, f['name'], 'file%d' % S.n)
                send.append({'file_id': 'file%d' % S.n, 'name': f['name'], 'path': path, 'sha256': f['sha256'],
                             'role': f['role']})
            kept = sorted(n for n in have if n not in {f['name'] for f in rec['files']})
            made = sorted({c['part_number'] for c in rec.get('children') or [] if c['source'] == 'made'})
            pt = rec.get('part_type')
            part_type = ({'key': pt, 'label': PT_LABELS[pt], 'status': 'set'} if pt in PT_LABELS else
                         {'key': pt, 'status': 'refused', 'reason': 'Pick a part type from the list'} if pt else
                         {'status': 'unchanged'})
            return self._send(200, {'partType': part_type,
                'partNumber': pn, 'itemId': 'item-' + pn, 'uploadId': 'up', 'created': created, 'keepsCheckOut': S.keeps,
                'change': 'created' if created else 'checked out', 'send': send, 'unchanged': same, 'kept': kept,
                'contains': [{'partNumber': c, 'itemId': 'item-' + c} for c in made if c in S.items],
                'unknownChildren': [{'partNumber': c, 'issued': c in S.issued} for c in made if c not in S.items]})
        if name in ('scad_addin_open', 'scad_addin_view'):
            pn = args.get('p_part_number')
            if pn not in S.items:
                return self._pgerr('22023', '%s is not in sparkCAD' % pn)
            newest = {}
            for path, (item, fname, _fid) in S.pending.items():
                if item == pn and path in S.stored_bytes and S.items[pn].get(fname) == _sha(S.stored_bytes[path]):
                    newest[fname] = path
            files = [{'file_name': n, 'path': p, 'stored': True, 'sha256': S.items[pn][n]}
                     for n, p in sorted(newest.items())]
            if pn not in S.opened:
                return self._pgerr_open('%s is not checked out to you. In sparkCAD, check it out, then open it again.' % pn)
            change = 'already yours'
            return self._send(200, {'partNumber': pn, 'itemId': 'item-' + pn, 'change': change, 'files': files,
                                    'handover': [r for r in S.records if r['part_number'] == pn][-1]})
        if name == 'is_app_admin':
            who = (args.get('uid') or '')[4:]
            return self._send(200, args.get('app_key') == 'spark_cad' and LEVELS.get(who) == 'appadmin')
        if name == 'scad_engine_release' and S.engine is not None:
            return self._send(200, S.engine)
        if name == 'scad_checkout_state' and S.keeps:
            pn = args['p_part_number']
            return self._send(200, {'known': pn in S.items, 'rev': '', 'released': False, 'obsolete': False, 'held_by': '',
                                    'change_open': pn in S.items, 'mine': pn in S.opened, 'fusion_file': 'urn:x'})
        if name == 'scad_bundles':
            return self._send(200, [
                {'vault_id': p, 'working': {'files': []}, 'released': None, 'checked_out_by_me': p in S.opened}
                for p in S.items if args['p_query'] in p])
        if name == 'scad_part_types':
            return self._send(200, {'can_edit': False, 'types': [
                {'key': k, 'label': l, 'kinds': ['PRT'], 'files': [], 'position': 1, 'active': True, 'in_use': 0}
                for k, l in PT_LABELS.items()]})
        if name == 'scad_file_stored':
            hit = [(p, v) for p, v in S.pending.items() if v[2] == args['p_file']]
            if not hit or hit[0][0] not in S.stored_bytes:
                return self._pgerr('P0001', 'File not found')
            path, (pn, fname, _fid) = hit[0]
            if _sha(S.stored_bytes[path]) != args['p_sha256'] or len(S.stored_bytes[path]) != args['p_size']:
                return self._pgerr('P0001', 'bytes do not match')
            S.items[pn][fname] = args['p_sha256']
            return self._send(200, None)
        if name == 'scad_checkin':
            S.checkins.append((args['p_item'], args['p_comment']))
            return self._send(200, None)
        return self._pgerr('PGRST202', 'Could not find the function public.%s' % name, 404)


class S(object):
    """The fake vault's state."""


PT_LABELS = {'laser': 'Laser / plasma cut', 'other': 'Other part'}


@pytest.fixture
def server():
    S.calls, S.rpcs, S.records, S.checkins = [], [], [], []
    S.tokens, S.refresh, S.expired, S.n, S.expires_in = {}, {}, set(), 0, 3600
    S.counters, S.issued, S.max_number, S.items, S.pending, S.stored_bytes, S.refuse = {'PRT': 11}, {}, 9999, {}, {}, {}, {}
    S.opened, S.keeps = set(), True
    S.missing = set()
    S.engine = None                                   # None: the server has no scad_engine_release() yet
    S.files, S.own_files = '/spark_pdm_files', None    # ADR-230: where sparkCAD's files live; the own copy's health answer
    srv = HTTPServer(('127.0.0.1', 0), _Vault)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield 'http://127.0.0.1:%d' % srv.server_port
    srv.shutdown()
    srv.server_close()


def _login(server):
    v = vc.HttpVault(server, KEY)
    v.login('dan@spark.test', 'pw')
    return v


def test_reserve_before_login_says_log_in(server):
    with pytest.raises(vc.VaultUnavailable, match='log in'):
        vc.HttpVault(server, KEY).reserve('PRT', 2, 'dan')


def test_no_api_key_in_the_settings_is_said_plainly(server):
    with pytest.raises(vc.VaultUnavailable, match='api_key'):
        vc.HttpVault(server).login('dan@spark.test', 'pw')


def test_login_then_reserve_returns_the_vaults_numbers(server):
    v = _login(server)
    assert v.reserve('PRT', 3, 'dan') == ['PRT-0012', 'PRT-0013', 'PRT-0014']
    assert S.rpcs[-1] == ('scad_reserve_numbers', {'p_kind': 'PRT', 'p_count': 3})
    assert v.reserve('PRT', 1, 'dan') == ['PRT-0015']                   # the session is kept between calls


def test_more_than_fifty_numbers_are_taken_fifty_at_a_time(server):
    v = _login(server)
    numbers = v.reserve('SUB', 120, 'dan')
    assert len(numbers) == 120 and numbers[0] == 'SUB-0001' and numbers[-1] == 'SUB-0120'
    assert [a['p_count'] for n, a in S.rpcs if n == 'scad_reserve_numbers'] == [50, 50, 20]


def test_wrong_password_is_a_refusal_not_an_outage(server):
    v = vc.HttpVault(server, KEY)
    with pytest.raises(vc.VaultError, match='email or password') as err:
        v.login('dan@spark.test', 'nope')
    assert not isinstance(err.value, vc.VaultUnavailable) and err.value.reason == 'Invalid login credentials'


def test_the_vaults_reason_is_passed_through(server):
    v = _login(server)
    with pytest.raises(vc.VaultRefused, match='Kind must be PRT') as err:
        v._rpc('scad_reserve_numbers', {'p_kind': 'MFR', 'p_count': 1})
    assert err.value.status == 400


def test_numbers_running_out_is_a_refusal_and_nothing_is_returned(server):
    S.max_number = 12
    v = _login(server)
    with pytest.raises(vc.VaultRefused, match='No part numbers left for PRT') as err:
        v.reserve('PRT', 2, 'dan')
    assert not isinstance(err.value, vc.VaultUnavailable)


def test_an_answer_without_the_number_list_is_refused(server, monkeypatch):
    v = _login(server)
    monkeypatch.setattr(v, '_rpc', lambda *a, **k: {'numbers': ['PRT-0001']})
    with pytest.raises(vc.VaultError, match='no number list'):
        v.reserve('PRT', 1, 'dan')
    monkeypatch.setattr(v, '_rpc', lambda *a, **k: ['SUB-0001'])
    with pytest.raises(vc.VaultError, match='SUB'):
        v.reserve('PRT', 1, 'dan')


def test_an_expired_session_is_renewed_once(server):
    v = _login(server)
    S.expired.add(v.session['access_token'])
    assert v.reserve('PRT', 1, 'dan') == ['PRT-0012']
    assert [p for p, q in S.calls].count('/auth/v1/token') == 2          # the login, then one renewal


def test_a_session_about_to_run_out_is_renewed_before_the_call(server):
    S.expires_in = 30
    v = _login(server)
    first = v.session['access_token']
    v.reserve('PRT', 1, 'dan')
    assert v.session['access_token'] != first


def test_a_vault_without_the_add_in_call_says_which_migration_it_needs(server, tmp_path):
    v = _login(server)
    with pytest.raises(vc.VaultUnavailable, match='0211'):
        v._rpc('scad_no_such_call', {})


def test_a_404_names_the_migration_each_call_needs(server):
    v = _login(server)
    S.missing = {'scad_addin_open', 'scad_addin_save'}
    with pytest.raises(vc.VaultUnavailable, match='scad_addin_open call yet .it needs sparkCAD migration 0215 '):
        v.open_item('PRT-0001')
    with pytest.raises(vc.VaultUnavailable, match='scad_addin_save call yet .it needs sparkCAD migration 0211 '):
        v._rpc('scad_addin_save', {'p_handover': {}})


def test_engine_release_is_none_until_the_server_has_the_call(server):
    v = _login(server)
    assert v.engine_release() is None                  # HTTP 404 / PGRST202: treated as null
    S.engine = {'tag': None}
    assert v.engine_release() is None
    S.engine = {'tag': 'v0.1.0'}
    assert v.engine_release() == 'v0.1.0'


def test_engine_check_at_save(server, monkeypatch):
    import engine_version
    v = _login(server)
    assert vc.engine_check(v)['action'] == 'skip'
    S.engine = {'tag': 'v0.1.0'}
    monkeypatch.setattr(engine_version, 'read', lambda path=None: '0.1.0')
    assert vc.engine_check(v)['action'] == 'ok'
    monkeypatch.setattr(engine_version, 'read', lambda path=None: '0.0.9')
    got = vc.engine_check(v)
    assert got['action'] == 'block' and got['message'].startswith('SR Drawing is out of date: run pull.cmd')
    monkeypatch.setattr(engine_version, 'read', lambda path=None: '0.2.0-dev')
    assert vc.engine_check(v)['action'] == 'warn'
    assert vc.engine_check(None)['action'] == 'skip'


def test_http_vault_unreachable_is_reported_not_guessed():
    v = vc.HttpVault('http://127.0.0.1:9', KEY, timeout=2)
    with pytest.raises(vc.VaultUnavailable):
        v.login('dan@spark.test', 'pw')


def _package(folder, number, children=(), files=None):
    """A package folder as build_package leaves it: the files and `<number>.sparkcad.json`."""
    step = b'STEP-' + number.encode()
    files = files or {'step': ('%s.step' % number, step), 'drawing_pdf': ('%s.pdf' % number, b'%PDF-' + number.encode())}
    os.makedirs(folder)
    entries = []
    for role, (name, data) in files.items():
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(data)
        entries.append({'role': role, 'name': name, 'sha256': _sha(data),
                        'made_from': None if role == 'step' else _sha(step)})
    record = {'schema': 'sparkcad-handover', 'schema_version': 2, 'kind': number[:3], 'part_number': number,
              'status': 'ready', 'step_sha256': _sha(step), 'files': entries,
              'children': [{'part_number': c, 'qty': 1, 'source': 'made', 'kind': 'PRT', 'description': ''}
                           for c in children]
              + [{'part_number': '91292A111', 'qty': 4, 'source': 'bought', 'kind': None, 'description': 'Screw'}]}
    with open(os.path.join(folder, number + '.sparkcad.json'), 'w', encoding='utf-8') as f:
        json.dump(record, f)
    return str(folder), record


def test_upload_hands_the_record_over_as_is_and_sends_each_file(server, tmp_path):
    v = _login(server)
    S.issued['ASY-0001'] = 'ASY'
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    result = v.upload(folder, record)
    assert S.records == [record]                                          # the hand-over record, untouched
    assert sorted(p.rsplit('/', 1)[-1] for p in S.stored_bytes) == ['ASY-0001.pdf', 'ASY-0001.step']
    assert S.items['ASY-0001'] == {e['name']: e['sha256'] for e in record['files']}
    assert S.checkins == [] and result['kept_out']                         # it stays the engineer's (ADR-202)
    assert [n for n, _a in S.rpcs] == ['scad_addin_save', 'scad_file_stored', 'scad_file_stored']
    assert result['status'] == 'in work' and result['part_number'] == 'ASY-0001' and result['created']
    assert result['item_id'] == 'item-ASY-0001' and result['files'] == ['ASY-0001.step', 'ASY-0001.pdf']
    assert result['unknown_children'] == [] and result['kept'] == []


def test_an_older_sparkcad_still_gets_its_check_in(server, tmp_path):
    v = _login(server)
    S.issued['PRT-0001'], S.keeps = 'PRT', None
    v.upload(*_package(tmp_path / 'PRT-0001', 'PRT-0001'))
    assert S.checkins == [('item-PRT-0001', 'Saved from SR Drawing')]


def test_sparkcads_own_refusal_says_where_to_go_on(server, tmp_path):
    """ADR-202: the vault is the lock. Its words come through as they are, marked so the editor opens the item."""
    v = _login(server)
    S.issued['PRT-0001'], S.items['PRT-0001'] = 'PRT', {}
    with pytest.raises(vc.NotCheckedOut) as e:
        v.upload(*_package(tmp_path / 'PRT-0001', 'PRT-0001'))
    assert str(e.value) == 'PRT-0001 is not checked out to you. In sparkCAD, check it out, then save again.'
    assert S.stored_bytes == {} and S.checkins == []


def test_check_out_state_comes_in_one_call_or_from_an_older_sparkcads_list(server):
    v = _login(server)
    S.items['PRT-0001'] = {}
    S.opened.add('PRT-0001')
    assert v.checkout_state(' prt-0001 ')['fusion_file'] == 'urn:x' and [n for n, _a in S.rpcs] == ['scad_checkout_state']
    S.keeps = None
    old = v.checkout_state('PRT-0001')
    assert old['known'] and old['mine'] and old['fusion_file'] == '' and S.rpcs[-1][0] == 'scad_bundles'


def test_who_may_change_an_item(monkeypatch):
    """ADR-202: only the engineer who has the open change checked out; a new number is free."""
    monkeypatch.setattr(vc.HttpVault, '_rpc', lambda _s, name, _a: (_ for _ in ()).throw(
        vc.VaultUnavailable('it has no %s call yet' % name)))
    v, item = vc.HttpVault('http://vault.test'), {'vault_id': 'PRT-0001', 'rev': 'A', 'released': {'files': []}}
    monkeypatch.setattr(v, '_item', lambda _n: item)

    def says(**more):
        state = dict(item, **more)
        monkeypatch.setattr(v, '_item', lambda _n: state)
        return vc.checkout_problem('PRT-0001', v.checkout_state('PRT-0001'))
    change = {'files': []}
    assert says() == ''.join(['PRT-0001 has no open change. In sparkCAD, start a change (that checks it out to you), ',
                              'then save again.'])
    assert says(working=change).startswith('PRT-0001 is not checked out to you. In sparkCAD, check it out')
    assert says(working=change, checked_out_by_name='A. Engineer') == 'PRT-0001 is checked out to A. Engineer.'
    assert says(working=change, checked_out_by_me=True, checked_out_by_name='Me') == ''
    assert says(obsolete=True) == 'PRT-0001 is obsolete in sparkCAD.'
    monkeypatch.setattr(v, '_item', lambda _n: None)
    assert v.checkout_state('PRT-0002')['known'] is False
    assert vc.checkout_problem('PRT-0002', v.checkout_state('PRT-0002')) == ''


def test_a_second_save_sends_only_what_changed(server, tmp_path):
    v = _login(server)
    S.issued['PRT-0001'] = 'PRT'
    folder, record = _package(tmp_path / 'a' / 'PRT-0001', 'PRT-0001')
    v.upload(folder, record)
    sent = len(S.stored_bytes)
    with open(os.path.join(folder, 'PRT-0001.pdf'), 'wb') as f:
        f.write(b'%PDF-new')
    record['files'][1]['sha256'] = _sha(b'%PDF-new')
    result = v.upload(folder, record)
    assert len(S.stored_bytes) == sent + 1 and result['files'] == ['PRT-0001.pdf']
    assert result['unchanged'] == ['PRT-0001.step'] and not result['created']


def test_a_file_changed_after_the_package_was_built_is_not_sent(server, tmp_path):
    v = _login(server)
    S.issued['PRT-0001'] = 'PRT'
    folder, record = _package(tmp_path / 'PRT-0001', 'PRT-0001')
    with open(os.path.join(folder, 'PRT-0001.pdf'), 'ab') as f:
        f.write(b'edited')
    with pytest.raises(vc.VaultError, match='PRT-0001.pdf changed while it was being sent. Click Save'):
        v.upload(folder, record)
    assert not any(p.endswith('PRT-0001.pdf') for p in S.stored_bytes) and S.checkins == []


def test_files_the_vault_keeps_from_before_are_named(server, tmp_path):
    v = _login(server)
    S.issued['PRT-0001'] = 'PRT'
    S.items['PRT-0001'] = {'PRT-0001 notes.pdf': 'x'}
    S.opened.add('PRT-0001')
    folder, record = _package(tmp_path / 'PRT-0001', 'PRT-0001')
    assert v.upload(folder, record)['kept'] == ['PRT-0001 notes.pdf']


def test_children_the_vault_does_not_have_are_listed_and_never_sent_by_themselves(server, tmp_path):
    v = _login(server)
    S.issued.update({'ASY-0001': 'ASY', 'PRT-0001': 'PRT', 'PRT-0007': 'PRT'})
    S.items['PRT-0001'] = {}
    _package(tmp_path / 'PRT-0007', 'PRT-0007')         # a folder beside it is not a reason to send it (ADR-184)
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001', children=['PRT-0001', 'PRT-0007'])
    result = v.upload(folder, record)
    assert [r['part_number'] for r in S.records] == ['ASY-0001']
    assert result['contains'] == ['PRT-0001'] and result['unknown_children'] == ['PRT-0007']


def test_a_listed_file_missing_from_the_folder_sends_nothing(server, tmp_path):
    v = _login(server)
    S.issued['ASY-0001'] = 'ASY'
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    os.remove(os.path.join(folder, 'ASY-0001.pdf'))
    with pytest.raises(vc.VaultError, match='ASY-0001.pdf'):
        v.upload(folder, record)
    assert S.records == []


def test_the_vaults_refusal_of_a_package_comes_back_in_its_words(server, tmp_path):
    v = _login(server)
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    with pytest.raises(vc.VaultRefused, match='ASY-0001 was not issued by the vault') as err:
        v.upload(folder, record)
    assert err.value.status == 400 and not isinstance(err.value, vc.VaultUnavailable)


def test_upload_before_login_says_log_in(server, tmp_path):
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    with pytest.raises(vc.VaultUnavailable, match='log in'):
        vc.HttpVault(server, KEY).upload(folder, record)


def test_upload_to_an_unreachable_vault_is_reported_not_guessed(tmp_path):
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    v = vc.HttpVault('http://127.0.0.1:9', KEY, timeout=2)
    v.session = {'access_token': 't', 'refresh_token': '', 'expires_at': 9e9}
    with pytest.raises(vc.VaultUnavailable):
        v.upload(folder, record)


def test_an_answer_that_does_not_name_the_package_is_refused(server, tmp_path, monkeypatch):
    v = _login(server)
    folder, record = _package(tmp_path / 'ASY-0001', 'ASY-0001')
    monkeypatch.setattr(v, '_rpc', lambda *a, **k: {'partNumber': 'ASY-0002'})
    with pytest.raises(vc.VaultError, match='ASY-0001 is not named in it.*Try again'):
        v.upload(folder, record)


def test_the_part_type_list_comes_from_sparkcad(server):
    v = _login(server)
    assert [t['key'] for t in v.part_types()] == ['laser', 'other']
    assert S.rpcs[-1] == ('scad_part_types', {})


def test_the_picked_part_type_rides_in_the_record_and_sparkcad_answers(server, tmp_path):
    v = _login(server)
    S.issued['PRT-0001'] = 'PRT'
    S.issued['PRT-0002'] = 'PRT'
    folder, record = _package(tmp_path / 'PRT-0001', 'PRT-0001')
    record['part_type'] = 'laser'
    assert v.upload(folder, record)['part_type'] == {'key': 'laser', 'label': 'Laser / plasma cut', 'status': 'set'}
    assert S.records[-1]['part_type'] == 'laser'
    folder, record = _package(tmp_path / 'PRT-0002', 'PRT-0002')
    record['part_type'] = 'wood'
    assert v.upload(folder, record)['part_type']['status'] == 'refused'


def test_the_save_message_says_what_happened_to_the_part_type(monkeypatch, tmp_path):
    from srdp_lifecycle import flow, package

    class Client(object):
        def __init__(self, answer):
            self.answer = answer

        def upload(self, folder, record):
            return dict(self.answer, status='in work')
    monkeypatch.setattr(flow, 'handover_record', lambda work: {'part_number': 'PRT-0001'})
    monkeypatch.setattr(flow.stepcopy, 'ensure_ap242', lambda step: None)
    built = []
    monkeypatch.setattr(package, 'build_package', lambda root, rec, files, wanted, words=None: built.append(rec) or ('f', rec))
    work = {'step': 'PRT-0001.step'}
    ok = flow.save_to_vault(work, {}, [], {}, str(tmp_path), Client(
        {'part_type': {'key': 'laser', 'label': 'Laser / plasma cut', 'status': 'set'}}), part_type='laser')
    assert built[-1]['part_type'] == 'laser' and 'Part type set in sparkCAD: Laser / plasma cut.' in ok['message']
    no = flow.save_to_vault(work, {}, [], {}, str(tmp_path), Client(
        {'part_type': {'key': 'x', 'status': 'refused', 'reason': 'Pick a part type from the list'}}), part_type='x')
    assert 'Part type not set in sparkCAD (Pick a part type from the list)' in no['message']


def test_open_item_asks_sparkcad_for_the_number_and_returns_its_answer(server, tmp_path):
    v = _login(server)
    S.issued['PRT-0001'] = 'PRT'
    folder, record = _package(tmp_path / 'PRT-0001', 'PRT-0001')
    v.upload(folder, record)
    out = v.open_item(' prt-0001 ')
    assert S.rpcs[-1] == ('scad_addin_open', {'p_part_number': 'PRT-0001'})
    assert out['change'] == 'already yours' and out['handover'] == record
    # to look at (ADR-303): a call of its own, and a sparkCAD without it is no fault
    assert v.view_item(' prt-0001 ')['handover'] == record
    assert S.rpcs[-1] == ('scad_addin_view', {'p_part_number': 'PRT-0001', 'p_which': None})      # sparkCAD picks (ADR-338)
    S.missing = {'scad_addin_view'}
    assert v.view_item('PRT-0001') is None
    assert sorted(f['file_name'] for f in out['files']) == ['PRT-0001.pdf', 'PRT-0001.step']


def test_open_item_passes_sparkcads_refusal_on_in_its_words(server):
    v = _login(server)
    with pytest.raises(vc.VaultRefused, match='PRT-0099 is not in sparkCAD'):
        v.open_item('PRT-0099')


def test_download_writes_the_stored_bytes(server, tmp_path):
    v = _login(server)
    S.stored_bytes['makers/a/PRT-0001.step'] = b'STEP bytes'
    dest = str(tmp_path / 'in' / 'PRT-0001.step')
    assert v.download('makers/a/PRT-0001.step', dest) == dest           # sparkCAD's table path, as it answers
    with open(dest, 'rb') as f:
        assert f.read() == b'STEP bytes'
    assert ('/spark_pdm_files/download', {'path': 'cad/makers/a/PRT-0001.step'}) in S.calls
    v.download('cad/makers/a/PRT-0001.step', dest)                         # an already prefixed path is kept
    assert S.calls[-1] == ('/spark_pdm_files/download', {'path': 'cad/makers/a/PRT-0001.step'})


def _own_copy():
    S.files, S.own_files = '/spark_cad_files', {'ok': True, 'scope': 'cad'}


def test_sparkcads_own_file_service_is_used_when_the_server_has_one(server, tmp_path):
    """ADR-230: uploads and downloads go to sparkCAD's own copy, asked once; the shared copy refuses them there."""
    _own_copy()
    v = _login(server)
    S.issued['PRT-0001'] = 'PRT'
    v.upload(*_package(tmp_path / 'PRT-0001', 'PRT-0001'))
    stored = sorted(S.stored_bytes)
    assert stored and v.files_path == '/spark_cad_files'
    dest = str(tmp_path / 'back.bin')
    v.download(stored[0], dest)
    paths = [c[0] for c in S.calls]
    assert paths.count('/spark_cad_files/healthz') == 1
    assert '/spark_cad_files/upload' in paths and paths[-1] == '/spark_cad_files/download'
    assert not [x for x in paths if x.startswith('/spark_pdm_files')]


@pytest.mark.parametrize('answer', [None, {'ok': True}, {'ok': True, 'scope': 'all'}, {'ok': True, 'scope': 'pdm'},
                                    {'ok': False, 'scope': 'cad'}, ['cad']])
def test_without_an_own_copy_the_shared_file_service_is_used(server, tmp_path, answer):
    """ADR-230: only an answer that names the sparkCAD copy switches the address."""
    S.own_files = answer
    v = _login(server)
    S.stored_bytes['makers/a/PRT-0001.step'] = b'STEP bytes'
    v.download('makers/a/PRT-0001.step', str(tmp_path / 'a.step'))
    v.download('makers/a/PRT-0001.step', str(tmp_path / 'b.step'))
    paths = [c[0] for c in S.calls]
    assert paths.count('/spark_cad_files/healthz') == 1 and paths[-1] == '/spark_pdm_files/download'
    assert v.files_path == '/spark_pdm_files'


def test_the_own_copy_is_asked_for_again_after_a_minute(server, tmp_path, monkeypatch):
    """ADR-230: a server switched while Fusion is open is picked up without a restart."""
    clock = [1000.0]
    monkeypatch.setattr(vc.time, 'monotonic', lambda: clock[0])
    v = _login(server)
    S.stored_bytes['makers/a/PRT-0001.step'] = b'STEP bytes'
    v.download('makers/a/PRT-0001.step', str(tmp_path / 'a.step'))
    _own_copy()
    clock[0] += 30
    with pytest.raises(vc.VaultRefused):                                 # the old address no longer serves it
        v.download('makers/a/PRT-0001.step', str(tmp_path / 'b.step'))
    clock[0] += 31
    v.download('makers/a/PRT-0001.step', str(tmp_path / 'c.step'))
    assert S.calls[-1][0] == '/spark_cad_files/download'


def test_an_address_written_in_the_settings_is_used_without_asking(server, tmp_path):
    _own_copy()
    S.files = '/my_files'
    v = vc.from_settings({'mode': 'http', 'url': server, 'api_key': KEY, 'files_path': 'my_files/'})
    v.login('dan@spark.test', 'pw')
    S.stored_bytes['makers/a/PRT-0001.step'] = b'STEP bytes'
    v.download('makers/a/PRT-0001.step', str(tmp_path / 'a.step'))
    paths = [c[0] for c in S.calls]
    assert '/spark_cad_files/healthz' not in paths and paths[-1] == '/my_files/download'


def test_a_file_the_vault_does_not_send_is_named_and_nothing_is_left(server, tmp_path):
    v = _login(server)
    dest = str(tmp_path / 'PRT-0001.pdf')
    with pytest.raises(vc.VaultRefused, match='did not send PRT-0001.pdf: File not found'):
        v.download('makers/a/PRT-0001.pdf', dest)
    assert os.listdir(str(tmp_path)) == []


def test_download_renews_an_expired_session_once(server, tmp_path):
    v = _login(server)
    S.stored_bytes['makers/a/x.step'] = b'x'
    S.expired.add(v.session['access_token'])
    v.download('makers/a/x.step', str(tmp_path / 'x.step'))
    assert [p for p, q in S.calls].count('/auth/v1/token') == 2


def test_open_from_vault_and_save_back_over_http(server, tmp_path):
    """The whole loop against sparkCAD's calls: save, open on another PC, edit, save back."""
    from srdp_lifecycle import flow
    v = _login(server)
    S.issued['PRT-0001'] = 'PRT'
    folder, record = _package(tmp_path / 'pc1' / 'PRT-0001', 'PRT-0001',
                              files={'step': ('PRT-0001.step', b'STEP-PRT-0001'),
                                     'drawing_source': ('PRT-0001.srdrawing', b'{"v": 1}')})
    record.update(description='BRACKET', rev=None, drawing_source='PRT-0001.srdrawing')
    v.upload(folder, record)
    out = flow.open_from_vault(v, 'PRT-0001', str(tmp_path / 'pc2'))
    assert 'checked out to you' in out['message']
    with open(out['drawing'], 'rb') as f:
        assert f.read() == b'{"v": 1}'
    with open(out['drawing'], 'w', encoding='utf-8') as f:
        f.write('{"v": 2}')
    S.rpcs[:] = []
    work = flow.load_work(out['work'])
    flow.save_to_vault(work, {'drawing_source': out['drawing']}, ['drawing_source'], {},
                       os.path.join(out['work'], 'packages'), v)
    sent = [a['p_handover'] for n, a in S.rpcs if n == 'scad_addin_save'][0]
    assert sent['step_sha256'] == record['step_sha256']
    assert [n for n, _a in S.rpcs].count('scad_file_stored') == 1          # only the edited drawing went up


def test_release_dates_reads_the_page_list_and_takes_only_this_item(monkeypatch):
    """ADR-178: the newest rev's approval day comes from the sparkCAD page's own item list; nothing is checked out."""
    v = vc.HttpVault('http://vault.test')
    asked = []

    def rpc(name, args):
        asked.append((name, args))
        return [{'vault_id': 'PRT-00340', 'part_number': 'PRT-00340', 'revisions': [
                    {'rev': 'C', 'released_at': '2026-01-01T12:00:00+00:00'}]},
                {'vault_id': 'PRT-0034', 'part_number': 'PRT-0034', 'revisions': [
                    {'rev': 'B', 'released_at': None}, {'rev': 'A', 'released_at': '2026-12-21T12:00:00.5+00:00'}]}]
    monkeypatch.setattr(v, '_rpc', rpc)
    assert v.release_dates(' prt-0034 ') == {'A': '2026-12-21'}
    assert asked == [('scad_bundles', {'p_query': 'PRT-0034'})]
    assert v.release_dates('PRT-9999') == {}


def test_the_version_sparkcad_shows_is_the_only_one_read(monkeypatch):
    """ADR-338: sparkCAD's list says which version this person sees; one it holds back is not fetched, listed or named."""
    from srdp_lifecycle import strip
    v = vc.HttpVault('http://vault.test')
    drawing = {'file_name': 'P.srdrawing', 'stored': True, 'sha256': 'a' * 64, 'path': 'new'}
    row = {'vault_id': 'PRT-0001', 'rev': 'A', 'working': {'files': [drawing]},
           'released': {'files': [dict(drawing, path='approved', file_name='A.srdrawing')]}}
    monkeypatch.setattr(v, '_rpc', lambda name, args: [row])
    assert v.find_drawing('PRT-0001')['path'] == 'new'              # a sparkCAD that does not say so yet
    row['shown'] = 'released'
    assert v.find_drawing('PRT-0001')['path'] == 'approved' and strip._documents(row) == (['A.srdrawing'], 0, 'released')
    row['released'] = None
    assert v.find_drawing('PRT-0001') is None and v.items() == [] and strip._documents(row) == ([], 0, '')


def test_open_from_vault_lists_the_items_to_pick_from(monkeypatch):
    """ADR-185: items with a drawing or a model, not the obsolete ones; nothing is checked out."""
    v = vc.HttpVault('http://vault.test')
    asked = []
    drawing = {'file_name': 'P.srdrawing', 'stored': True, 'sha256': 'a' * 64, 'path': 'makers/x/P.srdrawing'}
    step = dict(drawing, file_name='P.step')

    def rpc(name, args):
        asked.append((name, args))
        return [{'vault_id': 'PRT-0001', 'description': 'PLATE', 'rev': 'A', 'working': None, 'released': {'files': [drawing]}},
                {'vault_id': 'PRT-0002', 'released': {'files': [dict(drawing, file_name='P.pdf')]}},
                {'vault_id': 'PRT-0003', 'obsolete': True, 'released': {'files': [drawing]}},
                {'vault_id': 'ASY-0003', 'rev': 'B', 'working': {'files': [step]}, 'released': None,
                 'checked_out_by_name': 'A. Engineer'},
                {'vault_id': 'PRT-0009', 'working': {'files': [drawing]}, 'released': {'files': [drawing]}, 'checked_out_by_me': True,
                 'checked_out_by_name': 'Me'},
                {'vault_id': 'PRT-0010', 'rev': 'A', 'working': {'files': []}, 'released': {'files': [drawing, step]},  # not checked in yet
                 'checked_out_by_name': 'A. Engineer'}]
    monkeypatch.setattr(v, '_rpc', rpc)
    got = v.items()
    assert asked == [('scad_bundles', {'p_query': ''})]
    assert got == [{'number': 'ASY-0003', 'rev': 'B', 'drawing': False, 'description': '', 'mine': False, 'change': True,
                    'held_by': 'A. Engineer'},
                   {'number': 'PRT-0001', 'rev': 'A', 'drawing': True, 'description': 'PLATE', 'mine': False, 'change': False,
                    'held_by': ''},
                   {'number': 'PRT-0009', 'rev': '', 'drawing': True, 'description': '', 'mine': True, 'change': True,
                    'held_by': ''},
                   {'number': 'PRT-0010', 'rev': 'A', 'drawing': True, 'description': '', 'mine': False, 'change': True,
                    'held_by': 'A. Engineer'}]
