"""The exploded views a new assembly drawing gets by itself (ADR-201, ADR-205, ADR-085): on sheets of their own, as large
as fits, with a balloon on every BOM item.

A new drawing carries the wish (generate_sheet). Once the page has planned the model (explode_panel), `add` puts the views
on their sheets as one undo step; their lines and the parts that show are read by the drawing process, and `landed` gives
each its scale, its place and its balloons when they come in. Drawings made before, or opened without the model, are left
alone.

Up to MOST items is one view of every part. A bigger machine is taken apart in steps, as few as keep the balloons readable:
the whole with its subassemblies in one piece, then each subassembly on its own (two small ones share a sheet), a crowded
one in neighbouring stretches. A sub-assembly that is one row of the parts list stays in one piece, with one balloon (ADR-317). Items none of them could show get another view of just those, a speck by itself.
"""
import math

from sheet2d.commands import execute
from sheet2d.exploded import _clean_label
from sheet2d.model import DrawingDocument
from sheet2d.partpick import bom_key_of, names_apart
from sheet2d.viewsheet import view_geometry
from vieweng.explode_copy import solid_boxes

from . import explode_panel, links

WANTED = 'first_explode'        # the drawing's property: its exploded view is still to come
MARK = 'first'                  # on such a view until it has its scale and balloons: {'items': its BOM rows, 'half', 'row': its
                                # part of the sheet (_halves), 'rest': the round}
LABEL = explode_panel.LABEL
EDGE = 12.0                     # sheet edge to the inside of the border
STRIP = 12.0                    # the title strip of a later sheet, with its gap
BALLOONS = 26.0                 # round the view, for its balloons
ASSEMBLED = 'v_trimetric'       # the first sheet's assembled 3D view (generate_sheet): no balloon an exploded view has
FLAT = ('v_front', 'v_top', 'v_right')  # its straight-on views, in the order a leftover balloon tries them (ADR-227)
FLAT_MOST = 8                   # balloons one of them takes (generate_sheet.HIDDEN_BALLOONS)
MOST = 40                       # balloons one sheet can hold and still be read
HALF = 20                       # and half a sheet
FEW = 3                         # and a quarter
SPECK = 0.03                    # a part this much smaller than the largest beside it cannot be read: a view of its own
ROUNDS = 2                      # tries for the items no other view shows


def waiting(ses):
    """What a PDF or a save still waits for: the view's plan, unless there will be none."""
    ready = ses.explode.state == explode_panel.READY and ses.explode.plan is None
    if ses.doc.get('properties', {}).get(WANTED) and (ready or ses.explode.state == explode_panel.BUILDING):
        return ['the exploded view']
    return []


def _views(ses):
    """[{'variant', 'items': BOM row keys to balloon, 'hide': solids left out, 'label', 'half'}]: the views that together
    show every BOM item; [] when there is nothing to take apart."""
    doc = DrawingDocument.from_dict(ses.doc)
    found = {v['id']: v for v in (ses.explode.plan or {}).get('variants') or []}
    count = sum(1 for row in doc.bom if row.get('shown', True))
    apart = count <= MOST and not any(row.get('sub') for row in doc.bom)
    whole = (found.get('parts') if apart else None) or found.get('all') or found.get('parts')
    if whole is None or len(whole.get('paths') or []) < 2:
        return []
    keys, names = {}, names_apart(ses.step, doc, ses.explode.copy['names'])
    for name in set(names):
        keys[name] = bom_key_of(doc, name)
    every = {row.get('key') for row in doc.bom if row.get('shown', True)}
    if apart:
        return [{'variant': whole['id'], 'items': sorted(every), 'hide': [], 'label': LABEL, 'half': None}]
    own = [v for v in found.values() if str(v['id']).startswith('g:')]
    inside = {i for v in own for i in _solids(v)}
    loose = {keys[names[i]] for i in range(len(names)) if i not in inside} & every
    groups, had = [(whole, loose)], set(loose)
    for v in own:
        items = {keys[names[i]] for i in _solids(v)} & every - had
        if len(items) > 1:
            groups.append((v, items))
        else:
            groups[0][1].update(items)
        had |= items
    boxes, out = solid_boxes(ses.explode.copy['glb']), []
    for v, items in groups:
        inner = _solids(v)
        stretches = _stretches(v, inner, items, [keys[n] for n in names], boxes)
        name = LABEL if v is whole else _clean_label(v.get('label'))
        for n, (mine, solid) in enumerate(stretches):
            out.append({'variant': v['id'], 'items': sorted(mine), 'hide': sorted(set(inner) - set(solid)), 'half': None,
                        'label': name + (', %d of %d' % (n + 1, len(stretches)) if len(stretches) > 1 else '')})
    return out[:1] + _halves(out[1:])


def _halves(views):
    """The views with the small ones sharing sheets: two next to each other, each on its half; two of FEW items or fewer
    share one half, one above the other. `half`, `row` say where; `joins` is on a view that goes on the sheet before it."""
    small = [v for v in views if len(v['items']) <= HALF and (v.get('rest') or not v['hide'])]
    few = [v for v in small if v.get('rest') and len(v['items']) <= FEW]
    slots = [[v] for v in small if v not in few] + [few[i:i + 2] for i in range(0, len(few), 2)]
    for slot in slots:
        if len(slot) == 2:
            slot[0]['row'], slot[1]['row'] = 1, 0
    for left, right in zip(slots[::2], slots[1::2] + [[]]):
        for v in left if right else []:         # without a neighbor: the whole width
            v['half'] = 0
        for v in right:
            v['half'] = 1
        for before, v in zip(left + right, (left + right)[1:]):
            v['joins'] = True
            views.remove(v)
            views.insert(views.index(before) + 1, v)
    return views


def _solids(variant):
    """The solids a view of the plan draws, in order."""
    from sheet2d.exploded import solid_index
    ids = variant.get('partIds')
    ids = [p for p, _steps in variant['paths']] if ids is None else ids
    return sorted({solid_index(p) for p in ids})


def _stretches(variant, solids, items, key_of, boxes):
    """[(items, solids)]: a view with more than MOST items cut into stretches along its longest side, each with about as
    many items; an item's balloon goes where its first part is."""
    if len(items) <= MOST:
        return [(items, solids)]
    from sheet2d.exploded import moves_of
    moves = moves_of(variant['paths'])
    at = {i: [(lo + hi) / 2.0 + m for lo, hi, m in zip(*boxes[i], moves.get(i, (0, 0, 0)))] for i in solids}
    side = max(range(3), key=lambda k: max(p[k] for p in at.values()) - min(p[k] for p in at.values()))
    each = math.ceil(len(items) / float(math.ceil(len(items) / float(MOST))))
    out, had = [(set(), [])], set()
    for i in sorted(solids, key=lambda i: -at[i][side]):
        key = key_of[i]
        if key in items and key not in had:
            if len(out[-1][0]) >= each:
                out.append((set(), []))
            out[-1][0].add(key)
            had.add(key)
        out[-1][1].append(i)
    return out


def _place(ses, doc, view, sheet):
    """`view` (_views) on sheet id `sheet`, waiting for its lines. Returns (drawing, view id)."""
    names = ses.explode.copy['names']
    doc, made = ses.explode.place(doc, {'variant': view['variant'], 'sheet': sheet, 'x': 0.0, 'y': 0.0,
                                        'hide': {str(i): names[i] for i in view['hide']}})
    _sheet, el = links.find_view(doc, made['id'])
    el.update({MARK: {'items': view['items'], 'half': view['half'], 'row': view.get('row'), 'rest': view.get('rest') or 0}, 'label': view['label']})
    el['explode']['label'] = view['label']
    return doc, el['id']


def add(ses):
    """Put the wished exploded views on new last sheets. Returns the first one's name, or None when none is wished."""
    if not ses.doc.get('properties', {}).get(WANTED) or ses.step is None:
        return None
    views = _views(ses)
    if not views:
        ses.doc['properties'].pop(WANTED)
        return None

    def change(doc):
        doc['properties'].pop(WANTED)
        return _put(ses, doc, views)
    return ses._edit(change)


def _put(ses, doc, views):
    """The views on new sheets at the end. Returns (drawing, name of the first new sheet)."""
    first, ids = None, []
    for view in views:
        if not view.get('joins'):
            doc = execute(doc, 'add_sheet', {})['document']
            first = first or doc['sheets'][-1]['name']
        doc, vid = _place(ses, doc, view, doc['sheets'][-1]['id'])
        ids.append(vid)
    for vid in ids:
        lines = view_geometry(links.find_view(doc, vid)[1].get('geom'))
        if lines is not None:           # drawn at once (no background, or drawn before)
            doc = landed(ses, doc, vid, parts_of(ses.step, doc, vid, lines))
    return doc, first


def landed(ses, doc, vid, parts):
    """View `vid`'s lines are in: finish it; after the last one, the items none could show get a view of their own.
    Returns the drawing."""
    last = links.find_view(doc, vid)[1][MARK].get('rest') or 0
    doc = finish(doc, vid, parts)
    if any(el.get(MARK) for s in doc['sheets'] for el in links.views(s)):
        return doc
    if last >= ROUNDS or ses.explode.plan is None:
        return off_the_assembled_view(doc, ses.step)
    drawing = DrawingDocument.from_dict(doc)
    has = {e.get('bom_key') for s in doc['sheets'] for e in s.get('elements') or [] if e.get('type') == 'balloon'}
    names = names_apart(ses.step, drawing, ses.explode.copy['names'])
    left = {}
    for i, name in enumerate(names):
        key = bom_key_of(drawing, name)
        if key and key not in has:
            left.setdefault(key, i)             # one piece of each, so the view stays close
    views = _rest(ses.explode.plan, left, solid_boxes(ses.explode.copy['glb']), last + 1)
    return _put(ses, doc, views)[0] if views else off_the_assembled_view(doc, ses.step)


def off_the_assembled_view(doc, step=None):
    """The drawing with one automatic balloon per item once the exploded views have theirs (Daniel 2026-12-22: "don't
    put item balloons on the initial 3d view unless there's no other place to show them"; handbuilt-cad DRAWING-RULES
    26, ADR-218, ADR-227). The first sheet's assembled 3D view and its front, top and right views lose every automatic
    balloon whose item has a balloon on another view. An item no other view shows moves from the assembled view to the
    front, top or right view, the first that shows it and has room, and stays on the assembled view only when none
    does (`step`: the model, to see what shows). A balloon the engineer placed stays where it is."""
    own = (ASSEMBLED,) + FLAT
    elsewhere = {e.get('bom_key') for s in doc['sheets'] for e in s.get('elements') or []
                 if e.get('type') == 'balloon' and e.get('view') not in own}
    for el in list(doc['sheets'][0].get('elements') or []):
        if el.get('type') == 'balloon' and el.get('view') in own and el.get('auto') and el.get('bom_key') in elsewhere:
            doc = execute(doc, 'delete_balloon', {'id': el['id']})['document']
    return _to_the_flat_views(doc, step) if step else doc


def _to_the_flat_views(doc, step):
    """The drawing with the assembled view's leftover automatic balloons on the front, top or right view where the part
    shows. A view that cannot be read (no lines yet, no part picture) is passed over."""
    from sheet2d.partpick import leader_tips, parts_shown
    sid = doc['sheets'][0]['id']

    def autos(view):
        return [e for e in doc['sheets'][0].get('elements') or []
                if e.get('type') == 'balloon' and e.get('view') == view and e.get('auto')]
    for vid in FLAT:
        left = {e['bom_key']: e['id'] for e in autos(ASSEMBLED)}
        has = {e['bom_key']: {'x': e['ax'], 'y': e['ay']} for e in autos(vid)}
        try:
            _sheet, el = links.find_view(doc, vid)
        except Exception:  # noqa: BLE001 - the engineer deleted this view
            continue
        geom = view_geometry(el.get('geom')) if left and len(has) < FLAT_MOST else None
        if geom is None:
            continue
        drawing = DrawingDocument.from_dict(doc)
        try:
            parts = parts_shown(step, drawing, el, geom)
        except Exception:  # noqa: BLE001 - no picture of the parts: the balloons stay where they are
            continue
        new = {}
        for name, tip in leader_tips(drawing, el, geom, parts).items():
            key = bom_key_of(drawing, name)
            if key in left and key not in has and key not in new and len(has) + len(new) < FLAT_MOST:
                new[key] = tip
        if not new:
            continue
        for key in new:
            doc = execute(doc, 'delete_balloon', {'id': left[key]})['document']
        tips = dict(has, **{key: {'x': tip['x'], 'y': tip['y']} for key, tip in new.items()})
        doc = execute(doc, 'auto_balloons', {'sheet': sid, 'view': vid, 'tips': tips, 'layout': 'square',
                                             'skip_untargeted': True})['document']
        tie(doc, vid, new)
    return doc


def _rest(plan, left, boxes, turn=1):
    """The views of the items `left` {BOM row: solid} that none of the others could show: each group's together, taken from
    its subassembly's own exploded view, a speck by itself. `rest` counts the rounds."""
    out = []
    own = [v for v in plan.get('variants') or [] if str(v['id']).startswith('g:')]
    ids = {v['id']: v for v in plan.get('variants') or []}
    size = {i: math.dist(*boxes[i]) for i in left.values()}
    for v in own + [ids.get('parts') or ids.get('all')]:
        inside = set(_solids(v)) if v else ()
        mine = {k: i for k, i in left.items() if i in inside}
        left = {k: i for k, i in left.items() if k not in mine}
        large = max([size[i] for i in mine.values()] or [0.0])
        specks = sorted(k for k, i in mine.items() if size[i] < SPECK * large)
        name = LABEL if v not in own else _clean_label(v.get('label'))
        for keys in [sorted(set(mine) - set(specks))[:MOST]] + [[k] for k in specks]:
            if keys:
                out.append({'variant': v['id'], 'items': keys, 'half': None, 'rest': turn, 'label': name + ', other parts',
                            'hide': sorted(set(range(len(boxes))) - {mine[k] for k in keys})})
    return _halves(out)


def parts_of(step, doc, vid, lines):
    """The parts that show in view `vid` when it waits for its balloons, else None."""
    from sheet2d.partpick import parts_shown
    _sheet, el = links.find_view(doc, vid)
    return parts_shown(step, DrawingDocument.from_dict(doc), el, lines) if el.get(MARK) else None


def _clear_caption(doc, vid, wish):
    """The drawing with view `vid`'s caption moved below its balloons when one of them, or its leader, is on the words."""
    from sheet2d.callouts import _cuts
    from sheet2d.canvas import balloon_radius
    from sheet2d.layoutcheck import caption_box
    from sheet2d.model import find_element, item_of

    def look(doc):
        drawing = DrawingDocument.from_dict(doc)
        sheet, el = find_element(drawing, vid)
        mine = [(b, balloon_radius(item_of(drawing, b.get('bom_key')))) for b in sheet['elements']
                if b.get('type') == 'balloon' and b.get('view') == vid]
        return caption_box(drawing, sheet, el), mine
    box, mine = look(doc)
    if box is None or not any(_cuts((b['x'], b['y']), (b['ax'], b['ay']), box)
                              or (box[0] - r < b['x'] < box[2] + r and box[1] - r < b['y'] < box[3] + r) for b, r in mine):
        return doc
    links.find_view(doc, vid)[1]['caption_drop'] = BALLOONS     # out of the way while they are placed
    doc = execute(doc, 'auto_balloons', wish)['document']
    el = links.find_view(doc, vid)[1]
    under = min([b['y'] - r for b, r in look(doc)[1]] + [float(el['y'])])
    el['caption_drop'] = round(float(el['y']) - under, 3)
    return doc


def _one_scale(doc, vid, value):
    """Exploded views on a sheet of their own share one standard scale, the largest they all fit at, and the SCALE box prints it
    (ADR-332). `value`: what view `vid` fits at. A view on a sheet with others keeps a scale of its own. Returns the drawing."""
    from sheet2d.viewsheet import scale_label
    sheet, el = links.find_view(doc, vid)
    mates = [v for v in links.views(sheet) if v['id'] != vid and v.get('kind') != 'detail']
    if sheet is doc['sheets'][0] or any(v.get('kind') != 'exploded' for v in mates):
        el['scale'] = scale_label(value)
        return doc
    ready = [(v['id'], links._shown_scale(doc, sheet, v)) for v in mates if not v.get(MARK)]
    value = min([value] + [s for _v, s in ready])
    for other, s in ready:
        if s > value * 1.000001:
            doc = links.set_view_scale(doc, other, scale_label(value))[0]
    sheet = links.find_view(doc, vid)[0]
    sheet['scale'] = scale_label(value)
    for v in links.views(sheet):
        if v.get('kind') == 'exploded':
            v['scale'] = None
    return doc


def finish(doc, vid, parts):
    """Its lines are in: the largest standard scale that leaves room for balloons, one for all views of the sheet, the middle of the
    sheet, and a balloon on each of its BOM items that shows, tied to its part. Returns the drawing."""
    from sheet2d.annotate import view_caption
    from sheet2d.canvas import VIEW_CAPTION_H
    from sheet2d.model import find_element, size_of
    from sheet2d.partpick import leader_tips
    from sheet2d.viewsheet import CAPTION_ROOM, STD_SCALES
    sheet, el = links.find_view(doc, vid)
    mark = el.pop(MARK)
    half = mark['half']
    geom = view_geometry(el['geom'])
    u0, u1, v0, v1 = geom['extent']
    spec = size_of(DrawingDocument.from_dict(doc), sheet.get('size') or 'B')
    wide, high = float(spec['width']), float(spec['height'])
    under = CAPTION_ROOM + 1.6 * VIEW_CAPTION_H * max(0, len(view_caption({'kind': 'exploded', 'label': el.get('label')}, None)) - 1)
    low = EDGE + STRIP + under
    x0, x1 = (EDGE, wide - EDGE) if half is None else ((EDGE, wide / 2.0), (wide / 2.0, wide - EDGE))[half]
    y0, y1 = low, high - EDGE
    if mark.get('row') is not None:             # half as high: the upper one's caption is above the middle
        middle = (y0 + y1) / 2.0
        y0, y1 = ((y0, middle), (middle + under, y1))[mark['row']]
    room = (x1 - x0 - 2 * BALLOONS) / max(u1 - u0, 1e-6), (y1 - y0 - 2 * BALLOONS) / max(v1 - v0, 1e-6)
    doc = _one_scale(doc, vid, next((value for value, _name in STD_SCALES if value <= min(room)), STD_SCALES[-1][0]))
    sheet, el = links.find_view(doc, vid)
    links._resize(doc, sheet, el)
    el['x'] = round((x0 + x1 - float(el['w'])) / 2.0, 4)
    el['y'] = round((y0 + y1 - float(el['h'])) / 2.0, 4)
    drawing = DrawingDocument.from_dict(doc)
    rows = {}
    for name, tip in leader_tips(drawing, find_element(drawing, vid)[1], geom, parts, outer=True).items():
        key = bom_key_of(drawing, name)
        if key in mark['items'] and key not in rows:
            rows[key] = tip
    if not rows:
        return doc
    wish = {'sheet': sheet['id'], 'view': vid, 'tips': rows, 'layout': 'square', 'skip_untargeted': True}
    doc = _clear_caption(execute(doc, 'auto_balloons', wish)['document'], vid, wish)
    tie(doc, vid, rows)
    return doc


def tie(doc, vid, rows):
    """The program's balloons of view `vid` on the BOM items of `rows` {BOM row: its leader tip}, each tied to its part."""
    from sheet2d.partpick import _frame, link_for
    drawing = DrawingDocument.from_dict(doc)
    sheet, el = links.find_view(doc, vid)
    geom = view_geometry(el['geom'])
    to_view, _to_sheet = _frame(drawing, el, geom)
    for item in sheet['elements']:
        if item.get('type') == 'balloon' and item.get('view') == vid and item.get('auto') and item['bom_key'] in rows:
            u, v = to_view(float(item['ax']), float(item['ay']))
            item['link'] = link_for(drawing, el, geom, rows[item['bom_key']]['solid'], u, v)
