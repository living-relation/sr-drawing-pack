"""The shop file: the DXF a machine cuts from, beside the STEP. Fusion writes it from the open model in the same read as the
STEP and the F3D, so it is always of this model (Daniel 2026-12-24, ADR-311). Nobody attaches one.

How the part is made decides alone: a bent part or one cut from plate always has one, every other part is made from the STEP.
There is no other answer, because a part made another way is another part number (Daniel 2026-12-25, ADR-335). A print file
is not kept: parts are printed in batches, so it changes every run, as sliced files, nests, machine programs and laser jobs do.
Plain Python: the read (`work`) and the process note come in as arguments.
"""
import hashlib
import os

from sheet2d import processes

from .vault_client import sha256_file

MADE, NONE = 'attached', 'none'         # what the hand-over record says; sparkCAD knows both words since ADR-166
LABEL = 'Cut file (.dxf)'
AGAIN = 'click Rebuild'
NOT_SAID = 'nobody said how the part is made, so it is not known if it needs one. Pick it on the Sheet tab'
FROM_SKETCH = 'the sketch "%s" in the model'      # where a cut file came from, when the engineer drew what the machine cuts


def needs_cut_file(process, sheet_metal=False):
    """True for a bent part and one cut from plate, also when it is machined after that. A machined or printed part and a cut
    tube are made from the STEP."""
    return bool(sheet_metal or (processes.kind(process) != 'printed' and processes.is_plate_cut(process)))


def note_made(shop, step):
    """The files as Fusion just wrote them ({role: {'path', 'from'} or {'why'}}), each with its fingerprint and the STEP's."""
    model = sha256_file(step)
    return {role: dict(got, sha256=sha256_file(got['path']), step_sha256=model) if got.get('path') else dict(got)
            for role, got in (shop or {}).items()}


def own_sketch(shop):
    """What the engineer's own "Cut file" sketch says, as one fingerprint of its lines; '' when the cut file is not of a sketch, None
    when this read made no cut file. The STEP holds no sketch, so only this shows that it changed (ADR-319)."""
    got = (shop or {}).get('dxf')
    if not got or not got.get('path') or not os.path.isfile(got['path']):
        return None
    if not (got.get('from') or '').startswith(FROM_SKETCH.split('%')[0]):
        return ''
    return hashlib.sha256('\n'.join(_drawn(got['path'])).encode('utf-8')).hexdigest()[:16]


def _drawn(path):
    """Every item a DXF draws, sorted, its numbers to 0.001: without the names Fusion gives them, which change with every file."""
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = [line.strip() for line in f]
    items, inside = [], False
    for code, value in zip(lines[::2], lines[1::2]):
        if code == '2' and value == 'ENTITIES':
            inside = True
        elif inside and code == '0':
            if value == 'ENDSEC':
                break
            items.append([value])
        elif inside and items and code not in ('5', '100', '102', '330', '360'):
            try:
                value = '%.3f' % (round(float(value), 3) + 0.0)
            except ValueError:
                pass
            items[-1].append('%s=%s' % (code, value))
    return sorted(' '.join(item) for item in items)


def _problem(got, step, prove):
    """Why this file cannot go to the vault, or ''."""
    if not got:
        return 'this drawing was made before Fusion wrote it by itself: %s' % AGAIN
    path = got.get('path')
    if not path:
        return got.get('why') or 'Fusion did not write it: %s' % AGAIN
    if not os.path.isfile(path):
        return 'the file is gone: %s' % AGAIN
    if not prove:
        return ''
    if sha256_file(path) != got.get('sha256'):
        return 'the file was changed after Fusion wrote it: %s' % AGAIN
    if not step or not os.path.isfile(step) or sha256_file(step) != got.get('step_sha256'):
        return 'it is from another model than the STEP: %s' % AGAIN
    return ''


def state(work, process, sheet_metal=False, prove=False):
    """What Save to vault does about the shop file: {'answer', 'path', 'from', 'problem', 'kept'}. How the part is made decides
    alone, and the vault holds that answer for good once the part is released (ADR-335), so a part nobody said it for is not
    saved. process: the note's text, None for a weldment, which has none.
    prove: also read the files again and compare them with the STEP, as every save does. 'problem' stops the save. 'kept':
    the drawing was opened from the vault with the vault's own model, whose cut file there is still right."""
    work = work or {}
    out = {'answer': NONE, 'path': '', 'from': '', 'problem': '', 'kept': False}
    if process == '' and not sheet_metal:
        return dict(out, problem=NOT_SAID)
    if not needs_cut_file(process, sheet_metal):
        return out
    out['answer'] = MADE
    if (work.get('handover') or {}).get('shop_files') == MADE:
        return dict(out, kept=True)
    got = (work.get('shop') or {}).get('dxf')
    out['problem'] = _problem(got, work.get('step'), prove)
    if not out['problem']:
        out.update(path=got['path'], **{'from': got.get('from') or ''})
    return out


def blockers(found):
    """The line that stops Save to vault, or []."""
    return ['%s: %s' % (LABEL, found['problem'])] if found and found['problem'] else []
