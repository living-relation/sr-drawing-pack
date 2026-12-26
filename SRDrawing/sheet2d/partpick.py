"""Which part is where in a drawing view, and its BOM row (ADR-131; ADR-100: a balloon shows the BOM item number of
the part its leader tip is on).

Every view, exploded views included, is drawn from the engine's own solid list (vieweng.xq.load_shape), so solid i is
the same part in every view and in the exploded view's plan (planner part id p<i>, ADR-123). A part picture is a
flat-colour picture of the view with one colour per solid (vieweng.owners), from the view's own direction, with each
solid moved by its explode move in an exploded view. A sheet point on the view then reads one solid, and the solid's
name finds its BOM row.

A balloon placed on a part keeps a link {view, solid, u, v}: the point on the part in the view's model millimetres
without the part's explode move. A section's picture is cut where the section is, and a detail's is its source view's,
drawn only round the detail (ADR-188). The leader tip is worked out from the link each time the sheet is drawn
(tip_of), so it stays on its part when the view moves, its scale changes or the part's explode steps change.
"""
import math
import re


PICTURE_PX = 1400
_MESH = {}
_PICTURES = {}


def clean_name(text):
    """A part name as the BOM matches it: Fusion's instance number (':1') and outer spaces dropped."""
    return re.sub(r'\s*:\d+$', '', str(text or '')).strip()


APART = '\x1f'       # between a part's description and its BOM row, where several rows share the description
NEAR = 0.5            # mm: how far outside its placement's box a solid may read


def told_apart(name, key):
    return '%s%s%s' % (name, APART, key or '')


def _shared(doc):
    """{description: [(BOM row key, boxes)]} for each description that stands on more than one BOM row."""
    rows = {}
    for row in doc.bom:
        for name in {clean_name(n).lower() for n in list(row.get('names') or []) + [row.get('name')] if n}:
            rows.setdefault(name, []).append((row.get('key'), row.get('boxes') or []))
    return {name: found for name, found in rows.items() if len(found) > 1}


def _row_at(found, box):
    """The row whose part sits where the solid's box is: the smallest placement round it. None when two rows fit alike."""
    fits = []
    for key, boxes in found:
        for b in boxes:
            if all(b[k] - NEAR <= box[0][k] and box[1][k] <= b[k + 3] + NEAR for k in range(3)):
                fits.append((sum(b[k + 3] - b[k] for k in range(3)), key))
    fits.sort(key=lambda fit: fit[0])
    other = next((size for size, key in fits if key != fits[0][1]), None)
    return fits[0][1] if fits and (other is None or other - fits[0][0] > NEAR) else None


def names_apart(step, doc, names):
    """The solids' descriptions, each that several BOM rows share told apart by where the solid sits (ADR-292). One that
    cannot be told apart belongs to no row, so a balloon never points at the wrong part."""
    shared = _shared(doc)
    if not any(clean_name(n).lower() in shared for n in names):
        return list(names)
    boxes = _owned(step)[4]
    return [told_apart(clean_name(n), _row_at(shared[clean_name(n).lower()], boxes[i]))
            if clean_name(n).lower() in shared else n for i, n in enumerate(names)]


def tell_apart(step, doc, parts):
    """The parts of a view's picture with `names_apart`'s descriptions."""
    shared = _shared(doc)
    if not any(clean_name(p.get('name')).lower() in shared for p in parts or []):
        return parts
    names = names_apart(step, doc, _owned(step)[0])
    return [dict(p, name=names[p['index']]) for p in parts]


def _owned(step):
    """(names, triangle corners (n, 3, 3), solid index per triangle, largest box side per solid, box per solid) for a
    STEP, kept while the file is unchanged."""
    from .exploded import step_sha
    from vieweng.owners import _owned_mesh
    from vieweng.xq import _bbox, _mesh, _solid_list, _solids, load_shape
    sha = step_sha(step)
    if sha not in _MESH:
        shape, _s, _f, names = load_shape(step, sha)
        shape = _solids(shape)
        solids = _solid_list(shape) or [shape]
        verts, owner = _owned_mesh(shape, solids, _mesh)
        if verts is None:
            raise ValueError('the model\'s parts could not be told apart in its mesh')
        names = list(names or []) + [''] * max(0, len(solids) - len(names or []))
        _MESH.clear()
        boxes = [_bbox(solid) for solid in solids]
        _MESH[sha] = (names[:len(solids)], verts, owner, [float(max(b - a for a, b in zip(*box))) for box in boxes], boxes)
    return _MESH[sha]


def _source(doc, el, geom):
    """(view element, its lines) the parts are read from: the view itself, or what a detail view looks into."""
    if el.get('kind') != 'detail':
        return el, geom or {}
    from .detailview import source_of
    from .viewsheet import view_geometry
    src = source_of(doc, el)[1]
    return src or {}, view_geometry((src or {}).get('geom')) or {}


def view_basis(doc, el, geom):
    """(toward, right, up) the view's lines were drawn from. ValueError for a view with no model behind it."""
    from .exploded import view_name_of
    from .project import basis_of, is_view_name
    src, sgeom = _source(doc, el, geom)
    if src.get('kind') == 'exploded':
        return basis_of(view_name_of(src))
    if sgeom.get('basis'):
        return tuple(tuple(float(c) for c in v) for v in sgeom['basis'])
    if not is_view_name(sgeom.get('name')):
        raise ValueError('%s: this view has no direction to read its parts from' % el.get('id'))
    return basis_of(sgeom['name'])


def _moves(el):
    if el.get('kind') != 'exploded':
        return {}
    return {int(i): tuple(float(c) for c in d) for i, d in ((el.get('explode') or {}).get('moves') or {}).items()}


def _shown(el, count):
    """The solids an exploded view draws (hidden parts left out, ADR-131); None for every solid."""
    from .exploded import drawn_of
    if el.get('kind') != 'exploded':
        return None
    shown = drawn_of(el.get('explode') or {}, count)
    return None if shown is None else set(int(i) for i in shown)


def _cut(doc, src, sgeom):
    """How a section view cuts the model, for the part picture: {'planes': [(point on the plane, from, to)], 'along',
    'pct': the size under which a part is not cut}, or None for a view that cuts nothing. A stepped cut (ADR-140) has one
    plane per leg, each for its own stretch of the direction `along`."""
    from .engines import small_part_pct
    from .section import section_profile
    sec = sgeom.get('section')
    if src.get('kind') != 'section' or not sec:
        return None
    toward = tuple(float(c) for c in sec['toward'])
    planes, along = [(tuple(float(c) for c in sec['origin']), None, None)], None
    profile, _sweep = section_profile(doc, src)
    if profile:
        def dot(p, q):
            return sum(x * y for x, y in zip(p, q))
        legs = []
        for p, q in zip(profile, profile[1:]):
            d = tuple(y - x for x, y in zip(p, q))
            n = math.sqrt(dot(d, d))
            if n > 1e-9 and abs(dot(d, toward)) / n < 0.02:     # square to the line of sight: a cutting leg
                legs.append((p, q))
                along = along or tuple(c / n for c in d)
        if legs:
            planes = [(p, None if i == 0 else dot(p, along), None if i == len(legs) - 1 else dot(q, along))
                      for i, (p, q) in enumerate(legs)]
    pct = small_part_pct(doc.properties.get('small_part_pct'))
    return {'planes': planes, 'along': along, 'pct': pct}


def section_cut(doc, el, geom):
    """_cut of the view itself, or of the section a detail view looks into."""
    return _cut(doc, *_source(doc, el, geom))


def _inside_boundary(clip, u, v):
    """True when view point (u, v) is inside a detail's boundary; True for a view that has none."""
    if not clip:
        return True
    if clip.get('boundary') == 'profile':
        pts = clip['points']
        hit = False
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            if (y0 > v) != (y1 > v) and u < x0 + (v - y0) * (x1 - x0) / (y1 - y0):
                hit = not hit
        return hit
    (cx, cy), r = clip['center'], clip['r']
    return (u - cx) ** 2 + (v - cy) ** 2 <= r * r


def picture(step, doc, el, geom):
    """(solid index per pixel, top row first, -1 for none; extent (u0, u1, v0, v1) in the view's model mm; names)."""
    import json
    from vieweng.owners import part_picture
    from .exploded import step_sha
    toward, right, up = view_basis(doc, el, geom)
    src, sgeom = _source(doc, el, geom)
    names, verts, owner, sizes = _owned(step)[:4]
    moves, shown, cut = _moves(src), _shown(src, len(names)), _cut(doc, src, sgeom)
    window = tuple(float(c) for c in geom['extent']) if el.get('kind') == 'detail' else None
    key = json.dumps([step_sha(step), toward, right, up, {str(k): list(v) for k, v in sorted(moves.items())},
                      sorted(shown) if shown is not None else None, cut, window], sort_keys=True)
    if key in _PICTURES:
        return _PICTURES[key]
    if cut:
        cutoff = cut['pct'] / 100.0 * float((verts.reshape(-1, 3).max(0) - verts.reshape(-1, 3).min(0)).max())
        cut = dict(cut, whole=[i for i, size in enumerate(sizes) if size < cutoff])
    got = part_picture(verts, owner, len(names), moves, shown, toward, right, up, PICTURE_PX, cut=cut, window=window)
    if got is None:
        raise ValueError('%s: no part to read' % el.get('id'))
    ids, extent = got
    if len(_PICTURES) > 16:
        _PICTURES.clear()
    _PICTURES[key] = (ids, extent, names)
    return _PICTURES[key]


def parts_shown(step, doc, el, geom):
    """[{'index', 'name', 'px', 'u', 'v', 'edge', 'clear'}] for every part that shows in the view as it is drawn (an exploded view's
    parts where they were moved to), the one that shows most first: what leader_tips needs."""
    from vieweng.owners import MIN_PX, _tips
    ids, extent, names = picture(step, doc, el, geom)
    keys = [bom_key_of(doc, name) or i for i, name in enumerate(names_apart(step, doc, names))]
    rows = {key: i for i, key in enumerate(dict.fromkeys(keys))}
    return tell_apart(step, doc, _tips(ids, extent, names, MIN_PX, [rows[key] for key in keys]))


def leader_tips(doc, el, geom, parts, only=None, outer=False):
    """{part name: {'x', 'y', 'solid'}}: a leader tip on each part that shows in view `el`, in sheet millimetres (ADR-085,
    ADR-121). The tip sits on a drawn line of that part's own outline where it has one (handbuilt-cad DRAWING-RULES 24),
    spread at least 4 mm from the other tips where the part allows (`autodraft.choose_anchors`); a part with no such line
    keeps a point well inside its colour. A part placed more than once takes the copy that shows most. only: just these
    names. outer: the point of each part nearest the view's frame instead, so in an exploded view a leader comes in from
    outside and does not cross the part next to it (never from below, where the caption is); the parts and copies with an
    outline clear of every other part come first."""
    from .annotate import scale_value
    from .autodraft import BAL_MIN_PTS, PointGrid, choose_anchors, line_points, on_line_candidates, view_transform
    from .model import find_element, resolved_view, sheet_scale
    sheet, _el = find_element(doc, el['id'])
    shown = resolved_view(doc, sheet, el)
    s = float(scale_value(shown.get('scale') or sheet_scale(doc, sheet)) or 1.0)
    to_sheet = view_transform(shown, geom, s)
    grid = None
    if any(part.get('edge') for part in parts or []):
        pts = line_points(geom, s)
        grid = PointGrid([to_sheet(u, v) for u, v in pts], 1.0) if len(pts) else None
    tips, cands = {}, {}
    for part in sorted(parts or [], key=lambda p: outer and not p.get('clear')):
        name = (part.get('name') or '').strip()
        if not name or name in tips or (only is not None and name not in only):
            continue
        x, y = to_sheet(part['u'], part['v'])
        tips[name] = {'x': x, 'y': y, 'solid': part['index']}
        if grid is not None:
            on_line = on_line_candidates([to_sheet(u, v) for u, v in part.get('edge') or []], grid)
            if len(on_line) >= BAL_MIN_PTS:
                cands[name] = on_line
    if outer:
        x0, y0 = float(shown['x']), float(shown['y'])
        x1, y1 = x0 + float(shown['w']), y0 + float(shown['h'])
        cands = {name: [min(pts, key=lambda p: min(p[0] - x0, x1 - p[0], y1 - p[1]))]
                 for name, pts in cands.items()}
    for name, (x, y) in choose_anchors(cands).items():
        tips[name].update(x=x, y=y)
    return tips


def _frame(doc, el, geom):
    """(sheet mm -> view model (u, v), view model (u, v) -> sheet mm) for the view as it is drawn now."""
    from .annotate import scale_value
    from .model import find_element, resolved_view, sheet_scale
    sheet, _el = find_element(doc, el['id'])
    shown = resolved_view(doc, sheet, el)
    s = float(scale_value(shown.get('scale') or sheet_scale(doc, sheet)) or 1.0)   # as the view is drawn
    u0, u1, v0, v1 = geom['extent']
    uc, vc = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    fx = float(shown['x']) + float(shown['w']) / 2.0
    fy = float(shown['y']) + float(shown['h']) / 2.0
    return ((lambda x, y: (uc + (float(x) - fx) / s, vc + (float(y) - fy) / s)),
            (lambda u, v: (fx + (float(u) - uc) * s, fy + (float(v) - vc) * s)))


def _geom(el):
    from .viewsheet import view_geometry
    geom = view_geometry(el.get('geom'))
    if geom is None:
        raise ValueError('%s: draw the view first' % el.get('id'))
    return geom


def solid_at(step, doc, el, x, y, reach_px=6):
    """(solid index, view (u, v)) of the part under sheet point (x, y) on view `el`, or (None, (u, v)). A point a
    few pixels off a part (on its outline) takes the nearest part within reach_px."""
    geom = _geom(el)
    to_view, _to_sheet = _frame(doc, el, geom)
    u, v = to_view(x, y)
    if not _inside_boundary(geom.get('clip'), u, v):
        return None, (u, v)
    ids, (u0, u1, v0, v1), _names = picture(step, doc, el, geom)
    h, w = ids.shape
    c = int((u - u0) / (u1 - u0) * w)
    r = int((v1 - v) / (v1 - v0) * h)
    best, dist = None, None
    for dr in range(-reach_px, reach_px + 1):
        for dc in range(-reach_px, reach_px + 1):
            rr, cc = r + dr, c + dc
            if 0 <= rr < h and 0 <= cc < w and ids[rr, cc] >= 0:
                d = dr * dr + dc * dc
                if dist is None or d < dist:
                    best, dist = int(ids[rr, cc]), d
    return best, (u, v)


def on_detail_mark(details, bx, by, radius):
    """True when a bubble at (bx, by) lies on the circle that marks one of these detail views on its parent, or on its
    letter."""
    from .detail import boundary_center
    for e in details:
        cx, cy, r = boundary_center(e['detail'])
        if abs(math.hypot(bx - cx, by - cy) - r) < radius + 1.0:
            return True
        out = (r + 8.0) * math.cos(math.pi / 4)
        if math.hypot(bx - cx - out, by - cy - out) < radius + 3.0:
            return True
    return False


def bubble_spot(step, doc, el, x, y, radius=5.2, taken=(), blocked=(), bounds=None):
    """Where a balloon's bubble goes for a leader tip at sheet (x, y) on view `el`: straight out from the view's
    middle through the tip, the first spot at least 8 mm out whose bubble covers no part of the view, no other
    balloon (`taken`: their (x, y, radius)), nothing inside a detail's circle and no `blocked` rectangle (title block,
    BOM, rev table, captions), inside `bounds` (x0, y0, x1, y1); its leader crosses no blocked rectangle, balloon or
    leader. Straight out is turned, up to half a circle, when that gives a clearly shorter leader or the way is blocked;
    14 mm straight out when nothing is free within 60 mm."""
    from vieweng.owners import on_a_part
    from .callouts import _cuts, _through, crosses
    geom = _geom(el)
    to_view, _to_sheet = _frame(doc, el, geom)
    ids, (u0, u1, v0, v1), _n = picture(step, doc, el, geom)
    mx = float(el['x']) + float(el['w']) / 2.0
    my = float(el['y']) + float(el['h']) / 2.0
    dx, dy = x - mx, y - my
    n = (dx * dx + dy * dy) ** 0.5
    if n < 1e-6:
        dx, dy, n = 1.0, 1.0, 2 ** 0.5
    dx, dy = dx / n, dy / n
    clear = radius + 1.5
    reach = 60 if el.get('kind') != 'detail' else 60 + int(max(float(el['w']), float(el['h'])))
    ring = [(clear * math.cos(math.pi * k / 8), clear * math.sin(math.pi * k / 8)) for k in range(16)] + [(0, 0)]

    clip = geom.get('clip') if el.get('kind') == 'detail' else None

    def covers_part(bx, by):
        if clip:                                # a detail's bubbles stay outside its circle
            return any(_inside_boundary(clip, *to_view(bx + ox, by + oy)) for ox, oy in ring)
        (u, v), (edge, _v) = to_view(bx, by), to_view(bx + clear, by)
        return on_a_part(ids, (u0, u1, v0, v1), u, v, edge - u)

    from .model import find_element
    sheet, _el = find_element(doc, el['id'])
    leaders = [(float(e['x']), float(e['y'])) + tuple(balloon_tip(doc, e)) for e in sheet.get('elements') or []
               if e.get('type') == 'balloon']

    def tangled(bx, by):
        """True when the leader would cross another balloon or leader, or the bubble would sit on a leader."""
        mine = (bx, by, x, y)
        return any(_through(mine, o, radius + 1.0) or _through(o, mine, radius + 1.0)
                   or crosses(mine[:2], mine[2:], o[:2], o[2:]) for o in leaders)

    marks = [e for sh in doc.sheets for e in sh.get('elements') or []
             if e.get('kind') == 'detail' and e.get('detail') and e.get('parent') == el['id']]

    # The shortest leader wins, and each degree turned away from straight out counts as 0.2 mm more.
    best = None
    for turn in [0] + [sign * a for a in range(10, 180, 10) for sign in (1, -1)] + [180]:
        a = math.radians(turn)
        ex, ey = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
        for k in range(8, reach):
            if best and k + abs(turn) * 0.2 >= best[0]:
                break
            bx, by = x + ex * k, y + ey * k
            if covers_part(bx, by) or on_detail_mark(marks, bx, by, radius):
                continue
            if any((bx - tx) ** 2 + (by - ty) ** 2 < (radius + tr + 1.0) ** 2 for tx, ty, tr in taken):
                continue
            gap = radius + 1.5
            if any(x0 - gap < bx < x1 + gap and y0 - gap < by < y1 + gap for x0, y0, x1, y1 in blocked):
                continue
            if any(_cuts((bx, by), (x, y), box) for box in blocked):    # nor its leader over a caption or a table
                continue
            if bounds and not (bounds[0] + radius < bx < bounds[2] - radius
                               and bounds[1] + radius < by < bounds[3] - radius):
                continue
            if tangled(bx, by):
                continue
            best = (k + abs(turn) * 0.2, float(bx), float(by))
            break
    return best[1:] if best else (x + dx * 14.0, y + dy * 14.0)


def bom_key_of(doc, name):
    """The BOM row key of a part name: the row made from that component (its 'names'), else a row whose
    description or name key is the part name. None when the BOM has no row for it, or several and nothing tells which."""
    if APART in (name or ''):
        return name.split(APART, 1)[1] or None
    want = clean_name(name).lower()
    if not want:
        return None
    own = [row.get('key') for row in doc.bom if want in [clean_name(n).lower() for n in row.get('names') or []]]
    if own:
        return own[0] if len(own) == 1 else None
    for row in doc.bom:
        key = str(row.get('key') or '')
        if (key.lower() == 'name:' + want or clean_name(row.get('name')).lower() == want
                or clean_name(row.get('desc')).lower() == want):
            return row.get('key')
    return None


def part_at(step, doc, el, x, y):
    """{'solid', 'name', 'bom_key', 'u', 'v'} for the part under sheet point (x, y) on view `el`; solid None when
    the point is on no part, bom_key None when the part has no BOM row."""
    solid, (u, v) = solid_at(step, doc, el, x, y)
    if solid is None:
        return {'solid': None, 'name': '', 'bom_key': None, 'u': u, 'v': v}
    names = _owned(step)[0]
    name = names[solid] if solid < len(names) else ''
    return {'solid': solid, 'name': clean_name(name), 'bom_key': bom_key_of(doc, names_apart(step, doc, names)[solid] if name else ''),
            'u': u, 'v': v}


def _move_uv(doc, el, geom, solid):
    """The part's explode move as seen in the view (u, v): (0, 0) outside exploded views."""
    d = _moves(_source(doc, el, geom)[0]).get(int(solid))
    if d is None:
        return 0.0, 0.0
    _t, r, up = view_basis(doc, el, geom)
    return (float(sum(a * float(b) for a, b in zip(d, r))), float(sum(a * float(b) for a, b in zip(d, up))))


def link_for(doc, el, geom, solid, u, v):
    """The balloon link for a point (u, v) on solid `solid` of view `el`: the point without the part's move."""
    mu, mv = _move_uv(doc, el, geom, solid)
    return {'view': el['id'], 'solid': int(solid), 'u': round(u - mu, 4), 'v': round(v - mv, 4)}


def tip_of(doc, link):
    """Sheet (x, y) of a balloon link's leader tip on its view as drawn now, or None when the view or its lines
    are missing (the balloon then keeps its stored tip)."""
    from .model import find_element
    if not link or not link.get('view'):
        return None
    _sheet, el = find_element(doc, link['view'])
    if el is None or el.get('type') != 'view':
        return None
    from .viewsheet import view_geometry
    geom = view_geometry(el.get('geom'))
    if geom is None:
        return None
    try:
        _to_view, to_sheet = _frame(doc, el, geom)
        mu, mv = _move_uv(doc, el, geom, link.get('solid', -1))
    except ValueError:
        return None
    return to_sheet(float(link['u']) + mu, float(link['v']) + mv)


def balloon_tip(doc, el):
    """(ax, ay): a linked balloon's leader tip on its part as drawn now, else the balloon's own stored tip."""
    tip = tip_of(doc, el.get('link')) if el.get('link') else None
    return tip if tip is not None else (float(el['ax']), float(el['ay']))


def rejoin(step, doc, vid, reach_px=6):
    """Balloons on view `vid` whose leader does not end on their own part in the lines drawn now: the model changed, so the
    part moved, or its place in the file did. {balloon id: {'link': the new one}, or {'off': True} when the part does not
    show in this view}, and as '' those whose bubble needs another spot: one the program placed that a part covers or whose leader
    now goes to another place. One the engineer placed keeps its distance from its arrow ('by': how far both go), and needs another
    spot only when a part or the edge of the paper is there. In an exploded view a part goes elsewhere with the plan alone: every
    bubble keeps its distance there, the program's until another balloon is in the way too. One whose BOM row is no part of the model is left alone."""
    from vieweng.owners import on_a_part
    from .callouts import _through, crosses
    from .canvas import balloon_radius
    from .model import find_element, item_of, size_of
    sheet, el = find_element(doc, vid)
    mine = [b for b in sheet.get('elements') or [] if b.get('type') == 'balloon' and b.get('view') == vid]
    if not mine or el.get('type') != 'view':
        return {}
    try:
        geom = _geom(el)
        ids, (u0, u1, v0, v1), names = picture(step, doc, el, geom)
    except ValueError:                  # no lines, or a view with no model behind it
        return {}
    keys = [bom_key_of(doc, name) if name else None for name in names_apart(step, doc, names)]
    to_view, to_sheet = _frame(doc, el, geom)
    h, w = ids.shape

    paper = size_of(doc, sheet.get('size') or 'B')

    def covered(b, dx=0.0, dy=0.0):
        size = balloon_radius(item_of(doc, b['bom_key']) or '')
        if (dx or dy) and not (10 + size < b['x'] + dx < float(paper['width']) - 10 - size
                               and 10 + size < b['y'] + dy < float(paper['height']) - 10 - size):
            return True                     # off the paper
        (mu, mv), (edge, _v) = to_view(b['x'] + dx, b['y'] + dy), to_view(b['x'] + dx + size, b['y'])
        return on_a_part(ids, (u0, u1, v0, v1), mu, mv, edge - mu)

    def under(u, v, key=None, reach=reach_px):
        """The solid nearest (u, v), of BOM row `key` when given; None when there is none that close."""
        c, r = int((u - u0) / (u1 - u0) * w), int((v1 - v) / (v1 - v0) * h)
        near = [(i * i + j * j, int(ids[r + j, c + i])) for j in range(-reach, reach + 1) for i in range(-reach, reach + 1)
                if 0 <= r + j < h and 0 <= c + i < w and ids[r + j, c + i] >= 0]
        return min((n for n in near if key is None or keys[n[1]] == key), default=(0, None))[1]

    def went(b, u, v):
        """True when the arrow of `b` was drawn at another spot of the view than (u, v)."""
        at = b.get('bind')
        return not at or math.hypot(float(at['uc']) + (float(b['ax']) - float(at['cx'])) / float(at['s']) - u,
                                    float(at['vc']) + (float(b['ay']) - float(at['cy'])) / float(at['s']) - v) * float(at['s']) > 0.02
    apart, lines, moved = el.get('kind') == 'exploded', {}, []
    out, tips, bubbles = {}, None, []
    for b in mine:
        key, link = b.get('bom_key'), b.get('link') or None
        if key not in keys:
            continue
        ours = b.get('auto') and not b.get('by_hand')
        if ours and not apart and covered(b):
            bubbles.append(b['id'])
        by = None
        if link and link.get('view') == vid:
            mu, mv = _move_uv(doc, el, geom, link['solid'])
            u, v = float(link['u']) + mu, float(link['v']) + mv
        else:
            link, (u, v) = None, to_view(b['ax'], b['ay'])
        solid = under(u, v, key)
        if solid is None:
            if tips is None:
                found = leader_tips(doc, el, geom, parts_shown(step, doc, el, geom), outer=el.get('kind') == 'exploded')
                tips = {}
                for name, tip in found.items():
                    tips.setdefault(bom_key_of(doc, name), tip)
            tip = tips.get(key)
            if tip is None:
                out[b['id']] = {'off': True}
                continue
            solid, (u, v) = tip['solid'], to_view(tip['x'], tip['y'])
            by = [round(tip['x'] - float(b['ax']), 4), round(tip['y'] - float(b['ay']), 4)]
            if b['id'] not in bubbles and (ours or covered(b, *by)):
                bubbles.append(b['id'])
        elif apart and not b.get('off'):
            x, y = to_sheet(u, v)
            by = [round(float(x) - float(b['ax']), 4), round(float(y) - float(b['ay']), 4)]
            lines[b['id']] = (b['x'] + by[0], b['y'] + by[1], float(x), float(y)), balloon_radius(item_of(doc, key) or '')
            gone = went(b, u, v)
            if (ours or gone) and covered(b, *by):
                bubbles.append(b['id'])
            elif ours and gone:
                moved.append(b['id'])
            if link and link['solid'] == solid and not gone:
                continue
        elif not b.get('off') and (link is None or link['solid'] == solid) and not any(a.get('lost') for a in (b.get('anchors') or {}).values()):
            continue
        out[b['id']] = {'link': link_for(doc, el, geom, solid, u, v), 'by': by}
    for i in moved:
        p, size = lines[i]
        if any(math.hypot(p[0] - q[0], p[1] - q[1]) < size + r2 + 1.0 or _through(p, q, r2 + 1.0) or _through(q, p, size + 1.0)
               or crosses(p[:2], p[2:], q[:2], q[2:]) for j, (q, r2) in lines.items() if j != i and j not in bubbles):
            bubbles.append(i)
    if bubbles:
        out[''] = bubbles
    return out


def put_back(doc, vid, found):
    """What rejoin found, on the balloons of view `vid` of `doc`. Returns the ids whose part does not show."""
    from .anchors import _snapshot, view_place
    from .model import find_element
    off = []
    for b in find_element(doc, vid)[0].get('elements') or []:
        got = found.get(b.get('id')) if b.get('type') == 'balloon' else None
        if not got:
            continue
        b.pop('off', None)
        b.pop('anchors', None)                  # tied to the part from now on, no more to a line of the view
        if got.get('off'):
            b['off'] = True
            off.append(b['id'])
            continue
        b['link'] = got['link']
        tip = tip_of(doc, b['link'])
        if tip is not None:
            if got['by']:                       # from where its arrow is now: new lines may have moved both since rejoin looked
                b['x'], b['y'] = (round(float(b[k]) + t - float(b['a' + k]), 4) for k, t in zip('xy', tip))
            b['ax'], b['ay'] = (round(c, 4) for c in tip)
        b.pop('bind', None)
        place = view_place(doc, *find_element(doc, vid))
        if place is not None:
            b['bind'] = _snapshot(place)        # and its bubble goes along when the engineer moves the view
    return off
