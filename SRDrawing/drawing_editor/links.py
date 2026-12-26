"""View and sheet rules of the drawing editor (docs/SPEC.md "Views" and "Sheets", ADR-037).

Works on the engine's drawing dict (sheet2d). Every function takes a drawing dict and returns
(new drawing dict, result); the dict passed in is never changed, so the session can undo by keeping it.

A view's projection link lives on its view element:

    el['link'] = {'parent': <view id or None>, 'side': 'left' | 'right' | 'top' | 'bottom' | None,
                  'linked': True | False}

- Children follow their parent when it moves; grandchildren follow too.
- A linked left / right child dragged directly slides only left-right; a top / bottom child only up-down.
- A child shows its parent's scale, display mode and quality (sheet2d.family, ADR-209); so does a section.
- break_link frees a child: it moves anywhere, has its own scale and display and can make its own projected views.
- Deleting a parent leaves its children on the sheet as free views.
- A sheet or view scale change keeps every view centre where it was. Overlaps are for the user to fix.
- Sheet 1 carries the full title block and cannot be removed.
Projection is the drawing's (`properties.projection`, sheet2d.model.projection_of). Third angle: a view is drawn on
the side it is seen from (the top view above the front, the right view right of it). First angle: on the opposite
side (the top view below the front, the right view left of it).
"""
import copy

from sheet2d import family
from sheet2d.annotate import scale_value
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument, projection_of, resolved_view, sheet_scale
from sheet2d.viewsheet import GAP, PROJECTED_SIDE, scale_label, view_geometry

SIDES = ('left', 'right', 'top', 'bottom')
OPPOSITE = {'left': 'right', 'right': 'left', 'top': 'bottom', 'bottom': 'top'}
FREE = {'parent': None, 'side': None, 'linked': False}


def seen_from(side, angle='third'):
    """The side of the parent a view placed on `side` is seen from: the same side in third angle, the opposite
    side in first angle (the top view below the front)."""
    return side if angle == 'third' else OPPOSITE[side]


def placed_name(parent_name, side, angle='third'):
    """The view name drawn on `side` of a parent view (sheet2d.project.projected_name, ADR-120): any side of any
    view that looks along a direction, the standard views by name; None for a pictorial parent (isometric,
    trimetric) or a view with no lines."""
    if not parent_name:
        return None
    from sheet2d.project import projected_name
    return projected_name(parent_name, seen_from(side, angle))


def view_name(el):
    """The engine view name ('front', 'top', ...) of a view with lines, or None."""
    geom = view_geometry(el.get('geom'))
    return geom.get('name') if geom else None


def link_of(el):
    link = el.get('link') or {}
    return {'parent': link.get('parent'), 'side': link.get('side'), 'linked': bool(link.get('linked'))}


def views(sheet):
    return [el for el in sheet.get('elements') or [] if el.get('type') == 'view']


def find_view(doc, vid):
    for sheet in doc.get('sheets') or []:
        for el in views(sheet):
            if el.get('id') == vid:
                return sheet, el
    raise ValueError('no view %r' % (vid,))


def children(sheet, vid):
    return [el for el in views(sheet) if link_of(el)['parent'] == vid]


def centre(el):
    return float(el['x']) + float(el['w']) / 2.0, float(el['y']) + float(el['h']) / 2.0


def projection(doc):
    """'third' or 'first' for a drawing dict."""
    return projection_of(DrawingDocument.from_dict(doc))


def projectable_sides(el, angle='third'):
    """The sides a new projected view of el can go on, for the drawing's projection `angle`."""
    if el.get('kind') in ('detail', 'section', 'exploded', 'flat', 'auxiliary'):
        return []
    name = view_name(el)
    return [side for side in SIDES if placed_name(name, side, angle)]


def ensure_links(doc):
    """Give every view a link. A sheet whose views carry no link yet (a freshly generated drawing) gets
    the generator's links: top and right are children of front, on the sides the drawing's projection puts
    them (sheet2d.viewsheet.PROJECTED_SIDE). Returns a new dict."""
    sides = PROJECTED_SIDE[projection(doc)]
    doc = copy.deepcopy(doc)
    for sheet in doc.get('sheets') or []:
        placed = views(sheet)
        if any('link' in el for el in placed):
            for el in placed:
                el['link'] = link_of(el)
            continue
        by_name = {}
        for el in placed:
            by_name.setdefault(view_name(el), el)
        for el in placed:
            el['link'] = dict(FREE)
            side = sides.get(view_name(el))
            parent = by_name.get('front') if side else None
            if parent is not None and parent is not el and el.get('kind', 'standard') == 'standard':
                el['link'] = {'parent': parent['id'], 'side': side, 'linked': True}
    return doc


def _shift(sheet, el, dx, dy):
    el['x'] = round(float(el['x']) + dx, 4)
    el['y'] = round(float(el['y']) + dy, 4)
    for child in children(sheet, el['id']):
        if link_of(child)['linked']:
            _shift(sheet, child, dx, dy)


def drag_view(doc, vid, dx, dy):
    doc = copy.deepcopy(doc)
    sheet, el = find_view(doc, vid)
    dx, dy = float(dx), float(dy)
    link = link_of(el)
    if link['linked']:
        if link['side'] in ('left', 'right'):
            dy = 0.0
        else:
            dx = 0.0
    _shift(sheet, el, dx, dy)
    return doc, {'id': vid, 'dx': dx, 'dy': dy}


def break_link(doc, vid):
    doc = copy.deepcopy(doc)
    _sheet, el = find_view(doc, vid)
    family.orphan(el)
    return doc, {'id': vid}


def delete_view(doc, vid):
    doc = copy.deepcopy(doc)
    sheet, _el = find_view(doc, vid)
    freed = []
    for child in children(sheet, vid):
        child['link'] = dict(FREE)
        freed.append(child['id'])
    doc = execute(doc, 'delete_view', {'id': vid})['document']
    return doc, {'id': vid, 'freed': freed}


def _shown_scale(doc, sheet, el):
    model = DrawingDocument.from_dict(doc)
    msheet = next(s for s in model.sheets if s.get('id') == sheet.get('id'))
    mel = next(e for e in views(msheet) if e.get('id') == el.get('id'))
    shown = resolved_view(model, msheet, mel)
    return scale_value(shown.get('scale') or sheet_scale(model, msheet)) or 1.0


def shown_scales(doc):
    """{view id: the scale it is drawn at, as text} for a drawing dict."""
    model = DrawingDocument.from_dict(doc)
    return {el['id']: scale_label(scale_value(resolved_view(model, sheet, el).get('scale') or sheet_scale(model, sheet)) or 1.0)
            for sheet in model.sheets for el in views(sheet)}


def rescaled(old, new):
    """{view id: (its scale in `old`, in `new`)} of the views both drawings have at different scales."""
    was = shown_scales(old)
    return {vid: (was[vid], now) for vid, now in shown_scales(new).items() if was.get(vid, now) != now}


def _lines_for(doc, name):
    for sheet in doc.get('sheets') or []:
        for el in views(sheet):
            if view_name(el) == name:
                return el['geom']
    return None


def _free_key(doc, name):
    """A lines key for a new `name` view that no view on the drawing uses yet."""
    used = {el.get('geom') for sheet in doc.get('sheets') or [] for el in views(sheet)}
    n = 1
    key = 'editor:%s' % name
    while key in used:
        n += 1
        key = 'editor-%d:%s' % (n, name)
    return key


def project_view(doc, vid, side, make_geometry=None):
    """A projected child on `side` of view vid, at the parent's scale, clear of it by the view gap.
    Lines come from another view of the same name, else from make_geometry(name) (needs the model)."""
    if side not in SIDES:
        raise ValueError('side must be one of %s' % ', '.join(SIDES))
    sheet, parent = find_view(doc, vid)
    if parent.get('kind') in ('detail', 'section', 'exploded', 'flat', 'auxiliary'):
        raise ValueError('a projected view is made from a model view, not a detail, section or exploded view')
    name = placed_name(view_name(parent), side, projection(doc))
    if name is None:
        raise ValueError('a projected view is made from a view that looks along one direction; '
                         'isometric and trimetric views have none')
    from sheet2d.engines import display_of
    key = _lines_for(doc, name)
    if key is not None and make_geometry is not None and display_of(view_geometry(key)) != display_of(parent):
        # A child is shown as its parent is (ADR-209): with the model, lines for another display are made again;
        # without it the view reuses them and says what they show.
        key = make_geometry(name, _free_key(doc, name)) or key
    elif key is None and make_geometry is not None:
        key = make_geometry(name)
    if key is None or view_geometry(key) is None:
        raise ValueError('open the editor with the model (from Fusion, or --fusion / --step) to make a new %s view'
                         % name)
    u0, u1, v0, v1 = view_geometry(key)['extent']
    s = _shown_scale(doc, sheet, parent)
    w, h = (u1 - u0) * s, (v1 - v0) * s
    px, py = centre(parent)
    if side in ('left', 'right'):
        reach = float(parent['w']) / 2.0 + w / 2.0 + GAP
        cx, cy = px + (reach if side == 'right' else -reach), py
    else:
        reach = float(parent['h']) / 2.0 + h / 2.0 + GAP
        cx, cy = px, py + (reach if side == 'top' else -reach)
    from sheet2d.palette import label_for
    args = {'sheet': sheet['id'], 'x': round(cx - w / 2.0, 4), 'y': round(cy - h / 2.0, 4), 'w': round(w, 4),
            'h': round(h, 4), 'label': label_for(name, doc.get('properties')), 'geom': key}
    if parent.get('scale'):
        args['scale'] = parent['scale']
    out = execute(doc, 'place_view', args)
    doc = out['document']
    _sheet, child = find_view(doc, out['result']['id'])
    child['link'] = {'parent': vid, 'side': side, 'linked': True}
    # Lines reused from another view keep that view's display (ADR-074), so the new view says what it shows.
    from sheet2d.engines import DEFAULT_DISPLAY
    for field, value in zip(('style', 'quality'), display_of(view_geometry(key))):
        if value != DEFAULT_DISPLAY[field]:
            child[field] = value
        else:
            child.pop(field, None)
    return doc, child['id']


def _keep_centres(doc, change):
    """Run change(doc) -> (doc, result), then put every view centre back where it was (ADR-037)."""
    before = {}
    for sheet in doc.get('sheets') or []:
        for el in views(sheet):
            before[el['id']] = centre(el)
    doc, result = change(doc)
    for sheet in doc.get('sheets') or []:
        for el in views(sheet):
            if el['id'] in before:
                cx, cy = before[el['id']]
                _resize(doc, sheet, el)
                el['x'] = round(cx - float(el['w']) / 2.0, 4)
                el['y'] = round(cy - float(el['h']) / 2.0, 4)
    return doc, result


def _resize(doc, sheet, el):
    """A view with lines gets the frame of its lines at its shown scale. Empty frames keep their size."""
    geom = view_geometry(el.get('geom'))
    if not geom or el.get('kind') == 'detail':
        return
    u0, u1, v0, v1 = geom['extent']
    s = _shown_scale(doc, sheet, el)
    el['w'], el['h'] = round((u1 - u0) * s, 4), round((v1 - v0) * s, 4)


def set_sheet_scale(doc, sheet_id, scale):
    def change(d):
        out = execute(d, 'set_sheet_scale', {'sheet': sheet_id, 'scale': scale})
        return out['document'], out['result']
    return _keep_centres(doc, change)


def set_view_scale(doc, vid, scale):
    find_view(doc, vid)

    def change(d):
        out = execute(d, 'set_view_scale', {'id': vid, 'scale': scale})
        return out['document'], out['result']
    return _keep_centres(doc, change)


def add_sheet(doc):
    out = execute(doc, 'add_sheet', {})
    return out['document'], out['result']['id']


def remove_sheet(doc, sheet_id):
    ids = [s.get('id') for s in doc.get('sheets') or []]
    if sheet_id not in ids:
        raise ValueError('no sheet %r' % (sheet_id,))
    if ids.index(sheet_id) == 0:
        raise ValueError('sheet 1 carries the full title block and cannot be removed')
    out = execute(doc, 'remove_sheet', {'id': sheet_id})
    return out['document'], out['result']


CAPTION_ROOM = 8.0      # mm kept under a view for its scale line


def fit_lone_views(doc):
    """After a sheet size change: on a sheet without the laid-out front, top and right views (an exploded view's
    sheet), a view larger than the room above the title block steps down to the largest standard scale that fits, and
    a sheet's only view is centred in that room (ADR-231). Returns (drawing, ids changed)."""
    from sheet2d.model import _sheet_wh
    from sheet2d.viewsheet import STD_SCALES
    changed = []
    for index in range(len(doc.get('sheets') or [])):
        sheet = doc['sheets'][index]
        named = {view_name(el) for el in views(sheet)}
        if {'front', 'top', 'right'} <= named:
            continue
        model = DrawingDocument.from_dict(doc)
        wide, high = _sheet_wh(model, model.sheets[index])
        x0, y0, x1, y1 = 16.0, 67.0 + CAPTION_ROOM, wide - 16.0, high - 16.0
        free = [el for el in views(sheet) if el.get('kind') != 'detail' and not link_of(el)['linked']
                and view_geometry(el.get('geom'))]
        for el in free:
            vid = el['id']
            u0, u1, v0, v1 = view_geometry(el.get('geom'))['extent']
            now = _shown_scale(doc, sheet, el)
            if (u1 - u0) * now > x1 - x0 + 1e-6 or (v1 - v0) * now > y1 - y0 + 1e-6:
                fits = [label for s, label in STD_SCALES
                        if s < now - 1e-9 and (u1 - u0) * s <= x1 - x0 and (v1 - v0) * s <= y1 - y0]
                if fits:
                    doc, _out = set_view_scale(doc, vid, fits[0])
                    changed.append(vid)
            sheet = doc['sheets'][index]
            el = next(e for e in views(sheet) if e['id'] == vid)
            w, h = float(el['w']), float(el['h'])
            if len(views(sheet)) == 1:
                x, y = (x0 + x1 - w) / 2.0, (y0 + y1 - h) / 2.0
            else:
                x = min(max(float(el['x']), x0), max(x0, x1 - w))
                y = min(max(float(el['y']), y0), max(y0, y1 - h))
            if abs(x - float(el['x'])) > 1e-6 or abs(y - float(el['y'])) > 1e-6:
                doc = copy.deepcopy(doc)
                el = next(e for e in views(doc['sheets'][index]) if e['id'] == vid)
                _shift(doc['sheets'][index], el, x - float(el['x']), y - float(el['y']))
                if vid not in changed:
                    changed.append(vid)
    return doc, changed
