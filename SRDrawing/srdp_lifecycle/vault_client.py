"""The only way the add-in talks to the vault: the sparkCAD vault in the Spark Robotic Internal Apps Platform (IAP).

Interface, duck-typed:
    reserve(kind, count, user) -> list of `count` new numbers of that kind, recorded as taken by the signed-in user
    upload(package_folder, handover) -> what the vault did with one Save to vault package

The tests' stand-in vault (FakeVault) lives in tests/fake_vault.py, never here: no engineer can save to it (U1).
HttpVault talks to sparkCAD (S6a: the IAP sparkCAD vault is the only vault; ADR-102, ADR-107). It signs in with the
engineer's own platform login and uses the calls the sparkCAD page uses, plus the one call made for the add-in:
    sign in          POST <url>/auth/v1/token?grant_type=password          (the platform's login)
    numbers          POST <url>/rest/v1/rpc/scad_reserve_numbers
    Save to vault    POST <url>/rest/v1/rpc/scad_addin_save                (takes the hand-over record as is)
                     POST <url>/spark_pdm_files/upload?prefix=cad&path=..  (each file it asks for, as the page does)
                     POST <url>/rest/v1/rpc/scad_file_stored
    view only        POST <url>/rest/v1/rpc/scad_addin_view                (files and record, nothing checked out; ADR-303)
    same model       POST <url>/rest/v1/rpc/scad_same_model                (the hand-over record in, the item that has this model out; ADR-342)
    approval dates   POST <url>/rest/v1/rpc/scad_bundles                   (the page's own item list)
    who and what     GET  <url>/auth/v1/user                               (the signed-in user, checked by the server)
                     POST <url>/rest/v1/rpc/is_app_admin                   (sparkCAD Engineer: the check the vault's
                                                                            own calls make, scad__engineer)
                     GET  <url>/rest/v1/app_memberships?app=eq.spark_cad   (any sparkCAD row: Read-only)
The vault's address and the platform's public API key come from the add-in's settings file (vault.json in the add-in
settings folder), never from the repo. The password is never stored. An Engineer's session is remembered on this PC for its Windows user
(kept_sign_in, ADR-212), so the password is typed once. Errors are raised, never turned into made-up numbers.
"""
import datetime
import hashlib
import json
import os
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request

KINDS = ('PRT', 'SUB', 'ASY', 'CBL', 'WIR')
SETTINGS_NAME = 'vault'
CAD_PREFIX = 'cad'   # the file service's folder for sparkCAD files (uploads and downloads)
DEFAULTS = {
    'mode': 'off',                      # off | http (U1: the tests' fake vault is not a mode)
    'url': '',                          # platform address, for example https://iap.example
    'api_key': '',                      # the platform's public (anon) API key, as its web pages carry it
    'files_path': '/spark_pdm_files',   # the shared file service; sparkCAD's own is asked for first (ADR-230)
    'timeout_s': 10,
    'upload_timeout_s': 300,            # a package carries STEP, F3D, PDF and Fusion's DXF or 3MF
}
# ADR-230: sparkCAD's files have their own copy of the file service on a server that was given one. The add-in asks
# it who it is and uses it only when it answers as the sparkCAD copy; otherwise the shared address serves the files.
OWN_FILES_PATH = '/spark_cad_files'
FILES_ASK_AGAIN_S = 60                  # a "no own copy" answer is trusted this long; a yes for the life of the client
APP_KEY = 'spark_cad'                   # sparkCAD's key in the platform's app_memberships
LEVELS = ('engineer', 'readonly', 'none')
RENEW_LEFT_S = 60                       # a session is renewed when less than this is left (they last an hour)
LOGIN_REFUSED = (400, 401, 403, 422)    # the platform's "no" to a login or a renewal
# The sparkCAD migration that adds each add-in call, named when the vault answers 404 for it.
MIGRATION_OF = {'scad_same_model': '0324', 'scad_addin_numbers': '0312', 'scad_addin_view': '0297', 'scad_checkout_state': '0248', 'scad_start_change': '0204', 'scad_checkout': '0204', 'scad_addin_open': '0215', 'scad_addin_save': '0211', 'scad_file_stored': '0211',
                'scad_checkin': '0211', 'scad_part_types': '0211', 'scad_reserve_numbers': '0211'}
NUMBERS_MAX = 500                       # scad_addin_numbers takes this many at a time
RESERVE_MAX = 50                        # scad_reserve_numbers takes 1 to 50 at a time
CHECKIN_COMMENT = 'Saved from SR Drawing'
STRIP_COMMENT = 'Started from Fusion'              # the reason noted for a change started in the strip (ADR-220)


class VaultError(Exception):
    """The vault said no, or its answer cannot be used."""


class VaultUnavailable(VaultError):
    """No answer from the vault (not set up, not reachable, not signed in, or the call does not exist yet)."""


class VaultRefused(VaultError):
    """The vault answered and said no; `status` is its HTTP code, `reason` its own words, `hint` its machine-readable
    word ('open_item': the engineer goes on in sparkCAD, on that item, ADR-202)."""

    def __init__(self, message, status, reason='', hint=''):
        VaultError.__init__(self, message)
        self.status = status
        self.reason = reason
        self.hint = hint


OPEN_ITEM = 'open_item'


class NotCheckedOut(VaultRefused):
    """The item is in sparkCAD and not checked out to the signed-in engineer, so nothing was sent (ADR-202)."""

    def __init__(self, message):
        VaultRefused.__init__(self, message, 400, message, OPEN_ITEM)


def checkout_problem(number, state, again='save again'):
    """Why the engineer cannot change this item now, and what to do; '' when they can (ADR-202): a number sparkCAD does
    not have yet, or an open change checked out to them. `state` is HttpVault.checkout_state's answer. sparkCAD says
    the same in scad_addin_save and scad_addin_open; it has the last word."""
    if not state.get('known') or state.get('mine'):
        return ''
    if state.get('obsolete'):
        return '%s is obsolete in sparkCAD.' % number
    if state.get('held_by'):
        return '%s is checked out to %s.' % (number, state['held_by'])
    if state.get('change_open'):
        return '%s is not checked out to you. In sparkCAD, check it out, then %s.' % (number, again)
    return '%s has no open change. In sparkCAD, start a change (that checks it out to you), then %s.' % (number, again)


def _no_answer(error):
    return VaultUnavailable('sparkCAD did not answer. Check the internet connection, then try again (%s)'
                            % getattr(error, 'reason', error))


def _odd_answer(what):
    return VaultError('sparkCAD sent an answer SR Drawing cannot use (%s). Try again; if it says this twice, tell your '
                      'sparkCAD admin' % what)


def _refused(status, reason, hint=''):
    if hint == OPEN_ITEM:
        return NotCheckedOut(reason)
    if reason and status < 500:
        return VaultRefused('sparkCAD said no: %s' % reason, status, reason)
    return VaultRefused('sparkCAD had a problem (%s). Try again in a minute; if it says this twice, tell your sparkCAD '
                        'admin' % (reason or 'HTTP %d' % status), status, reason)


def _now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def _editable(version):
    """The stored .srdrawing files of one version of an item, as scad_bundles lists them."""
    return [f for f in (version or {}).get('files') or [] if f.get('stored') and f.get('sha256') and f.get('path')
            and (f.get('file_name') or '').lower().endswith('.srdrawing')]


def _check_request(kind, count):
    if kind not in KINDS:
        raise VaultError('unknown kind %r (vault kinds: %s)' % (kind, ', '.join(KINDS)))
    if not isinstance(count, int) or count < 1:
        raise VaultError('count must be 1 or more')


def _open_answer(answer, number):
    """Check scad_addin_open's answer: it names the item, lists files and carries the hand-over record."""
    if not isinstance(answer, dict) or (answer.get('partNumber') or '').upper() != number:
        raise _odd_answer('%s is not named in it' % number)
    if not isinstance(answer.get('files'), list) or not isinstance(answer.get('handover'), dict):
        raise _odd_answer('%s has no file list or no hand-over record' % number)
    return answer


def _reason(raw):
    """The vault's own words from an error answer: PostgREST and the auth service answer JSON, the file service
    {"error": ...}; anything else is passed on as text."""
    text = (raw or b'').decode('utf-8', 'replace').strip()
    try:
        value = json.loads(text)
    except ValueError:
        return text
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ('message', 'msg', 'error_description', 'error', 'detail', 'title'):
            if isinstance(value.get(key), str) and value[key]:
                return value[key]
    return text


def _hint(raw):
    try:
        value = json.loads((raw or b'').decode('utf-8', 'replace'))
    except ValueError:
        return ''
    return str(value.get('hint') or '') if isinstance(value, dict) else ''


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


class HttpVault(object):
    """The sparkCAD vault over HTTP. Sign in once with login(); the session is kept (and renewed) for later calls.
    store: where this PC remembers an Engineer's sign-in (kept_sign_in.Store), or None to remember nothing."""

    def __init__(self, base_url, api_key='', timeout=DEFAULTS['timeout_s'], files_path=DEFAULTS['files_path'],
                 upload_timeout=DEFAULTS['upload_timeout_s'], store=None):
        self.base_url = (base_url or '').rstrip('/')
        self.api_key = (api_key or '').strip()
        self.files_path = '/' + (files_path or DEFAULTS['files_path']).strip('/')
        # Only the default address is looked up; any other one in vault.json is used as written.
        self._files_fixed = self.files_path != DEFAULTS['files_path']
        self._files_own = False
        self._files_asked = None            # time.monotonic() of the last "no own copy" answer
        self.timeout = timeout
        self.upload_timeout = upload_timeout
        self.session = None                 # {'access_token', 'refresh_token', 'expires_at'}
        self.user_info = None               # {'id', 'email'} of the signed-in user, from the server
        self.store = store
        self.kept = False                   # this session is the one the store holds
        self.email = ''
        self.signed_in_at = 0.0

    # ---- transport ----
    def _open(self, path, data, headers, timeout):
        """(status, raw body) of one request; HTTP errors come back as their status, no answer is raised."""
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except (urllib.error.URLError, OSError) as e:
            raise _no_answer(e)

    def _own_files_copy(self):
        """True when this server has sparkCAD's own file service: its health answer names the scope `cad`."""
        req = urllib.request.Request(self.base_url + OWN_FILES_PATH + '/healthz', headers={'Accept': 'application/json'},
                                     method='GET')
        try:
            with urllib.request.urlopen(req, timeout=min(self.timeout, 5)) as resp:
                answer = json.loads(resp.read().decode('utf-8') or 'null')
        except (urllib.error.URLError, OSError, ValueError):
            return False
        return isinstance(answer, dict) and answer.get('ok') is True and answer.get('scope') == 'cad'

    def _files(self):
        """The file service address for sparkCAD files on this server (ADR-230)."""
        if self._files_fixed or self._files_own:
            return self.files_path
        now = time.monotonic()
        if self._files_asked is None or now - self._files_asked >= FILES_ASK_AGAIN_S:
            self._files_own = self._own_files_copy()
            self._files_asked = now
            if self._files_own:
                self.files_path = OWN_FILES_PATH
        return self.files_path

    def _fetch(self, path, dest, timeout):
        """GET path into dest (written beside it first, so a cut download leaves nothing). (status, raw error body);
        HTTP errors come back as their status."""
        req = urllib.request.Request(self.base_url + path, headers=self._headers({'Accept': '*/*'}), method='GET')
        part = dest + '.part'
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
                with open(part, 'wb') as out:
                    shutil.copyfileobj(resp, out, 1 << 20)
                os.replace(part, dest)
                return resp.status, b''
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except (urllib.error.URLError, OSError) as e:
            if os.path.exists(part):
                os.remove(part)
            raise _no_answer(e)

    def _headers(self, extra=None, auth=True):
        if not self.api_key:
            raise VaultUnavailable('vault.json has no api_key (the platform\'s public API key); ask the platform admin')
        h = {'apikey': self.api_key, 'Accept': 'application/json'}
        if auth:
            if not self.session:
                raise VaultUnavailable('the vault wants you to log in first')
            h['Authorization'] = 'Bearer ' + self.session['access_token']
        h.update(extra or {})
        return h

    def _token(self, grant, body):
        status, raw = self._open('/auth/v1/token?grant_type=' + grant, json.dumps(body).encode('utf-8'),
                                 self._headers({'Content-Type': 'application/json'}, auth=False), self.timeout)
        if status == 429:
            raise VaultRefused('too many failed logins; try again in a few minutes', 429, _reason(raw))
        if status in LOGIN_REFUSED:
            raise VaultRefused('the vault did not accept that email or password', status, _reason(raw))
        if status // 100 != 2:
            raise VaultRefused('the vault\'s login refused (HTTP %d): %s' % (status, _reason(raw)), status, _reason(raw))
        try:
            answer = json.loads(raw.decode('utf-8'))
            self.session = {'access_token': answer['access_token'], 'refresh_token': answer.get('refresh_token') or '',
                            'expires_at': time.time() + float(answer.get('expires_in') or 3600)}
            if isinstance(answer.get('user'), dict):
                self.user_info = {'id': answer['user'].get('id') or '', 'email': answer['user'].get('email') or ''}
        except (ValueError, KeyError, TypeError):
            raise VaultError('the vault\'s login answer has no session')
        return answer

    def _fresh(self):
        """Renew the session a minute before it runs out (the platform's sessions last an hour)."""
        s = self.session
        if s and s.get('refresh_token') and time.time() > s['expires_at'] - RENEW_LEFT_S:
            self._renew()

    def _renew(self, min_left=RENEW_LEFT_S):
        """Renew the session. A remembered sign-in is shared by Fusion and every editor window on this PC, and the
        platform turns the renewal token over each time it is used: so one of them renews at a time, and the others
        take what it kept (ADR-212). A renewal the platform refuses (signed out, access removed, password changed)
        forgets the sign-in on this PC."""
        if not self.kept or self.store is None:
            return self._token('refresh_token', {'refresh_token': self.session['refresh_token']})
        with self.store.lock():
            kept = self.store.load()
            if kept is None:                # signed out in another SR Tools window
                self._drop()
                raise VaultUnavailable('the vault wants you to log in first')
            if kept['refresh_token'] != self.session['refresh_token'] and kept['expires_at'] > time.time() + min_left:
                return self._take_kept(kept)        # another window renewed it already
            try:
                self._token('refresh_token', {'refresh_token': kept['refresh_token']})
            except VaultRefused as e:
                if e.status in LOGIN_REFUSED:
                    self.store.clear()
                    self._drop()
                    raise VaultUnavailable('the vault wants you to log in first (your kept sign-in is no longer '
                                           'accepted)')
                raise
            self.email, self.signed_in_at = kept['email'], kept['signed_in_at']
            self.store.save(self.session, self.email, self.signed_in_at)

    def _take_kept(self, kept):
        self.session = {'access_token': kept['access_token'], 'refresh_token': kept['refresh_token'],
                        'expires_at': kept['expires_at']}
        if kept['email'] != self.email:
            self.user_info = None
        self.email, self.signed_in_at, self.kept = kept['email'], kept['signed_in_at'], True

    def _drop(self):
        self.session, self.user_info, self.kept, self.email, self.signed_in_at = None, None, False, '', 0.0

    def _send(self, path, data, content_type, timeout=None, length=None):
        """POST with the session; one renewal and retry when the vault says the session ran out. `data` is bytes, or
        an open file sent as it is read (then `length` is its size)."""
        extra = {'Content-Type': content_type}
        if length is not None:
            extra['Content-Length'] = str(length)
        self._fresh()
        status, raw = self._open(path, data, self._headers(extra), timeout)
        if status == 401 and self.session and self.session.get('refresh_token'):
            self._renew()
            if hasattr(data, 'seek'):
                data.seek(0)
            status, raw = self._open(path, data, self._headers(extra), timeout)
        if status == 401:
            raise VaultUnavailable('the vault wants you to log in first (HTTP 401)')
        if status // 100 != 2:
            reason = _reason(raw)
            if status == 404 and '/rpc/' in path:
                call = path.rsplit('/', 1)[-1]
                raise VaultUnavailable('sparkCAD is older than this SR Drawing and cannot do this yet. Tell your sparkCAD '
                                       'admin: it has no %s call yet (it needs sparkCAD migration %s or later)'
                                       % (call, MIGRATION_OF.get(call, '0211')))
            raise _refused(status, reason, _hint(raw))
        return raw

    def _get_json(self, path):
        """GET a JSON answer with the session. A session that has run out and cannot be renewed is a log-in-first."""
        self._fresh()
        req = urllib.request.Request(self.base_url + path, headers=self._headers(), method='GET')
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status, raw = resp.status, resp.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        except (urllib.error.URLError, OSError) as e:
            raise _no_answer(e)
        if status in (401, 403) and path.startswith('/auth/'):
            raise VaultUnavailable('the vault wants you to log in first (HTTP %d)' % status)
        if status == 401:
            raise VaultUnavailable('the vault wants you to log in first (HTTP 401)')
        if status // 100 != 2:
            reason = _reason(raw)
            raise _refused(status, reason, _hint(raw))
        try:
            return json.loads(raw.decode('utf-8') or 'null')
        except ValueError:
            raise _odd_answer('%s is not JSON' % path)

    def _rpc(self, name, args):
        raw = self._send('/rest/v1/rpc/' + name, json.dumps(args).encode('utf-8'), 'application/json')
        try:
            return json.loads(raw.decode('utf-8') or 'null')
        except ValueError:
            raise _odd_answer('%s is not JSON' % name)

    # ---- the interface ----
    def login(self, user, password):
        """Sign in with the engineer's own platform login (email and password). The session lives only here until
        remember() keeps it."""
        self.kept = False
        answer = self._token('password', {'email': (user or '').strip(), 'password': password or ''})
        self.email = (self.user_info or {}).get('email') or (user or '').strip()
        self.signed_in_at = time.time()
        return answer

    def remember(self):
        """Keep this sign-in on this PC for its Windows user (ADR-212). Call it only once the server has said the user
        is a sparkCAD Engineer: nobody else's sign-in is kept. True when it was kept."""
        if self.store is None or not self.session or not self.session.get('refresh_token'):
            return False
        with self.store.lock():
            self.kept = self.store.save(self.session, self.email, self.signed_in_at)
        return self.kept

    def resume(self):
        """Take up the sign-in this PC remembers, without a password. True when there is one. Nothing is asked of
        the server here: the first call renews it when it has to."""
        kept = self.store.load() if self.store is not None else None
        if kept is None:
            return False
        self.user_info = None
        self._take_kept(kept)
        return True

    def forget(self, tell_server=False):
        """Sign out on this PC: the kept sign-in is deleted, for Fusion and every editor window. tell_server also ends
        this one session on the platform (never the user's sessions in a browser or on another PC)."""
        if tell_server and self.session:
            try:
                self._open('/auth/v1/logout?scope=local', b'{}', self._headers({'Content-Type': 'application/json'}),
                           self.timeout)
            except VaultError:
                pass                        # not reachable: the PC still forgets it
        if self.store is not None:
            with self.store.lock():
                self.store.clear()
        self._drop()

    def adopt(self, handed):
        """Use a session another client of this program lent (hand_over): its access token only, never renewed here."""
        self.session = {'access_token': handed['access_token'], 'refresh_token': '',
                        'expires_at': float(handed.get('expires_at') or 0)}
        self.user_info = None

    def hand_over(self, min_left=120):
        """The access token for one short question asked through another client (the vault lock in Fusion), renewed
        first when less than `min_left` seconds are left. {'access_token', 'expires_at'}. Raises VaultUnavailable when
        not signed in."""
        s = self.session
        if not s:
            raise VaultUnavailable('the vault wants you to log in first')
        if s.get('refresh_token') and time.time() > s['expires_at'] - min_left:
            self._renew(min_left)
        return {'access_token': self.session['access_token'], 'expires_at': self.session['expires_at']}

    def live(self):
        """True while the session can still make calls: its token has time left, or it can be renewed. A remembered
        sign-in that was signed out in another SR Tools window is over here too."""
        if self.kept and not self.store.exists():
            self._drop()
        s = self.session
        return bool(s) and (bool(s.get('refresh_token')) or time.time() < s['expires_at'] - 30)

    def whoami(self):
        """The signed-in user as the server sees the token: {'id', 'email'}."""
        answer = self._get_json('/auth/v1/user')
        if not isinstance(answer, dict) or not answer.get('id'):
            raise VaultError('the vault\'s answer names no user')
        self.user_info = {'id': answer['id'], 'email': answer.get('email') or ''}
        return dict(self.user_info)

    def full_name(self):
        """The signed-in user's name in the platform's own profile, '' when it has none or cannot be read."""
        try:
            rows = self._get_json('/rest/v1/profiles?select=full_name&id=eq.%s'
                                  % urllib.parse.quote((self.user_info or self.whoami())['id']))
        except VaultError:
            return ''
        row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else {}
        return str(row.get('full_name') or '')

    def access(self):
        """The signed-in user's sparkCAD level, decided by the server (ADR-128): 'engineer' when the platform's own
        Engineer check (is_app_admin for spark_cad, the one the vault's calls make) says yes, 'readonly' with any
        other sparkCAD row, else 'none'."""
        uid = self.whoami()['id']
        if self._rpc('is_app_admin', {'uid': uid, 'app_key': APP_KEY}) is True:
            return 'engineer'
        rows = self._get_json('/rest/v1/app_memberships?select=role&app=eq.%s&user_id=eq.%s'
                              % (APP_KEY, urllib.parse.quote(uid)))
        return 'readonly' if isinstance(rows, list) and rows else 'none'

    def reserve(self, kind, count, user, files=()):
        """`count` new numbers of `kind`, taken by the signed-in engineer (the vault records who, not `user`). files: the Fusion
        file each one is for, None where the part has no file of its own yet; the vault then refuses it to any other file
        (ADR-325). A vault that cannot take them gives the numbers without."""
        _check_request(kind, count)
        out = []
        while len(out) < count:
            ask = {'p_kind': kind, 'p_count': min(RESERVE_MAX, count - len(out))}
            named = list(files or ())[len(out):len(out) + ask['p_count']]
            try:
                answer = self._rpc('scad_reserve_numbers', dict(ask, p_fusion_files=named) if any(named) else ask)
            except VaultUnavailable as e:
                if not any(named) or 'has no scad_reserve_numbers call' not in str(e):
                    raise
                files = ()
                continue
            if not isinstance(answer, list) or not answer:
                raise _odd_answer('no number list')
            for n in answer:
                if not isinstance(n, str) or not n.startswith(kind + '-'):
                    raise VaultError('asked the vault for %s numbers and it answered with %r' % (kind, n))
            out += answer
        return out

    def issued_numbers(self, numbers):
        """{number: True when this vault ever handed it out, also when it was never saved or is obsolete} for every number
        asked (IAP scad_addin_numbers, ADR-325). Raises when even one is not clearly answered: "never handed out" must not
        be a guess. Reads only."""
        numbers, out = list(dict.fromkeys(numbers)), {}
        for i in range(0, len(numbers), NUMBERS_MAX):
            answer = self._rpc('scad_addin_numbers', {'p_numbers': numbers[i:i + NUMBERS_MAX]})
            for row in answer if isinstance(answer, list) else []:
                if isinstance(row, dict) and isinstance(row.get('issued'), bool):
                    out[row.get('asked')] = row['issued']
        if any(n not in out for n in numbers):
            raise _odd_answer('no word on some part numbers')
        return {n: out[n] for n in numbers}

    def part_types(self):
        """sparkCAD's Part type list (Q6a; IAP scad_part_types): [{key, label, kinds, files, active}, ...]."""
        answer = self._rpc('scad_part_types', {})
        types = answer.get('types') if isinstance(answer, dict) else None
        if not isinstance(types, list):
            raise _odd_answer('no part type list')
        return types

    def engine_release(self):
        """The engine release tag the IAP server runs (IAP scad_engine_release(), ADR-115): 'vX.Y.Z', or None when
        the server names none or has no such call yet (HTTP 404 / PGRST202)."""
        try:
            answer = self._rpc('scad_engine_release', {})
        except VaultUnavailable as e:
            if 'has no scad_engine_release call' in str(e):
                return None
            raise
        except VaultRefused as e:
            if e.status == 404 or 'PGRST202' in (e.reason or ''):
                return None
            raise
        tag = answer.get('tag') if isinstance(answer, dict) else None
        return tag if isinstance(tag, str) and tag else None

    def company_logo(self):
        """The Spark logo for the title block as SVG text (IAP scad_company_logo(), ADR-204), or None when the server has
        no such call yet or none set."""
        try:
            answer = self._rpc('scad_company_logo', {})
        except VaultError:
            return None         # the copy this PC has stays
        svg = answer.get('svg') if isinstance(answer, dict) else None
        return svg if isinstance(svg, str) and svg else None

    def note_old_number(self, number, old):
        """Tell sparkCAD that vault part `number` used to be called `old` (IAP scad_note_old_number, ADR-217), so a
        search for the old number finds it. True when noted. Never raises: a server without the call, a refusal or
        no answer only means the old number is not searchable yet."""
        try:
            self._rpc('scad_note_old_number', {'p_vault_id': number, 'p_number': old})
        except VaultError:
            return False
        return True

    def open_item(self, part_number):
        """Open from vault (ADR-112, IAP scad_addin_open): the working files and the newest hand-over record of an item
        that is checked out to the signed-in engineer. It never checks out by itself (ADR-202)."""
        number = (part_number or '').strip().upper()
        return _open_answer(self._rpc('scad_addin_open', {'p_part_number': number}), number)

    def view_item(self, part_number, which=''):
        """Open from vault for an item that is not checked out to the engineer (ADR-303, IAP scad_addin_view): open_item's
        answer for one version of it, plus {'which', 'rev', 'heldBy', 'changeOpen'}. which: 'released', 'working' (what was
        saved in the open change), or '' = the released rev when there is one. None from a sparkCAD without the call.
        Reads only: nothing is checked out."""
        number = (part_number or '').strip().upper()
        try:
            answer = self._rpc('scad_addin_view', {'p_part_number': number, 'p_which': which or None})
        except VaultUnavailable as e:
            if 'has no scad_addin_view call' not in str(e):
                raise
            return None
        return _open_answer(answer, number)

    def _item(self, part_number):
        """One item from the sparkCAD page's own list (IAP scad_bundles), or None. Checks nothing out."""
        number = (part_number or '').strip().upper()
        answer = self._rpc('scad_bundles', {'p_query': number})
        if not isinstance(answer, list):
            raise _odd_answer('no item list')
        return next((i for i in answer if (i.get('vault_id') or '').upper() == number), None)

    def checkout_state(self, part_number):
        """Who may change this item now (ADR-202): {'known', 'rev', 'released', 'obsolete', 'change_open', 'mine',
        'held_by', 'fusion_file'}. known: sparkCAD has the item. mine: a change is open and checked out to the signed-in
        engineer. held_by: the other person who has it checked out, else ''. fusion_file: the Fusion file its last save
        came from, '' when not known. Reads only."""
        try:
            answer = self._rpc('scad_checkout_state', {'p_part_number': (part_number or '').strip().upper()})
            if not isinstance(answer, dict) or 'mine' not in answer:
                raise _odd_answer('no check-out state')
            return answer
        except VaultUnavailable as e:
            if 'has no scad_checkout_state call' not in str(e):
                raise
        item = self._item(part_number)          # a sparkCAD from before that call
        change = bool((item or {}).get('working'))
        mine = change and bool((item or {}).get('checked_out_by_me'))
        return {'known': item is not None, 'rev': (item or {}).get('rev') or '', 'released': bool((item or {}).get('released')),
                'obsolete': bool((item or {}).get('obsolete')), 'change_open': change, 'mine': mine,
                'held_by': '' if mine else (item or {}).get('checked_out_by_name') or '', 'fusion_file': ''}

    def cards(self, numbers):
        """sparkCAD's own rows for these part numbers, for the strip in Fusion (ADR-215): {number: row}; a number sparkCAD
        does not have is left out. One number is looked up by itself; several come from one read of the whole list, never
        one call each. Reads only: nothing is checked out."""
        wanted = {(n or '').strip().upper() for n in numbers if n}
        if not wanted:
            return {}
        answer = self._rpc('scad_bundles', {'p_query': next(iter(wanted)) if len(wanted) == 1 else ''})
        if not isinstance(answer, list):
            raise _odd_answer('no item list')
        return {i['vault_id'].upper(): i for i in answer if (i.get('vault_id') or '').upper() in wanted}

    def start_change(self, item_id, comment=STRIP_COMMENT):
        """Start a change on a released item and check it out to the signed-in engineer, as the Start change button on
        sparkCAD's page does (IAP scad_start_change). sparkCAD refuses an obsolete item, one with a change already open,
        one never released, and anyone who is not a sparkCAD Engineer; its words are raised as they are (ADR-220)."""
        self._rpc('scad_start_change', {'p_item': item_id, 'p_comment': comment})

    def check_out(self, item_id):
        """Check out an item whose change is open (IAP scad_checkout). sparkCAD refuses when no change is open, someone
        else has it, or its files wait for approval (ADR-220)."""
        self._rpc('scad_checkout', {'p_item': item_id})

    def find_step(self, part_number):
        """sparkCAD's newest model of this item: {'path', 'sha256'}, or None. Checks nothing out."""
        item = self._item(part_number) or {}
        for version in (item.get('working'), item.get('released')):
            for f in (version or {}).get('files') or []:
                if (f.get('file_name') or '').lower() == '%s.step' % part_number.lower() and f.get('stored'):
                    return {'path': f['path'], 'sha256': f.get('sha256')}
        return None

    def released_model(self, part_number):
        """The model of the rev sparkCAD last released for this item: {'rev', 'path', 'sha256'}, or None when nothing is
        released, its STEP is not kept, or a later letter was rolled back (the next letter is used then, whatever the
        model; IAP 0229). Checks nothing out."""
        from sheet2d.revs import base_letter, letter_to_index
        item = self._item(part_number) or {}
        try:
            now = letter_to_index(base_letter(str(item.get('rev') or '')))
            if any(letter_to_index(base_letter(str(r['rev']))) > now for r in item.get('revisions') or [] if r.get('rev')):
                return None
        except ValueError:
            return None
        for f in (item.get('released') or {}).get('files') or []:
            if (f.get('file_name') or '').lower() == '%s.step' % part_number.lower() and f.get('stored'):
                return {'rev': str(item.get('rev') or ''), 'path': f['path'], 'sha256': f.get('sha256')}
        return None

    def released_drawing(self, part_number):
        """The editable drawing of the rev sparkCAD released last: {'path', 'sha256'}, or None. Checks nothing out."""
        found = _editable((self._item(part_number) or {}).get('released'))
        return {'path': found[0]['path'], 'sha256': found[0]['sha256']} if found else None

    def next_rev(self, record):
        """Which rev a save with this hand-over record is (ADR-318, IAP scad_addin_next_rev): sparkCAD compares it with the
        rev it released last and answers {'status', 'releasedRev', 'nextLetter', 'nextDecimal', 'needsLetter',
        'drawingLetter', 'changes', 'why', ...}. None from a sparkCAD that does not say so yet. Reads only."""
        try:
            answer = self._rpc('scad_addin_next_rev', {'p_record': record})
        except VaultUnavailable as e:
            if 'has no scad_addin_next_rev call' not in str(e):
                raise
            return None
        except VaultRefused as e:
            if e.status == 404 or 'PGRST202' in (e.reason or ''):
                return None
            raise
        if not isinstance(answer, dict) or 'drawingLetter' not in answer:
            raise _odd_answer('no next rev')
        return answer

    def same_model(self, record):
        """The item that has this very model already (ADR-342): {'part_number', 'description', 'rev', 'state': released, saved or obsolete, 'held_by'}, or
        None. record: the hand-over record a save would send, with 'shape_sha256'. None from a sparkCAD that does not compare yet. Reads only."""
        try:
            answer = self._rpc('scad_same_model', {'p_record': record})
        except VaultUnavailable as e:
            if 'has no scad_same_model call' not in str(e):
                raise
            return None
        except VaultRefused as e:
            if e.status == 404 or 'PGRST202' in (e.reason or ''):
                return None
            raise
        return answer if isinstance(answer, dict) and answer.get('part_number') else None

    def items(self):
        """The items Open from vault can pick from (ADR-185): [{'number', 'description', 'rev', 'drawing', 'mine', 'held_by',
        'both'}], by number. Items with an editable drawing or a model; obsolete ones are left out. drawing: it has an editable
        drawing. held_by as in find_drawing. both: it has a released rev and work saved after it, so someone who only looks
        can choose (ADR-303). Reads only: nothing is checked out."""
        answer = self._rpc('scad_bundles', {'p_query': ''})
        if not isinstance(answer, list):
            raise _odd_answer('no item list')
        out = []
        for item in answer:
            files = [f for v in (item.get('working'), item.get('released')) for f in (v or {}).get('files') or []]
            drawing = any(_editable(v) for v in (item.get('working'), item.get('released')))
            model = any((f.get('file_name') or '').lower().endswith(('.step', '.stp')) for f in files)
            if not item.get('vault_id') or item.get('obsolete') or not (drawing or model):
                continue
            out.append({'number': item['vault_id'], 'rev': item.get('rev') or '', 'drawing': drawing,
                        'description': item.get('description') or '',
                        'mine': bool(item.get('checked_out_by_me')),
                        'both': _editable(item.get('released')) != [] and _editable(item.get('working')) != [],
                        'held_by': '' if item.get('checked_out_by_me') else item.get('checked_out_by_name') or ''})
        return sorted(out, key=lambda i: i['number'])

    def card_edits(self):
        """{part number: {'description', 'material'}}: only what was changed on sparkCAD's Data Card after the item's last
        save from Fusion (ADR-260). None from a sparkCAD that does not say so yet. Reads only."""
        try:
            answer = self._rpc('scad_card_edits', {})
        except VaultUnavailable as e:
            if 'has no scad_card_edits call' not in str(e):
                raise
            return None
        except VaultRefused as e:
            if e.status == 404 or 'PGRST202' in (e.reason or ''):
                return None
            raise
        if not isinstance(answer, list):
            raise _odd_answer('no list of card changes')
        return {i['vault_id']: {k: i[k] for k in ('description', 'material') if (i.get(k) or '').strip()}
                for i in answer if isinstance(i, dict) and i.get('vault_id')}

    def can_edit_descriptions(self):
        """True when this sparkCAD has the Data Card's editable Description (IAP 0274). Asked once per sign-in with a
        call that names no item, so nothing can change: an older server answers that it has no such call."""
        if getattr(self, '_edits_descriptions', None) is None:
            try:
                self._rpc('scad_set_description', {'p_item_id': '00000000-0000-0000-0000-000000000000', 'p_description': ''})
                self._edits_descriptions = True
            except VaultUnavailable as e:
                if 'has no scad_set_description call' not in str(e):
                    raise
                self._edits_descriptions = False
            except VaultRefused as e:
                self._edits_descriptions = not (e.status == 404 or 'PGRST202' in (e.reason or ''))
        return self._edits_descriptions

    def descriptions(self):
        """{part number: description} of every item, as sparkCAD's data cards have them (ADR-216). Reads only."""
        answer = self._rpc('scad_bundles', {'p_query': ''})
        if not isinstance(answer, list):
            raise _odd_answer('no item list')
        return {i['vault_id']: i.get('description') or '' for i in answer if isinstance(i, dict) and i.get('vault_id')}

    def materials(self):
        """{part number: material} of the items whose material was changed on sparkCAD's Data Card after the last save
        from Fusion (ADR-224, IAP 0278). {} from a sparkCAD that keeps no material. Reads only."""
        try:
            answer = self._rpc('scad_materials', {})
        except VaultUnavailable as e:
            if 'has no scad_materials call' not in str(e):
                raise
            return {}
        except VaultRefused as e:
            if e.status == 404 or 'PGRST202' in (e.reason or ''):
                return {}
            raise
        if not isinstance(answer, list):
            raise _odd_answer('no material list')
        return {i['vault_id']: i.get('material') or '' for i in answer
                if isinstance(i, dict) and i.get('vault_id') and i.get('edited')}

    def release_dates(self, part_number):
        """{rev: 'YYYY-MM-DD'}: each rev sparkCAD has released for this item and the day it was approved, in this
        PC's time (ADR-178). {} when sparkCAD does not have the item. Reads only: nothing is checked out."""
        out = {}
        for rev in (self._item(part_number) or {}).get('revisions') or []:
            try:
                at = datetime.datetime.fromisoformat(str(rev.get('released_at')).replace('Z', '+00:00'))
            except ValueError:
                continue
            if rev.get('rev'):
                out[str(rev['rev'])] = at.astimezone().date().isoformat()
        return out

    def find_drawing(self, part_number):
        """The newest editable drawing sparkCAD holds for a part number (its open change, else the released rev), without
        checking anything out (ADR-173, IAP scad_bundles): {'name', 'path', 'sha256', 'by', 'held_by'}. None when the
        vault has no such item or no editable drawing. held_by: who has it checked out, '' when free or yours."""
        item = self._item(part_number)
        for version in ((item or {}).get('working'), (item or {}).get('released')):
            for f in _editable(version)[:1]:
                who = f.get('added_by_name') or ''
                return {'name': f['file_name'], 'path': f['path'], 'sha256': f['sha256'],
                        'by': 'saved by %s' % who if who else '',
                        'held_by': '' if item.get('checked_out_by_me') else item.get('checked_out_by_name') or ''}
        return None

    def download(self, path, dest):
        """One vault file (a path open_item answered) to dest, through the file service. sparkCAD answers its own
        table path (`makers/...`); the file service reads it under the `cad/` prefix, as uploads write it."""
        rel = path if path.startswith(CAD_PREFIX + '/') else '%s/%s' % (CAD_PREFIX, path.lstrip('/'))
        url = '%s/download?%s' % (self._files(), urllib.parse.urlencode({'path': rel}))
        self._fresh()
        status, raw = self._fetch(url, dest, self.upload_timeout)
        if status == 401 and self.session and self.session.get('refresh_token'):
            self._renew()
            status, raw = self._fetch(url, dest, self.upload_timeout)
        if status == 401:
            raise VaultUnavailable('the vault wants you to log in first (HTTP 401)')
        if status // 100 != 2:
            reason = _reason(raw)
            raise VaultRefused('the vault did not send %s: %s' % (path.rsplit('/', 1)[-1], reason or 'HTTP %d' % status),
                               status, reason)
        return dest

    def _store(self, folder, entry):
        """Send one file the vault asked for, after checking its bytes still match the hand-over record."""
        path = os.path.join(folder, entry.get('name') or '')
        if not entry.get('name') or os.path.basename(entry['name']) != entry['name'] or not os.path.isfile(path):
            raise VaultError('the package has no file %r. Click Save to vault again' % entry.get('name'))
        if sha256_file(path) != entry.get('sha256'):
            raise VaultError('%s changed while it was being sent. Click Save to vault again' % entry['name'])
        size = os.path.getsize(path)
        query = urllib.parse.urlencode({'prefix': CAD_PREFIX, 'path': entry['path']})
        files = self._files()
        with open(path, 'rb') as f:
            self._send('%s/upload?%s' % (files, query), f, 'application/octet-stream',
                       timeout=self.upload_timeout, length=size)
        self._rpc('scad_file_stored', {'p_file': entry['file_id'], 'p_size': size, 'p_sha256': entry['sha256']})

    def item_url(self, number):
        """sparkCAD's page on this item, its Actions tab in front (ADR-170); '' without a number."""
        return '%s/spark_cad/?%s' % (self.base_url, urllib.parse.urlencode({'item': number})) if number else ''

    def upload(self, package_folder, handover):
        """Save one package to sparkCAD: a new item, or one that is checked out to the engineer (ADR-202); then each file
        it asks for is sent. The item stays checked out: the engineer checks it in in sparkCAD."""
        number = handover.get('part_number') or ''
        listed = [f.get('name') or '' for f in handover.get('files') or []]
        for name in listed:
            if not name or os.path.basename(name) != name or not os.path.isfile(os.path.join(package_folder, name)):
                raise VaultError('the package has no file %r. Click Save to vault again' % name)
        answer = self._rpc('scad_addin_save', {'p_handover': handover})
        if not isinstance(answer, dict) or answer.get('partNumber') != number:
            raise _odd_answer('%s is not named in it' % (number or 'a blank number'))
        for entry in answer.get('send') or []:
            self._store(package_folder, entry)
        if not answer.get('keepsCheckOut'):     # a sparkCAD from before ADR-202
            self._rpc('scad_checkin', {'p_item': answer.get('itemId'), 'p_comment': CHECKIN_COMMENT})

        unknown = [u.get('partNumber') for u in answer.get('unknownChildren') or [] if isinstance(u, dict)]
        return {'status': 'in work', 'part_number': number, 'created': bool(answer.get('created')),
                'item_id': answer.get('itemId'), 'change': answer.get('change'),
                'files': [e.get('name') for e in answer.get('send') or []],
                'unchanged': list(answer.get('unchanged') or []), 'kept': list(answer.get('kept') or []),
                'contains': [c.get('partNumber') for c in answer.get('contains') or [] if isinstance(c, dict)],
                'unknown_children': unknown, 'changed_parts': [p for p in answer.get('changedParts') or [] if isinstance(p, str)],
                'kept_out': bool(answer.get('keepsCheckOut')), 'part_type': _part_type_answer(answer.get('partType'))}


HANDOVER_SUFFIX = '.sparkcad.json'
PART_TYPES_CACHE = 'sparkcad-part-types.json'


def _part_type_answer(raw):
    """sparkCAD's answer about the item's part type: {key, label, status set|unchanged|refused, reason}, or {}."""
    if not isinstance(raw, dict):
        return {}
    return {k: raw.get(k) for k in ('key', 'label', 'status', 'reason') if raw.get(k) is not None}


def save_part_types_cache(folder, types, vault=''):
    """Keep sparkCAD's Part type list for offline use (ADR-109), with the vault address it came from. Never raises:
    a cache that cannot be written only means the seed list shows next time offline."""
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, PART_TYPES_CACHE)
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'saved': _now(), 'vault': vault, 'types': types}, f, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def load_part_types_cache(folder, vault=''):
    """The Part type list kept from this vault, or None. A list from another address (a test server, staging before
    production) is not this vault's list, so it is never shown (ADR-162)."""
    try:
        with open(os.path.join(folder, PART_TYPES_CACHE), encoding='utf-8') as f:
            kept = json.load(f)
        types = kept.get('types') if kept.get('vault') == vault else None
    except (OSError, ValueError, AttributeError):
        return None
    return types if isinstance(types, list) and types else None


def engine_check(client):
    """The engine version check (ADR-103, ADR-115) against the vault's server: {'action', 'message'}. A vault that
    cannot answer is a skip; Save to vault itself then says what is wrong."""
    import engine_version
    try:
        tag = client.engine_release() if client is not None and hasattr(client, 'engine_release') else None
    except VaultError:
        tag = None
    return engine_version.check(tag)


def keep_logo(client):
    """Right after a sign-in: this PC's copy of the Spark logo becomes the one sparkCAD serves (ADR-204)."""
    from sheet2d.formats import keep_spark_logo
    svg = client.company_logo() if client is not None and hasattr(client, 'company_logo') else None
    return bool(svg) and keep_spark_logo(svg)


def setup_problem(folder):
    """What is wrong with this PC's connection to sparkCAD, and what to do, in plain words; '' when vault.json is fine.
    `folder` is the SR Drawing settings folder."""
    path = os.path.join(folder, SETTINGS_NAME + '.json')
    fix = ('Ask the platform admin for the ready-made vault.json file, put it in this folder:\n%s\n'
           'and click SR Drawing in Fusion again.' % folder)
    if not os.path.isfile(path):
        if os.path.isfile(path + '.txt'):
            return ('This PC is not connected to sparkCAD yet: the file is named vault.json.txt. Rename it to vault.json '
                    'in this folder:\n%s\nand click SR Drawing in Fusion again. (In File Explorer, View > Show > File '
                    'name extensions shows the full name.)' % folder)
        return 'This PC is not connected to sparkCAD yet: the file vault.json is missing. ' + fix
    try:
        with open(path, encoding='utf-8-sig') as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return 'The file vault.json on this PC cannot be read, so SR Drawing cannot reach sparkCAD. ' + fix
    if not isinstance(cfg, dict) or from_settings(cfg) is None:
        return 'The file vault.json on this PC does not hold the sparkCAD connection. ' + fix
    return ''


def from_settings(cfg, settings_folder=None):
    """The client the settings ask for, or None when no vault is set up (then drawings stay DRAFT)."""
    cfg = dict(DEFAULTS, **(cfg or {}))
    mode = cfg.get('mode')
    if mode == 'http' and (cfg.get('url') or '').strip():
        from srdp_lifecycle import kept_sign_in
        url = cfg['url'].strip()
        store = kept_sign_in.Store(settings_folder, url) if settings_folder else None
        return HttpVault(url, cfg.get('api_key') or '', cfg['timeout_s'], cfg['files_path'], cfg['upload_timeout_s'],
                         store=store)
    return None
