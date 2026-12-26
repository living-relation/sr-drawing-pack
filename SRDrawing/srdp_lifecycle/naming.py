"""Rename in Fusion (ADR-169, Daniel 2026-12-21): when a made part's Fusion name breaks ADR-090, SR Drawing works out
`<vault number> <description>` by itself and the engineer only approves it.

The description comes from the model, best clue first: Fusion's Description, the component's own name, the parts and
bodies in it. It is turned generic to specific ("motor bracket" -> "BRACKET, MOTOR"); process and material words are
left out (they go in the process note, ADR-166). A name that says nothing ("Component1", "poop") gives no suggestion:
the engineer types one, none is ever made up. Plain Python.
"""
import re

from . import part_numbers, preflight
from .processnote import METAL, PRINT_MATERIALS, PROCESS_WORDS

# What a part can be called. One word alone is a description only when it is one of these; in a longer name the last
# one found is the noun that goes first.
NOUNS = frozenset('''ADAPTER ANCHOR ANGLE ARM ASSEMBLY AXLE BAR BASE BASEPLATE BEAM BEARING BEZEL BLOCK BODY BOLT BOSS
BOX BRACE BRACKET BUMPER BUSHING CABLE CAP CARRIAGE CASE CHANNEL CHASSIS CLAMP CLIP COLLAR COLUMN CONNECTOR COUPLER
COUPLING COVER CRADLE CROSSBAR CROSSMEMBER DECK DISC DISK DIVIDER DOOR DOWEL DRUM DUCT ENCLOSURE FACEPLATE FAN FENDER
FINGER FITTING FIXTURE FLANGE FOOT FORK FRAME GASKET GEAR GRILLE GRIP GUARD GUIDE GUSSET HANDLE HANGER HARNESS HINGE
HOLDER HOOD HOOK HOPPER HOUSING HUB INSERT JAW JIG KNOB KNUCKLE LATCH LEG LENS LEVER LID LINK LOCATOR LUG MANDREL MANIFOLD
MOUNT NAMEPLATE NEST NOZZLE NUT PAD PALLET PANEL PEDESTAL PEG PIN PIPE PISTON PIVOT PLATE PLUG POST PUCK PULLEY RACK
RAIL RAMP RETAINER RIB RING ROD ROLLER SADDLE SCREW SEAL SHAFT SHELF SHELL SHIELD SHIM SHOE SHROUD SKID SKIRT SLEEVE
SLIDER SOCKET SPACER SPINDLE SPOOL SPREADER SPRING SPROCKET STAND STANDOFF STEM STIFFENER STOP STRAP STRUT SUPPORT TAB
TRAY TRUSS TUBE UPRIGHT VALVE VANE WASHER WEDGE WHEEL WINDOW YOKE'''.split())
# Names Fusion or a STEP import gives by itself, and words that say nothing about the part.
EMPTY_WORDS = re.compile(r'^(?:untitled|unsaved|component|comp|body|bodies|solid|part|design|drawing|model|object|item|'
                         r'imported?|sketch|test|testing|temp|tmp|new|copy|step|stp|f3d|stl|sldprt|ipt|the|a|an|'
                         r'print|printed|cut|machined|made|from)?\d*$', re.I)
JOINERS = re.compile(r'\s+(?:for|of|with|to|on)\s+', re.I)
SIDES = ('LEFT', 'RIGHT', 'UPPER', 'LOWER', 'TOP', 'BOTTOM', 'FRONT', 'REAR', 'INNER', 'OUTER', 'LH', 'RH')
MAX_WORDS = 6


def _clean(text):
    """The text without a leading part number, revision words, process words and material words."""
    text = part_numbers.VERSION_RE.sub('', (text or '').strip())
    parsed = part_numbers.parse_name(text)
    if parsed:
        text = parsed['desc']
    text = re.split(r'[|;:/\\<>"?*\n(\[]', text)[0]
    text = part_numbers.DATE_RE.sub(' ', text)
    for _words, rx in PROCESS_WORDS:
        text = rx.sub(' ', text)
    for _process, _name, rx in PRINT_MATERIALS:
        text = rx.sub(' ', text)
    text = re.sub(r'\b\w*(?:%s)\w*\b' % METAL.pattern, ' ', text, flags=re.I)
    text = re.sub(r'\b(?:[2-7]0\d\d(?:[ -]?T\d+)?|3D|sheet[ -]?metal)\b', ' ', text, flags=re.I)    # 6061-T6, 3D
    return re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', re.sub(r'[_\s]+', ' ', text)).strip(' ,.-')


def _words(text):
    out = []
    for word in re.split(r'[ ,]+', text):
        word = word.strip(' .-')
        if word and not EMPTY_WORDS.match(word) and not part_numbers.revision_words(word):
            out.append(word.upper())
    return out


def describe(text, typed=False):
    """"motor bracket" -> "BRACKET, MOTOR": generic to specific, or '' when the text does not describe a part: it needs
    a part noun, or two real words when an engineer typed it as the description."""
    text = _clean(text)
    if ',' in text:                                   # already in order: only tidied
        parts = [' '.join(_words(p)) for p in text.split(',')]
        parts = [p for p in parts if p]
        return ', '.join(parts) if _describes(' '.join(parts).split(), typed) else ''
    pieces = [_words(p) for p in JOINERS.split(text)]
    pieces = [p for p in pieces if p]
    if not _describes([w for p in pieces for w in p], typed):
        return ''
    out = []
    for words in pieces[:2]:
        side = [w for w in words if w in SIDES]
        rest = [w for w in words if w not in SIDES] or side
        if len(rest) > 1 and rest[-1] == 'ASSEMBLY':          # "filament holder assembly" -> HOLDER ASSEMBLY, FILAMENT
            rest = rest[:-2] + [rest[-2] + ' ASSEMBLY']
        at = max([i for i, w in enumerate(rest) if w.split()[0] in NOUNS] or [len(rest) - 1])
        ordered = [rest[at]] + rest[:at][::-1] + rest[at + 1:]
        out += ordered + ([] if rest is side else side)
    return ', '.join(dict.fromkeys(out[:MAX_WORDS]))


def _describes(words, typed):
    return any(w in NOUNS for w in words) or (typed and len([w for w in words if re.search('[A-Z]{3}', w)]) > 1)


def suggest_description(rec):
    """(description, where it came from) for a component record; ('', '') when the model does not say."""
    return _suggested(rec)[:2]


def _suggested(rec):
    """suggest_description, and the number the same text tells this part apart with: "Lug 01" -> '01', '' for none."""
    if rec.get('vault_description'):
        return rec['vault_description'], 'sparkCAD', ''
    for text, source in [(rec.get('description'), "Fusion's description"), (rec.get('name'), 'its file name')] + \
            [(n, 'what is in it') for n in rec.get('inside') or []]:
        found = describe(text, typed=text is rec.get('description'))
        if found:
            return found, source, ([w for w in re.split('[ ,]+', _clean(text)) if w.isdigit()] or [''])[-1]
    return '', '', ''


def new_name(number, description):
    return '%s %s' % (number, tidy(description))


def tidy(description):
    """What the engineer typed, as it goes in the name and in Fusion's Description."""
    return re.sub(r'\s+', ' ', re.sub(r'\s*,\s*', ', ', description or '')).strip(' ,').upper()


def problem(number, description, old='', copied=None):
    """Why this description cannot be used, or ''. old: the name the part has now. copied: (part number, description) of the vault
    item this part was copied from: a new part needs a description of its own (ADR-337)."""
    text = tidy(description)
    if copied and copied[1] and text == tidy(copied[1]):
        return 'type what this new part is: "%s" is %s' % (text, copied[0])
    if not re.search('[A-Z]{2}|[A-Z]/', text):
        return 'type what the part is, like BRACKET, MOTOR'
    if old and text == tidy(old) and not describe(old):
        return '"%s" does not say what the part is' % old
    if re.search(r'[|;:/\\<>"?*]', text):
        return 'leave out | ; : / \\ < > " ? *'
    if part_numbers.parse_name(text):
        return 'leave the part number out of the description'
    left = preflight.name_blockers([{'id': 'x', 'name': new_name(number, text), 'part_number': number,
                                     'description': text, 'material': '-'}])
    return 'leave out the revision, version or date' if left else ''


def proposals(records):
    """[{'id', 'old', 'number', 'description', 'source', 'is_root', 'stops'}]: the names SR Drawing can fix here and the
    descriptions changed on sparkCAD's Data Card (ADR-260), in tree order.
    A blank Description property is fixed in the same window (ADR-296). Not one without a part number yet, a bought part, or a linked one (that is renamed in its own design)."""
    named = {p['id'] for p in preflight.name_blockers(records)}
    stops = named | {r.get('id') for r in records if preflight.no_description(r)}
    bad = stops | {r.get('id') for r in records if r.get('vault_description') or 'copy_ready' in r}
    rows, counted = [], {}
    for rec in records:
        c = part_numbers.classify(rec)
        if rec.get('id') not in bad or rec.get('is_linked') or c['source'] != 'made' or c['blank']:
            continue
        description, source, counted[rec.get('id')] = _suggested(rec)
        copy = {k: rec.get(k) or '' for k in ('copy_of', 'copy_said', 'copy_taken', 'copy_ready')} if 'copy_ready' in rec else {}
        rows.append({**copy, 'id': rec.get('id'), 'old': part_numbers.VERSION_RE.sub('', (rec.get('name') or '').strip()),
                     'number': rec['part_number'].strip(), 'description': description, 'source': source,
                     'is_root': bool(rec.get('is_root')), 'around': rec.get('around') or [],
                     'others_number': rec.get('others_number') or '', 'others_file': rec.get('others_file') or '',
                     'misnamed': rec.get('id') in named, 'stops': rec.get('id') in stops})
    return _told_apart(rows, counted)


def _told_apart(rows, counted):
    """Lug 01 to Lug 10 are not all "LUG": parts that would get one description keep the number of their own names."""
    same = {}
    for row in rows:
        same.setdefault(row['description'], set()).add(counted[row['id']])
    for row in rows:
        number = counted[row['id']]
        if row['description'] and number and len(same[row['description']]) > 1:
            row['description'] += ', ' + number
    return rows
