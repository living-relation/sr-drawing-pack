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
STEP back from sparkCAD into a work folder that Save to vault saves from.
Neither starts a change nor checks an item out: the engineer does that in sparkCAD first (ADR-202).
"""
import datetime
import json
import os
import re
import shutil

from . import handover as ho
from . import existing, materials, naming, package, part_numbers, preflight, stepcopy, vault_client
from .vault_client import VaultError, VaultUnavailable, sha256_file

LINKED_PROBLEM = 'linked component: open its own design to number it'
UNSAFE_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WORK_FILE = 'srdrawing-work.json'
WORK_VERSION = 1


def auto_part_numbers(records, client, user, write_numbers=None, design_id=''):
    """Step 2. Take vault numbers for every made component without one. write_numbers puts them into Fusion; without it
    the caller does that later, part by part (drawing_job).

    Never raises for vault trouble: with no vault, a failed login or a short answer nothing is written and the
    reason comes back in 'vault_note', for the editor to show (with any numbers already taken for earlier kinds,
    refusal_note). Linked components use up no number. A part of the Fusion file `design_id` that was given a number
    before gets the same one again, whether or not the design was saved with it (ADR-207)."""
    rows = part_numbers.plan(records)
    problems = [(r['name'], LINKED_PROBLEM) for r in rows if r.get('is_linked')]
    rows = [r for r in rows if not r.get('is_linked')]
    if not rows:
        return {'numbers': {}, 'problems': problems, 'vault_note': ''}
    in_use = {r.get('part_number') for r in records}
    given = existing.numbers(design_id)
    numbers = {r['id']: given[r['id']] for r in rows
               if part_numbers.kind_of_number(given.get(r['id'])) == r['kind'] and given[r['id']] not in in_use}
    rows = [r for r in rows if r['id'] not in numbers]
    try:
        taken = part_numbers.request_numbers(rows, client, user) if rows else {}
    except VaultError as e:
        existing.keep_numbers(design_id, getattr(e, 'taken', None))
        return {'numbers': {}, 'problems': problems, 'vault_note': refusal_note(e, rows, kept=bool(design_id))}
    existing.keep_numbers(design_id, taken)
    numbers.update(taken)
    problems += list(write_numbers(numbers) or []) if write_numbers else []
    return {'numbers': numbers, 'problems': problems, 'vault_note': ''}


def refusal_note(error, rows, kept=False):
    """The Drawing checks line for a numbering that stopped. When earlier kinds were already handed out before a
    later kind was refused, those numbers stay reserved in the vault but are not written into Fusion; list them, with
    their components, so the engineer can note them or type them in by hand instead of using up new ones. kept: the next click uses them."""
    taken = getattr(error, 'taken', None) or {}
    note = 'No part numbers %s: %s.' % ('written into Fusion' if taken else 'taken', error)
    if 'DRAFT' not in note:
        note += ' The drawing stays DRAFT.'
    if taken and kept:
        note += ' Already taken in the vault: %s. The next SR Drawing click uses them.' % ', '.join(taken.values())
    elif taken:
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


def item_number(work):
    """The vault number Save to vault saves this drawing under, '' without one."""
    records = part_numbers.with_name_fields((work or {}).get('records') or [{}])
    return ((work.get('handover') or {}).get('part_number') or records[0].get('part_number') or '').strip()


def checkout_problem(client, number, again='save again'):
    """Why sparkCAD will not take a change to this item from this engineer now, '' when it will (ADR-202)."""
    if not number or not hasattr(client, 'checkout_state'):
        return ''
    return vault_client.checkout_problem(number, client.checkout_state(number), again)


def inside_parts(records):
    """The made parts and sub-assemblies that live only inside this design file and have a vault number, in tree
    order (ADR-184). Bought and customer parts never; a linked part is saved from its own design."""
    out = []
    for r in part_numbers.with_name_fields(records or [])[1:]:
        if r.get('in_file') and part_numbers.classify(r)['source'] == 'made' \
                and part_numbers.is_vault_number((r.get('part_number') or '').strip()):
            out.append(r)
    return out


INSIDE_FILE = 'parts-inside.json'      # its own file: the parts are read while the editor starts and uses the work record


def write_inside(work, of, read, rows):
    path = os.path.join(work, INSIDE_FILE)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'of': of, 'read': read, 'rows': rows}, f, indent=1)
    os.replace(path + '.tmp', path)


def load_inside(work):
    """{'of': how many parts live only inside the file, 'read': how many Fusion has been through, 'rows'}."""
    try:
        with open(os.path.join(work, INSIDE_FILE), encoding='utf-8') as f:
            return json.load(f)
    except OSError:
        return {'of': 0, 'read': 0, 'rows': []}


def capture_inside(work, record, side_for, client, render_mode=''):
    """Read one part that lives only inside the open design into <work>/inside/<number>/, a work folder of its own,
    for Save to vault. None when sparkCAD has it from its own design: that one is linked and never touched. A failure
    is kept with the row and shown in the Save to vault window."""
    number = record['part_number'].strip()
    try:
        origin = client.saved_inside(number) if hasattr(client, 'saved_inside') else None
    except VaultError:
        origin = None                   # asked again when the Save to vault window opens
    if origin == '':
        return None
    folder = os.path.join(work, 'inside', number)
    row = {'number': number, 'name': record.get('name') or '', 'description': record.get('description') or '',
           'folder': folder, 'problem': ''}
    try:
        os.makedirs(folder, exist_ok=True)
        side = side_for(record)
        records = part_numbers.with_name_fields(side.records())
        side.reader.list_step(folder)
        cap = capture_vault_inputs(folder, records, side.export_step, side.write_sidecar, side.export_f3d)
        write_work(folder, {'records': records, 'render_mode': render_mode, 'step': cap['step'],
                            'bom_json': cap['bom_json'], 'f3d': cap['f3d'], 'capture_problems': cap['problems']})
        if not (cap['step'] and cap['bom_json']):
            row['problem'] = '; '.join(cap['problems'])
    except Exception as e:  # noqa: BLE001 - one part never stops the drawing
        row['problem'] = 'could not be read from Fusion (%s)' % _first_line(e)
    return row


def inside_rows(work, client):
    """The Save to vault window's list of parts inside this file (ADR-184): [{number, description, state, problem, url}].
    state: 'new' (not in sparkCAD), 'changed' (saved from inside a file before, and the model is another one now), 'same',
    or 'linked' (sparkCAD has it from its own design). url: its page in sparkCAD, when it must be checked out first."""
    from sheet2d.drawingfile import model_fingerprint
    out = []
    for row in load_inside(work.get('folder') or '')['rows']:
        state, problem, url = 'new', row.get('problem') or '', ''
        origin = client.saved_inside(row['number'])
        if origin == '':
            state, problem = 'linked', ''
        elif origin:
            mine = (load_work(row['folder']) or {}).get('step')
            try:
                theirs = client.download(client.find_step(row['number'])['path'], os.path.join(row['folder'], 'vault.step'))
                state = 'same' if mine and model_fingerprint(mine) == model_fingerprint(theirs) else 'changed'
            except (VaultError, OSError, TypeError) as e:
                state, problem = 'changed', problem or 'could not be compared with sparkCAD (%s)' % _first_line(e)
            if state == 'changed' and not problem:
                problem = checkout_problem(client, row['number'], 'open this window again')
                url = client.item_url(row['number']) if problem and hasattr(client, 'item_url') else ''
        out.append({'number': row['number'], 'description': row['description'] or row.get('name') or '',
                    'state': state, 'problem': problem, 'url': url})
    return out


def save_inside(work, numbers, client, parent):
    """Save the ticked parts that live only inside this file, each as its own item with its model and an empty drawing.
    Returns (saved numbers, ['PRT-0001 (why not)', ...]). sparkCAD asks for the drawing before it takes a Submit."""
    saved, failed = [], []
    for row in load_inside(work.get('folder') or '')['rows']:
        number = row['number']
        if number not in numbers:
            continue
        try:
            if row.get('problem'):
                raise package.PackageError(row['problem'])
            if client.saved_inside(number) == '':       # saved from its own design meanwhile: never written over
                raise package.PackageError('sparkCAD has it from its own design')
            held = checkout_problem(client, number)
            if held:
                raise package.PackageError(held)
            part = load_work(row['folder'])
            record = dict(handover_record(part), made_inside=parent, model_read=_model_read(part))
            files = {k: part[k] for k in ('step', 'bom_json', 'f3d') if part.get(k)}
            if not client.find_drawing(number):
                files['drawing_source'] = _drawing_to_start(row['folder'], number, part['step'])
            folder, final = package.build_package(os.path.join(row['folder'], 'packages'), record, files,
                                                  [r for r in files if r == 'drawing_source'])
            client.upload(folder, final)
            saved.append(number)
        except (package.PackageError, VaultError) as e:
            failed.append('%s (%s)' % (number, e))
    return saved, failed


NOT_DRAWN = 'not_drawn'         # a drawing's property: nobody has made it yet


def released_model(work, client):
    """What sparkCAD released last for this item, against the model in `work`: {'rev', 'same', 'step', 'sha256'}, or
    None when nothing is released or it could not be asked (sparkCAD checks again at Submit).
    'step' is the released file. sparkCAD knows a model by its STEP file's bytes, and Fusion writes the time into every
    export: a save of the same model sends the released file again, so a drawing-only change keeps its letter (ADR-191)."""
    from sheet2d.drawingfile import same_model
    step, number = work.get('step'), item_number(work)
    if not number or not step or not os.path.isfile(step) or not hasattr(client, 'released_model'):
        return None
    try:
        got = client.released_model(number)
        if not got or not got.get('sha256'):
            return None
        out = {'rev': got['rev'], 'sha256': got['sha256'], 'same': sha256_file(step) == got['sha256'], 'step': step}
        if not out['same']:
            path = os.path.join(work['folder'], 'released', got['sha256'][:16], number + '.step')
            if not os.path.isfile(path) or sha256_file(path) != got['sha256']:
                client.download(got['path'], path)
            if sha256_file(path) == got['sha256'] and same_model(step, path):
                out.update(same=True, step=path)
                copy = stepcopy.ap242_path(step)
                if os.path.isfile(copy) and os.path.getmtime(copy) >= os.path.getmtime(step):
                    shutil.copyfile(copy, stepcopy.ap242_path(path))      # the same model: not made a second time
        return out
    except (VaultError, OSError):
        return None


def _drawing_to_start(folder, number, step):
    """An empty drawing file that says it is still to be made. sparkCAD opens only items that have a drawing file; the
    editor makes the first drawing when it opens this one. Drawing all parts now would keep the engineer waiting."""
    from sheet2d.commands import execute
    from sheet2d.drawingfile import write_drawing_file
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_title', {'field': 'pn', 'value': number})['document']
    doc['properties'][NOT_DRAWN] = True
    path = os.path.join(folder, number + '.srdrawing')
    write_drawing_file(path, doc, step_path=step)
    return path


def _model_read(work):
    """What a first drawing of this part needs beside its STEP: Fusion's read and the component records."""
    with open(os.path.join(work['folder'], 'occurrences.json'), encoding='utf-8') as f:
        return {'occurrences': json.load(f), 'records': work['records']}


def _first_line(e):
    text = str(e).strip()
    return text.splitlines()[0] if text else type(e).__name__


def flags(work):
    """What the editor shows the engineer: check problems, numbering problems and vault notes, one line each."""
    out = [t for t in [fix_note(work)] if t]
    out += ['%s: %s%s' % (p['component'], 'warning: ' if p.get('level') == preflight.WARN else '', p['problem'])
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


LINKED_NO_NUMBER = ('a linked part with no vault number yet. Open its own design, click SR Drawing, press Rename and save '
                    'it to the vault')


def vault_blockers(work):
    """What in the Fusion model stops Save to vault, one line each; [] when it can go: file names (ADR-090) and made
    parts with no material (ADR-201), a name or description that differs from sparkCAD's and a part number Fusion would not
    take (ADR-214)."""
    records = part_numbers.with_name_fields(work.get('records') or [])
    linked = {r.get('id') for r in records if r.get('is_linked') and part_numbers.classify(r)['blank']}
    return ['%s: %s' % (p['component'], LINKED_NO_NUMBER if p['id'] in linked else p['problem'])
            for p in preflight.name_blockers(records)] + \
        ['%s: no material%s' % (r.get('name') or '', '; set it in its own design' if r.get('is_linked') else '')
         for r in materials.missing(records)] + \
        ['%s: %s' % note for note in part_numbers.shared_notes(records)]


def fix_note(work):
    """The one line that fixes every file name and missing material SR Drawing can write itself (ADR-169, ADR-201), or
    '' when there is none."""
    records = part_numbers.with_name_fields(work.get('records') or [])
    rows = materials.ask_rows(records, naming.proposals(records))
    if not rows:
        return ''
    names, bare = any(r['rename'] for r in rows), any(r['needs_material'] for r in rows)
    return 'Click SR Drawing in Fusion again and %s in the window that opens' % (
        'approve the names and pick the materials' if names and bare else
        'approve the new names' if names else 'pick the material')


def handover_record(work):
    """The hand-over record for the vault (docs/engine/handover-schema.md), built when Save to vault is pressed.
    A drawing opened from the vault (ADR-112) has no Fusion data: it reuses the record its last save left in
    sparkCAD, for the same STEP, without that save's file list."""
    if work.get('handover'):
        step = work.get('step')
        if not step or not os.path.isfile(step):
            raise package.PackageError('the STEP opened from the vault is missing; open the drawing from the vault '
                                       'again')
        return dict({k: v for k, v in work['handover'].items() if k not in VAULT_SAVE_FIELDS},
                    model_sha256=ho.model_fingerprint(step))
    records = work.get('records') or []
    if not records:
        raise package.PackageError('this drawing has no data from Fusion; open its design in Fusion and click SR Drawing')
    blockers = vault_blockers(work)
    if blockers:
        raise package.PackageError('click SR Drawing again in Fusion and approve the names and materials (a linked '
                                   'part: in its own design). %s' % '; '.join(blockers))
    step, bom = work.get('step'), work.get('bom_json')
    if not step or not os.path.isfile(step):
        raise package.PackageError('the STEP for the vault was not written when the drawing was made; '
                                   'click SR Drawing in Fusion again')
    kids, size = [], None
    if bom and os.path.isfile(bom):
        with open(bom, encoding='utf-8') as f:
            sidecar = json.load(f)
        overrides = {r['id']: {'source': r.get('source_override') or '', 'kind': r.get('kind_override') or '',
                               'pieces': r.get('pieces') or 1, 'fastener_pn': r.get('fastener_pn') or '',
                               'finish': r.get('finish') or ''}
                     for r in records}
        kids = ho.children_from_sidecar(sidecar, overrides)
        size = ho.model_size(sidecar.get('totals'))
    return ho.build(records[0], step, files={'bom_json': bom} if bom else {}, children=kids, size=size,
                    render_mode=work.get('render_mode') or '')


VAULT_SAVE_FIELDS = ('files', 'drawing_source', 'part_type', 'shop_files', 'stamp_map')   # what each save writes again
OPEN_ROOT = 'vault-work'


def open_from_vault(client, part_number, root):
    """Open from vault (ADR-112), for an item checked out to the engineer (ADR-202). sparkCAD answers its files and
    newest hand-over record; the editable drawing (.srdrawing) and the STEP it was drawn from come down
    into <root>/<part number>/, each checked against its SHA-256. A folder already there is kept, renamed with the
    time. Writes the work record Save to vault uses. Returns {work, drawing, step,
    message}."""
    number = (part_number or '').strip().upper()
    if not part_numbers.is_vault_number(number):
        raise package.PackageError('type a vault part number, like PRT-0017')
    if client is None or not hasattr(client, 'open_item'):
        raise VaultUnavailable('no vault is set up (SR Drawing settings, vault.json)')
    held = checkout_problem(client, number, 'open it again')
    if held:
        raise vault_client.NotCheckedOut(held)
    answer = client.open_item(number)
    handover = answer['handover']
    stored = {f.get('file_name'): f for f in answer['files'] if f.get('stored', True)}
    source = handover.get('drawing_source') or next((n for n in stored if n.lower().endswith('.srdrawing')), '')
    step = next((e.get('name') for e in handover.get('files') or [] if e.get('role') == 'step'), '')
    read = handover.get('model_read')       # saved from inside an assembly's file (ADR-184)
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
    if read:
        with open(os.path.join(folder, 'occurrences.json'), 'w', encoding='utf-8') as f:
            json.dump(read['occurrences'], f)
    write_work(folder, {'records': (read or {}).get('records') or [], 'handover': handover, 'step': paths[step], 'bom_json': None, 'f3d': None,
                        'vault_item': item})
    message = 'Opened %s from sparkCAD, checked out to you. When you are done, press Save to vault, then check it in in ' \
              'sparkCAD.' % number
    return {'work': folder, 'drawing': paths[source], 'step': paths[step], 'message': message}


def save_to_vault(work, files, wanted, attachments, out_root, client, part_type=None, stamp_map=None,
                  shop_files=None, inside=()):
    """Editor's Save to vault. `inside`: the ticked parts that live only inside this file (save_inside). `files` are the editor's outputs by role (drawing_pdf, drawing_source);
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
    message = '%s is saved as work in progress.' % final['part_number']
    if result.get('kept_out'):
        message += ' It stays checked out to you.'
    pt = result.get('part_type') or {}
    if pt.get('status') == 'set' and pt.get('key') not in ('part', 'assembly'):     # the everyday types say nothing new
        message += ' Part type set in sparkCAD: %s.' % (pt.get('label') or pt.get('key'))
    elif pt.get('status') == 'refused':
        message += ' Part type not set in sparkCAD (%s); pick it on the item in sparkCAD.' % pt.get('reason')
    if result.get('kept'):
        message += ' Still in the vault from before: %s.' % ', '.join(result['kept'])
    saved, failed = save_inside(work, set(inside), client, final['part_number']) if inside else ([], [])
    if saved:
        message += ' Parts saved too: %s. Each still needs its own drawing: use From vault to start it.' % ', '.join(saved)
    if failed:
        message += ' Parts not saved: %s.' % '; '.join(failed)
    changed = [n for n in result.get('changed_parts') or [] if n not in saved]
    if changed:
        message += ' Changed since their own last save to the vault: %s. Save them too, so the vault has the parts this ' \
                   'assembly uses.' % ', '.join(changed)
    left = [n for n in result.get('unknown_children') or [] if n not in saved]
    here = [r['number'] for r in load_inside(work.get('folder') or '')['rows']]
    skipped, away = [n for n in left if n in here], [n for n in left if n not in here]
    if skipped and not failed:
        message += ' Parts not in the vault yet: %s. To save them, open Save to vault again and tick them.' % ', '.join(skipped)
    if away:
        message += ' Parts not in the vault yet: %s. Save each from its own design.' % ', '.join(away)
    return {'folder': folder, 'handover': final, 'upload': result, 'message': message + note,
            'version_note': version['message'] if version['action'] == 'warn' else ''}
