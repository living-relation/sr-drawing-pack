"""Model views (ADR-120): every view the model offers for a drawing, ready before the engineer asks for it.

The eight standard views (front, top, right, left, back, bottom, isometric, trimetric) come from the model's own
origin axes. The model's custom views are the Fusion Named Views the engineer saved in the design: SR Drawing reads
only their direction (where the camera looks from and which way is up, sr_fusion_common/fusion_read) and keeps
them in the drawing (`properties.model_views`), so they travel with the .srdrawing to the vault and back. Every
view's lines come from the STEP and our XQ engine, never from Fusion (ADR-072).

The editor draws all of them in a background process once it opens with the model (one XQ call, so the model's
build is read once), shows each as a small picture in its Model views panel, and places a picked one on the sheet.
This module is plain Python plus the engine; the editor glue is drawing_editor/session.py.
"""
import math

from .project import PICTORIAL, STANDARD_VIEWS, direction_name, is_view_name, basis_of

PALETTE_KEY = 'palette:%s'      # lines key of a panel view (ends in ':<view name>' like every lines key)
THUMB_W, THUMB_H = 300.0, 200.0  # the panel picture, drawn at twice its CSS size so small features show
THUMB_PAD = 8.0
THUMB_MIN_PX = 0.8              # a line shorter than this on the picture is left out
THUMB_MAX_POINTS = 30000        # a large assembly's picture stays light: its smallest lines go first
# Line style -> the picture's path: the same lines the sheet draws, heavy, thin and dashed (ADR-163).
# A view's 'thin' lines are its tangent edges, always dashed (ADR-164).
THUMB_PATHS = {'vis': 'd', 'thr': 'thin', 'thin': 'dash', 'hid': 'dash'}
LABEL_MAX = 40
MAX_CUSTOM = 24

STANDARD_LABELS = {name: name.upper() for name in STANDARD_VIEWS}


def _vec(value, what):
    try:
        v = [float(c) for c in value]
    except (TypeError, ValueError):
        raise ValueError('%s must be 3 numbers' % what)
    if len(v) != 3 or not all(math.isfinite(c) for c in v):
        raise ValueError('%s must be 3 numbers' % what)
    return v


def _label(text, used):
    label = ' '.join(str(text or '').split()).upper()[:LABEL_MAX] or 'VIEW'
    base, n = label, 1
    while label in used:
        n += 1
        label = '%s %d' % (base, n)
    used.add(label)
    return label


def custom_from_cameras(cameras):
    """The drawing's custom views from Fusion Named View cameras: [{'name', 'eye', 'target', 'up'}] (any units;
    only the directions count) -> [{'label', 'view'}]. A camera with no direction, or one matching a standard view,
    is left out (the panel has that view already); labels are made unique."""
    out, used, seen = [], set(STANDARD_LABELS.values()), set()
    for cam in cameras or []:
        try:
            eye = _vec(cam.get('eye'), 'eye')
            target = _vec(cam.get('target'), 'target')
            up = _vec(cam.get('up'), 'up')
            name = direction_name([e - t for e, t in zip(eye, target)], up)
        except (ValueError, AttributeError):
            continue
        if name in STANDARD_VIEWS or name in seen:
            continue
        seen.add(name)
        out.append({'label': _label(cam.get('name'), used), 'view': name})
        if len(out) >= MAX_CUSTOM:
            break
    return out


def check_model_views(items):
    """properties.model_views as kept in the drawing: [{'label', 'view'}] with a view name the engine can draw.
    ValueError otherwise."""
    out = []
    for item in items or []:
        if not isinstance(item, dict) or not is_view_name(item.get('view')):
            raise ValueError('model_views entries are {"label", "view"} with a view the engine can draw')
        out.append({'label': str(item.get('label') or 'VIEW')[:LABEL_MAX], 'view': item['view']})
    return out


def entries(properties):
    """The panel's views, in order: the eight standard views, then the model's custom views.
    [{'view', 'label', 'custom'}]. A bad custom entry is skipped, never fatal (an older or hand-edited file)."""
    out = [{'view': name, 'label': STANDARD_LABELS[name], 'custom': False} for name in STANDARD_VIEWS]
    for item in (properties or {}).get('model_views') or []:
        try:
            item = check_model_views([item])[0]
        except ValueError:
            continue
        if item['view'] not in [e['view'] for e in out]:
            out.append({'view': item['view'], 'label': item['label'], 'custom': True})
    return out


def label_for(view, properties=None):
    """The caption a placed view gets: its panel label, or for a projected view that is not in the panel the
    name of the side it looks from (`TOP (TURNED)`), else `VIEW`."""
    for e in entries(properties):
        if e['view'] == view:
            return e['label']
    try:
        toward = basis_of(view)[0]
    except ValueError:
        return 'VIEW'
    for name in STANDARD_VIEWS:
        if name in PICTORIAL:
            continue
        st = basis_of(name)[0]
        if sum(a * b for a, b in zip(st, toward)) > 1 - 1e-6:
            return '%s (TURNED)' % STANDARD_LABELS[name]
    return 'VIEW'


def build(step, views, display, small_pct=None, workers=None):
    """Draw `views` (view names) of the STEP in one XQ run, in `display` (style, quality).
    Returns ({view name: view lines dict}, timing)."""
    from .engines import get_engine
    style, quality = display
    names = tuple(dict.fromkeys(views))
    made, timing = get_engine('xq').project_views(
        names, step=step, styles={n: style for n in names}, qualities={n: quality for n in names},
        small_pct=small_pct, workers=workers)
    out = {}
    for n in names:
        view = dict(made[n])
        view['name'] = n
        out[n] = view
    return out, timing


# ---- the panel picture ----
def _line_points(line):
    from .engines.curves import arc_points
    kind = line.get('kind')
    if kind == 'poly':
        return line['pts']
    if kind == 'circle':
        cx, cy = line['c']
        r = line['r']
        return [(cx + r * math.cos(2 * math.pi * i / 24), cy + r * math.sin(2 * math.pi * i / 24)) for i in range(25)]
    if kind == 'arc':
        return arc_points(line, 12)
    if kind == 'ellipse':
        from .viewsheet import _ellipse_pts
        return _ellipse_pts(line, 24)
    return []


def thumbnail(geom, width=THUMB_W, height=THUMB_H):
    """A small picture of a view as the sheet draws it: {'w', 'h', 'd', 'thin', 'dash'}, SVG paths (picture px, y down)
    of the outlines, the thin lines (tangent edges, thread symbols) and the dashed lines. Only lines too small to see
    are left out, and past THUMB_MAX_POINTS the smallest."""
    if not geom or not geom.get('lines'):
        return None
    u0, u1, v0, v1 = geom['extent']
    span_u, span_v = max(u1 - u0, 1e-9), max(v1 - v0, 1e-9)
    s = min((width - 2 * THUMB_PAD) / span_u, (height - 2 * THUMB_PAD) / span_v)
    ox = (width - span_u * s) / 2.0
    oy = (height - span_v * s) / 2.0
    found = []
    for line in geom['lines']:
        path = THUMB_PATHS.get(line.get('style'))
        pts = _line_points(line) if path else []
        if len(pts) < 2:
            continue
        xs = [(p[0] - u0) * s + ox for p in pts]
        ys = [height - ((p[1] - v0) * s + oy) for p in pts]
        size = max(max(xs) - min(xs), max(ys) - min(ys))
        if size < THUMB_MIN_PX:
            continue
        keep = [(xs[0], ys[0])]
        for x, y in zip(xs[1:-1], ys[1:-1]):
            if abs(x - keep[-1][0]) + abs(y - keep[-1][1]) >= THUMB_MIN_PX:
                keep.append((x, y))
        keep.append((xs[-1], ys[-1]))       # the true end, so lines meet at corners as on the sheet
        found.append((size, path, keep))
    found.sort(key=lambda item: -item[0])
    out, total = {'d': [], 'thin': [], 'dash': []}, 0
    for _size, path, keep in found:
        total += len(keep)
        if total > THUMB_MAX_POINTS:
            break
        out[path].append('M' + 'L'.join('%.1f %.1f' % p for p in keep))
    return dict({'w': width, 'h': height}, **{path: ''.join(parts) for path, parts in out.items()})
