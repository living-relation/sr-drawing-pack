"""The SR Drawing button's steps inside Fusion, one Fusion event each, always in this order (ADR-072):

  prepare  read components (number and description from the file name where Fusion's fields are blank), take part
           numbers for blank made parts, read them back, run the drawing checks
  list     visible bodies, placements and title fields (fusion_read.list_step, via sheet_job)
  capture  the STEP (the views are drawn from it) + bom.json + the F3D archive (P10a) for Save to vault
  done     the caller starts generate_sheet, which draws the views from the STEP, builds the sheet and opens
           the editor

Plain Python: Fusion comes in as `side`, an object with records(), write_numbers(numbers), vault() ->
(client, user, note), export_step(path), export_f3d(path), write_sidecar(step_path) and `reader` (fusion_read). Never sleeps or polls.
"""
import os

import sheet_job
from srdp_lifecycle import flow, part_numbers, preflight

ORDER = ('prepare', 'list', 'capture', 'done')


def fresh_state():
    return {'phase': 'prepare', 'start': 0}


def step(state, work, side, render_mode='Exact Lines'):
    """Run the next step. Returns the new state; phase 'done' means the read is finished."""
    os.makedirs(work, exist_ok=True)
    phase = state.get('phase')
    if phase == 'prepare':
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
    raise ValueError('the drawing read is already finished')
