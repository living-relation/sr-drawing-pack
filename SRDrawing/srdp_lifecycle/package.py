"""Save to vault (a button inside the drawing editor): outputs checklist, outside maker files, and the package folder.

The package folder holds every file of one item plus its hand-over record, ready for the vault client's upload.
Maker files made by other software (G-code, .nc, .3mf / .gcode.3mf) are attached here; the sparkCAD vault keeps them with the item.
"""
import os
import shutil

from . import handover as ho

# A part is one universal Part (E8a, ADR-166): how it is made is a drawing note, and the engineer says whether its shop
# files are attached, coming later or not needed. The list is sparkCAD's own data (Q6a, ADR-109): each type is a recipe
# of required files that an Engineer or Platform Admin edits there. Save to vault shows a choice only when sparkCAD
# offers more than one type for the item's kind. It is read when signed in and kept in a cache file for offline use;
# SEED_PART_TYPES (a copy of sparkCAD's list, 2026-12-21) is used only when neither is there. The type is kept in the
# drawing (properties.part_type) and sent in the hand-over record, and sparkCAD sets it on the item.
_MODEL_AND_DRAWING = [{'label': 'STEP model', 'ext': ['step', 'stp']}, {'label': 'Drawing PDF', 'ext': ['pdf']}]
_F3D = {'label': 'F3D archive', 'ext': ['f3d'], 'only_spark_modeled': True}
SEED_PART_TYPES = [
    {'key': 'assembly', 'label': 'Assembly / subassembly', 'kinds': ['ASY', 'SUB'], 'files': _MODEL_AND_DRAWING + [_F3D]},
    {'key': 'part', 'label': 'Part', 'kinds': ['PRT'], 'files': _MODEL_AND_DRAWING + [_F3D]},
    {'key': 'cable', 'label': 'Cable / wire', 'kinds': ['CBL', 'WIR'], 'files': _MODEL_AND_DRAWING},
]
# The one question before Submit (E8a): kept in the drawing (properties.shop_files), sent in the hand-over record.
SHOP_FILES = (('attached', 'Attached'), ('later', 'Coming later'), ('none', 'Not needed'))
ROLE_LABELS = {
    'drawing_pdf': 'Drawing PDF',
    'dxf': 'Fusion DXF cut file (.dxf)',
    'nc': 'CNC program (.nc)',
    'gcode': '3D print G-code',
    'print_3mf': '3D print file (.3mf or .gcode.3mf)',
    'shop_file': 'Shop file',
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
    'shop_file': None,              # any other file the shop needs: a machine's own program, a setup sheet (ADR-166)
    'parts_list': ('.csv', '.xlsx', '.pdf'),
    'drawing_source': ('.srdrawing',),
    'explode_copy': ('.glb',),      # the engine's 3D copy the explode states were made on (ADR-136)
    'explode_states': ('.json',),   # the drawing's named explode states for sparkCAD's viewer (ADR-136)
}
OUTSIDE_ROLES = ('dxf', 'nc', 'gcode', 'print_3mf', 'shop_file')     # made by other software (Fusion's DXF too), attached by the user
CHECKLIST_ROLES = ('drawing_pdf', 'dxf', 'nc', 'gcode', 'print_3mf', 'shop_file', 'parts_list', 'drawing_source')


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
    """The type with this key, or None (a pick made before ADR-166, such as laser, is no longer in the list)."""
    return {t['key']: t for t in clean_part_types(types) or clean_part_types(SEED_PART_TYPES)}.get(key)


def default_part_type(kind, types=None):
    """The part type before the engineer picks one: the one type that names this kind, when only one does
    (part for PRT, assembly for ASY / SUB, cable for CBL in sparkCAD's list), else the first that names no kind, else
    the first."""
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


def default_outputs(part_type, types=None):
    """The ticks Save to vault starts with: always the drawing PDF; the parts list for an assembly type."""
    t = part_type if isinstance(part_type, dict) else find_part_type(part_type, types)
    return ['drawing_pdf'] + (['parts_list'] if t and set(t['kinds']) & {'ASY', 'SUB'} else [])


def shop_role(path):
    """The role of a shop file the engineer attached, from its extension: Fusion's DXF, a CNC program, G-code, a print
    file, or any other file the shop needs. The engine makes none of them (ADR-127)."""
    return next(r for r in OUTSIDE_ROLES if role_fits(r, path))


def by_role(paths):
    """The attached shop files as {role: [paths]}."""
    out = {}
    for path in paths or []:
        out.setdefault(shop_role(path), []).append(path)
    return out


# What the vault counts as one kind of shop file (sparkCAD step 0294): one of each per item, anything else one per ending.
SHOP_KINDS = (('Cut file (DXF)', ('.dxf', '.dwg')), ('CNC program', ROLE_EXT['nc']), ('3D print G-code', ROLE_EXT['gcode']),
              ('3D print file', ROLE_EXT['print_3mf']), ('Laser file', ('.lbrn', '.lbrn2')),
              ('Table', ('.csv', '.tsv', '.xls', '.xlsx', '.xlsm')),
              ('Picture', ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.tif', '.tiff', '.heic')))
# The drawing and the model: every save sends its own, so none of these is a shop file.
SENT_BY_ITSELF = ('.pdf', '.srdrawing', '.slddrw', '.step', '.stp', '.stl', '.iges', '.igs', '.x_t', '.x_b', '.sat', '.obj',
                  '.f3d', '.f3z', '.sldprt', '.sldasm', '.ipt', '.iam')


def shop_kinds():
    """What the editor needs to keep shop files to one of a kind while they are picked (ADR-261)."""
    return {'kinds': {ext: label for label, exts in SHOP_KINDS for ext in exts}, 'sent': list(SENT_BY_ITSELF)}


def check_attached(paths):
    """One file of a kind per item (Daniel, 2026-12-23, ADR-261): PackageError naming both when two are of one kind, or
    when one is a drawing or model beside the ones the save sends."""
    kinds, seen = shop_kinds()['kinds'], {}
    for path in paths or []:
        name, ext = os.path.basename(path), os.path.splitext(path)[1].lower()
        if ext in SENT_BY_ITSELF:
            raise PackageError('%s cannot be a shop file: Save to vault sends the drawing and the model by itself, one of '
                               'each. Remove it from the list' % name)
        kind = kinds.get(ext, ext or 'no ending')
        if kind in seen:
            raise PackageError('the vault keeps one file of a kind, and these are both "%s": %s, %s. Remove one'
                               % (kind, seen[kind], name))
        seen[kind] = name


def check_shop_files(value):
    if value not in [k for k, _label in SHOP_FILES]:
        raise ValueError('shop files are one of: %s' % ', '.join(label for _k, label in SHOP_FILES))
    return value


def _paths(value):
    """A role's files: one path, or a list of paths."""
    if isinstance(value, (list, tuple)):
        return [p for p in value if p]
    return [value] if value else []


def role_fits(role, path):
    allowed = ROLE_EXT.get(role, ())
    return allowed is None or os.path.splitext(path or '')[1].lower() in allowed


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
        raise PackageError('the model file is missing; click SR Drawing in Fusion again')
    if ho.sha256_file(step) != handover.get('step_sha256'):
        raise PackageError('the STEP changed after the drawing was made; click SR Drawing in Fusion again')
    problems = []
    for role in wanted:
        paths = _paths(files.get(role))
        if not paths:
            problems.append('the %s was not made; click Save to vault again' % ROLE_LABELS.get(role, role))
        for path in paths:
            if not os.path.isfile(path):
                problems.append('%s is not there any more; attach it again, or make it again' % os.path.basename(path))
            elif not role_fits(role, path):
                problems.append('%s is not a %s; attach the right file' % (os.path.basename(path), ROLE_LABELS.get(role, role)))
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
                raise PackageError('two files are both named %s; rename one of them, then attach it again'
                                   % os.path.basename(src))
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
