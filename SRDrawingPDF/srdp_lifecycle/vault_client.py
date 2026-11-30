"""The only way the add-in talks to the vault (EasyPDM fork, milestones V1 numbers and V2 upload).

Interface, duck-typed:
    reserve(kind, count, user) -> list of `count` new numbers of that kind, recorded as taken by `user`
    upload(package_folder, handover) -> {'status', 'part_number', ...}

FakeVault keeps a counter and the uploads in a local folder (tests, and trying the buttons before the vault API
exists). HttpVault talks to the real vault; the vault's address and paths come from the add-in's settings file
(vault.json in the add-in settings folder), never from the repo. Logins use the vault's own sign-in; nothing is
stored. Errors are raised, never turned into made-up numbers.
"""
import datetime
import http.cookiejar
import json
import os
import shutil
import urllib.error
import urllib.request

KINDS = ('PRT', 'SUB', 'ASY', 'CBL', 'WIR')
SETTINGS_NAME = 'vault'
DEFAULTS = {
    'mode': 'off',                      # off | fake | http
    'url': '',                          # vault address, for example http://vault.local:5000
    'fake_folder': '',                  # FakeVault folder (mode fake); blank = <settings folder>/fake-vault
    'reserve_path': '/api/part-numbers/reserve',   # provisional until EasyPDM V1 lands
    'login_path': '/api/auth/login',
    'timeout_s': 10,
}


class VaultError(Exception):
    """The vault said no, or its answer cannot be used."""


class VaultUnavailable(VaultError):
    """No answer from the vault (not set up, not reachable, not signed in, or the call does not exist yet)."""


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


class HttpVault(object):
    """The real vault over HTTP. Paths are settings because the vault API (EasyPDM V1, V2) is not built yet."""

    def __init__(self, base_url, reserve_path=DEFAULTS['reserve_path'], login_path=DEFAULTS['login_path'],
                 timeout=DEFAULTS['timeout_s']):
        self.base_url = (base_url or '').rstrip('/')
        self.reserve_path = reserve_path
        self.login_path = login_path
        self.timeout = timeout
        self.cookies = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))

    def _post(self, path, body):
        req = urllib.request.Request(self.base_url + path, data=json.dumps(body).encode('utf-8'),
                                     headers={'Content-Type': 'application/json'}, method='POST')
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise VaultUnavailable('the vault wants you to log in first (HTTP %d)' % e.code)
            raise VaultError('vault answered HTTP %d on %s' % (e.code, path))
        except (urllib.error.URLError, OSError) as e:
            raise VaultUnavailable('vault not reachable at %s (%s)' % (self.base_url, getattr(e, 'reason', e)))
        try:
            return json.loads(raw.decode('utf-8') or '{}')
        except ValueError:
            raise VaultError('vault answer on %s is not JSON' % path)

    def login(self, user, password):
        """Sign in with the vault's own login; the session cookie lives only in this object."""
        self._post(self.login_path, {'username': user, 'password': password})

    def reserve(self, kind, count, user):
        _check_request(kind, count)
        answer = self._post(self.reserve_path, {'kind': kind, 'count': count})
        numbers = answer.get('numbers') if isinstance(answer, dict) else None
        if not isinstance(numbers, list):
            raise VaultError('vault answer has no number list')
        return [str(n) for n in numbers]

    def upload(self, package_folder, handover):
        raise VaultUnavailable('upload to the vault is not available yet (EasyPDM V2); the package folder is ready')


def from_settings(cfg, settings_folder=None):
    """The client the settings ask for, or None when no vault is set up (then drawings stay DRAFT)."""
    cfg = dict(DEFAULTS, **(cfg or {}))
    mode = cfg.get('mode')
    if mode == 'fake':
        folder = cfg.get('fake_folder') or os.path.join(settings_folder or '.', 'fake-vault')
        return FakeVault(folder)
    if mode == 'http' and (cfg.get('url') or '').strip():
        return HttpVault(cfg['url'].strip(), cfg['reserve_path'], cfg['login_path'], cfg['timeout_s'])
    return None
