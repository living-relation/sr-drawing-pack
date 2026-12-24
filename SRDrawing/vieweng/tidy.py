"""Tidy a view's lines before they are drawn (ADR-122): one line per edge, ends that meet, loops that close.

XQ traces each edge from samples, so a line that should meet its neighbour stops 1 to 3 depth pixels short (0.02 to
0.05 mm on paper: unseen on a print, but a laser DXF outline never closes), one edge can come out as a chain that
runs out and back over itself (drawn twice; the cleanup in xq._clean_lines only compares a line with other lines),
and one outline arrives in many short pieces. This pass, run on every view except wireframe:

1. drop_retraces: a polyline that runs back over itself (out and back, or round a loop twice) is drawn once.
2. join_ends: an open end within JOIN_PX of another line's end is moved onto it (two polyline ends meet half way; a
   polyline end moves onto an arc's end; a true curve never moves). An open polyline end within JOIN_PX of another
   line's side is extended onto it. Polylines that now share an end, with no third line ending there, become one
   polyline; one whose ends meet is closed.

No line moves by more than JOIN_PX (about 0.07 mm on paper); nothing is added that the model does not have.
Units: the view's model millimetres; px is model mm per depth pixel.
"""
import math

JOIN_PX = 4.0          # ends this close (depth pixels) belong together
BRIDGE_PX = 8.0        # two ends that touch nothing at all, this close, are bridged with a straight piece
TIP_PX = 30.0          # a sharp tip is closed when the met line's loose end is this close along it
SPECK_PX = 15.0        # after joining, a shorter open polyline whose ends both touch nothing is a speck
RETRACE_PX = 0.5       # a polyline passing this close to an earlier part of itself runs over it again
RETRACE_GAP_PX = 4.0   # ... counting only parts more than this far back along it (not the stretch just drawn)
RETRACE_RUN_PX = 6.0   # a shorter retrace is a crossing or a sharp corner, not a second pass
CUT_PX = 1.5           # a false cut across a sharp corner is no longer than this: the tracer cannot see a real one
CUT_SIDES = 10.0       # ... and the straight pieces on both sides of it are at least this many times as long
STYLES = ('vis', 'thin')


def drop_retraces(lines, px, styles=STYLES):
    """lines with every stretch of a polyline of `styles` that runs back over an earlier part of the same polyline
    (within RETRACE_PX, for RETRACE_RUN_PX or more) taken out, the rest kept as separate polylines. One edge traced
    out and back, or a loop traced twice, is drawn once. The test is tight on purpose: the two sides of a narrow
    real feature (an engraved letter's stroke, a thin fin) lie a pixel or more apart and both stay."""
    import numpy as np
    out = []
    for line in lines:
        if line.get('kind') != 'poly' or line.get('style') not in styles or len(line.get('pts') or ()) < 3 \
                or 'thread' in line:  # a thread symbol is drawn as made (ADR-096)
            out.append(line)
            continue
        pts = np.asarray(line['pts'], float)
        if line.get('closed') and len(pts) > 2 and not np.allclose(pts[0], pts[-1]):
            pts = np.vstack([pts, pts[:1]])
        s = _samples(dict(line, pts=[tuple(p) for p in pts]), 0.5 * px)
        if len(s) < 3:
            out.append(line)
            continue
        along = np.r_[0.0, np.cumsum(np.hypot(*np.diff(s, axis=0).T))]
        back = _retrace_mask(s, along, px)
        if not back.any():
            out.append(line)
            continue
        keep = ~back
        # A retrace shorter than RETRACE_RUN_PX is a crossing or a sharp corner, not a second pass.
        n = len(keep)
        i = 0
        while i < n:
            if keep[i]:
                i += 1
                continue
            j = i
            while j < n and not keep[j]:
                j += 1
            if along[min(j, n - 1)] - along[i] < RETRACE_RUN_PX * px:
                keep[i:j] = True
            i = j
        if keep.all():
            out.append(line)
            continue
        i = 0
        while i < n:
            if not keep[i]:
                i += 1
                continue
            j = i
            while j < n and keep[j]:
                j += 1
            if j - i >= 2:
                run = s[i:j] if j >= n else s[i:j + 1]  # reach to where the retrace starts: the ends still meet
                kept = _cut_turn_backs(_thin(run, px), px)
                if len(kept) >= 2:
                    out.append(dict(line, pts=[tuple(p) for p in kept], closed=False))
            i = j
    return out


def _cut_turn_backs(pts, px):
    """pts without the short hook left at an end where the second pass starts: the path turns straight back for
    up to RETRACE_GAP_PX (too short for the retrace test to catch)."""
    import numpy as np
    pts = np.asarray(pts, float)
    for _ in range(2):
        while len(pts) >= 3:
            a, b, c = pts[-3], pts[-2], pts[-1]
            u, v = b - a, c - b
            nu, nv = float(np.hypot(*u)), float(np.hypot(*v))
            if nu == 0.0 or nv == 0.0 or nv > RETRACE_GAP_PX * px or float(u @ v) > -0.9 * nu * nv:
                break
            pts = pts[:-1]
        pts = pts[::-1]
    return pts


def _retrace_mask(s, along, px):
    """True per sample when an earlier sample of the same polyline, more than RETRACE_GAP_PX further back along it,
    lies within about RETRACE_PX (cells of RETRACE_PX: up to 1.4 of it on a diagonal)."""
    import numpy as np
    cell = RETRACE_PX * px
    k = np.floor(s / cell).astype(np.int64)
    k -= k.min(axis=0) - 1
    width = int(k[:, 1].max()) + 3
    code = k[:, 0] * width + k[:, 1]
    # the earliest along value per cell
    order = np.argsort(code, kind='stable')
    uniq, start = np.unique(code[order], return_index=True)
    earliest = np.minimum.reduceat(along[order], start)
    best = np.full(len(s), np.inf)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            q = code + dx * width + dy
            at = np.searchsorted(uniq, q)
            at = np.clip(at, 0, len(uniq) - 1)
            hit = uniq[at] == q
            best = np.where(hit, np.minimum(best, np.where(hit, earliest[at], np.inf)), best)
    return best < along - RETRACE_GAP_PX * px


def _thin(run, px):
    from vieweng.xq import _simplify_keep
    return run[_simplify_keep(run, 0.25 * px)].tolist()


def _arc_end(line, side):
    a = line['a0'] if side == 0 else line['a1']
    return line['c'][0] + line['r'] * math.cos(a), line['c'][1] + line['r'] * math.sin(a)


def _end(line, side):
    if line['kind'] == 'arc':
        return _arc_end(line, side)
    pts = line['pts']
    return tuple(pts[0] if side == 0 else pts[-1])


class _Hash(object):
    """Points binned in square cells of `cell`: the indices of points within one cell of a point. asked: the only places
    `near` will be called for; the points far from all of them (most of a view's samples) are then left out."""

    def __init__(self, pts, cell, asked=None):
        import numpy as np
        self.np = np
        self.cell = cell
        pts = np.asarray(pts, float).reshape(-1, 2)
        some = None if asked is None or not len(pts) else _by_places(pts, np.asarray(asked, float).reshape(-1, 2), cell)
        keys = np.floor((pts if some is None else pts[some]) / cell).astype(np.int64)
        order = np.lexsort((keys[:, 1], keys[:, 0]))
        k = keys[order]
        self.order = order if some is None else some[order]
        change = np.r_[True, (k[1:] != k[:-1]).any(axis=1)] if len(k) else np.zeros(0, bool)
        starts = np.nonzero(change)[0]
        ends = np.r_[starts[1:], len(k)]
        self.bins = {(int(k[s, 0]), int(k[s, 1])): (int(s), int(e)) for s, e in zip(starts, ends)}

    def near(self, p):
        np = self.np
        i, j = int(math.floor(p[0] / self.cell)), int(math.floor(p[1] / self.cell))
        found = [self.order[s:e] for di in (-1, 0, 1) for dj in (-1, 0, 1)
                 for s, e in [self.bins.get((i + di, j + dj), (0, 0))] if e > s]
        return np.concatenate(found) if found else np.zeros(0, dtype=np.int64)


HASH_GRID = 2048       # at most this many squares across when sorting out which points are near the places asked for


def _by_places(pts, places, cell):
    """Indices, in order, of every point within one cell of a place, and some a little further off."""
    import numpy as np
    lo = np.minimum(pts.min(axis=0), places.min(axis=0)) if len(places) else pts.min(axis=0)
    hi = np.maximum(pts.max(axis=0), places.max(axis=0)) if len(places) else pts.max(axis=0)
    square = max(2.0 * cell, float((hi - lo).max()) / HASH_GRID)     # a point one cell off is at most one square off
    marks = np.zeros(tuple(((hi - lo) / square).astype(int) + 3), dtype=bool)
    at = ((places - lo) / square).astype(int) + 1
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            marks[at[:, 0] + di, at[:, 1] + dj] = True
    own = ((pts - lo) / square).astype(int) + 1
    return np.nonzero(marks[own[:, 0], own[:, 1]])[0]


def _samples(line, step):
    from vieweng.xq import _line_samples
    return _line_samples(line, step)


def join_ends(lines, px, styles=STYLES):
    """lines with open ends of `styles` closed onto their neighbours and touching polylines joined (see module)."""
    import numpy as np
    if not lines or not px:
        return lines
    reach = JOIN_PX * px
    lines = list(lines)
    mine = [i for i, ln in enumerate(lines) if ln.get('style') in styles and ln.get('kind') in
            ('poly', 'arc', 'circle', 'ellipse') and 'thread' not in ln]
    for i in mine:
        if lines[i]['kind'] == 'poly':
            lines[i] = dict(lines[i], pts=[tuple(p) for p in lines[i]['pts']])
    is_open = {i for i in mine if lines[i]['kind'] in ('poly', 'arc') and not lines[i].get('closed')
               and (lines[i]['kind'] == 'arc' or len(lines[i]['pts']) >= 2)}
    if not is_open:
        return lines
    step = 0.5 * px
    samples, owner, along = [], [], []
    length = {}
    for i in mine:
        s = _samples(lines[i], step)
        if not len(s):
            continue
        d = np.r_[0.0, np.cumsum(np.hypot(*np.diff(s, axis=0).T))] if len(s) > 1 else np.zeros(1)
        length[i] = float(d[-1])
        samples.append(s)
        owner.append(np.full(len(s), i))
        along.append(d)
    if not samples:
        return lines
    samples = np.concatenate(samples)
    owner = np.concatenate(owner)
    along = np.concatenate(along)
    ends = [(i, side) for i in sorted(is_open) for side in (0, 1)]
    end_pts = np.array([_end(lines[i], side) for i, side in ends], float)
    side_hash = _Hash(samples, reach, asked=end_pts)     # an end is only looked up while it has not moved
    end_hash = _Hash(end_pts, reach)

    # 1. End meets end: closest pairs first, each end once.
    pairs = []
    for a, (i, side) in enumerate(ends):
        for b in end_hash.near(end_pts[a]):
            b = int(b)
            if b <= a:
                continue
            j, other = ends[b]
            if i == j and length.get(i, 0.0) <= 3 * reach:
                continue  # a short line's own two ends: not a loop
            d = float(np.hypot(*(end_pts[a] - end_pts[b])))
            if d <= reach:
                pairs.append((d, a, b))
    pairs.sort()
    done = set()
    for d, a, b in pairs:
        if a in done or b in done:
            continue
        (i, si), (j, sj) = ends[a], ends[b]
        li, lj = lines[i], lines[j]
        if li['kind'] == 'arc' and lj['kind'] == 'arc':
            continue  # two true curves: neither moves
        done.update((a, b))
        if d == 0.0:
            continue
        if li['kind'] == 'arc':
            _move_end(lj, sj, end_pts[a])
        elif lj['kind'] == 'arc':
            _move_end(li, si, end_pts[b])
        else:
            mid = (end_pts[a] + end_pts[b]) / 2.0
            _move_end(li, si, mid)
            _move_end(lj, sj, mid)

    # 1b. Two ends that touch nothing at all (a corner the depth test trimmed back) are bridged.
    def free(a):
        p = end_pts[a]
        near = side_hash.near(p)
        i, side = ends[a]
        if len(near):
            own = owner[near] == i
            if own.any():
                keep = ~own | ((along[near] > 2 * px) if side == 0 else (along[near] < length.get(i, 0.0) - 2 * px))
                near = near[keep]
        if not len(near):
            return True
        return float(np.hypot(samples[near, 0] - p[0], samples[near, 1] - p[1]).min()) > 0.5 * px

    loose = [a for a in range(len(ends)) if a not in done and free(a)]
    if loose:
        far = []
        loose_pts = end_pts[loose]
        for x, a in enumerate(loose):
            d = np.hypot(loose_pts[:, 0] - end_pts[a][0], loose_pts[:, 1] - end_pts[a][1])
            for y in np.nonzero((d <= BRIDGE_PX * px) & (np.arange(len(loose)) > x))[0]:
                b = loose[int(y)]
                if ends[a][0] == ends[b][0] and length.get(ends[a][0], 0.0) <= 3 * BRIDGE_PX * px:
                    continue
                far.append((float(d[y]), a, b))
        far.sort()
        for d, a, b in far:
            if a in done or b in done:
                continue
            (i, si), (j, sj) = ends[a], ends[b]
            if lines[i]['kind'] == 'arc' and lines[j]['kind'] == 'arc':
                continue
            done.update((a, b))
            if lines[i]['kind'] == 'poly':
                _extend(lines[i], si, end_pts[b])
            else:
                _extend(lines[j], sj, end_pts[a])

    # 2. A polyline end short of another line's side is extended onto it (a T: it ends there, it does not join).
    tees = set()
    end_index = {e: a for a, e in enumerate(ends)}
    loose_left = {a for a in loose if a not in done}
    for a, (i, side) in enumerate(ends):
        if a in done or lines[i]['kind'] != 'poly':
            continue
        p = np.asarray(_end(lines[i], side), float)
        near = side_hash.near(p)
        if not len(near):
            continue
        own = owner[near] == i
        if own.any():
            # the line's own samples near this end are not "another line"
            keep = ~own | ((along[near] > reach + 2 * px) if side == 0 else (along[near] < length[i] - reach - 2 * px))
            near = near[keep]
        if not len(near):
            continue
        dist = np.hypot(samples[near, 0] - p[0], samples[near, 1] - p[1])
        k = int(np.argmin(dist))
        if 0.5 * px < dist[k] <= reach:
            # A sharp tip: the line met lies along this one to a loose end of its own a little further on (the
            # cleanup took the stretch where the two run within a pixel or two). Run on to that end and close
            # the tip, rather than stopping on its side.
            j = int(owner[near[k]])
            tip = None
            for t in (0, 1):
                b = end_index.get((j, t))
                if b is not None and b in loose_left and b not in done:
                    to_end = along[near[k]] if t == 0 else length.get(j, 0.0) - along[near[k]]
                    if to_end <= TIP_PX * px:
                        tip = b
            if tip is not None:
                _extend(lines[i], side, end_pts[tip])
                done.update((a, tip))
                continue
            _extend(lines[i], side, samples[near[k]])
            done.add(a)
            tees.add((i, side))

    return _drop_specks(_merge_polys(lines, styles, tees), px, styles)


def sharp_corners(lines, px, styles=STYLES):
    """lines with each corner that the tracing cut off by about a pixel put back where its two straight sides meet
    (ADR-277). Left cut, the longer side stopped short: a 125.00 edge dimensioned by hand printed 124.99."""
    out = []
    for line in lines:
        if line.get('kind') == 'poly' and line.get('style') in styles and 'thread' not in line and len(line['pts']) > 3:
            pts = [tuple(p) for p in line['pts']]
            if line.get('closed'):
                ring = pts[:-1] if pts[0] == pts[-1] else pts
                k = max(range(len(ring)), key=lambda j: math.dist(ring[j - 1], ring[j]))
                mid = tuple((p + q) / 2.0 for p, q in zip(ring[k - 1], ring[k]))    # the seam: no corner is there
                pts = _uncut([mid] + ring[k:] + ring[:k] + [mid], px)[1:-1]
                pts.append(pts[0])
            else:
                pts = _uncut(pts, px)
            line = dict(line, pts=pts)
        out.append(line)
    return out


def _uncut(pts, px):
    out = list(pts)
    i = 1
    while i + 2 < len(out):
        a, b, c, d = out[i - 1:i + 3]
        cut = math.dist(b, c)
        if 0.0 < cut <= CUT_PX * px and min(math.dist(a, b), math.dist(c, d)) >= CUT_SIDES * cut:
            u, v = (b[0] - a[0], b[1] - a[1]), (d[0] - c[0], d[1] - c[1])
            det = u[0] * v[1] - u[1] * v[0]
            if det:
                k = ((c[0] - a[0]) * v[1] - (c[1] - a[1]) * v[0]) / det
                p = (a[0] + k * u[0], a[1] + k * u[1])
                if max(math.dist(p, b), math.dist(p, c)) <= CUT_PX * px:
                    out[i:i + 2] = [p]
        i += 1
    return out


def _drop_specks(lines, px, styles):
    """lines without open polylines under SPECK_PX whose two ends touch no other line (within half a pixel): once
    real gaps are closed, such a piece is a sliver beside a drawn line or a scrap of the depth test."""
    import numpy as np
    short = []
    for i, ln in enumerate(lines):
        if ln.get('style') in styles and ln.get('kind') == 'poly' and not ln.get('closed') and len(ln['pts']) >= 2 \
                and 'thread' not in ln:
            pts = np.asarray(ln['pts'], float)
            if float(np.hypot(*np.diff(pts, axis=0).T).sum()) < SPECK_PX * px:
                short.append(i)
    if not short:
        return lines
    mine = [i for i, ln in enumerate(lines) if ln.get('style') in styles]
    step = 0.5 * px
    parts = [(i, _samples(lines[i], step)) for i in mine]
    parts = [(i, s) for i, s in parts if len(s)]
    if not parts:
        return lines
    samples = np.concatenate([s for _i, s in parts])
    owner = np.concatenate([np.full(len(s), i) for i, s in parts])
    along = np.concatenate([np.r_[0.0, np.cumsum(np.hypot(*np.diff(s, axis=0).T))] for _i, s in parts])
    total = {i: float(np.hypot(*np.diff(s, axis=0).T).sum()) for i, s in parts}
    grid = _Hash(samples, 0.5 * px, asked=[_end(lines[i], side) for i in short for side in (0, 1)])
    gone = set()
    for i in short:
        size = float(np.hypot(*np.diff(np.asarray(lines[i]['pts'], float), axis=0).T).sum())
        touch = []
        for side in (0, 1):
            p = np.asarray(_end(lines[i], side), float)
            near = grid.near(p)
            near = near[(owner[near] != i) & np.isin(owner[near], list(gone), invert=True)]
            if len(near):
                dist = np.hypot(samples[near, 0] - p[0], samples[near, 1] - p[1])
                if float(dist.min()) <= 0.5 * px:
                    k = near[int(np.argmin(dist))]
                    touch.append((int(owner[k]), p, float(along[k])))
        if not touch:
            gone.add(i)
        elif len(touch) == 2 and touch[0][0] == touch[1][0] and _off_ends(lines[touch[0][0]], touch, px):
            # A staple: both ends on one line that runs on under it, close together along it. A rung across a
            # loop also has both ends on one (closed) line, but far apart along it.
            j = touch[0][0]
            gap = abs(touch[0][2] - touch[1][2])
            if lines[j].get('closed') or lines[j].get('kind') == 'circle':
                gap = min(gap, total.get(j, gap) - gap)
            if gap <= 1.5 * size:
                gone.add(i)
    return [ln for i, ln in enumerate(lines) if i not in gone]


def _off_ends(line, touch, px):
    """True when the touch points are away from the ends of `line` (it runs on past both)."""
    if line.get('kind') not in ('poly', 'arc') or line.get('closed'):
        return True
    ends = [_end(line, 0), _end(line, 1)]
    return all(math.hypot(p[0] - e[0], p[1] - e[1]) > 1.0 * px for _j, p, _a in touch for e in ends)


def _move_end(line, side, p):
    p = (float(p[0]), float(p[1]))
    if side == 0:
        line['pts'][0] = p
    else:
        line['pts'][-1] = p


def _extend(line, side, p):
    p = (float(p[0]), float(p[1]))
    if side == 0:
        line['pts'].insert(0, p)
    else:
        line['pts'].append(p)


def _key(p):
    return (round(float(p[0]), 9), round(float(p[1]), 9))


def _merge_polys(lines, styles, tees=()):
    """Open polylines of one style that share an end, where no other line ends, joined into one; a polyline whose
    two ends meet is closed. Ends in `tees` ((line, side), extended onto another line's side) meet that line in a T
    and are left out."""
    from collections import defaultdict
    at = defaultdict(list)   # node -> [(line index, side)]
    for i, ln in enumerate(lines):
        if ln.get('style') in styles and ln.get('kind') in ('poly', 'arc') and not ln.get('closed') \
                and 'thread' not in ln:
            if ln['kind'] == 'poly' and len(ln['pts']) < 2:
                continue
            for side in (0, 1):
                if (i, side) not in tees:
                    at[_key(_end(ln, side))].append((i, side))

    def joinable(i, side):
        """True when line i's end `side` meets exactly one other polyline end of its style, and nothing else."""
        if (i, side) in tees:
            return False
        here = at[_key(_end(lines[i], side))]
        style = lines[i]['style']
        return len(here) == 2 and all(lines[j]['kind'] == 'poly' and lines[j]['style'] == style for j, _s in here)

    used = set()
    merged = {}
    polys = [i for i, ln in enumerate(lines) if ln.get('style') in styles and ln.get('kind') == 'poly'
             and not ln.get('closed') and len(ln['pts']) >= 2 and 'thread' not in ln]

    def walk(i, side):
        """Points from line i entered at `side`, following joinable nodes."""
        pts = list(lines[i]['pts']) if side == 0 else list(reversed(lines[i]['pts']))
        used.add(i)
        exit_side = 1 - side
        while True:
            if not joinable(i, exit_side):
                break
            node = _key(_end(lines[i], exit_side))
            nxt = [(j, s) for j, s in at[node] if (j, s) != (i, exit_side)]
            if not nxt:
                break
            j, s = nxt[0]
            if j in used:
                break
            more = lines[j]['pts'] if s == 0 else list(reversed(lines[j]['pts']))
            pts.extend(more[1:])
            used.add(j)
            i, exit_side = j, 1 - s
        return pts

    for i in polys:
        if i in used:
            continue
        if joinable(i, 0) and joinable(i, 1):
            continue  # inside a chain or a loop: started from a chain end below
        side = 0 if not joinable(i, 0) else 1
        merged[i] = walk(i, side)
    for i in polys:  # what is left is loops of joinable nodes
        if i not in used:
            merged[i] = walk(i, 0)
    out = []
    for i, ln in enumerate(lines):
        if i in merged:
            pts = merged[i]
            closed = len(pts) > 3 and _key(pts[0]) == _key(pts[-1])
            out.append(dict(ln, pts=pts, closed=closed))
        elif i in used:
            continue
        else:
            out.append(ln)
    return out


def arc_goes_the_chain_way(arc, chain, tol):
    """True when every point of the chain lies inside the arc's sweep (within tol on the circle): a fitted arc that
    runs the long way round between the chain's ends is a wrong-way arc (ADR-116), even though its ends and radius
    match."""
    import numpy as np
    pts = np.asarray(chain, float)
    if len(pts) < 3:
        return True
    cx, cy = arc['c']
    r = max(float(arc['r']), 1e-12)
    a0, a1 = float(arc['a0']), float(arc['a1'])
    lo, span = (a0, a1 - a0) if a1 >= a0 else (a1, a0 - a1)
    if span >= 2.0 * math.pi - 1e-9:
        return True
    rel = (np.arctan2(pts[:, 1] - cy, pts[:, 0] - cx) - lo) % (2.0 * math.pi)
    slack = tol / r
    outside = (rel > span + slack) & (rel < 2.0 * math.pi - slack)
    return not bool(outside.any())
