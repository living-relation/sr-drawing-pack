"""Section views (ADR-117): the cut on the parent view, the plane it makes in the model, the hatch, and the
section's own lines from the model cut by that plane (vieweng.xq.render_section).

A section view stores its parent view's id and its cut line (sheet mm on the parent), never a picture (ADR-114).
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
    """The sheet direction the arrows point (the way the section looks): square to the cut, to the right of its
    first-to-last direction, or the other way when the view is flipped."""
    (x0, y0), (x1, y1) = el['cut'][0], el['cut'][-1]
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
    (a0, b0), (a1, b1) = to_model(el['cut'][0]), to_model(el['cut'][-1])
    origin = tuple(a0 * r[i] + b0 * u[i] for i in range(3))
    ax, ay = arrow_dir(el)
    look = _norm(tuple(ax * r[i] + ay * u[i] for i in range(3)))
    toward = tuple(-c for c in look)
    up_hint = (0.0, 0.0, 1.0) if abs(toward[2]) < 0.85 else tuple(-c for c in t)
    del a1, b1
    return origin, toward, up_hint


def cut_signature(doc, el):
    """What the section's lines depend on, as text: the plane, the real-threads switch and the cutoff."""
    from .engines import small_part_pct
    plane = section_plane(doc, el)
    if plane is None:
        return None
    nums = [v for part in plane for v in part]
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


def project_section(step, doc, el, workers=None):
    """Make the section's lines from the model and keep them under the view's geometry key. Returns the key."""
    from .engines import display_of, small_part_pct
    from .viewsheet import mark_view_stale, register_view_geometry
    from vieweng.xq import render_section
    plane = section_plane(doc, el)
    if plane is None:
        raise ValueError('%s: the section needs its parent view drawn and a cut line' % (el.get('id') or 'section'))
    key = el.get('geom') or 'section:%s' % el['id']
    el['geom'] = key
    mark_view_stale(key, 'section redraw')
    style, quality, tangent = display_of(el)
    origin, toward, up_hint = plane
    view, _timing = render_section(step, origin, toward, up_hint, real_threads=bool(el.get('real_threads')),
                                   small_pct=small_part_pct(doc.properties.get('small_part_pct')),
                                   style=style, tangent=tangent, quality=quality, workers=workers)
    view = dict(view, name='section')
    register_view_geometry(key, view)
    from .viewsheet import view_geometry
    geom = view_geometry(key)
    geom['cut_sig'] = cut_signature(doc, el)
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


def draw_section_mark(sh, el, letter):
    """The cut line on the parent view: thin chain with thick ends, arrows the way the section looks, and the
    letter at each arrow (ASME Y14.3 / ISO 128-40)."""
    from .canvas import _arrow
    pts = [tuple(map(float, p)) for p in el['cut']]
    sh.pl(pts, 'ctr')
    ax, ay = arrow_dir(el)
    for end, nxt in ((pts[0], pts[1]), (pts[-1], pts[-2])):
        dx, dy = _norm((end[0] - nxt[0], end[1] - nxt[1]))
        sh.line((end[0] - dx * END_MM, end[1] - dy * END_MM), end, 'cut')
        sh.line(end, (end[0] + ax * ARROW_OFF, end[1] + ay * ARROW_OFF), 'thin')
        _arrow(sh, (end[0] + ax * ARROW_OFF, end[1] + ay * ARROW_OFF), ax, ay)
        sh.txt(end[0] + ax * (ARROW_OFF + 3.5) + dx * 2.5, end[1] + ay * (ARROW_OFF + 3.5) + dy * 2.5, letter,
               h=3.4, bold=True)


def section_basis_of(sec):
    """(toward, right, up) a section's lines were drawn from, so a section can be the parent of another."""
    t = _norm(tuple(sec['toward']))
    u = _norm(tuple(sec['up']))
    r = _norm(_cross(u, t))
    return t, r, u
