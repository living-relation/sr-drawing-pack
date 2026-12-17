"""Bolt circle centerline (ADR-145, Daniel f1a 2026-12-14: SOLIDWORKS parity).

SOLIDWORKS "Bolt Circle Centerline" (help.solidworks.com 2025, Annotations > Centerlines and Center Marks > Bolt
Circle Centerline): pick three or more holes of a view; a chain-line circle runs through their centres, with a
centre mark at the circle's centre. Here each hole also gets a short radial chain line through its centre, as ISO 128
draws holes on a pitch circle. The holes are kept in model units on their view, so the centreline follows the view
when it moves or changes scale.
"""
import math

from .canvas import CENTER_OVER
from .model import alloc_id, sheet_by_id

MIN_HOLES = 3
FIT_TOL = 0.02     # a hole centre may sit this share of the radius off the fitted circle


def fit_circle(points):
    """(u, v, r) of the circle through (or, for 4+, closest to) the points: least squares (Kasa)."""
    n = len(points)
    if n < MIN_HOLES:
        raise ValueError('pick at least %d holes' % MIN_HOLES)
    mu = sum(p[0] for p in points) / n
    mv = sum(p[1] for p in points) / n
    suu = suv = svv = suuu = svvv = suvv = svuu = 0.0
    for p in points:
        u, v = p[0] - mu, p[1] - mv
        suu += u * u
        suv += u * v
        svv += v * v
        suuu += u * u * u
        svvv += v * v * v
        suvv += u * v * v
        svuu += v * u * u
    det = suu * svv - suv * suv
    if abs(det) < 1e-12 * max(1.0, suu * svv):
        raise ValueError('the holes lie on a line: no bolt circle through them')
    bu = 0.5 * (suuu + suvv)
    bv = 0.5 * (svvv + svuu)
    uc = (bu * svv - bv * suv) / det
    vc = (bv * suu - bu * suv) / det
    r = math.sqrt(uc * uc + vc * vc + (suu + svv) / n)
    return mu + uc, mv + vc, r


def cmd_place_bolt_circle(doc, args):
    """Bolt circle centerline through the holes picked at `picks` ([{x, y}, ...], 3+, one view)."""
    from .smartdim import PICK_MM, _pick
    picks = list(args.get('picks') or [])
    if len(picks) < MIN_HOLES:
        raise ValueError('pick at least %d holes on one view' % MIN_HOLES)
    _i, sheet = sheet_by_id(doc, args.get('sheet') or doc.sheets[0]['id'])
    vel, holes = None, []
    for i, p in enumerate(picks):
        v, place, hit = _pick(doc, sheet, dict(p, prefer='round'), float(args.get('radius') or PICK_MM), view=vel)
        if hit is None or hit['kind'] not in ('circle', 'center'):
            raise ValueError('pick %d: click on a hole (a full circle) of the view' % (i + 1))
        vel = v
        key = (round(hit['u'], 4), round(hit['v'], 4))
        if any((round(h[0], 4), round(h[1], 4)) == key for h in holes):
            raise ValueError('pick %d: that hole is picked already' % (i + 1))
        holes.append((float(hit['u']), float(hit['v']), float(hit.get('r') or 0.0)))
    u, v, r = fit_circle([(h[0], h[1]) for h in holes])
    off = max(abs(math.hypot(h[0] - u, h[1] - v) - r) for h in holes)
    if off > FIT_TOL * r:
        raise ValueError('those holes are not on one circle (one is %.3g off it)' % off)
    el = {'id': alloc_id(doc, 'bolt'), 'type': 'bolt_circle', 'view': vel['id'],
          'u': round(u, 6), 'v': round(v, 6), 'r': round(r, 6),
          'holes': [[round(h[0], 6), round(h[1], 6), round(h[2], 6)] for h in holes]}
    sheet['elements'].append(el)
    return {'id': el['id'], 'dia': round(2 * r, 4), 'holes': len(holes)}


def cmd_delete_bolt_circle(doc, args):
    for sheet in doc.sheets:
        for i, el in enumerate(sheet.get('elements') or []):
            if el.get('id') == args.get('id') and el.get('type') == 'bolt_circle':
                del sheet['elements'][i]
                return {'removed': True, 'id': args.get('id')}
    return {'removed': False, 'id': args.get('id')}


def draw_bolt_circle(sh, doc, sheet, el):
    """The chain circle, a centre cross and a radial chain line through each hole, where the view now shows them.
    Draws nothing when the view is gone or has no lines."""
    from . import anchors as A
    view = next((e for e in sheet.get('elements') or [] if e.get('type') == 'view' and e.get('id') == el.get('view')),
                None)
    place = A.view_place(doc, sheet, view) if view is not None else None
    if place is None:
        return
    s = place['s']
    cx, cy = A.to_sheet(place, el['u'], el['v'])
    R = float(el['r']) * s
    sh.circle((cx, cy), R, 'ctr', n=max(48, int(R * 2)))
    c = 1.5
    sh.line((cx - c, cy), (cx + c, cy), 'thin')
    sh.line((cx, cy - c), (cx, cy + c), 'thin')
    for hu, hv, hr in el.get('holes') or []:
        hx, hy = A.to_sheet(place, hu, hv)
        d = math.hypot(hx - cx, hy - cy)
        if d < 1e-9:
            continue
        ux, uy = (hx - cx) / d, (hy - cy) / d
        reach = float(hr) * s + CENTER_OVER
        sh.line((hx - ux * reach, hy - uy * reach), (hx + ux * reach, hy + uy * reach), 'ctr')
