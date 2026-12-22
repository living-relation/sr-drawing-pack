"""The SR Drawing button's steps inside Fusion, one Fusion event each, always in this order (ADR-072):

  prepare  read components (number and description from the file name where Fusion's fields are blank), take part
           numbers for blank made parts, read them back, run the drawing checks
  approve  only when a name breaks ADR-090: the add-in shows the new names and the engineer approves (ADR-169)
  rename   the approved names, numbers and descriptions go into Fusion; read back and checked again
  list     visible bodies, placements and title fields (fusion_read.list_step, via sheet_job)
  capture  the STEP (the views are drawn from it) + bom.json + the F3D archive (P10a) for Save to vault
  done     the caller starts generate_sheet, which draws the views from the STEP, builds the sheet and opens
           the editor

Plain Python: Fusion comes in as `side`, an object with records(), write_numbers(numbers), vault() ->
(client, user, note), export_step(path), export_f3d(path), write_sidecar(step_path), `reader` (fusion_read),
read_some() -> (read, in all) for the slow fields, and rename_file(new), file_renamed(new), rename_part(id, new).
Reading and renaming go part by part, so Fusion stays awake; progress(state) says where it is. Never sleeps.
"""
import os
import time

import sheet_job
from srdp_lifecycle import flow, naming, part_numbers, preflight

ORDER = ('prepare', 'approve', 'rename', 'list', 'capture', 'done')


FILE_NAME_WAIT_S = 5.0      # how long Fusion may take to show a renamed file


def progress(state):
    """One line for Fusion's status bar while the next step runs."""
    phase, of = state.get('phase'), state.get('of')
    if phase == 'prepare':
        return 'SR Drawing: reading part %d of %d' % (state['start'] + 1, of) if of else 'SR Drawing: reading the parts'
    if phase == 'rename':
        return 'SR Drawing: renaming part %d of %d' % (min(state['start'] + 1, len(state['approved'])),
                                                       len(state['approved']))
    return {'list': 'SR Drawing: reading the model',
            'capture': 'SR Drawing: saving the model for the drawing'}.get(phase, '')


def fresh_state():
    return {'phase': 'prepare', 'start': 0}


def answered(state, descriptions):
    """The state after the engineer answered 'approve'. descriptions: {component id: text}, or None when they said no:
    the drawing is still made, and its checks say which names stop Save to vault."""
    approved = {}
    for row in state['rows'] if descriptions else []:
        text = naming.tidy(descriptions[row['id']])
        approved[row['id']] = {'name': naming.new_name(row['number'], text), 'number': row['number'],
                               'description': text, 'around': row.get('around') or [],
                               'is_root': bool(row.get('is_root'))}
    return {'phase': 'rename', 'start': 0, 'approved': approved} if approved else {'phase': 'list', 'start': 0}


def step(state, work, side, render_mode='Exact Lines'):
    """Run the next step. Returns the new state; phase 'done' means the read is finished."""
    os.makedirs(work, exist_ok=True)
    phase = state.get('phase')
    if phase == 'prepare':
        if hasattr(side, 'read_some'):
            read, parts = side.read_some()
            if read < parts:
                return {'phase': 'prepare', 'start': read, 'of': parts}
        records = part_numbers.with_name_fields(side.records())     # number + description from the file name
        client, user, note = side.vault()
        numbered = flow.auto_part_numbers(records, client, user, side.write_numbers)
        if numbered['numbers']:
            records = part_numbers.with_name_fields(side.records())  # read back what Fusion kept
        flow.write_work(work, {
            'records': records,
            'checks': preflight.check(records),
            'numbers': numbered['numbers'],
            'number_problems': numbered['problems'],
            'vault_note': note or numbered['vault_note'],
            'render_mode': render_mode,
            'step': None, 'bom_json': None, 'f3d': None, 'capture_problems': [],
        })
        rows = naming.proposals(records) if hasattr(side, 'rename_part') else []
        return {'phase': 'approve', 'rows': rows} if rows else {'phase': 'list', 'start': 0}
    if phase == 'rename':
        approved, at = state['approved'], state['start']
        problems = list(state.get('problems') or [])
        ids = sorted(approved, key=lambda cid: not approved[cid].get('is_root'))      # the design's own file first
        if at < len(ids):
            new = approved[ids[at]]
            if new.get('is_root') and 'asked' not in state:
                refused = side.rename_file(new)
                return dict(state, asked=time.monotonic(), problems=problems + refused, start=at + bool(refused))
            if new.get('is_root') and not side.file_renamed(new) and time.monotonic() - state['asked'] < FILE_NAME_WAIT_S:
                return state
            return dict(state, start=at + 1, problems=problems + side.rename_part(ids[at], new))
        records = part_numbers.with_name_fields(side.records())
        data = flow.load_work(work)
        data.pop('folder', None)
        flow.write_work(work, dict(data, records=records, checks=preflight.check(records),
                                   number_problems=data['number_problems'] + list(problems or [])))
        return {'phase': 'list', 'start': 0}
    if phase == 'list':
        nxt, _result = sheet_job.one_step(state, work, side.reader)
        return {'phase': 'capture', 'start': 0} if nxt['phase'] == 'ready' else nxt
    if phase == 'capture':
        data = flow.load_work(work)
        cap = flow.capture_vault_inputs(work, data['records'], side.export_step, side.write_sidecar,
                                        getattr(side, 'export_f3d', None))
        data.pop('folder', None)
        data.update(step=cap['step'], bom_json=cap['bom_json'], f3d=cap.get('f3d'), capture_problems=cap['problems'])
        flow.write_work(work, data)
        return {'phase': 'done', 'start': 0}
    if phase == 'approve':
        raise ValueError('waiting for the engineer: call answered() first')
    raise ValueError('the drawing read is already finished')
