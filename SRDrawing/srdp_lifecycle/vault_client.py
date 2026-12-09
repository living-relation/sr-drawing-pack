"""The only way the add-in talks to the vault: the sparkCAD vault in the Spark Robotic Internal Apps Platform (IAP).

Interface, duck-typed:
    reserve(kind, count, user) -> list of `count` new numbers of that kind, recorded as taken by the signed-in user
    upload(package_folder, handover) -> what the vault did with one Save to vault package

FakeVault keeps a counter and the uploads in a local folder (tests, and trying the buttons on scratch designs).
HttpVault talks to sparkCAD (S6a: the IAP sparkCAD vault is the only vault; ADR-102, ADR-107). It signs in with the
engineer's own platform login and uses the calls the sparkCAD page uses, plus the one call made for the add-in:
    sign in          POST <url>/auth/v1/token?grant_type=password          (the platform's login)
    numbers          POST <url>/rest/v1/rpc/scad_reserve_numbers
    Save to vault    POST <url>/rest/v1/rpc/scad_addin_save                (takes the hand-over record as is)
                     POST <url>/spark_pdm_files/upload?prefix=cad&path=..  (each file it asks for, as the page does)
                     POST <url>/rest/v1/rpc/scad_file_stored, then scad_checkin
The vault's address and the platform's public API key come from the add-in's settings file (vault.json in the add-in
settings folder), never from the repo. The session lives only in the HttpVault object and nothing is stored. Errors
are raised, never turned into made-up numbers.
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
    'mode': 'off',                      # off | fake | http
    'url': '',                          # platform address, for example https://iap.example
    'api_key': '',                      # the platform's public (anon) API key, as its web pages carry it
    'fake_folder': '',                  # FakeVault folder (mode fake); blank = <settings folder>/fake-vault
    'files_path': '/spark_pdm_files',   # the platform's file service
    'timeout_s': 10,
    'upload_timeout_s': 300,            # a package carries STEP, PDF and DXF files
}
RESERVE_MAX = 50                        # scad_reserve_numbers takes 1 to 50 at a time
CHECKIN_COMMENT = 'Saved from SR Drawing'


class VaultError(Exception):
    """The vault said no, or its answer cannot be used."""


class VaultUnavailable(VaultError):
    """No answer from the vault (not set up, not reachable, not signed in, or the call does not exist yet)."""


class VaultRefused(VaultError):
    """The vault answered and said no; `status` is its HTTP code, `reason` its own words."""

    def __init__(self, message, status, reason=''):
        VaultError.__init__(self, message)
        self.status = status
        self.reason = reason


def _now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def _check_request(kind, count):
    if kind not in KINDS:
        raise VaultError('unknown kind %r (vault kinds: %s)' % (kind, ', '.join(KINDS)))
    if not isinstance(count, int) or count < 1:
        raise VaultError('count must be 1 or more')


class FakeVault(object):
    """A vault stand-in in one folder: state.json (counters, issued numbers) and uploads/."""

    def __init__(self, folder):
        self.folder = folder
        self.calls = []

    def _state_path(self):
        return os.path.join(self.folder, 'state.json')

    def _load(self):
        try:
            with open(self._state_path(), encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return {'counters': {}, 'issued': {}, 'uploads': []}

    def _save(self, state):
        os.makedirs(self.folder, exist_ok=True)
        tmp = self._state_path() + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=1)
        os.replace(tmp, self._state_path())

    def reserve(self, kind, count, user):
        _check_request(kind, count)
        self.calls.append({'kind': kind, 'count': count, 'user': user})
        state = self._load()
        start = int(state['counters'].get(kind, 0))
        numbers = ['%s-%04d' % (kind, start + i + 1) for i in range(count)]
        state['counters'][kind] = start + count
        for n in numbers:
            state['issued'][n] = {'kind': kind, 'by': user, 'at': _now()}
        self._save(state)
        return numbers

    def issued(self):
        return dict(self._load()['issued'])

    def part_types(self):
        """The fake vault's Part type list: the seed copy of sparkCAD's first list."""
        from .package import SEED_PART_TYPES
        return [dict(t) for t in SEED_PART_TYPES]

    def upload(self, package_folder, handover):
        number = handover.get('part_number') or ''
        state = self._load()
        if number not in state['issued']:
            raise VaultError('%s was not issued by this vault' % (number or 'a blank number'))
        unknown = [c['part_number'] for c in handover.get('children') or []
                   if c.get('source') == 'made' and c.get('part_number') not in state['issued']]
        n = sum(1 for u in state['uploads'] if u['part_number'] == number) + 1
        stored = os.path.join(self.folder, 'uploads', number, 'v%d' % n)
        shutil.copytree(package_folder, stored)
        state['uploads'].append({'part_number': number, 'version': n, 'at': _now(),
                                 'step_sha256': handover.get('step_sha256')})
        state.setdefault('checked_out', {}).pop(number, None)      # Save to vault checks the item in
        self._save(state)
        out = {'status': 'in work', 'part_number': number, 'version': n, 'stored': stored,
               'unknown_children': unknown}
        if handover.get('part_type'):
            out['part_type'] = {'key': handover['part_type'], 'status': 'set'}
        return out


    def open_item(self, part_number):
        """Open from vault (ADR-112): the newest package of `part_number`, checked out here; answers like the
        platform's scad_addin_open (partNumber, change, files with their paths in this folder, handover)."""
        number = (part_number or '').strip().upper()
        state = self._load()
        ups = [u for u in state['uploads'] if u['part_number'] == number]
        if not ups:
            raise VaultRefused('%s is not in the vault' % (number or 'a blank number'), 404)
        rel = 'uploads/%s/v%d' % (number, ups[-1]['version'])
        with open(os.path.join(self.folder, rel, number + HANDOVER_SUFFIX), encoding='utf-8') as f:
            handover = json.load(f)
        files = [{'file_name': e['name'], 'role': e['role'], 'sha256': e['sha256'], 'path': rel + '/' + e['name'],
                  'stored': True} for e in handover.get('files') or []]
        held = state.setdefault('checked_out', {})
        change = 'already yours' if number in held else 'checked out'
        held[number] = _now()
        self._save(state)
        return {'partNumber': number, 'itemId': number, 'change': change, 'files': files, 'handover': handover}

    def download(self, path, dest):
        """Copy one stored file (a path open_item answered) to dest."""
        src = os.path.normpath(os.path.join(self.folder, path))
        if not src.startswith(os.path.normpath(self.folder) + os.sep) or not os.path.isfile(src):
            raise VaultRefused('the vault has no file %s' % path, 404)
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        shutil.copyfile(src, dest)
        return dest


def _open_answer(answer, number):
    """Check scad_addin_open's answer: it names the item, lists files and carries the hand-over record."""
    if not isinstance(answer, dict) or (answer.get('partNumber') or '').upper() != number:
        raise VaultError('vault answer for %s does not name it' % number)
    if not isinstance(answer.get('files'), list) or not isinstance(answer.get('handover'), dict):
        raise VaultError('vault answer for %s has no file list or no hand-over record' % number)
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


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


class HttpVault(object):
    """The sparkCAD vault over HTTP. Sign in once with login(); the session is kept (and renewed) for later calls."""

    def __init__(self, base_url, api_key='', timeout=DEFAULTS['timeout_s'], files_path=DEFAULTS['files_path'],
                 upload_timeout=DEFAULTS['upload_timeout_s']):
        self.base_url = (base_url or '').rstrip('/')
        self.api_key = (api_key or '').strip()
        self.files_path = '/' + (files_path or DEFAULTS['files_path']).strip('/')
        self.timeout = timeout
        self.upload_timeout = upload_timeout
        self.session = None                 # {'access_token', 'refresh_token', 'expires_at'}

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
            raise VaultUnavailable('vault not reachable at %s (%s)' % (self.base_url, getattr(e, 'reason', e)))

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
            raise VaultUnavailable('vault not reachable at %s (%s)' % (self.base_url, getattr(e, 'reason', e)))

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
        if status in (400, 401, 403, 422):
            raise VaultRefused('the vault did not accept that email or password', status, _reason(raw))
        if status // 100 != 2:
            raise VaultRefused('the vault\'s login refused (HTTP %d): %s' % (status, _reason(raw)), status, _reason(raw))
        try:
            answer = json.loads(raw.decode('utf-8'))
            self.session = {'access_token': answer['access_token'], 'refresh_token': answer.get('refresh_token') or '',
                            'expires_at': time.time() + float(answer.get('expires_in') or 3600)}
        except (ValueError, KeyError, TypeError):
            raise VaultError('the vault\'s login answer has no session')
        return answer

    def _fresh(self):
        """Renew the session a minute before it runs out (the platform's sessions last an hour)."""
        s = self.session
        if s and s.get('refresh_token') and time.time() > s['expires_at'] - 60:
            self._token('refresh_token', {'refresh_token': s['refresh_token']})

    def _send(self, path, data, content_type, timeout=None, length=None):
        """POST with the session; one renewal and retry when the vault says the session ran out. `data` is bytes, or
        an open file sent as it is read (then `length` is its size)."""
        extra = {'Content-Type': content_type}
        if length is not None:
            extra['Content-Length'] = str(length)
        self._fresh()
        status, raw = self._open(path, data, self._headers(extra), timeout)
        if status == 401 and self.session and self.session.get('refresh_token'):
            self._token('refresh_token', {'refresh_token': self.session['refresh_token']})
            if hasattr(data, 'seek'):
                data.seek(0)
            status, raw = self._open(path, data, self._headers(extra), timeout)
        if status == 401:
            raise VaultUnavailable('the vault wants you to log in first (HTTP 401)')
        if status // 100 != 2:
            reason = _reason(raw)
            if status == 404 and '/rpc/' in path:
                raise VaultUnavailable('the vault at %s has no %s call yet (it needs sparkCAD migration 0211 or '
                                       'later): %s' % (self.base_url, path.rsplit('/', 1)[-1], reason))
            raise VaultRefused('the vault refused: %s' % (reason or 'HTTP %d' % status), status, reason)
        return raw

    def _rpc(self, name, args):
        raw = self._send('/rest/v1/rpc/' + name, json.dumps(args).encode('utf-8'), 'application/json')
        try:
            return json.loads(raw.decode('utf-8') or 'null')
        except ValueError:
            raise VaultError('vault answer of %s is not JSON' % name)

    # ---- the interface ----
    def login(self, user, password):
        """Sign in with the engineer's own platform login (email and password); the session lives only here."""
        return self._token('password', {'email': (user or '').strip(), 'password': password or ''})

    def reserve(self, kind, count, user):
        """`count` new numbers of `kind`, taken by the signed-in engineer (the vault records who, not `user`)."""
        _check_request(kind, count)
        out = []
        while len(out) < count:
            answer = self._rpc('scad_reserve_numbers', {'p_kind': kind, 'p_count': min(RESERVE_MAX, count - len(out))})
            if not isinstance(answer, list) or not answer:
                raise VaultError('vault answer has no number list')
            for n in answer:
                if not isinstance(n, str) or not n.startswith(kind + '-'):
                    raise VaultError('asked the vault for %s numbers and it answered with %r' % (kind, n))
            out += answer
        return out

    def part_types(self):
        """sparkCAD's Part type list (Q6a; IAP scad_part_types): [{key, label, kinds, files, active}, ...]."""
        answer = self._rpc('scad_part_types', {})
        types = answer.get('types') if isinstance(answer, dict) else None
        if not isinstance(types, list):
            raise VaultError('vault answer has no part type list')
        return types

    def open_item(self, part_number):
        """Open from vault (ADR-112, IAP scad_addin_open): the item is checked out to the signed-in engineer (a new
        change on a released item); the answer lists the working files and the newest hand-over record."""
        number = (part_number or '').strip().upper()
        return _open_answer(self._rpc('scad_addin_open', {'p_part_number': number}), number)

    def download(self, path, dest):
        """One vault file (a path open_item answered) to dest, through the file service. sparkCAD answers its own
        table path (`makers/...`); the file service reads it under the `cad/` prefix, as uploads write it."""
        rel = path if path.startswith(CAD_PREFIX + '/') else '%s/%s' % (CAD_PREFIX, path.lstrip('/'))
        url = '%s/download?%s' % (self.files_path, urllib.parse.urlencode({'path': rel}))
        self._fresh()
        status, raw = self._fetch(url, dest, self.upload_timeout)
        if status == 401 and self.session and self.session.get('refresh_token'):
            self._token('refresh_token', {'refresh_token': self.session['refresh_token']})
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
            raise VaultError('the package folder has no file %r; build the package again' % entry.get('name'))
        if sha256_file(path) != entry.get('sha256'):
            raise VaultError('%s changed after the package was built; save to the vault again' % entry['name'])
        size = os.path.getsize(path)
        query = urllib.parse.urlencode({'prefix': CAD_PREFIX, 'path': entry['path']})
        with open(path, 'rb') as f:
            self._send('%s/upload?%s' % (self.files_path, query), f, 'application/octet-stream',
                       timeout=self.upload_timeout, length=size)
        self._rpc('scad_file_stored', {'p_file': entry['file_id'], 'p_size': size, 'p_sha256': entry['sha256']})

    def upload(self, package_folder, handover, _seen=None):
        """Save one package to sparkCAD: the vault checks the hand-over record and opens the item (new item, a new
        change, or a check-out), then each file it asks for is sent and the item is checked in. Then each made child
        the vault has no item for, whose package folder sits beside this one, is saved the same way; a child that
        fails is named in the answer, the parent stays saved."""
        seen = _seen if _seen is not None else set()
        number = handover.get('part_number') or ''
        seen.add(number)
        listed = [f.get('name') or '' for f in handover.get('files') or []]
        for name in listed:
            if not name or os.path.basename(name) != name or not os.path.isfile(os.path.join(package_folder, name)):
                raise VaultError('the package folder has no file %r; build the package again' % name)
        answer = self._rpc('scad_addin_save', {'p_handover': handover})
        if not isinstance(answer, dict) or answer.get('partNumber') != number:
            raise VaultError('vault answer for the package of %s does not name it' % (number or 'a blank number'))
        for entry in answer.get('send') or []:
            self._store(package_folder, entry)
        self._rpc('scad_checkin', {'p_item': answer.get('itemId'), 'p_comment': CHECKIN_COMMENT})

        unknown = [u.get('partNumber') for u in answer.get('unknownChildren') or [] if isinstance(u, dict)]
        children_uploaded, children_failed = [], []
        for child in list(unknown):
            if child in seen:
                continue
            sibling = os.path.join(os.path.dirname(os.path.abspath(package_folder)), child)
            record_path = os.path.join(sibling, child + HANDOVER_SUFFIX)
            if not os.path.isfile(record_path):
                continue
            with open(record_path, encoding='utf-8') as f:
                child_record = json.load(f)
            try:
                done = self.upload(sibling, child_record, seen)
            except VaultError as e:
                children_failed.append('%s (%s)' % (child, e))
                continue
            unknown.remove(child)
            children_uploaded += [child] + done.get('children_uploaded', [])
            children_failed += done.get('children_failed', [])
        return {'status': 'in work', 'part_number': number, 'created': bool(answer.get('created')),
                'item_id': answer.get('itemId'), 'change': answer.get('change'),
                'files': [e.get('name') for e in answer.get('send') or []],
                'unchanged': list(answer.get('unchanged') or []), 'kept': list(answer.get('kept') or []),
                'contains': [c.get('partNumber') for c in answer.get('contains') or [] if isinstance(c, dict)]
                + [c for c in children_uploaded if c in _made_children(handover)],
                'unknown_children': unknown, 'children_uploaded': children_uploaded,
                'children_failed': children_failed, 'part_type': _part_type_answer(answer.get('partType'))}


HANDOVER_SUFFIX = '.sparkcad.json'
PART_TYPES_CACHE = 'sparkcad-part-types.json'


def _part_type_answer(raw):
    """sparkCAD's answer about the item's part type: {key, label, status set|unchanged|refused, reason}, or {}."""
    if not isinstance(raw, dict):
        return {}
    return {k: raw.get(k) for k in ('key', 'label', 'status', 'reason') if raw.get(k) is not None}


def save_part_types_cache(folder, types):
    """Keep sparkCAD's Part type list for offline use (ADR-109). Never raises: a cache that cannot be written
    only means the seed list shows next time offline."""
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, PART_TYPES_CACHE)
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'saved': _now(), 'types': types}, f, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def load_part_types_cache(folder):
    """The Part type list kept at the last sign-in, or None."""
    try:
        with open(os.path.join(folder, PART_TYPES_CACHE), encoding='utf-8') as f:
            types = json.load(f).get('types')
    except (OSError, ValueError, AttributeError):
        return None
    return types if isinstance(types, list) and types else None


def _made_children(handover):
    """Vault numbers of the made children of a hand-over record, once each, in order."""
    out = []
    for c in handover.get('children') or []:
        n = c.get('part_number') or ''
        if c.get('source') == 'made' and n and n not in out:
            out.append(n)
    return out


def from_settings(cfg, settings_folder=None):
    """The client the settings ask for, or None when no vault is set up (then drawings stay DRAFT)."""
    cfg = dict(DEFAULTS, **(cfg or {}))
    mode = cfg.get('mode')
    if mode == 'fake':
        folder = cfg.get('fake_folder') or os.path.join(settings_folder or '.', 'fake-vault')
        return FakeVault(folder)
    if mode == 'http' and (cfg.get('url') or '').strip():
        return HttpVault(cfg['url'].strip(), cfg.get('api_key') or '', cfg['timeout_s'], cfg['files_path'],
                         cfg['upload_timeout_s'])
    return None
