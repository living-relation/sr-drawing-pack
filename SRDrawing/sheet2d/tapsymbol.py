"""The thread symbol of a tapped hole whose thread is only marked in Fusion (ADR-235).

A cosmetic thread is not in the STEP, so the view engine draws a plain bore there. The symbol is added when the sheet is
drawn, from the drawing's own list of tapped holes (`sheet2d.tapped`) and the bore's lines already in the view, so a
saved drawing shows it without its model. The same look as a cut thread's (ADR-114, ISO 6410 / ASME Y14.6 simplified):

- End view: a thin 3/4 circle at the major diameter round the visible rim of the bore, only where the rim itself shows.
- Section: a thin line at the major diameter beside each visible wall of the bore, over the thread's length, and a thick
  line across where the thread stops short of the bore's end.
  Only a hole the cut goes through counts: one of the same size in line behind it is not in the picture.
- Hidden lines visible: the same two lines, dashed, beside the bore's dashed walls.

A thread shorter than its bore is drawn only where the drawing knows where the hole starts: Fusion's hole says so
(tapped 'starts', ADR-243), or the hole is blind (properties['tapped_open']). It is never guessed. An exploded view gets none: its parts are moved. Plain Python.
"""
import math

OPEN = 'tapped_open'        # the mouths (model mm) of the blind tapped holes, from the model
BEHIND = 'tapped_behind'    # the ends (model mm) of tapped holes that a hole of the same size, in line, stands in front of
MIN_GAP_MM = 0.12           # a symbol closer to the bore than this on paper would only thicken its line
TOL = 0.05                  # mm in the model
SWEEP = (0.5 * math.pi, 2.0 * math.pi)      # the open quarter is the upper right one, as on a cut thread


def _dot(p, q):
    return sum(a * b for a, b in zip(p, q))


def _near(p, q, tol=TOL):
    return math.dist(p, q) <= tol


def mark_open(props, features):
    """Keep where the blind tapped holes open, and which of their ends another hole in line hides. Called wherever the
    drawing reads the model's holes."""
    from .tapped import KEY, _join
    taps = (props or {}).get(KEY)
    if not taps or not features:
        return
    found, _missing = _join(features, taps)
    mouths, behind = [], []
    for i, tap in found.items():
        behind += [list(end) for end, other in ((tap['a'], tap['b']), (tap['b'], tap['a'])) if _hidden_end(features, i, end, other)]
        hole = features['holes'][i]
        if not hole.get('through'):
            mouths.append(list(min((tap['a'], tap['b']), key=lambda end: math.dist(end, hole['center']))))
    props[OPEN] = mouths
    props.pop(BEHIND, None)
    if behind:
        props[BEHIND] = behind


def _hidden_end(features, i, end, other):
    """True when a bore as wide as hole i, on its axis, goes on past this end of the tapped one: seen from there, the rim
    that shows is not the tapped one's. The model's reader joins two holes in line into one long bore."""
    bore = math.dist(end, other)
    if bore < 1e-6:
        return False
    out = [(a - b) / bore for a, b in zip(end, other)]
    for j, ends in enumerate(features.get('bores') or []):
        if abs(features['holes'][j]['dia'] - features['holes'][i]['dia']) > 2 * TOL:
            continue
        rel = [[q - p for q, p in zip(e, end)] for e in ends]
        past = [_dot(v, out) for v in rel]
        if max(past) > TOL and all(math.dist(v, [t * c for c in out]) <= TOL for v, t in zip(rel, past)):
            return True
    return False


def _reach(tap, mouths):
    """(start, end) of the thread as distances from tap['a'] along the bore, or None when it is not known."""
    bore = math.dist(tap['a'], tap['b'])
    length = min(tap.get('length') or bore, bore)
    if length > bore - TOL:
        return 0.0, bore
    if tap.get('starts') == 'a':        # Fusion's own hole says where it starts (ADR-243)
        return 0.0, length
    for m in mouths:
        if _near(m, tap['a']):
            return 0.0, length
        if _near(m, tap['b']):
            return bore - length, bore
    return None


def _rim_spans(lines, c, r):
    """[(a0, a1)]: the angles of the visible bore rim round c."""
    out = []
    for line in lines:
        if abs(line['r'] - r) > TOL or math.dist(line['c'], c) > TOL:
            continue
        if line['kind'] == 'circle':
            return [(0.0, 2.0 * math.pi)]
        a0, a1 = sorted((line['a0'], line['a1']))
        turn = math.floor(a0 / (2.0 * math.pi)) * 2.0 * math.pi
        out += [(a0 - turn, a1 - turn), (a0 - turn - 2.0 * math.pi, a1 - turn - 2.0 * math.pi)]
    return out


def _end_symbol(rounds, c, r, major):
    if any(abs(line['r'] - major) < 0.08 * major and math.dist(line['c'], c) < 0.08 * major for line in rounds):
        return []           # a chamfer or a counterbore already draws a circle there (as for a cut thread)
    spans = [(max(a0, SWEEP[0]), min(a1, SWEEP[1])) for a0, a1 in _rim_spans(rounds, c, r)]
    return [{'kind': 'arc', 'style': 'thr', 'c': tuple(c), 'r': major, 'a0': a0, 'a1': a1}
            for a0, a1 in spans if a1 - a0 > math.radians(3.0)]


def _wall_spans(lines, p, d, r):
    """{(side, style): [[z0, z1]]}: where the bore's walls show, as distances from p along d. A wall is often one stretch
    of a longer outline, so every straight piece is looked at; touching pieces are one."""
    n = (-d[1], d[0])
    found = {}
    for line in lines:
        pts = list(line['pts'])
        if line.get('closed'):
            pts.append(pts[0])
        rel = [(_dot((q[0] - p[0], q[1] - p[1]), d), _dot((q[0] - p[0], q[1] - p[1]), n)) for q in pts]
        for (z0, o0), (z1, o1) in zip(rel, rel[1:]):
            for side in (1.0, -1.0):
                if abs(o0 - side * r) <= TOL and abs(o1 - side * r) <= TOL and z0 != z1:
                    found.setdefault((side, line['style']), []).append(sorted((z0, z1)))
    for key, spans in found.items():
        spans.sort()
        joined = [list(spans[0])]
        for z0, z1 in spans[1:]:
            if z0 <= joined[-1][1] + TOL:
                joined[-1][1] = max(joined[-1][1], z1)
            else:
                joined.append([z0, z1])
        found[key] = joined
    return found


def _side_symbol(walls, p, d, r, major, z0, z1, bore):
    """p: tap['a'] in the view, d: the bore's direction there. A line beside each wall, and in a section the thick line
    where a thread stops short of its bore."""
    n = (-d[1], d[0])

    def at(z, off):
        return p[0] + z * d[0] + off * n[0], p[1] + z * d[1] + off * n[1]
    out, stops = [], {}
    for (side, style), spans in sorted(_wall_spans(walls, p, d, r).items()):
        for lo, hi in spans:
            a, b = max(lo, z0), min(hi, z1)
            if b - a <= TOL:
                continue
            out.append({'kind': 'poly', 'style': 'hid' if style == 'hid' else 'thr', 'pts': [at(a, side * major), at(b, side * major)]})
            for end in (z0, z1):
                if style == 'vis' and TOL < end < bore - TOL and lo - TOL <= end <= hi + TOL:
                    stops.setdefault(end, set()).add(side)
    return out + [{'kind': 'poly', 'style': 'vis', 'pts': [at(end, -major), at(end, major)]}
                  for end, sides in stops.items() if len(sides) == 2]


def _has_symbol(marks, c, d, major):
    """True when the view already draws this thread's symbol (a cut thread): a thin thread line at the major diameter."""
    for line in marks:
        q = line['pts'][0] if line['kind'] == 'poly' else None
        if q is None:
            continue
        rel = (q[0] - c[0], q[1] - c[1])
        dist = math.hypot(*rel) if d is None else abs(rel[0] * d[1] - rel[1] * d[0])
        if abs(dist - major) < 0.06 * major:
            return True
    return False


def _in_cut(tap, r, toward, section):
    """True when the section cuts this bore open, or, for a bore along the line of sight, leaves some of it. section:
    partpick.section_cut's planes; a stepped cut has one for each stretch."""
    along = section['along']
    for point, lo, hi in section['planes']:
        depth = [_dot([e - p for e, p in zip(end, point)], toward) for end in (tap['a'], tap['b'])]
        if abs(depth[0] - depth[1]) > TOL:
            if min(depth) > -TOL:
                continue
        elif abs(depth[0]) >= r:
            continue
        run = sorted(_dot(end, along) for end in (tap['a'], tap['b'])) if along else (0.0, 0.0)
        if (lo is None or run[1] + r > lo) and (hi is None or run[0] - r < hi):
            return True
    return False


def symbols(geom, basis, props, scale=1.0, section=None):
    """The extra lines (view coordinates) for one view: its lines `geom`, drawn along basis (toward, right, up). section:
    where a section view cuts (partpick.section_cut)."""
    from .tapped import KEY
    taps = (props or {}).get(KEY) or []
    if not taps:
        return []
    toward, right, up = basis
    lines = geom.get('lines') or []
    cut = bool(geom.get('hatch'))
    marks = [line for line in lines if line['style'] == 'thr']
    rounds = [line for line in lines if line['kind'] in ('circle', 'arc') and line['style'] == 'vis']
    walls = [line for line in lines if line['kind'] == 'poly' and line['style'] == ('vis' if cut else 'hid')
             and len(line['pts']) > 1 and 'thread' not in line]
    mouths = props.get(OPEN) or []
    out = []
    for tap in taps:
        run = [b - a for a, b in zip(tap['a'], tap['b'])]
        bore = math.hypot(*run)
        r, major = tap['dia'] / 2.0, tap['major'] / 2.0
        if bore < 1e-6 or (major - r) * scale < MIN_GAP_MM:
            continue
        if section and not _in_cut(tap, r, toward, section):
            continue
        d = [v / bore for v in run]
        reach = _reach(tap, mouths)
        if reach is None:
            continue
        a = (_dot(tap['a'], right), _dot(tap['a'], up))
        facing = _dot(d, toward)
        if abs(facing) > 1.0 - 1e-6:
            # the rim that shows belongs to the end nearest the viewer; in a section any depth may show
            near = reach[1] > bore - TOL if facing > 0 else reach[0] < TOL
            whole = reach[1] - reach[0] > bore - TOL
            if not cut and any(_near(q, tap['b' if facing > 0 else 'a']) for q in props.get(BEHIND) or []):
                continue
            if (whole if cut else near) and not _has_symbol(marks, a, None, major):
                out += _end_symbol(rounds, a, r, major)
        elif abs(facing) < 1e-6:
            flat = (_dot(d, right), _dot(d, up))
            if not _has_symbol(marks, a, flat, major):
                out += _side_symbol(walls, a, flat, r, major, *reach, bore)
    return out


def for_view(doc, el, geom, scale):
    """The view's extra lines, kept with its geometry until the tapped holes, its lines or its scale change."""
    from .tapped import KEY
    props = doc.properties
    source = el
    if el.get('kind') == 'detail':
        from .detailview import source_of
        source = source_of(doc, el)[1] or el
    if not props.get(KEY) or source.get('kind') == 'exploded':
        return []
    key = (repr(props[KEY]), repr(props.get(OPEN)), repr(props.get(BEHIND)), id(geom.get('lines')), round(float(scale), 6))
    kept = geom.get('_tapsymbols')
    if kept and kept[0] == key:
        return kept[1]
    from .partpick import section_cut, view_basis
    try:
        basis = view_basis(doc, el, geom)
    except ValueError:
        return []           # no model behind it (a flat pattern)
    out = symbols(geom, basis, props, scale, section_cut(doc, el, geom))
    if out and geom.get('clip'):
        from .detail import clip_lines
        out = clip_lines(out, geom['clip'])
    geom['_tapsymbols'] = (key, out)
    return out
