"""Drawing checks (automatic, inside SR Drawing): what the title block and parts list are missing.

Made items need a vault number, a description and, for parts, a material (Fusion's default material does not
count until it is chosen, ADR-201). Bought and customer parts need their maker or customer number and a description;
they get no vault item (ADR-064).

File names (ADR-090): the Fusion model is the working copy everything is made from, so a made part's name must be
`<part number> <description>`, the number our own (vault KIND-####, or a legacy prefix such as FH-201, with a
warning), and no name may carry a revision, version, copy word or date. Name problems marked 'block' stop Save to
vault until the name is fixed in Fusion; 'warn' is advice (description order, legacy number).

File name, part number and description are three separate properties (Daniel 2026-12-24, ADR-296): a description that is
only in the file name leaves the Description property blank, and that stops Save to vault too.
"""
import re

from . import hardware
from .materials import missing
from .part_numbers import (REV_WORD_RE, VERSION_RE, classify, default_kind, is_hardware_name, is_shop_hardware, is_vault_number,
                           parse_name, reads_as_catalogue, revision_words)

BLOCK = 'block'
WARN = 'warn'
NO_NUMBER = ('no part number', 'no maker number', 'no customer number')


NO_DESCRIPTION = 'no description'


def no_description(rec):
    """True when Fusion's Description property is blank, whatever the file name says (ADR-296). Hardware whose name is its
    type, size and material says it all (ADR-201)."""
    if classify(rec)['source'] == 'bought' and hardware.read_name(rec.get('name')):
        return False
    return not (rec.get('description') or '').strip() or bool(rec.get('description_from_name'))


def _file(rec):
    """The name the file-name rules are about: the hub's own, else the component's."""
    return rec.get('file_name') or rec.get('name')


def bought_files(records):
    """[(file name, what it lacks)] for bought parts with a file of their own whose file name does not hold the maker's
    number or says nothing about what the part is (ADR-296). Advice only. SR Fastener and other hardware is left out."""
    out = []
    for rec in records:
        name = VERSION_RE.sub('', (rec.get('file_name') or '').strip())
        c = classify(rec)
        if not name or c['source'] != 'bought' or is_shop_hardware(rec):
            continue
        number = '' if c['blank'] else (rec.get('part_number') or '').strip()
        rest, found = name, False
        if number:                  # "LC1D18-BD" and "LC1D18 BD" are one number: a file name cannot hold every sign
            signs = r'[^A-Za-z0-9]*'.join(re.escape(ch) for ch in number if ch.isalnum())
            rest, found = re.subn(r'(?<![A-Za-z0-9])%s(?![A-Za-z0-9])' % signs, ' ', name, flags=re.I) if signs else (name, 0)
        lacks = ["the maker's number"] if number and not found else []
        words = [w for w in re.findall(r'[A-Za-z]{3,}', rest) if not REV_WORD_RE.match(w)]
        if not words or (not found and reads_as_catalogue(name)):
            lacks.append('a description')
        if lacks and (name, ' and '.join(lacks)) not in out:
            out.append((name, ' and '.join(lacks)))
    return out


def check(records):
    """[{'component', 'id', 'problem', 'level'}] in tree order. Empty when nothing is missing."""
    out = []

    def add(rec, problem, level=BLOCK):
        out.append({'component': rec.get('name') or '', 'id': rec.get('id'), 'problem': problem, 'level': level})

    bare = {id(rec) for rec in missing(records)}
    for rec in records:
        c = classify(rec)
        said = c['source'] == 'bought' and hardware.read_name(rec.get('name'))     # its name says it all (ADR-201)
        number = (rec.get('part_number') or '').strip()
        if c['source'] == 'made':
            if c['blank']:
                add(rec, NO_NUMBER[0])
            elif not is_vault_number(number):
                add(rec, 'legacy part number %s, not a vault number' % number, WARN)
            _name_checks(rec, '' if c['blank'] else number, add)     # never Fusion's time stamp as the number
            if rec.get('vault_description'):        # changed on sparkCAD's Data Card (ADR-260)
                add(rec, _card_line('description', rec['vault_description'], rec), WARN)
        elif c['blank'] and not said:
            add(rec, NO_NUMBER[1] if c['source'] == 'bought' else NO_NUMBER[2])
        if rec.get('vault_description_note'):   # an older sparkCAD cannot edit it: the next save sends Fusion's text
            add(rec, 'description differs from sparkCAD\'s "%s"; Save to vault sends this one'
                % rec['vault_description_note'], WARN)
        _revision_check(rec, add)
        if no_description(rec):
            add(rec, NO_DESCRIPTION)
        if id(rec) in bare:
            add(rec, 'no material')
        if rec.get('vault_material'):           # changed on sparkCAD's Data Card (ADR-224, ADR-260)
            add(rec, _card_line('material', rec['vault_material'], rec), WARN)
        if rec.get('vault_material_note'):      # a name Fusion's libraries do not have cannot be set
            add(rec, 'sparkCAD\'s material "%s" is not in Fusion\'s libraries; Save to vault sends this one'
                % rec['vault_material_note'], WARN)
    return out


def _card_line(what, text, rec):
    """A value changed on sparkCAD's Data Card that the file does not have. It never stops the save: the file's own value
    replaces it then (ADR-260). A linked part is saved from its own design, so there is nothing to replace here."""
    return 'sparkCAD\'s Data Card has the %s "%s". %s' % (what, text, 'To use it, open its own design and click SR Drawing'
        if rec.get('is_linked') else 'To use it, click SR Drawing again and approve it; Save to vault replaces it with the '
        'model\'s')


def name_blockers(records):
    """The file-name problems that stop Save to vault (ADR-090)."""
    return [p for p in check(records) if p['level'] == BLOCK and p['problem'].startswith('file name')]


def suggested_name(rec, number=''):
    """`<part number> <description>`, the name a made part should have."""
    parsed = parse_name(rec.get('name')) or {}
    desc = rec.get('description') or parsed.get('desc') or ''
    # Only the leading words: a long description carries notes, and Windows file names cannot hold | / : and the like.
    desc = re.split(r'[|;:/\\<>"?*\n]', desc)[0].strip(' ,.-') or 'DESCRIPTION'
    kind = rec.get('kind_override') or default_kind(rec.get('is_root'), rec.get('has_children'))
    return '%s %s' % (number or parsed.get('pn') or kind + '-####', desc)


def _skip(rec):
    return bool(rec.get('fastener_pn')) or is_hardware_name(rec.get('name'))


def _name_checks(rec, number, add):
    """A made part's Fusion name: `<part number> <description>`, agreeing with the part number (ADR-090)."""
    if _skip(rec):
        return
    parsed = parse_name(_file(rec))
    hint = suggested_name(rec, number)
    if not parsed:
        add(rec, 'file name must be "%s"' % hint)
        return
    if not parsed['desc']:
        add(rec, 'file name has no description, it must be "%s"' % hint)
    elif ',' not in parsed['desc'] and len(parsed['desc'].split()) > 1:
        add(rec, 'file name description reads best generic to specific, like "PLATE, SIDE"', WARN)
    if number and parsed['pn'] != number:
        add(rec, 'file name number %s does not match part number %s' % (parsed['pn'], number))


def _revision_check(rec, add):
    """No name may carry a revision, version, copy word or date: the vault owns the rev (ADR-090)."""
    if _skip(rec):
        return
    number = (rec.get('part_number') or '').strip().lower() if classify(rec)['source'] == 'bought' else ''
    words = [w for w in revision_words(_file(rec)) if w.lower() not in number]     # part of the maker's number (ADR-291)
    if words:
        add(rec, 'file name has a revision or version (%s); remove it in Fusion, the vault keeps the rev'
            % ', '.join(words))


def summary(problems, limit=40):
    """Short text for the dialog: one line per problem."""
    if not problems:
        return 'Nothing missing.'
    lines = ['%s: %s' % (p['component'], p['problem']) for p in problems[:limit]]
    if len(problems) > limit:
        lines.append('... and %d more' % (len(problems) - limit))
    return '\n'.join(lines)
