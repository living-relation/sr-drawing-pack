"""The formed views fix the length and place of every angled flat, and give no size twice (ADR-320, handbuilt-cad DRAWING-RULES 80)."""
import math
import random

import pytest

np = pytest.importorskip('numpy')
pytest.importorskip('OCP')
pytest.importorskip('vtk')

import bent_parts as B  # noqa: E402
from sheet2d import angledflat, partdims  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.drawingfile import as_saved  # noqa: E402
from test_formed_views import D, drawn  # noqa: E402
from vieweng import unfold as U  # noqa: E402

T, R, W = B.T, B.R, 61.0


def profile(segs):
    """{name: (x, z)} of every point a size can go to on a bent strip, worked out from its lengths and angles alone."""
    x = z = a = 0.0
    out = {}
    for i, s in enumerate(segs):
        d = np.array([math.cos(a), math.sin(a)])
        n, p = np.array([-d[1], d[0]]), np.array([x, z])
        if i % 2 == 0:
            q = p + s * d
            for k, o in (('low', 0), ('top', T)):
                out['%d%s0' % (i, k)], out['%d%s1' % (i, k)] = p + o * n, q + o * n
            x, z = q
            continue
        g, A = 1 if s > 0 else -1, math.radians(s)
        rl = R + T if g > 0 else R
        c = p + g * rl * n
        at = lambda r, b: c + g * r * np.array([math.sin(b), -math.cos(b)])
        for r in (R, R + T):
            out['%dmeet%s' % (i, r)] = at(r / math.cos(A / 2), a + A / 2)
            for q in range(-8, 9):
                if min(a, a + A) + 1e-3 < q * math.pi / 2 < max(a, a + A) - 1e-3:
                    out['%darc%s%d' % (i, r, q)] = at(r, q * math.pi / 2)
        a += A
        x, z = at(rl, a)
    return out


def lengths_fixed(segs, sizes):
    """How many of the lengths these sizes [(0 along X | 2 along Z, distance from the low side)] fix."""
    P0 = profile(segs)
    lo = [min((k for k in P0 if 'meet' not in k), key=lambda k: P0[k][i]) for i in (0, 1)]
    moved = []
    for j in range(0, len(segs), 2):
        s = list(segs)
        s[j] += 1e-3
        moved.append(profile(s))
    rows = []
    for k, v in sizes:
        i = k // 2          # an arc: only across its outermost point
        hit = [n for n, p in P0.items() if abs(p[i] - P0[lo[i]][i] - v) < 1e-3 and not ('arc' in n and int(n[-1]) % 2 == i)]
        assert hit, (k, v)
        rows += [[((Q[n][i] - Q[lo[i]][i]) - (P0[n][i] - P0[lo[i]][i])) / 1e-3 for Q in moved] for n in hit]
    return np.linalg.matrix_rank(np.array(rows), tol=1e-3) if rows else 0


def chains():
    """Strips bent at random, that do not run into themselves."""
    rnd, out = random.Random(80), []

    def dist(a, b):
        pts = lambda s: [s[0] + (s[1] - s[0]) * f / 20 for f in range(21)]
        return min(np.linalg.norm(p - q) for p in pts(a) for q in pts(b))
    while len(out) < 30:
        s = [round(rnd.uniform(25, 60), 2)]
        for _ in range(rnd.choice((1, 2, 2, 3, 3, 4))):
            s += [rnd.choice((30, 45, 60, 75, 90, 105, 120)) * rnd.choice((1, -1)), round(rnd.uniform(25, 60), 2)]
        P = profile(s)
        mid = [[(P['%dlow%d' % (i, e)] + P['%dtop%d' % (i, e)]) / 2 for e in (0, 1)] for i in range(0, len(s), 2)]
        near = lambda i: any(1e-4 < b - a < .3 for q in [sorted(p[i] for p in P.values())] for a, b in zip(q, q[1:]))
        if not near(0) and not near(1) and all(dist(mid[i], mid[j]) > 4 * T for i in range(len(mid)) for j in range(i + 2, len(mid))):
            out.append(s)
    return out


def equations(segs):
    got = as_saved(U.unfold(B.strip(segs, w=W), B.K))         # as a saved drawing has them
    return got['sizes'], got['angled']


@pytest.mark.parametrize('segs', chains(), ids=lambda s: ' '.join('%g' % q for q in s))
def test_every_length_is_fixed_and_no_size_is_there_twice(segs):
    sizes, eq = equations(segs)
    P = [p for k, p in profile(segs).items() if 'meet' not in k]
    lo, hi = {k: min(p[k // 2] for p in P) for k in (0, 2)}, {k: max(p[k // 2] for p in P) for k in (0, 2)}
    have = [(k, e[k]) for k in (0, 2) for e in (lo, hi)]
    has = lambda k, x: any(k == a and abs(x - b) < .03 for a, b in have)
    for q in sizes:
        if not any(has(k, x) for k, x, _p in q['any']):
            have.append(tuple(q['any'][0][:2]))
    more = [(q['k'], q['x']) for q in angledflat.plan(eq, has)]
    dist = lambda rows: [(k, x - lo[k]) for k, x in rows]
    assert all(lo[k] < x < hi[k] for k, x in more)
    assert lengths_fixed(segs, dist(have + more)) == len(segs) // 2 + 1
    for q in more:
        assert lengths_fixed(segs, dist(have + [o for o in more if o is not q])) < len(segs) // 2 + 1, q


def printed(doc):
    """{'u' | 'v': [distances]} of the front view's ordinates, the two ends left out."""
    rows = partdims.ordinates(partdims._all_parts(D(doc)))
    return {k: [round(m['value'], 1) for m in rows.get(('pd_front', k), []) if not m.get('end') and not m['hidden']] for k in 'uv'}


def corners(doc):
    return [s for sh in doc['sheets'] for e in sh['elements'] if e.get('type') == 'part_dims' for s in e['flat']['sizes'] if len(s) > 2]


@pytest.mark.parametrize('segs, across, corner', [
    ([90, 60, 50], [], 0),                              # the overall sizes and the angle fix it
    ([60, 90, 100, 60, 30], [36.0], 0),                 # a channel with an angled lip: only its height was there
    ([60, 90, 100, 120, 30], [32.0], 0),                # it leans back: the top of its bend is the overall height, so one is enough
    ([40, 60, 50, -60, 30], [42.3], 1),                 # a Z's angled web: to the sharp corner of its first bend
    ([60, 120, 50, -120, 60], [64.0], 0),               # past square: to the outside of the bend itself
    ([25, 60, 40, -60, 60, -60, 40, 60, 25], [27.3, 133.1], 2)], ids=['bracket', 'channel', 'leans-back', 'z', 'past-square', 'hat'])
def test_the_drawing_gives_what_is_missing_and_no_more(tmp_path, segs, across, corner):
    """The same strips and numbers as handbuilt-cad's own test."""
    doc, _s = drawn(tmp_path, B.strip(segs, w=W, t=2.0, r=2.0))
    got = printed(doc)
    assert partdims.missing_sizes(D(doc)) == [] and len(corners(doc)) == corner
    assert got == {'u': across, 'v': []}


def test_a_hidden_corner_size_takes_its_thin_lines_along_and_checks_asks_for_it(tmp_path):
    doc, _s = drawn(tmp_path, B.strip([40, 60, 50, -60, 30], w=W))
    whole = _lines(doc)
    d = D(doc)
    at = next(m['value'] for m in partdims.ordinates(partdims._all_parts(d))[('pd_front', 'u')] if not m.get('end'))
    hidden = execute(doc, 'part_dimensions', {'id': 'pd_front', 'axis': 'u', 'at': at, 'hidden': True})['document']
    assert whole - _lines(hidden) == 3                       # the size's own line and the two that run on to the corner
    (text, _sheet, view, size), = partdims.face_checks(D(hidden))
    assert 'in the ' in text and view and size
    back = execute(hidden, 'part_dimensions', dict(size, added=True))['document']
    assert partdims.face_checks(D(back)) == [] and _lines(back) == whole


def _lines(doc):
    from sheet2d.canvas import Sheet
    d = D(doc)
    sheet = next(s for s in d.sheets if any(e.get('id') == 'pd_front' for e in s['elements']))
    sh = Sheet()
    partdims.draw_item(sh, d, sheet, next(e for e in sheet['elements'] if e.get('id') == 'pd_front'))
    return sum(1 for i in sh.items if i[0] == 'pl')
