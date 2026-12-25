"""Shop files: the one file a machine reads beside the STEP. Fusion writes it from the open model in the same read as the
STEP and the F3D, so it is always of this model (Daniel 2026-12-24, ADR-311). Nobody attaches one.

  dxf        a sheet metal or cut-only part: Fusion's flat pattern, or the outline of a plate cut square through
  print_3mf  a 3D printed part: Fusion's own 3MF, never a sliced one

Sliced files, nests, machine programs and laser jobs can change every run, so they stay at the machine.
The process note decides which file a part needs. Plain Python: the read (`work`) and the note come in as arguments.
"""
import hashlib
import os

from sheet2d import processes

from .vault_client import sha256_file

MADE, NONE = 'attached', 'none'         # what the hand-over record says; sparkCAD knows both words since ADR-166
CHOICES = ((MADE, 'Made with this save'), (NONE, 'Not needed'))
ENDINGS = {'dxf': '.dxf', 'print_3mf': '.3mf'}
LABELS = {'dxf': 'Cut file (.dxf)', 'print_3mf': '3D print file (.3mf)'}
AGAIN = 'click Rebuild'
FROM_SKETCH = 'the sketch "%s" in the model'      # where a cut file came from, when the engineer drew what the machine cuts


def role_for(process, sheet_metal=False):
    """The shop file a part made this way needs: 'dxf', 'print_3mf' or '' (a machined part or a cut tube is made from the
    STEP). A plate that is cut and then machined still starts from its cut file."""
    if sheet_metal:
        return 'dxf'
    if processes.kind(process) == 'printed':
        return 'print_3mf'
    return 'dxf' if processes.is_plate_cut(process) else ''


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


def state(work, process, sheet_metal=False, picked='', prove=False):
    """What Save to vault does about the shop file: {'answer', 'role', 'path', 'from', 'problem', 'kept', 'skipped'}.
    prove: also read the files again and compare them with the STEP, as every save does. picked: the engineer's own answer
    kept in the drawing. Without one the process note answers; 'later' and other old answers count as none given.
    'problem' stops the save until it is fixed or the answer is Not needed. 'kept': the drawing was opened from the vault
    with the vault's own model, whose shop file there is still right. 'skipped': what the window says when a part that
    is normally cut or printed from a file goes without one, or when nobody said how the part is made."""
    work = work or {}
    made, need = work.get('shop') or {}, role_for(process, sheet_metal)
    role = need or ('dxf' if (made.get('dxf') or {}).get('path') else '')
    out = {'answer': NONE, 'role': role, 'path': '', 'from': '', 'problem': '', 'kept': False,
           'skipped': ''}
    if need and picked == NONE:
        out['skipped'] = 'This part is %s, but no %s goes along. The approver sees "not needed".' % (
            'bent' if sheet_metal else 'printed' if need == 'print_3mf' else 'cut', {'dxf': 'cut file', 'print_3mf': '3D print file'}[need])
    elif not (process or sheet_metal or picked == MADE):
        out['skipped'] = ('The process note is empty, so no shop file goes along. Fill it in above if this part is '
                          'cut or printed.')
    if not role or picked == NONE or not (need or picked == MADE):
        return out
    out['answer'] = MADE
    if (work.get('handover') or {}).get('shop_files') == MADE:
        return dict(out, kept=True)
    got = made.get(role)
    out['problem'] = _problem(got, work.get('step'), prove)
    if not out['problem']:
        out.update(path=got['path'], **{'from': got.get('from') or ''})
    return out


def blockers(found):
    """The line that stops Save to vault, or []."""
    if not found or not found['problem']:
        return []
    return ['%s: %s. If the shop does not need this file, pick Not needed under Shop files'
            % (LABELS[found['role']], found['problem'])]


def check_answer(value):
    if value not in [k for k, _label in CHOICES]:
        raise ValueError('shop files are one of: %s' % ', '.join(label for _k, label in CHOICES))
    return value
