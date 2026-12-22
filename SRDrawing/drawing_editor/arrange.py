"""Arranging what is on the sheets (ADR-177): move, delete and line up several things at once, and move views to another
sheet. Like links.py, every function takes a drawing dict, never changes it, and returns (new drawing dict, result)."""
import copy

from sheet2d.commands import execute

from . import links

# What can be moved together with views: these stand at x, y; a tied leader tip stays on its edge.
MOVES = ('balloon', 'text_note', 'note_flag', 'rev_mark', 'weld', 'notes', 'weld_key', 'weld_table')
DELETES = {'balloon': 'delete_balloon', 'text_note': 'delete_text_note', 'dim': 'delete_dimension',
           'hole': 'delete_hole_callout', 'weld': 'delete_weld', 'rev_mark': 'delete_rev_mark',
           'note_flag': 'delete_note_flag'}
LINE_UP = ('left', 'center', 'right', 'top', 'middle', 'bottom', 'spread_h', 'spread_v')
GAP = 5.0       # sheet mm kept clear around a view that lands on another sheet


def _elements(doc, ids):
    """[(sheet, element)] for `ids`, each once, in the order given."""
    where = {el.get('id'): (sheet, el) for sheet in doc.get('sheets') or [] for el in sheet.get('elements') or []}
    out = []
    for i in dict.fromkeys(ids or []):
        if i not in where:
            raise ValueError('no %r on the drawing' % (i,))
        out.append(where[i])
    if not out:
        raise ValueError('ids: what to arrange')
    return out


def _tree(sheet, vid):
    """The view and every view linked to it, down the line."""
    out = [vid]
    for i in out:
        out.extend(c['id'] for c in links.children(sheet, i) if links.link_of(c)['linked'] and c['id'] not in out)
    return out


def _view_of(el):
    return (el.get('bind') or {}).get('view') or el.get('view')


def _slide(sheet, el, dx, dy, moving=()):
    """Move view `el` and what is linked to it. A linked view whose parent stays keeps its line with it."""
    link = links.link_of(el)
    if link['linked'] and link['parent'] not in moving:
        if link['side'] in ('left', 'right'):
            dy = 0.0
        else:
            dx = 0.0
    links._shift(sheet, el, dx, dy)
    return dx, dy


def move_items(doc, ids, dx, dy):
    """Move views, notes, balloons, flags and marks together by dx, dy (sheet mm). What is tied to a view that moves goes
    along with it, so it is not moved twice; dimensions always go with their view."""
    doc = copy.deepcopy(doc)
    dx, dy = float(dx), float(dy)
    found = _elements(doc, ids)
    views = [el['id'] for _s, el in found if el.get('type') == 'view']
    carried = set()
    for sheet, el in found:
        if el.get('type') == 'view':
            carried.update(_tree(sheet, el['id']))
    marks = []
    for sheet, el in found:
        if el.get('type') == 'rev_mark':
            marks.append((el['id'], float(el['x']) + dx, float(el['y']) + dy))
        elif el.get('type') == 'view':
            parent = links.link_of(el)
            above = parent['linked'] and any(el['id'] in _tree(sheet, v) for v in views if v != el['id'])
            if not above:
                _slide(sheet, el, dx, dy, views)
        elif el.get('type') in MOVES and not ((el.get('bind') or {}).get('view') in carried):
            el['x'], el['y'] = round(float(el['x']) + dx, 4), round(float(el['y']) + dy, 4)
    for i, x, y in marks:           # a marker pinned to a thing keeps its place beside it (revmarks)
        doc = execute(doc, 'move_rev_mark', {'id': i, 'x': x, 'y': y})['document']
    return doc, {'ids': [el['id'] for _s, el in found]}


def delete_items(doc, ids):
    """Delete several things in one step. A view goes with its own rules (links.delete_view)."""
    found = [(el['id'], el.get('type')) for _s, el in _elements(copy.deepcopy(doc), ids)]
    for i, kind in found:
        if kind == 'view':
            doc, _ = links.delete_view(doc, i)
        elif kind in DELETES:
            doc = execute(doc, DELETES[kind], {'id': i})['document']
        else:
            raise ValueError('%s cannot be deleted here' % i)
    return doc, {'removed': [i for i, _k in found]}


def _box(el):
    x, y = float(el['x']), float(el['y'])
    w, h = (float(el['w']), float(el['h'])) if el.get('type') == 'view' else (0.0, 0.0)
    return x, y, x + w, y + h


def line_up(doc, ids, how):
    """Line up views (or notes and balloons) with the first one, or spread three or more evenly between the outer two. A
    linked view keeps its line with its parent: it moves only along it."""
    if how not in LINE_UP:
        raise ValueError('how: one of %s' % ', '.join(LINE_UP))
    doc = copy.deepcopy(doc)
    found = [(s, el) for s, el in _elements(doc, ids) if el.get('type') == 'view' or el.get('type') in MOVES]
    across = how in ('left', 'center', 'right', 'spread_h')
    a, b = (0, 2) if across else (1, 3)

    def mid(el):
        return (_box(el)[a] + _box(el)[b]) / 2.0
    want = {}
    if how.startswith('spread'):
        if len(found) < 3:
            raise ValueError('select three or more to spread evenly')
        row = sorted((el for _s, el in found), key=mid)
        sizes = [_box(el)[b] - _box(el)[a] for el in row]
        gap = (_box(row[-1])[b] - _box(row[0])[a] - sum(sizes)) / (len(row) - 1)
        at = _box(row[0])[a]
        for el, size in zip(row, sizes):
            want[el['id']] = at - _box(el)[a]
            at += size + gap
    else:
        if len(found) < 2:
            raise ValueError('select two or more to line up')
        def spot(el):
            return {'left': _box(el)[a], 'right': _box(el)[b], 'bottom': _box(el)[a],
                    'top': _box(el)[b]}.get(how, mid(el))
        goal = spot(found[0][1])
        want = {el['id']: goal - spot(el) for _s, el in found[1:]}
    kept = []
    for sheet, el in found:
        d = want.get(el['id'], 0.0)
        if abs(d) < 1e-6:
            continue
        dx, dy = (d, 0.0) if across else (0.0, d)
        if el.get('type') == 'view':
            if _slide(sheet, el, dx, dy) == (0.0, 0.0):
                kept.append(el.get('label') or el['id'])
        else:
            el['x'], el['y'] = round(float(el['x']) + dx, 4), round(float(el['y']) + dy, 4)
    return doc, {'how': how, 'kept': kept}


def views_to_sheet(doc, ids, sheet_id, taken=None):
    """Move views to another sheet with everything tied to them and the views linked to them. A view keeps its own scale,
    else takes the new sheet's; one linked to a view that stays becomes free. Detail circles and cut lines stay on the
    parent view wherever it is. `taken(doc)`: (frame, boxes) of the new sheet, to land clear of what is there."""
    doc = copy.deepcopy(doc)
    target = next((s for s in doc.get('sheets') or [] if s.get('id') == sheet_id), None)
    if target is None:
        raise ValueError('no sheet %r' % (sheet_id,))
    moving = []
    for sheet, el in _elements(doc, ids):
        if el.get('type') != 'view':
            raise ValueError('views move to another sheet; notes and dimensions go with their view')
        if sheet is not target:
            moving.extend((sheet, i) for i in _tree(sheet, el['id']) if (sheet, i) not in moving)
    if not moving:
        return doc, {'ids': [], 'sheet': sheet_id}
    frame, boxes = taken(doc) if taken else (None, [])
    went = {i for _s, i in moving}
    centres = {}
    for sheet, i in moving:
        centres[i] = links.centre(links.find_view(doc, i)[1])
    for sheet in {id(s): s for s, _i in moving}.values():
        stay, go = [], []
        for el in sheet.get('elements') or []:
            mine = el.get('id') in went if el.get('type') == 'view' else _view_of(el) in went
            (go if mine else stay).append(el)
        sheet['elements'] = stay
        target.setdefault('elements', []).extend(go)
        for el in links.views(sheet):
            if links.link_of(el)['parent'] in went:
                el['link'] = dict(links.FREE)
    group = [links.find_view(doc, i)[1] for i in went]
    for el in group:
        if links.link_of(el)['parent'] not in went:
            el['link'] = dict(links.FREE)
        links._resize(doc, target, el)
        cx, cy = centres[el['id']]
        el['x'], el['y'] = round(cx - float(el['w']) / 2.0, 4), round(cy - float(el['h']) / 2.0, 4)
    if frame:
        dx, dy = _clear(group, frame, boxes)
        for el in group:
            el['x'], el['y'] = round(float(el['x']) + dx, 4), round(float(el['y']) + dy, 4)
    return doc, {'ids': sorted(went), 'sheet': sheet_id}


def _clear(group, frame, boxes, step=5.0):
    """The shortest move that puts `group` inside `frame` (x0, y0, x1, y1) clear of `boxes`; (0, 0) when nothing fits."""
    all_ = [_box(el) for el in group]
    x0, y0 = min(b[0] for b in all_), min(b[1] for b in all_)
    w, h = max(b[2] for b in all_) - x0, max(b[3] for b in all_) - y0
    best = None
    nx, ny = int((frame[2] - frame[0] - w) // step), int((frame[3] - frame[1] - h) // step)
    spots = [(x0, y0)] + [(frame[0] + i * step, frame[1] + j * step) for i in range(nx + 1) for j in range(ny + 1)]
    for x, y in spots:
        if x < frame[0] or y < frame[1] or x + w > frame[2] or y + h > frame[3]:
            continue
        d = (x - x0) ** 2 + (y - y0) ** 2
        if best is not None and d >= best[0]:
            continue
        if any(x - GAP < b[2] and x + w + GAP > b[0] and y - GAP < b[3] and y + h + GAP > b[1] for b in boxes):
            continue
        best = (d, x - x0, y - y0)
    return (best[1], best[2]) if best else (0.0, 0.0)
