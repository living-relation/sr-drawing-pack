"""Hole features of a model, for the smart dimension tool (ADR-135, Daniel 2026-12-12).

Extends the hole finder of the auto layout (`vieweng.holes`, ADR-121) with the model's modeled threads
(`vieweng.xq._find_threads`): every hole of every solid with its axis, entry centre, size, through or blind depth,
counterbore, far-side counterbore, countersink and, when the model has a modeled thread on that axis, the thread
(major diameter, pitch, length). A tapped hole whose bore is all thread (no plain cylinder) is found from its thread.
Threads are never guessed (DRAWING-RULES 21a): a hole with no modeled thread prints its drilled size.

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


def model_features(step, sha=None):
    """{'holes': [...], 'threads': [...]} for a STEP (model mm). Each hole: axis ('X'|'Y'|'Z' or None), dir,
    center (entry centre), dia, through, depth (None when through), cbore [dia, depth] or None, fcbore, csk
    [dia, angle] or None, rmax (outer radius at the entry), thread {major, pitch, length, through} or None."""
    from .holes import analyze, callout
    from .xq import _hash, _solid_list, _solids, load_shape
    sha = sha or _hash(step)
    if sha in _CACHE:
        return _CACHE[sha]
    shape, _s, _f, _names = load_shape(step, sha)
    solids = _solid_list(_solids(shape)) or [shape]
    threads = _thread_records(_solids(shape))
    holes = []
    used = set()
    for solid in solids:
        for h in analyze(solid):
            c = callout(h)
            rec = {'axis': h['axis'], 'dir': list(h['d']), 'center': [float(x) for x in c['center']],
                   'dia': float(2 * c['r0']), 'through': bool(h['through']),
                   'depth': None if h['through'] else float(c['depth']), 'rmax': float(c['rmax']),
                   'cbore': None, 'fcbore': None, 'csk': None, 'thread': None}
            for extra in c['extra']:
                nums = [float(x) for x in _numbers(extra)]
                if extra.startswith(('⌴', 'CBORE')) and len(nums) >= 2:
                    rec['fcbore' if 'FAR SIDE' in extra else 'cbore'] = nums[:2]
                elif extra.startswith(('⌵', 'CSK')) and len(nums) >= 2:
                    rec['csk'] = nums[:2]
            for i, th in enumerate(threads):
                if th['internal'] and i not in used and _coaxial(h['base'], h['d'], th):
                    used.add(i)
                    rec['thread'] = _thread_of(th)
                    break
            holes.append(rec)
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
                      else th['length'], 'rmax': th['r1'], 'cbore': None, 'fcbore': None, 'csk': None,
                      'thread': _thread_of(th)})
    out = {'holes': holes, 'threads': threads}
    _CACHE[sha] = out
    return out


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
