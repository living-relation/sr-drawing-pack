"""Which sizes fix the angled flats of a bent part, and which are still missing (handbuilt-cad DRAWING-RULES 80; ADR-318).

`vieweng.angled` gives every place a size can go to as one equation in the unknowns: where each angled flat stands and how far its free
end reaches. An unknown is fixed when the sizes given say it, so a size is added only while one is open and none is there twice.
Plain Python: the drawing editor has no numpy.
"""
WEAK = 10.0         # a size that has to be multiplied by more than this to give the length does not fix it
SAME = 1e-3         # mm: places in line with each other
ORDER = ('meet', 'top', 'end')


def _solve(rows, want):
    """The smallest factors that add the rows up to `want`, or None. rows, want: {unknown: factor}."""
    ids = {v: i for i, v in enumerate(sorted({v for r in rows + [want] for v in r}))}
    n = len(ids)
    m = [[0.0] * (n + 1) for _ in ids]          # rows x their own transpose, and the answer beside it
    for r in rows:
        for a, p in r.items():
            for b, q in r.items():
                m[ids[a]][ids[b]] += p * q
    for v, q in want.items():
        m[ids[v]][n] = q
    done, scale = [], max([m[i][i] for i in range(n)] or [0.0])
    while True:
        left = [i for i in range(n) if i not in done]
        i = max(left, key=lambda i: m[i][i], default=None)
        if i is None or m[i][i] <= 1e-9 * scale:
            break
        done.append(i)
        for j in range(n):
            if j != i and m[j][i]:
                f = m[j][i] / m[i][i]
                m[j] = [x - f * y for x, y in zip(m[j], m[i])]
    z = {v: m[i][n] / m[i][i] if i in done else 0.0 for v, i in ids.items()}
    return [sum(q * z[v] for v, q in r.items()) for r in rows]


def _fixed(what, rows):
    """True when the rows give `what`: an unknown, or another row (a size that is one would repeat them)."""
    what = what if isinstance(what, dict) else {what: 1.0}
    if not rows:
        return False
    by = _solve(rows, what)
    left = dict(what)
    for f, r in zip(by, rows):
        for v, q in r.items():
            left[v] = left.get(v, 0.0) - f * q
    return max(abs(q) for q in left.values()) < 1e-4 and max(abs(f) for f in by) <= WEAK


def plan(eq, given, can=lambda q: True):
    """The points of `eq['pts']` that need a size, until every angled flat is fixed. given(axis, place): is that size on the sheets?
    can(point): can it be drawn?"""
    if not eq:
        return []
    pts, out = eq['pts'], []
    base = [{c: 1.0} for c in eq['square']] + eq['free'] + [q['row'] for q in pts if given(q['k'], q['x'])]     # a square flat has its own size
    rows = list(base)

    def inline(q):
        return [o['row'] for o in pts if o['k'] == q['k'] and abs(o['x'] - q['x']) < SAME]

    def has(q):
        return given(q['k'], q['x']) or any(o['k'] == q['k'] and abs(o['x'] - q['x']) < SAME for o in out)

    def add(q):
        out.append(q)
        rows.extend(inline(q))
    for e, c in eq['ends']:                         # a free end first: it is a real corner
        for _ in range(2):
            if _fixed(e, rows) and _fixed(c, rows):
                break
            own = [q for q in pts if q['kind'] == 'end' and e in q['row'] and not _fixed(q['row'], rows)]

            def rank(q):
                side = any(o is not q and o['kind'] == 'end' and o['p'] == q['p'] and has(o) for o in pts)      # the corner's other size is there
                more = rows + [q['row']]
                return not (_fixed(e, more) and _fixed(c, more)), not side, -abs(q['row'][e])
            hit = next((q for q in sorted(own, key=rank) if can(q)), None)
            if hit is None:
                break
            add(hit)
    while True:                                     # then the flats that bend on at both ends
        left = [c for c in eq['flats'] if not _fixed(c, rows)]
        own = [q for q in pts if left and q['kind'] in ('top', 'meet') and not _fixed(q['row'], rows)]
        own = [(not _fixed(c, rows + [q['row']]), q['kind'] == 'meet', -abs(q['row'][c]), i, q)
               for c in left for i, q in enumerate(own) if abs(q['row'].get(c, 0.0)) > 1e-6]
        hit = next((o[4] for o in sorted(own, key=lambda o: o[:4]) if can(o[4])), None)
        if hit is None:
            break
        add(hit)
    need = {v for pair in eq['ends'] for v in pair} | set(eq['flats'])
    for q in sorted(out, key=lambda q: ORDER.index(q['kind'])):         # a later one can make an earlier one a repeat
        less = base + [r for o in out if o is not q for r in inline(o)]
        if all(_fixed(v, less) for v in need):
            out.remove(q)
    return out
