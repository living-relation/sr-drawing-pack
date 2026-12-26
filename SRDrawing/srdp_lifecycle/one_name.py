"""Every file of one save carries the same part number and description as Fusion's properties (ADR-339, Daniel 2026-12-25: "the
model and the drawing both always have the same part number and description", "and any other required files"). Right before a save
each file is opened again and its own words are compared with the record; a file that says something else stops the save, by name.
Plain Python.
"""
import json
import os
import re

from . import part_numbers
from .naming import new_name, tidy

BY_NUMBER = {'drawing_source': '.srdrawing', 'drawing_pdf': '.pdf', 'parts_list': '.parts-list.csv'}    # named in the package
_PRODUCT = re.compile(rb"\bPRODUCT\s*\(\s*'(?:[^']|'')*'\s*,\s*'((?:[^']|'')*)'")
_WIDE = re.compile(r'\\X2\\([0-9A-F]+)\\X0\\')


def file_name(role, path, number):
    """The file's name in the vault: the part number, whatever the engineer called it on the PC."""
    return number + BY_NUMBER[role] if role in BY_NUMBER and number else os.path.basename(path)


def _drawing(path):
    with open(path, encoding='utf-8') as handle:
        props = json.load(handle)['document']['properties']
    return props.get('pn') or '', props.get('title') or ''


def _parts_list(path, root):
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    for part in data.get('components') or []:
        if root and part.get('id') == root:
            return part.get('part_number') or '', part.get('description') or ''
    return _split((data.get('scope') or {}).get('component'))       # an assembly's own file name


def _split(name):
    """(number, description) in a name like "PRT-0001 BRACKET, MOTOR", or None when it has no vault number in front."""
    number, _space, text = part_numbers.VERSION_RE.sub('', (name or '').strip()).partition(' ')
    return (number, text) if part_numbers.is_vault_number(number) else None


def _step(path, number):
    """What Fusion called the design in its STEP. An assembly names each part in it too, so it only
    counts when its own number is among them."""
    with open(path, 'rb') as handle:
        names = [_plain(m) for m in _PRODUCT.findall(handle.read())]
    said = [s for s in map(_split, names) if s]
    return next((s for s in said if s[0] == number), said[0] if said and part_numbers.kind_of_number(number) == 'PRT' else None)


def _plain(name):
    text = name.decode('latin-1').replace("''", "'").replace('\\\\', '\\')
    return _WIDE.sub(lambda m: bytes.fromhex(m.group(1)).decode('utf-16-be', 'replace'), text)


def said(role, path, number, root=''):
    """(part number, description) the file itself says, or None when it does not say or is no file of words."""
    try:
        return _drawing(path) if role == 'drawing_source' else _parts_list(path, root) if role == 'bom_json' else \
            _step(path, number) if role == 'step' else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def look(record, files, root=''):
    """({role: (number, description)}, [what is wrong, one line a file]) of the files about to be saved. root: the design's id in its
    parts list."""
    number, text = record.get('part_number') or '', tidy(record.get('description'))
    words, wrong = {}, []
    for role, found in files.items():
        for path in found if isinstance(found, (list, tuple)) else [found]:
            name = file_name(role, path, number)
            if number and not name.upper().startswith(number.upper()):
                wrong.append('the file %s is not named %s' % (name, number))
                continue
            its = said(role, path, number, root)
            if its is None:
                continue
            words[role] = (its[0], tidy(its[1]))
            if words[role] != (number, text):
                wrong.append('%s says "%s", not "%s"' % (name, new_name(*its), new_name(number, text)))
    return words, wrong
