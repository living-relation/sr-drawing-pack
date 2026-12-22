"""The SR Drawing flow, step by step, with Fusion work passed in as plain functions (lifecycle_fusion), so the whole
flow runs in tests without Fusion.

One button, one fixed order (ADR-072). Inside Fusion, after one click on SR Drawing:
  1. read the components                      (lifecycle_fusion.component_records)
  2. part numbers for blank made parts        auto_part_numbers: automatic; with no vault it carries on and flags it
  3. drawing checks                           preflight.check: number, description, material, file name (ADR-090)
  4. list the components                      sheet_job / fusion_read: occurrences.json, one short step
  5. STEP + bom.json (hidden)                 capture_vault_inputs: the views are drawn from this STEP (ADR-083)
  6. build the sheet and open the editor      generate_sheet (it also starts the AP242 copy of the STEP, ADR-076)
Save to vault is a button inside the editor that the engineer presses when the drawing is ready: save_to_vault.
None of these steps is a toolbar button, so none can be run alone or out of order.
Open from vault (ADR-112, T4a) is the editor's other vault button: open_from_vault brings a saved drawing and its
STEP back from sparkCAD, checked out, into a work folder that Save to vault checks back in.
"""
import datetime
import json
import os
import re

from . import handover as ho
from . import package, part_numbers, preflight, stepcopy, vault_client
from .vault_client import VaultError, VaultUnavailable, sha256_file

LINKED_PROBLEM = 'linked component: open its own design to number it'
UNSAFE_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WORK_FILE = 'srdrawing-work.json'
WORK_VERSION = 1


def auto_part_numbers(records, client, user, write_numbers=None):
    """Step 2. Take vault numbers for every made component without one. write_numbers puts them into Fusion; without it
    the caller does that later, part by part (drawing_job).

    Never raises for vault trouble: with no vault, a failed login or a short answer nothing is written and the
    reason comes back in 'vault_note', for the editor to show (with any numbers already taken for earlier kinds,
    refusal_note). Linked components use up no number."""
    rows = part_numbers.plan(records)
    problems = [(r['name'], LINKED_PROBLEM) for r in rows if r.get('is_linked')]
    rows = [r for r in rows if not r.get('is_linked')]
    if not rows:
        return {'numbers': {}, 'problems': problems, 'vault_note': ''}
    try:
        numbers = part_numbers.request_numbers(rows, client, user)
    except VaultError as e:
        return {'numbers': {}, 'problems': problems, 'vault_note': refusal_note(e, rows)}
    problems += list(write_numbers(numbers) or []) if write_numbers else []
    return {'numbers': numbers, 'problems': problems, 'vault_note': ''}


def refusal_note(error, rows):
    """The Drawing checks line for a numbering that stopped. When earlier kinds were already handed out before a
    later kind was refused, those numbers stay reserved in the vault but are not written into Fusion; list them, with
    their components, so the engineer can note them or type them in by hand instead of using up new ones."""
    taken = getattr(error, 'taken', None) or {}
    note = 'No part numbers %s: %s.' % ('written into Fusion' if taken else 'taken', error)
    if 'DRAFT' not in note:
        note += ' The drawing stays DRAFT.'
    if taken:
        names = {r['id']: r.get('name') or r['id'] for r in rows}
        note += ' Already taken in the vault and left unused: %s. Type each into its component\'s part number in ' \
                'Fusion to use it, or note it.' % ', '.join('%s (%s)' % (n, names.get(i, i)) for i, n in taken.items())
    return note


def base_name(item):
    """File base name: the vault number, else the design name made safe for a file name."""
    number = (item.get('part_number') or '').strip()
    if part_numbers.is_vault_number(number):
        return number
    return UNSAFE_RE.sub('_', item.get('name') or 'design').strip(' .') or 'design'


def capture_vault_inputs(work, records, export_step, write_sidecar, export_f3d=None):
    """Step 5, hidden. The vault package needs the model as STEP (its fingerprint, ADR-060), sr-export's
    bom.json (the item's children) and Fusion's own archive (.f3d, the read-only copy kept with each version,
    P10a, ADR-110). The editor runs outside Fusion, so all three are written here, after the read, into the work
    folder, from the same design at the same moment. The views never use them. A failure is flagged, never fatal;
    without the F3D the package still goes, and sparkCAD's checklist asks for the archive."""
    name = base_name(records[0])
    folder = os.path.join(work, 'vault-inputs')
    os.makedirs(folder, exist_ok=True)
    out = {'step': None, 'bom_json': None, 'f3d': None, 'problems': []}
    try:
        out['step'] = export_step(os.path.join(folder, name + '.step'))
    except Exception as e:  # noqa: BLE001 - reported to the engineer in the editor
        out['problems'].append('Save to vault will not work: the STEP was not written (%s)' % _first_line(e))
        return out
    try:
        out['bom_json'] = write_sidecar(out['step'])
    except Exception as e:  # noqa: BLE001
        out['problems'].append('Save to vault will not work: bom.json was not written (%s)' % _first_line(e))
    if export_f3d is not None:
        try:
            out['f3d'] = export_f3d(os.path.join(folder, name + '.f3d'))
        except Exception as e:  # noqa: BLE001
            out['problems'].append('The F3D archive was not written (%s); Save to vault sends the rest, add the '
                                   '.f3d in sparkCAD' % _first_line(e))
    return out


def _first_line(e):
    text = str(e).strip()
    return text.splitlines()[0] if text else type(e).__name__


def flags(work):
    """What the editor shows the engineer: check problems, numbering problems and vault notes, one line each."""
    out = ['%s: %s%s' % (p['component'], 'warning: ' if p.get('level') == preflight.WARN else '', p['problem'])
           for p in work.get('checks') or []]
    out += ['%s: %s' % tuple(p) for p in work.get('number_problems') or []]
    out += [n for n in [work.get('vault_note')] if n]
    out += list(work.get('capture_problems') or [])
    out += list(work.get('sheet_problems') or [])
    return out


def write_work(work, data):
    path = os.path.join(work, WORK_FILE)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(dict(data, version=WORK_VERSION), f, indent=1)
    return path


def load_work(work):
    """The flow's record for a work folder, or None when the folder was not made by SR Drawing."""
    path = os.path.join(work or '', WORK_FILE)
    if not work or not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    data['folder'] = work
    return data


def name_problems(work):
    """The Fusion file names that stop Save to vault (ADR-090), one line each; [] when it can go."""
    records = part_numbers.with_name_fields(work.get('records') or [])
    return ['%s: %s' % (p['component'], p['problem']) for p in preflight.name_blockers(records)]


def handover_record(work):
    """The hand-over record for the vault (docs/engine/handover-schema.md), built when Save to vault is pressed.
    A drawing opened from the vault (ADR-112) has no Fusion data: it reuses the record its last save left in
    sparkCAD, for the same STEP, without that save's file list."""
    if work.get('handover'):
        step = work.get('step')
        if not step or not os.path.isfile(step):
            raise package.PackageError('the STEP opened from the vault is missing; open the drawing from the vault '
                                       'again')
        return {k: v for k, v in work['handover'].items() if k not in VAULT_SAVE_FIELDS}
    records = work.get('records') or []
    if not records:
        raise package.PackageError('the drawing has no component data from Fusion')
    blockers = name_problems(work)
    if blockers:
        raise package.PackageError('click SR Drawing again in Fusion and approve the new name (a linked part: in its own '
                                   'design). %s' % '; '.join(blockers))
    step, bom = work.get('step'), work.get('bom_json')
    if not step or not os.path.isfile(step):
        raise package.PackageError('the STEP for the vault was not written when the drawing was made; '
                                   'click SR Drawing in Fusion again')
    kids = []
    if bom and os.path.isfile(bom):
        with open(bom, encoding='utf-8') as f:
            sidecar = json.load(f)
        overrides = {r['id']: {'source': r.get('source_override') or '', 'kind': r.get('kind_override') or '',
                               'pieces': r.get('pieces') or 1}
                     for r in records}
        kids = ho.children_from_sidecar(sidecar, overrides)
    return ho.build(records[0], step, files={'bom_json': bom} if bom else {}, children=kids,
                    render_mode=work.get('render_mode') or '')


VAULT_SAVE_FIELDS = ('files', 'drawing_source', 'part_type', 'shop_files', 'stamp_map')   # what each save writes again
OPEN_ROOT = 'vault-work'


def open_from_vault(client, part_number, root):
    """Open from vault (ADR-112). sparkCAD checks the item out (a new change on a released item) and answers its
    files and newest hand-over record; the editable drawing (.srdrawing) and the STEP it was drawn from come down
    into <root>/<part number>/, each checked against its SHA-256. A folder already there is kept, renamed with the
    time. Writes the work record Save to vault uses to check the item back in. Returns {work, drawing, step,
    message}."""
    number = (part_number or '').strip().upper()
    if not part_numbers.is_vault_number(number):
        raise package.PackageError('type a vault part number, like PRT-0017')
    if client is None or not hasattr(client, 'open_item'):
        raise VaultUnavailable('no vault is set up (SR Drawing settings, vault.json)')
    answer = client.open_item(number)
    handover = answer['handover']
    stored = {f.get('file_name'): f for f in answer['files'] if f.get('stored', True)}
    source = handover.get('drawing_source') or next((n for n in stored if n.lower().endswith('.srdrawing')), '')
    step = next((e.get('name') for e in handover.get('files') or [] if e.get('role') == 'step'), '')
    missing = [what for n, what in ((source, 'its editable drawing (.srdrawing)'), (step, 'its STEP'))
               if not n or n not in stored]
    if missing:
        raise VaultError('%s in sparkCAD is missing %s; open its design in Fusion and click SR Drawing'
                         % (number, ' and '.join(missing)))
    folder = os.path.join(root, number)
    if os.path.isdir(folder):
        os.replace(folder, '%s.old-%s' % (folder, datetime.datetime.now().strftime('%Y%m%d-%H%M%S')))
    paths = {source: os.path.join(folder, source), step: os.path.join(folder, 'vault-inputs', step)}
    for name, dest in paths.items():
        client.download(stored[name]['path'], dest)
        want = stored[name].get('sha256')
        if want and sha256_file(dest) != want:
            raise VaultError('%s came down from the vault damaged (SHA-256 differs); open it again' % name)
    if sha256_file(paths[step]) != handover.get('step_sha256'):
        raise VaultError('the STEP in sparkCAD is not the one %s was drawn from; open its design in Fusion and click '
                         'SR Drawing' % number)
    item = {'part_number': number, 'item_id': answer.get('itemId'), 'change': answer.get('change'),
            'rev': answer.get('rev') or ''}
    write_work(folder, {'records': [], 'handover': handover, 'step': paths[step], 'bom_json': None, 'f3d': None,
                        'vault_item': item})
    how = {'change started': 'a new change was started and checked out to you',
           'checked out': 'checked out to you', 'already yours': 'already checked out to you'}
    message = 'Opened %s from sparkCAD: %s. Save to vault checks it back in.' % (
        number, how.get(answer.get('change'), 'checked out to you'))
    return {'work': folder, 'drawing': paths[source], 'step': paths[step], 'message': message}


def save_to_vault(work, files, wanted, attachments, out_root, client, part_type=None, stamp_map=None,
                  shop_files=None):
    """Editor's Save to vault. `files` are the editor's outputs by role (drawing_pdf, drawing_source);
    `attachments` the engineer's shop files by role (package.by_role); `part_type` the item's Part type key (sparkCAD's
    list, ADR-109) and `shop_files` the engineer's answer about them (ADR-166), both sent in the hand-over record. Builds the package folder, then uploads it through the
    vault client. With no vault, or no upload call yet, the package folder is kept and the reason returned."""
    record = handover_record(work)
    if part_type:
        record['part_type'] = part_type
    record.pop('shop_files', None)
    if shop_files:
        record['shop_files'] = shop_files
    record.pop('stamp_map', None)                # never an older save's boxes (ADR-126)
    if stamp_map:
        record['stamp_map'] = stamp_map
    all_files = {'step': work['step']}
    if work.get('bom_json'):
        all_files['bom_json'] = work['bom_json']
    if work.get('f3d') and os.path.isfile(work['f3d']):
        all_files['f3d'] = work['f3d']               # P10a, ADR-110: the archive goes with every save
    note = ''
    try:
        all_files['step_ap242'] = stepcopy.ensure_ap242(work['step'])     # ADR-076: AP242 beside Fusion's AP214
    except stepcopy.StepCopyError as e:
        note = ' AP242 copy not written (%s); the package has the AP214 STEP only.' % e
    all_files.update({r: p for r, p in (files or {}).items() if p})
    all_files.update({r: p for r, p in (attachments or {}).items() if p})
    folder, final = package.build_package(out_root, record, all_files, list(wanted))
    if client is None:
        return {'folder': folder, 'handover': final, 'upload': None,
                'message': 'no vault is set up; the package folder is ready.' + note}
    version = vault_client.engine_check(client)       # ADR-103, ADR-115: right before Save to vault
    if version['action'] == 'block':
        return {'folder': folder, 'handover': final, 'upload': None,
                'message': 'Not saved to the vault: %s The package folder is kept.%s' % (version['message'], note)}
    try:
        result = client.upload(folder, final)
    except VaultUnavailable as e:
        return {'folder': folder, 'handover': final, 'upload': None, 'message': str(e) + note}
    message = 'uploaded %s (%s).' % (final['part_number'], result.get('status'))
    if version['action'] == 'warn':
        message += ' Note: %s.' % version['message']
    pt = result.get('part_type') or {}
    if pt.get('status') == 'set':
        message += ' Part type set in sparkCAD: %s.' % (pt.get('label') or pt.get('key'))
    elif pt.get('status') == 'refused':
        message += ' Part type not set in sparkCAD (%s); pick it on the item in sparkCAD.' % pt.get('reason')
    if result.get('kept'):
        message += ' Kept in the vault from before (not in this package): %s.' % ', '.join(result['kept'])
    if result.get('children_uploaded'):
        message += ' Made children saved too: %s.' % ', '.join(result['children_uploaded'])
    if result.get('children_failed'):
        message += ' Made children not saved: %s.' % '; '.join(result['children_failed'])
    if result.get('unknown_children'):
        message += ' Made children not in the vault yet: %s. Save each from its own design, then save this again ' \
                   'to link them.' % ', '.join(result['unknown_children'])
    return {'folder': folder, 'handover': final, 'upload': result, 'message': message + note}
