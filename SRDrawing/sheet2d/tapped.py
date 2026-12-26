"""Tapped holes as Fusion defines them (ADR-172).

A cosmetic thread is not in the STEP: the hole there is a plain bore. SR Drawing reads the tapped holes from Fusion
(`fusion_read.tapped_holes`) and the drawing keeps them in properties['tapped'], so a drawing opened later from the vault
still knows them. Each one: {'a', 'b': the bore's two ends (model mm, the STEP's coordinates), 'dia': the bore,
'major', 'designation', 'class', 'length': thread length or None for the whole bore,
'starts': 'a' when Fusion's hole, or a thread put on a plain bore, starts at that end; not there when Fusion does not say,
'left': True for a left-hand thread}. A part's threads on the outside of a shaft are in properties['studs'], the same way
(ADR-319).

A STEP hole gets its thread only where Fusion has a tapped bore on the same axis, of the same size and at the same depth;
a thread is never guessed (DRAWING-RULES 21a). Plain Python.
"""
import math

from .letters import without
from .units import typed_at

KEY = 'tapped'
AXIS_TOL = 0.05     # mm off the axis
DIA_TOL = 0.05      # mm between Fusion's bore and the STEP's


def _sub(p, q):
    return [p[i] - q[i] for i in range(3)]


def _dot(p, q):
    return sum(p[i] * q[i] for i in range(3))


def _match(tap, holes, bores, used):
    """The index of the STEP hole this tapped bore is, or None: the one whose bore overlaps it most."""
    run = _sub(tap['b'], tap['a'])
    length = math.sqrt(_dot(run, run))
    if length < 1e-6:
        return None
    d = [c / length for c in run]
    best = None
    for i, rec in enumerate(holes):
        if i in used or i >= len(bores) or abs(abs(_dot(rec['dir'], d)) - 1.0) > 1e-3:
            continue
        ends = [_sub(p, tap['a']) for p in bores[i]]
        along = sorted(_dot(p, d) for p in ends)
        off = _sub(ends[0], [_dot(ends[0], d) * c for c in d])
        if _dot(off, off) > AXIS_TOL ** 2 or not (rec.get('thread') or abs(rec['dia'] - tap['dia']) <= DIA_TOL):
            continue
        shared = min(length, along[1]) - max(0.0, along[0])
        if shared > 0.01 and (best is None or shared > best[0]):
            best = (shared, i)
    return best[1] if best else None


def _join(features, taps):
    """({hole index: tapped record}, how many tapped holes have no STEP hole)."""
    found, missing = {}, 0
    for tap in taps:
        i = _match(tap, features.get('holes') or [], features.get('bores') or [], found)
        if i is None:
            missing += 1
        else:
            found[i] = tap
    return found, missing


def with_threads(features, props):
    """The model's holes (vieweng.features3d) as Fusion defines them: its threads, and which of them have their size typed with
    other decimals (ADR-295), so they do not share a callout. The rings of letters are no holes (ADR-340). The input is not changed."""
    return without(_typed(_threads(features, props), props), props)


def _typed(features, props):
    typed = [r for r in (props or {}).get('typed_sizes') or () if r[3] in ('dia', 'depth', '') and r[4:]]
    if not typed or not features:
        return features
    holes = []
    for rec in features.get('holes') or []:
        sizes = [rec['dia']] * (not rec.get('thread')) + [s['dia'] for s in rec.get('steps') or ()]
        deep = [rec.get('depth'), (rec.get('thread') or {}).get('length')] + [s['value'] for s in rec.get('steps') or () if s['kind'] == 'cbore']
        said = [typed_at(typed, v, rec.get('center'), kind) for kind, vs in (('dia', sizes), ('depth', deep)) for v in vs if v]
        holes.append(dict(rec, typed=said) if any(said) else rec)
    return dict(features, holes=holes)


def _threads(features, props):
    taps = (props or {}).get(KEY)
    if not taps or not features:
        return features
    found, _missing = _join(features, taps)
    holes = [dict(h) for h in features.get('holes') or []]
    for i, tap in found.items():
        bore = math.dist(tap['a'], tap['b'])
        length = min(tap.get('length') or bore, bore)
        # one record for a cut and a cosmetic thread of the same size, so both count in one callout; the pitch is in the name
        holes[i]['thread'] = {'major': tap['major'], 'pitch': 0.0, 'length': length,
                              'through': bool(holes[i].get('through')) and length > bore - 0.05,
                              'designation': tap['designation'], 'class': tap.get('class') or '',
                              **({'left': True} if tap.get('left') else {})}
        if tap.get('starts') == 'a' and holes[i].get('through') and not holes[i]['thread']['through']:
            # which face the tap goes in from: the note says FAR SIDE in a view from the other one (ADR-243)
            holes[i]['thread']['out'] = tuple(round(c / bore, 6) for c in _sub(tap['a'], tap['b']))
    return dict(features, holes=holes)


def unplaced(features, props):
    """How many of Fusion's tapped holes match no hole of the model the drawing is made from."""
    taps = (props or {}).get(KEY)
    return _join(features, taps)[1] if taps and features else 0
