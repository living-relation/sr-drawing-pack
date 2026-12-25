"""What the formed part's sheets of a sheet metal part leave to its flat pattern sheet (handbuilt-cad DRAWING-RULES 80, 81; ADR-304).

Holes are cut while the part is flat, so the flat pattern sheet sizes and places them. The formed views show them with no callout and no
place, and give the sizes only bending makes: how far each bent flange reaches and where it stands. The blank's own outline, slots and
corner radii are on the flat pattern too. A hole the flat pattern cannot give for sure (`flatface.hole_calls`: not told) stays on the
formed part's sheet, like every other size of a drawing from before the model's holes were kept.

Each `part_dims` item keeps, under 'flat', what `partdims.shown` leaves out of its view:
    holes   [[u, v]]        middles of the holes the flat pattern gives
    slots   [[w, l]]        slot sizes it gives
    inside  [mm]            the only corner radii that stay: the inside ones of bends that do not all have the one radius the note gives
                            (ADR-327), in a view that looks along them; a drawing from before has every bend's, inside and outside, as 'radii'
    sizes   [[0 | 1, at]]   the bent sizes this view gives, along its u or v; one that goes to the sharp corner of a bend has a third
                            entry, [[u, v] of the end of one face, of the corner, of the end of the other]: thin lines run on to it
"""
import math

from . import angledflat
from . import sheetmetal as SM

NEAR = 0.05         # mm
CROWDED = 0.3       # mm: an ordinate this close to another is left out (`partdims.NEAR`)
REPEATED = 'this hole is sized on the flat pattern (sheet %d), where it is cut before bending; type its tolerance or note there'


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def flat_of(doc):
    """The sheet metal state of a drawing whose flat pattern sheet gives the holes, else None."""
    st = SM.state(doc.properties)
    return st if st is not None and st['holes'] else None


def told(doc):
    """[[middle, way]] of the model's holes the flat pattern sheet sizes and places."""
    st = flat_of(doc)
    return st['holes']['told'] if st else []


def is_told(doc, rec):
    """True when the flat pattern sheet gives this hole of the model."""
    return any(math.dist(c, rec['center']) < NEAR and abs(_dot(d, rec['dir'])) > 1 - 1e-6 for c, d in told(doc))


def _middles(st, basis):
    toward, right, up = basis
    return [[round(_dot(c, right), 5), round(_dot(c, up), 5)] for c, d in st['holes']['told'] if abs(_dot(d, toward)) > 1 - 1e-3]


def alike(doc, seen, hole):
    """How many holes of a view a callout on this one counts: those of its words that are sized on the same sheet as it is."""
    here = is_told(doc, hole['rec'])
    return sum(1 for h in seen if h['key'] == hole['key'] and is_told(doc, h['rec']) == here)


def on_flat(facts, hole):
    """True when the flat pattern gives this row of a view's holes."""
    return any(math.dist(hole[:2], p) < NEAR for p in (facts.get('flat') or {}).get('holes') or ())


def mark(doc, facts, basis, sizes=()):
    """Note on a view's facts what the flat pattern gives, and the bent sizes the view gives. Returns the facts."""
    facts.pop('flat', None)
    st = flat_of(doc)
    if st:
        along = any(abs(_dot(s['along'], basis[0])) > 1 - 1e-6 for s in st['unfolded'].get('sizes') or [])
        facts['flat'] = {'holes': _middles(st, basis), 'slots': [[s['w'], s['l']] for s in st['blank']['slots']], 'sizes': list(sizes),
                         'inside': SM.own_callouts(doc.properties) if along else []}
    return facts


def _drawn(geom, k, at):
    """True when a view draws something at the point `at`: the end of a solid line, or a straight edge that runs through its place
    along axis k (0: u, 1: v)."""
    from .anchors import snap_index
    for e in snap_index(geom).edges:
        if e['style'] == 'vis' and (min(math.dist(e['a'], at), math.dist(e['b'], at)) < NEAR or
                                    max(abs(e['a'][k] - at[k]), abs(e['b'][k] - at[k])) < NEAR and
                                    min(e['a'][1 - k], e['b'][1 - k]) - NEAR < at[1 - k] < max(e['a'][1 - k], e['b'][1 - k]) + NEAR):
            return True
    return False


def _on_line(geom, at):
    """True when the point `at` of a view is on one of its solid lines."""
    from .anchors import _round_distance, _seg_distance, snap_index
    idx = snap_index(geom)
    if any(_seg_distance(e['a'], e['b'], *at)[0] < NEAR for e in idx.edges if e['style'] == 'vis'):
        return True
    off = [_round_distance(r, *at) for r in idx.rounds if r['style'] == 'vis']
    return any(d is not None and d < NEAR for d in off)


def place_sizes(doc, views):
    """Give each bent size a view: one that looks along the bend first, where it is drawn (rule 80). An end or face at the far side of
    the part has the overall size. views: {name: (facts, basis, geometry)}; the facts change."""
    st = flat_of(doc)
    if not st:
        return
    lines = []                                  # the far edges of the part, along X, Y and Z
    for _facts, basis, geom in views.values():
        for k in (0, 1):
            for i in range(3):
                if abs(basis[1 + k][i]) > 0.9999:
                    lines += [(i, basis[1 + k][i] * geom['extent'][2 * k + e]) for e in (0, 1)]
    for size in st['unfolded'].get('sizes') or []:
        if any(i == a and abs(p - at) < NEAR for a, at, _q in size['any'] for i, p in lines):
            continue
        best = None
        for facts, basis, geom in views.values():
            across = abs(_dot(size['along'], basis[0])) < 0.999
            for n, (a, at, q) in enumerate(size['any']):
                for k in (0, 1):
                    way = basis[1 + k][a]
                    if abs(way) > 0.9999 and (best is None or (across, n) < best[0]) and _drawn(geom, k, (_dot(q, basis[1]), _dot(q, basis[2]))):
                        best = ((across, n), facts, [k, round(at * way, 5)], (a, at))
        if best:
            best[1]['flat']['sizes'].append(best[2])
            lines.append(best[3])

    def spot(q):
        """(view facts, its size) for a point of an angled flat: the view that looks along the bend, or one that draws the end's edge."""
        if any(i == q['k'] and abs(p - q['x']) < CROWDED for i, p in lines):
            return None
        for facts, basis, geom in sorted(views.values(), key=lambda v: abs(_dot(q['along'], v[1][0])) < 0.999):
            at = lambda p: [round(_dot(p, basis[1]), 5), round(_dot(p, basis[2]), 5)]
            k = next((k for k in (0, 1) if abs(basis[1 + k][q['k']]) > 0.9999), None)
            if k is None:
                continue
            here, legs = at(q['p']), [at(p) for p in q['legs']]
            if abs(_dot(q['along'], basis[0])) > 0.999:
                if all(_on_line(geom, p) for p in (legs if q['kind'] == 'meet' else [here])):
                    return facts, [k, here[k]] + ([[legs[0], here, legs[1]]] if q['kind'] == 'meet' else [])
            elif q['kind'] == 'end' and _drawn(geom, k, here):
                return facts, [k, here[k]]
        return None
    for q in angledflat.plan(st['unfolded'].get('angled'), lambda k, x: any(i == k and abs(p - x) < NEAR for i, p in lines), spot):
        facts, size = spot(q)
        facts['flat']['sizes'].append(size)
        lines.append((q['k'], q['x']))


def missing(doc, cover):
    """[(axis, place)] of the bent sizes nothing on the formed part's sheets gives. cover: {axis: places given}."""
    out = []
    for size in flat_of(doc)['unfolded'].get('sizes') or []:
        if size['any'] and not any(abs(at - q) < NEAR for a, at, _q in size['any'] for q in cover[a]):
            row = tuple(size['any'][0][:2])
            if row not in out:
                out.append(row)
    more = angledflat.plan(flat_of(doc)['unfolded'].get('angled'), lambda k, x: any(abs(x - q) < NEAR for q in cover[k]))
    return out + [row for row in ((q['k'], q['x']) for q in more) if row not in out]


def on_told(doc, place, anchor):
    """True when an anchor in this view is on a hole the flat pattern gives."""
    from .anchors import view_basis
    st, basis = flat_of(doc), view_basis(place)
    if not st or not basis or place['geom'].get('kind') == 'flat':
        return False
    return anchor.get('u') is not None and any(math.dist((anchor['u'], anchor['v']), c) < NEAR for c in _middles(st, basis))


def flat_no(doc):
    return next((i for i, s in enumerate(doc.sheets, 1) if s.get('id') == 'flat'), len(doc.sheets))


def refuse(doc, place, anchor):
    """A hole has one callout: no second one on a formed view, by hand either."""
    if on_told(doc, place, anchor):
        raise ValueError(REPEATED % flat_no(doc))


def repeats(doc, name):
    """[(line, sheet, item)]: sizes on the formed views that go to a hole the flat pattern gives."""
    from .anchors import view_place
    out = []
    if not told(doc):
        return out
    for sheet in doc.sheets:
        if sheet.get('id') == 'flat':
            continue
        views = {e['id']: e for e in sheet.get('elements') or [] if e.get('type') == 'view'}
        for el in sheet.get('elements') or []:
            view = views.get((el.get('bind') or {}).get('view') or el.get('view'))
            if el.get('type') in ('dim', 'hole') and view is not None and el.get('anchors'):
                place = view_place(doc, sheet, view)
                if place and any(on_told(doc, place, a) for a in el['anchors'].values() if isinstance(a, dict)):
                    out.append(('%s sizes or places a hole that the flat pattern (sheet %d) gives: the hole is cut before bending'
                                % (name(sheet, el), flat_no(doc)), sheet, el))
    return out


def follow(doc):
    """After the flat pattern changed: the dimensions sheets drop what it gives now and take back what it no longer does. The engineer's
    own tolerance and words on a callout that goes move to the hole's callout on the flat pattern sheet."""
    from . import partdims
    from .anchors import view_basis, view_place
    st = flat_of(doc)
    if not st:
        return
    _move_cut_words(doc, st)
    for sheet in partdims.dims_sheets(doc):
        by_id = {e.get('id'): e for e in sheet['elements']}
        for el in sheet['elements']:
            view = by_id.get(el.get('view')) if el.get('type') == 'part_dims' else None
            place = view_place(doc, sheet, view) if view else None
            if place and el.get('flat') and view_basis(place):
                mark(doc, el, view_basis(place), el['flat']['sizes'])
        for el in [e for e in sheet['elements'] if e.get('type') == 'hole' and e.get('feature')]:
            place = view_place(doc, sheet, by_id[el['view']]) if el.get('view') in by_id else None
            if place and on_told(doc, place, (el.get('anchors') or {}).get('a') or {}):
                sheet['elements'].remove(el)
                _move_words(doc, st, el)
        for el in sheet['elements']:
            if el.get('type') == 'part_dims' and el.get('called'):      # called out again if the flat pattern lets go of it
                gone = {partdims._size_key(el['groups'][h[4]]) for h in el['holes'] if on_flat(el, h)}
                el['called'] = [k for k in el['called'] if k not in gone]
        partdims.place_hole_callouts(doc, sheet)


def _flat_item(doc, st):
    from . import flatsheet
    part = 'tables' if flatsheet.uses_hole_table(st) else 'marks'
    return next((e for s in doc.sheets if s.get('id') == 'flat' for e in s['elements'] if e.get('part') == part), None)


def _move_cut_words(doc, st):
    """What the engineer typed on a slot's callout on a formed view goes to the same slots on the flat pattern sheet (rule 81a)."""
    from . import flatsheet, partdims
    item = _flat_item(doc, st)
    for el in [e for s in partdims.dims_sheets(doc) for e in s['elements'] if e.get('type') == 'part_dims' and e.get('own')] if item and st['cuts'] else []:
        for own in [o for o in el['own'] if o['k'] == 'slot']:
            same = {key for (key, _parts, _note), _cs in flatsheet._cut_groups(st, None, doc.properties)
                    if key and max(abs(a - b) for a, b in zip(key[:2], own['p'])) < NEAR}
            typed = {k: v for k, v in own.items() if k not in ('k', 'p')}
            for key in same:
                flatsheet.ownsize.put(item, {'k': 'cutout', 'p': list(key)}, lambda new: new.update(typed))
            if same:
                flatsheet.ownsize.put(el, own, lambda old: [old.pop(k) for k in typed])


def _move_words(doc, st, el):
    from . import flatsheet
    from .annotate import TEXT_FIELDS
    typed = {k: el[k] for k in TEXT_FIELDS + ('tol', 'tols', 'decimals', 'places') if el.get(k)}
    item = _flat_item(doc, st)
    if not typed or item is None:
        return
    d = el['feature']['dia']
    keys = [flatsheet.hole_key(h['d'], c['rec']) for h, c in zip(st['blank']['holes'], st['holes']['calls'])
            if c and not c['see'] and abs(c['rec']['dia'] - d) < NEAR and bool(c['rec'].get('thread')) == bool(el['feature'].get('thread'))
            and len(c['rec'].get('steps') or []) == len(el['feature'].get('steps') or [])]
    if keys:
        flatsheet.ownsize.put(item, {'k': 'hole', 'p': list(keys[0])}, lambda own: own.update(typed))
