"""What changed on a drawing since the one sparkCAD released last, and whether it takes a full rev letter (ADR-319).

Daniel 2026-12-24: a drawing and its model never have different rev letters; "the only exception" is a clerical rev. So only
layout and spelling go out as a decimal (A.01). Everything that changes what the shop makes takes the next letter, on the drawing
and on the model: a tolerance, a note's meaning, the finish, how the part is made, a thread or the flat pattern in Fusion, a weld
symbol. When in doubt it is a letter.

`compare` finds the certain ones itself. Where only the words of a note changed, nobody but the engineer knows what they mean: it
gives the old and the new words, and the answer is kept with the drawing (`answer`), for exactly these words. Plain Python.
"""
import difflib
import hashlib
import json
from collections import Counter

ORDER = ('finish', 'tolerance', 'note', 'process', 'thread', 'flat', 'weld')
CLERICAL, UNKNOWN = 'clerical', 'unknown'
MEANINGS = ('finish', 'note', CLERICAL)
SAID = {'finish': 'the finish', 'tolerance': 'a tolerance', 'note': 'a note', 'process': 'how the part is made', 'thread': 'a thread',
        'flat': 'the flat pattern or cut file', 'weld': 'a weld'}
KEY = 'words_mean'
_LOOSE = ('ref', None)          # a size with only the general tolerance, or none at all: adding or removing it is layout


def _saved(value):
    from .drawingfile import as_saved
    return json.dumps(as_saved(value), sort_keys=True)


def _tol(target):
    """The engineer's own tolerance on an item or size, None without one, 'ref' for a reference size."""
    tol, tols = target.get('tol'), target.get('tols')
    if tol and tol.get('kind') == 'ref' and not tols:
        return 'ref'
    return _saved([tol, tols]) if tol or tols else None


def _zeros(target, text):
    """{number: decimals} of the zeros the engineer added to a dimension, a callout or a size (ADR-326) that show in text()."""
    from .ownsize import set_decimals
    asked = dict(target.get('places') or {})
    if target.get('decimals') is not None:
        asked['size'] = target['decimals']
    shown, out = text() if asked else '', {}
    for part, n in sorted(asked.items()):
        set_decimals(target, part, None)
        if text() != shown:
            out[part] = n
        set_decimals(target, part, n)
    return out


def _printed_own(doc, sheet, el):
    """The typed tolerances and words on single numbers of an item that the sheet prints: a hidden size prints none."""
    from . import ownsize
    from .modelrule import own_of
    if not own_of(el):
        return []
    shown = [ownsize.find(h['el'], h['k'], h['p']) for h in ownsize.drawn(doc, sheet, el)]
    return [own for own in el['own'] if any(own is s for s in shown)]


def _spot(anchor, axes='uv'):
    return [round(float(anchor.get(k) or 0.0), 2) for k in axes]


def _where(el, same_model):
    """What a dimension or callout is on, the same wherever its text stands. On a changed model the edges moved: then it is
    the item itself."""
    anchors = el.get('anchors') or {}
    if not same_model:
        return _saved([el.get('type'), el.get('id')])
    axes = {'h': 'u', 'v': 'v'}.get(el.get('orient'), 'uv')
    return _saved([el.get('view') or (el.get('bind') or {}).get('view'), el.get('type'), el.get('measure'), axes,
                   sorted(_spot(a, axes) + [a.get('cond') or ''] for a in anchors.values()) if anchors else el.get('id')])


def _tolerances(doc, same_model):
    """{what it is on: {its tolerances}} of every size on the drawing."""
    from . import ownsize
    from .smartdim import text_of
    out = {}

    def add(key, target, text):
        said, zeros = _tol(target), _zeros(target, text)                # the decimals pick the row of the tolerance block
        out.setdefault(key, set()).add(_saved([said, zeros]) if zeros and said != 'ref' else said)
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') in ('dim', 'hole'):
                add(_where(el, same_model), el, lambda: text_of(doc, sheet, el))
            for own in _printed_own(doc, sheet, el):
                if any(own.get(k) for k in ('tol', 'tols', 'places')) or own.get('decimals') is not None:
                    add(_saved([el.get('id'), own['k'], [round(float(v), 1) for v in own['p']]]), own, lambda: [
                        h['text'] for h in ownsize.drawn(doc, sheet, el) if ownsize.find(el, h['k'], h['p']) is own])
    return out


def _tolerance_changed(then, now, same_model):
    a, b = _tolerances(then, same_model), _tolerances(now, same_model)
    for key in set(a) | set(b):
        one, other = a.get(key, set()), b.get(key, set())
        if one != other and not ((not one or not other) and (one | other) <= set(_LOOSE)):
            return True
    return False


def _block(doc):
    """The tolerance box as it prints."""
    from .model import resolved_title
    return resolved_title(doc, doc.sheets[0], 1, len(doc.sheets)).get('tol') if doc.sheets else ''


def _target(el):
    """What a leader's tip is on: the edge or the hole, wherever on it the tip stands."""
    tip = (el.get('anchors') or {}).get('a') or {}
    on = sorted([tip['a'], tip['b']]) if tip.get('kind') == 'edge' else [_spot(tip), tip.get('r')]
    return [(el.get('bind') or {}).get('view') or el.get('view'), [[round(float(v or 0), 2) for v in p] if isinstance(p, list) else p for p in on]]


def _pointed(doc):
    """Every note that points at the model: its words with what the tip is on. A flag at another hole asks for something else."""
    from .richtext import plain_text
    notes, out = {n.get('key'): n.get('text') for n in doc.notes}, []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'note_flag':
                out.append([_words(notes.get(el.get('note_key'))), _target(el)])
            elif el.get('type') == 'text_note' and el.get('anchors'):
                out.append([_words(plain_text(el.get('paras') or [])), _target(el)])
    return out


def _pointer_moved(then, now):
    """True when words both drawings have point at something else, or at more or fewer places."""
    a, b = _pointed(then), _pointed(now)
    both = {w for w, _on in a} & {w for w, _on in b} | set(_texts(then)) & set(_texts(now))
    return sorted(_saved(p) for p in a if p[0] in both) != sorted(_saved(p) for p in b if p[0] in both)


def _called_threads(doc):
    """The threads the callouts give. A callout's place and count are layout; the thread itself is not (it is not in the model
    file, so a drawing without it asks for a plain hole)."""
    from .sheetmetal import state

    def said(own):
        return _saved([own.get(k) for k in ('designation', 'class', 'left')] + [round(float(own.get('length') or 0), 2), bool(own.get('through'))])
    out, metal = set(), state(doc.properties)
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'hole':
                own = (el.get('feature') or {}).get('thread')
                if own or el.get('thread'):
                    out.add(said(own) if own else _saved(_words(el['thread'])))
    for call in ((metal or {}).get('holes') or {}).get('calls') or []:       # a bent part's are on its flat pattern sheet (ADR-304)
        if call and not call['see'] and call['rec'].get('thread'):
            out.add(said(call['rec']['thread']))
    return out


def _process(doc):
    """How the part is made: the process note, and the engineer's answers about the sheet."""
    from .model import process_text
    metal = doc.properties.get('sheet_metal') or {}
    answers = {k: v for k, v in (metal.get('answers') or {}).items() if k not in ('flat_side', 'material') and v}
    return _saved([_words(process_text(doc)[0]), answers,
                   [[a.get('check'), a.get('where')] for a in metal.get('accepted') or []]])


def _near(a, b):
    """The same, but for the last digits of a number Fusion worked out again."""
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.005
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(map(_near, a, b))
    return a == b


def _alike(rows, others, same=_near):
    """True when every row has its own like one among the others, in any order."""
    left = list(others)
    for row in rows:
        k = next((i for i, other in enumerate(left) if same(row, other)), None)
        if k is None:
            return False
        left.pop(k)
    return not left


def _thread_changed(then, now, same_model):
    """The threads Fusion says, each with its place: a cosmetic thread is not in the model file. An assembly's are its
    parts' own. On a changed model, which takes the letter itself, a hole moved or got deeper with its thread as it was: only another
    thread counts, or another length (None: it fills its hole)."""
    def same(p, q):
        spec = all((p.get(k) or '') == (q.get(k) or '') for k in ('designation', 'class', 'left')) and _near(p.get('dia'), q.get('dia'))
        if not same_model:
            return spec and _near(p.get('length'), q.get('length'))
        known = p.get('starts') and q.get('starts')          # an older read does not say where a thread starts
        ends = [(p['a'], p['b'])] + ([] if known else [(p['b'], p['a'])])
        return spec and any(_near(e, (q['a'], q['b'])) for e in ends) and _near(p.get('length'), q.get('length'))
    if len(now.bom) > 1 and not now.properties.get('weldment'):
        return False
    a, b = then.properties, now.properties
    return (not _alike(a.get('tapped') or [], b.get('tapped') or [], same) or
            'studs' in a and 'studs' in b and not _alike(a['studs'], b['studs'], same))


def _flat_changed(then, now):
    if (then.properties.get('cut_sketch') or '') != (now.properties.get('cut_sketch') or ''):
        return True             # the engineer's own sketch of what the machine cuts: the model file does not hold it
    a, b = ((d.properties.get('sheet_metal') or {}) for d in (then, now))
    fa, fb = a.get('facts') or {}, b.get('facts') or {}
    if any(not _near(fa.get(k), fb.get(k)) for k in ('thickness', 'radius', 'radii')) or \
            abs(float(fa.get('k') or 0) - float(fb.get('k') or 0)) >= 0.0005:
        return True
    if (a.get('answers') or {}).get('flat_side') != (b.get('answers') or {}).get('flat_side'):
        return True
    one, other = fa.get('flat') or {}, fb.get('flat') or {}

    def edges(flat):
        return [e for loop in flat.get('loops') or [] for e in loop['edges']]

    def same_edge(p, q):
        if p['kind'] != q['kind']:
            return False
        if p['kind'] == 'line':
            return _near([p['a'], p['b']], [q['a'], q['b']]) or _near([p['a'], p['b']], [q['b'], q['a']])
        if p['kind'] == 'curve':
            return _near(p['pts'], q['pts']) or _near(p['pts'], q['pts'][::-1])
        return _near([p['c'], p['r']], [q['c'], q['r']]) and \
            _near(sorted([p.get('a0', 0), p.get('a1', 0)]), sorted([q.get('a0', 0), q.get('a1', 0)]))

    def same_bend(p, q):
        return p['up'] == q['up'] and _near(p['angle'], q['angle']) and (
            _near([p['p0'], p['p1']], [q['p0'], q['p1']]) or _near([p['p0'], p['p1']], [q['p1'], q['p0']]))
    return bool(one) != bool(other) or not _alike(edges(one), edges(other), same_edge) or \
        not _alike(one.get('bends') or [], other.get('bends') or [], same_bend)


def _welds(doc):
    drop = ('id', 'type', 'x', 'y', 'ax', 'ay', 'bind', 'anchors')
    out = [_saved([{k: v for k, v in el.items() if k not in drop}, [_spot(a) for a in (el.get('anchors') or {}).values()]])
           for sheet in doc.sheets for el in sheet.get('elements') or [] if el.get('type') == 'weld']
    all_welds = doc.properties.get('weldment') or {}
    return sorted(out) + [bool(all_welds), all_welds.get('process') or '', all_welds.get('quality') or '']


def _words(text):
    return ' '.join(str(text or '').split()).upper()


def _texts(doc):
    """Counter of everything written in words on the drawing: notes, words round a size, names of ordinates."""
    from .formats import template_for
    from .model import process_text
    from .richtext import plain_text
    from .sheetmetal import flat_notes, part_notes
    from .weldment import notes as weldment_notes
    weldment = doc.properties.get('weldment')
    unsaid = dict(doc.properties, weldment=dict(weldment, process='', quality='')) if weldment else doc.properties    # `_welds` has them
    out = [n.get('text') for n in doc.notes] + list(part_notes(doc.properties)) + list(weldment_notes(unsaid))
    out += list(flat_notes(doc.properties, doc))
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'text_note':
                out.append(plain_text(el.get('paras') or []))
            for target in [el] + _printed_own(doc, sheet, el):
                if el.get('type') in ('dim', 'hole', 'flat_item', 'part_dims', 'part_tables'):
                    out += [target.get(k) for k in ('before', 'after', 'below')]
            out += [e.get('name') for e in el.get('edits') or [] if not e.get('hidden')]
    out += [b.get('text') for size in {s.get('size') or 'B' for s in doc.sheets} for more in (False, True)
            for b in template_for(doc, size, more).get('boxes') or [] if b.get('field') == 'static']
    out = Counter(t for t in map(_words, out) if t)
    out.pop(_words(process_text(doc)[0]), None)         # `_process` has it
    return out


def _signs(text):
    """The numbers and signs in a text: when they differ, it says something else."""
    from .modelrule import numbers
    return sorted(numbers(text)) + sorted(c for c in text if not c.isalnum() and not c.isspace() and c not in '.,;:!-()\'"')


def _pairs(then, now):
    """[(was, now)] of the changed words, each old text beside the new one most like it; '' for one that came or went."""
    gone, new = sorted((then - now).elements()), sorted((now - then).elements())
    out = []
    for text in gone:
        like = difflib.get_close_matches(text, new, 1, 0.5)
        if like:
            new.remove(like[0])
        out.append((text, like[0] if like else ''))
    return out + [('', text) for text in new]


def compare(then, now, same_model=True):
    """{'reasons': [what certainly changed], 'words': [{'was', 'now'}] whose meaning only the engineer knows}. `then`: the
    released drawing (modelrule.settle done)."""
    out = [name for name, of in (('process', _process), ('weld', _welds)) if of(then) != of(now)]
    out += [name for name, changed in (('thread', lambda a, b: _thread_changed(a, b, same_model)), ('flat', _flat_changed)) if changed(then, now)]
    if same_model:      # on another model every place moved, and that is a new letter already
        out += ['thread'] * (_called_threads(then) != _called_threads(now)) + ['note'] * _pointer_moved(then, now)
    if _tolerance_changed(then, now, same_model) or 'process' not in out and _block(then) != _block(now):
        out.append('tolerance')
    words = []
    for was, is_now in _pairs(_texts(then), _texts(now)):
        if _signs(was) != _signs(is_now):
            out.append('note')
        else:
            words.append({'was': was, 'now': is_now})
    return {'reasons': [r for r in ORDER if r in out], 'words': words}


def reason_text(change, props):
    """What the save record says as `letter_reason`: the reasons with commas, 'clerical', or 'unknown' when there is no
    released drawing to compare with (`change` None). Words nobody explained yet count as a changed note."""
    if change is None:
        return UNKNOWN
    why = reasons(change, props)
    if change['words'] and not meaning(props, change['words']):
        why = [r for r in ORDER if r in why or r == 'note']
    return ','.join(why) or CLERICAL


def _of(words):
    return hashlib.sha256(json.dumps(words, sort_keys=True).encode('utf-8')).hexdigest()[:16]


def answer(props, words, meaning):
    """The engineer says what these changed words mean: 'finish', 'note' (it asks for something else) or 'clerical'."""
    if meaning not in MEANINGS:
        raise ValueError('say one of: %s' % ', '.join(MEANINGS))
    props[KEY] = {'is': meaning, 'of': _of(words)}


def meaning(props, words):
    """What the engineer said about exactly these words, or ''."""
    said = (props or {}).get(KEY) or {}
    return said.get('is') or '' if words and said.get('of') == _of(words) else ''


def reasons(change, props):
    """[every reason for a full letter] of a `compare`, the engineer's word on the changed words included."""
    said = meaning(props, change['words'])
    return [r for r in ORDER if r in change['reasons'] or r == said]


def sentence(parts):
    """'A tolerance and a note' for ['a tolerance', 'a note']."""
    text = ' and '.join([', '.join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts)
    return text[:1].upper() + text[1:]
