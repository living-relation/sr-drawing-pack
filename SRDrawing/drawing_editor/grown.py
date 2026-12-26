"""After a Rebuild of a model that grew (ADR-298): views that ran into each other are laid out again, and a new BOM item gets its
balloon. What the engineer moved stays: the flat views keep their layout when one of them was moved by hand, a 3D view its middle where it fits there,
a balloon its distance from its part."""
import copy

from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.viewsheet import VIEW_NAMES, view_geometry, view_stale

from . import explode_panel, first_explode, links

NEW = 'balloon_new'         # on a BOM row a refresh added to a drawing with balloons, until it has its own (bomlink)
BY_HAND = 'by_hand'         # on a view, or a balloon, the engineer moved
SCALED = 'own_scale'        # on a view the engineer gave a scale


def by_hand(doc, ids):
    """Mark the views the engineer just moved. Returns the drawing."""
    for sheet in doc['sheets']:
        for el in links.views(sheet):
            if el['id'] in ids:
                el[BY_HAND] = True
    return doc


def scaled_by_hand(doc, scale, sheet_id=None, vid=None):
    """Mark the view the engineer gave a scale, or every view of the sheet; one that follows the sheet again is the program's.
    Returns the drawing."""
    for sheet in doc['sheets']:
        for el in links.views(sheet):
            if el['id'] == vid or sheet['id'] == sheet_id:
                el[SCALED] = str(scale or 'sheet').strip().lower() != 'sheet'
    return doc


def _blocks(drawing, index, sheet):
    """The rectangles of the sheet's tables and title block."""
    from sheet2d.layoutcheck import bom_rect, keepouts
    from sheet2d.model import _sheet_wh, layout_bom
    return [rect for _name, rect in keepouts(drawing, sheet, index, *_sheet_wh(drawing, sheet))] + \
        [bom_rect(seg) for seg in layout_bom(drawing)['segments'] if seg.get('sheet') == sheet['id'] and seg.get('rows')]


def _on(a, b, slack=0.0):
    return min(a[2], b[2]) - max(a[0], b[0]) > slack and min(a[3], b[3]) - max(a[1], b[1]) > slack


def _clashes(doc, sheet_id, only=None):
    """How many times a view of the sheet lies on another view, on a table or over the border, as Checks says it."""
    from sheet2d.model import FRAME_MARGIN, _sheet_wh

    from .sheetchecks import SLACK
    drawing = DrawingDocument.from_dict(doc)
    index, sheet = next((i, s) for i, s in enumerate(drawing.sheets) if s.get('id') == sheet_id)
    wide, high = _sheet_wh(drawing, sheet)
    boxes = [(el['id'], (float(el['x']), float(el['y']), float(el['x']) + float(el['w']), float(el['y']) + float(el['h'])))
             for el in links.views(sheet) if view_geometry(el.get('geom')) is not None]
    blocks, count = _blocks(drawing, index, sheet), 0
    for n, (vid, box) in enumerate(boxes):
        if only in (None, vid):
            count += sum(_on(box, block) for block in blocks)
            count += min(box[0], box[1], wide - box[2], high - box[3]) < FRAME_MARGIN - 0.05
        count += sum(_on(box, other, SLACK) for vid2, other in boxes[n + 1:] if only in (None, vid, vid2))
    return count


def _near(doc, vid, at):
    """View `vid` with its middle at `at`, or on the free spot nearest to it when a view, a table or the border is in the way there: with
    room round it for its balloons where the sheet has that. Returns the drawing."""
    from sheet2d.layoutcheck import caption_box
    from sheet2d.model import FRAME_MARGIN, _sheet_wh
    sheet, el = links.find_view(doc, vid)
    el['x'], el['y'] = round(at[0] - float(el['w']) / 2.0, 4), round(at[1] - float(el['h']) / 2.0, 4)
    if not _clashes(doc, sheet['id'], vid):
        return doc
    drawing = DrawingDocument.from_dict(doc)
    index, mine = next((i, s) for i, s in enumerate(drawing.sheets) if s.get('id') == sheet['id'])
    wide, high = _sheet_wh(drawing, mine)

    def boxes(view):
        x, y = float(view['x']), float(view['y'])
        return [(x, y, x + float(view['w']), y + float(view['h']))] + [b for b in [caption_box(drawing, mine, view)] if b]
    own = boxes(el)
    x0, y0, x1, y1 = min(b[0] for b in own), min(b[1] for b in own), max(b[2] for b in own), max(b[3] for b in own)
    taken = _blocks(drawing, index, mine) + [b for view in links.views(sheet) if view['id'] != vid and view_geometry(view.get('geom')) is not None
                                             for b in boxes(view)]
    for gap in (first_explode.BALLOONS, first_explode.BALLOONS / 2.0, 1.0):
        lo, hi = FRAME_MARGIN + gap, (wide - FRAME_MARGIN - gap, high - FRAME_MARGIN - gap)
        shifts = [[0.0, lo - a, end - b] + [q[k] - gap - b for q in taken] + [q[k + 2] + gap - a for q in taken]
                  for k, a, b, end in ((0, x0, x1, hi[0]), (1, y0, y1, hi[1]))]         # the nearest free spot touches what is in the way
        free = [(dx, dy) for dx in shifts[0] for dy in shifts[1]
                if x0 + dx > lo - 1e-6 and y0 + dy > lo - 1e-6 and x1 + dx < hi[0] + 1e-6 and y1 + dy < hi[1] + 1e-6
                and not any(_on((x0 + dx, y0 + dy, x1 + dx, y1 + dy), q, 1e-6 - gap) for q in taken)]
        if free:
            dx, dy = min(free, key=lambda d: d[0] ** 2 + d[1] ** 2)
            el['x'], el['y'] = round(el['x'] + dx, 4), round(el['y'] + dy, 4)
            break
    return doc


def sizes_clear(ses, doc):
    """The overall sizes of the first sheet's views that a longer BOM or revision table now covers, or that run over the border now that
    their view moved, on a side that is clear (as on a new drawing), and the program's balloons clear of them. One whose text the engineer moved stays."""
    from generate_sheet import place_overall_dims
    from sheet2d.layoutcheck import element_box
    from sheet2d.model import FRAME_MARGIN, _sheet_wh
    drawing = DrawingDocument.from_dict(doc)
    blocks, (wide, high) = _blocks(drawing, 0, drawing.sheets[0]), _sheet_wh(drawing, drawing.sheets[0])

    def misplaced(box):
        return min(box[0], box[1], wide - box[2], high - box[3]) < FRAME_MARGIN or any(_on(box, block) for block in blocks)
    under = [el['id'] for el in drawing.sheets[0].get('elements') or [] if el.get('type') == 'dim' and str(el['id']).startswith('ad-')
             and el.get('tx') is None and misplaced(element_box(drawing, el))]
    if not under:
        return doc
    doc = place_overall_dims(doc, not doc.get('bom'), under)
    drawing = DrawingDocument.from_dict(doc)
    boxes = [element_box(drawing, el) for el in drawing.sheets[0]['elements'] if el['id'] in under]
    for b in [b for b in drawing.sheets[0]['elements'] if b.get('type') == 'balloon' and b.get('view') and not _own(b)]:
        if any(_on(element_box(drawing, b), box) for box in boxes):
            doc = ses._bubbles_clear(doc, b['view'], [b['id']])
    return doc


def _generated(sheet):
    """{standard name: view} of the views the program laid out on the sheet."""
    out = {}
    for el in links.views(sheet):
        name = (view_geometry(el.get('geom')) or {}).get('name')
        if name in VIEW_NAMES:
            out[name] = el
    return out


def lay_out(doc):
    """Sheets whose generated views now lie on each other, on a table or over the border: laid out again, at a smaller scale only
    when they no longer fit. A 3D view moved by hand keeps its middle, or goes to the nearest free spot. Returns (drawing, ids of the views laid out)."""
    from sheet2d.viewsheet import fit_sheet
    moved = []
    for sheet in list(doc['sheets']):
        mine = _generated(sheet)
        if any(n not in mine or mine[n].get(BY_HAND) for n in ('front', 'top', 'right')):
            continue
        before = _clashes(doc, sheet['id'])
        if not before:
            continue
        new = copy.deepcopy(doc)
        drawing = DrawingDocument.from_dict(new)
        fit_sheet(drawing, sheet['id'])
        new = drawing.to_dict()
        laid = {el['id'] for el in mine.values()}
        now = next(s for s in new['sheets'] if s['id'] == sheet['id'])
        for el in mine.values():
            if el.get(BY_HAND):
                new = _near(new, el['id'], links.centre(el))
        for el in mine.values():            # a view the engineer added goes along with the one it is lined up with
            was, at = links.centre(el), links.centre(links.find_view(new, el['id'])[1])
            for child in links.children(now, el['id']):
                if links.link_of(child)['linked'] and child['id'] not in laid:
                    links._shift(now, child, at[0] - was[0], at[1] - was[1])
        if _clashes(new, sheet['id']) < before:
            doc = new
            moved += sorted(laid)
    return doc, moved


def _keys(doc):
    return {row['key'] for row in doc['bom'] if row.get('shown', True)}


def _balloons(doc, vid=None):
    return [b for s in doc['sheets'] for b in s.get('elements') or [] if b.get('type') == 'balloon' and vid in (None, b.get('view'))]


def _tips(step, doc, vid):
    """{BOM row: a leader tip on it} for what shows in view `vid`; {} when it cannot be read."""
    from sheet2d.partpick import bom_key_of, leader_tips, parts_shown
    _sheet, el = links.find_view(doc, vid)
    geom = view_geometry(el.get('geom'))
    if geom is None:
        return {}
    drawing, out = DrawingDocument.from_dict(doc), {}
    try:
        parts = parts_shown(step, drawing, el, geom)
    except Exception:  # noqa: BLE001 - no picture of the parts: this view gets no balloon
        return {}
    for name, tip in leader_tips(drawing, el, geom, parts, outer=el.get('kind') == 'exploded').items():
        out.setdefault(bom_key_of(drawing, name), tip)
    return out


def _own(b):
    return not b.get('auto') or bool(b.get(BY_HAND))


def distances(doc):
    """{balloon the engineer placed or moved: how far it is from its arrow}, before the views change."""
    from sheet2d.partpick import balloon_tip
    drawing, out = DrawingDocument.from_dict(doc), {}
    for b in _balloons(doc):
        if _own(b):
            x, y = balloon_tip(drawing, b)
            out[b['id']] = (float(b['x']) - x, float(b['y']) - y)
    return out


def _put_by(ses, doc, vid, far):
    """The engineer's balloons of view `vid` as far from their arrows as they were (`far`: `distances`), or on a free spot near the
    part where the view, now smaller or elsewhere, is in the way."""
    from sheet2d.canvas import balloon_radius
    from sheet2d.model import item_of
    from sheet2d.partpick import balloon_tip, solid_at
    sheet, el = links.find_view(doc, vid)
    for b in _balloons(doc, vid):
        if b['id'] not in far or b.get('off'):
            continue
        drawing = DrawingDocument.from_dict(doc)
        size = balloon_radius(item_of(drawing, b['bom_key']) or '')
        x, y = balloon_tip(drawing, b)
        b['x'], b['y'] = round(x + far[b['id']][0], 4), round(y + far[b['id']][1], 4)
        around = [(b['x'] + dx * size, b['y'] + dy * size) for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))]
        if any(solid_at(ses.step, drawing, el, *p)[0] is not None for p in around):
            b['x'], b['y'] = ses._bubble_spot(doc, sheet['id'], el, x, y, size, b['id'])
    return doc


def _apart(doc, vid):
    """The program's balloons the engineer moved, set apart from its others while those are placed again."""
    kept = [b for b in _balloons(doc, vid) if b.get('auto') and b.get(BY_HAND)]
    for b in kept:
        b.pop('auto')
    return [b['id'] for b in kept]


def _give_back(doc, ids):
    for b in _balloons(doc):
        if b['id'] in ids:
            b['auto'] = True
    return doc


def balloons_round(ses, doc, vid, far):
    """The balloons of a view that was laid out again: the engineer's by their parts, then the program's round it as on a new drawing."""
    doc, own = _put_by(ses, doc, vid, far), _apart(doc, vid)
    keys = {b['bom_key'] for b in _balloons(doc, vid) if b.get('auto')}
    rows = {key: tip for key, tip in _tips(ses.step, doc, vid).items() if key in keys} if keys else {}
    if set(rows) == keys and keys:
        sheet, _el = links.find_view(doc, vid)
        doc = execute(doc, 'auto_balloons', {'sheet': sheet['id'], 'view': vid, 'tips': rows, 'layout': 'square',
                                             'skip_untargeted': True})['document']
        first_explode.tie(doc, vid, rows)
    return _give_back(doc, own)


def clear(doc, vids):
    """The exploded views of `vids` that lie on nothing now and whose scale the engineer did not give: `fit_again` may touch these."""
    out = set()
    for vid in vids:
        sheet, el = links.find_view(doc, vid)
        if el.get('kind') == 'exploded' and not el.get(SCALED) and all(v.get('kind') == 'exploded' for v in links.views(sheet)) \
                and sheet is not doc['sheets'][0] and not _clashes(doc, sheet['id'], vid):
            out.add(vid)
    return out


def fit_again(ses, doc, vid):
    """An exploded view on a sheet of its own that outgrew it takes the scale, the place and the balloons a new one gets. Where the
    engineer moved a view of the sheet, it goes only as far from its place as it has to."""
    from sheet2d.model import _sheet_wh
    sheet, el = links.find_view(doc, vid)
    if not _clashes(doc, sheet['id'], vid):
        return doc
    wide, high = _sheet_wh(DrawingDocument.from_dict(doc), sheet)
    middle, others = links.centre(el), [links.centre(v) for v in links.views(sheet) if v['id'] != vid]
    side = [c for c in others if (c[0] < wide / 2.0) == (middle[0] < wide / 2.0)]       # it shares its half with this one
    far, own = distances(doc), _apart(doc, vid)
    el[first_explode.MARK] = {'items': [b['bom_key'] for b in _balloons(doc, vid) if b.get('auto')], 'rest': 0,
                              'half': int(middle[0] > wide / 2.0) if others else None,
                              'row': int(middle[1] > side[0][1]) if side else None}
    near = middle if any(v.get(BY_HAND) for v in links.views(sheet)) else None
    geom = view_geometry(el['geom'])
    doc = first_explode.finish(doc, vid, first_explode.parts_of(ses.step, doc, vid, geom), near)
    return balloons_round(ses, _give_back(doc, own), vid, far) if far else doc


def _waits(step, drawing, el):
    """True while an exploded view still has to be drawn from this model."""
    from sheet2d.exploded import exploded_out_of_date, planned_for, step_sha
    return el.get('kind') == 'exploded' and bool(
        el.get(first_explode.MARK) or not planned_for(el, step_sha(step)) or view_geometry(el.get('geom')) is None
        or view_stale(el.get('geom')) or exploded_out_of_date(drawing, el))


def with_room(doc, vid, ids):
    """The drawing with the balloons `ids` of view `vid` off every other balloon and its line, where that takes a neighbor's place."""
    if not ids:
        return doc
    from sheet2d.commands import make_room
    drawing = DrawingDocument.from_dict(doc)
    make_room(drawing, vid, ids)
    return drawing.to_dict()


def new_balloons(ses, doc):
    """Every BOM item the Rebuild added gets one balloon: on an exploded view that shows it, else on the view with the most
    balloons, the assembled 3D view last when there is an exploded one (ADR-218). While the page still plans an exploded view, what
    no other exploded view shows waits for it."""
    from sheet2d.canvas import balloon_radius
    from sheet2d.model import item_of
    rows = [row for row in doc['bom'] if row.get(NEW)]
    planning = ses.explode.state in (explode_panel.BUILDING, explode_panel.READY)
    if not rows or ses.step is None or planning and doc['properties'].get(first_explode.WANTED):
        return doc
    has = {b.get('bom_key') for b in _balloons(doc)}
    left = [row['key'] for row in rows if row['key'] not in has and row.get('shown', True)]
    drawing = DrawingDocument.from_dict(doc)
    views = [el for sheet in doc['sheets'] for el in links.views(sheet) if view_geometry(el.get('geom')) is not None]
    exploded = [el for sheet in doc['sheets'] for el in links.views(sheet) if el.get('kind') == 'exploded']
    waits = {el['id'] for el in exploded if _waits(ses.step, drawing, el)}
    hold = planning and bool(waits)
    views = [el for el in views if el['id'] not in waits and (el.get('kind') == 'exploded' or not hold)]
    views.sort(key=lambda el: (el.get('kind') != 'exploded', bool(exploded) and el['id'] == first_explode.ASSEMBLED,
                               el.get('kind') == 'detail', -len(_balloons(doc, el['id']))))
    for vid in [el['id'] for el in views]:
        if not left:
            break
        tips, new = _tips(ses.step, doc, vid), []
        for key in [k for k in left if k in tips]:
            sheet, el = links.find_view(doc, vid)
            tip, drawing = tips[key], DrawingDocument.from_dict(doc)
            x, y = ses._bubble_spot(doc, sheet['id'], el, tip['x'], tip['y'], balloon_radius(item_of(drawing, key) or ''))
            doc = execute(doc, 'place_balloon', {
                'id': ('ab-%s-%s-0' % (vid, key)).replace(':', '-'), 'sheet': sheet['id'], 'bom_key': key, 'view': vid, 'auto': True,
                'x': x, 'y': y, 'ax': tip['x'], 'ay': tip['y']})['document']
            first_explode.tie(doc, vid, {key: tip})
            left.remove(key)
            new.append(('ab-%s-%s-0' % (vid, key)).replace(':', '-'))
        doc = with_room(doc, vid, new)
    for row in doc['bom']:
        if row['key'] not in left or not hold:     # what no view shows is a line in Checks
            row.pop(NEW, None)
    return doc
