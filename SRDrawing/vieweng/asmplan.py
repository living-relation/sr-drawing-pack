"""Find a likely install order from the STEP alone (ADR-085 step 2), with no AI and the same answer every time.

How it works, in short:
  - Every solid's surface is sampled and projected along X, Y and Z onto a grid. Each grid cell keeps, per solid, the
    nearest and farthest depth of that solid along the axis ("depth maps").
  - Two solids touch where their depths meet (or overlap) in a cell. The base part is the large one most others touch.
  - A part can come out along a direction when no other remaining part has material ahead of it in any of its inner
    cells (its outline is shrunk by one cell first). Directions tried: the three axes and the part's own large flat
    face normals (parts that mate on angled faces slide along those), both ways.
  - Screws, washers and nuts come out first, along their own axis (a screw toward its head); they are never tested,
    because a screw overlaps its tapped hole. Then the other parts come out in rounds, each in its best direction
    (away from the base). Installing is the reverse. Hardware joins the step of the part it holds.
  - The base part is the biggest one by volume (most contacts on a near tie).
The plan is plain data (`steps`), saved in the drawing file and editable there.
"""
import numpy as np

PLAN_VERSION = 1
MAX_CELLS = 900            # grid cells along the longest side of the assembly
MIN_CELL_MM = 0.4
BLOCK_CELLS = 2            # cells of material ahead before a part counts as blocked
MAX_SAMPLES = 2_000_000    # surface points; the grid cell grows on a big assembly to stay under it
MAX_DIRECTIONS = 12        # slanted directions kept (largest flat areas first), on top of the three axes
BLOCK_SHARE = 0.03         # share of a part's inner cells that may overlap others and still count as free
AWAY_MIN = 0.3             # a direction counts as 'away from the base' above this cosine


def assembly_plan(step, names=None, hardware=None):
    """The install plan for a STEP (dict, see `plan_from_mesh`), or None when its mesh cannot be tied to its solids."""
    from .owners import _owned_mesh
    from .xq import _hash, _mesh, _solid_list, _solids, load_shape, name_is_fastener
    shape, _s, _f, step_names = load_shape(step, _hash(step))
    shape = _solids(shape)
    solids = _solid_list(shape)
    if len(solids) < 2:
        return None
    tris, owner = _owned_mesh(shape, solids, _mesh)
    if tris is None:
        return None
    lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0)
    deflection = max(float(np.linalg.norm(hi - lo)) / 400.0, 1e-3)      # as owners._owned_mesh meshes it
    names = list(names or step_names or [])
    names += [''] * max(0, len(solids) - len(names))
    if hardware is None:
        hardware = [name_is_fastener(n) for n in names]
    axes = {i: a for i, a in ((i, _turned_axis(solids[i])) for i in range(len(solids)) if hardware[i]) if a is not None}
    return plan_from_mesh(tris, owner, names[:len(solids)], hardware, tol=2.2 * deflection, axes=axes)


def _turned_axis(solid):
    """The axis of a screw, nut or washer from its first cylinder or cone face, or None."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast
    explorer = TopExp_Explorer(solid, TopAbs_FACE)
    while explorer.More():
        try:
            surface = BRepAdaptor_Surface(_cast(TopoDS, 'Face')(explorer.Current()))
            kind = surface.GetType()
            axis = surface.Cylinder().Axis() if kind == GeomAbs_Cylinder else (
                surface.Cone().Axis() if kind == GeomAbs_Cone else None)
            if axis is not None:
                d = axis.Direction()
                return np.array([d.X(), d.Y(), d.Z()])
        except Exception:
            pass
        explorer.Next()
    return None


def plan_from_mesh(tris, owner, names, hardware=None, cell=None, tol=0.0, axes=None):
    """tris (n, 3, 3) mm, owner (n,) solid index, names per solid, hardware (bool per solid). tol: how far mating
    faces may overlap in the mesh (about twice the mesh deflection). axes: {hardware index: its exact axis}.

    Returns {'version', 'base', 'base_name', 'steps': [{'no', 'title', 'note', 'parts': [{'index', 'name', 'dir',
    'dist'}]}], 'contacts': [[a, b], ...], 'flags': [text, ...], 'cell'}."""
    count = len(names)
    hardware = np.asarray(list(hardware or [False] * count), bool)
    pts = tris.reshape(-1, 3)
    lo, hi = pts.min(0), pts.max(0)
    if cell is None:
        area = float(np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1).sum() / 2)
        cell = max(MIN_CELL_MM, float((hi - lo).max()) / MAX_CELLS, (area / MAX_SAMPLES) ** 0.5)
    samples = _surface_samples(tris, owner, cell)
    axes_list = [tuple(float(x) for x in v) for v in np.eye(3)]
    maps = {d: _dir_map(samples, np.array(d), cell) for d in axes_list}
    present = np.zeros(count, bool)
    present[np.unique(owner)] = True
    contacts = _contacts(list(maps.values()), count, tol=cell * 0.6 + 0.05 + tol)
    volume = _volumes(tris, owner, count)
    centre = _centres(tris, owner, count)
    base = _base_part(contacts, volume, present, hardware)
    eps = max(cell * 0.3 + 0.05, tol)
    normals = _face_normals(tris, owner, count)
    keep = _top_directions(normals, hardware, MAX_DIRECTIONS)
    normals = [[d for d in n if d in keep] for n in normals]
    for d in keep - set(maps):
        maps[d] = _dir_map(samples, np.array(d), cell)
    flags = []
    rounds = []
    first = [(int(i), _hardware_axis(tris, owner, i, centre[base], (axes or {}).get(int(i))))
             for i in np.nonzero(present & hardware)[0]]
    if first:
        rounds.append(first)
    # a part held by screws usually comes off along those screws
    for i, (d, _sign) in first:
        if d not in maps:
            maps[d] = _dir_map(samples, np.array(d), cell)
        for a, b in contacts:
            other = b if a == i else a if b == i else None
            if other is not None and not hardware[other] and d not in normals[other]:
                normals[other].append(d)
    alive = present & ~hardware
    inner = {}
    while alive.sum() > 1:
        blocked = {d: _blocked_all(m, alive, count, eps) for d, m in maps.items()}
        if not inner:
            inner.update({d: np.bincount(m['own'][m['inner']], minlength=count) for d, m in maps.items()})
        out = []
        for index in np.nonzero(alive)[0]:
            if index == base:
                continue
            free = _free(blocked, inner, index, axes_list + normals[index])
            if free:
                best = _best_direction(free, centre[index] - centre[base])
                out.append((int(index), best, _away(best, centre[index] - centre[base])))
        # take only the parts that come straight off, away from the base, while there are any, so stacked parts
        # come off top first instead of all sliding out sideways at once
        if any(a >= AWAY_MIN for _i, _d, a in out):
            out = [o for o in out if o[2] >= AWAY_MIN]
        out = [(i, d) for i, d, _a in out]
        if not out:
            # Nothing comes out cleanly (a press fit, a captured part, a loose wire): take the least blocked parts,
            # up to a tenth of what is left, and say so.
            for index, direction in _least_blocked(blocked, inner, alive, base, axes_list, normals):
                flags.append('%s: no clear way out; placed by guess' % (names[index] or 'part %d' % index))
                out.append((index, direction))
        rounds.append(out)
        for index, _d in out:
            alive[index] = False
    steps = _install_steps(rounds, contacts, hardware, names, maps, base, eps)
    return {'version': PLAN_VERSION, 'base': int(base), 'base_name': names[base], 'steps': steps,
            'contacts': sorted([int(a), int(b)] for a, b in contacts), 'flags': flags, 'cell': cell}


def _top_directions(normals, hardware, limit):
    """The slanted directions used by the most parts (ties: first seen), at most `limit`."""
    count = {}
    for i, ds in enumerate(normals):
        if not hardware[i]:
            for d in ds:
                count[d] = count.get(d, 0) + 1
    return set(sorted(count, key=lambda d: -count[d])[:limit])


def _frame(d):
    """Two unit vectors square to d."""
    d = np.asarray(d, float)
    a = np.array([1.0, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = np.cross(d, a)
    e1 /= np.linalg.norm(e1)
    return e1, np.cross(d, e1)


def _dir_map(samples, d, cell):
    """Depth map along unit direction d: per (solid, cell) the nearest and farthest depth, sorted by cell then solid."""
    pts, own = samples
    e1, e2 = _frame(d)
    u, v, w = pts @ e1, pts @ e2, pts @ d
    nx = int(np.floor(np.ptp(u) / cell)) + 1
    ny = int(np.floor(np.ptp(v) / cell)) + 1
    ix = np.clip(((u - u.min()) / cell).astype(np.int64), 0, nx - 1)
    iy = np.clip(((v - v.min()) / cell).astype(np.int64), 0, ny - 1)
    n_own = int(own.max()) + 1
    key = (ix * ny + iy) * n_own + own
    order = np.argsort(key, kind='stable')
    key, depth = key[order], w[order]
    starts = np.r_[0, np.nonzero(np.diff(key))[0] + 1]
    k = key[starts]
    m = {'own': (k % n_own).astype(np.int32), 'pix': k // n_own, 'near': np.minimum.reduceat(depth, starts),
         'far': np.maximum.reduceat(depth, starts), 'nx': nx, 'ny': ny}
    m['inner'] = _inner(m, None)
    return m


def _surface_samples(tris, owner, cell):
    """Points on every triangle about one cell apart, with their solid index: points along each edge (so long thin
    triangles still cover their whole length) and inside, as many as the area needs, in a fixed sequence (the same
    points every run)."""
    out_p, out_o = [], []
    for k in range(3):
        a, b = tris[:, k], tris[:, (k + 1) % 3]
        m = np.maximum(1, np.ceil(np.linalg.norm(b - a, axis=1) / cell).astype(np.int64))
        idx = np.repeat(np.arange(len(tris)), m)
        j = np.arange(len(idx)) - np.repeat(np.cumsum(m) - m, m)
        t = (j / np.repeat(m, m))[:, None]
        out_p.append(a[idx] * (1 - t) + b[idx] * t)
        out_o.append(owner[idx])
    area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2.0
    n = np.floor(area / (cell * cell)).astype(np.int64)
    if n.sum():
        idx = np.repeat(np.arange(len(tris)), n)
        j = np.arange(len(idx)) - np.repeat(np.cumsum(n) - n, n) + 1
        r1 = (j * 0.7548776662466927) % 1.0          # R2 low-discrepancy sequence
        r2 = (j * 0.5698402909980532) % 1.0
        s1 = np.sqrt(r1)[:, None]
        t = tris[idx]
        out_p.append(t[:, 0] * (1 - s1) + t[:, 1] * (s1 * (1 - r2[:, None])) + t[:, 2] * (s1 * r2[:, None]))
        out_o.append(owner[idx])
    return np.concatenate(out_p).astype(np.float32), np.concatenate(out_o).astype(np.int32)


def _contacts(maps, count, tol):
    """Pairs of solids whose depths meet or overlap in at least two cells along any axis."""
    hits = {}
    for m in maps:
        own, pix, near, far = m['own'], m['pix'], m['near'], m['far']
        for d in range(1, 64):
            if d >= len(pix):
                break
            same = pix[d:] == pix[:-d]
            if not same.any():
                break
            i = np.nonzero(same)[0]
            j = i + d
            touch = (near[j] <= far[i] + tol) & (near[i] <= far[j] + tol)
            for a, b in zip(own[i[touch]], own[j[touch]]):
                key = (int(min(a, b)), int(max(a, b)))
                hits[key] = hits.get(key, 0) + 1
    return {k for k, v in hits.items() if v >= 2}


def _volumes(tris, owner, count):
    """Each closed solid's volume from its mesh (divergence theorem)."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    v = np.einsum('ij,ij->i', a, np.cross(b, c)) / 6.0
    return np.abs(np.bincount(owner, weights=v, minlength=count))


def _face_normals(tris, owner, count, keep=3, share=0.12):
    """Per solid: up to `keep` unit normals of its largest flat areas (each holding at least `share` of its area),
    as tuples with the first non-zero part positive (both ways are tried). Axis-like normals are left out."""
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = np.linalg.norm(n, axis=1) / 2.0
    unit = n / np.maximum(2.0 * area, 1e-12)[:, None]
    flip = (unit[:, 0] < -1e-9) | ((np.abs(unit[:, 0]) <= 1e-9) & (unit[:, 1] < -1e-9)) | \
        ((np.abs(unit[:, 0]) <= 1e-9) & (np.abs(unit[:, 1]) <= 1e-9) & (unit[:, 2] < 0))
    unit[flip] *= -1
    q = np.round(unit, 2)
    out = [[] for _ in range(count)]
    total = np.bincount(owner, weights=area, minlength=count)
    for i in range(count):
        sel = owner == i
        if not sel.any():
            continue
        keys, inv = np.unique(q[sel], axis=0, return_inverse=True)
        sums = np.bincount(inv.ravel(), weights=area[sel], minlength=len(keys))
        for j in np.argsort(-sums)[:keep]:
            if sums[j] < share * total[i]:
                break
            d = keys[j] / np.linalg.norm(keys[j])
            if np.max(np.abs(d)) > 0.999:
                continue
            out[i].append(tuple(np.round(d, 3)))
    return out


def _hardware_axis(tris, owner, index, base_centre, exact=None):
    """(direction, sign) out of its hole for a screw, washer or nut: a screw along its length toward its head (the
    wider end); a washer or nut along its thin axis, away from the base."""
    p = tris[owner == index].reshape(-1, 3)
    c = p.mean(0)
    w, vecs = np.linalg.eigh(np.cov((p - c).T))
    ext = [np.ptp((p - c) @ vecs[:, k]) for k in range(3)]
    order = np.argsort(ext)
    long_axis, thin_axis = vecs[:, order[2]], vecs[:, order[0]]
    if exact is not None:
        t = (p - c) @ exact
        long_axis = thin_axis = exact / np.linalg.norm(exact)
        if np.ptp(t) > 1.2 * min(ext):
            ext = [np.ptp(t), 0, 0]
            order = [1, 2, 0]
    if ext[order[2]] > 1.2 * ext[order[1]]:
        axis = long_axis
        t = (p - c) @ axis
        r = np.linalg.norm((p - c) - np.outer(t, axis), axis=1)
        top = r[t > t.max() - 0.2 * np.ptp(t)].max()
        bottom = r[t < t.min() + 0.2 * np.ptp(t)].max()
        sign = 1.0 if top >= bottom else -1.0
    else:
        axis = thin_axis
        sign = 1.0 if float(np.dot(c - base_centre, axis)) >= 0 else -1.0
    return _canon(axis * sign)


def _canon(v):
    """(unit direction tuple with the first non-zero part positive, sign) for a vector."""
    v = np.asarray(v, float)
    v = v / np.linalg.norm(v)
    k = int(np.argmax(np.abs(v) > 1e-9))
    sign = 1 if v[k] > 0 else -1
    d = tuple(np.round(v * sign, 3))
    if max(abs(x) for x in d) > 0.999:
        d = tuple(float(round(x)) for x in d)
    return d, sign


def _centres(tris, owner, count):
    c = np.zeros((count, 3))
    n = np.bincount(owner, minlength=count).astype(float)
    mid = tris.mean(axis=1)
    for k in range(3):
        c[:, k] = np.bincount(owner, weights=mid[:, k], minlength=count) / np.maximum(n, 1)
    return c


def _base_part(contacts, volume, present, hardware):
    """The biggest part by volume; among parts within 10 % of it, the one with the most contacts."""
    degree = np.zeros(len(volume), int)
    for a, b in contacts:
        degree[a] += 1
        degree[b] += 1
    ok = present & ~np.asarray(hardware, bool)
    if not ok.any():
        ok = present
    big = ok & (volume >= 0.9 * volume[ok].max())
    return int(max(np.nonzero(big)[0], key=lambda i: (degree[i], volume[i])))


def _inner(m, who):
    """Mask of entries whose cell's four neighbours also belong to the same solid (outline shrunk by one cell)."""
    ny = m['ny']
    n_own = int(m['own'].max()) + 1
    key = m['pix'] * n_own + m['own']
    ok = np.ones(len(key), bool)
    for dp in (ny, -ny, 1, -1):
        ok &= np.isin(key + dp * n_own, key, assume_unique=False)
    return ok


def _blocked_all(m, alive, count, eps):
    """(count, 2) inner cells of each alive solid with other alive material ahead of it, along +d and -d."""
    live = alive[m['own']]
    own, pix, near, far, inner = m['own'][live], m['pix'][live], m['near'][live], m['far'][live], m['inner'][live]
    out = np.zeros((count, 2), int)
    for col, sign in enumerate((1, -1)):
        val = far if sign > 0 else -near
        top1, own1, top2 = _top_two(pix, own, val)
        mine = near if sign > 0 else -far
        other = np.where(own1 == own, top2, top1)
        hit = inner & (other > mine + eps)
        out[:, col] = np.bincount(own[hit], minlength=count)
    return out


def _top_two(pix, own, val):
    """Per entry: the largest val in its cell, the owner of it, and the second largest (-inf when none)."""
    order = np.lexsort((-val, pix))
    p, v, o = pix[order], val[order], own[order]
    first = np.r_[True, p[1:] != p[:-1]]
    gid = np.cumsum(first) - 1
    starts = np.nonzero(first)[0]
    t1 = v[starts]
    o1 = o[starts]
    second = starts + 1
    has2 = np.r_[second[:-1] < starts[1:], second[-1] < len(p)] if len(starts) else np.zeros(0, bool)
    t2 = np.where(has2, v[np.minimum(second, len(p) - 1)], -np.inf)
    back = np.empty_like(order)
    back[order] = np.arange(len(order))
    g = gid[back]
    return t1[g], o1[g], t2[g]


def _free(blocked, inner, index, dirs):
    """[(direction, sign)] the part can come out along, from this round's blocked counts. A few blocked cells
    (a share of its outline, BLOCK_SHARE) are allowed: modelled press fits, inserts and touching wires overlap."""
    out = []
    for d in dict.fromkeys(dirs):
        limit = max(BLOCK_CELLS, BLOCK_SHARE * inner[d][index])
        out += [(d, sign) for col, sign in enumerate((1, -1)) if blocked[d][index, col] < limit]
    return out


def _least_blocked(blocked, inner, alive, base, axes, normals):
    """[(part, direction)] the least blocked parts (by share of their outline), up to a tenth of those left."""
    best = []
    for index in np.nonzero(alive)[0]:
        if index == base:
            continue
        cand = []
        for d in dict.fromkeys(axes + normals[index]):
            for col, sign in enumerate((1, -1)):
                cand.append((blocked[d][index, col] / max(1, inner[d][index]), (d, sign)))
        share, direction = min(cand, key=lambda c: c[0])
        best.append((share, int(index), direction))
    best.sort(key=lambda b: (b[0], b[1]))
    take = max(1, len(best) // 10)
    return [(i, d) for _s, i, d in best[:take]]


def _best_direction(free, away):
    """The free direction most along `away` (base to part); an axis, then +Z, on a tie."""
    def score(ds):
        d, sign = ds
        v = sign * np.array(d)
        return (round(float(v @ away) / (np.linalg.norm(away) + 1e-9), 2), max(abs(x) for x in d) > 0.999, v[2] > 0.5)
    return max(free, key=score)


def _away(direction, away):
    d, sign = direction
    return float(sign * np.array(d) @ away) / (np.linalg.norm(away) + 1e-9)


def _vector(direction):
    d, sign = direction
    return [round(float(sign * x), 3) + 0.0 for x in d]


def _install_steps(rounds, contacts, hardware, names, maps, base, eps):
    """Install order = removal rounds reversed. Hardware joins the step of the part it holds."""
    neighbours = {}
    for a, b in contacts:
        neighbours.setdefault(a, set()).add(b)
        neighbours.setdefault(b, set()).add(a)
    order = _connected_order(list(reversed(rounds)), neighbours, hardware, base)
    step_of = {base: -1}
    direction = {}
    for k, r in enumerate(order):
        for index, d in r:
            step_of[index] = k
            direction[index] = d
    held = {i: _held_part(i, neighbours, hardware, step_of) for i in step_of if i != base and hardware[i]}
    final = {}
    for index, k in step_of.items():
        if index == base:
            continue
        h = held.get(index)
        final[index] = step_of[h] if h is not None and step_of.get(h, -1) >= 0 else k
    steps = []
    installed = {base}
    for n, k in enumerate(sorted(set(final.values()))):
        members = sorted(i for i, f in final.items() if f == k)
        main = [i for i in members if not hardware[i]]
        parts = []
        for i in main:
            dist = _clearance(maps, i, direction[i], installed, eps) + _gap(maps, i, direction[i])
            parts.append({'index': i, 'name': names[i], 'dir': _vector(direction[i]), 'dist': round(dist, 1)})
        moved = {p['index']: p for p in parts}
        for i in [i for i in members if hardware[i]]:
            h = held.get(i)
            dist = _clearance(maps, i, direction[i], installed | set(main), eps) + _gap(maps, i, direction[i])
            if h in moved:
                dist += max(0.0, float(np.dot(moved[h]['dir'], _vector(direction[i])))) * moved[h]['dist']
            parts.append({'index': i, 'name': names[i], 'dir': _vector(direction[i]), 'dist': round(dist, 1),
                          'holds': int(h) if h is not None else None})
        installed |= set(members)
        title, note = _words(parts, names, hardware)
        steps.append({'no': n + 1, 'title': title, 'note': note, 'parts': parts})
    return steps


def _connected_order(order, neighbours, hardware, base):
    """Install steps where every new part touches something already in place (or a part in the same step that
    does): a part that would float is moved to a later step.
    Hardware is placed later by the part it holds; then independent steps are joined (_compact)."""
    pending = []
    out = []
    installed = {base}
    for step in order + [[]]:
        group = pending + [(i, d) for i, d in step if not hardware[i]]
        hard = [(i, d) for i, d in step if hardware[i]]
        ready, pending = [], []
        changed = True
        while changed:
            changed = False
            for item in group:
                if item in ready or item in pending:
                    continue
                if neighbours.get(item[0], set()) & (installed | {i for i, _d in ready}):
                    ready.append(item)
                    changed = True
        pending = [item for item in group if item not in ready]
        if ready or hard:
            out.append(ready + hard)
        installed |= {i for i, _d in ready}
    if pending:
        out.append(pending)
    return _compact(out, neighbours, hardware, base)


def _compact(steps, neighbours, hardware, base):
    """Fewer steps: a step joins the one before it when none of its parts touch that step's parts and each already
    touches what was in place before it (so the two could go in together, in either order)."""
    joined = []
    before = [{base}]          # installed before each joined step
    for step in steps:
        mains = [i for i, _d in step if not hardware[i]]
        if joined and mains:
            k = len(joined) - 1
            prev = {i for i, _d in joined[k]}
            touches_prev = any(neighbours.get(i, set()) & prev for i in mains)
            supported = all(neighbours.get(i, set()) & before[k] for i in mains)
            if not touches_prev and supported:
                joined[k] = joined[k] + step
                continue
        installed = before[-1] | ({i for i, _d in joined[-1]} if joined else set())
        joined.append(list(step))
        before.append(installed)
    return joined


def _held_part(index, neighbours, hardware, step_of):
    """The part a screw, washer or nut holds: the touching non-hardware part installed last (through other
    hardware when it touches only hardware, such as a nut on a bolt)."""
    seen, queue = {index}, [index]
    found = []
    while queue:
        cur = queue.pop(0)
        for n in neighbours.get(cur, ()):
            if n in seen:
                continue
            seen.add(n)
            if hardware[n]:
                queue.append(n)
            else:
                found.append(n)
        if found:
            break
    if not found:
        return None
    return max(found, key=lambda n: (step_of.get(n, -1), -n))


def _extent(m, index):
    sel = m['own'] == index
    if not sel.any():
        return 0.0, 0.0
    return float(m['near'][sel].min()), float(m['far'][sel].max())


def _clearance(maps, index, direction, installed, eps):
    """How far the part must move along its direction to clear everything already in place ahead of it."""
    m = maps.get(direction[0])
    if m is None:
        return 0.0
    sign = direction[1]
    own, pix = m['own'], m['pix']
    cells = np.unique(pix[own == index])
    others = np.isin(own, list(installed)) & np.isin(pix, cells)
    if not others.any():
        return 0.0
    near, far = _extent(m, index)
    if sign > 0:
        ahead = m['far'][others]
        ahead = ahead[ahead > near + eps]
        return float(ahead.max() - near) if len(ahead) else 0.0
    ahead = m['near'][others]
    ahead = ahead[ahead < far - eps]
    return float(far - ahead.min()) if len(ahead) else 0.0


def _gap(maps, index, direction):
    m = maps.get(direction[0])
    if m is None:
        return 8.0
    near, far = _extent(m, index)
    return max(8.0, 0.5 * (far - near))


def _words(parts, names, hardware):
    """Step title and one-line note made from the plan."""
    main = [p for p in parts if not hardware[p['index']]]
    hard = [p for p in parts if hardware[p['index']]]
    if len(main) == 1:
        title = 'INSTALL %s' % (_clean(main[0]['name']) or 'PART').upper()
    elif main:
        title = 'INSTALL %d PARTS' % len(main)
    else:
        title = 'INSTALL HARDWARE'
    groups = {}
    for p in hard:
        groups.setdefault(_clean(p['name']) or 'fastener', []).append(p)
    notes = []
    for name, ps in groups.items():
        held = {p.get('holds') for p in ps} - {None}
        into = ' to %s' % _clean(names[held.pop()]) if len(held) == 1 else ''
        notes.append('Install %d x %s%s' % (len(ps), name, into))
    return title, '; '.join(notes)


def _clean(name):
    import re
    text = re.sub(r'\s*\(\d+\)$', '', (name or '').strip())
    text = re.sub(r':\d+$', '', text)
    return text
