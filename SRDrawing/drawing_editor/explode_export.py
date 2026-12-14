"""The engineer's explode for sparkCAD's viewer (ADR-136): Save to vault sends the drawing's named explode states
(X4a, ADR-131) with the 3D copy they were made on, so sparkCAD's 3D viewer can play them.

Two files go into the package beside the drawing:
    <name>.explode.glb           the engine's view copy of the model (vieweng/explode_copy.py, sparkCAD's view-copy
                                 format, one node per engine solid: part p<i> is solid i)
    <name>.explode-states.json   the states, below

The states file (schema "sparkcad-explode-states", version 1; sparkCAD reads it in
viewer3d/data/engineer-states.ts, same ADR on both sides):
    {"schema": "sparkcad-explode-states", "version": 1,
     "copy": "<name>.explode.glb", "copy_sha256": "...", "step_sha256": "...", "parts": <part count of the copy>,
     "planner": "<planner version the steps were first planned with>",
     "states": [{"id": "st1", "name": "Without lid", "line_mode": "simple" | "all" | "off",
                 "hidden": ["p0", ...],                 # every part the state does not draw
                 "picks": [["p3", true], ...],          # the engineer's own explode-line picks
                 "blocks": [{"id": "...", "partIds": ["p1", ...]}],   # subassemblies whose lines are drawn as one
                 "plan": {"offsets": [["p1", [x, y, z]], ...],         # sparkCAD explode-file.ts StoredPlan:
                          "paths": [["p1", [[x, y, z], ...]], ...],    # each part's steps (mm, model axes), in
                          "holds": [["p4", ["p1", ...]], ...]},      # order, adding up to its offset
                 "turns": [["p3", {"at": [x, y, z], "r": [[axis, degrees], ...]}], ...]}]}
"turns" (ADR-142) lists each drawn part the engineer turned: about the model axis (0 X, 1 Y, 2 Z) through "at" (the
part's own centre, assembled, mm), in order, before its steps. A reader that does not know "turns" plays the steps
only, so the field is optional and the version stays 1.
Only states planned on this model (their STEP fingerprint) are written; none means no files are sent."""
import hashlib
import json
import os
import shutil

SCHEMA = 'sparkcad-explode-states'
VERSION = 1
COPY_SUFFIX = '.explode.glb'
STATES_SUFFIX = '.explode-states.json'
PART = 'p'


def _pid(index):
    return '%s%d' % (PART, int(index))


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def state_entry(st, count):
    """One state of the drawing (explode_panel.states_of) as the states file writes it."""
    from sheet2d.exploded import drawn_of
    ex = st.get('explode') or {}
    drawn = drawn_of(ex, count)
    drawn = set(range(count)) if drawn is None else set(int(i) for i in drawn)
    paths = {int(i): steps for i, steps in (ex.get('paths') or {}).items() if 0 <= int(i) < count and int(i) in drawn}
    moves = ex.get('moves') or {}
    offsets = []
    for i in sorted(paths):
        move = moves.get(str(i))
        if move is None:
            move = [round(sum(float(s[k]) for s in paths[i]), 4) for k in range(3)]
        offsets.append([_pid(i), [float(c) for c in move]])
    known = set(_pid(i) for i in range(count))
    holds = [[h[0], [x for x in h[1] if x in known]] for h in ex.get('holds') or []
             if isinstance(h, (list, tuple)) and len(h) == 2 and h[0] in known]
    blocks = [{'id': str(b.get('id')), 'partIds': [x for x in b.get('partIds') or [] if x in known]}
              for b in ex.get('blocks') or [] if isinstance(b, dict)]
    turns = []
    for key, turn in sorted((ex.get('turns') or {}).items(), key=lambda kv: int(kv[0])):
        i = int(key)
        if 0 <= i < count and i in drawn and isinstance(turn, dict) and turn.get('r'):
            turns.append([_pid(i), {'at': [float(c) for c in turn['at']],
                                    'r': [[int(a), float(d)] for a, d in turn['r']]}])
    line_mode = st.get('line_mode') if st.get('line_mode') in ('simple', 'all', 'off') else 'simple'
    return {
        'id': str(st.get('id')),
        'name': str(st.get('name') or st.get('id')),
        'line_mode': line_mode,
        'hidden': [_pid(i) for i in range(count) if i not in drawn],
        'picks': [[_pid(k), bool(v)] for k, v in sorted((ex.get('picks') or {}).items(), key=lambda kv: int(kv[0]))
                  if 0 <= int(k) < count],
        'blocks': [b for b in blocks if b['partIds']],
        'plan': {'offsets': offsets,
                 'paths': [[_pid(i), [[float(c) for c in s] for s in paths[i]]] for i in sorted(paths)],
                 'holds': [h for h in holds if h[1]]},
        'turns': turns,
    }


def states_file(doc, copy, step_sha, copy_name, copy_sha):
    """The states file for the drawing `doc` (a dict), or None when it has no state planned on this model.
    `copy` is the explode panel's copy record ({'glb', 'parts', ...})."""
    from drawing_editor.explode_panel import states_of
    count = int(copy.get('parts') or 0)
    states = [st for st in states_of(doc) if (st.get('explode') or {}).get('step') == step_sha]
    if not states or count <= 0:
        return None
    planner = next(((st.get('explode') or {}).get('planner') for st in states), None)
    return {'schema': SCHEMA, 'version': VERSION, 'copy': copy_name, 'copy_sha256': copy_sha,
            'step_sha256': step_sha, 'parts': count, 'planner': planner,
            'states': [state_entry(st, count) for st in states]}


def write_pair(doc, copy, step_sha, folder, base):
    """Write <base>.explode.glb and <base>.explode-states.json into `folder`; returns their paths, or None when the
    drawing has no state for this model."""
    if not copy or not os.path.isfile(copy.get('glb') or ''):
        return None
    copy_name = base + COPY_SUFFIX
    data = states_file(doc, copy, step_sha, copy_name, _sha256(copy['glb']))
    if data is None:
        return None
    os.makedirs(folder, exist_ok=True)
    glb = os.path.join(folder, copy_name)
    shutil.copyfile(copy['glb'], glb)
    states = os.path.join(folder, base + STATES_SUFFIX)
    tmp = states + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as handle:
        json.dump(data, handle, separators=(',', ':'))
    os.replace(tmp, states)
    return {'explode_copy': glb, 'explode_states': states}
