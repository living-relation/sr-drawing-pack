"""The exploded view a new assembly drawing gets by itself (ADR-201, ADR-085): on a sheet of its own, as large as fits, a
balloon on every BOM item it shows.

A new drawing carries the wish (generate_sheet). Once the page has planned the model (explode_panel), `add` puts the view
on its sheet as one undo step; its lines and the parts that show are read by the drawing process, and `finish` gives it
its scale, its place and its balloons when they come in. Drawings made before, or opened without the model, are left alone.
"""
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument

from . import explode_panel, links

WANTED = 'first_explode'        # the drawing's property: its exploded view is still to come
MARK = 'first'                  # on that view until it has its scale and balloons
LABEL = 'Exploded view'
EDGE = 12.0                     # sheet edge to the inside of the border
STRIP = 12.0                    # the title strip of a later sheet, with its gap
BALLOONS = 26.0                 # round the view, for its balloons
MOST = 40                       # balloons one sheet can hold and still be read


def waiting(ses):
    """What a PDF or a save still waits for: the view's plan, unless there will be none."""
    ready = ses.explode.state == explode_panel.READY and ses.explode.plan is None
    if ses.doc.get('properties', {}).get(WANTED) and (ready or ses.explode.state == explode_panel.BUILDING):
        return ['the exploded view']
    return []


def _variant(ses):
    """The view that shows each part on its own, as the BOM lists them (a big machine: its subassemblies whole, so it can
    be read); None when there is nothing to take apart."""
    big = sum(1 for row in ses.doc.get('bom') or [] if row.get('shown', True)) > MOST
    plan = ses.explode.plan or {}
    found = {v['id']: v for v in plan.get('variants') or []}
    best = found.get('all' if big else 'parts') or found.get('all') or found.get('parts')
    return best['id'] if best and len(best.get('paths') or []) > 1 else None


def add(ses):
    """Put the wished exploded view on a new last sheet. Returns that sheet's name, or None when none is wished."""
    if not ses.doc.get('properties', {}).get(WANTED) or ses.step is None:
        return None
    variant = _variant(ses)
    if variant is None:
        ses.doc['properties'].pop(WANTED)
        return None

    def change(doc):
        doc['properties'].pop(WANTED)
        doc = execute(doc, 'add_sheet', {})['document']
        sheet = doc['sheets'][-1]
        doc, made = ses.explode.place(doc, {'variant': variant, 'sheet': sheet['id'], 'x': 0.0, 'y': 0.0})
        _sheet, el = links.find_view(doc, made['id'])
        el.update({MARK: True, 'label': LABEL})
        el['explode']['label'] = LABEL
        from sheet2d.viewsheet import view_geometry
        lines = view_geometry(el.get('geom'))
        if lines is not None:           # drawn at once (no background, or drawn before)
            doc = finish(doc, el['id'], parts_of(ses.step, doc, el['id'], lines))
        return doc, sheet['name']
    return ses._edit(change)


def parts_of(step, doc, vid, lines):
    """The parts that show in view `vid` when it waits for its balloons, else None."""
    from sheet2d.partpick import parts_shown
    _sheet, el = links.find_view(doc, vid)
    return parts_shown(step, DrawingDocument.from_dict(doc), el, lines) if el.get(MARK) else None


def finish(doc, vid, parts):
    """Its lines are in: the largest standard scale that leaves room for balloons, the middle of the sheet, and a balloon
    on every BOM item that shows, tied to its part; of more than MOST items, the ones with no balloon yet go first. Returns
    the drawing."""
    from sheet2d.model import find_element, size_of
    from sheet2d.partpick import _frame, bom_key_of, leader_tips, link_for
    from sheet2d.viewsheet import CAPTION_ROOM, STD_SCALES, view_geometry
    sheet, el = links.find_view(doc, vid)
    el.pop(MARK, None)
    geom = view_geometry(el['geom'])
    u0, u1, v0, v1 = geom['extent']
    spec = size_of(DrawingDocument.from_dict(doc), sheet.get('size') or 'B')
    wide, high = float(spec['width']), float(spec['height'])
    low = EDGE + STRIP + CAPTION_ROOM
    room = (wide - 2 * (EDGE + BALLOONS)) / max(u1 - u0, 1e-6), (high - EDGE - low - 2 * BALLOONS) / max(v1 - v0, 1e-6)
    el['scale'] = next((name for value, name in STD_SCALES if value <= min(room)), STD_SCALES[-1][1])
    links._resize(doc, sheet, el)
    el['x'] = round((wide - float(el['w'])) / 2.0, 4)
    el['y'] = round((low + high - EDGE - float(el['h'])) / 2.0, 4)
    drawing = DrawingDocument.from_dict(doc)
    rows = {}
    for name, tip in leader_tips(drawing, find_element(drawing, vid)[1], geom, parts, outer=True).items():
        key = bom_key_of(drawing, name)
        if key and key not in rows:
            rows[key] = tip
    if not rows:
        return doc
    if len(rows) > MOST:
        done = {e.get('bom_key') for s in doc['sheets'] for e in s.get('elements') or [] if e.get('type') == 'balloon'}
        rows = dict(sorted(rows.items(), key=lambda item: item[0] in done)[:MOST])
    out = execute(doc, 'auto_balloons', {'sheet': sheet['id'], 'view': vid, 'tips': rows, 'layout': 'square',
                                         'skip_untargeted': True})
    doc = out['document']
    drawing = DrawingDocument.from_dict(doc)
    _s, el = links.find_view(doc, vid)
    to_view, _to_sheet = _frame(drawing, el, geom)
    for sheet in doc['sheets']:
        for item in sheet.get('elements') or []:
            if item.get('type') == 'balloon' and item.get('view') == vid:
                u, v = to_view(float(item['ax']), float(item['ay']))
                item['link'] = link_for(drawing, el, geom, rows[item['bom_key']]['solid'], u, v)
    return doc
