"""The Part type guessed from the model (ADR-162, Daniel 2026-12-21), used until the engineer picks one.

Best clue first:
  1. how it is made, named in the description, component name or material ("MJF", "laser cut", "CNC router")
  2. a print material ("PA12", "PLA")
  3. a sheet metal body: cut the way the sheet metal question was answered, else laser
  4. a flat plate of one thickness: laser for metal, router for wood and plastic sheet
Nothing found is no guess, never a made-up one. Plain Python; the words and the shape come in as arguments.
"""
import re

_I = re.I
# (part type key, pattern): the first match wins, so "tube laser cut" is never read as "laser cut". A bare "router",
# "plasma" or "laser" can name a thing ("ROUTER MOUNT"), so those need the word that says it is a cut.
PROCESS_WORDS = (
    ('print_mjf', re.compile(r'\bMJF\b|\bmulti[ -]?jet(?: fusion)?\b|\bHP ?4200\b', _I)),
    ('print_fff', re.compile(r'\bFFF\b|\bFDM\b|\bBambu\b', _I)),
    ('tube_laser', re.compile(r'\btube[ -]laser(?:[ -]cut)?\b|\blaser[ -]cut tub(?:e|ing)\b', _I)),
    ('plasma', re.compile(r'\bplasma[ -]?cut\b', _I)),
    ('laser', re.compile(r'\blaser[ -]?cut\b', _I)),
    ('router', re.compile(r'\bCNC[ -]rout(?:er|ed)\b|\brouter[ -]?cut\b', _I)),
)
PRINT_MATERIALS = (
    ('print_mjf', re.compile(r'\bPA[ -]?12\b|\bnylon[ -]?12\b', _I)),
    ('print_fff', re.compile(r'\bPLA\b|\bPETG\b|\bASA\b')),
)
METAL = re.compile(r'steel|stainless|alumin|\bbrass\b|\bbronze\b|\bcopper\b|\btitanium\b|\biron\b', _I)
SHEET_GOODS = re.compile(r'plywood|\bMDF\b|\bwood\b|\boak\b|\bbirch\b|\bpine\b|\bHDPE\b|\bfoam\b|polyethylene', _I)
FIELDS = (('description', 'description'), ('name', 'component name'), ('material', 'material'))


def _find(patterns, record):
    for field, label in FIELDS:
        text = record.get(field) or ''
        for key, rx in patterns:
            m = rx.search(text)
            if m:
                return key, 'the %s says "%s"' % (label, m.group(0))
    return None


def _candidates(record, sheet_metal, flat):
    """(key, why) pairs, best first."""
    material = (record.get('material') or '').strip()
    for patterns in (PROCESS_WORDS, PRINT_MATERIALS):
        found = _find(patterns, record)
        if found:
            yield found
    if sheet_metal:
        cut = (sheet_metal.get('answers') or {}).get('cut')
        if cut == 'plasma':
            yield 'plasma', 'it is sheet metal, cut by plasma'
        elif cut in (None, 'laser'):
            yield 'laser', 'it is a sheet metal part'
    if flat:
        if METAL.search(material):
            yield 'laser', 'it is a flat %s plate' % material
        elif SHEET_GOODS.search(material):
            yield 'router', 'it is a flat %s sheet' % material


def guess(record, keys, sheet_metal=None, flat=None):
    """{'key', 'why'} for one component record, or None. `keys`: the part types on offer; a clue for one that is not
    offered is passed over. sheet_metal: the drawing's {'facts', 'answers'}; flat: the plate's thickness in mm."""
    for key, why in _candidates(record or {}, sheet_metal, flat):
        if key in keys:
            return {'key': key, 'why': why}
    return None


def material_warning(record, key):
    """A line when a 3D printed part's model still has a metal set as its material: MATERIAL would print wrong."""
    material = ((record or {}).get('material') or '').strip()
    if (key or '').startswith('print_') and METAL.search(material):
        return ('The model\'s material is %s, and the title block prints it. If the part is printed, set the material '
                'in Fusion and click SR Drawing again.' % material)
    return ''


def note_on(doc, record):
    """Put a guess made from the model's words on a drawing with no picked type (properties.part_type_guess), so the
    tolerance block of a printed part is right before Save to vault. Returns the drawing."""
    props = doc.setdefault('properties', {})
    found = None if props.get('part_type') else guess(record, [k for k, _rx in PROCESS_WORDS])
    if found:
        props['part_type_guess'] = found['key']
    else:
        props.pop('part_type_guess', None)
    return doc
