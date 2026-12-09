"""Check a cut DXF for a laser, plasma or router table: are its contours closed, and how many arcs does it hold.

An end is loose when no other end lies within `tol` mm of it. LINE and ARC entities have two ends each, an open
POLYLINE has two, a closed POLYLINE and a CIRCLE have none. A laser table needs every end closed.

    python tools/dxf_check.py <file.dxf> [<file.dxf> ...] [--tol 0.01]

Prints one JSON object per file: entities by type, ends, loose ends, closed contours, arcs (ARC entities plus
bulged POLYLINE vertices). Exit 1 when any file has a loose end.
"""
import json
import math
import sys


def read_entities(path):
    """[(type, {code: [values]})] of the ENTITIES section of an R12 text DXF; a POLYLINE carries its VERTEX list
    under 'v' as (x, y, bulge)."""
    with open(path, encoding='ascii', errors='replace') as handle:
        raw = handle.read().split('\n')
    pairs = [(int(raw[i].strip()), raw[i + 1].strip()) for i in range(0, len(raw) - 1, 2)]
    ents, cur, inside, poly = [], None, False, None
    for code, value in pairs:
        if code == 2 and value == 'ENTITIES':
            inside = True
            continue
        if not inside:
            continue
        if code == 0:
            if value == 'ENDSEC':
                break
            if value == 'VERTEX' and poly is not None:
                cur = {'type': 'VERTEX', 'g': {}}
                poly['v'].append(cur)
                continue
            if value == 'SEQEND':
                poly, cur = None, {'type': 'SEQEND', 'g': {}}
                continue
            cur = {'type': value, 'g': {}}
            if value == 'POLYLINE':
                cur['v'] = []
                poly = cur
            ents.append(cur)
        elif cur is not None:
            try:
                cur['g'].setdefault(code, []).append(float(value))
            except ValueError:
                cur['g'].setdefault(code, []).append(value)
    return ents


def _ends(ent):
    g = ent['g']
    kind = ent['type']
    if kind == 'LINE':
        return [(g[10][0], g[20][0]), (g[11][0], g[21][0])]
    if kind == 'ARC':
        cx, cy, r = g[10][0], g[20][0], g[40][0]
        a0, a1 = math.radians(g[50][0]), math.radians(g[51][0])
        return [(cx + r * math.cos(a0), cy + r * math.sin(a0)), (cx + r * math.cos(a1), cy + r * math.sin(a1))]
    if kind == 'POLYLINE':
        closed = int((g.get(70) or [0])[0]) & 1
        pts = [(v['g'][10][0], v['g'][20][0]) for v in ent['v']]
        if closed or len(pts) < 2:
            return []
        return [pts[0], pts[-1]]
    return []


def check(path, tol=0.01):
    ents = read_entities(path)
    kinds, ends, closed, arcs = {}, [], 0, 0
    for ent in ents:
        kinds[ent['type']] = kinds.get(ent['type'], 0) + 1
        ends.extend(_ends(ent))
        if ent['type'] == 'CIRCLE':
            closed += 1
        elif ent['type'] == 'ARC':
            arcs += 1
        elif ent['type'] == 'POLYLINE':
            if int((ent['g'].get(70) or [0])[0]) & 1:
                closed += 1
            arcs += sum(1 for v in ent['v'] if abs((v['g'].get(42) or [0.0])[0]) > 1e-9)
    loose = 0
    cell = max(tol, 1e-9)
    grid = {}
    for i, (x, y) in enumerate(ends):
        grid.setdefault((int(math.floor(x / cell)), int(math.floor(y / cell))), []).append(i)
    for i, (x, y) in enumerate(ends):
        gx, gy = int(math.floor(x / cell)), int(math.floor(y / cell))
        found = False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((gx + dx, gy + dy), ()):
                    if j != i and math.hypot(ends[j][0] - x, ends[j][1] - y) <= tol:
                        found = True
                        break
        loose += 0 if found else 1
    return {'file': path, 'entities': kinds, 'ends': len(ends), 'loose_ends': loose,
            'closed_contours': closed, 'arcs': arcs, 'tol_mm': tol}


def main(argv):
    tol = 0.01
    files = []
    it = iter(argv)
    for arg in it:
        if arg == '--tol':
            tol = float(next(it))
        else:
            files.append(arg)
    bad = False
    for path in files:
        out = check(path, tol)
        bad = bad or out['loose_ends'] > 0
        print(json.dumps(out))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
