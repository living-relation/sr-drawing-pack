"""Hole features of a model, for the smart dimension tool (ADR-135, Daniel 2026-12-12).

Extends the hole finder of the auto layout (`vieweng.holes`, ADR-121) with the model's modeled threads
(`vieweng.xq._find_threads`): every hole of every solid with its axis, entry centre, size, through or blind depth,
counterbore, far-side counterbore, countersink and, when the model has a modeled thread on that axis, the thread
(major diameter, pitch, length). A tapped hole whose bore is all thread (no plain cylinder) is found from its thread.
Threads are never guessed (DRAWING-RULES 21a): a hole with no modeled thread prints its drilled size, unless Fusion says
it is tapped (`sheet2d.tapped`, ADR-172).

The answer is plain JSON (model millimetres), cached by the STEP's fingerprint, so the editor asks once per model.
Needs OCP; sheet2d.features turns it into notes on a view.
"""
import math

_CACHE = {}


def _thread_records(shape):
    import numpy as np
    from .xq import _find_threads
    out = []
    for origin, axis, r0, r1, z0, z1, internal, pitch, ends in _find_threads(shape):
        a = np.asarray(axis, float)
        o = np.asarray(origin, float)
        out.append({'origin': [float(x) for x in o + z0 * a], 'axis': [float(x) for x in a],
                    'length': float(z1 - z0), 'r0': float(r0), 'r1': float(r1), 'pitch': float(pitch or 0.0),
                    'internal': bool(internal), 'ends': [bool(e) for e in ends]})
    return out


def _coaxial(hole_base, hole_d, thread, tol=0.1):
    a = thread['axis']
    if abs(abs(sum(a[i] * hole_d[i] for i in range(3))) - 1.0) > 1e-3:
        return False
    rel = [thread['origin'][i] - hole_base[i] for i in range(3)]
    along = sum(rel[i] * hole_d[i] for i in range(3))
    off = math.sqrt(max(0.0, sum((rel[i] - along * hole_d[i]) ** 2 for i in range(3))))
    return off < max(tol, 0.05 * thread['r1'])


def _beside(h, th):
    """True when the thread lies along this hole, not in one that is cut toward it from the other side."""
    a = sum((th['origin'][i] - h['base'][i]) * h['d'][i] for i in range(3))
    b = a + th['length'] * sum(th['axis'][i] * h['d'][i] for i in range(3))
    return min(max(a, b), h['hi']) - max(min(a, b), h['lo']) > -th['pitch']


SLOPE_SOLIDS = 50           # a part or a weldment; the edges of a big assembly are not looked at one by one
FLAT_MAX_MM = 13.0          # 1/2 in and thinner: past that a flat part is more likely machined or sawn


def flat_thickness(solids):
    """The thickness (mm) of a part cut from sheet: one solid between two parallel planes, every other face square to
    them (no pocket, bend, chamfer or countersink), up to 13 mm thick and at least 4 times as wide; else None (ADR-162)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepGProp import BRepGProp
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_SurfaceOfExtrusion
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast
    if len(solids) != 1:
        return None
    planes, sides = [], []
    walk = TopExp_Explorer(solids[0], TopAbs_FACE)
    while walk.More():
        face = _cast(TopoDS, 'Face')(walk.Current())
        walk.Next()
        surf = BRepAdaptor_Surface(face)
        kind = surf.GetType()
        if kind == GeomAbs_Plane:
            pln = surf.Plane()
            props = GProp_GProps()
            BRepGProp.SurfaceProperties_s(face, props)
            planes.append((props.Mass(), pln.Axis().Direction(), pln.Location()))
        elif kind == GeomAbs_Cylinder:
            sides.append(surf.Cylinder().Axis().Direction())
        elif kind == GeomAbs_SurfaceOfExtrusion:
            sides.append(surf.Direction())
        else:
            return None
    if not planes:
        return None
    _area, axis, base = max(planes, key=lambda p: p[0])
    levels = []
    for _a, d, at in planes:
        lean = abs(d.Dot(axis))
        if lean > 1 - 1e-6:
            z = sum((at.Coord(i) - base.Coord(i)) * axis.Coord(i) for i in (1, 2, 3))
            if not any(abs(z - other) < 1e-3 for other in levels):
                levels.append(z)
        elif lean > 1e-6:
            return None
    if len(levels) != 2 or any(abs(d.Dot(axis)) < 1 - 1e-6 for d in sides):
        return None
    thick = abs(levels[0] - levels[1])
    box = Bnd_Box()
    BRepBndLib.Add_s(solids[0], box)
    lo, hi = box.CornerMin(), box.CornerMax()
    width = sorted(hi.Coord(i) - lo.Coord(i) for i in (1, 2, 3))[1]
    return round(thick, 4) if thick <= FLAT_MAX_MM and width >= 4 * thick else None


def _joined(lists):
    """Rows [radius, inside, count] of several solids as one list, equal ones added up."""
    count = {}
    for rows in lists:
        for r, inside, n in rows:
            count[(r, inside)] = count.get((r, inside), 0) + n
    return [[r, inside, n] for (r, inside), n in sorted(count.items())]


def model_features(step, sha=None):
    """{'holes': [...], 'bores': [both ends of each hole's bore], 'threads': [...], 'flat': sheet thickness or None,
    'tilted': how many holes run along no X, Y or Z axis, 'tilted_radii': [[radius, inside, count]] of the rounded corners
    that do (`holes.tilted_radii`)} for a STEP (model mm). Each hole: axis ('X'|'Y'|'Z' or None), dir, center (entry centre), dia, through, depth (None when through), steps (`holes.steps`: each
    counterbore and countersink with the end of dir it is cut from), rmax (outer radius at the entry), thread {major, pitch,
    length, through} or None. A hole along no axis also has rims, square and face, and nodepth when its depth differs round the rim (`holes.analyze`). 'unread': [[axis, what, why, count]], what was found in a hole and no callout gives (ADR-280). 'slopes': `holes.slopes` of a part or weldment, None for a big assembly."""
    from .holes import NOT_SQUARE, _fmt, analyze, callout, lone_cones, slopes, tilted_radii
    from .xq import _hash, _solid_list, _solids, load_shape
    sha = sha or _hash(step)
    if sha in _CACHE:
        return _CACHE[sha]
    shape, _s, _f, _names = load_shape(step, sha)
    solids = _solid_list(_solids(shape)) or [shape]
    threads = _thread_records(_solids(shape))
    holes, bores, unread = [], [], []
    used = set()
    for solid in solids:
        for h in analyze(solid) + analyze(solid, tilted=True):
            c = callout(h)
            rec = {'axis': h['axis'], 'dir': list(h['d']), 'center': [float(x) for x in c['center']],
                   'dia': float(2 * c['r0']), 'through': bool(h['through']),
                   'depth': None if h['through'] else float(c['depth']), 'rmax': float(c['rmax']),
                   'steps': c['steps'], 'thread': None}
            if not h['through']:
                rec['open'] = 1 if h['open_hi'] else -1         # the end of dir a blind hole is cut from
            if h['axis'] is None:
                rec['rims'] = [e and {k: [float(v) for v in e[k]] for k in ('c', 'x', 'y')} for e in h['rims']]
                rec['face'] = h.get('face') or [None, None]
                rec['square'] = all(sq for sq, open_ in zip(h['square'], (h['open_lo'], h['open_hi'])) if open_)
            missed = c['unread']
            if h['axis'] is None and not rec['square']:     # no number that is only right on one side of the rim (ADR-305)
                off = [s for s in c['steps'] if not h['square'][1 if s['hi'] else 0]]
                rec['steps'] = [s for s in c['steps'] if s not in off]
                missed = missed + [('\u2300%s %s' % (_fmt(s['dia'], 2), 'counterbore' if s['kind'] == 'cbore' else 'X %d\u00b0 countersink' % s['value']), NOT_SQUARE)
                                   for s in off]
                if not h['through'] and not h['square'][1 if h['open_hi'] else 0]:
                    rec['nodepth'] = True
                    missed.append(('depth', NOT_SQUARE))
            for i, th in enumerate(threads):
                if th['internal'] and i not in used and _coaxial(h['base'], h['d'], th) and _beside(h, th):
                    used.add(i)
                    rec['thread'] = _thread_of(th)
                    if not h['through']:
                        rec['thread']['through'] = False       # a thin floor past the thread's end
                    # the crest of Fusion's cut thread is a cylinder too, and its run-out a cone
                    rec['steps'] = [s for s in rec['steps'] if s['kind'] != 'cbore' or abs(s['dia'] - 2 * th['r1']) >= 0.1
                                    or abs(s['value'] - th['length']) >= 0.1 + th['pitch']]
                    missed = [m for m in missed if m[0] == 'depth' or float(_numbers(m[0])[0]) > 2 * th['r1'] + 0.2]
                    deep = _thread_start(h, th, rec['steps'])
                    if deep > 1.5 * th['pitch']:
                        missed = missed + [('start of the thread', 'it is %s mm below the face: check the model' % _fmt(deep, 1))]
                    break
            unread += [(h['axis'], '%s in the \u2300%s hole' % (what, _fmt(2 * c['r0'], 2)), why) for what, why in missed]
            holes.append(rec)
            ends = h['segs'][min(h['segs'])]
            bores.append([[float(h['base'][k] + t * h['d'][k]) for k in range(3)] for t in ends])
        unread += [(axis, '\u2300%s X %s\u00b0 cone' % (_fmt(2 * max(c['r0'], c['r1']), 1), _fmt(c['angle'], 0)), 'it has no straight bore')
                   for axis, c in lone_cones(solid) + lone_cones(solid, tilted=True)]
    for i, th in enumerate(threads):
        if i in used or not th['internal']:
            continue
        # A tapped hole that is all thread: no plain bore for the hole finder.
        a = th['axis']
        o = th['origin']
        ends = th['ends']
        top = [o[k] + th['length'] * a[k] for k in range(3)]
        entry = o if ends[1] else top  # the open end (the far end stops in material)
        holes.append({'axis': _axis_name(a), 'dir': list(a), 'center': entry, 'dia': 2 * th['r0'],
                      'through': not ends[0] and not ends[1], 'depth': None if not (ends[0] or ends[1])
                      else th['length'], 'rmax': th['r1'], 'steps': [],
                      'thread': _thread_of(th)})
        bores.append([list(o), top])
    try:
        flat = flat_thickness(solids)
    except Exception:  # noqa: BLE001 - only a clue for the process note; never costs the holes
        flat = None
    out = {'holes': holes, 'bores': bores, 'threads': threads, 'flat': flat,
           'slopes': [sum(rows, []) for rows in zip(*(slopes(s) for s in solids))] if len(solids) <= SLOPE_SOLIDS else None,
           'tilted': sum(1 for h in holes if h['axis'] is None), 'tilted_radii': _joined(tilted_radii(s) for s in solids),
           'unread': [list(row) + [unread.count(row)] for row in dict.fromkeys(unread)]}
    _CACHE[sha] = out
    return out


def _thread_start(h, th, steps):
    """How far below the face, or the counterbore or countersink there, a cut thread starts (mm): from the nearer end of a
    through hole, the open one of a blind hole."""
    along = [sum((th['origin'][k] + t * th['axis'][k] - h['base'][k]) * h['d'][k] for k in range(3)) for t in (0.0, th['length'])]
    gaps = []
    for hi, gap in ((True, h['hi'] - max(along)), (False, min(along) - h['lo'])):
        if h['open_hi' if hi else 'open_lo']:
            sizes = [s['value'] if s['kind'] == 'cbore' else (s['dia'] / 2 - min(h['segs'])) / math.tan(math.radians(s['value'] / 2))
                     for s in steps if s['hi'] == hi]
            gaps.append(gap - max(sizes, default=0.0))
    return min(gaps, default=0.0)


def _thread_of(th):
    return {'major': 2 * th['r1'], 'pitch': th['pitch'], 'length': th['length'],
            'through': not th['ends'][0] and not th['ends'][1]}


def _axis_name(d):
    for name, i in (('X', 0), ('Y', 1), ('Z', 2)):
        if abs(abs(d[i]) - 1.0) < 1e-4:
            return name
    return None


def _numbers(text):
    import re
    return re.findall(r'\d+(?:\.\d+)?', text)
