"""Which drawing a design already has (SPEC step 8, ADR-173): the file on this PC and the newest one in sparkCAD.

Each design has one folder, <settings>/drawings/<part number, or the Fusion file's id while it has no number>/. A new
drawing is made in it, and `link.json` in it says where the drawing was last saved, which sparkCAD copy it matches and
which editor has it open. Looking never changes sparkCAD: nothing is checked out until Save to vault.
"""
import hashlib
import json
import os
import urllib.request

from .part_numbers import is_vault_number
from .vault_client import VaultError, sha256_file

LINK = 'link.json'
NUMBERS = 'numbers.json'
EXTENSION = '.srdrawing'


def root():
    from sr_fusion_common import settings
    return os.path.join(settings.settings_dir(), 'drawings')


def folders(number, design_id):
    """The design's folders, best first: by part number, then by the Fusion file. [] when it has neither."""
    out = []
    if is_vault_number(number or ''):
        out.append(os.path.join(root(), number))
    if design_id:
        out.append(os.path.join(root(), 'design-' + hashlib.sha256(design_id.encode('utf-8')).hexdigest()[:16]))
    return out


def read_link(folder):
    try:
        with open(os.path.join(folder, LINK), encoding='utf-8') as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(number, design_id, **changes):
    """Keep `changes` (path, vault_sha256, editor) in every folder of the design. A drawing that got its number after it
    was made is then found by either."""
    for folder in folders(number, design_id):
        data = dict(read_link(folder), **changes)
        os.makedirs(folder, exist_ok=True)
        tmp = os.path.join(folder, '%s.%d.tmp' % (LINK, os.getpid()))
        with open(tmp, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(data, handle, indent=1)
        os.replace(tmp, os.path.join(folder, LINK))


def numbers(design_id):
    """{component id: part number} sparkCAD already gave this Fusion file (ADR-207). Fusion keeps a number only once the
    design is saved, so this is how the next click finds it again."""
    data = {}
    for folder in folders(None, design_id):
        try:
            with open(os.path.join(folder, NUMBERS), encoding='utf-8') as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            pass
    return data if isinstance(data, dict) else {}


def keep_numbers(design_id, taken):
    """Note the numbers just taken for this Fusion file, before anything else can go wrong."""
    for folder in folders(None, design_id) if taken else []:
        data = dict(numbers(design_id), **taken)
        os.makedirs(folder, exist_ok=True)
        tmp = os.path.join(folder, '%s.%d.tmp' % (NUMBERS, os.getpid()))
        with open(tmp, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(data, handle, indent=1)
        os.replace(tmp, os.path.join(folder, NUMBERS))


def local(number, design_id):
    """(link with a 'path' that is there, or None; the path of a drawing that is gone, or '')."""
    gone = ''
    for folder in folders(number, design_id):
        link = read_link(folder)
        path = link.get('path') or ''
        if not path and is_vault_number(number or ''):
            path = os.path.join(folder, number + EXTENSION)
            if not os.path.isfile(path):
                continue
        if path and os.path.isfile(path):
            return dict(link, path=path), ''
        gone = gone or path
    return None, gone


def _part_of(path):
    """The part number in a drawing file, '' when it cannot be read."""
    try:
        with open(path, encoding='utf-8') as handle:
            return str(json.load(handle)['document']['properties'].get('pn') or '').strip()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ''


def let_go(number, design_id):
    """This Fusion file is a different part than `number` after all, though it was drawn as that item before (the engineer's
    earlier Yes to "this file takes its place", ADR-325): the item keeps its drawing, and this file gets one of its own."""
    if not is_vault_number(number or ''):
        return
    items = read_link(folders(number, None)[0]).get('path')
    for folder in folders(None, design_id):
        path = read_link(folder).get('path')
        if path and (path == items or _part_of(path) == number):
            os.remove(os.path.join(folder, LINK))


def forget(number, path):
    """Part number `number` has no drawing at `path` any more: that part has another number now (ADR-339)."""
    for folder in folders(number, None):
        if read_link(folder).get('path') == os.path.abspath(path):
            os.remove(os.path.join(folder, LINK))


def drawn_as_other(path, number):
    """True when part number `number` has a drawing of its own on this PC, another file than `path`."""
    link = local(number, None)[0] if is_vault_number(number or '') else None
    return bool(link) and os.path.normcase(os.path.abspath(link['path'])) != os.path.normcase(os.path.abspath(path or ''))


def other_part(props, number, design_id):
    """True when a drawing with these properties is another part's than the design `design_id` with part number `number`
    (ADR-319). The number alone can change in Fusion, and so can the file (a part split off into its own): both together, or two
    different vault numbers where no file is known, are another part."""
    pn, design = str((props or {}).get('pn') or '').strip(), str((props or {}).get('design') or '')
    if pn == (number or '').strip():
        return False
    if design.startswith('urn:') and (design_id or '').startswith('urn:'):
        return design != design_id
    return is_vault_number(pn) and is_vault_number(number or '')


def choose(number, design_id, client):
    """{'path', 'notes'}: the drawing to open, or path None when a new one is to be made. `client` is the signed-in
    vault client, or None. A drawing nobody worked on yet is made new. A copy from sparkCAD is used when this PC has none, or has only an unchanged older one."""
    link, gone = local(number, design_id)
    if link and not link.get('vault_sha256') and link.get('made_sha256') == sha256_file(link['path']):
        link = None     # made by an earlier click and never touched: a fresh one loses nothing and is up to date
    notes = []
    vault = None
    if client is not None and is_vault_number(number or '') and hasattr(client, 'find_drawing'):
        try:
            vault = client.find_drawing(number)
        except VaultError as e:
            notes.append('sparkCAD could not be asked for an existing drawing of %s (%s).' % (number, e))
    if vault and vault.get('held_by'):
        notes.append('%s is checked out to %s in sparkCAD: Save to vault works once it is checked in.'
                     % (number, vault['held_by']))
    if vault:
        mine = sha256_file(link['path']) if link else None
        if link is None or (mine != vault['sha256'] and mine == link.get('vault_sha256')):
            try:
                return {'path': _download(client, number, design_id, vault), 'notes': notes}
            except (VaultError, OSError) as e:
                if link is None:
                    raise VaultError('sparkCAD has a drawing of %s, but it did not come down (%s). Click SR Drawing '
                                     'again.' % (number, e))
                notes.append('sparkCAD has a newer drawing of %s, but it did not come down (%s).' % (number, e))
        elif newer(link, vault, mine):
            notes.append(newer(link, vault, mine))
    if link is None and gone and not vault:
        notes.append('The drawing saved at %s is not there any more, so a new one was made.' % gone)
    return {'path': link['path'] if link else None, 'notes': notes}


def newer(link, vault, mine):
    """The line shown when sparkCAD's drawing changed since this one was last the same, or ''."""
    if not vault or vault['sha256'] in (mine, (link or {}).get('vault_sha256')):
        return ''
    return ('sparkCAD holds another version of this drawing (%s): Save to vault would replace it. Use Open from vault '
            'to see it.' % (vault.get('by') or 'saved by someone else'))


def _download(client, number, design_id, vault):
    folder = folders(number, design_id)[0]
    path = os.path.join(folder, os.path.basename(vault['name']))
    os.makedirs(folder, exist_ok=True)
    tmp = path + '.coming'
    try:
        client.download(vault['path'], tmp)
        if sha256_file(tmp) != vault['sha256']:
            raise VaultError('its SHA-256 differs')
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    remember(number, design_id, path=path, vault_sha256=vault['sha256'])
    return path


# ---- the editor that already has the drawing open ----
def hand_over(link, path, folder, opener=None):
    """Give a new Fusion read to the editor that has this drawing open, so work not saved yet is kept. Returns the
    editor's address, or None when no editor has it open."""
    url, answer = _ask_editor(link, 'api/new-read', {'drawing': path, 'folder': folder}, 300, opener)
    return url if answer.get('taken') else None


def _ask_editor(link, route, body, timeout, opener=None):
    """(the address of the editor that has this drawing open, its answer). (None, {}) when there is none or it is gone."""
    editor = (link or {}).get('editor') or {}
    if not editor.get('port') or not editor.get('token'):
        return None, {}
    url = 'http://127.0.0.1:%d/' % int(editor['port'])
    req = urllib.request.Request(url + route, json.dumps(dict(body, token=editor['token'])).encode('utf-8'),
                                 {'Content-Type': 'application/json'})
    opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({})).open    # never through a proxy
    try:
        with opener(req, timeout=timeout) as answer:
            return url, json.loads(answer.read().decode('utf-8'))
    except (OSError, ValueError):
        return None, {}


def show(link, url):
    """Put the page of a drawing that is open already in front of the engineer: its own window comes forward (ADR-276)
    and reads the drawing anew. In a browser a new page opens instead, and the older one then closes itself."""
    from drawing_editor import window
    _ask_editor(link, 'api/show', {'replace': not window.own()}, 5)
    window.open_page(url)
