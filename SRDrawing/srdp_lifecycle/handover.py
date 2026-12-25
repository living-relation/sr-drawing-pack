"""Hand-over JSON v2, `<name>.sparkcad.json` (docs/engine/handover-schema.md).

One record per item, built when the engineer presses Save to vault in the editor. The STEP's sha256 is the item's
fingerprint (ADR-060): every other file records it in `made_from`.
"""
import hashlib
import json
import os
import re

import engine_version
from sheet2d.drawingfile import model_fingerprint
from sheet2d.meshparts import path_steps

from .part_numbers import bom_cells, classify, is_shop_hardware, is_vault_number, with_name_fields

SCHEMA = 'sparkcad-handover'
SCHEMA_VERSION = 2
SUFFIX = '.sparkcad.json'
SHA_RE = re.compile(r'^[0-9a-f]{64}$')
FILE_SCHEMA_RE = re.compile(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']*)'", re.IGNORECASE)
PROTOCOLS = (('AP242', ('AP242', 'MANAGED_MODEL_BASED_3D_ENGINEERING')),
             ('AP214', ('AUTOMOTIVE_DESIGN', 'AP214')),
             ('AP203', ('CONFIG_CONTROL_DESIGN', 'AP203')))


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(chunk), b''):
            h.update(block)
    return h.hexdigest()


def step_schema(path, head_bytes=65536):
    """The FILE_SCHEMA name in the STEP header, or None when the header has none."""
    with open(path, 'rb') as f:
        head = f.read(head_bytes).decode('latin-1')
    m = FILE_SCHEMA_RE.search(head)
    return m.group(1).strip() if m else None


def step_protocol(path):
    """'AP242', 'AP214', 'AP203', or None when the file does not say (never guessed)."""
    schema = (step_schema(path) or '').upper()
    if not schema:
        return None
    for name, marks in PROTOCOLS:
        if any(mark in schema for mark in marks):
            return name
    return None


def _direct_count(occurrences):
    """Occurrences one level under the top: paths of one step (sr-export writes 'Arm:1+Bracket:1' below)."""
    return sum(1 for p in occurrences or [] if len(path_steps(p)) == 1)


def children_from_sidecar(sidecar, overrides=None):
    """Direct children of the exported item from sr-export's bom.json, with their own quantity.

    sr-export's `quantity` counts every level; a child sub-assembly lists its own children in its own record, so
    only the first level is kept here. Made children carry their vault number and kind; bought and customer parts
    are BOM rows carrying the maker or customer number in `part_number` (ADR-064).
    `pieces` in overrides: how many equal screws one component holds (fusion_read.pieces).
    """
    overrides = overrides or {}
    out = []
    for comp in sidecar.get('components') or []:
        qty = _direct_count(comp.get('occurrences'))
        if qty < 1:
            continue
        o = overrides.get(comp.get('id')) or {}
        rec = {'name': comp.get('name'), 'part_number': comp.get('part_number'), 'is_root': False,
               'description': comp.get('description') or '',
               'has_children': bool(comp.get('is_assembly')),
               'kind_override': o.get('kind') or '', 'fastener_pn': o.get('fastener_pn') or '',
               'finish': o.get('finish') or '', 'material': comp.get('material') or ''}
        rec = with_name_fields([rec])[0]
        c = classify(rec)
        number = '' if c['blank'] else (rec.get('part_number') or '').strip()
        row = {'part_number': number, 'qty': qty * (o.get('pieces') or 1), 'source': c['source'], 'kind': c['kind'],
               'description': rec.get('description') or ''}
        if c['source'] == 'bought' and is_shop_hardware(rec):       # as on the drawing's BOM (ADR-201)
            cells = bom_cells(rec)
            row.update(hardware=True, part_number=number or cells['pn'], description=cells['desc'] or row['description'])
        size = model_size(comp.get('physical')) if c['source'] == 'made' else None
        out.append(dict(row, model_size=size) if size else row)
    return out


def use_typed_numbers(record, typed, beside=None):
    """The maker's number an engineer typed over Fusion's on the drawing goes in the record too, so sparkCAD's purchased
    list says what the BOM says (ADR-307). `typed` is {Fusion's number: the typed one}. Fusion's stays beside it in
    `fusion_number`, so a later save, also of a drawing opened from the vault, can put it back.

    `beside` is {part number: the maker's number typed for a part that has a number of its own}, a screw for example. Every
    child says it in `mfr`, '' when nothing is typed, so sparkCAD sees one that was added, changed or taken off (ADR-318)."""
    for child in record.get('children') or [] if beside is not None else []:
        child['mfr'] = beside.get(child.get('part_number') or '', '')
    rows = [(k, 'part_number') for k in record.get('children') or [] if k.get('source') == 'bought']
    rows += [(p, 'number') for p in record.get('purchased') or []]
    for row, key in rows:
        own = row.pop('fusion_number', None) or row.get(key) or ''
        row[key] = typed.get(own, own)
        if row[key] != own:
            row['fusion_number'] = own


def model_size(physical):
    """What Fusion measures on a model, {volume_mm3, area_mm2, center_mm}, or None. The assembly's record carries each made
    part's and the part's own record carries its own, so sparkCAD sees when the two are not the same model (ADR-202).
    Fusion's version number cannot tell: it goes up on every save."""
    p = physical or {}
    center = p.get('center_of_mass_mm')
    if not p.get('volume_mm3') or not p.get('area_mm2') or not center:
        return None
    return {'volume_mm3': p['volume_mm3'], 'area_mm2': p['area_mm2'], 'center_mm': list(center)}


def _file_entry(role, path, made_from):
    entry = {'role': role, 'name': os.path.basename(path), 'sha256': sha256_file(path), 'made_from': made_from}
    if role in ('step', 'step_ap242'):
        entry['protocol'] = step_protocol(path)
    return entry


def build(item, step_path, files=None, children=None, render_mode='', rev='', drawing_source=None, size=None,
          purchased=None, facts=None):
    """The hand-over record for one item. `item` is a component record (part_numbers module docstring); `files`
    maps role -> path for the files beside the STEP. A missing vault number makes the record a draft, which Save
    to vault refuses (ADR-058)."""
    c = classify(item)
    number = '' if c['blank'] else (item.get('part_number') or '').strip()
    fp = sha256_file(step_path)
    entries = [_file_entry('step', step_path, None)]
    for role, path in (files or {}).items():
        if path:
            entries.append(_file_entry(role, path, fp))
    kids = list(children or [])
    reasons = []
    if not is_vault_number(number):
        reasons.append('item has no vault part number')
    if any(k.get('source') == 'made' and not is_vault_number(k.get('part_number')) for k in kids):
        reasons.append('a made child has no vault part number')
    out = {
        'schema': SCHEMA,
        'schema_version': SCHEMA_VERSION,
        'engine_version': engine_version.read(),     # ADR-115: extra key only; schema_version stays 2
        'kind': c['kind'],
        'part_number': number,
        'description': (item.get('description') or '').strip(),
        'rev': rev or '',
        'status': 'draft' if reasons else 'ready',
        'draft_reasons': reasons,
        'render_mode': render_mode or '',
        'step_sha256': fp,
        'model_sha256': model_fingerprint(step_path),     # ADR-200: extra key, like engine_version
        'step_protocol': step_protocol(step_path),
        'files': entries,
        'children': kids,
        'drawing_source': drawing_source,
        **{k: item[k] for k in ('fusion_file', 'fusion_file_confirmed', 'fusion_file_replaces',     # ADR-203, ADR-325: which
                                 'fusion_version', 'fusion_unsaved') if item.get(k)},     # Fusion file; ADR-303: its version
    }
    if size:
        out['model_size'] = size
    if purchased is not None:
        # ADR-232: the parts counted as purchased only because of their number, for the approver to see. An extra key.
        out['purchased'] = [{'name': p.get('name') or '', 'number': p.get('number') or ''} for p in purchased]
    material = '' if item.get('material_soft') else (item.get('material') or '').strip()
    if c['kind'] == 'PRT' and c['source'] == 'made':
        # ADR-224: extra key; sparkCAD's Data Card shows it and may change it. '' when nobody chose one: it wipes nothing
        # there, and says that the material is known to be blank (ADR-318).
        out['material'] = material
        out.update(facts or {})
    return out


def model_facts(read):
    """{'threads', 'flat'}: what Fusion says about a made part that its STEP cannot say (ADR-319). `read` is the design's
    occurrences.json. A key is left out when it could not be read: that is unknown, never "none"."""
    out, taps, metal = {}, read.get('tapped') or {}, read.get('sheet_metal')
    if 'studs' in taps and not taps.get('missed') and not taps.get('studs_missed'):
        found = {}
        for inside, rows in ((True, taps['holes']), (False, taps['studs'])):
            for t in rows:
                size = t['designation'] + ('-' + t['class'] if t.get('class') else '') + (' LH' if t.get('left') else '')
                depth = None if t.get('length') is None else round(float(t['length']), 3)
                key = (size, round(float(t['dia']), 3), inside, depth)
                found[key] = found.get(key, 0) + 1
        out['threads'] = [{'size': s, 'dia_mm': d, 'internal': i, 'depth_mm': deep, 'qty': n}
                          for (s, d, i, deep), n in sorted(found.items(), key=lambda kv: (kv[0][:3], kv[0][3] or 0.0))]
    if metal:
        out['flat'] = {'k': metal['k'], 'radius_mm': metal['radius'], 'thickness_mm': metal['thickness']}
    return out


def validate(h):
    """Problems with a record (empty list = fine). Used before writing and before upload."""
    probs = []
    for key in ('schema', 'schema_version', 'kind', 'part_number', 'description', 'rev', 'status', 'step_sha256',
                'files', 'children', 'drawing_source'):
        if key not in h:
            probs.append('missing ' + key)
    if h.get('schema') != SCHEMA or h.get('schema_version') != SCHEMA_VERSION:
        probs.append('not a %s v%d record' % (SCHEMA, SCHEMA_VERSION))
    if not SHA_RE.match(h.get('step_sha256') or ''):
        probs.append('step_sha256 is not a sha256')
    for f in h.get('files') or []:
        if not f.get('role') or not f.get('name') or not SHA_RE.match(f.get('sha256') or ''):
            probs.append('file %s is incomplete' % (f.get('name') or '?'))
        elif f['role'] != 'step' and f.get('made_from') != h.get('step_sha256'):
            probs.append('file %s was made from another model' % f['name'])
    for k in h.get('children') or []:
        if not isinstance(k.get('qty'), int) or k['qty'] < 1:
            probs.append('child %s has a bad qty' % (k.get('part_number') or '?'))
        if k.get('source') not in ('made', 'bought', 'customer'):
            probs.append('child %s has no source' % (k.get('part_number') or '?'))
    return probs


def write(h, folder, base_name):
    """Atomic write of <base_name>.sparkcad.json in folder. Returns the path."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, base_name + SUFFIX)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(h, f, indent=1, ensure_ascii=False)
        f.write('\n')
    os.replace(tmp, path)
    return path


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)
