"""Which face of the sheet a flat pattern shows, against another one of the same part (ADR-270).

The bend directions are read from the side the flat pattern sheet shows. Fusion may look at the other face than the blank
worked out from the bent model does. Seen from the other face an outline is mirrored and each bend goes the other way; the
same face can only be turned round on the paper.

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


def _moves(flat, other):
    """Every way to lay the flat pattern on the other one, seen from the same face or turned over, on which they are one blank:
    [(over, point of `flat` as placed on the sheet -> point of `other`)]."""
    from .sheetmetal import placed_flat
    (ab, a), (bb, b) = placed_flat(flat), placed_flat(other)
    la, lb = _loops(a), _loops(b)
    out = []
    for over in (False, True):
        for turn in range(4):
            def move(p, over=over, cs=((1, 0), (0, 1), (-1, 0), (0, -1))[turn]):
                x, y = (p[0] - a['w'] / 2) * (-1 if over else 1), p[1] - a['h'] / 2
                return (cs[0] * x - cs[1] * y + b['w'] / 2, cs[1] * x + cs[0] * y + b['h'] / 2)
            w, h = (a['w'], a['h']) if turn % 2 == 0 else (a['h'], a['w'])
            if abs(w - b['w']) > TOL or abs(h - b['h']) > TOL or len(la) != len(lb):
                continue
            loops = [[move(p) for p in lp] for lp in la]
            bends = [dict(x, p0=move(x['p0']), p1=move(x['p1'])) for x in ab]
            holes = [dict(x, c=move(x['c'])) for x in a['holes']]
            if (_holes_on(holes, b['holes']) and _covers(loops, lb) and _covers(lb, loops) and _bends_on(bends, bb, over) and _bends_on(bb, bends, over)):
                out.append((over, move))
    return out


def compare(flat, other):
    """(same, over): the two flat patterns are one blank seen from the same face, and from opposite faces. Both for a blank
    that looks alike from either face: it does not matter there. Neither when the part itself is another."""
    found = {over for over, _move in _moves(flat, other)}
    return False in found, True in found


def bend_radii_of(flat, own):
    """The inside radius of each bend of a flat pattern (in `placed_flat` order), from the same blank worked out from the bent model, whose
    bends each have theirs: Fusion's does not say which bend has which. [] unless every way to lay the two on each other gives the same."""
    from .sheetmetal import placed_flat
    bends, mine, found = placed_flat(flat)[0], placed_flat(own)[0], set()
    for _over, move in _moves(flat, own):
        at = [move([(p + q) / 2 for p, q in zip(b['p0'], b['p1'])]) for b in bends]
        found.add(tuple(min(mine, key=lambda o: _dist(p, o['p0'], o['p1']))['r'] for p in at))
    return list(found.pop()) if len(found) == 1 else []


def hole_calls(st, taps):
    """What the flat pattern sheet says of the model's holes (handbuilt-cad DRAWING-RULES 81), for a drawing that keeps them:
    {'calls': [None | {'rec': the hole as the side shown reads it, 'see': nobody can tell which hole it is and that changes the words}] in
    the order of st['blank']['holes'], 'told': [[middle, way]] of the holes whose size and place the sheet gives}. A hole is found by its place on the blank from the model, else by its size alone.
    taps: Fusion's tapped holes (`tapped`)."""
    from .features import _seen_from, hole_note, rims
    from .sheetmetal import flat_placer
    from .tapped import KEY, with_threads
    own = st['unfolded']
    recs = with_threads({'holes': [h['rec'] for h in own['holes']], 'bores': own['bores']}, {KEY: taps})['holes']
    mine, flat = own.get('flat'), st['facts'].get('flat')
    read = lambda i, over: _seen_from(recs[i], [-v if over else v for v in own['holes'][i]['n']])
    ways, put = [], None
    if mine:
        put = flat_placer(mine)[0]
        ways = _moves(mine, flat) if flat else [(False, lambda p: p)]
        said = {'same': False, 'opposite': True}.get((st['answers'] or {}).get('flat_side')) if own.get('top') else None
        if said is not None and len({over for over, _m in ways}) == 2:
            ways = [w for w in ways if w[0] == said]
    through = [i for i, h in enumerate(own['holes']) if h['rec'].get('through')]
    spots = [(put(own['holes'][i]['c']), i) for i in through if put and own['holes'][i]['c']]
    sides = (False,) if st['face'] == 1 else (True,) if st['face'] == -1 else (False, True)
    calls, which, see = [], {}, set()
    for hole in st['blank']['holes']:
        found = [[(i, over) for c, i in spots if math.dist(move(c), hole['c']) < TOL] for over, move in ways]
        if not found or not all(found):
            found = [[(i, over) for i in through for over in (sides if own['holes'][i]['c'] else (False, True))
                      if any(abs(r - hole['d'] / 2) < .05 for r in rims(read(i, over)))]]
        found = sum(found, [])
        words = {tuple(hole_note(read(i, over))) for i, over in found}
        calls.append({'rec': read(*found[0]), 'see': len(words) > 1} if found else None)
        ids = frozenset(i for i, _over in found)
        if len(words) > 1:
            see |= ids
        which[ids] = which.get(ids, 0) + 1
    told = {i for ids, n in which.items() if n >= len(ids) for i in ids} - see
    return {'calls': calls, 'told': [[recs[i]['center'], recs[i]['dir']] for i in sorted(told)]}


def shown(facts, own):
    """What the sheet shows now: {'flat', 'face'}. face: 1 when it is the face the blank from the
    bent model shows (the one that looks up), -1 the other, None when nobody can tell. None with no flat pattern."""
    flat, mine = facts.get('flat'), (own or {}).get('flat')
    if not flat:
        return {'flat': mine, 'face': 1} if mine else None
    same, over = compare(flat, mine) if mine else (False, False)
    return {'flat': flat, 'face': None if same == over else 1 if same else -1}
