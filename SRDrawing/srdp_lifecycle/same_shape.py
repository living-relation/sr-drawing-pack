"""Are two solids one and the same part? (ADR-317; Daniel 2026-12-24: "Inspect the body of each of those legs so you can tell if
they're identical if they're identical that means it's the same part".) Turned or moved counts as identical. A mirror copy
does not: it is another part, unless the shape is its own mirror image. Plain Python, no adsk.

Found on a real frame: two legs whose slots all line up after a half turn, but two inside roundings are drawn 0.12 mm apart. To
the shop that is one part, so such a pair is 'nearly' the same, and how far off it is gets said.

A shape is {'volume', 'area', 'points': [(kind, x, y, z)]}: kind is a face's area, with the face's centre, or 0.0 with a corner.
"""
import bisect
import math

NEAR = 0.001            # cm: how far a face centre or a corner may be off
NEARLY = 0.02           # cm: still worth saying that the two look like one part
CLOSE = 1e-4            # share of a volume or an area


def like(a, b, share=CLOSE):
    return abs(a - b) <= share * max(abs(a), abs(b)) + 1e-9


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _long(a):
    return math.sqrt(_dot(a, a))


def _centred(points):
    n = float(len(points))
    mid = [sum(p[i] for p in points) / n for i in (1, 2, 3)]
    return [(p[0], (p[1] - mid[0], p[2] - mid[1], p[3] - mid[2])) for p in points]


def _axes(p, q):
    """Three directions at right angles, fixed by two points that are not in line with the centre."""
    x = [c / _long(p) for c in p]
    z = _cross(p, q)
    z = [c / _long(z) for c in z]
    return x, _cross(z, x), z


def _off(one, other, frame, to, flip, near):
    """How far the worst point is off when turning `frame` onto `to` lays every point of one on a point of the other; None
    when one of them has no partner within `near`. flip: as in a mirror."""
    xs = [v[0] for _kind, v in other]
    used, worst, share = set(), 0.0, CLOSE if near <= NEAR else 0.02      # a rounding a little off has a little other area
    for kind, v in one:
        a, b, c = (_dot(v, axis) for axis in frame)
        c = -c if flip else c
        at = [a * to[0][i] + b * to[1][i] + c * to[2][i] for i in range(3)]
        best = None
        for k in range(bisect.bisect_left(xs, at[0] - near), bisect.bisect_right(xs, at[0] + near)):
            far = _long([at[i] - other[k][1][i] for i in range(3)])
            if k not in used and far <= near and like(kind, other[k][0], share) and (best is None or far < best[0]):
                best = far, k
        if best is None:
            return None
        used.add(best[1])
        worst = max(worst, best[0])
    return worst


def compare(one, other):
    """('identical', 0.0), ('nearly', how far off in cm), ('mirrored', 0.0) or ('', 0.0): another shape."""
    if not (one and other and one['points'] and len(one['points']) == len(other['points'])
            and like(one['volume'], other['volume']) and like(one['area'], other['area'])):
        return '', 0.0
    a, b = _centred(one['points']), sorted(_centred(other['points']), key=lambda p: p[1][0])
    first = max(a, key=lambda p: _long(p[1]))
    second = max(a, key=lambda p: _long(_cross(first[1], p[1])))
    if _long(_cross(first[1], second[1])) <= NEAR * max(1.0, _long(first[1])):     # all in one line: a plain round part
        line = [sorted((round(_dot(v, p[1]) / (_long(p[1]) or 1.0), 2), round(kind, 2)) for kind, v in shape)
                for shape, p in ((a, first), (b, max(b, key=lambda p: _long(p[1]))))]
        return ('identical' if line[0] in (line[1], sorted((-x, kind) for x, kind in line[1])) else ''), 0.0
    frame, apart = _axes(first[1], second[1]), _long([first[1][i] - second[1][i] for i in range(3)])

    def best(near, flip):
        def fits(p, q):
            return like(p[0], q[0], 0.02) and abs(_long(p[1]) - _long(q[1])) <= near
        offs = [_off(a, b, frame, _axes(p[1], q[1]), flip, near) for p in b if fits(first, p) for q in b if fits(second, q)
                and abs(_long([p[1][i] - q[1][i] for i in range(3)]) - apart) <= 2 * near]
        return min((o for o in offs if o is not None), default=None)
    if best(NEAR, False) is not None:
        return 'identical', 0.0
    off = best(NEARLY, False)
    if off is not None:
        return 'nearly', off
    return ('mirrored' if best(NEAR, True) is not None else ''), 0.0


def groups(shapes):
    """[(keys, how far off in cm)]: the keys whose shapes are one part, two or more together. shapes: [(key, shape)]."""
    out = []
    for key, shape in shapes:
        for found in out:
            said, off = compare(found['shape'], shape)
            if said in ('identical', 'nearly'):
                found['keys'].append(key)
                found['off'] = max(found['off'], off)
                break
        else:
            out.append({'shape': shape, 'keys': [key], 'off': 0.0})
    return [(f['keys'], f['off']) for f in out if len(f['keys']) > 1]
