"""A section along a hole that no view can show, on a sheet of its own, with the hole's callout at its wall (handbuilt-cad DRAWING-RULES 21c, 21d;
ADR-309). It is an ordinary section view: el['along'] on it keeps which hole it was cut for, so it goes along when the model changes."""
import math

from . import auxview
from .autodims import _drawn_circle
from .features import holes_in_view, rims
from .section import _cross, _dot, _norm

GAP = 34.0          # sheet mm between the two views: the cut line's arrow and letter, and the caption
SIDE = 26.0         # beside them: the cut line's ends
PROBE = 'cutview:'  # views drawn only to look for holes in
CALLOUT = 60.0      # and the callout
# the view that is cut, which way the section looks at the viewer, and its cut line along right or up of that view (`auxview.section_sheet`)
CUTS = (('top', (0.0, -1.0, 0.0), 'right'), ('front', (1.0, 0.0, 0.0), 'up'), ('front', (0.0, 0.0, 1.0), 'right'))


def is_cut(el):
    return bool(el and el.get('type') == 'view' and el.get('kind') == 'section' and el.get('along'))


def is_callout(el):
    """A callout at the wall of a hole that a section was cut along: there is no round edge there to match it by."""
    return el.get('type') == 'hole' and bool(el.get('along'))


def _open_ends(rec):
    """The directions a viewer looks at the hole from: its open end, or both ends of a through hole."""
    d = tuple(rec['dir'])
    back = tuple(-c for c in d)
    return [d, back] if rec['through'] else [d if (rec.get('open') or 1) > 0 else back]


def _shown(features, place, basis):
    """The model's holes this view shows whole, with an equal one behind that the callout also gives."""
    holes = holes_in_view(features, basis)
    wide = lambda h: not h['rec'].get('angled') and _drawn_circle(place['geom'], (h['u'], h['v']), [h['r'], h['rmax'] or h['r']] + rims(h['rec']), 0.05)
    seen = [h for h in holes if not h.get('far') and (auxview.rim(place, h) or wide(h))]
    both = [(h['u'], h['v']) for h in seen if h['rec'].get('both')]
    return {h['index'] for h in seen} | {h['index'] for h in holes if h.get('twin') and any(math.dist((h['u'], h['v']), p) < 0.05 for p in both)}


def hidden(doc, step, features, angled=()):
    """The model's holes that no view can show whole: not one on the drawing, and not one from the front, top, right or behind. angled: those
    in angled faces that `auxview.place` found covered."""
    from . import anchors as A
    from .engines import small_part_pct
    from .formedpart import is_told
    from .partdims import BEHIND, VIEWS
    from .viewsheet import clear_view_geometry, project_display, register_view_geometry, view_geometry
    holes = features['holes']
    left = {i for i, rec in enumerate(holes) if not is_told(doc, rec)}
    done = set()
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            place = A.view_place(doc, sheet, el) if el.get('type') == 'view' and el.get('kind') in (None, 'standard', 'auxiliary') else None
            basis = A.view_basis(place) if place else None
            if basis and left:
                left -= _shown(features, place, basis)
                done.add(tuple(round(c) for c in basis[0]) if max(abs(c) for c in basis[0]) > 0.9999 else None)
    ours = {tuple(e['along']['key']) for s in doc.sheets for e in s.get('elements') or [] if is_cut(e)}
    left = {i for i in left if holes[i]['axis'] or i in angled or _key(holes[i]) in ours}
    if not any(holes[i]['axis'] for i in left):
        return left
    front = next((e for e in doc.sheets[0].get('elements') or [] if e.get('id') == 'v_front'), {})
    for name in [n for n, _ident in VIEWS] + list(BEHIND.values()):
        toward = A.view_basis({'geom': {'name': name}})[0]
        if tuple(round(c) for c in toward) in done or not any(_dot(w, toward) > 0.9999 for i in left if holes[i]['axis'] for w in _open_ends(holes[i])):
            continue
        geom = view_geometry(register_view_geometry(PROBE + name, project_display(step, name, front, small_part_pct(doc.properties.get('small_part_pct')))))
        left -= _shown(features, {'geom': geom}, A.view_basis({'geom': geom}))
    clear_view_geometry(PROBE)
    return left


def _seen(rec):
    """(the direction the hole is read from, its record as a callout prints it, its key)."""
    toward = max(_open_ends(rec))
    found = holes_in_view({'holes': [rec]}, auxview._any_basis(toward))
    return toward, found[0]['rec'], found[0]['key']


def _key(rec):
    toward, _rec, key = _seen(rec)
    return (auxview._told_key(toward, key),)


def _groups(features, which):
    out = {}
    for i in sorted(which):
        out.setdefault(_key(features['holes'][i]), []).append(i)
    return out


def update(doc, step, features, angled=(), workers=None):
    """Give each hole that no view can show its section, and let the ones there are follow the model: a new place, a new size, or gone. A
    section the engineer deleted stays deleted; Checks lists its holes."""
    old = [e for s in doc.sheets for e in s['elements'] if is_cut(e)]
    if not old and not features.get('holes'):
        return
    groups, told = _groups(features, hidden(doc, step, features, angled)), doc.properties.setdefault('cut_told', [])
    middle = lambda i: features['holes'][i]['center']
    for el in old:
        key = tuple(el['along']['key'])
        if key not in groups:           # another size now: the nearest hole the same way that has no section yet
            way = key[0].split('|')[0]
            near = [(min(math.dist(middle(i), el['along']['at']) for i in ids), k) for k, ids in groups.items()
                    if k[0].split('|')[0] == way and k[0] not in told]
            key = min(near, default=(0, None))[1]
        if key is None:
            drop(doc, el)
            continue
        ids = groups.pop(key)
        _aim(doc, step, features, el, min(ids, key=lambda i: math.dist(middle(i), el['along']['at'])), len(ids), key, workers)
        told += [key[0]] if key[0] not in told else []
    for key, ids in groups.items():
        if key[0] not in told and _make(doc, step, features, ids, key, workers):
            told.append(key[0])
    if not told:
        doc.properties.pop('cut_told')


def unplaced(doc):
    """The letters of these sections that give a hole's size and have no dimension yet for where it is."""
    dims = {e.get('view') for s in doc.sheets for e in s.get('elements') or [] if e.get('type') == 'dim'}
    return [e['letter'] for s in doc.sheets for e in s.get('elements') or [] if is_cut(e) and e['id'] not in dims]


def drop(doc, el):
    """Take a section off with its callout, and its sheet when nothing else was put there."""
    from .anchors import unbind_view
    for sheet in doc.sheets:
        sheet['elements'] = [e for e in sheet['elements'] if e is not el and not (is_callout(e) and e.get('view') == el['id'])]
    unbind_view(doc, el['id'])
    doc.sheets[:] = [s for s in doc.sheets if not str(s.get('id')).startswith('cut') or any(e.get('id') != 'v_' + s['id'] for e in s['elements'])]


def _line(where, box, at, way):
    """The two ends of the cut line across the parent view, sheet mm, so that the arrows point away from the viewer of the section."""
    from . import anchors as A
    u0, u1, v0, v1 = box
    x, y = A.to_sheet(where, *at)
    (x0, y0), (x1, y1), room = A.to_sheet(where, u0, v0), A.to_sheet(where, u1, v1), 6.0
    return [[round(c, 4) for c in p] for p in {
        'top': ((x1 + room, y), (x0 - room, y)), 'side': ((x, y1 + room), (x, y0 - room)), 'front': ((x0 - room, y), (x1 + room, y))}[way]]


def _choice(d):
    """The first of CUTS that cuts along direction d, or None."""
    return next((c for c in CUTS if abs(_dot(c[1], d)) < 1e-3), None)


def _way(choice):
    return 'side' if choice[2] == 'up' else 'front' if choice[1][2] else 'top'


def _aim(doc, step, features, el, i, count, key, workers=None):
    """Cut the section through hole i of the model and put its callout at the wall there."""
    from . import anchors as A
    from .modelchange import _refit
    from .model import find_element
    from .section import project_section
    from .viewsheet import _section_due
    rec = features['holes'][i]
    sheet, parent = find_element(doc, el['parent'])
    where = A.view_place(doc, sheet, parent) if parent else None
    choice = _choice(rec['dir'])
    if where is None or choice is None:
        return
    basis, at = A.view_basis(where), rec['center']
    if math.dist(at, el['along'].get('at') or (math.inf,) * 3) > 1e-4:
        el['cut'] = _line(where, where['geom']['extent'], (_dot(at, basis[1]), _dot(at, basis[2])), _way(choice))
    el['along'] = {'key': list(key), 'at': [round(float(c), 5) for c in at]}
    if _section_due(doc, el):
        project_section(step, doc, el, workers)
        _refit(doc, [el['id']])
    call = next((e for s in doc.sheets for e in s['elements'] if is_callout(e) and e.get('view') == el['id']), None)
    if call is not None:
        _callout(doc, el, call, features, i, count)


def _tip(place, rec):
    """An anchor on the hole's wall, halfway down its bore."""
    from . import anchors as A
    toward, right, up = A.view_basis(place)
    d, r = rec['dir'], rec['dia'] / 2.0
    side = _norm(_cross(d, toward))
    side = side if (_dot(side, up), _dot(side, right)) > (1e-6, 0) else tuple(-c for c in side)
    deep = min(rec.get('depth') or 4 * r, 4 * r) * 0.6
    down = tuple(-c for c in _open_ends(rec)[0])
    p = [c + deep * a + r * b for c, a, b in zip(rec['center'], down, side)]
    u, v = _dot(p, right), _dot(p, up)
    return A.snap(place, u, v, max(0.05, r * 0.1), prefer='edge') or {'u': round(u, 5), 'v': round(v, 5), 'kind': 'point'}


def _callout(doc, el, call, features, i, count):
    from . import anchors as A
    from .model import find_element
    sheet = find_element(doc, el['id'])[0]
    place = A.view_place(doc, sheet, el)
    rec = _seen(features['holes'][i])[1]
    old = A.to_model(place, call['ax'], call['ay'])
    call.update(feature={k: v for k, v in rec.items() if k != 'dir'}, count=count, dia=round(rec['dia'], 4), along=True)
    tip = _tip(place, features['holes'][i])
    if call.get('bind') and math.dist(old, (tip['u'], tip['v'])) > 1e-3:      # the text goes along with the hole
        tip['u0'], tip['v0'] = old
    call['anchors'] = {'a': tip}
    call['bind'] = A._snapshot(place)
    A._write(call, place, place)


def _make(doc, step, features, ids, key, workers=None):
    """A sheet with the view that is cut, the section and its callout. False when no section of front, right or top runs along the hole."""
    from . import anchors as A
    from .annotate import hole_callout_lines, scale_value
    from .layoutcheck import keepouts
    from .model import FRAME_MARGIN, _sheet_wh, alloc_id, projection_of, sheet_scale
    from .section import project_section
    from .viewsheet import STD_SCALES, view_geometry
    rec = features['holes'][ids[0]]
    choice, letter = _choice(rec['dir']), auxview._letter(doc)
    src = choice and next((e for e in doc.sheets[0]['elements'] if e.get('id') == 'v_' + choice[0]), None)
    geom = view_geometry(src.get('geom')) if src else None
    if geom is None or letter is None:
        return False
    used = {s.get('id') for s in doc.sheets}
    ident = next(i for i in ['cut'] + ['cut%d' % n for n in range(2, 99)] if i not in used)
    at = max(i for i, s in enumerate(doc.sheets) if i == 0 or str(s.get('id')).startswith(('dims', 'aux', 'cut')))
    sheet = {'id': ident, 'name': 'Section %s-%s' % (letter, letter), 'size': doc.sheets[0].get('size') or 'B', 'elements': []}
    parent = {'id': 'v_' + ident, 'type': 'view', 'label': choice[0].upper(), 'x': 0.0, 'y': 0.0, 'w': 1.0, 'h': 1.0, 'geom': src['geom']}
    el = {'id': 'sec_' + letter.lower(), 'type': 'view', 'kind': 'section', 'letter': letter, 'parent': parent['id'], 'x': 0.0, 'y': 0.0, 'w': 1.0, 'h': 1.0,
          'geom': 'section:sec_' + letter.lower(), 'along': {'key': list(key)}}
    for e in (parent, el):
        e.update({k: src[k] for k in ('style', 'quality') if k in src})
    sheet['elements'] = [parent, el]
    doc.sheets.insert(at + 1, sheet)
    basis = A.view_basis({'geom': geom})
    first = max([scale_value(sheet_scale(doc, s)) or 0 for s in doc.sheets if str(s.get('id')).startswith('dims')] or [1.0])

    def lay(s, label):
        sheet['scale'] = label
        u0, u1, v0, v1 = geom['extent']
        parent['w'], parent['h'] = round((u1 - u0) * s, 4), round((v1 - v0) * s, 4)
        el['cut'] = _line(A.view_place(doc, sheet, parent), geom['extent'], (_dot(rec['center'], basis[1]), _dot(rec['center'], basis[2])), _way(choice))
    lay(1.0, '1:1')
    project_section(step, doc, el, workers)
    cut = view_geometry(el['geom'])
    cu0, cu1, cv0, cv1 = cut['extent']
    width, height = _sheet_wh(doc, sheet)
    m = FRAME_MARGIN + 1.0
    taken, bounds = [r for _n, r in keepouts(doc, sheet, 1, width, height)], (m, m, width - m, height - m)
    count, here = len(ids), {'geom': cut}
    on_left = _tip(here, rec)['u'] < (cu0 + cu1) / 2
    lines = hole_callout_lines({'feature': _seen(rec)[1], 'count': count, 'dia': rec['dia']}, doc.properties)
    way, first_angle = _way(choice), projection_of(doc) == 'first'
    for s, label in STD_SCALES:
        if s > first + 1e-9:
            continue
        pw, ph = (geom['extent'][1] - geom['extent'][0]) * s, (geom['extent'][3] - geom['extent'][2]) * s
        cw, ch = (cu1 - cu0) * s, (cv1 - cv0) * s
        beside = way == 'side'
        w = pw + GAP + cw if beside else max(pw, cw)
        h = max(ph, ch) if beside else ph + GAP + ch
        left, right = (CALLOUT, SIDE) if on_left else (SIDE, CALLOUT)
        mid = auxview._free((-w / 2 - left, -h / 2 - 18.0, w / 2 + right, h / 2 + 24.0), taken, bounds, (width / 2, height / 2 + 15))
        if mid is None:
            continue
        lay(s, label)
        x0, y0 = mid[0] - w / 2, mid[1] - h / 2
        # third angle: the section stands where the arrows come from
        after = (way != 'front') != first_angle
        if beside:
            px, cx = (x0, x0 + pw + GAP) if after else (x0 + cw + GAP, x0)
            py = y0 + (h - ph) / 2
            cy = py + (cv0 - geom['extent'][2]) * s
        else:
            py, cy = (y0 + ch + GAP, y0) if after else (y0, y0 + ph + GAP)
            px = x0 + (w - pw) / 2
            cx = px + (cu0 - geom['extent'][0]) * s
        parent['x'], parent['y'], el['x'], el['y'], el['w'], el['h'] = (round(v, 4) for v in (px, py, cx, cy, cw, ch))
        lay(s, label)
        el['along']['at'] = [round(float(c), 5) for c in rec['center']]
        project_section(step, doc, el, workers)
        call = {'id': alloc_id(doc, 'hole'), 'type': 'hole', 'view': el['id'], 'ax': 0.0, 'ay': 0.0, 'x': 0.0, 'y': 0.0}
        here = A.view_place(doc, sheet, el)
        tip = A.to_sheet(here, *(lambda a: (a['u'], a['v']))(_tip(here, rec)))
        call['x'], call['y'] = round(cx - 10.0 if on_left else cx + cw + 10.0, 4), round(min(max(tip[1] + 12.0, cy + 5.0 * len(lines)), cy + ch + 12.0), 4)
        sheet['elements'].append(call)
        _callout(doc, el, call, features, ids[0], count)
        return True
    doc.sheets.remove(sheet)
    return False
