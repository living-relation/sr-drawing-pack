"""The engineer's own tolerance and words on a size (ADR-295). Every size on a drawing takes them; none has any until the engineer
types it, and the number itself always comes from the model.

A dimension or a hole callout is an item of its own and keeps them on itself: `tol` for its size, `tols` {part: tolerance} for
its other numbers (a counterbore, a depth), `decimals` and `places` {part: decimals} in the same way for the zeros the engineer
adds to a number to pick a tighter row of the tolerance block (ADR-326), and `before`, `after`, `below`. The sizes the drawing writes by itself (an ordinate,
a hole table cell, a slot, boss or corner radius callout, a bend table cell) belong to one item; that item keeps
    own  [{'k': which kind, 'p': [numbers that tell it from its neighbours, model units], and the same fields}]
and the size is called '<item>|<kind>|<numbers>'. While an item is drawn it notes each such size on the canvas (`hit`).
"""
from .annotate import TEXT_FIELDS, dim_text, tol_phrase
from .features import num
from .units import degrees_text, from_mm, places_text, printed

NEAR = 0.05             # model units: the size is the same one after a small model change


def ident(el, k, p):
    return '%s|%s|%s' % (el.get('id'), k, ','.join('%.4f' % v for v in p))


def find(el, k, p):
    """What the engineer typed on this size of an item, or {}."""
    return next((o for o in (el or {}).get('own') or [] if o['k'] == k and len(o['p']) == len(p)
                 and all(abs(a - b) < NEAR for a, b in zip(o['p'], p))), {})


def tol_of(own, part='size'):
    return (own or {}).get('tol') if part == 'size' else ((own or {}).get('tols') or {}).get(part)


def decimals_of(own, part='size'):
    """The decimals the engineer asked for on one number, or None."""
    return (own or {}).get('decimals') if part == 'size' else ((own or {}).get('places') or {}).get(part)


def sized(own, part, value_mm, units, props=None, prefix='', decimals=None, kind=None, where=None):
    """A length as printed, with the decimals and the tolerance the engineer typed on it, on one line."""
    asked = decimals_of(own, part)
    text = num(value_mm, units, decimals if asked is None else asked, kind, where)
    if asked is not None and getattr(units, 'least', None) is None:         # a drawing from before the model gave the decimals
        text = num(value_mm, units, decimals, kind, where)
        if asked > len(text.partition('.')[2]):
            longer = places_text(from_mm(value_mm, units), asked)
            text = longer[1:] if units == 'in' and longer.startswith('0.') else longer
    tol = tol_of(own, part)
    if not tol:
        printed(text, units)
        return prefix + text
    return dim_text(text, tol, prefix, props=props or {'units': units}, exact=from_mm(value_mm, units)).replace('\n', ' / ')


def angled(own, part, degrees):
    """An angle as printed ('90°') with its own tolerance."""
    from .render import _with_degrees
    text = degrees_text(degrees, decimals_of(own, part))
    tol = tol_of(own, part)
    return _with_degrees(dim_text(text, tol)).replace('\n', ' / ') if tol else text + '\u00b0'


def phrased(own, part, text):
    """A name that is not a number (a thread) with the tolerance typed on it."""
    tol = tol_of(own, part)
    return '(%s)' % text if tol and tol['kind'] == 'ref' else ' '.join(t for t in (text, tol_phrase(tol)) if t)


def worded(own, text):
    """The engineer's own words round a size that has one line only."""
    return ' '.join(t for t in ((own or {}).get('before'), text, (own or {}).get('after'), (own or {}).get('below')) if t)


def hit(sh, el, k, p, text, box, parts=(('size', 'Size', False),)):
    """Note a size drawn at `box`. parts: (id, name, True for an angle) of each number that takes a tolerance, and a fourth, False,
    for one that takes no added zeros: a thread's name, a bend's allowance and deduction (ADR-326)."""
    sh.sizes.append({'id': ident(el, k, p), 'el': el, 'k': k, 'p': list(p), 'text': text, 'box': [round(float(v), 3) for v in box],
                     'parts': parts})


def drawn(doc, sheet, only=None):
    """The sizes a sheet's items write by themselves, as noted while drawing them."""
    from .canvas import Sheet
    from . import flatsheet, partdims
    from .savedwords import keep_items
    sh = Sheet()
    for el in sheet.get('elements') or []:
        if only is None or el is only:
            start = len(sh.items), len(sh.sizes), len(sh.ordinates)
            if el.get('type') == 'flat_item':
                flatsheet.draw_item(sh, doc, sheet, el)
            elif el.get('type') in ('part_dims', 'part_tables'):
                partdims.draw_item(sh, doc, sheet, el)
            keep_items(doc, sh, el, *start)
    return sh.sizes


def part_rows(own, parts):
    return [{'id': p[0], 'name': p[1], 'angle': p[2], 'tol': tol_of(own, p[0]), 'decimals': decimals_of(own, p[0]), 'zeros': takes_zeros(p)} for p in parts]


def takes_zeros(part):
    return tuple(part[3:]) != (False,)


def readouts(doc, sheet):
    """[{id, text, box, parts, before, after, below}] of those sizes, for a click in the editor."""
    out = []
    for h in drawn(doc, sheet):
        own = find(h['el'], h['k'], h['p'])
        out.append(dict({'id': h['id'], 'text': h['text'], 'box': h['box'], 'parts': part_rows(own, h['parts'])},
                        **{k: own.get(k) or '' for k in TEXT_FIELDS}))
    return out


def resolve(doc, name):
    """(sheet, item, the size as noted) of a size by its id. ValueError when the drawing has no such size now."""
    from .model import find_element
    sheet, el = find_element(doc, str(name).split('|', 1)[0])
    h = next((h for h in drawn(doc, sheet, el) if h['id'] == name), None) if el is not None else None
    if h is None:
        raise ValueError('no size %r on the drawing' % name)
    return sheet, el, h


def put(el, h, change):
    """Apply change(own entry) to one size; an entry with nothing typed left is taken off."""
    old = find(el, h['k'], h['p'])
    new = dict(old or {'k': h['k'], 'p': h['p']})
    change(new)
    rest = [o for o in el.get('own') or [] if o is not old]
    el['own'] = rest + ([new] if len(new) > 2 else [])
    if not el['own']:
        del el['own']


def set_tol(target, part, tol):
    """Put a checked tolerance (or None) on one number of an item or of an `own` entry."""
    _set(target, part, tol, 'tol', 'tols')


def set_decimals(target, part, decimals):
    _set(target, part, decimals, 'decimals', 'places')


def _set(target, part, value, first, others):
    if part == 'size':
        target.pop(first, None)
        if value is not None:
            target[first] = value
        return
    rest = {k: v for k, v in (target.get(others) or {}).items() if k != part}
    if value is not None:
        rest[part] = value
    target.pop(others, None)
    if rest:
        target[others] = rest


def lost(doc):
    """[(sheet, item, what was typed)] whose size is gone from the model: it no longer prints."""
    out = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('own'):
                have = [find(el, h['k'], h['p']) for h in drawn(doc, sheet, el)]
                out += [(sheet, el, worded(o, _typed(o))) for o in el['own'] if not any(o is x for x in have)]
    return out


def _typed(own):
    tols = [tol_phrase(t) for t in [own.get('tol')] + list((own.get('tols') or {}).values()) if t]
    return ' '.join(tols + ['%d DECIMALS' % n for n in [own.get('decimals')] + list((own.get('places') or {}).values()) if n is not None])
