"""Drafting practice on a part drawing (handbuilt-cad DRAWING-RULES 109 and its `drawing/draftcheck.py`, ADR-263).

handbuilt-cad lists what a drawing reviewer would mark. SR Drawing places its own sizes by most of these rules already, so
this looks at what the engineer added or moved, for the editor's Checks tab. It only tells; nothing moves and no save stops.

    13a text printed over other text, or with a leader, an extension line or the part drawn through it (ADR-267)
    47  a label names a snap feature and the drawing has no detail and no section; a size given over the bumps
    48  two sizes whose ends print closer than NEAR_MM: nobody can tell them apart (steps without a size: smallsteps)
    49  text on a view of the part; a longer dimension inside a shorter one; one size given twice; an angle whose sides are not
        parallel to its view, and what stands on a 3D view (`on_3d_views`, ADR-302)
    50  plain length dimensions beside ordinates on one sheet
    53  a slot whose ends no shown ordinate or dimension places (its width and length are always in its callout)
    62  extension lines that cross more of the view than on its other side, run over it from the far side, or lie on the
        very edge they measure
    63  a leader that ends off the part, or on another size than its text says
    64  sizes left to the 3D model on a drawing with no note that says so
    72  text closer than ANGLE_MM to an angle's text

Sections and details are left out of 48 to 50 and 62 to 63: they show what a standard view cannot. A note about a floor is not
tested (63): the drawing keeps lines, not the depth of a face. On an assembly only 13a is looked at. Plain Python."""
import math
import re

from .anchors import ROUND_KINDS, is_pictorial, snap_index, to_model, to_sheet, view_basis, view_place
from .units import shown_units, watch_sizes

NEAR_MM = 1.0        # sheet mm: two sizes whose ends are both this close cannot be told apart
ANGLE_MM = 1.0       # sheet mm of clear space round an angle's text
FAR_MM = 5.0         # sheet mm: extension lines this much longer over the view than on its other side start on the far side
ON_EDGE_MM = 3.0     # sheet mm of an extension line on top of a visible line
OFF_MM = 0.4         # sheet mm: a leader tip this far off the part's outline points at nothing
EDGE_MM = 0.4        # sheet mm: text this little over an outline does not count
THROUGH_MM = 1.0     # sheet mm of a line inside a text before it counts as drawn through it
CELL_MM = 12.0       # sheet mm: the squares the texts of a sheet are looked up by
SAME = 0.03          # model mm: the same position
SNAP = re.compile(r'(?<![A-Z])(SNAPS?|CATCH(?:ES)?|LATCH(?:ES)?|BARBS?|BUMPS?)(?![A-Z])')
OVER_BUMPS = re.compile(r'\bOVER\s+(?:THE\s+)?(?:\w+\s+)?BUMPS?\b')
SIZE = re.compile(r'(?<![A-Z0-9])(\u2300|\u00d8|R)\s*(\d*\.?\d+)')
SIZED = re.compile(r'[\u2300\u00d8\u21a7\u2334\u2335]|\bM\d|#\d')
MODEL_NOTE = re.compile(r'\bMODEL\b')
OPPOSITE = {'below': 'above', 'above': 'below', 'left': 'right', 'right': 'left'}
WHERE = {'below': 'below', 'above': 'above', 'left': 'left of', 'right': 'right of'}


# ---------------------------------------------------------------- what is on a sheet
def _is_standard(view):
    return view.get('kind') not in ('detail', 'section', 'exploded', 'auxiliary')


def _places(doc, sheet):
    """{view id: (view, place)} of the views with lines."""
    out = {}
    for el in sheet.get('elements') or []:
        place = view_place(doc, sheet, el) if el.get('type') == 'view' else None
        if place is not None:
            out[el['id']] = (el, place)
    return out


def _lengths(sheet, views):
    """[(dimension, place)]: the level and upright length dimensions tied to a flat standard view; a reference size in
    parentheses repeats another one on purpose and is left out."""
    out = []
    for el in sheet.get('elements') or []:
        a = el.get('anchors') or {}
        view = views.get(el.get('view') or (el.get('bind') or {}).get('view'))
        if (el.get('type') == 'dim' and (el.get('measure') or 'linear') == 'linear' and el.get('orient') in ('h', 'v') and view
                and _is_standard(view[0]) and not is_pictorial(view[1]) and (el.get('tol') or {}).get('kind') != 'ref'
                and all(a.get(k) and not a[k].get('lost') for k in ('p1', 'p2'))):
            out.append((el, view[1]))
    return out


def _ends(el, place):
    """The two measured points in the view's model units."""
    return [to_model(place, el['x' + k], el['y' + k]) for k in '12']


def _text(doc, sheet, el):
    if el.get('type') == 'text_note':
        from .richtext import plain_text
        return plain_text(el.get('paras'))
    if el.get('type') == 'hole':
        from .render import hole_lines
        return ' '.join(hole_lines(doc, el))
    from .render import dimension_text
    return dimension_text(doc, sheet, el)


def _text_rect(doc, sheet, el):
    """(x0, y0, x1, y1) of an item's text on the sheet, or None."""
    try:
        if el.get('type') == 'text_note':
            from .richtext import note_box
            return tuple(note_box(el)[:4])
        from .smartdim import text_box
        return text_box(doc, sheet, el)
    except (KeyError, TypeError, ValueError):
        return None


# ---------------------------------------------------------------- the part on the paper
def _inside(place, x, y):
    """True when a sheet point lies on the part: the view's drawn lines stand on all four sides of it."""
    from .autodims import _segments
    u, v = to_model(place, x, y)
    hit = [False] * 4
    for a, b in _segments(place['geom']):
        for k, p in ((0, u), (1, v)):
            q = (u, v)[1 - k]
            da, db = a[k] - p, b[k] - p
            if (da > 0) != (db > 0):
                at = a[1 - k] + (b[1 - k] - a[1 - k]) * (-da / (db - da))
                hit[2 * k + (at > q)] = True
    return all(hit)


def on_part(place, box):
    """True when a rectangle on the sheet covers some of the part in a view, a hole in it included."""
    from .autodims import _hits, _seg_hits, _segments
    u0, u1, v0, v1 = place['geom']['extent']
    r = (box[0] + EDGE_MM, box[1] + EDGE_MM, box[2] - EDGE_MM, box[3] - EDGE_MM)
    if r[0] >= r[2] or r[1] >= r[3] or not _hits(r, to_sheet(place, u0, v0) + to_sheet(place, u1, v1)):
        return False
    return _inside(place, (r[0] + r[2]) / 2, (r[1] + r[3]) / 2) or any(
        _seg_hits(to_sheet(place, *a), to_sheet(place, *b), r) for a, b in _segments(place['geom']))


# ---------------------------------------------------------------- one rule each: [(line, sheet, item or None)]
def _on_part(doc, sheet, views, name):
    out = []
    shown = [(el, place) for el, place in views.values() if _is_standard(el)]
    for el in sheet.get('elements') or []:
        if el.get('type') not in ('dim', 'hole', 'text_note') or el.get('view') in views and not _is_standard(views[el['view']][0]):
            continue
        box = _text_rect(doc, sheet, el)
        hit = next((v for v, place in shown if box and on_part(place, box)), None)
        if hit is not None:
            out.append(('%s sits on the part in the %s view: move its text off the view' % (name(el), _view_name(hit)), sheet, el))
    return out


def _view_name(view):
    from .partdims import _view_name as say
    return say(view)


def _side(el):
    up = float(el.get('offset') or 10.0) >= 0
    return ('above' if up else 'below') if el['orient'] == 'h' else ('left' if up else 'right')


def _on_edge(place, p, k, end):
    """Sheet mm of the extension line from p, along the axis that is not k, to `end` that lie on one visible straight line."""
    j = 1 - k
    lo, hi = sorted((p[j], end))
    best = 0.0
    for e in snap_index(place['geom']).edges:
        if e['style'] == 'vis' and abs(e['a'][k] - p[k]) <= SAME and abs(e['b'][k] - p[k]) <= SAME:
            best = max(best, min(hi, max(e['a'][j], e['b'][j])) - max(lo, min(e['a'][j], e['b'][j])))
    return best * place['s']


def _sides(sheet, lengths, name, skip):
    """Rule 62: the side of the view a length dimension is on."""
    from .autodims import _segments, ext_score
    out = []
    for el, place in lengths:
        if el['id'] in skip:
            continue
        ends, side, geom, s = _ends(el, place), _side(el), place['geom'], place['s']
        k = 0 if el['orient'] == 'h' else 1
        line, other = to_model(place, *_line_at(el))[1 - k], OPPOSITE[side]
        if any(_on_edge(place, p, k, line) >= ON_EDGE_MM for p in ends):
            out.append(('%s has an extension line along the edge it measures: start it at the end of that edge nearest the dimension' % name(el), sheet, el))
            continue
        segs = _segments(geom)
        (n0, run0), (n1, run1) = (ext_score(geom, el['orient'], sd, ends[0], ends[1], 1.0 / s, segs) for sd in (side, other))
        if n1 < n0:
            out.append(('%s crosses more of its view than it has to: put it %s the view' % (name(el), WHERE[other]), sheet, el))
        elif n1 == n0 and (run0 - run1) * s > FAR_MM:
            out.append(('%s is on the far side from what it measures: put it %s the view' % (name(el), WHERE[other]), sheet, el))
    return out


def _line_at(el):
    """A sheet point on a length dimension's own line."""
    from .canvas import dimension_layout
    return dimension_layout(el, '0')['a']


def _pairs(doc, sheet, lengths, name):
    """Rules 48 and 49 between two length dimensions of one view: too close to tell apart, and the longer one inside."""
    out = []
    rows = []
    for el, place in lengths:
        k = 0 if el['orient'] == 'h' else 1
        span = sorted((float(el['xy'[k] + '1']), float(el['xy'[k] + '2'])))
        rows.append((el, place, k, span, _line_at(el)[1 - k], _side(el)))
    for i, (a, place, k, sa, _at, _sd) in enumerate(rows):
        for b, place2, k2, sb, _at2, _sd2 in rows[:i]:
            if place2['view'] != place['view'] or k2 != k or _text(doc, sheet, a) == _text(doc, sheet, b):
                continue
            apart = [abs(p - q) for p, q in zip(sa, sb)]
            if SAME * place['s'] < max(apart) < NEAR_MM and not _in_detail(doc, place, k, sa, sb):
                out.append(('%s and %s are too close to tell apart at this scale: show the small step in a detail'
                            % (name(a), _lower(name(b))), sheet, a))
    for a, place, k, sa, at, side in rows:            # a: the longer one, nearer the view
        for b, place2, k2, sb, at2, side2 in rows:
            if a is b or place2['view'] != place['view'] or k2 != k or side2 != side:
                continue
            nearer = (at2 - at) * (1 if side in ('above', 'right') else -1) > 0.5
            if nearer and sa[1] - sa[0] > sb[1] - sb[0] + 0.1 and sa[0] <= sb[0] + 0.1 and sa[1] >= sb[1] - 0.1:
                out.append(('%s is outside the longer %s: swap them' % (name(b), _lower(name(a))), sheet, b))
    return out


def _lower(text):
    return text[:1].lower() + text[1:]


def _in_detail(doc, place, k, sa, sb):
    """True when a detail of this view shows the ends that differ."""
    from .detail import boundary_center
    for sh in doc.sheets:
        for el in sh.get('elements') or []:
            if el.get('type') != 'view' or el.get('kind') != 'detail' or el.get('parent') != place['view'] or not el.get('detail'):
                continue
            circle = boundary_center(el['detail'])
            if all(abs(x - circle[k]) <= circle[2] for p, q in zip(sa, sb) if abs(p - q) > SAME * place['s'] for x in (p, q)):
                return True
    return False


def _twice(doc, rows, name):
    """Rule 49: one length between the same two places of the model given twice, in whatever views."""
    from .partdims import _model_axis
    seen, out = {}, []
    for sheet, el, place in rows:
        k = 0 if el['orient'] == 'h' else 1
        ax = _model_axis(place, k)
        if ax is None:
            continue
        at = sorted((p[k] if ax[1] else -p[k]) for p in _ends(el, place))
        old = next((o for o in seen.get(ax[0], ()) if all(abs(p - q) <= SAME for p, q in zip(o[0], at))), None)
        if old is None:
            seen.setdefault(ax[0], []).append((at, sheet, place['view']))
        else:
            view = next(e for e in old[1]['elements'] if e.get('id') == old[2])
            out.append(('%s is already given in the %s view on sheet %d: keep one'
                        % (name(el), _view_name(view), doc.sheets.index(old[1]) + 1), sheet, el))
    return out


def _mixed(sheet, lengths, name):
    """Rule 50: ordinates and plain length dimensions on one sheet; one line, at the first of them."""
    if not lengths or not any(e.get('type') == 'part_dims' for e in sheet.get('elements') or []):
        return []
    n = len(lengths)
    return [('%s on a sheet of ordinates: give %s as %s, one method per drawing'
             % (name(lengths[0][0]) + (' is a plain dimension' if n == 1 else ' and %d more are plain dimensions' % (n - 1)),
                'this size' if n == 1 else 'these sizes', 'an ordinate' if n == 1 else 'ordinates'), sheet, lengths[0][0])]


def _slots(doc):
    """Rule 53: a slot of the Dimensions sheets whose ends no shown ordinate or dimension of its view gives."""
    from .features import num
    from .partdims import _all_parts, ordinates
    parts = _all_parts(doc)
    lines, units, out = ordinates(parts), shown_units(doc.properties), []
    for el, view, place, what in parts:
        sheet = next(s for s in doc.sheets if any(e is el for e in s.get('elements') or []))
        given = [[r['at'] for r in lines.get((el['id'], axis), []) if not r['hidden']] for axis in 'uv']
        for e in sheet['elements']:
            if e.get('type') == 'dim' and e.get('view') == view['id']:
                for a in (e.get('anchors') or {}).values():
                    for k in (0, 1):
                        given[k] += [float(a['uv'[k]])] if isinstance(a, dict) and 'uv'[k] in a else []
        for s in what['slots']:
            if not all(any(abs(end[k] - g) <= 2 * SAME for g in given[k]) for end in s['ends'] for k in (0, 1)):
                out.append(('the slot %s X %s in the %s view has no size to the center of each end: show its ordinates again'
                            % (num(s['w'], units), num(s['l'], units), _view_name(view)), sheet, view))
    return out


def _leaders(doc, sheet, views, name):
    """Rule 63: a note's leader ends on the part, and on the size its text names."""
    from .units import units_of
    out = []
    inch = units_of(shown_units(doc.properties)) == 'in'
    mm, tol = (25.4, 0.0051 * 25.4) if inch else (1.0, 0.051)      # the text is rounded to its last place
    for el in sheet.get('elements') or []:
        view = views.get(el.get('view'))
        if el.get('type') != 'text_note' or view is None or 'ax' not in el or not _is_standard(view[0]) or is_pictorial(view[1]):
            continue
        place, x, y = view[1], float(el['ax']), float(el['ay'])
        a = (el.get('anchors') or {}).get('a') or {}
        if a.get('lost'):
            continue
        u, v = to_model(place, x, y)
        idx = snap_index(place['geom'])
        if a.get('kind', 'point') == 'point' and not _inside(place, x, y) and not _near_line(idx, u, v, OFF_MM / place['s']):
            out.append(('%s points at nothing: end its leader on the feature it names' % name(el), sheet, el))
            continue
        size = SIZE.search(_text(doc, sheet, el).upper())
        if not size:
            continue
        r = float(size.group(2)) * mm / (1.0 if size.group(1) == 'R' else 2.0)
        same = [q for q in idx.rounds if q['kind'] in ROUND_KINDS[:2] and q['style'] == 'vis' and abs(q['r'] - r) <= tol]
        off = [math.dist(q['c'], (u, v)) - q['r'] for q in same]
        if same and not any(d <= 0.2 if size.group(1) != 'R' else abs(d) <= 0.2 for d in off):
            out.append(('%s ends on another size: end its leader on the %s%s it names' % (name(el), size.group(1), size.group(2)), sheet, el))
    return out


def _two_leaders(doc, sheet, views, name):
    """Rule 21d: one leader for each hole in a view. A size typed or dimensioned on a hole that has its callout is a second one."""
    from .features import rims
    out, said = [], []
    items = [e for e in sheet.get('elements') or [] if e.get('type') in ('hole', 'dim', 'text_note')]
    for el in sorted(items, key=lambda e: e['type'] != 'hole'):         # the hole's own callout comes first
        view = (el.get('bind') or {}).get('view') or el.get('view')
        a = (el.get('anchors') or {}).get('p1' if el['type'] == 'dim' else 'a') or {}
        if view not in views or a.get('lost'):
            continue
        if el['type'] == 'text_note':
            if 'ax' not in el or not SIZED.search(_text(doc, sheet, el).upper()):
                continue
            at, room = to_model(views[view][1], float(el['ax']), float(el['ay'])), 0.6 / views[view][1]['s']
        elif 'u' not in a or el['type'] == 'dim' and el.get('measure') not in ('diameter', 'radius'):
            continue
        else:
            at, room = (a['u'], a['v']), None
        if any(v == view and (math.dist(c, at) <= r + room if room else math.dist(c, at) < 0.05 and (el['type'] == 'hole' or (a.get('r') or 0) <= r + 0.05))
               for v, c, r in said):
            out.append(('%s is a second leader on a hole that has its callout: take it off, or put its words on the callout' % name(el), sheet, el))
        elif el['type'] == 'hole':
            said.append((view, at, max(rims(el['feature'])) if el.get('feature') else a.get('r') or 0))
    return out


def _near_line(idx, u, v, tol):
    from .anchors import _round_distance, _seg_distance
    return any(_seg_distance(e['a'], e['b'], u, v)[0] <= tol for e in idx.edges) or any(
        (_round_distance(r, u, v) or 0.0) <= tol for r in idx.rounds) or any(
        _seg_distance(p, q, u, v)[0] <= tol for pts, _style, _line in idx.curves for p, q in zip(pts, pts[1:]))


def _angles(doc, sheet, name):
    """Rule 72: text too close to an angle's text, on views and in details."""
    items = [(el, _text_rect(doc, sheet, el)) for el in sheet.get('elements') or [] if el.get('type') in ('dim', 'hole', 'text_note')]
    items = [(el, b) for el, b in items if b]
    out, done = [], set()
    for a, p in items:
        if a.get('measure') != 'angle':
            continue
        for b, q in items:
            if a is b or b['id'] in done or p[0] >= q[2] + ANGLE_MM or q[0] >= p[2] + ANGLE_MM or p[1] >= q[3] + ANGLE_MM or q[1] >= p[3] + ANGLE_MM:
                continue
            out.append(('%s is too close to the angle %s: move it to the open side' % (name(b), _text(doc, sheet, a)), sheet, b))
        done.add(a['id'])
    return out


def _printed(it):
    """(x0, y0, x1, y1) of the letters of one text item: its lines without the space above and below them."""
    pts = _letters(it)
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def _letters(it):
    """The four corners of the letters of one text item, turned as they print."""
    from .font import text_width_mm
    _k, x, y, text, h, ha, va, rot, bold = it[:9]
    rows = text.split('\n')
    w, tall = max(text_width_mm(t, h, bold) for t in rows), 1.6 * h * len(rows)
    left = {'center': -w / 2, 'right': -w}.get(ha, 0.0)
    low = {'center': -tall / 2, 'top': -tall}.get(va, 0.0)
    a, b, c, d = left + 0.2, low + 0.3 * h, left + w - 0.2, low + tall - 0.3 * h
    c0, s0 = {0: (1.0, 0.0), 90: (0.0, 1.0)}.get(rot) or (math.cos(math.radians(rot)), math.sin(math.radians(rot)))
    return [(x + u * c0 - v * s0, y + u * s0 + v * c0) for u, v in ((a, b), (c, b), (c, d), (a, d))]


def _in_text(p, q, pts):
    """Sheet mm of the line p - q inside a text with these corners (`_letters`)."""
    (x, y), w = pts[0], math.dist(pts[0], pts[1]) or 1.0
    e = ((pts[1][0] - x) / w, (pts[1][1] - y) / w)
    p, q = (((a[0] - x) * e[0] + (a[1] - y) * e[1], (a[1] - y) * e[0] - (a[0] - x) * e[1]) for a in (p, q))
    return _run_in(p, q, (0.0, 0.0, w, math.dist(pts[1], pts[2])))


def _run_in(p, q, box):
    """Sheet mm of the line p - q inside a rectangle."""
    lo, hi = 0.0, 1.0
    for k in (0, 1):
        d = q[k] - p[k]
        if abs(d) < 1e-9:
            if not box[k] < p[k] < box[k + 2]:
                return 0.0
            continue
        a, b = sorted(((box[k] - p[k]) / d, (box[k + 2] - p[k]) / d))
        lo, hi = max(lo, a), min(hi, b)
    return max(0.0, hi - lo) * math.dist(p, q)


def _cells(x0, y0, x1, y1):
    return [(i, j) for i in range(int(x0 // CELL_MM), int(x1 // CELL_MM) + 1) for j in range(int(y0 // CELL_MM), int(y1 // CELL_MM) + 1)]


def _overprint(doc, name, listed, canvases):
    """Rule 13a: text over other text and lines through a text, on the sheets as they print. One line for each item and kind.
    One-letter marks sit on lines on purpose, a text with its own white ground hides what is under it, and text round an angle
    is rule 72's. A view that prints "Out of date" is listed for that. listed: ids of items on the part already (rule 49), whose text the part's own lines are bound to run through."""
    from .auxview import _meet
    from .render import EXPLODE_OUT_OF_DATE, OUT_OF_DATE
    out = []
    for sheet, canvas in zip(doc.sheets, canvases):
        views = {e.get('id'): e for e in sheet.get('elements') or [] if e.get('type') == 'view'}
        texts, lines, grid = [], [], {}
        for (first, el), (end, _next) in zip(canvas.drawn, canvas.drawn[1:]):
            for it in canvas.items[first:end]:
                if it[0] == 'pl' and len(it[1]) > 1:
                    lines.append((el, it[1] + it[1][:1] if it[3] else it[1]))
                elif it[0] == 'tx' and it[3].strip() and not it[9] and el.get('measure') != 'angle' and it[3] not in (OUT_OF_DATE, EXPLODE_OUT_OF_DATE):
                    texts.append((el, ' '.join(it[3].split()), _printed(it), _letters(it)))
        for n, (_el, _text_, box, _pts) in enumerate(texts):
            for c in _cells(*box):
                grid.setdefault(c, []).append(n)

        def say(el, text):
            shown = el if el.get('type') in ('dim', 'hole', 'text_note', 'balloon', 'note_flag') else views.get(el.get('view'), el)
            return (name(sheet, el) if shown is el and el.get('type') != 'view' else '"%s"' % text), shown
        over, through = {}, {}
        for n, (el, text, a, pts) in enumerate(texts):
            for m in {m for c in _cells(*a) for m in grid[c] if m > n}:
                b = texts[m][2]
                if min(a[2], b[2]) - max(a[0], b[0]) > 0 and min(a[3], b[3]) - max(a[1], b[1]) > 0 and _meet(pts, texts[m][3]):
                    over.setdefault(id(texts[m][0]), []).append((texts[m], texts[n]))
        for el, pts in lines:
            for p, q in zip(pts, pts[1:]):
                hits = {n for c in _cells(min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])) for n in grid.get(c, ())}
                for n in hits:
                    own = texts[n][0]
                    if len(texts[n][1]) > 1 and not (el.get('type') == 'view' and own.get('id') in listed) and _in_text(p, q, texts[n][3]) > THROUGH_MM:
                        through.setdefault(id(own), {})[n] = texts[n]
        for pairs in over.values():
            (el, text, *_a), (el2, text2, *_b) = pairs[0]
            (what, shown), (other, _s) = say(el, text), say(el2, text2)
            out.append(('%s is printed over %s%s: move one of them, or draw the view larger'
                        % (what, _lower(other), _more(len(pairs))), sheet, shown))
        for rows in through.values():
            rows = [rows[n] for n in sorted(rows)]
            what, shown = say(*rows[0][:2])
            fix = 'put that size or leader on another side of the view' if rows[0][0].get('type') == 'view' else (
                'make its text smaller' if rows[0][0].get('type') == 'bom' else 'move the text or the leader clear, or draw the view larger')
            out.append(('%s has a line through it%s: %s' % (what, _more(len(rows)), fix), sheet, shown))
    return out


def _decimals(doc, sizes, canvases):
    """ADR-295: a size prints the decimals the model gives it. sizes: the texts printed with no tolerance of their own. One with more
    decimals than the tolerance block has rows has no tolerance, and so has a whole number on an inch sheet; one typed two ways in Fusion
    where nothing tells which feature it is prints the fewer. No zero is added to a size nobody typed, so it is listed (ADR-331).
    A saved drawing that keeps its words (ADR-330) is judged by what it prints: a size this version would write otherwise is left out."""
    from .annotate import block_tiers
    out, tiers = [], block_tiers(doc.properties)
    if doc.words:
        sizes &= {n for sh in canvases for (first, el), (end, _next) in zip(sh.drawn, sh.drawn[1:]) if el and el.get('type') not in ('view', 'notes')
                  for it in sh.items[first:end] if it[0] == 'tx' for n in re.findall(r'\d*\.?\d+', it[3])}
    most = max((t['decimals'] for t in tiers), default=None)
    fine = sorted((t for t in sizes if most is not None and len(t.partition('.')[2]) > most), key=float)
    if fine:
        out.append(('%s %s more decimals than the tolerance block has rows, so no tolerance applies: give %s one, or change it in Fusion'
                    % (_some(fine), 'has' if len(fine) == 1 else 'have', 'it' if len(fine) == 1 else 'each'), None, None))
    rows = {t['decimals'] for t in tiers}
    bare = sorted((t for t in sizes if rows and '.' not in t and 0 not in rows and float(t)), key=float)
    if bare:
        out.append(('%s %s no decimals and the tolerance block has no row for that, so no tolerance applies: add zeros in Decimals, give %s a tolerance, '
                    'or type the decimals in Fusion' % (_some(bare), 'has' if len(bare) == 1 else 'have', 'it' if len(bare) == 1 else 'each'), None, None))
    plain = sorted((t for t in sizes.untyped if t in sizes and t not in bare and t not in fine), key=float)
    if plain:
        out.append(('Nobody typed the decimals of %s, so %s with no zero added: add zeros in Decimals where a size needs a closer tolerance'
                    % (_some(plain), 'it prints' if len(plain) == 1 else 'they print'), None, None))
    for text, low, high, untyped in sorted(sizes.mixed):
        if text in sizes and untyped:
            out.append(('%s is typed in Fusion with %d decimals for one hole and not typed for another, and nothing tells which of them this '
                        'one is a copy of; the drawing prints %s' % (text, high, low or 'none'), None, None))
        elif text in sizes:
            out.append(('%s is typed in Fusion with %d and with %d decimals, and nothing tells which feature this is; the drawing '
                        'prints %s' % (text, low, high, low or 'none'), None, None))
    return out


def _some(texts, most=6):
    more = len(texts) - most
    return ', '.join(texts[:most]) + (' and %d more' % more if more > 0 else '')


def on_3d_views(doc, name):
    """Rule 49 (ADR-302, ADR-305): [(line, sheet, item)] for sizes on a view that looks along no model axis or on a round edge a view
    shows at an angle, on any drawing (one made before has them), and for the notes and note flags an engineer put on one of a part or weldment. Balloons belong there."""
    from .weldment import data_of
    one = not doc.bom or data_of(doc.properties) is not None
    out = []
    for sheet in doc.sheets:
        views = {k for k, (_el, place) in _places(doc, sheet).items() if is_pictorial(place)}
        for el in sheet.get('elements') or []:
            if el.get('view') not in views:
                rim = (el.get('anchors') or {}).get('a' if el.get('type') == 'hole' else 'p1') or {}
                if rim.get('kind') == 'ellipse' and (el['type'] == 'hole' or el.get('measure') in ('diameter', 'radius')):
                    out.append(('%s sizes a round edge its view shows at an angle: give it in a view that looks straight at it' % name(sheet, el), sheet, el))
                continue
            if el['type'] in ('dim', 'hole'):
                out.append(('%s is on a 3D view: give it in a view that looks straight at its feature' % name(sheet, el), sheet, el))
            elif one and el['type'] in ('text_note', 'note_flag'):
                out.append(('%s points at a 3D view: a view that looks straight at the feature shows it better' % name(sheet, el), sheet, el))
    return out


def _side_in_model(basis, a, slopes):
    """True when a side of an angle, as its view draws it, is parallel to the screen in the model; None when no sloping edge or
    face of the model lies there. A level or upright side always counts as parallel."""
    (u0, v0), (u1, v1) = a['a'], a['b']
    size = math.hypot(u1 - u0, v1 - v0)
    if not size or min(abs(u1 - u0), abs(v1 - v0)) < 1e-4 * size:
        return True
    su, sv = (u1 - u0) / size, (v1 - v0) / size
    toward, right, up = basis
    tol = max(0.02, 1e-4 * size)

    def dot(p, q):
        return sum(x * y for x, y in zip(p, q))
    found = None
    for n, d in slopes[1]:          # a face seen on its edge shows its own slope, whatever way its edges run
        if abs(dot(n, toward)) < 1e-4 and abs(dot(n, right) * su + dot(n, up) * sv) < 1e-3 and abs(dot(n, right) * u0 + dot(n, up) * v0 - d) < tol:
            return True
    for p, q in slopes[0]:
        ends = [(dot(e, right) - u0, dot(e, up) - v0) for e in (p, q)]
        if any(abs(x * sv - y * su) > tol for x, y in ends):
            continue
        lo, hi = sorted(x * su + y * sv for x, y in ends)
        if min(hi, size) - max(lo, 0.0) > tol:
            if abs(dot(p, toward) - dot(q, toward)) < 1e-3 * math.dist(p, q):
                return True
            found = False
    return found


def angles_not_true(doc, name, slopes):
    """Rule 49: [(line, sheet, item)] for angles whose sides are not parallel to their view, which then prints another angle than
    the model has. Sections are left out. slopes: `vieweng.holes.slopes` of the model, or None."""
    out = []
    for sheet in doc.sheets if slopes else ():
        views = _places(doc, sheet)
        for el in sheet.get('elements') or []:
            view, ends = views.get(el.get('view')), (el.get('anchors') or {}).values()
            if el.get('type') != 'dim' or el.get('measure') != 'angle' or view is None or view[1]['geom'].get('section') or is_pictorial(view[1]):
                continue
            basis = view_basis(view[1])
            if basis and any(_side_in_model(basis, a, slopes) is False for a in ends if a.get('a') and not a.get('lost')):
                out.append(('%s is not the angle in the model, because its sides are not parallel to this view: give it in a view or section '
                            'that looks straight at it' % name(sheet, el), sheet, el))
    return out


def _more(n):
    return ', and %d more here' % (n - 1) if n > 1 else ''


def _words(doc, name):
    """Rule 47: labels that name a snap feature with nothing that shows its shape, and sizes over the bumps."""
    out = []
    drawn = any(e.get('type') == 'view' and e.get('kind') in ('detail', 'section') for s in doc.sheets for e in s.get('elements') or [])
    texts = [(None, None, str(n.get('text') or '')) for n in doc.notes]
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') in ('dim', 'hole', 'text_note'):
                texts.append((sheet, el, _text(doc, sheet, el)))
            elif el.get('type') == 'view':
                texts.append((sheet, el, str(el.get('label') or '')))
            elif el.get('type') == 'part_dims':
                view = next((e for e in sheet['elements'] if e.get('id') == el.get('view')), None)
                texts += [(sheet, view, str(e.get('name') or '')) for e in el.get('edits') or []]
    snap = False
    for sheet, el, text in texts:
        text = ' '.join(text.upper().split())
        said = '"%s"' % (text if len(text) <= 40 else text[:39].rstrip() + '\u2026')
        if OVER_BUMPS.search(text):
            out.append(('%s gives a size over the bumps: size the bump itself in a detail' % said, sheet, el))
        elif SNAP.search(text) and not drawn and not snap:
            snap = True
            out.append(('%s names a snap feature: add a detail of its face and a section of its profile' % said, sheet, el))
    return out


def _model_note(doc):
    """Rule 64: sizes no view gives, on a drawing where nothing says the 3D model has them. The Dimensions sheet always does."""
    from .partdims import _said, dims_sheets, undrawn_radii
    left = len(undrawn_radii(doc)) + sum(int(doc.properties.get(k) or 0) for k in ('unseen_holes', 'tilted_holes'))
    if not left or dims_sheets(doc) or MODEL_NOTE.search(_said(doc)):
        return []
    return [('%d size%s left to the 3D model: add a note that the 3D model defines every size not shown'
             % (left, ' is' if left == 1 else 's are'), None, None)]


def problems(doc, name, skip=()):
    """[(line, sheet or None, item or None)] for a part drawing; an assembly's gives only text over text and lines through a text.
    name(sheet, item): what the editor calls an item. skip: ids of overall sizes the caller already lists for their extension lines."""
    from .render import render_sheets
    if doc.bom:
        return _overprint(doc, name, (), render_sheets(doc))
    out, rows, listed = [], [], set()
    for sheet in doc.sheets:
        def say(el, sheet=sheet):
            return name(sheet, el)
        views = _places(doc, sheet)
        lengths = _lengths(sheet, views)
        rows += [(sheet, el, place) for el, place in lengths]
        on = _on_part(doc, sheet, views, say)
        listed |= {el['id'] for _line, _sheet, el in on}
        out += on + _sides(sheet, lengths, say, skip) + _pairs(doc, sheet, lengths, say)
        out += _mixed(sheet, lengths, say) + _leaders(doc, sheet, views, say) + _two_leaders(doc, sheet, views, say) + _angles(doc, sheet, say)
    by_id = {id(el): sheet for sheet, el, _p in rows}
    out += _twice(doc, rows, lambda el: name(by_id[id(el)], el))
    with watch_sizes() as sizes:
        canvases = render_sheets(doc)
    return out + _overprint(doc, name, listed, canvases) + _decimals(doc, sizes, canvases) + _slots(doc) + _words(doc, name) + _model_note(doc)
