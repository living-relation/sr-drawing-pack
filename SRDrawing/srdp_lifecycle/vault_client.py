"""The only way the add-in talks to the vault (EasyPDM fork, milestones V1 numbers and V2 upload).

Interface, duck-typed:
    reserve(kind, count, user) -> list of `count` new numbers of that kind, recorded as taken by `user`
    part_number_info(number) -> who reserved a number and when (the vault's own fields), or None if the vault
                                never issued it

FakeVault keeps a counter and the uploads in a local folder (tests, and trying the buttons on scratch designs).
HttpVault talks to the real vault: the EasyPDM fork's V1 routes (its TECHNICAL.md "sparkCAD part numbers (V1)").
The vault's address and paths come from the add-in's settings file (vault.json in the add-in settings folder),
never from the repo. Logins use the vault's own sign-in; the session lives only in the HttpVault object and
nothing is stored. Errors are raised, never turned into made-up numbers.
"""
import datetime
import http.cookiejar
import json
import os
import shutil
import urllib.error
import urllib.parse
import urllib.request
import uuid

KINDS = ('PRT', 'SUB', 'ASY', 'CBL', 'WIR')
SETTINGS_NAME = 'vault'
DEFAULTS = {
    'mode': 'off',                      # off | fake | http
    'url': '',                          # vault address, for example http://vault.local:5000
    'fake_folder': '',                  # FakeVault folder (mode fake); blank = <settings folder>/fake-vault
    'login_path': '/api/auth/login',
    'reserve_path': '/api/part-numbers/reserve',
    'lookup_path': '/api/part-numbers/',
    'packages_path': '/api/packages',
    'timeout_s': 10,
    'upload_timeout_s': 300,            # a package carries STEP, GLB and DXF files
}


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

    def part_number_info(self, number):
        row = self._load()['issued'].get(number)
        if row is None:
            return None
        return {'partNumber': number, 'kind': row['kind'], 'number': int(number.rsplit('-', 1)[-1]),
                'reservedById': None, 'reservedByName': row['by'], 'reservedAt': row['at'],
                'usedAt': None, 'itemId': None}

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
        self._save(state)
        return {'status': 'in work', 'part_number': number, 'version': n, 'stored': stored,
                'unknown_children': unknown}


def _reason(raw):
    """The vault's own words from an error answer: a JSON string (Results.BadRequest("...")) or plain text."""
    text = (raw or b'').decode('utf-8', 'replace').strip()
    try:
        value = json.loads(text)
    except ValueError:
        return text
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(value.get('detail') or value.get('title') or value.get('error') or text)
    return text


class HttpVault(object):
    """The real vault over HTTP (EasyPDM fork V1). Sign in once with login(); the session is kept for later calls."""

    def __init__(self, base_url, reserve_path=DEFAULTS['reserve_path'], login_path=DEFAULTS['login_path'],
                 timeout=DEFAULTS['timeout_s'], lookup_path=DEFAULTS['lookup_path'],
                 packages_path=DEFAULTS['packages_path'], upload_timeout=DEFAULTS['upload_timeout_s']):
        self.base_url = (base_url or '').rstrip('/')
        self.reserve_path = reserve_path
        self.login_path = login_path
        self.lookup_path = lookup_path
        self.packages_path = packages_path
        self.timeout = timeout
        self.upload_timeout = upload_timeout
        self.cookies = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))

    def _call(self, method, path, body=None, missing_ok=False, form=None, timeout=None):
        """(status, parsed JSON answer) for a 2xx answer, or (404, None) when missing_ok. Anything else is raised.
        `form` is (bytes, content type) for a multipart body, sent instead of the JSON `body`."""
        headers = {'Accept': 'application/json'}
        data = None
        if form is not None:
            data, headers['Content-Type'] = form
        elif body is not None:
            data = json.dumps(body).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=timeout or self.timeout) as resp:
                status, raw = resp.status, resp.read()
        except urllib.error.HTTPError as e:
            reason = _reason(e.read())
            if e.code == 404 and missing_ok:
                return 404, None
            if e.code == 404:
                raise VaultUnavailable('the vault at %s has no %s call (is it the sparkCAD vault, V1 or later?)'
                                       % (self.base_url, path))
            if e.code in (401, 403):
                raise VaultUnavailable('the vault wants you to log in first (HTTP %d)' % e.code)
            if e.code == 409:
                raise VaultRefused('the vault has not enough numbers left: %s' % (reason or 'HTTP 409'), 409, reason)
            if e.code == 429:
                raise VaultRefused('too many failed logins; try again in a few minutes (%s)' % reason, 429, reason)
            raise VaultRefused('the vault refused (HTTP %d on %s): %s' % (e.code, path, reason or 'no reason given'),
                               e.code, reason)
        except (urllib.error.URLError, OSError) as e:
            raise VaultUnavailable('vault not reachable at %s (%s)' % (self.base_url, getattr(e, 'reason', e)))
        try:
            return status, json.loads(raw.decode('utf-8') or 'null')
        except ValueError:
            raise VaultError('vault answer on %s is not JSON' % path)

    def login(self, user, password):
        """Sign in with the vault's own login; the session lives only in this object."""
        try:
            _status, answer = self._call('POST', self.login_path, {'username': user, 'password': password})
        except VaultRefused as e:
            if e.status == 400:
                raise VaultRefused('the vault did not accept that user name or password', 400, e.reason)
            raise
        return answer

    def reserve(self, kind, count, user):
        """`count` new numbers of `kind`, taken by the logged-in vault user (the vault records who, not `user`)."""
        _check_request(kind, count)
        _status, answer = self._call('POST', self.reserve_path, {'kind': kind, 'count': count})
        numbers = answer.get('partNumbers') if isinstance(answer, dict) else None
        if not isinstance(numbers, list):
            raise VaultError('vault answer has no number list')
        if answer.get('kind') != kind:
            raise VaultError('asked the vault for %s numbers and it answered with %s' % (kind, answer.get('kind')))
        return [str(n) for n in numbers]

    def part_number_info(self, number):
        status, answer = self._call('GET', self.lookup_path + urllib.parse.quote(str(number), safe=''),
                                    missing_ok=True)
        if status == 404:
            return None
        if not isinstance(answer, dict) or answer.get('partNumber') != number:
            raise VaultError('vault answer for %s does not name it' % number)
        return answer

    def upload(self, package_folder, handover, _seen=None):
        """Send one package (EasyPDM V2, POST /api/packages): the hand-over JSON as field `handover` and every file
        it lists as field `files`, named exactly as listed. Made children come first: a child of this item that the
        vault has no item for yet, and whose package folder sits beside this one, is uploaded before it, so the
        vault can link it. A made child with no package folder is left to the vault, which lists it back."""
        seen = _seen if _seen is not None else set()
        number = handover.get('part_number') or ''
        seen.add(number)
        children_uploaded = []
        for child in _made_children(handover):
            if child in seen:
                continue
            sibling = os.path.join(os.path.dirname(os.path.abspath(package_folder)), child)
            record_path = os.path.join(sibling, child + HANDOVER_SUFFIX)
            if not os.path.isfile(record_path):
                continue
            info = self.part_number_info(child)
            if info is None or info.get('itemId'):
                continue
            with open(record_path, encoding='utf-8') as f:
                child_record = json.load(f)
            try:
                done = self.upload(sibling, child_record, seen)
            except VaultRefused as e:
                raise VaultRefused('the made child %s could not be saved first: %s' % (child, e), e.status, e.reason)
            children_uploaded += [child] + done.get('children_uploaded', [])

        form = _package_form(package_folder, handover)
        _status, answer = self._call('POST', self.packages_path, form=form, timeout=self.upload_timeout)
        if not isinstance(answer, dict) or answer.get('partNumber') != number:
            raise VaultError('vault answer for the package of %s does not name it' % (number or 'a blank number'))
        unknown = [u.get('partNumber') for u in answer.get('unknownChildren') or [] if isinstance(u, dict)]
        return {'status': 'in work', 'part_number': number, 'created': bool(answer.get('created')),
                'item_id': answer.get('itemId'), 'files': answer.get('files'),
                'contains': [c.get('partNumber') for c in answer.get('contains') or [] if isinstance(c, dict)],
                'unknown_children': unknown, 'children_uploaded': children_uploaded}


HANDOVER_SUFFIX = '.sparkcad.json'


def _made_children(handover):
    """Vault numbers of the made children of a hand-over record, once each, in order."""
    out = []
    for c in handover.get('children') or []:
        n = c.get('part_number') or ''
        if c.get('source') == 'made' and n and n not in out:
            out.append(n)
    return out


def _package_form(folder, handover):
    """The multipart body of one package: the record's file from the folder, then every listed file."""
    number = handover.get('part_number') or ''
    parts = []
    names = [number + HANDOVER_SUFFIX] + [f.get('name') or '' for f in handover.get('files') or []]
    for name in names:
        path = os.path.join(folder, name)
        if not name or os.path.basename(name) != name or not os.path.isfile(path):
            raise VaultError('the package folder has no file %r; build the package again' % name)
        with open(path, 'rb') as f:
            parts.append(('handover' if name == names[0] else 'files', name, f.read()))
    boundary = '----srdrawing' + uuid.uuid4().hex
    body = []
    for field, name, data in parts:
        body.append(('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n'
                     'Content-Type: application/octet-stream\r\n\r\n' % (boundary, field, name)).encode('utf-8'))
        body.append(data)
        body.append(b'\r\n')
    body.append(('--%s--\r\n' % boundary).encode('ascii'))
    return b''.join(body), 'multipart/form-data; boundary=' + boundary


def from_settings(cfg, settings_folder=None):
    """The client the settings ask for, or None when no vault is set up (then drawings stay DRAFT)."""
    cfg = dict(DEFAULTS, **(cfg or {}))
    mode = cfg.get('mode')
    if mode == 'fake':
        folder = cfg.get('fake_folder') or os.path.join(settings_folder or '.', 'fake-vault')
        return FakeVault(folder)
    if mode == 'http' and (cfg.get('url') or '').strip():
        return HttpVault(cfg['url'].strip(), cfg['reserve_path'], cfg['login_path'], cfg['timeout_s'],
                         cfg['lookup_path'], cfg['packages_path'], cfg['upload_timeout_s'])
    return None
