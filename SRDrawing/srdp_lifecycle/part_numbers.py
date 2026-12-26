"""Which components get a vault part number, and of which kind (ADR-058, ADR-064).

A component record is a dict: id, name, part_number, description, material, material_soft, is_root, has_children,
kind_override ('' | PRT | SUB | ASY | CBL | WIR).
Made or bought is never a choice by hand: the part number alone decides (ADR-232).
"""
import re

from sheet2d.meshparts import is_hardware

from . import hardware
from .vault_client import VaultError, VaultUnavailable

KINDS = ('PRT', 'SUB', 'ASY', 'CBL', 'WIR')
OUR_NUMBER_RE = re.compile(r'^(?:PRT|SUB|ASY|CBL|WIR)-\d{4,}(?=[ _;]|$)')
SOURCES = ('made', 'bought', 'customer')
PN_RE = re.compile(r'^(PRT|SUB|ASY|CBL|WIR)-(\d{4,})$')
# A STEP import's stand-in number: a shape word (Fusion adds _1, _2 to a repeat), or the program that wrote the file,
# "Open CASCADE STEP translator 8.0 1" (seen live 2026-12-23, ADR-262). Its description says nothing about the part either.
SHAPE_NUMBER_RE = re.compile(r'^(?:(?:solid|compound|compsolid|shell)(?:_\d+)?|open cascade step translator\b.*)$', re.I)
WRITER_TEXT_RE = re.compile(r'^open cascade model$', re.I)
FUSION_STAMP_RE = re.compile(r'^\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}-\d{3}(?:_\d+)?$')
IMPORT_STAMP_RE = re.compile(r'^\d{4}(?:-\d{2}){5}-\d{3}_\d+$')     # one of many pieces a STEP import brought at once
# A Fusion file / component name that carries its part number and description (ADR-090): "PRT-0012 BRACKET, MOTOR"
# (space, Daniel's 2026-11-19 rule), also read with "_" or ";" ("FH-201_Flange"). A rev on the end ("_revA") is split
# off here and flagged by the drawing checks: the vault owns the rev.
LEGACY_PN = r'[A-Z]{1,5}-\d{2,}[A-Z]?(?!-\d)'          # not the first half of a maker's number, "SDR-120-24" (ADR-291)
NAME_RE = re.compile(r'^(?P<pn>(?:PRT|SUB|ASY|CBL|WIR)-\d{4,}|' + LEGACY_PN + r')'
                     r'(?:[ _;-]+(?P<desc>.*?))??(?:[ _;-]+(?i:rev)[ _-]?(?P<rev>[A-Z0-9]{1,3}))?$')
VERSION_RE = re.compile(r'\s+v\d+$')
# Words an engineer types while a number is still to come: "TBD", "PRT-TBD (vault)", "N/A". They are no number (ADR-291).
PLACEHOLDER_RE = re.compile(r'(?:^|[^A-Z0-9])TB[DA](?:$|[^A-Z0-9])|^(?:n/?a|none|unknown|x{2,}|[?.\-]+)$', re.I)
# The shape of a catalogue number: capitals, digits and - . , / + _ with no space, "SGMXJ-08AWA6CA4", "2966171".
CATALOGUE_RE = re.compile(r'^[A-Z0-9][A-Z0-9.,/+_-]*$')
# Words in a file name that mark a revision, version or copy. The vault owns the rev, so any of these is flagged
# (Daniel, 2026-12-02): revA, rev_B, _rB, -R1, v2, final, old, copy, draft, wip, latest, dates.
REV_WORD_RE = re.compile(r'^(?:rev[a-z0-9]{0,3}|r\d{1,2}|v\d{1,3}|final|old|copy|draft|wip|latest|new|'
                         r'\d{8}|\d{6})$', re.I)
STANDARD_RE = re.compile(r'^(?:DIN|ISO|EN|ANSI|ASME|JIS|BS|GB|MS|NAS|AN|AS|IFI|SAE)-')       # who wrote the screw's standard
REV_LETTER_RE = re.compile(r'^r[A-Z]$')
DATE_RE = re.compile(r'(?<!\d)(?:\d{4}-\d{2}-\d{2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})(?!\d)')


def is_vault_number(part_number):
    """True for a number in the vault's format, KIND-#### (4 or more digits)."""
    return bool(PN_RE.match(part_number or ''))


def kind_of_number(part_number):
    m = PN_RE.match(part_number or '')
    return m.group(1) if m else None


def reads_as_catalogue(value):
    """True for text that can only be a maker's number, not a word for a part (ADR-291): a catalogue number's shape with
    three digits or more, five when it holds what could be a word ("BRACKET-120"), and not a size ("2X4X120"),
    a date or an old number of ours ("FH-201")."""
    digits = sum(c.isdigit() for c in value)
    least = 5 if value.isdigit() or any(re.search('[AEIOU]', w) for w in re.findall('[A-Z]{4,}', value)) else 3
    return bool(CATALOGUE_RE.match(value)) and digits >= least and not (
        re.match(r'^\d+(?:\.\d+)?(?:X\d+(?:\.\d+)?)+$|^(?:19|20)\d{6}$', value) or NAME_RE.match(value))


def same_as_name(part_number, name):
    """True when the Part Number is only the part's name again. Fusion's own version (" v3") on either does not count."""
    a, b = (VERSION_RE.sub('', (text or '').strip()) for text in (part_number, name))
    return bool(a) and (a == b or re.sub(r'\s*\(\d+\)$', '', a) == b)


def is_blank(part_number, name):
    """No part number typed. Fusion fills one in by itself: the component name, or (new components, seen live on
    2026-11-30) a creation time stamp like 2026-11-30-08-01-52-630, with _1, _2 after it when several come at once (a STEP import). An imported STEP brings the shape word SOLID or
    COMPOUND, the name of the program that wrote it, or its own name with " (1)" (ADR-174). All count as blank, and so does a placeholder such as TBD. A name
    that is a maker's number ("SGMXJ-08AWA6CA4", the way bought parts are filed) is a number (ADR-291)."""
    value = (part_number or '').strip()
    return filled_in(value, name) and not (same_as_name(value, name) and reads_as_catalogue(VERSION_RE.sub('', value)))


def filled_in(part_number, name):
    """True when nobody typed the Part Number: it is empty, a placeholder, the name again or what Fusion wrote."""
    value = (part_number or '').strip()
    return (not value or same_as_name(value, name) or bool(FUSION_STAMP_RE.match(value))
            or bool(SHAPE_NUMBER_RE.match(value)) or bool(PLACEHOLDER_RE.search(value)))


def parse_name(name):
    """{'pn', 'desc', 'rev'} read from a name like "FH-201_Flange_revA", or None when it does not start with a part
    number. desc and rev are '' when missing. Fusion's " v12" version suffix is ignored."""
    text = VERSION_RE.sub('', (name or '').strip())
    m = NAME_RE.match(text)
    if not m:
        return None
    desc = DATE_RE.sub(' ', m.group('desc') or '')
    words = [w for w in re.split(r'[ _;]+', desc) if w and not (REV_WORD_RE.match(w) or REV_LETTER_RE.match(w))]
    desc = ' '.join(words).strip(' -')
    return {'pn': m.group('pn'), 'desc': desc, 'rev': (m.group('rev') or '').upper()}


def revision_words(name):
    """The words in a name that mark a revision, version, copy or date ('revA', '_v2', 'final', '2026-11-30'),
    in order. Empty when there are none. Fusion's own version on the end of a design name (" v3") is not counted."""
    text = VERSION_RE.sub('', (name or '').strip())     # Fusion's own " v3" on the design name is not ours
    text = OUR_NUMBER_RE.sub('', text)                  # six digits in "PRT-100000 PLATE" are no date
    found = DATE_RE.findall(text)
    rest = DATE_RE.sub(' ', text)
    tokens = [t for t in re.split(r'[ _\-.()]+', rest) if t]
    for i, token in enumerate(tokens):
        if REV_WORD_RE.match(token) or REV_LETTER_RE.match(token):
            if token.lower() == 'rev' and i + 1 < len(tokens):
                token = 'rev ' + tokens[i + 1]
            found.append(token)
    return found


SPACER_RE = re.compile(r'(?<![^\W_])spacers?(?![^\W_])', re.I)


def named_hardware(rec):
    """`is_hardware_name` for a component. One that holds parts is an assembly, whatever its name says (ADR-292)."""
    return not rec.get('has_children') and is_hardware_name(rec.get('name'))


def is_hardware_name(name):
    """True for a screw, nut or the like by its name (is_hardware), but not for a part that starts with a number of ours and
    only mentions one: "CC-804 Clamp cross-bolt block" (ADR-292). A standard's number is not ours. The word spacer alone says
    nothing: shops make those (ADR-292)."""
    parsed = parse_name(name)
    return is_hardware(SPACER_RE.sub(' ', name or '')) and not (parsed and not STANDARD_RE.match(parsed['pn']) and not hardware.read_name(name))


def with_name_fields(records):
    """Records with the part number and description taken from the component name where Fusion's own fields are
    blank (the name is the file name for a linked part). Marks 'number_from_name' and 'description_from_name', and keeps
    'name_rev'.
    Hardware and SR Fastener parts are left as they are."""
    out = []
    for rec in records or []:
        rec = dict(rec)
        if WRITER_TEXT_RE.match((rec.get('description') or '').strip()):
            rec['description'] = ''
        parsed = None if rec.get('fastener_pn') or named_hardware(rec) else parse_name(rec.get('name'))
        if parsed:
            rec['name_rev'] = parsed['rev']
            number = (rec.get('part_number') or '').strip()
            ours = is_vault_number(parsed['pn']) and not is_vault_number(number)       # the name keeps it when Fusion lost it
            if parsed['pn'] in (rec.get('not_given'), rec.get('others_number')):
                pass            # another vault's number in the name (ADR-325), or another file's (ADR-344)
            elif is_blank(number, rec.get('name')) or ours or (number == parsed['pn'] and not is_vault_number(number)):
                rec['part_number'] = parsed['pn']
                rec['number_from_name'] = True
            if not (rec.get('description') or '').strip() and parsed['desc']:
                rec['description'] = parsed['desc']
                rec['description_from_name'] = True         # the property itself is still blank (ADR-296)
        out.append(rec)
    return out


def our_numbers(rec):
    """The numbers in the vault's format that a part carries: the one it goes by, then what Fusion shows and what stands in
    its name."""
    named = with_name_fields([rec])[0]
    found = [named.get('part_number'), rec.get('part_number'), rec.get('fusion_number'),
             (parse_name(rec.get('name')) or {}).get('pn')]
    return list(dict.fromkeys(n for n in ((f or '').strip() for f in found) if is_vault_number(n)))


def never_given(records, client, kept=()):
    """The numbers of these parts, and of `kept`, that this vault never handed out: they come from another vault, such as
    the test one (ADR-325). Raises VaultError when the vault gives no clear answer, and when a part goes by such a number
    while another number on it is a real one: which of the two is right is for the engineer to say."""
    carried = [(rec, our_numbers(rec)) for rec in records]
    asked = list(dict.fromkeys([n for _rec, numbers in carried for n in numbers] + [n for n in kept if is_vault_number(n)]))
    if not asked:
        return set()
    issued = client.issued_numbers(asked)
    for rec, numbers in carried:
        real = [n for n in numbers if issued[n]]
        if real and not issued[numbers[0]] and not (rec.get('number_typed') and real == [rec.get('fusion_number')]):
            raise VaultError('%s goes by %s, which this sparkCAD never gave out, but it also carries %s, which it did. Put '
                             'the right number in its Part Number and its file name' % (rec.get('name'), numbers[0], real[0]))
    return {n for n in asked if not issued[n]}


def without(records, foreign):
    """The records with every number in `foreign` taken off, so the part counts as having none (ADR-325). 'not_given' keeps
    the number, so that the one in its name does not come back. When only the design's own note has such a number and Fusion
    shows a real one that no other file shares, the note is old: the part goes by Fusion's number ('old_note'), and
    lost_numbers has it noted."""
    out = []
    for rec in records:
        numbers = our_numbers(rec)
        shown = rec.get('fusion_number')
        if numbers and numbers[0] in foreign and rec.get('number_typed') and is_vault_number(shown) and shown not in foreign:
            rec = dict(rec, part_number=shown, old_note=True)
            for key in ('fusion_number', 'number_typed'):
                rec.pop(key)
        elif numbers and numbers[0] in foreign:
            rec = dict(rec, part_number='', not_given=numbers[0],
                       kind_override=rec.get('kind_override') or kind_of_number(numbers[0]))
            rec.pop('fusion_number', None)
        out.append(rec)
    return out


def not_of_others(records, others):
    """The records with another file's number and description taken off, so the part counts as having neither (ADR-344). others: {part id:
    [number, name of the file that has it]}. A part that has its own number by now is left alone."""
    return [dict(r, part_number='', description='', others_number=others[r['id']][0], others_file=others[r['id']][1])
            if r['id'] in others and r.get('part_number') == others[r['id']][0] else r for r in records]


def lost_numbers(records):
    """{component id: our number} for parts whose name still has it while Fusion's Part Number does not: Fusion drops a
    number when the design is closed before it is saved (seen live 2026-12-22). Not a linked part: that is numbered in its
    own design. Also the design itself when it notes its number and Fusion has none: taken out of a shared one (ADR-210)."""
    lost = {rec['id']: named['part_number'] for rec, named in zip(records, with_name_fields(records))
            if named.get('number_from_name') and is_vault_number(named['part_number']) and not rec.get('is_linked')
            and (rec.get('part_number') or '').strip() != named['part_number']}
    lost.update((rec['id'], rec['part_number']) for rec in records if 'fusion_number' in rec and not rec.get('is_linked')
                and is_blank(rec['fusion_number'], rec.get('fusion_name') or rec.get('name')))
    lost.update((rec['id'], rec['part_number']) for rec in records if rec.get('old_note') and not rec.get('is_linked'))
    return lost


# Fusion lets several files share one part number; a new number on one of them is given to all of them (Autodesk help).
UNSHARE = ('In Fusion, right-click the part in the Browser, choose Properties, click the three dots beside Part Number and '
           'choose Remove from shared part number. Then click SR Drawing again.')


PUT_BACK = ('It was changed by hand in Fusion. Put %s back there: right-click the part in the Browser, choose Properties, Part Number. '
            'Then click Rebuild.')


def shared_notes(records):
    """[(name, text)] for the parts whose number in Fusion is not the one they have in sparkCAD (ADR-210)."""
    return [(r['name'], 'Fusion shows part number %s, but this part is %s and stays %s. %s' % (
        r['fusion_number'], r['part_number'], r['part_number'],
        PUT_BACK % r['part_number'] if r.get('number_typed') else 'It probably shares its number with another file. ' + UNSHARE))
            for r in records if r.get('fusion_number') and not is_blank(r['fusion_number'], r.get('fusion_name') or r['name'])]


def default_kind(is_root, has_children):
    """ASY for the top of an assembly, SUB for an assembly inside it, PRT for a part (a single-part design too)."""
    if has_children:
        return 'ASY' if is_root else 'SUB'
    return 'PRT'


def is_shop_hardware(rec):
    """True for screws, nuts, washers, O-rings and clamps: SR Fastener's own, or named like one. They exist only inside
    the assembly that uses them, so they are BOM rows and never a sparkCAD item (ADR-201, Daniel 2026-12-22)."""
    name = rec.get('name') or ''
    if rec.get('has_children') and not rec.get('fastener_pn'):
        return False
    return bool(rec.get('fastener_pn') or is_hardware_name(name) or hardware.read_name(name))


def classify(rec):
    """{'source', 'kind', 'needs_number', 'blank'} for one component record.

    Order: the part number itself (a vault number, or one read from
    our own file name, means made; any other number is a maker's number, so bought), then the hardware name rule the engine uses, then made.
    An SR Fastener part is always bought hardware: a parts-list row, never an item (ADR-202).
    A piece of an imported STEP (Fusion's time stamp with _1, _2 on it) is a bought one without its maker's number
    (ADR-195): it takes no number of ours. Clearing Fusion's Part Number makes it ours.
    """
    name = rec.get('name') or ''
    number = (rec.get('part_number') or '').strip()
    blank = is_blank(number, name) and not rec.get('number_from_name')     # a name that IS the number ("FH-200")
    source = 'bought' if rec.get('fastener_pn') else ''      # never an item of ours
    if not source:       # no choice by hand: the number decides, so nobody can tick a part bought (ADR-232)
        if not blank and (is_vault_number(number) or rec.get('number_from_name')):
            source = 'made'
        elif not blank or IMPORT_STAMP_RE.match(number):
            source = 'bought'
        elif is_shop_hardware(rec):
            source = 'bought'
        else:
            source = 'made'
    kind = None
    if source == 'made':
        kind = rec.get('kind_override') or ''
        if kind not in KINDS:
            kind = kind_of_number(number) or default_kind(bool(rec.get('is_root')), bool(rec.get('has_children')))
    # An old number of ours in the name ("FH-201") is shown until the vault gives a real one: sparkCAD holds no item
    # without a vault number, so a drawing that kept it could never be saved there (ADR-174).
    old = bool(rec.get('number_from_name')) and not is_vault_number(number)
    return {'source': source, 'kind': kind, 'needs_number': source == 'made' and (blank or old), 'blank': blank}


def has_number(rec):
    """True when the part's parts-list row has a number: Spark's own in PART NUMBER (a vault number, an SR Fastener or
    hardware code) or the maker's or customer's in MFR P/N (Daniel 2026-12-23, ADR-226). What Fusion fills in by itself
    (is_blank) is no number. This is the one test of "blank" for the drawing's parts list, Save to vault and sparkCAD's
    check at Submit."""
    cells = bom_cells(rec)
    return bool(cells['pn'] or cells['mfr'])


def unnumbered(records):
    """The parts with no number at all, the design itself included, in tree order (ADR-226)."""
    return [rec for rec in with_name_fields(records) if not has_number(rec)]


def counted_as_bought(records):
    """The parts that count as bought only because their Part Number is not one of ours (ADR-202): [{'name', 'number'}].
    An old or customer number on a part Spark makes looks the same, so the engineer sees the list before saving.
    Hardware is left out. The save sends the list to sparkCAD for the approver (ADR-232)."""
    out = []
    for rec in with_name_fields(records)[1:]:
        c = classify(rec)
        row = {'name': rec.get('name') or '', 'number': (rec.get('part_number') or '').strip()}
        if c['source'] == 'bought' and not (rec.get('fastener_pn') or named_hardware(rec)) \
                and row not in out:
            out.append(row)
    return out


def bom_cells(rec):
    """{'pn', 'desc', 'mfr', 'mat'} for one component's BOM row (N4, J7).

    SR Fastener parts: the add-in's universal part number, no MFR P/N, and the add-in's finish name, which already
    says the material ('18-8 Stainless Steel', 'Alloy Steel Black Oxide').
    Bought parts: Fusion's part number is the maker's number, so it goes in MFR P/N and PART NUMBER stays blank.
    Hardware named by type, size and material ("SHCS_M4x0.7x14_A2-70_SS") fills PART NUMBER, DESCRIPTION and
    MATERIAL / FINISH from that name; what the engineer typed in Fusion still wins for the description (ADR-201).
    Made and customer parts: their own number (blank until numbered), no MFR P/N.
    These are the linked values: on the drawing every cell is locked to them except MFR P/N, which an engineer may
    type over and reset to this value (ADR-134).
    """
    name = (rec.get('name') or '').strip()
    desc = (rec.get('description') or '').strip() or name
    mat = '' if rec.get('material_soft') else (rec.get('material') or '').strip()
    fastener_pn = (rec.get('fastener_pn') or '').strip()
    if fastener_pn:
        return {'pn': fastener_pn, 'desc': desc, 'mfr': '', 'mat': (rec.get('finish') or '').strip() or mat}
    c = classify(rec)
    number = '' if c['blank'] else (rec.get('part_number') or '').strip()
    if c['source'] == 'bought':
        said = hardware.read_name(name)
        if said:
            typed = '' if desc in (name, rec.get('fusion_name')) else desc
            return {'pn': said['number'], 'desc': typed or said['desc'], 'mfr': '' if number == said['number'] else number,
                    'mat': said['mat'] or mat}
        return {'pn': '', 'desc': desc, 'mfr': number, 'mat': mat}
    return {'pn': number, 'desc': desc, 'mfr': '', 'mat': mat}


def plan(records):
    """The made components with no vault number, in tree order, each with its kind: what SR Drawing numbers automatically."""
    rows = []
    for rec in records:
        c = classify(rec)
        if c['needs_number']:
            rows.append(dict(rec, kind=c['kind'], source=c['source']))
    return rows


SKIP_LIMIT = 60     # numbers of one kind passed over in one click; the longest run in the hub was 18 (2026-12-24)


def _reserve(client, kind, user, files):
    """One number for each of `files`: the Fusion file it is for, None for a part with no file of its own yet (ADR-325)."""
    more = (files,) if any(files) else ()
    return list(client.reserve(kind, len(files), user, *more) or [])


def _free(numbers, kind, client, user, used, files):
    """The numbers, with each one that a file in the Fusion hub has already replaced by the next one the vault gives: Fusion
    would tie the two files together (ADR-322). A number passed over stays unused."""
    skipped = 0
    while used:
        taken = [i for i, n in enumerate(numbers) if used(n)]
        if not taken:
            break
        skipped += len(taken)
        if skipped > SKIP_LIMIT:
            raise VaultError('the next %d %s numbers are all in use in Fusion already' % (skipped, kind))
        more = _reserve(client, kind, user, [files[i] for i in taken])
        if len(more) != len(taken):
            raise VaultError('vault gave %d %s numbers for %d components' % (len(more), kind, len(taken)))
        for i, n in zip(taken, more):
            numbers[i] = n
    return numbers


def request_numbers(rows, client, user, used=None):
    """{component id: number}, one vault call per kind. Raises VaultError and returns nothing if the vault is
    missing or its answer is short, of the wrong kind, malformed or repeated: no number is ever made up here.
    used(number): true when a file in the Fusion hub has it already; the next one is taken then.

    Every VaultError raised here carries `taken`, {component id: number} of the earlier kinds the vault had already
    handed out before the failing call. Those numbers stay reserved in the vault and are never reissued."""
    out = {}
    try:
        if client is None:
            raise VaultUnavailable('no vault is set up; the drawing stays DRAFT with no number')
        by_kind = {}
        for row in rows:
            by_kind.setdefault(row['kind'], []).append((row['id'], row.get('fusion_file') or None))
        seen = set()
        for kind, asked in by_kind.items():                 # first-seen order, so the tree order is kept
            ids, files = [cid for cid, _file in asked], [name for _cid, name in asked]
            numbers = _reserve(client, kind, user, files)
            if len(numbers) != len(ids):
                raise VaultError('vault gave %d %s numbers for %d components' % (len(numbers), kind, len(ids)))
            for number in _free(numbers, kind, client, user, used, files):
                if kind_of_number(number) != kind:
                    raise VaultError('vault gave %r for a %s component' % (number, kind))
                if number in seen:
                    raise VaultError('vault gave %s twice' % number)
                seen.add(number)
            out.update(zip(ids, numbers))
    except VaultError as e:
        e.taken = dict(out)
        raise
    return out
