"""The tests' stand-in vault (U1, Daniel 2026-12-09: tests only). It answers like sparkCAD's calls from one local
folder: state.json (counters, issued numbers) and uploads/. vault.json cannot pick it; the add-in's modes are off and
http (srdp_lifecycle.vault_client)."""
import json
import os
import shutil

from srdp_lifecycle.vault_client import HANDOVER_SUFFIX, NotCheckedOut, VaultError, VaultRefused, _check_request, _now, checkout_problem


class FakeVault(object):
    """A vault stand-in in one folder: state.json (counters, issued numbers) and uploads/."""

    def __init__(self, folder, given=()):
        self.folder = folder
        self.calls = []
        self.given = set(given)     # numbers it handed out before the test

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

    def reserve(self, kind, count, user, files=()):
        _check_request(kind, count)
        self.calls.append(dict({'kind': kind, 'count': count, 'user': user}, **({'files': list(files)} if any(files) else {})))
        state = self._load()
        start = int(state['counters'].get(kind, 0))
        numbers = ['%s-%04d' % (kind, start + i + 1) for i in range(count)]
        state['counters'][kind] = start + count
        for n in numbers:
            state['issued'][n] = {'kind': kind, 'by': user, 'at': _now()}
        self._save(state)
        return numbers

    def note_old_number(self, number, old):
        """Like the vault: only for a number it handed out; one copy of each."""
        state = self._load()
        if number not in state['issued']:
            return False
        olds = state.setdefault('old_numbers', {}).setdefault(number, [])
        if old not in olds:
            olds.append(old)
        self._save(state)
        return True

    def old_numbers(self):
        return self._load().get('old_numbers', {})

    def issued_numbers(self, numbers):
        return {n: n in self._load()['issued'] or n in self.given for n in numbers}

    def issued(self):
        return dict(self._load()['issued'])

    def release_dates(self, part_number):
        """The revs this vault has released: {rev: 'YYYY-MM-DD'} (tests fill `released`)."""
        return dict(getattr(self, 'released', {}).get(part_number) or {})

    def released_model(self, part_number):
        """Answers like HttpVault.released_model (tests fill `models`: {number: {'rev', 'path', 'sha256'}})."""
        return getattr(self, 'models', {}).get(part_number)

    def engine_release(self):
        """A local vault runs no server engine: never a tag, so the version check skips."""
        return None

    def part_types(self):
        """The fake vault's Part type list: the seed copy of sparkCAD's first list."""
        from srdp_lifecycle.package import SEED_PART_TYPES
        return [dict(t) for t in SEED_PART_TYPES]

    def upload(self, package_folder, handover):
        number = handover.get('part_number') or ''
        state = self._load()
        if number not in state['issued']:
            raise VaultError('%s was not issued by this vault' % (number or 'a blank number'))
        self._mine(number, 'save again')
        unknown = [c['part_number'] for c in handover.get('children') or []
                   if c.get('source') == 'made' and c.get('part_number') not in state['issued']]
        n = sum(1 for u in state['uploads'] if u['part_number'] == number) + 1
        stored = os.path.join(self.folder, 'uploads', number, 'v%d' % n)
        shutil.copytree(package_folder, stored)
        state['uploads'].append({'part_number': number, 'version': n, 'at': _now(),
                                 'step_sha256': handover.get('step_sha256')})
        state.setdefault('checked_out', {})[number] = _now()       # a new item is its author's; a save keeps it (ADR-202)
        self._save(state)
        out = {'status': 'in work', 'part_number': number, 'version': n, 'stored': stored,
               'unknown_children': unknown, 'kept_out': True}
        if handover.get('part_type'):
            out['part_type'] = {'key': handover['part_type'], 'status': 'set'}
        return out


    def open_item(self, part_number):
        """Open from vault (ADR-112): the newest package of `part_number`, checked out already; answers like the
        platform's scad_addin_open (partNumber, change, files with their paths in this folder, handover)."""
        number = (part_number or '').strip().upper()
        state = self._load()
        ups = [u for u in state['uploads'] if u['part_number'] == number]
        if not ups:
            raise VaultRefused('%s is not in the vault' % (number or 'a blank number'), 404)
        self._mine(number, 'open it again')
        return dict(self._version(number, ups[-1]['version']), change='already yours')

    def view_item(self, part_number, which=''):
        """Answers like HttpVault.view_item (tests fill `released_version`: {number: the saved version that is Rev A}); None
        with no_view set, as from a sparkCAD without the call."""
        if getattr(self, 'no_view', False):
            return None
        number = (part_number or '').strip().upper()
        ups = [u['version'] for u in self._load()['uploads'] if u['part_number'] == number]
        if not ups:
            raise VaultRefused('%s is not in the vault' % (number or 'a blank number'), 404)
        released = getattr(self, 'released_version', {}).get(number)
        which = which or ('released' if released else 'working')
        out = self._version(number, released if which == 'released' else ups[-1])
        return dict(out, which=which, rev='A' if released else '', heldBy=getattr(self, 'held_by', ''), changeOpen=ups[-1] != released)

    def _version(self, number, version):
        rel = 'uploads/%s/v%d' % (number, version)
        with open(os.path.join(self.folder, rel, number + HANDOVER_SUFFIX), encoding='utf-8') as f:
            handover = json.load(f)
        files = [{'file_name': e['name'], 'role': e['role'], 'sha256': e['sha256'], 'path': rel + '/' + e['name'],
                  'stored': True} for e in handover.get('files') or []]
        return {'partNumber': number, 'itemId': number, 'files': files, 'handover': handover}

    def card_edits(self):
        return self._load().get('card_edits')

    def can_edit_descriptions(self):
        return self._load().get('edits_descriptions', True)

    def descriptions(self):
        return dict(self._load().get('descriptions') or {})

    def materials(self):
        return dict(self._load().get('materials') or {})

    def checkout_state(self, part_number):
        """Answers like HttpVault.checkout_state. check_in and check_out are what the engineer does in sparkCAD."""
        state = self._load()
        known = any(u['part_number'] == part_number for u in state['uploads'])
        return {'known': known, 'rev': '', 'released': False, 'obsolete': False, 'change_open': known,
                'mine': part_number in state.get('checked_out', {}), 'held_by': '', 'fusion_file': ''}

    def same_model(self, record):
        """The first item saved with this measured shape and material (ADR-342)."""
        for up in self._load()['uploads']:
            _rel, there = self._newest(up['part_number'])
            if there and there.get('shape_sha256') and all(there.get(k) == record.get(k) for k in ('shape_sha256', 'material', 'threads', 'flat')):
                return {'part_number': there['part_number'], 'description': there['description'], 'rev': '', 'state': 'saved', 'held_by': ''}
        return None

    def _mine(self, number, again):
        problem = checkout_problem(number, self.checkout_state(number), again)
        if problem:
            raise NotCheckedOut(problem)

    def check_in(self, part_number):
        state = self._load()
        state['checked_out'].pop(part_number)
        self._save(state)

    def check_out(self, part_number):
        state = self._load()
        state['checked_out'][part_number] = _now()
        self._save(state)

    def _newest(self, part_number):
        ups = [u for u in self._load()['uploads'] if u['part_number'] == part_number]
        if not ups:
            return None, None
        rel = 'uploads/%s/v%d' % (part_number, ups[-1]['version'])
        with open(os.path.join(self.folder, rel, part_number + HANDOVER_SUFFIX), encoding='utf-8') as f:
            return rel, json.load(f)

    def find_step(self, part_number):
        rel, record = self._newest(part_number)
        f = next((e for e in (record or {}).get('files') or [] if e['role'] == 'step'), None)
        return f and {'path': rel + '/' + f['name'], 'sha256': f['sha256']}

    def find_drawing(self, part_number):
        """The newest editable drawing, with nothing checked out (answers like HttpVault.find_drawing)."""
        ups = [u for u in self._load()['uploads'] if u['part_number'] == part_number]
        if not ups:
            return None
        rel = 'uploads/%s/v%d' % (part_number, ups[-1]['version'])
        with open(os.path.join(self.folder, rel, part_number + HANDOVER_SUFFIX), encoding='utf-8') as f:
            files = json.load(f).get('files') or []
        f = next((e for e in files if e['name'].endswith('.srdrawing')), None)
        return f and {'name': f['name'], 'path': rel + '/' + f['name'], 'sha256': f['sha256'], 'by': 'saved by Ann',
                      'held_by': ''}

    def download(self, path, dest):
        """Copy one stored file (a path open_item answered) to dest."""
        src = os.path.normpath(os.path.join(self.folder, path))
        if not src.startswith(os.path.normpath(self.folder) + os.sep) or not os.path.isfile(src):
            raise VaultRefused('the vault has no file %s' % path, 404)
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        shutil.copyfile(src, dest)
        return dest
