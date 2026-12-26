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
  shop     a part's shop files (ADR-311). The add-in makes them inside a command Fusion drops, so the design stays as it was,
           and hands them over as state['made']
  done     nothing left to read

The caller starts generate_sheet, which draws the views from the STEP, builds the sheet and opens the editor, as soon
as the capture is done (sheet_ready).

Plain Python: Fusion comes in as `side`, an object with records(), write_numbers(numbers), vault() ->
(client, user, note), file() -> the saved design's file id or '', export_step(path), export_f3d(path), export_shop(folder, name), write_sidecar(step_path), `reader` (fusion_read),
locked() -> why SR Drawing may not write into the design, settle() after the numbers are in (ADR-203, ADR-219),
read_some() -> (read, in all) for the slow fields, rename_file(new), file_renamed(new), rename_part(id, new) and
write_material(id, name).
Reading and renaming go part by part, so Fusion stays awake; progress(state) says where it is. Never sleeps.
"""
import os
import time

import sheet_job
from srdp_lifecycle import copies, existing, flow, materials, naming, part_numbers, preflight, shopfiles, vault_sync
from srdp_lifecycle.own_record import WAIT
from srdp_lifecycle.vault_client import VaultError

ORDER = ('prepare', 'approve', 'rename', 'number', 'split', 'split_ask', 'list', 'capture', 'shop', 'done')


CLOUD_WAIT_S = 45.0         # how long Fusion's cloud may take to know a new file, about 20 s after its first save (2026-12-24)
FILE_NAME_WAIT_S = 5.0      # how long Fusion may take to show a renamed file

NOT_SAVED = 'This design is not saved in Fusion yet, so it got no part number and the drawing is a DRAFT. Save the design, ' \
            'then click Rebuild.'


def progress(state):
    """One line for Fusion's status bar while the next step runs."""
    phase, of = state.get('phase'), state.get('of')
    if phase == 'prepare':
        return 'SR Drawing: reading part %d of %d' % (state['start'] + 1, of) if of else 'SR Drawing: reading the parts'
    if phase == 'rename':
        return 'SR Drawing: renaming part %d of %d' % (min(state['start'] + 1, len(state['approved'])),
                                                       len(state['approved']))
    if phase == 'solids':
        return 'SR Drawing: putting solids in components of their own'
    if phase == 'split' and state.get('saving'):
        return 'SR Drawing: saving the design in Fusion'
    if phase == 'split' and state.get('go') and state['start'] >= len(state['parts']):
        return 'SR Drawing: putting the part numbers into the new files'
    if phase == 'split' and state.get('go'):
        return 'SR Drawing: making part %d of %d its own Fusion file' % (min(state['start'] + 1, len(state['parts'])),
                                                                        len(state['parts']))
    if phase == 'number' and state['numbers']:
        return 'SR Drawing: writing the part numbers, %d to go' % len(state['numbers'])
    return {'number': 'SR Drawing: checking part numbers and descriptions', 'list': 'SR Drawing: reading the model',
            'capture': 'SR Drawing: saving the model for the drawing', 'shop': 'SR Drawing: making the shop files'}.get(phase, '')


def keep_stamp(work, stamp, moved):
    """Note in the finished read what the design looked like (model_stamp, ADR-298). moved: it was changed while it was read,
    so the read may mix two models: Save to vault waits for a Rebuild."""
    data = flow.load_work(work)
    data.pop('folder', None)
    flow.write_work(work, dict(data, model_stamp=stamp, model_moved=bool(moved)))


def shop_place(work):
    """(folder, name without an ending) of the shop files: beside the STEP they belong to."""
    folder, name = os.path.split(flow.load_work(work)['step'])
    return folder, os.path.splitext(name)[0]


def sheet_ready(state):
    """True once: the step that just ran was the last one the sheet needs."""
    return state['phase'] == 'done'


class Refused(Exception):
    """The words confirmed in the Save to vault window can't go into Fusion; nothing was changed."""


def fresh_state(words=None):
    """words: {'number', 'description'} as confirmed in the Save to vault window (ADR-339). They go into the design's file name and
    properties without another question, and everything is read and made new after that."""
    return dict({'phase': 'prepare', 'start': 0}, **({'words': words} if words else {}))


def _confirmed(state, side, read, locked):
    """The rename step for the words confirmed in the Save to vault window."""
    words, first = state['words'], read[0]
    number, text = words['number'], naming.tidy(words['description'])
    if locked:
        raise Refused(locked)
    used = '' if number == first.get('part_number') or not hasattr(side, 'number_used') else side.number_used(number)
    if used:
        raise Refused('The number %s is in use already %s.' % (number, used))
    return {'phase': 'rename', 'start': 0, 'numbers': {}, 'approved': {first['id']: {
        'name': naming.new_name(number, text), 'number': number, 'description': text, 'around': first.get('around') or [],
        'is_root': True}}}


def a_copy(state):
    """True when the approval window is for a copy of a vault model that is to become a new part (ADR-337). Without a yes there is
    no drawing."""
    return any(row.get('copy_of') for row in state.get('rows') or [])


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
    told = {row['id']: row['vault_material'] for row in state['rows'] if answer and row.get('vault_material')}
    picked.update(told)         # sparkCAD's material replaces the one in Fusion (ADR-224)
    after = {'numbers': numbers, 'materials': picked, 'replace': sorted(told)}
    if approved:
        return dict(after, phase='rename', start=0, approved=approved)
    return dict(after, phase='number', start=0)


SPLIT_WAIT_S = 60.0     # how long Fusion may take to save one new file (about 10 s each in work Fusion, 2026-12-22)
SAVE_WAIT_S = 120.0     # how long the design's own save after a split may take to reach Fusion's cloud
KEEP_WAIT_S = 15.0      # Fusion's cloud numbers a new file by itself in the first seconds and overwrites ours
KEEP_AGAIN_S = 5.0      # between two looks at the numbers in the new files
KEEP_LOOKS = 6
NAMED_LEFT = 5          # parts named in the note after a stopped split


def _written(state, done, problems):
    """The state after one write: done, with what went wrong; or the same step again while Fusion's cloud is not ready for
    the part (own_record.WAIT). Each step is an event of its own, so Fusion works on in between. A cloud that does not
    get ready is waited for once, not for every part."""
    late = state.get('cloud_late', False)
    if any(WAIT in str(p) for p in problems) and not late:
        since = state.get('cloud_since') or time.monotonic()
        if time.monotonic() - since < CLOUD_WAIT_S:
            return dict(state, cloud_since=since)
        late = True
    return dict(done, problems=list(state.get('problems') or []) + list(problems), cloud_since=None, cloud_late=late)


def _records(side, data):
    """The parts as they stand in Fusion now; a number this vault never gave out still counts as none (ADR-325), and so does another
    file's (ADR-344)."""
    return part_numbers.with_name_fields(part_numbers.not_of_others(part_numbers.without(side.records(), data.get('not_given') or ()),
                                                                    data.get('others') or {}))


def _not_kept(records, wanted):
    """What stops Save to vault when Fusion's properties do not read back as they were written (ADR-337). A number that did not
    stay stops it already (part_numbers.shared_notes). wanted: {part id: description}."""
    return ['%s: the description in Fusion\'s properties is "%s", not "%s". Type it there, then click SR Drawing again' % (
        r.get('name') or '', r.get('description') or '', wanted[r['id']])
        for r in records if r.get('id') in wanted and naming.tidy(r.get('description')) != wanted[r['id']]]


def _renumbered(records, numbers):
    """What the drawing checks say about a part that gets a new number in place of one from another vault (ADR-325), and
    about a design that is a copy: only the design itself is named, not every part inside its file."""
    out = []
    for r in records:
        new, name = numbers.get(r['id']), r.get('name') or ''
        if new and r.get('not_given'):
            out.append((name, flow.NOT_GIVEN % r['not_given'] + 'it gets %s now' % new))
        elif new and r.get('others_number'):
            out.append((name, flow.OTHERS % (r['others_number'], r['others_file'], new)))
        elif new and r.get('is_root') and r.get('copy_of'):
            out.append((name, flow.COPY_OF % (r['copy_of'], new)))
    return out


def split_parts(records):
    """The parts and sub-assemblies that live only inside this file and stop Save to vault (ADR-213), as the split
    needs them: [{'id', 'name', 'description', 'around'}]. An imported part is one part, with the components that only
    hold it in 'around' (ADR-174). SR Fastener hardware stays inside."""
    return [{'id': r['id'], 'name': r.get('name') or '', 'description': r.get('description') or '',
             'around': r.get('around') or []}
            for r in (records or [])[1:] if r.get('in_file') and not r.get('fastener_pn')]


def solids_question(state):
    """What the engineer is asked when a part has a solid of its own beside the parts in it (ADR-316)."""
    lines = ['  %s: %s of its own, and in it %s' % (p['name'], '%d solids' % p['solids'] if p['solids'] > 1 else 'a solid',
                                                   flow.named(p['holds'])) for p in state['parts']]
    return ('A parts list can\'t count %s right, because %s both a part and a holder of other parts:\n\n%s%s\n\n'
            'Put the solid in a component of its own now, at the same place? Several solids in one part stay together as '
            'one part. The new part gets a number of its own; what held it keeps its number and becomes a sub-assembly.\n\nNo: nothing changes and the drawing is still made, but '
            'Save to vault stays blocked.') % (
        'this' if len(lines) == 1 else 'these', 'it is' if len(lines) == 1 else 'each is',
        '\n'.join(lines[:10]), '\n  and %d more' % (len(lines) - 10) if len(lines) > 10 else '')


def solids_answered(state, yes):
    """The state after the engineer answered 'solids_ask': Yes moves them, then the parts are read again from the start."""
    if yes:
        return dict(state, phase='solids')
    return dict(fresh_state(), solids=[])


def _solids(state, side):
    """One step of moving own solids out: one part a step. What Fusion refuses is said and leaves that part as it was."""
    parts, at, problems = state['parts'], state.get('start') or 0, list(state.get('problems') or [])
    if at == len(parts):
        return dict(fresh_state(), solids=problems)
    try:
        side.solids_out(parts[at]['id'])
    except Exception as e:  # noqa: BLE001 - said in the editor; the drawing is still made
        problems.append('%s: its own solid was not put in a component of its own (%s). Look at the part in Fusion before '
                        'you save.' % (parts[at]['name'], flow._first_line(e)))
    return dict(state, start=at + 1, problems=problems)


def split_question(state):
    """What the engineer is asked before anything is split (ADR-214)."""
    names = [p['name'] for p in state['parts']]
    return ('%d part%s only inside this Fusion file, and the vault takes only parts that are files of their own:\n\n'
            '%s%s\n\nMake each one its own Fusion file now, linked in at the same place? The new files go in this '
            'design\'s folder. Joints to these parts may have to be made again. When all are done, the design is saved in '
            'Fusion, with your other changes in it.\n\nNo: the drawing is still made, '
            'but Save to vault stays blocked.') % (
        len(names), ' lives' if len(names) == 1 else 's live', '\n'.join('  ' + n for n in names[:10]),
        '\n  and %d more' % (len(names) - 10) if len(names) > 10 else '')


def split_answered(state, yes):
    """The state after the engineer answered 'split_ask'."""
    return dict(state, phase='split', start=0, go=True, problems=[]) if yes else {'phase': 'list', 'start': 0}


def split_stopped(parts, at, why):
    """What the engineer reads when the split stops at parts[at] (ADR-214): what is unchanged, what is done, what to do."""
    name, left = parts[at]['name'], [p['name'] for p in parts[at:]]
    if at == 0:
        return ('No part was made its own file, and the design is unchanged: %s (%s). Save to vault stays blocked. '
                'Click SR Drawing to try again. A file named %s may still show up in the design\'s folder; nothing '
                'uses it.' % (why, name, name))
    return ('%d of %d parts are now linked files of their own. Stopped at %s: %s. Still inside this file: %s. Click SR '
            'Drawing again to go on with these. The design is not saved yet: save it in Fusion to keep the linked files, or '
            'close the design without saving to take the split back.'
            % (at, len(parts), name, why, ', '.join(left[:NAMED_LEFT]) +
               (' and %d more' % (len(left) - NAMED_LEFT) if len(left) > NAMED_LEFT else '')))


def _keep_numbers(state, side):
    """One step of putting each part's number and description into its new file: the next state, or None when all are
    in. The first look goes through every new file and writes what is not there; the next ones only through the files that were
    written in the look before (62 files took 11 minutes with every look at all of them, work Fusion 2026-12-25)."""
    names = side.split_to_keep() if hasattr(side, 'split_to_keep') else []
    keep = dict(state.get('keep') or {'at': 0, 'looks': 0, 'wrote': [], 'from': time.monotonic() + KEEP_WAIT_S})
    problems = list(state.get('problems') or [])
    if not names or keep.get('done'):
        return None
    if time.monotonic() < keep['from']:
        return dict(state, keep=keep)
    todo = keep.get('todo') or list(range(len(names)))
    name = names[todo[keep['at']]]
    try:
        if not side.split_keep(todo[keep['at']]):
            keep['wrote'] = keep['wrote'] + [todo[keep['at']]]
    except Exception as e:  # noqa: BLE001 - said in the editor; the other files still get theirs
        text = ('%s: its new file did not take its part number and description (%s). Type them in that file\'s '
                'properties in Fusion.' % (name, flow._first_line(e)))
        problems += [] if text in problems else [text]
    keep['at'] += 1
    if keep['at'] == len(todo):
        looks = keep['looks'] + 1
        if keep['wrote'] and looks >= KEEP_LOOKS:
            problems.append('Fusion kept its own part number in the new file of: %s. Type the right one in that file\'s '
                            'properties in Fusion.' % ', '.join(names[i] for i in keep['wrote']))
        keep = {'at': 0, 'looks': looks, 'wrote': [], 'todo': keep['wrote'], 'from': time.monotonic() + KEEP_AGAIN_S,
                'done': not keep['wrote'] or looks >= KEEP_LOOKS}
    return dict(state, keep=keep, problems=problems)


def _save_split(state, side):
    """One step of saving the design once after a finished split: (the next state or None when it is over, problems).
    Until then Fusion's file still holds the parts inside, and nothing uses the new files. The save lock's rule holds."""
    if not state.get('saving'):
        try:
            why = side.save_design()
        except Exception as e:  # noqa: BLE001 - said in the editor; the drawing is still made
            why = flow._first_line(e)
        if why:
            return None, ['The parts are linked files now, but the design is not saved in Fusion: %s Save the design in '
                          'Fusion too, or its file keeps the old version with the parts inside.' % (why.rstrip('. ') + '.')]
        return dict(state, saving=time.monotonic()), []
    if side.design_saved():
        return None, []
    if time.monotonic() - state['saving'] < SAVE_WAIT_S:
        return state, []
    return None, ['The parts are linked files now, but Fusion did not finish saving the design in %d s. Look whether it is '
                  'saved, and save it in Fusion if not.' % SAVE_WAIT_S]


def _split(state, work, side):
    """One step of the split (ADR-214): ask first; then per part, deepest first: save it as its own file, wait for
    Fusion, put the linked file where it was. A part is changed only once its new file is in Fusion's folder, so a save
    that fails or never finishes leaves the design as it was. The first failure stops the split; what is done stays,
    unsaved. A finished split is saved in Fusion once, after its numbers are in."""
    if not state.get('go'):
        data = flow.load_work(work)
        parts = split_parts(data['records']) if hasattr(side, 'split_save') and side.file() else []
        if not parts or (hasattr(side, 'locked') and side.locked()):
            return {'phase': 'list', 'start': 0}
        by_id = {p['id']: p for p in parts}
        return {'phase': 'split_ask', 'parts': [by_id[cid] for cid in side.split_order(list(by_id))]}
    parts, at, problems = state['parts'], state['start'], list(state.get('problems') or [])
    if at < len(parts) and not problems:
        part = parts[at]
        try:
            if 'asked' not in state:
                side.split_save(part)
                return dict(state, asked=time.monotonic())
            if not side.split_saved():
                if time.monotonic() - state['asked'] < SPLIT_WAIT_S:
                    return state
                raise RuntimeError('Fusion did not finish saving the new file in %d s' % SPLIT_WAIT_S)
        except Exception as e:  # noqa: BLE001 - said in the editor; the rest of the drawing is still made
            problems.append(split_stopped(parts, at, flow._first_line(e)))
            state = dict(state, stopped=True)
        else:
            try:
                wrong = list(side.split_swap(part))
            except Exception as e:  # noqa: BLE001
                wrong = ['%s: not turned into a linked file (%s)' % (part['name'], flow._first_line(e))]
            if wrong:
                state = dict(state, stopped=True)
                problems += wrong + ['The split stopped at %s; the parts after it were not touched. Click SR Drawing again '
                                     'to go on. The design is not saved yet: save it in Fusion to keep what is done, or '
                                     'close the design without saving to take the split back.' % part['name']]
        return dict({k: v for k, v in state.items() if k != 'asked'}, start=at + 1, problems=problems)
    keeping = _keep_numbers(state, side)
    if keeping is not None:
        return keeping
    if not state.get('saving') and hasattr(side, 'settle'):
        side.settle()
    if not state.get('stopped') and hasattr(side, 'save_design'):
        waiting, not_saved = _save_split(state, side)
        if waiting is not None:
            return waiting
        problems += not_saved
    data = flow.load_work(work)
    records = _records(side, data)
    data.pop('folder', None)
    flow.write_work(work, dict(data, records=records, checks=preflight.check(records),
                               number_problems=data['number_problems'] + problems))
    return {'phase': 'list', 'start': 0}


def step(state, work, side, render_mode='Exact Lines'):
    """Run the next step. Returns the new state; phase 'done' means the read is finished."""
    os.makedirs(work, exist_ok=True)
    phase = state.get('phase')
    if phase == 'prepare':
        if hasattr(side, 'read_some'):
            read, parts = side.read_some()
            if read < parts:
                return dict(state, start=read, of=parts)
        design_id = side.file()
        if design_id and not design_id.startswith('urn:'):      # a path: the first save is still on its way to the cloud
            since = state.get('upload_since') or time.monotonic()
            if time.monotonic() - since < CLOUD_WAIT_S:
                return dict(state, upload_since=since)
        read = side.records()
        existing.let_go((read or [{}])[0].get('copy_of'), design_id)
        client, user, note = side.vault()
        locked = side.locked() if hasattr(side, 'locked') else ''     # not checked out by this engineer (ADR-203)
        if locked:
            client, note = None, 'Nothing was changed in Fusion. ' + locked
        elif not design_id:         # closed without saving, it would take its numbers with it (ADR-207)
            client, note = None, note or NOT_SAVED
        ours = [r for r in flow.mixed(read) if r.get('is_root') or r.get('in_file')]
        if ours and 'solids' not in state and design_id and not locked and hasattr(side, 'solids_out'):
            return {'phase': 'solids_ask', 'start': 0,          # before a number is taken for it
                    'parts': [{'id': r['id'], 'name': r.get('name') or r.get('fusion_name') or '', 'solids': r['solids'],
                               'holds': r['holds_parts']} for r in ours]}
        foreign = set()
        words = state.get('words')
        after = _confirmed(state, side, read, locked) if words else None
        typed = words['number'] if words else copies.typed_number(read[0], client, design_id) if read else ''
        if typed:                   # the engineer gave the new part its number in Fusion's properties (ADR-337)
            read = [dict(read[0], part_number=typed)] + read[1:]
        if client is not None:
            try:
                foreign = part_numbers.never_given(read, client, existing.numbers(design_id).values())
            except VaultError as e:         # no clear answer: a part of ours must not get a second number (ADR-325)
                client, design_id, note = None, '', 'No part numbers were taken: %s.' % str(e).rstrip('.')
        read = part_numbers.without(read, foreign)
        others = side.other_files(read) if client is not None and hasattr(side, 'other_files') else {}
        read = part_numbers.not_of_others(read, others)
        # number + description from the file name where Fusion's fields are blank
        numbered = flow.auto_part_numbers(part_numbers.with_name_fields(read), client, user, design_id=design_id,
                                          used=getattr(side, 'number_used', None), foreign=foreign)
        # written once, with the new name (a write takes Fusion seconds)
        numbers = {} if locked else dict(part_numbers.lost_numbers(read), **numbered['numbers'])
        records = part_numbers.with_name_fields([dict(r, part_number=numbers.get(r['id'], r['part_number']))
                                                 for r in read])
        if records and records[0].get('copy_of'):
            records = copies.mark(records, vault_sync.told(client)[0])
        said, drives, card_materials = vault_sync.card(client)
        records = vault_sync.mark(records, said, drives)
        changes = vault_sync.material_changes(records, card_materials,
                                              getattr(side, 'has_material', lambda name: False))
        records = vault_sync.mark_materials(records, changes)
        flow.write_work(work, {
            'records': records,
            'checks': preflight.check(records),
            'numbers': numbers, 'not_given': sorted(foreign), 'others': others,
            'number_problems': (state.get('solids') or []) + numbered['problems'] + _renumbered(read, numbers) + part_numbers.shared_notes(read),
            'vault_note': note or numbered['vault_note'],
            'vault_descriptions': vault_sync.kept(records, said), 'vault_drives': drives, 'vault_materials': changes,
            'render_mode': render_mode,
            'step': None, 'bom_json': None, 'f3d': None, 'capture_problems': [],
        })
        rows = materials.ask_rows(records, naming.proposals(records)) if hasattr(side, 'rename_part') and not locked else []
        if after:
            existing.keep_numbers(design_id, {read[0]['id']: words['number']})
            return dict(after, numbers={cid: n for cid, n in numbers.items() if cid != read[0]['id']})
        if rows:
            rows = [dict(row, writes_number=row['id'] in numbers) for row in rows]
            return {'phase': 'approve', 'rows': rows, 'numbers': numbers}
        # a copy that got its number in SR BOM is settled as its own model in that step too, with nothing left to write
        own = not locked and any(r.get('numbered_here') for r in read[:1])
        return {'phase': 'number' if numbers or own else 'split', 'start': 0, 'numbers': numbers}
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
            return _written(state, dict(state, start=at + 1), side.rename_part(ids[at], new))
        return {'phase': 'number', 'start': 0, 'numbers': state.get('numbers') or {}, 'problems': problems,
                'wanted': {cid: new['description'] for cid, new in approved.items()},
                'materials': state.get('materials') or {}, 'replace': state.get('replace') or [],
                'cloud_late': state.get('cloud_late', False)}
    if phase == 'number':
        left, problems = dict(state['numbers']), list(state.get('problems') or [])
        if left:
            cid = next(iter(left))
            how = {'anew': True} if cid in (flow.load_work(work).get('others') or {}) else {}
            return _written(state, dict(state, numbers=left), side.write_numbers({cid: left.pop(cid)}, **how) or [])
        picked = dict(state.get('materials') or {})
        if picked:
            why = side.locked() if hasattr(side, 'locked') else ''      # checked in again while the window was open
            if why:
                return dict(state, materials={}, problems=problems + ['No material was written. ' + why])
            cid = next(iter(picked))
            name = picked.pop(cid)
            refused = (side.write_material(cid, name, True) if cid in (state.get('replace') or []) else
                       side.write_material(cid, name)) or []
            return _written(state, dict(state, materials=picked), refused)
        if hasattr(side, 'settle'):
            side.settle()
        data = flow.load_work(work)
        records = vault_sync.mark(_records(side, data), data.get('vault_descriptions'),
                                  data.get('vault_drives', False))
        records = vault_sync.mark_materials(records, data.get('vault_materials'))
        data.pop('folder', None)
        flow.write_work(work, dict(data, records=records, checks=preflight.check(records),
                                   not_kept=_not_kept(records, state.get('wanted') or {}),
                                   number_problems=data['number_problems'] + problems))
        return {'phase': 'split', 'start': 0}
    if phase == 'solids':
        return _solids(state, side)
    if phase == 'solids_ask':
        raise ValueError('waiting for the engineer: call solids_answered() first')
    if phase == 'split':
        return _split(state, work, side)
    if phase == 'split_ask':
        raise ValueError('waiting for the engineer: call split_answered() first')
    if phase == 'list':
        nxt, _result = sheet_job.one_step(state, work, side.reader)
        return {'phase': 'capture', 'start': 0} if nxt['phase'] == 'ready' else nxt
    if phase == 'capture':
        data = flow.load_work(work)
        cap = flow.capture_vault_inputs(work, data['records'], side.export_step, side.write_sidecar,
                                        getattr(side, 'export_f3d', None))
        data.pop('folder', None)
        data.update(step=cap['step'], bom_json=cap['bom_json'], f3d=cap.get('f3d'), f3d_problem=cap.get('f3d_problem') or '',
                    shop={}, capture_problems=cap['problems'])
        flow.write_work(work, data)
        a_part = cap['step'] and not data['records'][0].get('has_children')
        return {'phase': 'shop' if a_part and hasattr(side, 'export_shop') else 'done', 'start': 0}
    if phase == 'shop':
        made = state['made'] if 'made' in state else side.export_shop(*shop_place(work))
        data = flow.load_work(work)
        data.pop('folder', None)
        flow.write_work(work, dict(data, shop=shopfiles.note_made(made, data['step'])))
        return {'phase': 'done', 'start': 0}
    if phase == 'approve':
        raise ValueError('waiting for the engineer: call answered() first')
    raise ValueError('the drawing read is already finished')
