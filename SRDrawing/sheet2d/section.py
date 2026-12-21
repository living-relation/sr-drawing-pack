"""Section views (ADR-117): the cut on the parent view, the plane it makes in the model, the hatch, and the
section's own lines from the model cut by that plane (vieweng.xq.render_section).

A section view stores its parent view's id and its cut line (sheet mm on the parent), never a picture (ADR-114).
A cut line of 3 or more points is a stepped (offset) cut (ADR-140): legs square to the arrows cut, jogs join them.
Its look on the parent (arrow size, letter height, line style) is the view's own `mark` (ADR-140).
Its lines record the cut they were made for ('cut_sig'); when the cut, the flip, the real-threads switch or the
parent changes, the section draws blank with "Out of date" until it is made again from the model.
"""
import math

HATCH_MM = 2.5       # hatch line spacing on paper
HATCH_MIN_MM = 1.0   # a small region still gets a few lines
ARROW_OFF = 6.0      # arrow length past the cut line's ends, sheet mm
END_MM = 6.0         # the cut line's thick ends


def _norm(v):
    length = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / length for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def parent_basis(pgeom):
    """(toward, right, up) of the view the parent's lines were drawn from."""
    if pgeom.get('basis'):
        return tuple(tuple(v) for v in pgeom['basis'])
    from .project import _basis
    return _basis(pgeom.get('name') or 'front')


def _frame_map(doc, el, pgeom):
    """Sheet mm on the parent view -> the parent's model (u, v)."""
    from .annotate import scale_value
    from .model import find_element, resolved_view, sheet_scale
    psheet, parent = find_element(doc, el['parent'])
    shown = resolved_view(doc, psheet, parent)
    ps = scale_value(shown.get('scale') or sheet_scale(doc, psheet))
    if not ps:
        return None
    u0, u1, v0, v1 = pgeom['extent']
    uc, vc = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    fx = float(parent['x']) + float(parent['w']) / 2.0
    fy = float(parent['y']) + float(parent['h']) / 2.0
    return lambda p: (uc + (float(p[0]) - fx) / ps, vc + (float(p[1]) - fy) / ps)


def arrow_dir(el):
    """The sheet direction the arrows point (the way the section looks): square to the cut's first leg, to the
    right of its direction, or the other way when the view is flipped. A straight cut's first leg is the cut."""
    (x0, y0), (x1, y1) = el['cut'][0], el['cut'][1]
    dx, dy = _norm((x1 - x0, y1 - y0))
    nx, ny = dy, -dx
    return (-nx, -ny) if el.get('flip') else (nx, ny)


def section_plane(doc, el):
    """(origin, toward, up_hint) of the section in model space, or None while the parent has no lines.

    The plane holds the cut line and the parent's line of sight. The section looks the way the arrows point, so
    `toward` (to the viewer) is the other way. Its up is the model's +Z when it can be, else the parent's
    depth direction, so a cut across a plan view stands upright."""
    from .model import find_element
    from .viewsheet import view_geometry
    if el.get('kind') != 'section' or not el.get('parent') or len(el.get('cut') or []) < 2:
        return None
    _psheet, parent = find_element(doc, el['parent'])
    if parent is None:
        return None
    pgeom = view_geometry(parent.get('geom'))
    if pgeom is None:
        return None
    to_model = _frame_map(doc, el, pgeom)
    if to_model is None:
        return None
    t, r, u = parent_basis(pgeom)
    a0, b0 = to_model(el['cut'][0])
    origin = tuple(a0 * r[i] + b0 * u[i] for i in range(3))
    ax, ay = arrow_dir(el)
    look = _norm(tuple(ax * r[i] + ay * u[i] for i in range(3)))
    toward = tuple(-c for c in look)
    up_hint = (0.0, 0.0, 1.0) if abs(toward[2]) < 0.85 else tuple(-c for c in t)
    return origin, toward, up_hint


def section_profile(doc, el):
    """A stepped cut's corners in model space and the parent's line of sight (the way the cut is swept), or
    (None, None) for a straight cut (ADR-140)."""
    from .model import find_element
    from .viewsheet import view_geometry
    if len(el.get('cut') or []) < 3 or section_plane(doc, el) is None:
        return None, None
    _psheet, parent = find_element(doc, el['parent'])
    pgeom = view_geometry(parent.get('geom'))
    to_model = _frame_map(doc, el, pgeom)
    t, r, u = parent_basis(pgeom)
    pts = []
    for p in el['cut']:
        a, b = to_model(p)
        pts.append(tuple(a * r[i] + b * u[i] for i in range(3)))
    return pts, tuple(t)


def cut_signature(doc, el):
    """What the section's lines depend on, as text: the plane, the real-threads switch and the cutoff."""
    from .engines import small_part_pct
    plane = section_plane(doc, el)
    if plane is None:
        return None
    nums = [v for part in plane for v in part]
    profile, _sweep = section_profile(doc, el)
    if profile:
        nums += [v for p in profile for v in p]
    return '%s|%s|%s' % (','.join('%.4f' % v for v in nums), bool(el.get('real_threads')),
                         small_part_pct(doc.properties.get('small_part_pct')))


def section_out_of_date(doc, el):
    """True when the section has lines but they were made for another cut (or parent, or switch)."""
    from .viewsheet import view_geometry
    geom = view_geometry(el.get('geom'))
    if geom is None or el.get('kind') != 'section':
        return False
    want = cut_signature(doc, el)
    return want is None or geom.get('cut_sig') != want


def section_view(step, doc, el, workers=None, window=None):
    """The section's view drawn from the model (vieweng.xq.render_section), not kept anywhere. `window` draws only a
    detail view's window of it at the detail's scale (ADR-165)."""
    from .engines import display_of, small_part_pct
    from vieweng.xq import render_section
    plane = section_plane(doc, el)
    if plane is None:
        raise ValueError('%s: the section needs its parent view drawn and a cut line' % (el.get('id') or 'section'))
    style, quality = display_of(el)
    origin, toward, up_hint = plane
    profile, sweep = section_profile(doc, el)
    view, _timing = render_section(step, origin, toward, up_hint, real_threads=bool(el.get('real_threads')),
                                   small_pct=small_part_pct(doc.properties.get('small_part_pct')),
                                   style=style, quality=quality, workers=workers,
                                   profile=profile, sweep=sweep, window=window)
    return dict(view, name='section')


def project_section(step, doc, el, workers=None):
    """Make the section's lines from the model and keep them under the view's geometry key. Returns the key."""
    from .viewsheet import mark_view_stale, register_view_geometry, view_geometry
    if section_plane(doc, el) is None:
        raise ValueError('%s: the section needs its parent view drawn and a cut line' % (el.get('id') or 'section'))
    key = el.get('geom') or 'section:%s' % el['id']
    el['geom'] = key
    mark_view_stale(key, 'section redraw')
    register_view_geometry(key, section_view(step, doc, el, workers))
    view_geometry(key)['cut_sig'] = cut_signature(doc, el)
    return key


def hatch_lines(hatch, scale):
    """Thin hatch lines (model units) for the cut faces: 45 degrees, the next part at 135, then 45 again at a
    wider spacing, so parts that touch are told apart. Even-odd fill, so a face's holes stay clear."""
    out = []
    if not hatch or not scale:
        return out
    for n, region in enumerate(hatch):
        loops = [loop for loop in region.get('loops') or [] if len(loop) >= 3]
        if not loops:
            continue
        angle = math.radians(45.0 if n % 2 == 0 else 135.0)
        xs = [p[0] for loop in loops for p in loop]
        ys = [p[1] for loop in loops for p in loop]
        size = max(max(xs) - min(xs), max(ys) - min(ys)) * scale
        gap = max(HATCH_MIN_MM, min(HATCH_MM * (1.0 + 0.5 * ((n // 2) % 2)), size / 4.0)) / scale
        c, s = math.cos(angle), math.sin(angle)
        # Rotate so the hatch runs along x, scan across y.
        rot = [[(x * c + y * s, -x * s + y * c) for x, y in loop] for loop in loops]
        segs = [(loop[i], loop[(i + 1) % len(loop)]) for loop in rot for i in range(len(loop))]
        lo = min(p[1] for loop in rot for p in loop)
        hi = max(p[1] for loop in rot for p in loop)
        y = lo + gap / 2.0
        while y < hi:
            xs_hit = []
            for (x0, y0), (x1, y1) in segs:
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs_hit.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs_hit.sort()
            for i in range(0, len(xs_hit) - 1, 2):
                a, b = xs_hit[i], xs_hit[i + 1]
                if b - a > 1e-9:
                    out.append({'kind': 'poly', 'style': 'thin', 'hatch': True,
                                'pts': [(a * c - y * s, a * s + y * c), (b * c - y * s, b * s + y * c)]})
            y += gap
    return out


# The cut line's look on the parent view (ADR-140), like SOLIDWORKS' section line options. Each section view may
# carry its own `mark` {'arrow', 'letter', 'line'}; anything left out takes these.
MARK_DEFAULTS = {'arrow': 3.0, 'letter': 3.4, 'line': 'chain'}
MARK_LINES = {
    'chain': 'Chain, thick ends',      # thin chain, thick ends and corners (ISO 128-44, ASME Y14.3)
    'ends': 'Thick ends only',         # thick ends and corners, no line between (ISO 128-44 simplified)
    'thick': 'Thick chain',            # thick chain line all along (ASME Y14.2)
}
MARK_RANGE = {'arrow': (1.5, 10.0), 'letter': (2.0, 10.0)}


def normalize_mark(mark):
    """A section view's mark settings, checked: arrow and letter sizes in sheet mm, line one of MARK_LINES.
    Values equal to the default are left out, so a drawing only keeps what the engineer changed."""
    out = {}
    for key, value in (mark or {}).items():
        if value is None or value == '':
            continue
        if key == 'line':
            if value not in MARK_LINES:
                raise ValueError('section line must be one of %s' % ', '.join(MARK_LINES))
        elif key in MARK_RANGE:
            lo, hi = MARK_RANGE[key]
            value = float(value)
            if not lo <= value <= hi:
                raise ValueError('section %s size must be %g to %g mm' % (key, lo, hi))
        else:
            raise ValueError('section mark takes arrow, letter and line')
        if value != MARK_DEFAULTS[key]:
            out[key] = value
    return out


def mark_of(el):
    return dict(MARK_DEFAULTS, **(el.get('mark') or {}))


def _arrowhead(sh, tip, ux, uy, size):
    """A filled arrowhead `size` mm long, shaped like the dimension arrows (3 x 2 mm by default)."""
    bx, by = tip[0] - ux * size, tip[1] - uy * size
    px, py = -uy * size / 3.0, ux * size / 3.0
    sh.tri([tip, (bx + px, by + py), (bx - px, by - py)])


def draw_section_mark(sh, el, letter):
    """The cut line on the parent view: by default a thin chain with thick ends and a thick mark at each step,
    arrows the way the section looks and the letter at each arrow (ASME Y14.3 / ISO 128-44). The view's `mark`
    sets the arrow size, the letter height and the line style (ADR-140)."""
    mark = mark_of(el)
    size, height = float(mark['arrow']), float(mark['letter'])
    pts = [tuple(map(float, p)) for p in el['cut']]
    if mark['line'] == 'chain':
        sh.pl(pts, 'ctr')
    elif mark['line'] == 'thick':
        sh.pl(pts, 'cut')
    ax, ay = arrow_dir(el)
    reach = max(ARROW_OFF, size + 2.5)
    for end, nxt in ((pts[0], pts[1]), (pts[-1], pts[-2])):
        dx, dy = _norm((end[0] - nxt[0], end[1] - nxt[1]))
        if mark['line'] != 'thick':
            sh.line((end[0] - dx * END_MM, end[1] - dy * END_MM), end, 'cut')
        sh.line(end, (end[0] + ax * reach, end[1] + ay * reach), 'thin')
        _arrowhead(sh, (end[0] + ax * reach, end[1] + ay * reach), ax, ay, size)
        sh.txt(end[0] + ax * (reach + height) + dx * 2.5, end[1] + ay * (reach + height) + dy * 2.5, letter,
               h=height, bold=True)
    if mark['line'] != 'thick':
        # A thick mark both ways at each change of direction (ISO 128-44).
        half = END_MM / 2.0
        for prev, at, nxt in zip(pts, pts[1:], pts[2:]):
            a = _norm((prev[0] - at[0], prev[1] - at[1]))
            b = _norm((nxt[0] - at[0], nxt[1] - at[1]))
            sh.pl([(at[0] + a[0] * half, at[1] + a[1] * half), at, (at[0] + b[0] * half, at[1] + b[1] * half)], 'cut')


def section_basis_of(sec):
    """(toward, right, up) a section's lines were drawn from, so a section can be the parent of another."""
    t = _norm(tuple(sec['toward']))
    u = _norm(tuple(sec['up']))
    r = _norm(_cross(u, t))
    return t, r, u
