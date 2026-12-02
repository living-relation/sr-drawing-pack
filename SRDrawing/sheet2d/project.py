"""View directions shared by the exact-line engine (vieweng.xq), the drawing file and the DXF export, and the
speed-check assembly.

The views themselves are drawn from the STEP by the XQ engine (ADR-052, J4). The old mesh projection that lived
here was deleted when the SR Drawing button moved to the STEP (ADR-072: one path per result).
"""
import math

VIEW_LIMIT_S = 120.0
VIEW_NAMES = ('front', 'top', 'right', 'trimetric')

# Toward the camera. A larger dot product is closer.
_TOWARD = {
    'front': (0.0, -1.0, 0.0),
    'top': (0.0, 0.0, 1.0),
    'right': (1.0, 0.0, 0.0),
    'trimetric': (1.0, -1.0, 0.85),
}


def _norm(v):
    x, y, z = v
    length = math.sqrt(x * x + y * y + z * z) or 1.0
    return (x / length, y / length, z / length)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _basis(name):
    toward = _norm(_TOWARD[name])
    hint = (0.0, 0.0, 1.0) if abs(toward[2]) < 0.85 else (0.0, 1.0, 0.0)
    right = _norm(_cross(hint, toward))
    up = _norm(_cross(toward, right))
    return toward, right, up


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
