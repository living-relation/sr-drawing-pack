"""Sheet metal parts: what the model says, what the engineer answered, and what the drawing prints (ADR-158).

The rules are handbuilt-cad DRAWING-RULES 74-86, 99 and 100 (read-only source, ADR-009; the owner's template, 2026-12-21).
The drawing keeps this in properties['sheet_metal']:

    facts    read from the Fusion model (fusion_read.sheet_metal_facts), model mm: material and rule names, thickness,
             K, inside radii, and the flat pattern's outline, cutouts and bend lines
    answers  the engineer's: stock ('sheet' or 'bar'), gauge ('16 GA' or 'nonstandard'), cut (laser, punch,
             waterjet, plasma, saw, machined ...), mode ('draft' or 'override', for a model that fails the checks), flat_side
             ('same', 'opposite' or 'unknown': against the top view, asked when the drawing cannot tell; ADR-274)
    notes    what the engineer typed over or added to the generated notes
    bend_ends a slanted bend line has both its ends placed; absent: a drawing from before ADR-266, as it was issued
    bend_names the flat pattern sheet as handbuilt-cad 8fd1bf9a4fb3 draws it (ADR-273, ADR-274); absent: a drawing from before, as it was issued
    cut_words  slots and cut-outs are called out and placed as handbuilt-cad's rule 81a says (ADR-308); absent: a drawing from before
    bend_places a size that depends on a bend prints the normal decimals (ADR-326); absent: a drawing from before
    unfolded the blank worked out from the bent model itself (vieweng.unfold, ADR-268): {'flat', 'radii', 'warnings'} or
             {'error'}; it is drawn when Fusion has no flat pattern, and compared with Fusion's when it has one
    accepted the shape limits the engineer accepted by name (rule 99): [{'check', 'where', 'by', 'date', 'reason'}]

Everything printed (MATERIAL, the tolerance block, notes, the bend table, the numbered problems) is worked out from
those every time, so a changed answer or a changed model never leaves an old line behind. The drawing never
changes the model: a model that fails a check is flagged, and the engineer fixes it, prints a marked draft, or draws
it as modeled with no tolerances, or accepts a hole, flange or relief limit by name, one at a time (rule 99).

Plain Python: no Fusion, no OCP.
"""
import datetime
import hashlib
import json
import math

from . import bendplaces, cutouts
from . import gauges as G
from .features import num
from .modelrule import same_numbers
from .units import bent, degrees_text, shown_units, tight

KEY = 'sheet_metal'
NONSTANDARD = 'nonstandard'
STOCK = (('sheet', 'Sheet'), ('bar', 'Flat bar'))
MODES = ('draft', 'override')
GRAIN = {'x': 'Across the sheet', 'y': 'Up the sheet'}     # only the engineer knows it (rule 85, ADR-313)
FLAT_SIDES = {'same': 1, 'opposite': -1}
DRAFT_STAMP = 'DRAFT - NOT FOR FABRICATION'
DRAFT_NOTE = ('DRAFT: THE MODEL FAILS SHEET METAL CHECKS. FIX THE NUMBERED PROBLEMS ON THE FLAT PATTERN SHEET, '
              'THEN REDRAW.')
OVERRIDE_NOTE = 'DRAWN AS MODELED ON REQUEST: NOT CHECKED TO SHEET METAL STANDARDS. NO TOLERANCES OR STANDARDS APPLY.'
RELIEF_PAST_IN = .020       # a bend relief runs at least this far past the bend zone (rule 86)
LONG_BEND_MM = 24 * G.IN    # longer bends get the wider angle tolerance (rule 77)
ARC_STEP = math.radians(5)


# ---------------------------------------------------------------- state
def data_of(props):
    """{'facts', 'answers'} of a sheet metal drawing, or None."""
    d = (props or {}).get(KEY)
    return d if isinstance(d, dict) and isinstance(d.get('facts'), dict) else None


_CACHE = {}


def state(props):
    """Everything the drawing needs, or None when the part is not sheet metal. Keys: facts, answers, material, row,
    k, radius, bends, blank, problems (still open), accepted, lost (acceptances that match no problem now), mode (None, 'draft', 'override'), questions, open (the first unanswered)."""
    d = data_of(props)
    if d is None:
        return None
    units = shown_units(props)
    taps = props.get('tapped')
    key = hashlib.sha1(json.dumps([d, units, taps], sort_keys=True).encode('utf-8')).hexdigest()
    if key not in _CACHE:
        if len(_CACHE) > 16:
            _CACHE.clear()
        _CACHE[key] = dict(_resolve(d, units, taps), key=key, bend_ends=bool(d.get('bend_ends')), named=bool(d.get('bend_names')), cuts=bool(d.get('cut_words')),
                           bend_places=bool(d.get('bend_places')))
    return _CACHE[key]


def _resolve(d, units, taps=None):
    facts, answers, own = d['facts'], d.get('answers') or {}, d.get('unfolded') or {}
    accepted = d.get('accepted') or []
    t_mm = float(facts['thickness'])
    material = G.material_from_model(facts.get('material'), facts.get('rule'))       # the model's own, never picked here (ADR-319)
    questions = [_material_question(facts)] if material is None else []
    cut = answers.get('cut') if answers.get('cut') in G.CUT_PROCESSES else None
    flat = facts.get('flat') or own.get('flat')
    bends, blank = placed_flat(flat) if flat else ([], None)
    if len(facts.get('radii') or []) > 1 and facts.get('flat') and own.get('flat'):
        from .flatface import bend_radii_of
        for b, r in zip(bends, bend_radii_of(facts['flat'], own['flat'])):
            b['r'] = r
    row, hits = None, []
    stock = _stock(answers, material, cut)
    if answers.get('stock') or cut in ('saw', 'machined') or (material and not G.MATERIALS[material['key']]['table']):
        questions.append({'key': 'stock', 'text': 'What is the blank cut from? Flat bar prints its thickness x width.',
                          'answer': stock, 'suggest': 'bar', 'choices': [list(c) for c in STOCK]})
    if material and stock == 'bar':
        row = _bar_row(material, t_mm, bends, blank)
    elif material and not G.MATERIALS[material['key']]['table']:       # no size list to match: the model's own thickness
        row = G.nonstandard_row(material, t_mm) if stock else None
    elif material:
        hits = G.match_gauge(material, t_mm)
        pick = answers.get('gauge')
        if pick == NONSTANDARD and not hits:
            row = G.nonstandard_row(material, t_mm)
        elif pick and any(r['name'] == pick for r in hits):
            row = next(r for r in hits if r['name'] == pick)
        elif len(hits) == 1:
            row = hits[0]
        if row and not row.get('nonstandard'):
            row = G.as_modeled(row, t_mm)
        if len(hits) != 1:
            questions.append(_gauge_question(material, t_mm, hits, row, units, _bar_width(bends, blank)))
    questions.append({
        'key': 'cut', 'text': 'How is the flat blank cut? It sets the tolerance on cut edges and holes.',
        'answer': cut, 'suggest': 'laser',
        'choices': [[k, G.CUT_LABELS[k]] for k in G.CUT_PROCESSES]})
    radii = [float(r) for r in facts.get('radii') or [] if r]
    own_radii = own.get('radii') or []
    radius = float(facts['radius']) if facts.get('radius') else radii[0] if radii else own_radii[0] if len(own_radii) == 1 else None
    usual = G.MATERIALS[material['key']]['k'] if material else None
    k = float(facts['k']) if facts.get('k') else usual or 0.4
    st = {'facts': facts, 'answers': answers, 'material': material, 'row': row, 't_mm': t_mm, 'cut': cut, 'k': k,
          'k_from': 'model' if facts.get('k') else 'usual' if usual else None, 'radius': radius, 'bends': bends, 'blank': blank,
          'questions': questions, 'mode': None, 'units': units, 'flat': flat, 'unfolded': own,
          'from_model': bool(own.get('flat')) and not facts.get('flat')}
    st['problems'], st['accepted'], st['lost'] = _split_accepted(
        model_problems(st, units) if row else [], accepted)
    st['face'] = _face(st) if blank else None
    if d.get('bend_names') and blank and st['face'] is None:
        side = _side_question(st, answers.get('flat_side'))
        questions.append(side)
        st['face'] = FLAT_SIDES.get(side['answer'])
    # what the sheet says of the model's holes; None for a drawing from before they were kept (ADR-304)
    from . import flatface
    st['holes'] = flatface.hole_calls(st, taps) if blank and own.get('holes') is not None else None
    if st['problems']:
        mode = answers.get('mode') if answers.get('mode') in MODES else None
        questions.append({
            'key': 'mode', 'answer': mode, 'suggest': 'fix',
            'text': 'The model fails %d sheet metal check%s. The drawing never changes the model. What do you want to '
                    'do?' % (len(st['problems']), '' if len(st['problems']) == 1 else 's'),
            'list': [problem_text(p, units) for p in st['problems']],
            'choices': [['fix', 'Fix the model in Fusion, then click Rebuild'],
                        ['draft', 'Print a marked draft that shows each problem'],
                        ['override', 'Draw it as modeled, with no tolerances or standards']]})
        st['mode'] = mode or 'draft'        # unanswered: never looks releasable
    st['open'] = next((q['key'] for q in questions if not q['answer']), None)
    return st


def _stock(answers, material, cut):
    """'sheet', 'bar' or None (unanswered). A sawn blank is bar and any other is sheet unless the engineer says; copper
    comes as both, so it is asked (rule 75)."""
    if answers.get('stock') in dict(STOCK):
        return answers['stock']
    if cut == 'saw':
        return 'bar'
    return 'sheet' if material and G.MATERIALS[material['key']]['table'] else None


def _bar_width(bends, blank):
    """The width of the bar the blank is cut from: bends run across a bar, so it is the blank's size along the bend lines;
    else the short side. None with no flat pattern."""
    if blank is None:
        return None
    across = {b['upright'] for b in bends if not b['skew']}
    upright = across.pop() if len(across) == 1 else blank['w'] >= blank['h']
    return blank['h'] if upright else blank['w']


def _bar_row(material, t_mm, bends, blank):
    width = _bar_width(bends, blank)
    return G.bar_row(material, t_mm, width) if width else None


def _material_question(facts):
    """Not one to answer on the drawing: only Fusion says what the part is made of (ADR-319)."""
    named = ' / '.join(x for x in (facts.get('material'), facts.get('rule')) if x)
    return {'key': 'material', 'answer': None, 'suggest': None, 'choices': [],
            'text': '%s Set the material and the sheet metal rule in Fusion to the same one of these, then click Rebuild: %s.' % (
                'The model says "%s", which is not one sheet material SR Drawing knows.' % named if named
                else 'The model has no material set.', ', '.join(m['name'] for m in G.MATERIALS.values()))}


def _gauge_question(material, t_mm, hits, row, units, bar=None):
    units = tight(units)        # a gauge is told apart by its third decimal
    t = num(t_mm, units)
    if hits:
        return {'key': 'gauge', 'answer': row['name'] if row else None, 'suggest': hits[0]['name'],
                'text': 'The model is %s thick, which fits more than one standard size. Which one?' % t,
                'choices': [[r['name'], '%s (%s)' % (r['name'], num(r['t_mm'], units))] for r in hits]}
    near = sorted(G.gauges(material), key=lambda r: abs(r['t_mm'] - t_mm))[:2]
    return {'key': 'gauge', 'answer': NONSTANDARD if row else None, 'suggest': None,
            'text': 'The model is %s thick, which is not a standard %s size. The nearest are %s. Change the '
                    'thickness in Fusion, or confirm this one is right.' % (
                        t, material['words'], ' and '.join('%s (%s)' % (r['name'], num(r['t_mm'], units)) for r in near)),
            'choices': [[NONSTANDARD, 'Keep %s: it is a nonstandard thickness' % t]] + (
                [['bar', 'It is flat bar, %s' % G.bar_size(t_mm, bar, units)]] if bar else [])}


def _side_question(st, said):
    """Asked only when the flat pattern and the bent model cannot be laid over each other (rule 80, ADR-274)."""
    choices = [['same', 'The same side as the top view'], ['opposite', 'The opposite side'],
               ['unknown', 'Neither, or I cannot tell: print it as not confirmed']]
    return {'key': 'flat_side', 'answer': said if said in dict(choices) else None, 'suggest': None, 'choices': choices,
            'text': 'Which side of the part does the flat pattern sheet show? Compare it with the top view. The bend directions '
                    'are read from that side.'}


def answer(doc, key, value):
    """Keep one answer. value None or 'fix' (for mode) clears it."""
    d = data_of(doc.properties)
    if d is None:
        raise ValueError('this drawing is not a sheet metal part')
    if (key, value) == ('gauge', 'bar'):        # the odd thickness is a bar's, not a sheet's
        key = 'stock'
    if key == 'material':
        raise ValueError('the material comes from the model: set it in Fusion, then click Rebuild')
    allowed = {'grain': set(GRAIN), 'stock': set(dict(STOCK)), 'cut': set(G.CUT_PROCESSES),
               'mode': set(MODES) | {'fix'}, 'flat_side': set(FLAT_SIDES) | {'unknown'}}
    if key == 'gauge':
        ok = value in (None, '', NONSTANDARD) or any(value == r[0] for m in G.MATERIALS.values() for r in m['table'])
    elif key in allowed:
        ok = value in (None, '') or value in allowed[key]
    else:
        raise ValueError('answer one of: stock, gauge, cut, mode, flat_side, grain')
    if not ok:
        raise ValueError('%r is not a choice for %s' % (value, key))
    answers = dict(d.get('answers') or {})
    if value in (None, '', 'fix'):
        answers.pop(key, None)
    else:
        answers[key] = value
    if key == 'stock':
        answers.pop('gauge', None)          # the sizes differ per metal
    doc.properties[KEY] = dict(d, answers=answers)
    return state(doc.properties)


ABOUT_SHAPE = ('mode', 'flat_side')     # what the engineer said about the shape before it changed


def _kept(answers):
    return {k: v for k, v in (answers or {}).items() if k not in ABOUT_SHAPE}


def forget_side(doc):
    """The model changed: which side its flat pattern shows is asked again when it still cannot be told."""
    d = data_of(doc.properties)
    if d is not None and (d.get('answers') or {}).get('flat_side'):
        doc.properties[KEY] = dict(d, answers={k: v for k, v in d['answers'].items() if k != 'flat_side'})


def set_facts(doc, facts):
    """Facts from a new Fusion read. The answers stay, except those about the shape (ABOUT_SHAPE), which are asked again.
    Returns True when the model changed."""
    d = data_of(doc.properties)
    if not facts:
        return False
    if d is not None and d['facts'] == facts:
        return False
    answers = _kept((d or {}).get('answers'))
    doc.properties[KEY] = dict({k: v for k, v in (d or {}).items() if k != 'unfolded'}, facts=facts, answers=answers)
    return True


def set_unfolded(doc, got):
    """Keep what `vieweng.unfold.unfold_step` made of the bent model. Laid flat again and different: new problems are asked
    about again, as in `set_facts`."""
    from .drawingfile import as_saved
    d = data_of(doc.properties)
    if d is not None and got:
        shape = lambda u: as_saved({k: v for k, v in u.items() if k not in ('holes', 'bores', 'sizes', 'angled')})        # kept for the words
        if d.get('unfolded') and shape(d['unfolded']) != shape(got):
            d = dict(d, answers=_kept(d.get('answers')))
        doc.properties[KEY] = dict(d, unfolded=got)


def needs_unfolding(props):
    """True for a sheet metal part whose bent model was not unfolded yet (a drawing from before ADR-268, or a new model) and
    that has no flat pattern to draw."""
    d = data_of(props)
    return d is not None and not d['facts'].get('flat') and not d.get('unfolded')


def accept(doc, args):
    """Accept one shape limit by name: check and where (as `summary` gives them), by (initials) and reason. on false
    takes an acceptance back. A bad angle or a blank that fits no sheet cannot be accepted (rule 99)."""
    from .settings import check_initials
    d = data_of(doc.properties)
    if d is None:
        raise ValueError('this drawing is not a sheet metal part')
    check, where = str(args.get('check') or ''), args.get('where')
    kept = [a for a in d.get('accepted') or [] if not (a['check'] == check and _near(a['where'], where))]
    if args.get('on', True):
        st = state(doc.properties)
        if not any(_acceptable(p) and _check(p) == check and _near(p['where'], where) for p in st['problems']):
            raise ValueError('this problem is not on the open list, or it cannot be accepted')
        reason = ' '.join(str(args.get('reason') or '').split())
        by = check_initials(args.get('by') or '')
        if not reason:
            raise ValueError('Type why it is right as designed.')
        kept.append({'check': check, 'where': [round(float(v), 3) for v in where], 'by': by,
                     'date': datetime.date.today().isoformat(), 'reason': reason})
    elif len(kept) == len(d.get('accepted') or []):
        raise ValueError('no such acceptance')
    doc.properties[KEY] = dict(d, accepted=kept)
    return state(doc.properties)


def _check(p):
    """What an acceptance names: the problem's whole line with its measured values, always in mm so that a change of
    units keeps it. A changed size reads differently and is asked about again."""
    return problem_text(p, 'mm')


def _acceptable(p):
    """Only a shape limit at a place: never a bad angle or the sheet size (rule 99)."""
    return bool(p.get('where'))


def _near(a, b):
    return bool(a and b) and len(a) == len(b) == 2 and max(abs(float(x) - float(y)) for x, y in zip(a, b)) <= .05


def _split_accepted(problems, accepted):
    """(still open, accepted, acceptances that match no problem as it is measured now)."""
    left, taken, used = [], [], []
    for p in problems:
        a = next((a for a in accepted if _acceptable(p) and a['check'] == _check(p) and _near(a['where'], p['where'])), None)
        if a is None:
            left.append(p)
        else:
            used.append(a)
            taken.append(dict(p, by=a['by'], date=a['date'], reason=a['reason']))
    return left, taken, [a for a in accepted if a not in used]


def accepted_text(p, units):
    return '%s. ACCEPTED %s %s' % (problem_text(p, units, accepted=True), p['by'], p['date'])


ASKED = {'material': 'material', 'stock': 'sheet or bar', 'gauge': 'thickness', 'cut': 'how it is cut', 'flat_side': 'which side the flat pattern shows'}


def release_problems(props):
    """Why this drawing is not a release drawing yet: [] when it may go to the vault (rule 99)."""
    st = state(props)
    if st is None:
        return []
    if st['open'] == 'material':
        return [st['questions'][0]['text'].rstrip('.')]
    if st['open'] and st['open'] != 'mode':
        return ['answer the sheet metal questions first (%s): on the Sheet tab, click Answer the open question' % ', '.join(
            ASKED[q['key']] for q in st['questions'] if not q['answer'] and q['key'] != 'mode')]
    if not st['flat']:
        why = st['unfolded'].get('error')
        return ['%s; in Fusion use Create Flat Pattern, then click Rebuild' % (
            'the bent model cannot be laid flat (%s)' % why if why else 'the model has no flat pattern')]
    if st['problems']:
        return ['the model fails %d sheet metal check(s) and this is %s; fix the model and click Rebuild, or accept each one as designed' % (
            len(st['problems']), 'an as-modeled drawing' if st['mode'] == 'override' else 'a draft')]
    return []


def summary(props, doc=None):
    """What the editor shows: the questions in order with their choices, the first open one, and the problems. doc: the
    drawing, for the sheet numbers in the notes."""
    st = state(props)
    if st is None:
        return None
    return {'grain': st['answers'].get('grain') or '', 'grains': [list(g) for g in GRAIN.items()] if st['blank'] else [],
            'questions': st['questions'], 'open': st['open'], 'mode': st['mode'],
            'problems': [problem_text(p, st['units']) for p in st['problems']],
            'can_accept': [{'check': _check(p), 'where': list(p['where'])} if _acceptable(p) else None for p in st['problems']],
            'accepted': [{'text': accepted_text(p, st['units']), 'reason': p['reason'], 'check': _check(p),
                          'where': list(p['where']), 'lost': False} for p in st['accepted']] +
                        [dict(a, text='%s. ACCEPTED %s %s' % (a['check'], a['by'], a['date']), lost=True) for a in st['lost']],
            'flat': bool(st['blank']), 'no_flat': st['unfolded'].get('error') or '',
            'release': release_problems(props), 'notes': {w: note_rows(props, w, doc) for w in ('part', 'flat')}}


def warnings(props, doc=None):
    st = state(props)
    if st is None:
        return []
    out = ['sheet metal: ' + p for p in release_problems(props)]
    lines = [problem_text(p, st['units']).lower() for p in st['problems']]
    out += ['sheet metal: ' + t for t in lines]
    out += ['sheet metal: the model changed, so this acceptance no longer counts: %s' % a['check'].lower() for a in st['lost']]
    row = st['row']
    if row and st['bends'] and G.MATERIALS[row['material']].get('bend_warning'):
        out.append('sheet metal: ' + G.MATERIALS[row['material']]['bend_warning'])
    if row and row.get('bar') and not row['spec']:
        out.append('sheet metal: no standard is on file for %s flat bar, so MATERIAL names none' %
                   row['words'])
    if row and row['material'] == 'steel' and not row.get('bar') and not row.get('nonstandard'):
        out.append('sheet metal: the material says only %s, so no stock tolerance prints; name the grade in the model (A1011, A1008 or A653)' % row['words'])
    unread = [b['id'] for b in st['bends'] if bend_radius(st, b) is None]
    if unread and not mixed_radii(st):
        out.append('sheet metal: no inside radius was read for %s, so the drawing says NOT READ' % ', '.join(unread))
    if st['bends'] and st['k_from'] is None:
        out.append('sheet metal: no K was read from the model, so the bend table prints none')
    if mixed_radii(st):
        out.append('sheet metal: the bends use more than one inside radius; the bend table says SEE MODEL')
    out += ['sheet metal: the model changed under a note you reworded: "%s"' % r['text'] for w in ('part', 'flat')
            for r in note_rows(props, w, doc) if r['stale'] and r['text']]
    out += ['sheet metal: the model gives other numbers than your words, so the drawing prints its own note instead of "%s"' % r['dropped']
            for w in ('part', 'flat') for r in note_rows(props, w, doc) if r.get('dropped')]
    if any(b['skew'] for b in st['bends']) and not st['bend_ends']:
        out.append('sheet metal: a bend line is not square to the blank; dimension it by hand')
    if side_unknown(st):
        out.append('sheet metal: which side the flat pattern shows is not known, so its sheet names no side and no bend directions; '
                   'compare it with the top view and answer it on the Sheet tab')
    if st['holes']:
        unclear = {num(h['d'], st['units'], kind='dia') for h, c in zip(st['blank']['holes'], st['holes']['calls']) if c and c['see']}
        out += ['sheet metal: nobody can tell which \u2300%s hole is which on the flat pattern, or which side it shows, so the formed part\'s sheet sizes '
                'them; delete the flat pattern in Fusion to use the one from the model, or answer which side it shows' % d for d in sorted(unclear)]
    for q in st['blank']['cuts'] if st.get('cuts') and st['blank'] else []:
        if q['odd']:
            out.append('sheet metal: the cutout at X %s, Y %s on the flat pattern has a curved side that is no arc, so its sizes do not fully give its shape; '
                       'its note points to the 3D model' % tuple(num((min(p[k] for p in q['poly']) + max(p[k] for p in q['poly'])) / 2, st['units']) for k in (0, 1)))
    no_dir = [b['id'] for b in st['bends'] if not b['dir']]
    if st['named'] and no_dir:
        out.append('sheet metal: the flat pattern gives no direction for %s, so the bend table prints none' % ', '.join(no_dir))
    if st['from_model']:
        out += ['sheet metal: ' + w for w in st['unfolded'].get('warnings') or []]
    out += ['sheet metal: the flat pattern in Fusion is not what the bent model gives: %s; update or delete the flat pattern' % w
            for w in differences(st)]
    return out


# ---------------------------------------------------------------- printed text
def material_text(props):
    st = state(props)
    if st is None or st['row'] is None:
        return None
    return G.material_line(st['row'], st['units'], override=st['mode'] == 'override')


def block_facts(props):
    """What the tolerance block needs from a sheet metal part, or None when the drawing is not one: how the blank is
    cut, whether it is bent, its thickness, the angle tolerance of a long bend (handbuilt-cad DRAWING-RULES 77), and
    the words that replace the block on a part drawn as modeled (rule 99)."""
    st = state(props)
    if st is None:
        return None
    long_bend = any(b['length'] > LONG_BEND_MM for b in st['bends'])
    return {'cut': st['cut'] if st['cut'] in G.CUT_PROCESSES else None, 'bends': bool(st['bends']), 't_mm': st['t_mm'],
            'angle': 2.0 if long_bend else None, 'override': G.NO_TOL_TEXT if st['mode'] == 'override' else None}


def stamp(props):
    """The stamp over the title block of a sheet metal draft, or None."""
    st = state(props)
    return DRAFT_STAMP if st and st['mode'] == 'draft' else None


def mixed_radii(st):
    """The inside radii when the bends use more than one and nobody can tell which bend has which."""
    if st['bends'] and all(b.get('r') is not None for b in st['bends']):
        return []           # from the bent model, on Fusion's flat pattern too when the two are one blank (ADR-329)
    radii = st['facts'].get('radii') or []
    return radii if len(radii) > 1 else []


def bend_radius(st, b):
    return st['radius'] if b.get('r') is None else b['r']


def bend_radii(props):
    """Every bend's inside radius and the outside one that follows from the thickness, as the FLAT PATTERN sheet gives them;
    [] with no bend on that sheet or no radius known."""
    st = state(props)
    if st is None or not st['bends']:
        return []
    inside = mixed_radii(st) or [bend_radius(st, b) for b in st['bends']]
    return [v for r in inside if r for v in (float(r), float(r) + st['t_mm'])]


def own_callouts(props):
    """The inside radii that get a callout on the formed views: none when the bend note gives every bend the one radius, else each
    of them. The outside one follows from the thickness, so it never gets one (handbuilt-cad DRAWING-RULES 78, ADR-327)."""
    inside = sorted(set(bend_radii(props)[::2]))
    u = bent(state(props)['units']) if inside else None
    return inside if len({num(r, u, kind='rad') for r in inside}) > 1 else []


def bend_note(st):
    u = bent(st['units'])     # the radius as modeled (rule 83, ADR-295)
    angs = sorted({degrees_text(b['angle']) for b in st['bends']})
    said = {bend_radius(st, b) for b in st['bends']}
    if mixed_radii(st):
        r = 'INSIDE RADII %s PER MODEL.' % ', '.join('R' + num(x, u, kind='rad') for x in mixed_radii(st))
    elif None in said:          # never a made-up radius (rule 78)
        return ('ALL BENDS %s\u00b0. ' % angs[0] if len(angs) == 1 else 'BEND ANGLES PER BEND TABLE. ') + 'INSIDE RADIUS NOT READ FROM THE MODEL.'
    elif len({num(r, u, kind='rad') for r in said}) > 1:
        return ('ALL BENDS %s\u00b0. ' % angs[0] if len(angs) == 1 else 'BEND ANGLES PER BEND TABLE. ') + 'INSIDE RADII PER BEND TABLE.'
    else:
        r = 'R%s INSIDE UNLESS NOTED.' % num(bend_radius(st, st['bends'][0]), u, kind='rad')
    if len(angs) == 1:
        return 'ALL BENDS %s\u00b0, %s' % (angs[0], r)
    return 'BEND ANGLES PER BEND TABLE. ALL BENDS %s' % r


def k_text(st):
    """'K = .44'; the usual K, when the model gave none, says so (rule 83)."""
    return 'K = ' + ('%.2f' % st['k']).lstrip('0') + ('' if st['k_from'] == 'model' else ', ASSUMED, NOT FROM THE MODEL')


def side_unknown(st):
    """True when nothing on the sheet may say which side it shows, or anything read from that side (rules 80 and 83)."""
    return bool(st['named'] and st['blank'] and st['face'] is None)


def _face(st):
    """1 when the flat pattern sheet shows the side the formed part's top view shows, -1 the other side, None when nobody can
    tell (rule 80). A blank that is the same from both sides counts as the top view's."""
    from . import flatface
    own = st['unfolded']
    now = flatface.shown(st['facts'], own) if own.get('top') else None
    if now is None:
        return None
    return now['face'] or (1 if flatface.compare(now['flat'], own['flat'])[0] else None)


def formed_sheets(doc):
    """The numbers of the sheets that carry the formed part's sizes (rule 83)."""
    return [i for i, sh in enumerate(doc.sheets, 1) if any(e.get('type') in ('part_dims', 'dim', 'hole') for e in sh.get('elements') or [])
            and sh.get('id') != 'flat']


def top_sheet(doc):
    """The number of the sheet the formed part's top view is on, or None."""
    from .viewsheet import view_geometry
    return next((i for i, sh in enumerate(doc.sheets if doc else [], 1) for e in sh.get('elements') or [] if e.get('type') == 'view' and
                 e.get('kind') not in ('detail', 'section') and ((view_geometry(e.get('geom')) or {}).get('name') or e.get('name')) == 'top'), None)


def _sheets_text(nos):
    """'SHEET 1', 'SHEETS 1 AND 2', 'SHEETS 1, 2 AND 4'."""
    nos = [str(n) for n in nos or [1]]
    return 'SHEET ' + nos[0] if len(nos) == 1 else 'SHEETS %s AND %s' % (', '.join(nos[:-1]), nos[-1])


def origin_off(st):
    """None when the blank's bottom-left 0,0 is on the metal; else {'x': where the metal starts along the bottom edge, 'y': along
    the left edge, 'corner': the nearest corner between two straight cuts to zero on, or None} (rule 81)."""
    pts = st['blank']['poly']
    if min(math.hypot(*p) for p in pts) <= .05:
        return None
    ends = {}
    for e in st['blank']['outer']:
        if e['kind'] == 'line':
            for p in (e['a'], e['b']):
                k = (round(p[0], 2), round(p[1], 2))
                ends.setdefault(k, []).append(p)
    corners = [tuple(ps[0]) for ps in ends.values() if len(ps) == 2]
    return {'x': min(p[0] for p in pts if p[1] <= .02), 'y': min(p[1] for p in pts if p[0] <= .02),
            'corner': min(corners, key=lambda p: (round(math.hypot(*p), 2), p)) if corners else None}


def _generated(st, where, doc=None):
    """[(key, text)]: the notes the drawing starts with, on sheet 1 ('part') or the flat pattern sheet ('flat')."""
    out = []
    holes = bool(st['holes'] and st['holes']['told'])           # an older drawing keeps its words (ADR-304, ADR-308)
    cuts = st['blank']['cuts'] if st.get('cuts') and st['blank'] else []
    said = lambda many: ' AND '.join(w + many for w, have in (('HOLE', holes), ('CUTOUT', cuts)) if have)
    if where == 'flat':
        # a drawing issued before ADR-273 or ADR-271 keeps its words
        out.append(('cutting', 'FLAT PATTERN FOR CUTTING ONLY; FORMED DIMENSIONS ON %s GOVERN.' % (
            _sheets_text(formed_sheets(doc)) if st['named'] and doc else 'THE OTHER SHEETS' if st['named'] or 'top' in st['unfolded'] or 'error' in st['unfolded'] else 'SHEET 1') + (
            ' %s ARE SIZED AND PLACED HERE%s.' % (said('S'), ', BEFORE BENDING' if st['bends'] else '') if holes or cuts else '') + (
            ' SLOTS ARE LOCATED BY THEIR CENTERS.' if any(q['c'] for q in cuts) else '') + (
            ' ROUNDED CORNERS ARE LOCATED AS IF SHARP.' if any(q['sharp'] for q in cuts) else '')))
        if st['bends']:
            out.append(('lines', 'BEND LINES ARE BEND CENTER LINES (%s).' % (
                'THIN CONTINUOUS, ISO 128' if st['units'] == 'mm' else 'THIN PHANTOM')))
        if side_unknown(st):
            out.append(('side', 'THE SIDE OF THE PART SHOWN HERE IS NOT CONFIRMED; THE FORMED VIEWS ON SHEET %d GOVERN.' % (top_sheet(doc) or 1)))
        off = origin_off(st) if st['named'] and st['blank'] else None
        if off:
            out.append(('origin', '0,0 IS OFF THE PART, WHERE ITS LEFTMOST AND BOTTOM EDGES WOULD MEET.' + (
                ' TO ZERO ON METAL USE THE CORNER AT X %s, Y %s.' % tuple(num(v, bendplaces.units_at(st, off['corner'], k)) for k, v in enumerate(off['corner'])) if off['corner'] else '')))
    elif st['bends']:
        out.append(('bends', bend_note(st) + ' FORMED DIMENSIONS ARE TO OUTSIDE (MOLD LINE) SURFACES AND GOVERN.'))
        out.append(('k', '%sFLAT PATTERN AND BEND TABLE ON THE FLAT PATTERN SHEET.%s' % (
            said('') + ' SIZES AND LOCATIONS, ' if holes or cuts else '', ' %s.' % k_text(st) if st['k_from'] else '')))
    if where == 'part' and (holes or cuts) and not st['bends']:
        out.append(('holes', said('') + ' SIZES AND LOCATIONS ON THE FLAT PATTERN SHEET.'))
    return out


def note_rows(props, where, doc=None):
    """[{'key', 'text', 'generated', 'stale'}]: generated notes with the engineer's wording, then the added ones (rule
    100). generated: the drawing's own text, None for an added note. stale: reworded, and the drawing's own text has
    changed since."""
    st = state(props)
    if st is None:
        return []
    typed = (data_of(props).get('notes') or {}).get(where) or {}
    out = []
    for key, text in _generated(st, where, doc):
        edit = typed.get(key)
        old = edit['text'] if edit and not same_numbers(edit['text'], text) else None
        edit = None if old else edit            # the model's number, whatever was typed (ADR-319)
        out.append({'key': key, 'text': edit['text'] if edit else text, 'generated': text,
                    'stale': bool(edit) and edit.get('from') != text, 'dropped': old})
    return out + [{'key': k, 'text': v['text'], 'generated': None, 'stale': False}
                  for k, v in typed.items() if k.startswith('added')]


def set_note(doc, where, key, text):
    """The engineer's typing over the generated notes: text '' drops a generated note, None brings its own text back;
    key None adds a note, and an added note with no text is removed."""
    d = data_of(doc.properties)
    if d is None:
        raise ValueError('this drawing is not a sheet metal part')
    if where not in ('part', 'flat'):
        raise ValueError('notes are on: part, flat')
    typed = {w: dict(v) for w, v in (d.get('notes') or {}).items()}
    mine = typed.setdefault(where, {})
    own = dict(_generated(state(doc.properties), where, doc))
    text = None if text is None else ' '.join(str(text).split())
    if key is None:
        if not text:
            raise ValueError('type the note first')
        used = [int(k[5:]) for k in mine if k.startswith('added')]
        mine['added%d' % (max(used or [0]) + 1)] = {'text': text}
    elif key in own:
        if text is None or text == own[key]:
            mine.pop(key, None)
        elif not same_numbers(text, own[key]):
            raise ValueError('the numbers in this note come from the model: change the words only, or change the model in Fusion')
        else:
            mine[key] = {'text': text, 'from': own[key]}
    elif key in mine and key.startswith('added'):
        if text:
            mine[key] = {'text': text}
        else:
            mine.pop(key)
    else:
        raise ValueError('no note %r' % key)
    doc.properties[KEY] = dict(d, notes=typed)


def part_notes(props):
    """The notes on sheet 1; a draft's or an as-modeled print's note always stays last."""
    st = state(props)
    if st is None:
        return []
    return [r['text'] for r in note_rows(props, 'part') if r['text']] + {
        'draft': [DRAFT_NOTE], 'override': [OVERRIDE_NOTE]}.get(st['mode'], [])


def flat_notes(props, doc=None):
    """The notes on the flat pattern sheet."""
    return [r['text'] for r in note_rows(props, 'flat', doc) if r['text']]


# ---------------------------------------------------------------- the flat pattern
def _arc_pts(e):
    a0, a1 = float(e['a0']), float(e['a1'])
    n = max(2, int(math.ceil(abs(a1 - a0) / ARC_STEP)))
    lo, hi = sorted((a0, a1))
    quarters = [q * math.pi / 2 for q in range(math.ceil(lo / (math.pi / 2)), math.floor(hi / (math.pi / 2)) + 1)
                if lo + 1e-6 < q * math.pi / 2 < hi - 1e-6]
    angles = sorted({a0 + (a1 - a0) * i / n for i in range(n + 1)} | set(quarters), reverse=a1 < a0)
    return [(e['c'][0] + e['r'] * math.cos(a), e['c'][1] + e['r'] * math.sin(a)) for a in angles]     # to the real edge


def _edge_pts(e):
    k = e['kind']
    if k == 'line':
        return [tuple(e['a']), tuple(e['b'])]
    if k == 'circle':
        return [(e['c'][0] + e['r'] * math.cos(i * math.pi / 36), e['c'][1] + e['r'] * math.sin(i * math.pi / 36))
                for i in range(73)]
    if k == 'arc':
        return _arc_pts(e)
    return [tuple(p) for p in e['pts']]


def loop_points(edges):
    """One closed point list from a loop's edges, whatever order or direction they come in."""
    left = [_edge_pts(e) for e in edges]
    out = list(left.pop(0))

    def d(p, q):
        return math.hypot(p[0] - q[0], p[1] - q[1])
    while left:
        end = out[-1]
        i = min(range(len(left)), key=lambda j: min(d(end, left[j][0]), d(end, left[j][-1])))
        pts = left.pop(i)
        out += pts[1:] if d(end, pts[0]) <= d(end, pts[-1]) else pts[-2::-1]
    return out


def _turn(e, f):
    """An edge with every point through f, for the quarter turn and the shift to 0,0 (angle shift in f.turn)."""
    k = e['kind']
    if k == 'line':
        return {'kind': 'line', 'a': f(e['a']), 'b': f(e['b'])}
    if k == 'circle':
        return {'kind': 'circle', 'c': f(e['c']), 'r': e['r']}
    if k == 'arc':
        return {'kind': 'arc', 'c': f(e['c']), 'r': e['r'], 'a0': e['a0'] + f.turn, 'a1': e['a1'] + f.turn}
    return {'kind': 'curve', 'pts': [f(p) for p in e['pts']]}


def flat_placer(flat):
    """(f, w, h, outer edges): f lays a point of the flat pattern on the sheet, its bottom-left at 0,0 and its long side across."""
    outer = next((lp['edges'] for lp in flat['loops'] if lp.get('outer')), flat['loops'][0]['edges'])
    pts = loop_points(outer)
    w = max(p[0] for p in pts) - min(p[0] for p in pts)
    h = max(p[1] for p in pts) - min(p[1] for p in pts)
    turned = h > w * 1.02

    def rot(p):
        return (-float(p[1]), float(p[0])) if turned else (float(p[0]), float(p[1]))
    rp = [rot(p) for p in pts]
    x0, y0 = min(p[0] for p in rp), min(p[1] for p in rp)

    def f(p):
        q = rot(p)
        return (round(q[0] - x0, 5), round(q[1] - y0, 5))
    f.turn = math.pi / 2 if turned else 0.0
    return (f, h, w, outer) if turned else (f, w, h, outer)


def placed_flat(flat):
    """(bends, blank): the flat pattern with its bottom-left at 0,0 and its long side across the sheet.
    blank = {'w', 'h', 'outer': [edges], 'cutouts': [[edges]], 'poly', 'holes': [{'c', 'd'}], 'slots', 'openings',
    'cuts': `cutouts.read` of each slot and opening}."""
    f, w, h, outer = flat_placer(flat)
    loops = [[_turn(e, f) for e in lp['edges']] for lp in flat['loops'] if lp['edges'] is not outer]
    outer = [_turn(e, f) for e in outer]
    holes, slots, openings, cuts = [], [], [], []
    for lp in loops:
        c = _circle_of(lp)
        s = None if c else _slot_of(lp)
        (holes if c else slots if s else openings).append(c or s or lp)
        if not c:
            cuts.append(cutouts.read(lp))
    bends = []
    raw = [dict(b, p0=f(b['p0']), p1=f(b['p1'])) for b in flat.get('bends') or []]
    for i, b in enumerate(sorted(raw, key=lambda b: (_skew(b), not _upright(b), min(b['p0'][0], b['p1'][0]),
                                                     min(b['p0'][1], b['p1'][1]))), 1):
        p, q = sorted((b['p0'], b['p1']))
        bends.append({'id': 'B%d' % i, 'p0': p, 'p1': q, 'dir': None if b.get('up') is None else 'UP' if b['up'] else 'DOWN',
                      'angle': float(b['angle']), 'length': math.hypot(q[0] - p[0], q[1] - p[1]), 'skew': _skew(b),
                      'upright': _upright(b), 'r': b.get('r')})
    return bends, {'w': w, 'h': h, 'outer': outer, 'cutouts': loops, 'poly': loop_points(outer), 'holes': holes,
                   'slots': slots, 'openings': openings, 'cuts': cuts}


def _skew(b):
    dx, dy = abs(b['p1'][0] - b['p0'][0]), abs(b['p1'][1] - b['p0'][1])
    return min(dx, dy) > 1e-3 * max(dx, dy, 1e-9)


def _upright(b):
    return abs(b['p1'][1] - b['p0'][1]) > abs(b['p1'][0] - b['p0'][0])


def _circle_of(edges):
    """{'c', 'd'} when a cutout is a round hole (one circle, or arcs round one centre), else None."""
    if any(e['kind'] not in ('circle', 'arc') for e in edges):
        return None
    c, r = edges[0]['c'], edges[0]['r']
    if any(math.hypot(e['c'][0] - c[0], e['c'][1] - c[1]) > 0.01 or abs(e['r'] - r) > 0.01 for e in edges):
        return None
    return {'c': tuple(c), 'd': 2.0 * r}


def _slot_of(edges):
    """{'c', 'w', 'l', 'ends'} when a cutout is a full-round slot: two half circles joined by two lines."""
    arcs = []
    for e in edges:                     # a half circle may come in pieces
        if e['kind'] == 'arc':
            turn = abs(e['a1'] - e['a0'])
            old = next((a for a in arcs if math.dist(a['c'], e['c']) < 0.01 and abs(a['r'] - e['r']) < 0.01), None)
            if old:
                old['turn'] += turn
            else:
                arcs.append({'c': e['c'], 'r': e['r'], 'turn': turn})
    if len(arcs) != 2 or sum(e['kind'] == 'line' for e in edges) != 2 or abs(arcs[0]['r'] - arcs[1]['r']) > 0.01 or \
            any(e['kind'] not in ('arc', 'line') for e in edges) or any(abs(a['turn'] - math.pi) > 0.02 for a in arcs):
        return None
    (x0, y0), (x1, y1) = arcs[0]['c'], arcs[1]['c']
    w = 2.0 * arcs[0]['r']
    return {'c': ((x0 + x1) / 2, (y0 + y1) / 2), 'w': w, 'l': math.hypot(x1 - x0, y1 - y0) + w,
            'ends': [tuple(arcs[0]['c']), tuple(arcs[1]['c'])]}


# ---------------------------------------------------------------- checks (rules 75, 78, 86)
def _inside(poly, p):
    hit = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def _seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-18 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _edge_dist(poly, p):
    return min(_seg_dist(p, a, b) for a, b in zip(poly, poly[1:] + poly[:1]))


def _reach(poly, p, d):
    """How far a ray from p (inside the blank) along unit d runs before it leaves the blank."""
    best = None
    for a, b in zip(poly, poly[1:] + poly[:1]):
        ex, ey = b[0] - a[0], b[1] - a[1]
        den = d[0] * ey - d[1] * ex
        if abs(den) < 1e-12:
            continue
        s = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / den
        u = ((a[0] - p[0]) * d[1] - (a[1] - p[1]) * d[0]) / den
        if s > 1e-6 and -1e-9 <= u <= 1 + 1e-9 and (best is None or s < best):
            best = s
    return best or 0.0


def model_problems(st, units):
    """[{'what', 'where' (flat x, y mm, or None), 'value', 'min', ...}] with lengths in model mm."""
    row, blank, bends, t = st['row'], st['blank'], st['bends'], st['t_mm']
    out = []
    bad = [b for b in bends if not 0 < b['angle'] <= 180]
    out += [dict(what='bend %s angle %g\u00b0 is not 0 to 180\u00b0' % (b['id'], b['angle']), where=None) for b in bad]
    if blank is None or bad:
        return out
    if not row.get('bar') and G.stock_fit(blank['w'], blank['h'], units) is None:
        out.append(dict(what='flat blank fits no standard sheet', where=None))
    poly = blank['poly']
    edge_min = (.062 if row['t'] <= .036 else .125) * G.IN
    for h in blank['holes']:
        if h['d'] < t - 1e-6:
            out.append(dict(what='hole diameter under the thickness', where=h['c'], value=h['d'], min=t))
        e = _edge_dist(poly, h['c']) - h['d'] / 2
        if e < edge_min - 1e-6:
            out.append(dict(what='hole too close to the %s' % (
                'inside corner of a slit or notch' if _inside_corner(poly, h['c']) else 'edge'), where=h['c'], value=e, min=edge_min))
    for b in bends:
        r = bend_radius(st, b)
        r = r if r is not None else row['ri_mm'] or 0.0        # not read: the usual one, for the checks only
        ba = G.bend_allowance(b['angle'], r, t, st['k'])
        p0, p1 = b['p0'], b['p1']
        L = max(b['length'], 1e-9)
        d = ((p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L)
        n = (-d[1], d[0])
        for h in blank['holes']:
            gap = _seg_dist(h['c'], p0, p1) - h['d'] / 2 - ba / 2
            if gap < 2 * t - 1e-6:
                out.append(dict(what='hole too close to bend %s' % b['id'], where=h['c'], value=gap, min=2 * t))
        # the shortest flat length beside the bend, sampled along it, is the flange (handbuilt samples the middle)
        lens = []
        for s in (1, -1):
            on = [(p0[0] + d[0] * L * q, p0[1] + d[1] * L * q) for q in (.25, .5, .75)]
            on = [p for p in on if _inside(poly, p)] or on          # a notch can cut the bend line itself
            lens.append(min(_reach(poly, p, (n[0] * s, n[1] * s)) for p in on))
        flange = min(lens) - ba / 2 + r + t
        mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
        if flange < row['min_flange_mm'] - 1e-6:
            out.append(dict(what='flange at %s under the minimum' % b['id'], where=mid, value=flange,
                            min=row['min_flange_mm']))
        out += _relief_problems(poly, b, d, n, ba, t, r)
    return out


def _inside_corner(poly, p):
    """True when the blank's outline is nearest p at an inside corner (the end of a slit or notch): metal lies most of
    the way round it, where a straight edge has half."""
    best = None
    for a, b in zip(poly, poly[1:] + poly[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        k = 0.0 if L2 < 1e-18 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
        q = (a[0] + k * dx, a[1] + k * dy)
        if best is None or math.dist(p, q) < math.dist(p, best):
            best = q
    ring = [(best[0] + .2 * math.cos((i + .5) * math.pi / 16), best[1] + .2 * math.sin((i + .5) * math.pi / 16))
            for i in range(32)]
    return sum(_inside(poly, q) for q in ring) > .6 * len(ring)


def _runs(poly, p, d, far):
    """[(from, to, metal)]: the stretches of a line from p along unit d, up to far, in and out of the blank."""
    cuts = {0.0, far}
    for a, b in zip(poly, poly[1:] + poly[:1]):
        ex, ey = b[0] - a[0], b[1] - a[1]
        den = d[0] * ey - d[1] * ex
        if abs(den) > 1e-12:
            s = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / den
            if 0 < s < far and -1e-9 <= ((a[0] - p[0]) * d[1] - (a[1] - p[1]) * d[0]) / den <= 1 + 1e-9:
                cuts.add(s)
    cuts = sorted(cuts)
    return [(a, b, _inside(poly, (p[0] + d[0] * (a + b) / 2, p[1] + d[1] * (a + b) / 2)))
            for a, b in zip(cuts, cuts[1:]) if b - a > 1e-6]


def _relief_size(poly, E, u, n, far, half, ba):
    """{'value', 'reach'}: how wide the opening beside a bend's end is (looking no further than far), and how far it runs
    past the bend zone on its shorter side (minus: it ends inside the zone). An accepted relief that later gets worse
    then reads differently (rule 99)."""
    free = []
    for a, b, metal in _runs(poly, E, u, far):
        if metal and free:
            break
        if not metal:
            free = [free[0] if free else a, b]
    a0, w = (free[0], free[1] - free[0]) if free else (0.0, 0.0)
    reach = half
    for a in (a0 + w / 2, a0 + .98 * w):
        for s in (1, -1):
            q = (E[0] + u[0] * a, E[1] + u[1] * a)
            reach = min([reach] + [r[0] for r in _runs(poly, q, (n[0] * s, n[1] * s), half) if r[2]])
    return {'value': w, 'reach': reach - ba / 2}


def _slit(poly, E, u, t):
    """True when a slit parts the metal just past a bend's end, False where the metal is solid."""
    p = (E[0] - u[0] * .01, E[1] - u[1] * .01)
    a = _reach(poly, p, u)
    gap = _reach(poly, (p[0] + u[0] * (a + 1e-4), p[1] + u[1] * (a + 1e-4)), u)
    return a < t / 2 and .05 < gap < t / 2


def _relief_problems(poly, b, d, n, ba, t, r):
    """Where a bend line ends with flat metal beside it, the blank needs a relief at least t + R wide that clears the
    bend zone by .020 on both sides; else the metal tears or bulges."""
    out = []
    w_min, half = t + r, ba / 2 + RELIEF_PAST_IN * G.IN
    for E, u in ((b['p0'], (-d[0], -d[1])), (b['p1'], d)):
        if abs(u[0]) >= abs(u[1]):
            end = 'right end' if u[0] > 0 else 'left end'
        else:
            end = 'top end' if u[1] > 0 else 'bottom end'
        if _inside(poly, (E[0] + u[0] * t / 2, E[1] + u[1] * t / 2)):
            slit = _slit(poly, E, u, t)     # named as a slit: it parts the metal, but is no relief (rule 86)
            out.append(dict(what=('slit at %s %s is too narrow for a bend relief' if slit else 'no bend relief at %s %s')
                            % (b['id'], end), where=E, min=w_min, past=True,
                            **(_relief_size(poly, E, u, n, t / 2, half, ba) if slit else {'value': None})))
            continue
        pts = [(E[0] + u[0] * a + n[0] * half * s / 4, E[1] + u[1] * a + n[1] * half * s / 4)
               for a in (t / 2, 0.98 * w_min) for s in range(-4, 5)]
        if any(_inside(poly, q) for q in pts):
            out.append(dict(what='bend relief at %s %s too narrow or too short' % (b['id'], end), where=E, min=w_min,
                            past=True, **_relief_size(poly, E, u, n, w_min, half, ba)))
    return out


def problem_text(p, units, accepted=False):
    """One printed line: what, the model's value and the limit. An accepted one never tells the shop to change the part."""
    units, text = tight(units), p['what'].upper()       # compared with a limit
    if p.get('past'):
        if p.get('value') is not None:
            r = p['reach']
            zone = '%s PAST' % num(max(r, 0.0), units) if r > -.0127 else 'ENDS %s INSIDE' % num(-r, units)
            text += ' (%s WIDE, %s THE BEND ZONE)' % (num(p['value'], units), zone)
        if accepted:
            return '%s (MIN %s WIDE, %s PAST THE BEND ZONE)' % (text, num(p['min'], units), num(RELIEF_PAST_IN * G.IN, units))
        return '%s: %s AT LEAST %s WIDE, RUNNING %s PAST THE BEND ZONE' % (
            text, 'ADD ONE' if text.startswith('NO ') else 'MAKE IT', num(p['min'], units),
            num(RELIEF_PAST_IN * G.IN, units))
    if p.get('min') is None:
        return text
    return '%s: %s (MIN %s)' % (text, num(p['value'], units), num(p['min'], units))


# ---------------------------------------------------------------- the bent model against Fusion's flat pattern (rule 86a)
def differences(st):
    """What Fusion's flat pattern and the unfolded model do not have in common: [] when they agree or one is missing."""
    own = st['unfolded'].get('flat')
    if not own or st['from_model'] or not st['blank']:
        return []
    u, mine, (bends, blank) = tight(st['units']), st['blank'], placed_flat(own)
    out = []
    if max(abs(mine['w'] - blank['w']), abs(mine['h'] - blank['h'])) > .1:
        out.append('its blank is %s x %s, the model gives %s x %s' % tuple(num(v, u) for v in (mine['w'], mine['h'], blank['w'], blank['h'])))
    if len(mine['cutouts']) != len(blank['cutouts']):
        out.append('it has %d cutouts, the model has %d' % (len(mine['cutouts']), len(blank['cutouts'])))
    elif not out and abs(_cut_area(mine) - _cut_area(blank)) > .002 * _cut_area(blank):
        out.append('the outline or a hole size is not the same')

    def count(rows, turned=False):
        return sorted((round(b['angle'], 1), (b['dir'] == 'UP') != turned) for b in rows)
    if all(b['dir'] for b in st['bends']) and count(st['bends']) not in (count(bends), count(bends, True)):        # Fusion may look at the other face of the sheet
        out.append('its bends are %s, the model has %s' % tuple(
            ', '.join('%g\u00b0' % a for a, _up in count(rows)) or 'none' for rows in (st['bends'], bends)))
    return out


def _cut_area(blank):
    def area(p):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2
    return area(blank['poly']) - sum(area(loop_points(lp)) for lp in blank['cutouts'])
