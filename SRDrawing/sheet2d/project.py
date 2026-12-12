"""View directions shared by the exact-line engine (vieweng.xq), the drawing file, the DXF export, the editor's
Model views panel (ADR-120) and the speed-check assembly.

The views themselves are drawn from the STEP by the XQ engine (ADR-052, J4). The old mesh projection that lived
here was deleted when the SR Drawing button moved to the STEP (ADR-072: one path per result).

A view name says which way the view looks:
- one of the eight standard views (STANDARD_VIEWS), from the model's own origin axes, Z up and the front seen
  from -Y, as the first sheet has always drawn them;
- or a direction name `dir|tx,ty,tz|ux,uy,uz` (toward the viewer, then up on the paper): a custom view saved in the
  model as a Fusion Named View, or a projected view of one. The name carries its direction, so every part of the
  engine (and its worker processes) can draw it without a lookup table. It has no ':' (lines keys end in
  ':<view name>').
"""
import math

VIEW_LIMIT_S = 120.0
# The four views the first sheet is built from (ADR-085).
VIEW_NAMES = ('front', 'top', 'right', 'trimetric')
# The eight standard views of the Model views panel (ADR-120), in panel order.
STANDARD_VIEWS = ('front', 'top', 'right', 'left', 'back', 'bottom', 'isometric', 'trimetric')
PICTORIAL = ('isometric', 'trimetric')
DIR_PREFIX = 'dir|'

# Toward the camera. A larger dot product is closer.
_TOWARD = {
    'front': (0.0, -1.0, 0.0),
    'top': (0.0, 0.0, 1.0),
    'right': (1.0, 0.0, 0.0),
    'left': (-1.0, 0.0, 0.0),
    'back': (0.0, 1.0, 0.0),
    'bottom': (0.0, 0.0, -1.0),
    'isometric': (1.0, -1.0, 1.0),
    'trimetric': (1.0, -1.0, 0.85),
}
# Up on the paper, where it is not the usual hint (Z, or Y for a view looking along Z). The bottom view is turned
# so its front edge faces the front view, as a third-angle bottom view sits under the front (ADR-120).
_UP = {
    'bottom': (0.0, -1.0, 0.0),
}


def _norm(v):
    x, y, z = v
    length = math.sqrt(x * x + y * y + z * z) or 1.0
    return (x / length, y / length, z / length)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _neg(v):
    return (-v[0], -v[1], -v[2])


def _frame(toward, up_hint):
    """(toward, right, up) unit vectors from a viewing direction and an up hint. None when they are parallel."""
    toward = _norm(toward)
    right = _cross(up_hint, toward)
    if math.sqrt(_dot(right, right)) < 1e-9:
        return None
    right = _norm(right)
    up = _norm(_cross(toward, right))
    return toward, right, up


def _hint(toward):
    return (0.0, 0.0, 1.0) if abs(_norm(toward)[2]) < 0.85 else (0.0, 1.0, 0.0)


def _parse_dir(name):
    try:
        _p, t, u = name.split('|')
        toward = tuple(float(c) for c in t.split(','))
        up = tuple(float(c) for c in u.split(','))
    except ValueError:
        return None
    if len(toward) != 3 or len(up) != 3 or not all(math.isfinite(c) for c in toward + up):
        return None
    return _frame(toward, up)


def is_view_name(name):
    """True for a name the engine can draw: a standard view or a valid direction name."""
    if not isinstance(name, str):
        return False
    if name in _TOWARD:
        return True
    return name.startswith(DIR_PREFIX) and _parse_dir(name) is not None


def basis_of(name):
    """(toward, right, up) unit vectors of a view name. ValueError for a name the engine cannot draw."""
    if name in _TOWARD:
        return _frame(_TOWARD[name], _UP.get(name) or _hint(_TOWARD[name]))
    if isinstance(name, str) and name.startswith(DIR_PREFIX):
        frame = _parse_dir(name)
        if frame is not None:
            return frame
    raise ValueError('no view direction %r' % (name,))


_basis = basis_of  # older name, used across the engine


def _num(c):
    text = ('%.4f' % c).rstrip('0').rstrip('.')
    return '0' if text in ('-0', '') else text


def direction_name(toward, up):
    """The view name for a direction: the standard view it matches (same toward and same up), else a direction
    name. ValueError when toward is zero or up is parallel to it."""
    frame = _frame(toward, up)
    if frame is None or math.sqrt(_dot(toward, toward)) < 1e-12:
        raise ValueError('a view needs a direction and an up direction that is not along it')
    t, _r, u = frame
    for name in STANDARD_VIEWS:
        st, _sr, su = basis_of(name)
        if _dot(st, t) > 1 - 1e-6 and _dot(su, u) > 1 - 1e-6:
            return name
    return '%s%s|%s' % (DIR_PREFIX, ','.join(_num(c) for c in t), ','.join(_num(c) for c in u))


def is_axis_view(name):
    """True when the view looks straight along a model axis (faces square to it show at true size)."""
    try:
        toward = basis_of(name)[0]
    except ValueError:
        return False
    return sum(1 for c in toward if abs(c) > 1e-6) == 1


def projected_name(parent, seen_from):
    """The view seen from `seen_from` ('left', 'right', 'top', 'bottom') of view `parent`, as a third-angle
    projected view is drawn: turned 90 degrees about the parent's paper axis, so it lines up with the parent.
    None for a pictorial parent (isometric, trimetric) or a name the engine cannot draw."""
    if parent in PICTORIAL or not is_view_name(parent):
        return None
    t, r, u = basis_of(parent)
    toward, up = {
        'right': (r, u),
        'left': (_neg(r), u),
        'top': (u, _neg(t)),
        'bottom': (_neg(u), t),
    }[seen_from]
    return direction_name(toward, up)


def build_benchmark_assembly(blocks=320, fasteners=100):
    """A chassis with several hundred parts. No CAD file is written.

    Shared sizes stand in for repeated hardware. Each item is one part.
    """
    parts = [('box', -20.0, -20.0, 0.0, 640.0, 460.0, 8.0)]
    # Corner posts and a back rail. The front stays open so the parts show.
    for x, y in ((0, 0), (592, 0), (0, 412), (592, 412)):
        parts.append(('box', x, y, 8.0, 12.0, 12.0, 36.0))
    parts.append(('box', 12.0, 412.0, 8.0, 580.0, 8.0, 28.0))
    cols, rows = 20, 16
    for i in range(blocks):
        c, r = i % cols, i // cols
        parts.append(('box', 18.0 + c * 29.0, 16.0 + r * 25.0, 8.0, 20.0, 16.0, 10.0 + (i % 5)))
    for i in range(fasteners):
        c, r = i % 20, i // 20
        parts.append(('cyl', 24.0 + c * 29.0, 22.0 + r * 70.0, 8.0, 2.2, 14.0, 2))
    return parts


def part_count(parts):
    return len(parts)
