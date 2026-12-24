"""Which face of the sheet a flat pattern shows, against another one of the same part (ADR-270).

The side a press-in part goes in is NEAR or FAR as the flat pattern sheet shows it. Fusion may look at the other face than
the blank worked out from the bent model does, so the word has to turn over with the sheet, or the part ends up on the
wrong face. Seen from the other face an outline is mirrored and each bend goes the other way; the same face can only be
turned round on the paper.

Plain Python; model millimetres.
"""
import math

TOL = .15           # mm: Fusion's blank and ours differ by the rounding of the K factor


def _dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    s = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n)) if n else 0.0
    return math.hypot(p[0] - a[0] - s * dx, p[1] - a[1] - s * dy)


def _loops(blank):
    """The outline and every cutout that is no round hole."""
    from .sheetmetal import loop_points
    return [blank['poly']] + [loop_points(lp) for lp in blank['cutouts'] if not (len(lp) == 1 and lp[0].get('kind') == 'circle')]


def _holes_on(holes, others):
    return len(holes) == len(others) and all(any(math.hypot(h['c'][0] - o['c'][0], h['c'][1] - o['c'][1]) < TOL and
                                                 abs(h['d'] - o['d']) < TOL for o in others) for h in holes)


def _covers(loops, others):
    """Every corner of the one lies on a line of the other."""
    lines = [(a, b) for p in others for a, b in zip(p, p[1:] + p[:1])]
    return all(any(_dist(q, a, b) < TOL for a, b in lines) for p in loops for q in p)


def _bends_on(bends, others, flip):
    return all(any(abs(b['angle'] - o['angle']) < .2 and b['dir'] and o['dir'] and (b['dir'] == o['dir']) != flip and
                   _dist(((b['p0'][0] + b['p1'][0]) / 2, (b['p0'][1] + b['p1'][1]) / 2), o['p0'], o['p1']) < TOL for o in others) for b in bends)


def compare(flat, other):
    """(same, over): the two flat patterns are one blank seen from the same face, and from opposite faces. Both for a blank
    that looks alike from either face: it does not matter there. Neither when the part itself is another."""
    from .sheetmetal import placed_flat
    (ab, a), (bb, b) = placed_flat(flat), placed_flat(other)
    la, lb = _loops(a), _loops(b)
    cb = (b['w'] / 2, b['h'] / 2)
    found = [False, False]
    for over in (False, True):
        for turn in range(4):
            c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[turn]

            def move(p):
                x, y = (p[0] - a['w'] / 2) * (-1 if over else 1), p[1] - a['h'] / 2
                return (c * x - s * y + cb[0], s * x + c * y + cb[1])
            w, h = (a['w'], a['h']) if turn % 2 == 0 else (a['h'], a['w'])
            if abs(w - b['w']) > TOL or abs(h - b['h']) > TOL or len(la) != len(lb):
                continue
            loops = [[move(p) for p in lp] for lp in la]
            bends = [dict(x, p0=move(x['p0']), p1=move(x['p1'])) for x in ab]
            holes = [dict(x, c=move(x['c'])) for x in a['holes']]
            if (_holes_on(holes, b['holes']) and _covers(loops, lb) and _covers(lb, loops) and _bends_on(bends, bb, over) and _bends_on(bb, bends, over)):
                found[int(over)] = True
                break
    return tuple(found)


def shown(facts, own):
    """What the sheet shows now, kept beside the picked parts: {'flat', 'face'}. face: 1 when it is the face the blank from the
    bent model shows (the one that looks up), -1 the other, None when nobody can tell. None with no flat pattern."""
    flat, mine = facts.get('flat'), (own or {}).get('flat')
    if not flat:
        return {'flat': mine, 'face': 1} if mine else None
    same, over = compare(flat, mine) if mine else (False, False)
    return {'flat': flat, 'face': None if same == over else 1 if same else -1}


def turned(was, now):
    """True when the sheet shows the other face than it did, False for the same one, None when it cannot be told."""
    same, over = compare(was['flat'], now['flat'])
    if same or over:
        return not same
    if was['face'] and now['face']:         # the part itself changed: each against its own bent model
        return was['face'] != now['face']
    return None
