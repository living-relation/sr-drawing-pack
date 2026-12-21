"""Save to vault (a button inside the drawing editor): outputs checklist, outside maker files, and the package folder.

The package folder holds every file of one item plus its hand-over record, ready for the vault client's upload.
Maker files made by other software (G-code, .nc, .3mf / .gcode.3mf) are attached here; the sparkCAD vault keeps them with the item.
"""
import os
import shutil

from . import handover as ho

# Part types are sparkCAD's own list (Q6a: each one is a recipe of required files, kept as data an Engineer or
# Platform Admin edits in sparkCAD; ADR-109). Save to vault shows that list, read from sparkCAD when signed in and
# kept in a cache file for offline use; SEED_PART_TYPES (a copy of sparkCAD's list, 2026-12-21) is
# used only when neither is there. The pick is kept in the drawing (properties.part_type) and sent in the hand-over
# record, and sparkCAD sets it on the item.
SEED_PART_TYPES = [
    {'key': 'assembly', 'label': 'Assembly / subassembly', 'kinds': ['ASY', 'SUB'],
     'files': [{'label': 'STEP model', 'ext': ['step', 'stp']}, {'label': 'Drawing PDF', 'ext': ['pdf']},
               {'label': 'F3D archive', 'ext': ['f3d'], 'only_spark_modeled': True}]},
    {'key': 'laser', 'label': 'Laser cut (CO2, fiber)', 'kinds': ['PRT'],
     'files': [{'label': 'STEP model', 'ext': ['step', 'stp']}, {'label': 'DXF cut file', 'ext': ['dxf']},
               {'label': 'F3D archive', 'ext': ['f3d'], 'only_spark_modeled': True}]},
    {'key': 'plasma', 'label': 'Plasma cut', 'kinds': ['PRT'],
     'files': [{'label': 'STEP model', 'ext': ['step', 'stp']}, {'label': 'DXF cut file', 'ext': ['dxf']},
               {'label': 'F3D archive', 'ext': ['f3d'], 'only_spark_modeled': True}]},
    {'key': 'router', 'label': 'CNC router', 'kinds': ['PRT'],
     'files': [{'label': 'STEP model', 'ext': ['step', 'stp']},
               {'label': 'NC or G-code', 'ext': ['nc', 'gcode', 'tap', 'ngc']},
               {'label': 'F3D archive', 'ext': ['f3d'], 'only_spark_modeled': True}]},
    {'key': 'tube_laser', 'label': 'Tube laser', 'kinds': ['PRT'],
     'files': [{'label': 'STEP model', 'ext': ['step', 'stp']},
               {'label': 'F3D archive', 'ext': ['f3d'], 'only_spark_modeled': True}]},
    {'key': 'print_mjf', 'label': '3D print, MJF (HP 4200)', 'kinds': ['PRT'],
     'files': [{'label': 'STEP model', 'ext': ['step', 'stp']}, {'label': '3MF print file', 'ext': ['3mf']},
               {'label': 'F3D archive', 'ext': ['f3d'], 'only_spark_modeled': True}]},
    {'key': 'print_fff', 'label': '3D print, FFF (Bambu)', 'kinds': ['PRT'],
     'files': [{'label': 'STEP model', 'ext': ['step', 'stp']},
               {'label': 'Sliced file (G-code or .gcode.3mf)', 'ext': ['gcode', '3mf']},
               {'label': 'F3D archive', 'ext': ['f3d'], 'only_spark_modeled': True}]},
    {'key': 'cable', 'label': 'Cable / wire', 'kinds': ['CBL', 'WIR'],
     'files': [{'label': 'STEP model', 'ext': ['step', 'stp']}, {'label': 'Drawing PDF', 'ext': ['pdf']}]},
    {'key': 'other', 'label': 'Other part', 'kinds': [],
     'files': [{'label': 'STEP model', 'ext': ['step', 'stp']},
               {'label': 'F3D archive', 'ext': ['f3d'], 'only_spark_modeled': True}]},
]
# Picks kept in drawings made before ADR-109 (the add-in's own list, ADR-092), read as sparkCAD's key.
LEGACY_PART_TYPES = {'plate': 'laser', 'plasma': 'laser', 'machined': 'other', 'printed': 'print_fff'}
NC_EXTS = ('nc', 'tap', 'ngc')
ROLE_LABELS = {
    'drawing_pdf': 'Drawing PDF',
    'dxf': 'Fusion DXF cut file (.dxf)',
    'nc': 'CNC program (.nc)',
    'gcode': '3D print G-code',
    'print_3mf': '3D print file (.3mf or .gcode.3mf)',
    'parts_list': 'Parts list',
    'drawing_source': 'Editable drawing file',
}
ROLE_EXT = {
    'step': ('.step', '.stp'),
    'step_ap242': ('.step', '.stp'),
    'bom_json': ('.json',),
    'f3d': ('.f3d',),
    'drawing_pdf': ('.pdf',),
    'dxf': ('.dxf',),               # Fusion's own DXF export, never made here (ADR-127)
    'nc': ('.nc', '.ngc', '.tap', '.cnc'),
    'gcode': ('.gcode', '.gco', '.g', '.bgcode'),
    'print_3mf': ('.3mf',),        # an MJF print file, or a sliced Bambu .gcode.3mf (its last suffix is .3mf)
    'parts_list': ('.csv', '.xlsx', '.pdf'),
    'drawing_source': ('.srdrawing',),
    'explode_copy': ('.glb',),      # the engine's 3D copy the explode states were made on (ADR-136)
    'explode_states': ('.json',),   # the drawing's named explode states for sparkCAD's viewer (ADR-136)
}
OUTSIDE_ROLES = ('dxf', 'nc', 'gcode', 'print_3mf')     # made by other software (Fusion's DXF too), attached by the user
CHECKLIST_ROLES = ('drawing_pdf', 'dxf', 'nc', 'gcode', 'print_3mf', 'parts_list', 'drawing_source')


class PackageError(Exception):
    """The package cannot be built; the message says what to fix."""


def clean_part_types(types):
    """sparkCAD's list as the add-in uses it: active types with a key and a label, in sparkCAD's order."""
    out = []
    for t in types or []:
        if not isinstance(t, dict) or t.get('active') is False:
            continue
        key, label = str(t.get('key') or '').strip(), str(t.get('label') or '').strip()
        if key and label:
            out.append({'key': key, 'label': label, 'kinds': list(t.get('kinds') or []),
                        'files': [f for f in (t.get('files') or []) if isinstance(f, dict)]})
    return out


def part_types_for(kind, types=None):
    """The Part type list for an item of this kind: the types whose kinds include it, or that name no kind."""
    types = clean_part_types(types) or clean_part_types(SEED_PART_TYPES)
    return [t for t in types if not t['kinds'] or not kind or kind in t['kinds']]


def find_part_type(key, types=None):
    """The type with this key (an older drawing's pick that is not in the list is read through
    LEGACY_PART_TYPES), or None."""
    usable = {t['key']: t for t in clean_part_types(types) or clean_part_types(SEED_PART_TYPES)}
    return usable.get(key) or usable.get(LEGACY_PART_TYPES.get(key))


def default_part_type(kind, types=None):
    """The part type before the engineer picks one: the one type that names this kind, when only one does
    (assembly for ASY / SUB, cable for CBL in sparkCAD's list), else the first that names no kind ('other'), else
    the first. A part (PRT) has several cut and print types, so it starts at 'other' until the engineer picks."""
    usable = part_types_for(kind, types)
    named = [t for t in usable if kind and kind in t['kinds']]
    if len(named) == 1:
        return named[0]['key']
    for t in usable:
        if not t['kinds']:
            return t['key']
    return usable[0]['key'] if usable else None


def check_part_type(value, kind=None, types=None):
    """The part type's key if it is in the list for this kind; ValueError naming the choices otherwise."""
    usable = part_types_for(kind, types)
    if value not in [t['key'] for t in usable]:
        raise ValueError('part type must be one of: %s' % ', '.join(t['label'] for t in usable))
    return value


def _exts(ptype):
    return {str(e).lower() for f in (ptype or {}).get('files') or [] for e in f.get('ext') or []}


def default_outputs(part_type, types=None):
    """The ticks a part type starts with, from its required files in sparkCAD: always the drawing PDF; the CNC
    program or print G-code slot when it needs one; the parts list for an assembly type. The engine makes no DXF
    (ADR-127, Daniel 2026-12-12): the shop DXF is Fusion's own export; NC, G-code and sliced files come from the shop's
    own software; the engineer attaches them here or uploads them in sparkCAD."""
    t = part_type if isinstance(part_type, dict) else find_part_type(part_type, types)
    exts = _exts(t)
    out = ['drawing_pdf']
    if exts & set(NC_EXTS):
        out.append('nc')
    elif 'gcode' in exts:
        out.append('gcode')
    if t and set(t['kinds']) & {'ASY', 'SUB'}:
        out.append('parts_list')
    return out


def _paths(value):
    """A role's files: one path, or a list of paths."""
    if isinstance(value, (list, tuple)):
        return [p for p in value if p]
    return [value] if value else []


def role_fits(role, path):
    return os.path.splitext(path or '')[1].lower() in ROLE_EXT.get(role, ())


def build_package(out_root, handover, files, wanted):
    """Copy the STEP and every ticked output into <out_root>/<part number>/ and write the finished hand-over record
    there. `files` maps role -> path, or a list of paths (the STEP under 'step');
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
    # The model (Fusion's AP214 STEP, the fingerprint; its AP242 copy, ADR-076), its data file and Fusion's archive
    # of the same design (P10a, ADR-110).
    always = ['step'] + [r for r in ('step_ap242', 'bom_json', 'f3d', 'explode_copy', 'explode_states') if files.get(r)]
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
