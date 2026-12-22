"""The SR Drawing button's steps inside Fusion, one Fusion event each, always in this order (ADR-072):

  prepare  read components (number and description from the file name where Fusion's fields are blank), take part
           numbers for made parts without one, run the drawing checks
  approve  only when a name breaks ADR-090 or a made part has no material: the add-in shows the new names, the
           engineer approves them and picks the materials (ADR-169, ADR-201)
  rename   the approved names, numbers and descriptions go into Fusion
  number   the numbers of parts that were not renamed and the picked materials go into Fusion; everything written is
           read back and checked
  list     visible bodies, placements and title fields (fusion_read.list_step, via sheet_job)
  capture  the STEP (the views are drawn from it) + bom.json + the F3D archive (P10a) for Save to vault
  inside   the same for each made part that lives only inside this file, one per event, so Save to vault can save it
           too (ADR-184); a part sparkCAD has from its own design is left alone
  done     nothing left to read

The caller starts generate_sheet, which draws the views from the STEP, builds the sheet and opens the editor, as soon
as the capture is done (sheet_ready); the parts inside are read while the editor starts.

Plain Python: Fusion comes in as `side`, an object with records(), write_numbers(numbers), vault() ->
(client, user, note), file() -> the saved design's file id or '', export_step(path), export_f3d(path), write_sidecar(step_path), `reader` (fusion_read),
locked() -> why the design may not be changed, settle() after the numbers are in (ADR-203),
read_some() -> (read, in all) for the slow fields, rename_file(new), file_renamed(new), rename_part(id, new) and
write_material(id, name).
Reading and renaming go part by part, so Fusion stays awake; progress(state) says where it is. Never sleeps.
"""
import os
import time

import sheet_job
from srdp_lifecycle import flow, materials, naming, part_numbers, preflight, vault_sync

ORDER = ('prepare', 'approve', 'rename', 'number', 'list', 'capture', 'inside', 'done')


FILE_NAME_WAIT_S = 5.0      # how long Fusion may take to show a renamed file

NOT_SAVED = 'This design is not saved in Fusion yet, so it got no part number and the drawing is a DRAFT. Save the design, ' \
            'then click SR Drawing again.'


def progress(state):
    """One line for Fusion's status bar while the next step runs."""
    phase, of = state.get('phase'), state.get('of')
    if phase == 'prepare':
        return 'SR Drawing: reading part %d of %d' % (state['start'] + 1, of) if of else 'SR Drawing: reading the parts'
    if phase == 'rename':
        return 'SR Drawing: renaming part %d of %d' % (min(state['start'] + 1, len(state['approved'])),
                                                       len(state['approved']))
    if phase == 'inside':
        return 'SR Drawing: saving part %d of %d for the vault' % (state['start'] + 1, of)
    if phase == 'number' and state['numbers']:
        return 'SR Drawing: writing the part numbers, %d to go' % len(state['numbers'])
    return {'number': 'SR Drawing: checking the names', 'list': 'SR Drawing: reading the model',
            'capture': 'SR Drawing: saving the model for the drawing'}.get(phase, '')


def sheet_ready(state):
    """True once: the step that just ran was the last one the sheet needs."""
    return state['phase'] == 'done' and not state.get('of') or state['phase'] == 'inside' and state['start'] == 0


def fresh_state():
    return {'phase': 'prepare', 'start': 0}


def answered(state, answer):
    """The state after the engineer answered 'approve'. answer: {component id: {'description', 'material'}}, or None when
    they said no: the drawing is still made, and its checks say what stops Save to vault."""
    approved = {}
    for row in state['rows'] if answer else []:
        if not row.get('rename', True):
            continue
        text = naming.tidy(answer[row['id']]['description'])
        approved[row['id']] = {'name': naming.new_name(row['number'], text), 'number': row['number'],
                               'description': text, 'around': row.get('around') or [],
                               'is_root': bool(row.get('is_root'))}
    numbers = {cid: n for cid, n in (state.get('numbers') or {}).items() if cid not in approved}
    picked = {cid: a['material'] for cid, a in (answer or {}).items() if a.get('material')}
    if approved:
        return {'phase': 'rename', 'start': 0, 'approved': approved, 'numbers': numbers, 'materials': picked}
    return {'phase': 'number', 'start': 0, 'numbers': numbers, 'materials': picked}


def step(state, work, side, render_mode='Exact Lines'):
    """Run the next step. Returns the new state; phase 'done' means the read is finished."""
    os.makedirs(work, exist_ok=True)
    phase = state.get('phase')
    if phase == 'prepare':
        if hasattr(side, 'read_some'):
            read, parts = side.read_some()
            if read < parts:
                return {'phase': 'prepare', 'start': read, 'of': parts}
        read = side.records()
        client, user, note = side.vault()
        design_id = side.file()
        locked = side.locked() if hasattr(side, 'locked') else ''     # not checked out by this engineer (ADR-203)
        if locked:
            client, note = None, 'Nothing was changed in Fusion. ' + locked
        elif not design_id:         # closed without saving, it would take its numbers with it (ADR-207)
            client, note = None, note or NOT_SAVED
        # number + description from the file name where Fusion's fields are blank
        numbered = flow.auto_part_numbers(part_numbers.with_name_fields(read), client, user, design_id=design_id)
        # written once, with the new name (a write takes Fusion seconds)
        numbers = {} if locked else dict(part_numbers.lost_numbers(read), **numbered['numbers'])
        records = part_numbers.with_name_fields([dict(r, part_number=numbers.get(r['id'], r['part_number']))
                                                 for r in read])
        said = vault_sync.told(client)
        records = vault_sync.mark(records, said)
        flow.write_work(work, {
            'records': records,
            'checks': preflight.check(records),
            'numbers': numbers,
            'number_problems': numbered['problems'] + part_numbers.shared_notes(read),
            'vault_note': note or numbered['vault_note'],
            'vault_descriptions': vault_sync.kept(records, said),
            'render_mode': render_mode,
            'step': None, 'bom_json': None, 'f3d': None, 'capture_problems': [],
        })
        rows = materials.ask_rows(records, naming.proposals(records)) if hasattr(side, 'rename_part') and not locked else []
        if rows:
            return {'phase': 'approve', 'rows': rows, 'numbers': numbers}
        return {'phase': 'number' if numbers else 'list', 'start': 0, 'numbers': numbers}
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
        return {'phase': 'number', 'start': 0, 'numbers': state.get('numbers') or {}, 'problems': problems,
                'materials': state.get('materials') or {}}
    if phase == 'number':
        left, problems = dict(state['numbers']), list(state.get('problems') or [])
        if left:
            cid = next(iter(left))
            problems += list(side.write_numbers({cid: left.pop(cid)}) or [])
            return dict(state, numbers=left, problems=problems)
        picked = dict(state.get('materials') or {})
        if picked:
            why = side.locked() if hasattr(side, 'locked') else ''      # checked in again while the window was open
            if why:
                return dict(state, materials={}, problems=problems + ['No material was written. ' + why])
            cid = next(iter(picked))
            problems += list(side.write_material(cid, picked.pop(cid)) or [])
            return dict(state, materials=picked, problems=problems)
        if hasattr(side, 'settle'):
            side.settle()
        data = flow.load_work(work)
        records = vault_sync.mark(part_numbers.with_name_fields(side.records()), data.get('vault_descriptions'))
        data.pop('folder', None)
        flow.write_work(work, dict(data, records=records, checks=preflight.check(records),
                                   number_problems=data['number_problems'] + problems))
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
        parts = flow.inside_parts(data['records']) if hasattr(side, 'inside') and cap['step'] else []
        if not parts:
            return {'phase': 'done', 'start': 0}
        flow.write_inside(work, len(parts), 0, [])
        return {'phase': 'inside', 'start': 0, 'of': len(parts)}
    if phase == 'inside':
        data = flow.load_work(work)
        record = flow.inside_parts(data['records'])[state['start']]
        row = flow.capture_inside(work, record, side.inside, side.vault()[0], data.get('render_mode') or '')
        at = state['start'] + 1
        flow.write_inside(work, state['of'], at, flow.load_inside(work)['rows'] + ([row] if row else []))
        return dict(state, start=at) if at < state['of'] else {'phase': 'done', 'start': 0, 'of': state['of']}
    if phase == 'approve':
        raise ValueError('waiting for the engineer: call answered() first')
    raise ValueError('the drawing read is already finished')
