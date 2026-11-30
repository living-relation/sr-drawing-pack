"""What each lifecycle button does, step by step. Fusion work comes in as plain functions (lifecycle_fusion), so the
whole flow runs in tests without Fusion.
"""
import json
import os
import re

from . import handover as ho
from . import package, part_numbers, preflight
from .vault_client import VaultUnavailable

LINKED_PROBLEM = 'linked component: open its own design and get its number there'
UNSAFE_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def get_part_numbers(records, client, user, write_numbers):
    """Step 2. Reserve numbers for every made component with a blank number and write them into Fusion.

    Linked components cannot be changed from the parent design: they are reported and use up no number. Raises
    VaultUnavailable / VaultError before anything is written when the vault cannot give every number."""
    rows = part_numbers.plan(records)
    problems = [(r['name'], LINKED_PROBLEM) for r in rows if r.get('is_linked')]
    rows = [r for r in rows if not r.get('is_linked')]
    numbers = part_numbers.request_numbers(rows, client, user) if rows else {}
    if numbers:
        problems += list(write_numbers(numbers) or [])
    return {'numbers': numbers, 'problems': problems}


def base_name(item):
    """File base name: the vault number, else the design name made safe for a file name."""
    number = (item.get('part_number') or '').strip()
    if part_numbers.is_vault_number(number):
        return number
    return UNSAFE_RE.sub('_', item.get('name') or 'design').strip(' .') or 'design'


def make_drawing(records, out_root, export_step, write_sidecar, render_mode=''):
    """Step 3, add-in side: pre-flight list, STEP + sr-export bom.json, fingerprint, hand-over JSON.

    `export_step(path)` and `write_sidecar(step_path)` are the Fusion calls (both return the path they wrote).
    The views are drawn by the engine from these files; the drawing file (.srdrawing) is the engine's."""
    item = records[0]
    problems = preflight.check(records)
    name = base_name(item)
    folder = os.path.join(out_root, name)
    os.makedirs(folder, exist_ok=True)
    step = export_step(os.path.join(folder, name + '.step'))
    bom = write_sidecar(step)
    with open(bom, encoding='utf-8') as f:
        sidecar = json.load(f)
    overrides = {r['id']: {'source': r.get('source_override') or '', 'kind': r.get('kind_override') or ''}
                 for r in records}
    kids = ho.children_from_sidecar(sidecar, overrides)
    record = ho.build(item, step, files={'bom_json': bom}, children=kids, render_mode=render_mode)
    path = ho.write(record, folder, name)
    return {'folder': folder, 'handover_path': path, 'handover': record, 'problems': problems,
            'step': step, 'bom_json': bom}


def find_outputs(folder):
    """{role: path} for the files already in a Make drawing folder, one per role (first by name)."""
    found = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        low = name.lower()
        if not os.path.isfile(path) or low.endswith(ho.SUFFIX):
            continue
        if low.endswith('.bom.json'):
            found.setdefault('bom_json', path)
            continue
        for role in ('step', 'drawing_pdf', 'drawing_dxf', 'drawing_source', 'glb', 'nc', 'gcode'):
            if package.role_fits(role, name):
                found.setdefault(role, path)
                break
        else:
            if low.endswith(('.csv', '.xlsx')):
                found.setdefault('parts_list', path)
    return found


def save_to_vault(handover_path, wanted, attachments, out_root, client):
    """Step 6. Build the package folder from the Make drawing folder plus attached files, then upload it through
    the vault client. With no vault, or no upload call yet, the package folder is kept and the reason returned."""
    record = ho.load(handover_path)
    files = find_outputs(os.path.dirname(handover_path))
    files.update({role: path for role, path in (attachments or {}).items() if path})
    folder, final = package.build_package(out_root, record, files, list(wanted))
    if client is None:
        return {'folder': folder, 'handover': final, 'upload': None,
                'message': 'no vault is set up; the package folder is ready'}
    try:
        result = client.upload(folder, final)
    except VaultUnavailable as e:
        return {'folder': folder, 'handover': final, 'upload': None, 'message': str(e)}
    return {'folder': folder, 'handover': final, 'upload': result,
            'message': 'uploaded %s (%s)' % (final['part_number'], result.get('status'))}
