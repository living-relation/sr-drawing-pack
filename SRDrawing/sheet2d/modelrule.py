"""The drawing never says anything else than the model (ADR-319, Daniel 2026-12-24: "The drawing may not control any physical
attributes of the model. Everything that comes from the model must be driven only by the model").

What an engineer adds is typed and stays: a tolerance, a note, words round a size, the maker's number of a bought part. A
size, thread, depth, material or quantity is never typed: `settle` turns old typed numbers back into the model's, and
`check_words` refuses a number in the words round a size. Plain Python.
"""
import re

_NAMED = ('HOLE', 'SLOT', 'EDGE', 'BOSS', 'FACE', 'NOTE', 'SHEET', 'SHT', 'VIEW', 'DETAIL', 'SECTION', 'ITEM', 'STEP', 'ZONE',
          'DATUM', 'FLAG', 'SIDE', 'STATION', 'PIN', 'BEND', 'ROW', 'COLUMN', 'TAB', 'POCKET', 'PORT', 'GROUP', 'SETUP', 'SURFACE',
          'CORNER', 'PATTERN', 'POSITION', 'KC', 'CTQ', 'KPC')
_COUNTED = ('X', '\u00d7', 'PL', 'PLC', 'PLCS', 'PLACE', 'HOLE', 'SLOT', 'EDGE', 'FACE', 'SIDE', 'CORNER', 'BOSS', 'END', 'TAB', 'BEND',
            'THREAD')
_STANDARD = r'(?:ISO|ASME|ANSI|DIN|ASTM|SAE|AMS|JIS|AWS|EN|NAS|MIL)'
# Numbers that say nothing about the shape: how many, which one, a standard's own number, roughness, hardness, a percentage
# and the zone behind a geometric tolerance symbol.
_FREE = re.compile('|'.join((
    r'\b%s(?:[\s/-]+(?:EN|ISO|STD|SPEC|[A-Z]{1,3}))*[\s/-]*[A-Z]{0,2}\d[\w.\-:]*' % _STANDARD,
    r'\bR(?:A|Z|MAX)\s*\d+(?:\.\d+)?',
    r'\b(?:HRC|HRB|HV|HB)\s*\d+(?:\s*-\s*\d+)?', r'\b\d+(?:\s*-\s*\d+)?\s*(?:HRC|HRB|HV|HB)\b',
    r'\b\d+\s*%',
    '[\u2316\u23e5\u23ca\u2225\u25cb\u232d\u25ce\u2197\u2330\u23e4\u2313\u2312\u2220]\\s*\u2300?\\s*\\d+(?:[.,]\\d+)?',
    r'\b(?:%s)S?(?:\s+NO\.?)?\s+\d{1,3}(?:\s*(?:,|&|AND|-)\s*\d{1,3})*\b(?![.,]\d)' % '|'.join(_NAMED),
    r'(?<![\w.,/-])\d{1,3}\s*(?:%s)S?\b(?!\s*[\d\u2300])' % '|'.join(_COUNTED),
)), re.I)
_NUMBER = re.compile(r'\d')
TYPED = ('The number in "%s" is not the model\'s. A size, thread or depth comes from the model only: change it in Fusion, then click '
         'Rebuild. A tolerance goes in the Tolerance box.')


def has_size(text):
    """True when the words hold a number that could be read as a size, a thread or a depth."""
    return bool(_NUMBER.search(_FREE.sub(' ', str(text or ''))))


def check_words(text):
    """The engineer's words round a size, or ValueError when they give a number the model gives."""
    if has_size(text):
        raise ValueError(TYPED % text)
    return text


def numbers(text):
    """Every number in a text, as written."""
    return re.findall(r'\d*\.?\d+', str(text or ''))


def same_numbers(typed, ours):
    """True when a reworded note gives no number the drawing's own words do not give."""
    left = numbers(ours)
    for n in numbers(typed):
        if n not in left:
            return False
        left.remove(n)
    return True


def own_of(el):
    """The words and tolerances the engineer put on single numbers of an item (ownsize); a view's `own` is its own scale."""
    return el['own'] if isinstance(el.get('own'), list) else []


def _limits(el):
    """[(holder, key)] of the limits typed as two full sizes on an item."""
    out = []
    for target in [el] + own_of(el):
        out += [(target, 'tol')] if _full(target.get('tol')) else []
        out += [(target['tols'], part) for part, tol in (target.get('tols') or {}).items() if _full(tol)]
    return out


def _full(tol):
    return bool(tol) and tol.get('kind') == 'limits' and 'upper' in tol


def settle(doc):
    """What was typed over the model's numbers goes back to the model's. Two full limits become their distance from the size
    they stand on, so they follow it; a typed value on a size tied to the model goes. Returns [what changed]."""
    from . import ownsize, weldment
    said = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'dim' and el.get('anchors') and el.get('value') not in (None, '') and _over(doc, sheet, el):
                said.append('%s now prints the size of the model, not %s' % (el['id'], el.pop('value')))
            typed = _limits(el)
            for target, key in typed:
                target[key] = dict(target[key], _seen=[])
            if not typed:
                continue
            if el.get('type') in ('dim', 'hole'):
                from .smartdim import _text_of
                _text_of(doc, sheet, el)
            else:
                ownsize.drawn(doc, sheet, el)
            for target, key in typed:
                tol = dict(target[key])
                seen = tol.pop('_seen')
                if seen:
                    up, lo = tol.pop('upper'), tol.pop('lower')
                    tol.update(plus=round(up - seen[0], 4), minus=round(seen[0] - lo, 4))
                target[key] = tol
    weldment.follow_material(doc)
    return said


def _over(doc, sheet, el):
    """True when the value kept with a dimension is not the size its model points give."""
    from .anchors import measure
    from .units import from_mm, shown_units
    size = measure(doc, sheet, el)
    if size is None:
        return False
    text = str(el['value']).strip()
    try:
        typed = float(text)
    except ValueError:
        return True
    if el.get('measure') != 'angle':
        size = from_mm(size, shown_units(doc.properties))
    places = len(text.split('.')[1]) if '.' in text else 0
    return abs(typed - float(size)) > 0.5 * 10 ** -places + 1e-3


def problems(doc):
    """What still says something else than the model and only the engineer can put right, one line each: it stops the save."""
    out = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            texts = [t for target in [el] + own_of(el) for t in (target.get(k) for k in ('before', 'after', 'below'))]
            texts += [e.get('name') for e in el.get('edits') or []]
            if el.get('type') in ('dim', 'hole', 'part_dims', 'part_tables', 'flat_item'):
                out += ['the words "%s" beside a size hold a number that is not the model\'s: change them' % t
                        for t in texts if t and has_size(t)]
            if _limits(el):
                out.append('the limits on %s stand on no size of the model: set them again' % el.get('id'))
    return out


def outside_threads(doc):
    """The threads on the outside of the part that no words on the drawing give: no view shows one, so the shop would not cut it."""
    from .drawingdiff import _texts
    said = ' | '.join(_texts(doc)).replace(' ', '')
    kinds = {}
    for t in doc.properties.get('studs') or []:
        kinds[t['designation'], t.get('class') or ''] = kinds.get((t['designation'], t.get('class') or ''), 0) + 1
    return ['The model has an outside thread, %s%s%s, that is not on the drawing yet: add a note with an arrow to it' % (
        '%dX ' % n if n > 1 else '', name, ' - ' + cls if cls else '') for (name, cls), n in sorted(kinds.items())
        if not re.search(re.escape(name.upper().replace(' ', '')) + r'(?!\.?\d)', said)]


def rounded(doc):
    """[line] for each size set to fewer decimals than the model's size needs, for Checks. The engineer keeps the choice."""
    from .render import value_text
    out = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') != 'dim' or el.get('decimals') is None or not el.get('anchors') or el.get('value') not in (None, ''):
                continue
            bare = {k: v for k, v in el.items() if k != 'tol'}
            shown, ours = value_text(doc, sheet, bare), value_text(doc, sheet, {k: v for k, v in bare.items() if k != 'decimals'})
            a, b = numbers(shown.split('(')[0]), numbers(ours.split('(')[0])
            if a and b and [float(v) for v in a] != [float(v) for v in b] and len(a[-1]) < len(b[-1]):
                out.append('%s is rounded: the model says %s' % (shown.split('\n')[0], ours.split('\n')[0]))
    return out
