"""Save to vault (a button inside the drawing editor): outputs checklist, outside maker files, and the package folder.

The package folder holds every file of one item plus its hand-over record, ready for the vault client's upload.
Maker files made by other software (G-code, .nc) are attached here; the sparkCAD vault keeps them with the item.
"""
import os
import shutil

from . import handover as ho

# Default ticks in the outputs checklist, by part type (RESEARCH "Vault linking", proposal kept in ADR-056).
# The engineer picks the part type in Save to vault (G9a, ADR-092); the drawing file keeps the pick.
PART_TYPES = {
    'plate': ['drawing_pdf', 'drawing_dxf'],
    'laser': ['drawing_pdf', 'drawing_dxf'],
    'plasma': ['drawing_pdf', 'drawing_dxf'],
    'router': ['drawing_pdf', 'drawing_dxf'],
    'machined': ['drawing_pdf', 'nc'],
    'printed': ['drawing_pdf', 'gcode'],
    'cable': ['drawing_pdf'],
    'assembly': ['drawing_pdf', 'parts_list'],
    'other': ['drawing_pdf'],
}
# The Part type list in Save to vault, in this order.
PART_TYPE_LABELS = (
    ('plate', 'Plate'),
    ('laser', 'Laser cut'),
    ('plasma', 'Plasma cut'),
    ('router', 'Router cut'),
    ('machined', 'Machined'),
    ('printed', '3D printed'),
    ('cable', 'Cable'),
    ('assembly', 'Assembly'),
    ('other', 'Other'),
)
ROLE_LABELS = {
    'drawing_pdf': 'Drawing PDF',
    'drawing_dxf': 'DXF',
    'nc': 'CNC program (.nc)',
    'gcode': '3D print G-code',
    'parts_list': 'Parts list',
    'drawing_source': 'Editable drawing file',
    'glb': '3D viewer model (GLB)',
}
ROLE_EXT = {
    'step': ('.step', '.stp'),
    'step_ap242': ('.step', '.stp'),
    'bom_json': ('.json',),
    'drawing_pdf': ('.pdf',),
    'drawing_dxf': ('.dxf',),
    'nc': ('.nc', '.ngc', '.tap', '.cnc'),
    'gcode': ('.gcode', '.gco', '.g', '.bgcode'),
    'parts_list': ('.csv', '.xlsx', '.pdf'),
    'drawing_source': ('.srdrawing',),
    'glb': ('.glb',),
}
OUTSIDE_ROLES = ('nc', 'gcode')          # made by other software, attached by the user
CHECKLIST_ROLES = ('drawing_pdf', 'drawing_dxf', 'nc', 'gcode', 'parts_list', 'drawing_source', 'glb')


class PackageError(Exception):
    """The package cannot be built; the message says what to fix."""


def default_part_type(kind):
    """The part type before the engineer picks one: assembly for ASY / SUB, cable for CBL, else other."""
    if kind in ('ASY', 'SUB'):
        return 'assembly'
    return 'cable' if kind == 'CBL' else 'other'


def check_part_type(value):
    """The part type if it is one of PART_TYPES; ValueError naming the choices otherwise."""
    if value not in PART_TYPES:
        raise ValueError('part type must be one of: %s' % ', '.join(k for k, _l in PART_TYPE_LABELS))
    return value


def default_outputs(part_type):
    return list(PART_TYPES.get(part_type) or PART_TYPES['other'])


# Part types cut on a laser, plasma or router table get the views-only DXF at 1:1 by default; the rest the
# full sheet (ADR-077). The engineer can pick the other at export.
CUT_TABLE_TYPES = ('plate', 'laser', 'plasma', 'router')


def default_dxf_content(part_type):
    """'views' or 'sheet': the DXF content the export starts at for this part type."""
    return 'views' if part_type in CUT_TABLE_TYPES else 'sheet'


def _paths(value):
    """A role's files: one path, or a list of paths (a DXF per sheet or per view)."""
    if isinstance(value, (list, tuple)):
        return [p for p in value if p]
    return [value] if value else []


def role_fits(role, path):
    return os.path.splitext(path or '')[1].lower() in ROLE_EXT.get(role, ())


def build_package(out_root, handover, files, wanted):
    """Copy the STEP and every ticked output into <out_root>/<part number>/ and write the finished hand-over record
    there. `files` maps role -> path, or a list of paths (a DXF per sheet or per view; the STEP under 'step');
    `wanted` lists the ticked roles.

    Refuses a draft (no vault number, ADR-058), a ticked role with no file or the wrong file type, and a STEP that
    no longer matches the record's fingerprint (the model was exported again after the drawing was made).
    Returns (folder, record)."""
    if handover.get('status') != 'ready':
        raise PackageError('this drawing is a draft (%s); set up the vault, then click SR Drawing in Fusion again'
                           % '; '.join(handover.get('draft_reasons') or ['not ready']))
    step = files.get('step') or ''
    if not step or not os.path.isfile(step):
        raise PackageError('step: no file')
    if ho.sha256_file(step) != handover.get('step_sha256'):
        raise PackageError('the STEP changed after the drawing was made; click SR Drawing in Fusion again')
    problems = []
    for role in wanted:
        paths = _paths(files.get(role))
        if not paths:
            problems.append('%s: no file' % role)
        for path in paths:
            if not os.path.isfile(path):
                problems.append('%s: no file %s' % (role, os.path.basename(path)))
            elif not role_fits(role, path):
                problems.append('%s: %s is not a %s file' % (role, os.path.basename(path), role))
    if problems:
        raise PackageError('; '.join(problems))
    number = handover['part_number']
    folder = os.path.join(out_root, number)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)
    fp = handover['step_sha256']
    entries = []
    # The model (Fusion's AP214 STEP, the fingerprint; its AP242 copy, ADR-076) and its data file.
    always = ['step'] + [r for r in ('step_ap242', 'bom_json') if files.get(r)]
    for role in always + [r for r in wanted if r not in always]:
        for src in _paths(files[role]):
            dst = os.path.join(folder, os.path.basename(src))
            if os.path.exists(dst):
                raise PackageError('two files are both named %s' % os.path.basename(src))
            shutil.copy2(src, dst)
            entry = {'role': role, 'name': os.path.basename(dst), 'sha256': ho.sha256_file(dst),
                     'made_from': None if role == 'step' else fp}
            if role in ('step', 'step_ap242'):
                entry['protocol'] = ho.step_protocol(dst)
            entries.append(entry)
    record = dict(handover, files=entries)
    if 'drawing_source' in wanted:
        record['drawing_source'] = os.path.basename(_paths(files['drawing_source'])[0])
    probs = ho.validate(record)
    if probs:
        raise PackageError('; '.join(probs))
    ho.write(record, folder, number)
    return folder, record
