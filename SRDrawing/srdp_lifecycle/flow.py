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
STEP back from sparkCAD into a work folder that Save to vault saves from. An item that is not checked out to the engineer
opens view only (ADR-303). Neither starts a change nor checks an item out: the engineer does that in sparkCAD first (ADR-202).
"""
import copy
import datetime
import glob
import json
import os
import re
import shutil
import tempfile

from . import handover as ho
from . import checkout, existing, looks, materials, naming, one_name, package, part_numbers, preflight, stepcopy, twins, vault_client
from .vault_client import VaultError, VaultUnavailable, sha256_file

NOT_GIVEN = 'this sparkCAD never gave out %s; '
OTHERS = '%s is the number of the file "%s", so this part gets %s and a description of its own. If it is meant to be that very part, delete it here and ' \
         'insert that file'
COPY_OF = '%s belongs to another file and this one is a copy, so it is a new part now: %s'
LINKED_PROBLEM = 'linked component: open its own design to number it'
UNSAFE_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WORK_FILE = 'srdrawing-work.json'
WORK_VERSION = 1


def auto_part_numbers(records, client, user, write_numbers=None, design_id='', used=None, foreign=()):
    """Step 2. Take vault numbers for every made component without one. write_numbers puts them into Fusion; without it
    the caller does that later, part by part (drawing_job).

    Never raises for vault trouble: with no vault, a failed login or a short answer nothing is written and the
    reason comes back in 'vault_note', for the editor to show (with any numbers already taken for earlier kinds,
    refusal_note). Linked components use up no number. A part of the Fusion file `design_id` that was given a number
    before gets the same one again, whether or not the design was saved with it (ADR-207). An old number in a part's
    name is told to the vault as that part's old number (ADR-217). foreign: numbers this vault never gave out (ADR-325)."""
    rows = part_numbers.plan(records)
    problems = [(r['name'], (NOT_GIVEN % r['not_given'] if r.get('not_given') else '') + LINKED_PROBLEM)
                for r in rows if r.get('is_linked')]
    rows = [r for r in rows if not r.get('is_linked')]
    if not rows:
        return {'numbers': {}, 'problems': problems, 'vault_note': ''}
    in_use = {r.get('part_number') for r in records}
    given = {cid: n for cid, n in existing.numbers(design_id).items() if n not in foreign}
    numbers = {r['id']: given[r['id']] for r in rows
               if part_numbers.kind_of_number(given.get(r['id'])) == r['kind'] and given[r['id']] not in in_use}
    named = rows
    rows = [r for r in rows if r['id'] not in numbers]
    try:
        taken = part_numbers.request_numbers(rows, client, user, used) if rows else {}
    except VaultError as e:
        existing.keep_numbers(design_id, getattr(e, 'taken', None))
        return {'numbers': {}, 'problems': problems, 'vault_note': refusal_note(e, rows, kept=bool(design_id))}
    existing.keep_numbers(design_id, taken)
    numbers.update(taken)
    note_old_numbers(client, named, numbers)
    problems += list(write_numbers(numbers) or []) if write_numbers else []
    return {'numbers': numbers, 'problems': problems, 'vault_note': ''}


def note_old_numbers(client, rows, numbers):
    """A part named by an old number of ours ("FH-201") keeps that number in sparkCAD as an old number when it takes its
    vault number, so a search for it still finds the part (ADR-217). Told again on every click until Fusion holds the
    new number; the vault keeps one copy. Never stops the drawing: [old numbers noted]."""
    note = getattr(client, 'note_old_number', None)
    told = []
    for r in rows:
        old = (r.get('part_number') or '').strip()
        if note and r.get('number_from_name') and old and not part_numbers.is_vault_number(old) and numbers.get(r['id']):
            if note(numbers[r['id']], old):
                told.append(old)
    return told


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
    P10a, ADR-110). A part's shop files follow in a step of their own (drawing_job, ADR-311). The editor runs outside Fusion, so all are
    written here, after the read, into the work folder, from the same design at the same moment. The views never use
    them. A failure is flagged and the drawing is still made; Save to vault waits (f3d_blockers)."""
    name = base_name(records[0])
    folder = os.path.join(work, 'vault-inputs')
    os.makedirs(folder, exist_ok=True)
    out = {'step': None, 'bom_json': None, 'f3d': None, 'f3d_problem': '', 'problems': []}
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
            out['f3d_problem'] = _first_line(e)
            out['problems'].append('The F3D of the model was not written (%s). sparkCAD needs it: click Rebuild' % out['f3d_problem'])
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


NOT_DRAWN = 'not_drawn'         # a drawing's property: nobody has made it yet


_OTHER_MODELS = set()       # (this model's SHA-256, the released one's): compared in this session, not the same


def released_model(work, client):
    """What sparkCAD released last for this item, against the model in `work`: {'rev', 'same', 'step', 'sha256'}, or
    None when nothing is released or it could not be asked (sparkCAD checks again at Submit).
    'step' is the released file. 'renamed': the model is the same and only the part's own description changed, so a new STEP goes along
    (every file has the new words, ADR-339), but the change is still one of words. sparkCAD knows a model by its STEP file's bytes, and Fusion writes the time into every
    export: a save of the same model sends the released file again, so a drawing-only change keeps its letter (ADR-191). A model that only has other
    colors, or a cut that was taken back, is the same one too ('colors': the vault keeps the released ones, ADR-342).
    The released file of another model is only compared with, and does not stay on this PC (ADR-338)."""
    from sheet2d.drawingfile import same_model
    from vieweng.shapeprint import same_shape
    step, number = work.get('step'), item_number(work)
    if not number or not step or not os.path.isfile(step) or not hasattr(client, 'released_model'):
        return None
    try:
        got = client.released_model(number)
        if not got or not got.get('sha256'):
            return None
        mine = sha256_file(step)
        out = {'rev': got['rev'], 'sha256': got['sha256'], 'same': mine == got['sha256'], 'step': step}
        if not out['same'] and (mine, got['sha256']) not in _OTHER_MODELS:
            kept = os.path.join(work['folder'], 'released')
            path = os.path.join(kept, got['sha256'][:16], number + '.step')
            if not os.path.isfile(path) or sha256_file(path) != got['sha256']:
                client.download(got['path'], path)
            if sha256_file(path) == got['sha256'] and same_model(step, path):
                out.update(same=True, step=path)
                copy = stepcopy.ap242_path(step)
                if os.path.isfile(copy) and os.path.getmtime(copy) >= os.path.getmtime(step):
                    shutil.copyfile(copy, stepcopy.ap242_path(path))      # the same model: not made a second time
            elif sha256_file(path) == got['sha256'] and same_shape(step, path):
                out.update(same=True, step=path, colors=True)
            elif sha256_file(path) == got['sha256'] and (same_model(step, path, number) or same_shape(step, path, number)):
                out.update(renamed=True, step=path)
            else:
                shutil.rmtree(kept, ignore_errors=True)
                _OTHER_MODELS.add((mine, got['sha256']))        # not fetched again to hear the same
        return out
    except (VaultError, OSError):
        return None


def released_drawing(work, client):
    """The drawing sparkCAD released last (a DrawingDocument), or None when it holds no editable one of this item. Raises
    VaultError when it cannot be read. It is only compared with: the file does not stay on this PC (ADR-338)."""
    from sheet2d.drawingfile import read_drawing_file
    from sheet2d.model import DrawingDocument
    from sheet2d.modelrule import settle
    got = client.released_drawing(item_number(work)) if hasattr(client, 'released_drawing') else None
    if not got:
        return None
    folder = tempfile.mkdtemp(prefix=looks.PREFIXES[1])
    path = os.path.join(folder, item_number(work) + '.srdrawing')
    try:
        client.download(got['path'], path)
        doc = DrawingDocument.from_dict(read_drawing_file(path, register=False)['document'])
        settle(doc)
        return doc
    except (OSError, ValueError) as e:
        raise VaultError('the released drawing could not be read (%s)' % _first_line(e))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def next_rev(work, client, was, typed_numbers=None, typed_beside=None):
    """sparkCAD's word on the rev of this change (ADR-318; vault_client.next_rev), or None when it cannot be asked or does
    not know the question yet. It compares the record a save would send now: model, material, the BOM's part numbers
    and quantities. The question says that the drawing itself is as released, so the answer is about those only; the editor adds
    what changed on the drawing (ADR-319). `was` is released_model's answer: an unchanged model goes with the released file, as in a save."""
    if not item_number(work) or not hasattr(client, 'next_rev'):
        return None
    from sheet2d.drawingdiff import CLERICAL
    if was and was['same']:         # with new words the new STEP goes along, so sparkCAD is asked about that one and its word counts (ADR-339)
        work = dict(work, step=was['step'])
    try:
        record = copy.deepcopy(handover_record(work, finished=False))
        ho.use_typed_numbers(record, typed_numbers or {}, typed_beside)
        record['letter_reason'] = CLERICAL
        if (was or {}).get('renamed'):
            twins.with_shape(record, work['step'])      # new words, maybe new colors too: sparkCAD goes by the shape
        answer = client.next_rev(record)
    except (VaultError, package.PackageError, OSError):
        return None
    return answer if (answer or {}).get('drawingLetter') else None


def _first_line(e):
    text = str(e).strip()
    return text.splitlines()[0] if text else type(e).__name__


def flags(work, listed=()):
    """What the editor shows the engineer: check problems, numbering problems and vault notes, one line each. listed: ids of
    the parts whose missing number the drawing's own BOM check already says (ADR-246)."""
    out = [t for t in [fix_note(work)] if t]
    checks = work.get('checks') or []
    records = part_numbers.with_name_fields(work.get('records') or [])
    if sum(p['problem'] == preflight.NO_DESCRIPTION for p in checks) > 1:        # many parts: one line, not one each
        out += no_description_blockers(records)
        checks = [p for p in checks if p['problem'] != preflight.NO_DESCRIPTION]
    out += ['%s: %s%s' % (p['component'], 'warning: ' if p.get('level') == preflight.WARN else '', p['problem'])
           for p in checks if not (p['problem'] in preflight.NO_NUMBER and p.get('id') in listed)]
    out += [n for n in [bought_file_note(records)] if n]
    out += [p if isinstance(p, str) else '%s: %s' % tuple(p) for p in work.get('number_problems') or []]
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


NO_NUMBER = ('Every part needs a Spark part number or its maker\'s part number. A part Spark makes: open its own design, '
             'click SR Drawing and save it to the vault. A bought part: type its maker\'s number in Fusion\'s Part Number')


def no_number_blockers(bare):
    """One line that names every part with no part number, all of them (Daniel 2026-12-23, ADR-226): no part goes to the
    vault, or onto a parts list, without one."""
    if not bare:
        return []
    names = list(dict.fromkeys((r.get('name') or r.get('fusion_name') or 'a part with no description') + _same_as_name(r) for r in bare))
    return ['%d part%s no part number: %s. %s' % (len(names), ' has' if len(names) == 1 else 's have', ', '.join(names),
                                                 NO_NUMBER)]


def no_description_blockers(records):
    """One line that names the parts whose Description property is blank, by the file to open (Daniel 2026-12-24,
    ADR-296): "We shouldn't allow parts to have no description". A description in the file name does not fill it."""
    bare = [r for r in records if preflight.no_description(r)]
    if not bare:
        return []
    names = list(dict.fromkeys(r.get('file_name') or r.get('name') or r.get('fusion_name') or 'a part with no name' for r in bare))
    return ['%d part%s no description: %s. %s' % (len(names), ' has' if len(names) == 1 else 's have', ', '.join(names),
                                                 NO_DESCRIPTION)]


NO_DESCRIPTION = ('Open that part\'s own file in Fusion and type what it is in Description (right-click the part at the top of '
                  'the Browser, Properties)')


def bought_file_note(records):
    """The one Checks line about bought parts' file names, '' when all are good (ADR-296). It never stops a save."""
    rows = preflight.bought_files(records)
    if not rows:
        return ''
    return 'warning: %d bought part%s a file name without the maker\'s number or a description: %s%s. Rename the file in the ' \
           'Fusion hub' % (len(rows), ' has' if len(rows) == 1 else 's have',
                           ', '.join('%s (lacks %s)' % row for row in rows[:NAMED]),
                           ' and %d more' % (len(rows) - NAMED) if len(rows) > NAMED else '')


def _same_as_name(rec):
    """Why a part with something typed in Part Number is still on the list: it is the file's name again (ADR-291)."""
    number = (rec.get('part_number') or '').strip()
    return ' (its Part Number only repeats its name; if that is the maker\'s number, add what the part is to the name)' \
        if re.search(r'\d', number) and part_numbers.same_as_name(number, rec.get('fusion_name') or rec.get('name')) else ''


HYBRID = 2                      # Fusion's DesignIntentTypes: 0 Part, 1 Assembly, 2 Hybrid
NAMED = 5                       # parts named in one line; the count says the rest


def mixed(records):
    """The parts that have a solid of their own and also hold other parts (ADR-316): neither a part nor an assembly, so a
    parts list leaves out one or the other. SR Fastener hardware in a plate is fine, and so is a bought part."""
    out = []
    for rec in records or []:
        if not (rec.get('solids') and rec.get('holds_parts')) or rec.get('fastener_pn'):
            continue
        source = part_numbers.classify(part_numbers.with_name_fields([rec])[0])
        if rec.get('is_root') or source['source'] == 'made' or source['blank']:
            out.append(rec)
    return out


def named(names):
    """The first few names in one line, and how many more there are."""
    return ', '.join(names[:NAMED]) + (' and %d more' % (len(names) - NAMED) if len(names) > NAMED else '')


def _mixed_line(rec):
    many = rec['solids'] > 1
    return ('%s: it has %s of its own and also holds other parts (%s), so a parts list would count it wrong. Put %s in a '
            'component of %s own%s' % (
                rec.get('name') or rec.get('fusion_name') or 'This design', '%d solids' % rec['solids'] if many else 'a solid',
                named(rec['holds_parts']), 'those solids' if many else 'that solid', 'their' if many else 'its',
                ': click SR Drawing and answer Yes' if rec.get('is_root') or rec.get('in_file')
                else ', in its own Fusion file, and save that file'))


def built_blockers(records):
    """What in the way the Fusion file is built stops Save to vault (ADR-213, Daniel 2026-12-22), one line each: every
    part and sub-assembly is a Fusion file of its own, linked in (SR Fastener hardware excepted); a Hybrid design holds
    one part only; no configurations; no part with a solid of its own beside the parts in it (ADR-316); the newest version of
    its file (ADR-303); the Fusion preferences sparkCAD needs are in place."""
    if not records:
        return []
    root, out = records[0], []
    out += ['Fusion preference not in place: %s. Set it in Fusion, then click Rebuild' % line
            for line in root.get('settings_missing') or []]
    if (root.get('fusion_newest') or 0) > (root.get('fusion_version') or 0):
        out.append(checkout.older(root.get('name') or 'this design', root.get('fusion_version') or 0, root['fusion_newest']))
    if root.get('configured'):
        out.append('%s: this file has configurations. The vault takes one design per file: save each configuration '
                   'as a Fusion file of its own' % (root.get('name') or ''))
    if root.get('design_type') == HYBRID and root.get('has_children'):
        out.append('%s: this is a Hybrid design that holds components. Change it to an Assembly design in Fusion and '
                   'link each part in from its own file' % (root.get('name') or ''))
    inside = [r for r in records[1:] if r.get('in_file') and not r.get('fastener_pn')]
    if inside:
        names = [r.get('name') or r.get('fusion_name') or '' for r in inside]
        out.append('%d part%s only inside this file: %s. Every part and sub-assembly must be a Fusion file of its '
                   'own, linked into this one (SR Fastener hardware excepted)'
                   % (len(inside), ' lives' if len(inside) == 1 else 's live', named(names)))
    return out + [_mixed_line(r) for r in mixed(records)]


def vault_blockers(work):
    """What in the Fusion model stops Save to vault, one line each; [] when it can go: how the file is built
    (built_blockers, ADR-213), a blank Description (ADR-296), file names (ADR-090), made parts with no material (ADR-201), a part number Fusion would
    not take (ADR-216), one of our numbers on two parts (ADR-310) and a model without its F3D (ADR-260). What was typed on sparkCAD's Data Card never stops it: the
    file's own values win."""
    records = part_numbers.with_name_fields(work.get('records') or [])
    bare = part_numbers.unnumbered(records)
    listed = {r.get('id') for r in bare}        # named once, in the one line about numbers
    return built_blockers(records) + no_number_blockers(bare) + no_description_blockers(records) + \
        ['%s: %s' % (p['component'], p['problem']) for p in preflight.name_blockers(records) if p['id'] not in listed] + \
        ['%s: no material%s' % (r.get('name') or '', '; set it in its own design' if r.get('is_linked') else '')
         for r in materials.missing(records)] + \
        ['%s: %s' % note for note in part_numbers.shared_notes(records)] + list(work.get('not_kept') or []) + \
        ['%s: %s' % (number, text) for number, text, level in preflight.clashes(records) if level == preflight.BLOCK] + \
        f3d_blockers(work) + no_file_blockers(records)


def no_file_blockers(records):
    """A numbered design whose file Fusion's cloud did not know yet when it was read: sparkCAD must know which file a
    number belongs to (ADR-325)."""
    late = [r for r in records[:1] if r.get('fusion_file') == '' and part_numbers.is_vault_number(r.get('part_number'))]
    return ['Fusion was still saving this design in its cloud when it was read. Click SR Drawing again, then Save to vault'
            for _r in late]


def f3d_blockers(work):
    """The model goes to the vault as STEP and F3D, always both (ADR-260). A drawing opened from the vault carries no new
    model. An assembly with linked parts is only noted: Fusion may refuse its archive, and sparkCAD asks for it at Submit."""
    if work.get('handover') or any(r.get('is_linked') for r in work.get('records') or []):
        return []
    lost = work.get('f3d') and not os.path.isfile(work['f3d'])
    why = work.get('f3d_problem') or ('the file is gone' if lost else '')
    return ['The F3D of the model was not written (%s). Click Rebuild' % why] if why else []


def fix_note(work):
    """The one line that fixes every file name and missing material SR Drawing can write itself (ADR-169, ADR-201), or
    '' when there is none."""
    records = part_numbers.with_name_fields(work.get('records') or [])
    rows = [r for r in materials.ask_rows(records, naming.proposals(records)) if r['stops']]
    if not rows:
        return ''
    names, bare = any(r['rename'] for r in rows), any(r['needs_material'] for r in rows)
    return 'Click SR Drawing in Fusion again and %s in the window that opens' % (
        'approve the file names and pick the materials' if names and bare else
        'approve the new file names' if any(r.get('misnamed') for r in rows) else 'approve the descriptions' if names else 'pick the material' if bare else 'approve sparkCAD\'s material')


def handover_record(work, finished=True):
    """The hand-over record for the vault (docs/engine/handover-schema.md), built when Save to vault is pressed.
    A drawing opened from the vault (ADR-112) has no Fusion data: it reuses the record its last save left in
    sparkCAD, for the same STEP, without that save's file list. finished=False: a question about the rev, not a save, so
    what still stops a save does not matter."""
    if work.get('handover'):
        step = work.get('step')
        if not step or not os.path.isfile(step):
            raise package.PackageError('the STEP opened from the vault is missing; open the drawing from the vault '
                                       'again')
        return dict({k: v for k, v in work['handover'].items() if k not in VAULT_SAVE_FIELDS},
                    model_sha256=ho.model_fingerprint(step))
    records = work.get('records') or []
    if not records:
        raise package.PackageError('this drawing has no data from Fusion; open its design in Fusion, then click Rebuild')
    blockers = vault_blockers(work) if finished else []
    if blockers:
        raise package.PackageError('fix this in Fusion, then click SR Drawing again and approve the file names and '
                                   'materials if it asks (a linked part: in its own design). %s' % '; '.join(blockers))
    step, bom = work.get('step'), work.get('bom_json')
    if not step or not os.path.isfile(step):
        raise package.PackageError('the STEP for the vault was not written when the drawing was made; '
                                   'click Rebuild')
    kids, size = [], None
    if bom and os.path.isfile(bom):
        with open(bom, encoding='utf-8') as f:
            sidecar = json.load(f)
        overrides = {r['id']: {'kind': r.get('kind_override') or '',
                               'pieces': r.get('pieces') or 1, 'fastener_pn': r.get('fastener_pn') or '',
                               'finish': r.get('finish') or ''}
                     for r in records}
        kids = ho.children_from_sidecar(sidecar, overrides)
        size = ho.model_size(sidecar.get('totals'))
    return ho.build(records[0], step, files={'bom_json': bom} if bom else {}, children=kids, size=size,
                    render_mode=work.get('render_mode') or '', purchased=part_numbers.counted_as_bought(records),
                    facts=_model_facts(work))


def _model_facts(work):
    try:
        with open(os.path.join(work['folder'], 'occurrences.json'), encoding='utf-8') as f:
            return ho.model_facts(json.load(f))
    except (OSError, ValueError, KeyError):
        return {}


VAULT_SAVE_FIELDS = ('files', 'drawing_source', 'part_type', 'shop_files', 'stamp_map', 'letter_reason', 'letter_words')   # what each save writes again
OPEN_ROOT = 'vault-work'
VIEW_ONLY = 'view_only'         # a drawing's property: opened without a check-out, so it never goes to the vault (ADR-303)


def is_released(seen):
    """True for a drawing opened view only that is a released rev, not saved work."""
    return bool(seen) and seen.get('which') == 'released' and bool(seen.get('rev'))


def ask_vault(client, part_number):
    """Open from vault, first half: sparkCAD's answer for the item, with 'view_only' in it. {} when it is checked out to the
    engineer: they get their saved work, to change (ADR-202). Else it can only be looked at (ADR-303), at the one version
    sparkCAD shows this engineer (ADR-338); view_only then says what is open and who has it. Checks nothing out."""
    number = (part_number or '').strip().upper()
    if not part_numbers.is_vault_number(number):
        raise package.PackageError('type a vault part number, like PRT-0017')
    if client is None or not hasattr(client, 'open_item'):
        raise VaultUnavailable('no vault is set up (SR Drawing settings, vault.json)')
    held = checkout_problem(client, number, 'open it again')
    if not held:
        return dict(client.open_item(number), number=number, view_only={})
    answer = client.view_item(number) if hasattr(client, 'view_item') else None
    if answer is None:                          # a sparkCAD that cannot show an item without a check-out yet
        raise vault_client.NotCheckedOut(held)
    seen = {'number': number, 'which': answer.get('which') or 'released', 'rev': answer.get('rev') or '',
            'held_by': answer.get('heldBy') or '', 'change_open': bool(answer.get('changeOpen'))}
    return dict(answer, number=number, view_only=seen)


def model_wanted(answer):
    """What Fusion must open for this item: {'number', 'file': Fusion's file id, 'version', 'unsaved', 'view_only': '' or
    why it is only for looking at}. The model is the engineers' own Fusion file, at the version the vault's copy was read
    from; the vault's F3D of an assembly with linked parts cannot be opened again (ADR-303)."""
    record, number = answer['handover'], answer['number']
    if not record.get('fusion_file'):
        raise VaultError('sparkCAD does not know which Fusion file %s was saved from, so the model cannot be opened from '
                         'here. Open it from Fusion\'s own file panel' % number)
    seen = answer['view_only']
    return {'number': number, 'file': record['fusion_file'], 'version': record.get('fusion_version') or 0,
            'unsaved': bool(record.get('fusion_unsaved')), 'view_only': checkout.look_only(seen) if seen else ''}


def _in_vault(folder, known):
    """True when every drawing in a work folder of Open from vault is one the vault has: as it came down, or in `known`."""
    came = {f.get('sha256') for f in (load_work(folder).get('handover') or {}).get('files') or []} | known
    drawings = [n for n in os.listdir(folder) if n.lower().endswith('.srdrawing')]
    return bool(drawings) and all(sha256_file(os.path.join(folder, n)) in came for n in drawings)


def _drop_old_copies(root, known):
    """The copies an earlier Open from vault left, renamed with the time (ADR-338): one the vault has goes, so no old rev stays on
    this PC; one with changes never saved to the vault is the engineer's work and stays."""
    for folder in glob.glob(os.path.join(glob.escape(root), '*.old-*')):
        try:
            gone = _in_vault(folder, known)
        except (OSError, ValueError, AttributeError):
            continue                # not readable: kept
        if gone:
            shutil.rmtree(folder, ignore_errors=True)


def open_from_vault(client, part_number, root, answer=None):
    """Open from vault (ADR-112), the drawing. sparkCAD answers the item's files and hand-over record (ask_vault, or
    `answer` when it was asked already); the editable drawing (.srdrawing) and the STEP it was drawn from come down, each
    checked against its SHA-256: into <root>/<part number>/ to change (a folder already there is renamed with the
    time, and stays only with changes the vault does not have), into a temporary folder to look at. Writes the work record Save to vault uses. Returns {work, drawing, step,
    message, view_only}."""
    answer = answer or ask_vault(client, part_number)
    number, handover, seen = answer['number'], answer['handover'], answer['view_only']
    stored = {f.get('file_name'): f for f in answer['files'] if f.get('stored', True)}
    source = handover.get('drawing_source') or next((n for n in stored if n.lower().endswith('.srdrawing')), '')
    step = next((e.get('name') for e in handover.get('files') or [] if e.get('role') == 'step'), '')
    read = handover.get('model_read')       # saved from inside an assembly's file (ADR-184)
    missing = [what for n, what in ((source, 'its editable drawing (.srdrawing)'), (step, 'its STEP'))
               if not n or n not in stored]
    if missing:
        raise VaultError('%s in sparkCAD is missing %s; open its design in Fusion and click SR Drawing'
                         % (number, ' and '.join(missing)))
    if seen:
        folder = looks.new()
    else:
        folder = os.path.join(root, number)
        last = existing.local(number, None)[0] or {}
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
    if not seen:
        _drop_old_copies(root, {last.get('vault_sha256'), stored[source].get('sha256')} - {None})
    message = checkout.look_only(seen) if seen else \
        'Opened %s from sparkCAD, checked out to you. When you are done, press Save to vault, then check it in in ' \
        'sparkCAD.' % number
    return {'work': folder, 'drawing': paths[source], 'step': paths[step], 'message': message, 'view_only': seen}


def save_to_vault(work, files, wanted, attachments, out_root, client, part_type=None, stamp_map=None,
                  shop_files=None, typed_numbers=None, typed_beside=None, letter=None):
    """Editor's Save to vault. `files` are the editor's outputs by role (drawing_pdf, drawing_source);
    `attachments` the part's cut file by role, as Fusion wrote it (shopfiles, ADR-311); `part_type` the item's Part type key
    (sparkCAD's list, ADR-109) and `shop_files` whether one goes along, both sent in the hand-over record. Builds the package folder, then uploads it through the
    vault client. With no vault, or no upload call yet, the package folder is kept and the reason returned."""
    record = copy.deepcopy(handover_record(work))
    ho.use_typed_numbers(record, typed_numbers or {}, typed_beside)
    record.update(letter or {})
    twin = twins.duplicate(record, work['step'], client) if client is not None else ''
    if twin:
        raise package.PackageError(twin)
    twins.with_shape(record, work['step'])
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
    first = (work.get('records') or [{}])[0]
    sent = {r: p for r, p in all_files.items() if p and (r in wanted or r not in package.CHECKLIST_ROLES)}
    words, wrong = one_name.look(record, sent, first.get('id') or '')
    if wrong:           # ADR-339: one part number and description in every file, or nothing goes
        raise package.PackageError('%s. Open Save to vault again, check the part number and description in the window, then save' % '; '.join(wrong))
    folder, final = package.build_package(out_root, record, all_files, list(wanted), words)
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
    changed = result.get('changed_parts') or []
    if changed:
        message += ' Changed since their own last save to the vault: %s. Save them too, so the vault has the parts this ' \
                   'assembly uses.' % ', '.join(changed)
    away = result.get('unknown_children') or []
    if away:
        message += ' Parts not in the vault yet: %s. Save each from its own design.' % ', '.join(away)
    return {'folder': folder, 'handover': final, 'upload': result, 'message': message + note,
            'version_note': version['message'] if version['action'] == 'warn' else ''}
