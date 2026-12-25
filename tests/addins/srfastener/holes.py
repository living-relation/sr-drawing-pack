"""Test holes: every kind of hole an engineer models, and every spot on it they can pick."""
import types

import occ_fusion as occ
from test_place_reuse import fp

PLATE = 10.0


def _cbore(dia, depth, top=0.0):
    return occ.rod(dia, top - depth, top + 5)


def _cone(small, large, angle=90.0, top=0.0):
    import math
    return occ.rod(small, top - (large - small) / 2 / math.tan(math.radians(angle / 2)), top, large)


def _far_cone(small, large):
    return occ.rod(large, -PLATE, -PLATE + (large - small) / 2, small)


THROUGH = {'M5 clearance': 5.5, 'M6 tapped': 5.035}


def solids():
    """{name: (solid, thread or None, body diameter, countersink or counterbore, open at both ends)}"""
    plate, rod, cut = occ.plate(PLATE), occ.rod, occ.cut
    thread_tool = occ.join(rod(5.035, -20, 5), occ.helix_groove(5.035, 6, 1, -14, 3))
    out = {
        'plain, through': (cut(plate, rod(5.5, -20, 5)), None, 5.5, None, True),
        'plain, blind with a drill point': (cut(plate, rod(5.5, -6, 5), rod(0.02, -8.2, -6, 5.5)), None, 5.5, None, False),
        'countersunk': (cut(plate, rod(5.5, -20, 5), _cone(5.5, 11.2)), None, 5.5, 'countersunk', True),
        'countersunk, blind': (cut(plate, rod(5.5, -8, 5), _cone(5.5, 11.2)), None, 5.5, 'countersunk', False),
        'countersunk through a thin sheet': (cut(occ.plate(2.85), _cone(5.5, 11.2)), None, 5.5, 'countersunk', True),
        'counterbored': (cut(plate, rod(5.5, -20, 5), _cbore(10, 5.4)), None, 5.5, 'counterbored', True),
        'counterbored, edges chamfered': (cut(plate, rod(5.5, -20, 5), _cbore(10, 5.4), _cone(10, 11), _cone(5.5, 6.1, top=-5.4)),
                                          None, 5.5, 'counterbored', True),
        'counterbored and countersunk': (cut(plate, rod(5.5, -20, 5), _cbore(12, 3), _cone(5.5, 11.2, top=-3)), None, 5.5,
                                         'countersunk', True),
        'chamfered both ends': (cut(plate, rod(5.5, -20, 5), _cone(5.5, 6.5), _far_cone(5.5, 6.5)), None, 5.5, None, True),
        'tapped': (cut(plate, rod(5.035, -20, 5)), 'M6x1', 5.035, None, True),
        'chamfered and tapped': (cut(plate, rod(5.035, -20, 5), _cone(5.035, 6.4)), 'M6x1', 5.035, None, True),
        'chamfered and tapped, blind': (cut(plate, rod(5.035, -8, 5), _cone(5.035, 6.4)), 'M6x1', 5.035, None, False),
        'countersunk and tapped': (cut(plate, rod(5.035, -20, 5), _cone(5.035, 13.44)), 'M6x1', 5.035, 'countersunk', True),
        'counterbored and tapped': (cut(plate, rod(5.035, -20, 5), _cbore(11, 4)), 'M6x1', 5.035, 'counterbored', True),
        'modeled thread': (cut(plate, thread_tool, _cone(5.035, 6.4)), 'M6x1', 5.035, None, True),
        'in the floor of a wide pocket': (cut(occ.plate(20, top=10), _cbore(30, 10, 10), rod(5.5, -20, 5)), None, 5.5, None, True),
        'with a groove inside': (cut(plate, rod(5.5, -20, 5), rod(7, -6, -4)), None, 5.5, None, True),
    }
    return out


def body(solid, thread=None):
    """The part, with its thread kept the way Fusion's Hole command keeps it: on the hole's bores."""
    feature = types.SimpleNamespace(tappedHoleInfo=types.SimpleNamespace(threadDesignation=thread))
    comp = types.SimpleNamespace(entityToken='part', attributes=types.SimpleNamespace(itemByName=lambda g, n: None),
                                 features=types.SimpleNamespace(holeFeatures=[feature] if thread else [], threadFeatures=[]))
    out = occ.Body(solid, comp)
    feature.sideFaces = occ.List([f for f in out.faces if f.geometry.surfaceType == 'cylinder' and fp.fh._is_wall(f)])
    return out


def _far(p, dia=16.0):
    return (p.x ** 2 + p.y ** 2) ** 0.5 * 20 > dia


def spots(part):
    """[(what, pick, height in mm)]: every edge and wall of the hole, and a counterbore's floor, each picked once."""
    out = []
    for e in part.edges:
        k = fp.fh.circle(e)
        p = k.center if k else fp.fh._some_point(e)
        if _far(p) or (k and k.radius > 1.4):
            continue
        out.append(('edge', e, p.z * 10))
    for f in part.faces:
        if fp.fh.selectable(f) and not (f.geometry.surfaceType == 'plane' and fp.fh.floor_axis(f) is None):
            p = f.pointOnFace
            if not _far(p):
                out.append((f.geometry.surfaceType, (f, p), p.z * 10))
    return out
