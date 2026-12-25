"""Put an assembly's front, top, right and trimetric views on a size B sheet.

Default: one sheet scale for the standard views, the largest standard scale that
fits with room for dimensions (sr-drawing-pack ADR-035). Third-angle projection:
top above front, right to the right. The trimetric takes the largest standard
scale that fits the space left over and prints its scale when it differs.

Every view can take its own scale afterwards (set_view_scale): any standard
scale or a custom ratio. A view without its own scale follows the sheet scale
(set_sheet_scale), the scale in the title block. A view at another scale prints
a SCALE caption. After a change the views are laid out again.

View lines are kept here, outside the drawing JSON, under the view's `geom`
key. render.py draws them when the key is known, otherwise the empty frame.
Small things are thinned by size on paper, not by segment length: a joined line
smaller than MIN_LINE_MM across is left out, and a group of touching lines
smaller than SMALL_FEATURE_MM across keeps only its outline (the lines that reach
the group's edge). A screw head then prints as its outer ring, not as a dot made
of its socket, chamfer and cone edges. Both are drawing properties
(`min_line_mm`, `small_feature_mm`); 0 turns one off.
"""
import math
import os
import time

from .canvas import PH, PW, VIEW_CAPTION_H, VIEW_SUB_H, draw_center_mark, revlog_rect
from .model import DrawingDocument, find_element
from .project import is_view_name

# Largest first. handbuilt-cad dwg.STD_SCALES, plus 1:20 to 1:200 for machines and lines of them.
STD_SCALES = (
    (10.0, '10:1'), (8.0, '8:1'), (5.0, '5:1'), (4.0, '4:1'), (3.0, '3:1'), (2.0, '2:1'),
    (1.5, '1.5:1'), (1.0, '1:1'), (2.0 / 3.0, '1:1.5'), (0.5, '1:2'), (0.4, '1:2.5'),
    (1.0 / 3.0, '1:3'), (0.25, '1:4'), (0.2, '1:5'), (0.1, '1:10'), (0.05, '1:20'),
    (1.0 / 30.0, '1:30'), (0.02, '1:50'), (0.01, '1:100'), (0.005, '1:200'),
)
VIEW_NAMES = ('front', 'top', 'right', 'trimetric')
MIN_LINE_MM = 0.3       # a line smaller than this across on paper is not drawn
SMALL_FEATURE_MM = 3.0  # a feature smaller than this on paper keeps only its outline
# Space for the views on size B: inside the border, above the title and tolerance blocks and
# the DRAFT line on top of them (69 mm).
REGION = (16.0, 71.0, PW - 16.0, PH - 16.0)
GAP = 16.0           # between views, room for dimensions
CAPTION_ROOM = 9.0   # under a view that prints a caption
# 'thin' (and 'tand' in older drawing files) is a tangent edge: always dashed (ADR-164)
STYLE = {'vis': 'vis', 'thin': 'tan', 'ctr': 'ctr', 'hid': 'hid', 'tand': 'tan', 'thr': 'thr', 'expl': 'expl'}

_GEOM = {}
_STALE = {}


# Raise this by one when views come out with other sizes or lines that matter to a shop. A drawing whose views were made
# under a lower number asks for a Rebuild (ADR-264). 1: true overall sizes (ADR-256). A drawing from before has none.
# 2: countersink angles and the face of each hole step (ADR-280). 3: callouts of holes in angled faces (ADR-285).
# 4: blind holes that read as THRU (ADR-288). 5: auxiliary views for holes in angled faces (ADR-305).
# 6: equal counterbores on both faces, and sections along holes no view can show (ADR-309).
VIEW_RULES = 6


def outdated_views(doc):
    """Labels of the views of `doc` (a drawing dict) that an older version drew and that Rebuild draws again."""
    from .project import is_view_name
    out = []
    for sheet in doc.get('sheets') or []:
        for el in sheet.get('elements') or []:
            geom = _GEOM.get(el.get('geom')) if el.get('type') == 'view' else None
            if geom and el.get('kind') not in ('detail', 'section', 'exploded', 'auxiliary') and is_view_name(
                    geom.get('name') or str(el['geom']).rsplit(':', 1)[-1]) and geom['rules'] < VIEW_RULES:
                out.append(el.get('label') or el['id'])
    return out


def register_view_geometry(key, view):
    """Keep a view's lines (model units) for render.py. Returns key.

    Also kept: the display the lines were made with (style, quality; sheet2d.engines, ADR-074) and,
    for a shaded view, its shaded picture ('shade', sheet2d.picture).
    """
    buf = view.get('buf')
    px = view.get('px_per_model_mm')
    _GEOM[key] = {'lines': view['lines'], 'extent': tuple(view['extent']), 'name': view.get('name'),
                  'px_per_model_mm': buf[3] if buf else px,
                  'style': view.get('style') or 'visible',
                  'quality': view.get('quality') or 'high',
                  'shade': view.get('shade'),
                  'threads': list(view.get('threads') or []),
                  'marks': list(view.get('marks') or []),      # centre marks no circle or arc asks for: [(centre, radius)] (ADR-308)
                  'small_pct': view.get('small_pct'),
                  'rules': view.get('rules', VIEW_RULES),      # a file from an older version says 0
                  'hatch': list(view.get('hatch') or []),
                  'section': view.get('section'),
                  'cut_sig': view.get('cut_sig'),
                  'explode_lines': view.get('explode_lines'),  # exploded views (ADR-123)
                  'explode_sig': view.get('explode_sig'),
                  'clip': view.get('clip'),  # a detail view's boundary (ADR-165): its hatch is cut to it too
                  'detail_sig': view.get('detail_sig')}
    if view.get('basis'):
        _GEOM[key]['basis'] = tuple(tuple(v) for v in view['basis'])
    if view.get('section'):
        sec = view['section']
        from .section import section_basis_of
        _GEOM[key]['basis'] = section_basis_of(sec)
    _STALE.pop(key, None)
    return key


def mark_view_stale(key, reason='parent view changed'):
    """The view's lines no longer match its model or display and a redraw is pending or failed (ADR-114). Views
    linked to it (detail and section views) draw blank with "Out of date" until register_view_geometry clears it."""
    if key:
        _STALE[key] = reason


def view_is_right(key):
    """Take the out-of-date mark off: the lines are the right ones after all."""
    _STALE.pop(key, None)


def geometry_pct(geom):
    """The small-part cutoff a view's lines were made with (lines from before ADR-114 count as the default)."""
    from .engines import small_part_pct
    return small_part_pct((geom or {}).get('small_pct'))


def view_stale(key):
    """The reason the view's lines are out of date, or None."""
    return _STALE.get(key) if key else None


def project_display(step, name, el, small_pct=None):
    """One view of the STEP for view element `el`, drawn with exact lines (XQ) in the element's display: its
    mode and quality (ADR-074). The STEP read and its triangles and edges are cached by the
    file's fingerprint, so only the view itself is drawn again."""
    from .engines import display_of, get_engine
    style, quality = display_of(el)
    views, _timing = get_engine('xq').project_views((name,), step=step, styles={name: style},
                                                    qualities={name: quality}, small_pct=small_pct)
    view = dict(views[name])
    view['name'] = name
    return view


def view_geometry(key):
    return _GEOM.get(key) if key else None


def clear_view_geometry(prefix=''):
    for key in [k for k in _GEOM if k.startswith(prefix)]:
        del _GEOM[key]


def _setting(properties, key, default):
    try:
        v = float((properties or {}).get(key))
    except (TypeError, ValueError):
        return default
    return v if v >= 0 else default


def min_line_mm(properties):
    """Smallest printed line, mm across (MIN_LINE_MM unless the drawing sets min_line_mm)."""
    return _setting(properties, 'min_line_mm', MIN_LINE_MM)


def small_feature_mm(properties):
    """Features smaller than this on paper keep only their outline (small_feature_mm)."""
    return _setting(properties, 'small_feature_mm', SMALL_FEATURE_MM)


def _bbox(line):
    if line['kind'] == 'circle':
        (cx, cy), r = line['c'], line['r']
        return (cx - r, cy - r, cx + r, cy + r)
    if line['kind'] == 'ellipse':
        (cx, cy), r = line['c'], max(line['rx'], line['ry'])
        return (cx - r, cy - r, cx + r, cy + r)
    if line['kind'] == 'arc':
        from sheet2d.engines.curves import arc_box
        return arc_box(line)
    xs = [p[0] for p in line['pts']]
    ys = [p[1] for p in line['pts']]
    return (min(xs), min(ys), max(xs), max(ys))


def thin_small_features(lines, scale, min_mm=MIN_LINE_MM, small_mm=SMALL_FEATURE_MM):
    """(kept lines, dropped count). Sizes are on paper at `scale`; lines are in model mm."""
    s = float(scale or 1.0)
    cut = (min_mm or 0.0) / s
    small = (small_mm or 0.0) / s
    boxes = [_bbox(line) for line in lines]
    keep = [max(b[2] - b[0], b[3] - b[1]) >= cut for b in boxes]
    if small > 0:
        # Group lines whose boxes touch (grid buckets the size of a small feature).
        tol = 0.02 * small
        parent = list(range(len(lines)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        grid = {}
        for i, b in enumerate(boxes):
            if not keep[i] or max(b[2] - b[0], b[3] - b[1]) > small:
                continue  # big lines are never thinned and do not join groups
            for gx in range(int(math.floor(b[0] / small)), int(math.floor(b[2] / small)) + 1):
                for gy in range(int(math.floor(b[1] / small)), int(math.floor(b[3] / small)) + 1):
                    for j in grid.get((gx, gy), ()):
                        c = boxes[j]
                        if b[0] <= c[2] + tol and c[0] <= b[2] + tol and b[1] <= c[3] + tol and c[1] <= b[3] + tol:
                            ri, rj = find(i), find(j)
                            if ri != rj:
                                parent[ri] = rj
                    grid.setdefault((gx, gy), []).append(i)
        groups = {}
        for i in range(len(lines)):
            if keep[i] and max(boxes[i][2] - boxes[i][0], boxes[i][3] - boxes[i][1]) <= small:
                groups.setdefault(find(i), []).append(i)
        for members in groups.values():
            if len(members) < 2:
                continue
            g = (min(boxes[i][0] for i in members), min(boxes[i][1] for i in members),
                 max(boxes[i][2] for i in members), max(boxes[i][3] for i in members))
            size = max(g[2] - g[0], g[3] - g[1])
            if size > small:
                continue
            solid = [boxes[i] for i in members if lines[i].get('style') != 'thr']
            if solid:       # a tapped hole's thin arc lies outside its bore: the bore is the outline, not the arc
                g = (min(b[0] for b in solid), min(b[1] for b in solid),
                     max(b[2] for b in solid), max(b[3] for b in solid))
            edge = 0.03 * size
            for i in members:
                b = boxes[i]
                if not (b[0] <= g[0] + edge or b[1] <= g[1] + edge or b[2] >= g[2] - edge or b[3] >= g[3] - edge):
                    keep[i] = False  # inside the feature's outline
    kept = [line for line, k in zip(lines, keep) if k]
    return kept, len(lines) - len(kept)


def merge_tangent_lines(lines, scale):
    """Straight tangent edges that lie on each other on paper become one line. Two dashed lines out of step fill each
    other's gaps and read as solid (wireframe draws every edge, so a part's near and far edges often coincide)."""
    import math
    tol = 0.02 / max(float(scale or 1.0), 1e-9)     # paper mm
    groups, out = {}, []
    for line in lines:
        pts = line.get('pts') or []
        tangent = line.get('style') in ('thin', 'tand') or line.get('tangent')
        if not tangent or line.get('hatch') or line.get('kind') != 'poly' or len(pts) != 2:
            out.append(line)
            continue
        (x0, y0), (x1, y1) = sorted((float(p[0]), float(p[1])) for p in pts)
        length = math.hypot(x1 - x0, y1 - y0)
        if length <= tol:
            out.append(line)
            continue
        c, s = (x1 - x0) / length, (y1 - y0) / length
        if c < 1e-9:
            c, s = 0.0, 1.0
        key = (round(math.atan2(s, c), 4), round((y0 * c - x0 * s) / tol))
        groups.setdefault(key, []).append((x0 * c + y0 * s, x1 * c + y1 * s, (x0, y0), (x1, y1), line))
    for runs in groups.values():
        runs.sort(key=lambda r: r[0])
        cur = list(runs[0])
        for run in runs[1:]:
            if run[0] <= cur[1] + tol:
                if run[1] > cur[1]:
                    cur[1], cur[3] = run[1], run[3]
            else:
                out.append(dict(cur[4], pts=[cur[2], cur[3]]))
                cur = list(run)
        out.append(dict(cur[4], pts=[cur[2], cur[3]]))
    return out


def draw_view_lines(sh, el, geom, scale, caption=None, min_mm=MIN_LINE_MM, small_mm=SMALL_FEATURE_MM, extra=(),
                    trails=()):
    """The view's visible lines, centred in its frame at `scale`, then its caption. extra: lines added as they are
    (sheet2d.tapsymbol). trails: explode lines (sheet2d.exploded.view_trails).

    Small features are thinned first (thin_small_features). Returns the number
    of lines left out."""
    x, y, w, h = float(el['x']), float(el['y']), float(el['w']), float(el['h'])
    u0, u1, v0, v1 = geom['extent']
    s = float(scale or 1.0)
    cx, cy = x + w / 2.0, y + h / 2.0
    uc, vc = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    key = (round(s, 9), min_mm, small_mm)
    cache = geom.setdefault('_thinned', {})
    if key not in cache:
        cache.clear()
        kept, left_out = thin_small_features(geom['lines'], s, min_mm, small_mm)
        cache[key] = merge_tangent_lines(kept, s), left_out
    lines, dropped = cache[key]
    plain = el.get('style') == 'shaded_plain'      # Shaded: the picture and no lines at all (ADR-164)
    if plain:
        lines = []
    elif geom.get('hatch'):
        # Section views (ADR-117): hatch the cut faces at a paper spacing, so it reads the same at any scale.
        hkey = ('hatch', round(s, 9))
        if hkey not in cache:
            from .section import hatch_lines
            cache[hkey] = hatch_lines(geom['hatch'], s)
            if geom.get('clip'):
                from .detail import clip_lines
                cache[hkey] = [dict(line, hatch=True) for line in clip_lines(cache[hkey], geom['clip'])]
        lines = list(cache[hkey]) + list(lines)
    if extra and not plain:
        lines = list(lines) + list(extra)
    from sheet2d.engines.curves import arc_points, segments_for
    for line in lines:
        if line['style'] == 'bend':
            continue        # a flat pattern's bend line is drawn with its overrun and tag (sheet2d.flatsheet)
        sty = 'thin' if line.get('hatch') else 'tan' if line.get('tangent') else STYLE.get(line['style'], 'thin')
        if line['kind'] == 'circle':
            c = line['c']
            r = line['r'] * s
            sh.circle((cx + (c[0] - uc) * s, cy + (c[1] - vc) * s), r, sty, n=segments_for(r))
            continue
        if line['kind'] == 'ellipse':
            pts = _ellipse_pts(line, segments_for(max(line['rx'], line['ry']) * s))
        elif line['kind'] == 'arc':
            pts = arc_points(line, segments_for(line['r'] * s, line['a1'] - line['a0']))
        else:
            pts = line['pts']
        sh.pl([(cx + (p[0] - uc) * s, cy + (p[1] - vc) * s) for p in pts], sty)
    if el.get('center_marks', True) and geom.get('name') in ORTHO_VIEWS + ('flat',) and not geom.get('hatch'):
        for (mu, mv), r, _arc in center_marks(lines, s) + [(tuple(c), r, True) for c, r in geom.get('marks') or []]:
            draw_center_mark(sh, cx + (mu - uc) * s, cy + (mv - vc) * s, r * s)
    for pts in trails:      # explode lines (ADR-123): thin chain
        sh.pl([(cx + (p[0] - uc) * s, cy + (p[1] - vc) * s) for p in pts], 'expl')
    yy = y - 2.0 - float(el.get('caption_drop') or 0.0)      # below its balloons, on a first exploded view (ADR-205)
    for i, text in enumerate(caption or []):
        hh = VIEW_CAPTION_H if i == 0 and not text.startswith('SCALE ') else VIEW_SUB_H
        sh.txt(x + w / 2, yy, text, h=hh, bold=(hh == VIEW_CAPTION_H), va='top')
        yy -= hh * 1.6
    return dropped


ORTHO_VIEWS = ('front', 'top', 'right', 'left', 'back', 'bottom')
MARK_MIN_R_MM = 0.6        # a circle smaller than this on paper gets no centre mark
MARK_ARC_SWEEP = 150.0     # an arc of this many degrees or more gets one (handbuilt-cad DRAWING-RULES 15)


def center_marks(lines, scale):
    """[((u, v), r, is_arc)]: one centre mark per visible hole or round (full circle, or arc of 150 deg or more),
    seen end-on in an orthographic view (handbuilt-cad DRAWING-RULES 15, `dwg.circle_marks` / `centermark`; credit:
    handbuilt-cad, read-only, ADR-009). Circles sharing a centre (a counterbore) get one mark, sized to the smallest."""
    import math
    marks = []
    for line in lines:
        if line.get('style') not in ('vis', 'thin'):
            continue
        if line['kind'] == 'circle':
            arc = False
        elif line['kind'] == 'arc' and line.get('mark', True) and abs(line['a1'] - line['a0']) >= math.radians(MARK_ARC_SWEEP) - 1e-6:
            arc = True
        else:
            continue
        r = float(line['r'])
        if r * scale < MARK_MIN_R_MM:
            continue
        c = (float(line['c'][0]), float(line['c'][1]))
        tol = max(0.05 / max(scale, 1e-9), 1e-4)
        for i, (mc, mr, marc) in enumerate(marks):
            if abs(mc[0] - c[0]) <= tol and abs(mc[1] - c[1]) <= tol:
                marks[i] = (mc, min(r, mr), marc and arc)
                break
        else:
            marks.append((c, r, arc))
    return marks


def _ellipse_pts(line, n):
    import math
    cx, cy = line['c']
    rx, ry = line['rx'], line['ry']
    rot = line.get('rot') or 0.0
    c, s = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(n + 1):
        t = 2 * math.pi * i / n
        lx, ly = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + c * lx - s * ly, cy + s * lx + c * ly))
    return pts


def _size(ext):
    return ext[1] - ext[0], ext[3] - ext[2]


def scale_label(value):
    """'1:30' style text for a scale number: the standard label when there is one."""
    for v, label in STD_SCALES:
        if abs(v - value) < 1e-9 * max(1.0, v):
            return label
    if value >= 1:
        return ('%g:1' % round(value, 4))
    return ('1:%g' % round(1.0 / value, 4))


def _overlap(a, b):
    return a[0] < b[0] + b[2] - 1e-6 and b[0] < a[0] + a[2] - 1e-6 and \
        a[1] < b[1] + b[3] - 1e-6 and b[1] < a[1] + a[3] - 1e-6


PROJECTIONS = ('third', 'first')


def check_projection(projection):
    """'third' or 'first'; anything else is refused."""
    value = projection or 'third'
    if value not in PROJECTIONS:
        raise ValueError('projection must be one of %s' % ', '.join(PROJECTIONS))
    return value


def arrange(extents, scales, sheet_value, rev_rect, region=REGION, gap=GAP, projection='third', keep=None):
    """Frames for the views at the given scales (name -> number).

    Third angle (default): front sits low left, top above it, right beside it,
    centred on the front view; the trimetric goes right of the top view (under
    the rev table) or, when it fits better, right of the right view.
    First angle: the right view sits left of the front and the top view below
    it; the trimetric goes right of the front and top column, or under the
    right view. Views whose scale is not the sheet scale get room under them
    for the SCALE caption. keep: a rectangle the views stay out of, the parts list on top of the title block
    (ADR-221); the trimetric goes left of it or above it. Never refuses: what does not fit is listed in
    'problems'."""
    projection = check_projection(projection)
    L, B, R, T = region
    rx0, ry0 = rev_rect[0] - 3.0, rev_rect[1] - 3.0

    def size(n):
        w, h = _size(extents[n])
        return w * scales[n], h * scales[n]

    def room(n):
        return 0.0 if abs(scales[n] - sheet_value) < 1e-12 else CAPTION_ROOM

    wf, hf = size('front')
    wt, ht = size('top')
    wr, hr = size('right')
    cf, ct, cr = room('front'), room('top'), room('right')
    colw = max(wf, wt)
    cap = max(cf, cr)
    band = max(hf, hr)
    total_h = cap + band + gap + ht + ct
    if projection == 'first':
        col0 = L + wr + gap
        t_eff = ry0 if col0 + colw > rx0 else T
        y0 = B + max(0.0, (t_eff - B - total_h) / 2.0)
        xc = col0 + colw / 2.0
        cy = y0 + ct + ht + gap + cap + band / 2.0
        frames = {
            'front': (xc - wf / 2.0, cy - hf / 2.0, wf, hf),
            'top': (xc - wt / 2.0, y0 + ct, wt, ht),
        }
        xr = frames['front'][0] - gap - wr
        frames['right'] = (xr, cy - hr / 2.0, wr, hr)
    else:
        t_eff = ry0 if L + colw > rx0 else T
        y0 = B + max(0.0, (t_eff - B - total_h) / 2.0)
        cy = y0 + cap + band / 2.0
        xc = L + colw / 2.0
        frames = {
            'front': (xc - wf / 2.0, cy - hf / 2.0, wf, hf),
            'top': (xc - wt / 2.0, y0 + cap + band + gap + ct, wt, ht),
        }
        xr = frames['front'][0] + wf + gap
        frames['right'] = (xr, cy - hr / 2.0, wr, hr)
    problems = []
    if 'trimetric' in extents and 'trimetric' in scales:
        tw, th = size('trimetric')
        tc = room('trimetric')
        top = frames['top']
        areas = []
        if projection == 'first':
            ax0 = max(frames['front'][0] + wf, top[0] + top[2]) + gap
            areas.append((ax0, B, R - ax0, (ry0 if R > rx0 else T) - B))
            by1 = frames['right'][1] - cr - gap
            areas.append((L, B, top[0] - gap - L, by1 - B))
        else:
            ax0 = top[0] + top[2] + gap
            ay0 = max(frames['right'][1] + hr, frames['front'][1] + hf) + gap
            areas.append((ax0, ay0, R - ax0, (ry0 if R > rx0 else T) - ay0))
            bx0 = xr + wr + gap
            areas.append((bx0, B, R - bx0, (ry0 if R > rx0 else T) - B))
        if keep:        # the part of each area left of the parts list, then the part above it
            cut = []
            for ax, ay, aw, ah in areas:
                if ax + aw <= keep[0] or ax >= keep[2] or ay >= keep[3] or ay + ah <= keep[1]:
                    cut.append((ax, ay, aw, ah))
                    continue
                cut.append((ax, ay, keep[0] - gap / 2.0 - ax, ah))
                cut.append((ax, keep[3] + gap / 2.0, aw, ay + ah - keep[3] - gap / 2.0))
            areas = [a for a in cut if a[2] > 0 and a[3] > 0] or areas
        best = None
        for ax, ay, aw, ah in areas:
            if tw <= aw and th + tc <= ah:
                best = (ax + (aw - tw) / 2.0, ay + tc + (ah - tc - th) / 2.0, tw, th)
                break
        if best is None:
            ax, ay, aw, ah = areas[0]
            best = (ax + max(0.0, (aw - tw) / 2.0), ay + tc, tw, th)
        frames['trimetric'] = best
    rev = (rx0, ry0, R - rx0 + 16.0, T - ry0 + 16.0)

    def check(frames):
        problems, boxes = [], {}
        for n, (x, y, w, h) in frames.items():
            c = room(n)
            boxes[n] = (x, y - c, w, h + c)
            if x < L - 1e-6 or y - c < B - 1e-6 or x + w > R + 1e-6 or y + h > T + 1e-6:
                problems.append('%s view runs off the drawing area' % n)
            elif _overlap(boxes[n], rev):
                problems.append('%s view runs into the rev table' % n)
            elif keep and _overlap(boxes[n], (keep[0], keep[1], keep[2] - keep[0], keep[3] - keep[1])):
                problems.append('%s view runs into the parts list' % n)
        names = list(frames)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if _overlap(boxes[a], boxes[b]):
                    problems.append('%s and %s views overlap' % (a, b))
        return problems
    problems = check(frames)
    if not problems:
        regions = [region]
        if keep:        # then only the width left of the parts list
            regions.append((L, B, keep[0] - gap / 2.0, T))
        for reg, part in [(reg, part) for reg in regions for part in (1.0, 0.5)]:
            wide = _spread(frames, reg, part)
            if not check(wide):
                frames = wide
                break
    return {'frames': frames, 'problems': problems}


BESIDE = 12.0        # the least between the side view and the trimetric, room for a size's lines, mm (ADR-283)
WIDER = 24.0         # the most the front and right views move further apart when the sheet has room, mm


def _spread(frames, region, part):
    """The free width shared out over the sheet, so the views do not crowd the left border (ADR-182): first a little more
    room between the front and side views, then equal space left of the views, between them and the trimetric, and right
    of it. part: how much of the free width to use. Heights stay, so the views stay in line."""
    L, _B, R, _T = region
    out = dict(frames)
    col = [n for n in ('front', 'top') if n in frames]
    tri = frames.get('trimetric')
    ortho = [frames[n] for n in frames if n != 'trimetric']
    left, right = min(f[0] for f in ortho), max(f[0] + f[2] for f in ortho)
    beside = tri is not None and tri[0] >= right - 1e-6
    free = max(0.0, (R - L) - (right - left) - (tri[2] if beside else 0.0)) * part
    slots = 4 if beside else 3
    apart = min(WIDER, free / slots)
    each = (free - apart) / (slots - 1)
    if not beside and tri is not None:      # the trimetric stands over the side view: it keeps clear of the top view
        each = min(each, max(0.0, tri[0] - max(frames['top'][0] + frames['top'][2], 0.0)) / 3.0)
    between = each
    if beside and each < BESIDE:            # a tight sheet: the front and side views stay as they are, and the trimetric stays off
        if free < BESIDE:
            return frames
        apart, between, each = 0.0, BESIDE, (free - BESIDE) / 2.0
    apart, each = round(apart, 2), math.floor(each * 100.0) / 100.0     # whole steps, as a drag keeps them
    first = frames['right'][0] < frames['front'][0]
    for n, f in frames.items():
        if n == 'trimetric':
            continue
        far = (n in col) if first else (n not in col)
        out[n] = (L + (f[0] - left) + each + (apart if far else 0.0),) + tuple(f[1:])
    if beside:
        out['trimetric'] = (L + each + (right - left) + apart + max(between, each),) + tuple(tri[1:])
    return out


STAMP_MM = 60.0         # a 3D view smaller than this on paper shows nothing


def auto_scales(extents, rev_rect, region=REGION, gap=GAP, projection='third', keep=None):
    """(sheet scale, trimetric scale) as (value, label): the default before anyone picks. The largest the flat views fit
    at; one or two steps less when the 3D view is a stamp beside them and that at least doubles it (ADR-252)."""
    std = [n for n in ('front', 'top', 'right')]

    def pictorial(s):
        """The largest scale the 3D view has a place at, beside flat views at s."""
        for s2, label2 in STD_SCALES if 'trimetric' in extents else ():
            scales = dict({n: s for n in std}, trimetric=s2)
            if not arrange(extents, scales, s, rev_rect, region, gap, projection, keep)['problems']:
                return s2, label2
        return None
    fits = [(s, label) for s, label in STD_SCALES if not arrange(
        {n: extents[n] for n in std}, {n: s for n in std}, s, rev_rect, region, gap, projection, keep)['problems']]
    if not fits:
        raise ValueError('the views do not fit on one size B sheet at any standard scale')
    best, tri = fits[0], pictorial(fits[0][0])
    if 'trimetric' in extents and not tri:      # no place at all beside the flat views (a long parts list): they give way (ADR-292)
        best, tri = next(((f, p) for f, p in ((f, pictorial(f[0])) for f in fits[1:]) if p), (best, tri))
    if tri and max(_size(extents['trimetric'])) * tri[0] < STAMP_MM and tri[0] < best[0]:
        for less in [f for f in fits if f[0] < best[0]][:2]:
            bigger = pictorial(less[0])
            if bigger and bigger[0] >= 2 * tri[0]:
                best, tri = less, bigger
                break
    return best, tri


def layout(extents, rev_rect, region=REGION, gap=GAP, projection='third'):
    """Default frames and scales. extents: name -> (u0, u1, v0, v1)."""
    (s, label), tri = auto_scales(extents, rev_rect, region, gap, projection)
    scales = {n: s for n in ('front', 'top', 'right')}
    if tri:
        scales['trimetric'] = tri[0]
    plan = arrange({n: extents[n] for n in scales}, scales, s, rev_rect, region, gap, projection)
    out = {'scale': s, 'label': label, 'frames': {n: plan['frames'][n] for n in ('front', 'top', 'right')}}
    if tri:
        out['trimetric'] = {'scale': tri[0], 'label': tri[1], 'frame': plan['frames']['trimetric']}
    return out


def parts_list_rect(doc, sheet):
    """(x0, y0, x1, y1) of the parts list on top of this sheet's title block, or None (ADR-221)."""
    from .canvas import BOM_COLS
    from .model import layout_bom
    for seg in layout_bom(doc)['segments']:
        if seg.get('sheet') == sheet.get('id') and seg.get('up') and seg.get('rows'):
            return (seg['x1'] - sum(BOM_COLS), seg['bottom'], seg['x1'], seg['ytop'])
    return None


def _first_list(components, draft=1):
    """A size B first sheet that holds nothing but the parts list of these components."""
    from .commands import execute
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    if draft:
        doc = execute(doc, 'set_draft', {'n': draft})['document']
    doc = execute(doc, 'bom_from_components', {'sheet': 's1', 'components': components, 'anchor': 'above_title'})['document']
    return DrawingDocument.from_dict(doc)


def parts_list_room(components, draft=1):
    """The rectangle a parts list of these components will take on top of the title block of a size B first sheet,
    before the drawing exists, so the views can be laid out clear of it (ADR-221). None without components."""
    if not components:
        return None
    drawing = _first_list(components, draft)
    return parts_list_rect(drawing, drawing.sheets[0])


def list_goes_on(components, draft=1):
    """True when these components do not all fit on the first sheet, so the parts list goes on on BOM sheets."""
    from .model import layout_bom
    return bool(components) and bool(layout_bom(_first_list(components, draft))['overflow'])


LIST_LEAST = 50.0       # mm: a parts list on the first sheet is not cut shorter than this
LIST_STEP = 10.0
LIST_GAIN = 1.5         # a shorter list has to make the smallest view this much larger


def shorter_list(extents, rev_rect, keep, projection='third'):
    """keep, or a lower one when that makes the views much larger (ADR-292). For a parts list that goes on on BOM sheets
    anyway: the rows it gives up on the first sheet go there. The tallest list that gives the largest views wins."""
    def smallest(rect):
        try:
            (flat, _label), tri = auto_scales(extents, rev_rect, projection=projection, keep=rect)
        except ValueError:
            return 0.0
        return min(flat, tri[0]) if tri else 0.0
    steps = int(max(0.0, keep[3] - keep[1] - LIST_LEAST) / LIST_STEP)
    tries = [(keep[0], keep[1], keep[2], keep[3] - LIST_STEP * n) for n in range(steps + 1)]
    sizes = [smallest(rect) for rect in tries]
    best = max(sizes)
    return tries[sizes.index(best)] if best >= LIST_GAIN * sizes[0] and best > 0.0 else keep


def sheet_room(doc, sheet):
    """(region, rev table rectangle) of a sheet at its own size: the room for views inside the border and above the
    title and tolerance blocks, as REGION is for size B (ADR-221)."""
    from .model import _sheet_wh
    wide, high = _sheet_wh(doc, sheet)
    return (REGION[0], REGION[1], wide - 16.0, high - 16.0), revlog_rect(doc.revlog, wide - 10.0, high - 10.0)


def fit_sheet(doc, sheet_id=None):
    """Lay out a sheet's generated views again after its size changed. When they no longer fit at their scales, the
    sheet takes the largest standard scale at which they do, every view moving the same number of steps (ADR-209).
    Returns the problems left."""
    from . import family
    from .annotate import scale_value
    from .model import projection_of, sheet_scale
    problems = relayout(doc, sheet_id)
    sheet = next(sh for sh in doc.sheets if sheet_id in (None, sh.get('id')))
    if not problems:
        return problems
    views = {}
    for el in sheet.get('elements') or []:
        geom = view_geometry(el.get('geom')) if el.get('type') == 'view' else None
        if geom and geom.get('name') in VIEW_NAMES:
            views[geom['name']] = (el, geom['extent'])
    if not all(n in views for n in ('front', 'top', 'right')):
        return problems
    region, rev = sheet_room(doc, sheet)
    try:
        (value, label), tri = auto_scales({n: v[1] for n, v in views.items()}, rev, region,
                                          projection=projection_of(doc), keep=parts_list_rect(doc, sheet))
    except ValueError:
        return problems
    if value < (scale_value(sheet_scale(doc, sheet)) or 1.0) - 1e-12:
        family.set_sheet_scale(doc, sheet, label)
    if tri and 'trimetric' in views:            # the pictorial view takes the largest scale that still has a place
        views['trimetric'][0]['scale'] = None if abs(tri[0] - value) < 1e-12 else tri[1]
    return relayout(doc, sheet.get('id'))


def clear_parts_list(doc):
    """The parts list grew (a cut list's stock text takes more lines than the BOM it stands in for): lay a sheet's generated views out
    again where one of them now touches it, at a smaller scale only when they no longer fit. Other sheets keep their layout (ADR-283)."""
    for sheet in doc.sheets:
        r = parts_list_rect(doc, sheet)
        views = [el for el in sheet.get('elements') or [] if el.get('type') == 'view' and (view_geometry(el.get('geom')) or {}).get('name') in VIEW_NAMES]
        if r and any(el['x'] < r[2] and r[0] < el['x'] + el['w'] and el['y'] < r[3] and r[1] < el['y'] + el['h'] for el in views):
            fit_sheet(doc, sheet.get('id'))


CARRIED = ('text_note', 'notes', 'weld_table', 'weld_key', 'balloon', 'note_flag', 'rev_mark', 'weld')


def _free_box(doc, el):
    """(x0, y0, x1, y1) of an item carry_free moves, as near as this layer can tell."""
    from .layoutcheck import element_box
    kind = el.get('type')
    try:
        if kind == 'text_note':
            from .richtext import note_box
            return tuple(note_box(el))[:4]
        if kind == 'notes':
            x, y = float(el['x']), float(el['y'])
            return (x, y, x + float(el.get('width') or 136), y)
        if kind == 'bom':
            from .canvas import BOM_COLS
            x1, ytop = float(el['x1']), float(el['ytop'])
            return (x1 - sum(BOM_COLS), ytop, x1, ytop)
        return element_box(doc, el)
    except (KeyError, TypeError, ValueError):
        return None


def carry_free(doc, sheet, old_wh, before):
    """After a sheet changed size: what the layout does not place keeps its distance from the nearest corner of the
    sheet, and stays inside the border where it fits (ADR-228). That is views the engineer added, free tables, the
    notes list, notes and any symbol tied to no view. A view linked to a view that moved goes with it. `old_wh`: the
    sheet's size before; `before`: {view id: (x, y)} before the layout. Returns the ids moved."""
    from .model import FRAME_MARGIN, _sheet_wh, bom_anchor
    wide, high = _sheet_wh(doc, sheet)
    dw, dh = wide - float(old_wh[0]), high - float(old_wh[1])
    if abs(dw) < 1e-9 and abs(dh) < 1e-9:
        return []
    elements = sheet.get('elements') or []
    views = {el.get('id'): el for el in elements if el.get('type') == 'view'}
    delta = {vid: (float(el['x']) - before[vid][0], float(el['y']) - before[vid][1])
             for vid, el in views.items() if vid in before}
    laid = {}                                      # the views relayout places: the last of each standard name
    for vid, el in views.items():
        geom = view_geometry(el.get('geom'))
        if geom and geom.get('name') in VIEW_NAMES:
            laid[geom['name']] = vid
    placed = set(laid.values()) & set(delta) if all(n in laid for n in ('front', 'top', 'right')) else set()
    moved = []

    def corner(box):
        """The move that keeps a box as far from its nearest corner as it was, inside the border where it fits."""
        dx = dw if (box[0] + box[2]) / 2.0 > float(old_wh[0]) / 2.0 else 0.0
        dy = dh if (box[1] + box[3]) / 2.0 > float(old_wh[1]) / 2.0 else 0.0
        for lo, hi, room, axis in ((box[0], box[2], wide, 0), (box[1], box[3], high, 1)):
            d = dx if axis == 0 else dy
            if hi - lo <= room - 2 * FRAME_MARGIN:
                d += max(0.0, FRAME_MARGIN - (lo + d)) - max(0.0, (hi + d) - (room - FRAME_MARGIN))
            if axis == 0:
                dx = d
            else:
                dy = d
        return dx, dy

    def shift(el, dx, dy, keys):
        if abs(dx) < 1e-9 and abs(dy) < 1e-9:
            return
        for kx, ky in keys:
            if el.get(kx) is not None and el.get(ky) is not None:
                el[kx], el[ky] = round(float(el[kx]) + dx, 4), round(float(el[ky]) + dy, 4)
        moved.append(el.get('id'))

    def of_view(vid, seen=()):
        """The move of a view the layout did not place: its linked parent's, else its own corner's."""
        if vid in placed:
            return delta[vid]
        el = views[vid]
        link = el.get('link') or {}
        parent = link.get('parent') if link.get('linked') else None
        if parent in views and parent not in seen and parent != vid:
            return of_view(parent, seen + (vid,))
        x, y, w, h = (float(el[k]) for k in ('x', 'y', 'w', 'h'))
        return corner((x, y, x + w, y + h))

    moves = {vid: of_view(vid) for vid in views if vid not in placed and vid in before}
    for vid, (dx, dy) in moves.items():
        shift(views[vid], dx, dy, (('x', 'y'),))
    for el in elements:
        kind = el.get('type')
        if kind == 'bom' and bom_anchor(el) == 'free' and el.get('x1') is not None and el.get('ytop') is not None:
            box = _free_box(doc, el)
            if box:
                shift(el, *corner(box), keys=(('x1', 'ytop'),))
        elif kind in CARRIED and not el.get('bind'):
            box = _free_box(doc, el)
            if box:
                shift(el, *corner(box), keys=(('x', 'y'), ('ax', 'ay')))
    return moved


def relayout(doc, sheet_id=None):
    """Lay out the generated views of one sheet again at their current scales.

    Works on the drawing dict in place (commands pass doc.sheets). Views without
    registered lines are left where they are. Returns the problems list."""
    from .annotate import scale_value
    from .model import sheet_scale
    sheets = doc.sheets
    sheet = next((sh for sh in sheets if sheet_id in (None, sh.get('id'))), None)
    if sheet is None:
        raise ValueError('no sheet %r' % sheet_id)
    sheet_value = scale_value(sheet_scale(doc, sheet)) or 1.0
    els, extents, scales = {}, {}, {}
    for el in sheet.get('elements') or []:
        if el.get('type') != 'view':
            continue
        geom = view_geometry(el.get('geom'))
        name = geom and geom.get('name')
        if name not in VIEW_NAMES:
            continue
        els[name] = el
        extents[name] = geom['extent']
        scales[name] = scale_value(el.get('scale')) or sheet_value
    if not all(n in els for n in ('front', 'top', 'right')):
        return []
    from .model import projection_of
    region, rev = sheet_room(doc, sheet)
    plan = arrange(extents, scales, sheet_value, rev, region, projection=projection_of(doc),
                   keep=parts_list_rect(doc, sheet))
    for name, (x, y, w, h) in plan['frames'].items():
        el = els[name]
        el['x'], el['y'], el['w'], el['h'] = round(x, 4), round(y, 4), round(w, 4), round(h, 4)
    return plan['problems']


# A projected view's link to its parent (SPEC "Views"), on its view element as the editor keeps it
# (drawing_editor/links.py): {'parent': <view id or None>, 'side': <side of the parent or None>, 'linked': bool}.
LINK_SIDES = ('left', 'right', 'top', 'bottom')
FREE_LINK = {'parent': None, 'side': None, 'linked': False}
# The generated top and right views are projected from the front view; where they sit depends on the projection.
PROJECTED_SIDE = {'third': {'top': 'top', 'right': 'right', 'bottom': 'bottom', 'left': 'left'},
                  'first': {'top': 'bottom', 'right': 'left', 'bottom': 'top', 'left': 'right'}}


def projected_link(name, projection, parent_id):
    """The link of a generated view (projected from the front view), or None for any other view."""
    side = PROJECTED_SIDE[check_projection(projection)].get(name)
    return {'parent': parent_id, 'side': side, 'linked': True} if side else None


def _new_sheet(title, source, draft, preset, projection):
    """(state, run). A one-sheet drawing with the title fields set; state['doc'] is the drawing dict."""
    from .commands import execute
    state = {'doc': None}

    def run(command, **args):
        out = execute(state['doc'], command, args)
        state['doc'] = out['document']
        return out['result']

    run('add_sheet', id='s1', name='Sheet 1')
    if preset:
        run('set_view_preset', preset=preset)
    if check_projection(projection) != 'third':
        run('set_projection', projection=projection)
    for field, value in (('title', title), ('material', 'SEE BOM'),
                         ('source', source)):
        if value:
            run('set_title', field=field, value=value)
    if draft:
        run('set_draft', n=draft)
    return state, run


def _plan(extents, names, rev, sheet_scale, view_scales, projection, keep=None):
    """(sheet scale value, scales by view, arrange plan)."""
    from .annotate import scale_value
    try:
        (sv, _label), tri = auto_scales(extents, rev, projection=projection, keep=keep)
    except ValueError:
        if not sheet_scale:
            raise
        sv, tri = None, None
    if sheet_scale:
        sv = scale_value(sheet_scale)
        if sv is None:
            raise ValueError('sheet_scale must be a ratio like 1:30')
    scales = {n: sv for n in names}
    if tri and not sheet_scale:
        scales['trimetric'] = tri[0]
    for n, text in (view_scales or {}).items():
        if n not in scales:
            raise ValueError('no view %r' % n)
        scales[n] = sv if text in (None, '', 'sheet') else scale_value(text)
        if scales[n] is None:
            raise ValueError('scale for %s must be a ratio like 1:20' % n)
    return sv, scales, arrange(extents, scales, sv, rev, projection=projection, keep=keep)


def _view_args(n, frame, gkey, scales, sv, projection, display=None):
    """place_view arguments for a generated view. display: (style, quality); a default style is not
    written."""
    args = dict(id='v_' + n, sheet='s1', x=frame[0], y=frame[1], w=frame[2], h=frame[3],
                label=n.upper(), geom=gkey)
    if abs(scales[n] - sv) > 1e-12:
        args['scale'] = scale_label(scales[n])
    link = projected_link(n, projection, 'v_front')
    if link:
        args['link'] = link
    from .engines import DEFAULT_DISPLAY
    for field, value in zip(('style', 'quality'), display or ()):
        # The quality is always given: left out, the view would take the drawing's View quality (ADR-077),
        # not the quality its lines were made at.
        if value and (value != DEFAULT_DISPLAY[field] or field == 'quality'):
            args[field] = value
    return args


def build_step_sheet(step, title, key='step', source=None, draft=1, mode='exact',
                     sheet_scale=None, view_scales=None, projection='third', styles=None,
                     qualities=None, workers=None, small_pct=None, units=None, keep=None, keep_less=False):
    """(drawing dict, report). Front, top, right and trimetric views of a STEP file on one size B sheet.

    units: the model's length unit as Fusion names it (the add-in reads it); without it the STEP file's own unit
    sets the drawing's units (ADR-135).

    keep: a rectangle the views stay out of (`parts_list_room`, ADR-221). keep_less: it may be made lower for larger
    views (`shorter_list`); report['keep'] is the one used.

    Lines come from the XQ engine (exact edges, ADR-052): mode 'exact' (Exact
    Lines, high quality) or 'quick' (Quick Look, draft quality) for every view
    unless qualities says otherwise ({'top': 'draft'}). styles gives views a
    display mode ({'right': 'wireframe'}, ADR-074); every other view is
    'visible' (hidden lines removed). The STEP read is cached by its hash,
    so a second build of the same file skips it.
    """
    from .engines import get_engine
    t0 = time.perf_counter()
    names = VIEW_NAMES
    projection = check_projection(projection)
    views, timing = get_engine('xq').project_views(names, step=step, mode=mode,
                                                   styles=styles, qualities=qualities, workers=workers,
                                                   small_pct=small_pct)
    extents = {n: views[n]['extent'] for n in names}
    state, run = _new_sheet(title, source if source is not None else os.path.basename(step), draft,
                            'high' if mode == 'exact' else 'draft', projection)
    if small_pct not in (None, ''):
        run('set_view_options', small_part_pct=small_pct)
    from .units import step_length_unit
    if units:
        run('set_drawing_units', units=units, source='fusion')
    else:
        run('set_drawing_units', units=step_length_unit(step), source='step')
    rev = revlog_rect(DrawingDocument.from_dict(state['doc']).revlog)
    if keep and keep_less:
        keep = shorter_list(extents, rev, keep, projection)
    sv, scales, plan = _plan(extents, names, rev, sheet_scale, view_scales, projection, keep)
    label = scale_label(sv)
    run('set_title', field='scale', value=label)
    report = {'scale': label, 'views': [], 'problems': plan['problems'], 'engine': timing, 'keep': keep}
    for n in names:
        view = dict(views[n])
        view['name'] = n
        gkey = register_view_geometry('%s:%s' % (key, n), view)
        display = (view.get('style'), view.get('quality'))
        run('place_view', **_view_args(n, plan['frames'][n], gkey, scales, sv, projection, display))
        report['views'].append({'name': n, 'seconds': view.get('seconds'), 'thread_s': view.get('thread_s'),
                                'lines': len(view['lines']),
                                'scale': scale_label(scales[n]), 'style': view.get('style') or 'visible'})
    report['seconds'] = time.perf_counter() - t0
    return state['doc'], report


def refresh_views(doc, step, workers=None):
    """Project again, from the STEP, every view whose lines are missing or drawn with another display
    (mode or quality; ADR-074) or another small-part cutoff (ADR-114).
    While the engine runs, and if it fails, those views count as out of date (mark_view_stale), so detail views
    linked to them draw blank with "Out of date" instead of old lines.

    Changes the registered lines only (the drawing dict keeps its frames).
    Returns the ids of the views redone, in sheet order. Views with no geometry
    key and detail views (drawn from their parent) are left alone.
    """
    from .engines import display_of, get_engine, small_part_pct
    if isinstance(doc, dict):
        doc = DrawingDocument.from_dict(doc)
    pct = small_part_pct(doc.properties.get('small_part_pct'))
    todo = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') != 'view' or el.get('kind') in ('detail', 'exploded') or not el.get('geom'):
                continue
            want = display_of(el)
            geom = view_geometry(el['geom'])
            name = (geom or {}).get('name') or str(el['geom']).rsplit(':', 1)[-1]
            if not is_view_name(name):
                continue
            if geom is None or display_of(geom) != want or geometry_pct(geom) != pct:
                todo.append((el, name, want))
    if not todo:
        return refresh_linked(doc, step, workers)
    names = tuple(dict.fromkeys(name for _el, name, _w in todo))
    styles = {name: want[0] for _el, name, want in todo}
    qualities = {name: want[1] for _el, name, want in todo}
    for el, _name, _want in todo:
        mark_view_stale(el['geom'])
    views, _timing = get_engine('xq').project_views(names, step=step, styles=styles,
                                                    qualities=qualities, workers=workers, small_pct=pct)
    done = []
    for el, name, _want in todo:
        view = dict(views[name])
        view['name'] = name
        register_view_geometry(el['geom'], view)
        done.append(el['id'])
    return done + refresh_linked(doc, step, workers)


def linked_due(doc, step, made_from=None):
    """The section, exploded and detail views refresh_linked would draw now, in its order. A detail whose parent is in
    the list waits for it, so it is not in the list yet. made_from: the STEP fingerprint the drawing's views go by."""
    if isinstance(doc, dict):
        doc = DrawingDocument.from_dict(doc)
    views = [el for sheet in doc.sheets for el in sheet.get('elements') or [] if el.get('type') == 'view']
    sections = [el for el in views if el.get('kind') == 'section' and _section_due(doc, el)]
    exploded = [el for el in views if el.get('kind') == 'exploded' and _exploded_due(doc, el, step, made_from)]
    first = {el['id'] for el in sections + exploded}
    sections = [el for el in sections if el.get('parent') not in first]
    details = [el for el in views if el.get('kind') == 'detail' and el.get('parent') not in first
               and _detail_due(doc, el, step)]
    from . import auxview
    faces = [el for el in views if auxview.due(doc, el)]
    first = {el['id'] for el in details}
    return sections + exploded + faces + [el for el in details if el.get('parent') not in first]


def _section_due(doc, el):
    from .section import section_out_of_date, section_plane
    return section_plane(doc, el) is not None and \
        (view_geometry(el.get('geom')) is None or section_out_of_date(doc, el))


def _exploded_due(doc, el, step, made_from=None):
    from .exploded import exploded_out_of_date, planned_for, step_sha
    if not el.get('explode'):
        return False
    if not planned_for(el, step_sha(step)):
        if made_from and planned_for(el, made_from):
            return False        # every view shows that earlier model (Rebuild was undone): this one belongs with them (ADR-123)
        # Never old lines for a changed model (ADR-114): blank with the warning until it is planned again.
        mark_view_stale(el.get('geom'), 'model changed: plan the exploded view again')
        return False
    return view_geometry(el.get('geom')) is None or exploded_out_of_date(doc, el) or bool(view_stale(el.get('geom')))


def _detail_due(doc, el, step):
    from .detailview import detail_out_of_date, detail_window, source_of
    from .exploded import planned_for, step_sha
    _ps, parent = find_element(doc, el.get('parent'))
    if parent is None or view_stale(parent.get('geom')) or detail_window(doc, el) is None:
        return False
    source = source_of(doc, el)[1]
    if source is not None and source.get('kind') == 'exploded' and not planned_for(source, step_sha(step)):
        return False            # the plan moves the parts of another model
    return view_geometry(el.get('geom')) is None or detail_out_of_date(doc, el) or bool(view_stale(el.get('geom')))


def refresh_linked(doc, step, workers=None, made_from=None):
    """Section, exploded and then detail views made again where their lines are missing or out of date (a detail
    may look into a section or an exploded view, so it goes last). Returns the ids redone."""
    from . import auxview
    return refresh_sections(doc, step, workers) + refresh_exploded(doc, step, workers, made_from) + \
        auxview.refresh(doc, step, workers) + refresh_details(doc, step, workers)


def refresh_details(doc, step, workers=None):
    """Draw again, at its own scale (ADR-165), every detail view whose parent is drawn but whose lines are missing
    or were made for another window, parent, display or model. A detail of a detail waits for it (a few passes).
    Returns the ids redone."""
    from .detailview import project_detail
    if isinstance(doc, dict):
        doc = DrawingDocument.from_dict(doc)
    done = []
    for _pass in range(3):
        moved = False
        for sheet in doc.sheets:
            for el in sheet.get('elements') or []:
                if el.get('type') != 'view' or el.get('kind') != 'detail' or el['id'] in done:
                    continue
                if not _detail_due(doc, el, step):
                    continue
                project_detail(step, doc, el, workers)
                done.append(el['id'])
                moved = True
        if not moved:
            break
    return done


def refresh_exploded(doc, step, workers=None, made_from=None):
    """Draw again every exploded view (ADR-123) that has a plan for this STEP but no lines, or lines made for
    another plan, direction or display. A view planned for another version of the model is left out of date (blank
    with the warning) until the editor plans it again, unless every view goes by that version (made_from). Returns the ids redone."""
    from .exploded import project_exploded
    if isinstance(doc, dict):
        doc = DrawingDocument.from_dict(doc)
    done = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') != 'view' or el.get('kind') != 'exploded' or not _exploded_due(doc, el, step, made_from):
                continue
            project_exploded(step, doc, el, workers)
            done.append(el['id'])
    return done


def refresh_sections(doc, step, workers=None):
    """Make again every section view (ADR-117) that has a parent and a cut line but no lines, or lines made for
    another cut, parent or switch. A section whose parent is itself a section waits for it (a few passes).
    Returns the ids redone."""
    from .section import project_section
    if isinstance(doc, dict):
        doc = DrawingDocument.from_dict(doc)
    done = []
    for _pass in range(3):
        moved = False
        for sheet in doc.sheets:
            for el in sheet.get('elements') or []:
                if el.get('type') != 'view' or el.get('kind') != 'section' or el['id'] in done:
                    continue
                if not _section_due(doc, el):
                    continue
                project_section(step, doc, el, workers)
                done.append(el['id'])
                moved = True
        if not moved:
            break
    return done
