"""The process note suggested from the model (ADR-166, Daniel 2026-12-21): a part is one universal Part, and how it is
made is a drawing note the engineer edits freely, "PROCESS: MJF, PA12". Nothing here limits what a part can be.

Best clue first:
  1. how it is made, named in the description, file name or material ("MJF", "laser cut", "5-axis machined")
  2. a print material ("PA12", "PLA")
  3. a flat plate of one thickness: laser cut for metal, CNC routed for wood and plastic sheet
Nothing found is no suggestion, never a made-up one. Only a process written in the description counts as chosen; every
other clue is offered in the editor and prints nothing until the engineer picks it (`chosen`, ADR-301). Plain Python; the words and the shape come in as arguments.
"""
import re

from sheet2d.model import PROCESS_PREFIX

_I = re.I
# (note words, pattern), in the order they print. A bare "router", "plasma" or "laser" can name a thing ("ROUTER
# MOUNT"), so those need the word that says it is a cut. Tube laser goes before laser: its words are used up first.
PROCESS_WORDS = (
    ('MJF', re.compile(r'\bMJF\b|\bmulti[ -]?jet(?: fusion)?\b|\bHP ?4200\b', _I)),
    ('FFF', re.compile(r'\bFFF\b|\bFDM\b|\bBambu\b', _I)),
    ('SLS', re.compile(r'\bSLS\b')),
    ('SLA', re.compile(r'\bSLA\b')),
    ('LASER ENGRAVED', re.compile(r'\blaser[ -]?engraved?\b', _I)),
    ('CO2 LASER CUT', re.compile(r'\bCO2[ -]?laser(?:[ -]?cut)?\b', _I)),
    ('TUBE LASER CUT', re.compile(r'\btube[ -]laser(?:[ -]cut)?\b|\blaser[ -]cut tub(?:e|ing)\b', _I)),
    ('PLASMA CUT', re.compile(r'\bplasma[ -]?cut\b', _I)),
    ('LASER CUT', re.compile(r'\blaser[ -]?cut\b', _I)),
    ('WATERJET CUT', re.compile(r'\bwater[ -]?jet(?:[ -]cut)?\b', _I)),
    ('CNC ROUTED', re.compile(r'\bCNC[ -]rout(?:er|ed)\b|\brouter[ -]?cut\b', _I)),
    ('5-AXIS MACHINED', re.compile(r'\b5[ -]?axis\b(?:[ -](?:CNC|machined|milled))*', _I)),
    ('CNC MACHINED', re.compile(r'\b(?:CNC[ -])?(?:machined|milled)\b', _I)),
    ('CNC TURNED', re.compile(r'\b(?:CNC[ -])?turned\b', _I)),
    ('SAW CUT', re.compile(r'\bsaw[ -]?cut\b|\bsawn\b', _I)),
    ('INJECTION MOLDED', re.compile(r'\binjection[ -]mou?lded\b', _I)),
)
PRINT_MATERIALS = (
    ('MJF', 'PA12', re.compile(r'\bPA[ -]?12\b|\bnylon[ -]?12\b', _I)),
    ('FFF', 'PLA', re.compile(r'\bPLA\b')),
    ('FFF', 'PETG', re.compile(r'\bPETG\b')),
    ('FFF', 'ASA', re.compile(r'\bASA\b')),
)
METAL = re.compile(r'steel|stainless|alumin|\bbrass\b|\bbronze\b|\bcopper\b|\btitanium\b|\biron\b', _I)
SHEET_GOODS = re.compile(r'plywood|\bMDF\b|\bwood\b|\boak\b|\bbirch\b|\bpine\b|\bHDPE\b|\bfoam\b|polyethylene', _I)
FIELDS = (('description', 'description'), ('name', 'file name'), ('material', 'material'))


def _words(record):
    """(processes named in the first field that names one, why)."""
    for field, label in FIELDS:
        text, found, said = record.get(field) or '', [], ''
        for words, rx in PROCESS_WORDS:
            m = rx.search(text)
            if m:
                found.append(words)
                said = said or m.group(0)
                text = rx.sub(' ', text)
        if found:
            return found, 'the %s says "%s"' % (label, said)
    return [], ''


def _print_material(record):
    for field, label in FIELDS:
        for process, name, rx in PRINT_MATERIALS:
            m = rx.search(record.get(field) or '')
            if m:
                return process, name, 'the %s says "%s"' % (label, m.group(0))
    return None


# What the first-drawing question offers (ADR-221): the note's words and the label. Any other process is typed.
CHOICES = (('CNC MILLED', 'Machined: milled'), ('CNC TURNED', 'Machined: turned'),
           ('SAW CUT', 'Machined: sawn and drilled'),
           ('3D PRINTED, FDM', '3D printed: FDM'), ('3D PRINTED, MJF', '3D printed: MJF'),
           ('3D PRINTED, SLS', '3D printed: SLS'), ('3D PRINTED, SLA', '3D printed: SLA'),
           ('LASER CUT', 'Cut: laser'), ('WATERJET CUT', 'Cut: waterjet'), ('PLASMA CUT', 'Cut: plasma'),
           ('CNC ROUTED', 'Cut: router'), ('PUNCHED', 'Cut: punch'))


def suggest(record, flat=None):
    """{'text', 'why'} for one component record, or None. flat: the plate's thickness in mm, or None."""
    record = record or {}
    found, why = _words(record)
    printed = _print_material(record)
    if found:
        if printed and printed[0] in found:
            found = found + [printed[1]]
        return {'text': PROCESS_PREFIX + ', '.join(found), 'why': why}
    if printed:
        return {'text': PROCESS_PREFIX + ', '.join(printed[:2]), 'why': printed[2]}
    material = (record.get('material') or '').strip()
    if flat and METAL.search(material):
        return {'text': PROCESS_PREFIX + 'LASER CUT', 'why': 'it is a flat %s plate' % material}
    if flat and SHEET_GOODS.search(material):
        return {'text': PROCESS_PREFIX + 'CNC ROUTED', 'why': 'it is a flat %s sheet' % material}
    return None


def chosen(record):
    """The process note's text when the part's description names the process, else ''. The engineer wrote it there, so it
    prints as said (ADR-301); a clue from the file name, the material or the shape is only a suggestion."""
    record = record or {}
    if not _words({'description': record.get('description')})[0]:
        return ''
    return suggest(record)['text']


def material_warning(record, printed):
    """A line when a 3D printed part's model still has a metal set as its material: MATERIAL would print wrong."""
    material = ((record or {}).get('material') or '').strip()
    if printed and METAL.search(material):
        return ('The model\'s material is %s, and the title block prints it. If the part is printed, set the material '
                'in Fusion and click SR Drawing again.' % material)
    return ''
