"""ADR-298: Rebuild in the drawing editor reads the design that is open in Fusion again and brings the properties, the BOM
and the views onto the open drawing in one undo step. Never another design, and never by itself."""
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest

import fusion_door
import model_stamp
import test_drawing_job as tdj
from drawing_editor import fusion_link, links
from drawing_editor.fusion_link import Closed
from fake_vault import FakeVault
from srdp_lifecycle import flow
from test_existing_drawing import Side, _click, _editor, _hole_x, _note, _texts


class Fusion(object):
    """The add-in in Fusion, as the editor hears it: one design in front that the test changes."""

    def __init__(self, tmp, **model):
        self.tmp, self.model, self.reads, self.asked = tmp, model, 0, []
        self.stamp, self.moved, self.saved, self.refuse, self.gone = 's1', False, '', None, False
        self.stands = {}

    def __call__(self, what, body, timeout=None):
        self.asked.append((what, body))
        if self.gone:
            raise Closed()
        if what == 'stamp':
            return {'stamp': self.stamp}
        if what == 'saved':
            return {'stamp': self.saved}
        if what == 'status':
            return self.stands.get(body['id']) or {}
        if self.refuse:
            return self.refuse
        import drawing_job
        self.reads += 1
        work = str(self.tmp / ('rebuild%d' % self.reads))
        tdj._run(work, Side(self.tmp, **self.model))
        drawing_job.keep_stamp(work, self.stamp, self.moved)
        self.stands[body['id']] = {'state': 'done', 'text': '', 'folder': work}
        return {'started': True}


def _open(tmp_path, **model):
    """A drawing open in the editor, and its Fusion."""
    import drawing_job
    first, work = _click(tmp_path, 'one', **model)
    drawing_job.keep_stamp(work, 's1', False)
    ses = _editor(first, work)
    fusion = Fusion(tmp_path, **model)
    ses.rebuild.ask, ses.rebuild.sleep = fusion, lambda _s: None
    return ses, fusion


def _change(fusion, stamp, **model):
    fusion.model.update(model)
    fusion.model['stamp'] = fusion.stamp = stamp


# ---- the drawing follows the model ----
def test_model_and_drawing_are_edited_side_by_side(tmp_path):
    ses, fusion = _open(tmp_path)
    _note(ses, 'FIRST NOTE')
    _change(fusion, 's2', hole_x=60)
    said = ses.command('rebuild')
    assert 'problem' not in said and _hole_x(ses) == 60.0 and 'FIRST NOTE' in _texts(ses.doc)
    assert not ses.scene()['model_changed']

    _note(ses, 'SECOND NOTE')
    _change(fusion, 's3', hole_x=45, name='Plate two')
    ses.command('rebuild')
    assert _hole_x(ses) == 45.0 and ses.doc['properties']['title'].upper() == 'PLATE TWO'
    assert 'FIRST NOTE' in _texts(ses.doc) and 'SECOND NOTE' in _texts(ses.doc)


def test_views_stay_where_they_are_and_keep_their_scale(tmp_path):
    ses, fusion = _open(tmp_path)

    def places():
        return {e['id']: (e['x'], e['y'], e.get('scale'), s.get('scale')) for s in ses.doc['sheets'] for e in s['elements'] if e.get('geom')}
    top = next(e for e in ses.doc['sheets'][0]['elements'] if e.get('label') == 'TOP')
    ses.command('move_items', {'ids': [top['id']], 'dx': 6, 'dy': -4})
    before = places()
    _change(fusion, 's2', hole_x=60)
    ses.command('rebuild')
    assert places() == before


def test_a_rebuild_is_one_step_to_undo_and_undo_says_the_drawing_is_behind(tmp_path):
    ses, fusion = _open(tmp_path)
    _note(ses)
    steps, title = len(ses.undo_stack), ses.doc['properties']['title']
    _change(fusion, 's2', hole_x=60, name='Plate two')
    ses.command('rebuild')
    assert len(ses.undo_stack) == steps + 1 == len(ses.geom_undo) == len(ses.from_undo)
    ses.command('undo')
    assert _hole_x(ses) == 30.0 and ses.doc['properties']['title'] == title and 'KEEP ME' in _texts(ses.doc)
    assert ses.scene()['model_changed']
    with pytest.raises(ValueError, match='Rebuild'):
        ses.command('save_to_vault', {})
    ses.command('redo')
    assert _hole_x(ses) == 60.0 and ses.doc['properties']['title'] != title and not ses.scene()['model_changed']
    ses.command('undo')
    ses.command('undo')
    assert 'KEEP ME' not in _texts(ses.doc)


def test_rebuild_takes_the_words_of_a_newer_version_in_one_step_to_undo(tmp_path, monkeypatch):
    """ADR-330: a saved drawing keeps its words until the engineer asks for new ones."""
    from sheet2d.savedwords import printed
    ses, _fusion = _open(tmp_path)
    now = printed(ses.doc)['tolerances']
    ses.doc['words'] = {'tolerances': [now, 'OLD BLOCK', True]}
    assert 'OLD BLOCK' in _texts_drawn(ses)
    assert ses.command('rebuild')['said'].startswith('Nothing changed in the model. The words')
    assert 'words' not in ses.doc and 'OLD BLOCK' not in _texts_drawn(ses)
    ses.command('undo')
    assert 'OLD BLOCK' in _texts_drawn(ses)
    with monkeypatch.context() as m:            # its views are drawn again too: new sizes may follow, so not "Nothing changed"
        m.setattr(type(ses), 'views_old', lambda self: True)
        assert ses.command('rebuild')['said'] == 'The words are the ones this SR Tools version writes.'
    ses.doc['words'] = {'tolerances': [now, 'OLD BLOCK', False]}       # the same version, a rounded digit: nothing to say
    assert ses.command('rebuild')['said'] == 'Nothing changed in the model.'


def _texts_drawn(ses):
    from sheet2d.model import DrawingDocument
    from sheet2d.render import render_sheets
    return [it[3] for sh in render_sheets(DrawingDocument.from_dict(ses.doc)) for it in sh.items if it[0] == 'tx']


def _plan(ses, *also):
    """The page plans the exploded views of the model the editor has now; it does so by itself, a moment later."""
    ses.explode.start(wait=True)
    variants = [{'id': vid, 'label': vid, 'partIds': ['p0'], 'paths': [['p0', [[0, 0, 20]]]], 'lines': {'simple': [], 'all': []}}
                for vid in ('all',) + also]
    ses.command('explode_plan', {'plan': {'version': 1, 'model': ses.explode.sha, 'parts': 1, 'variants': variants}})
    if ses.scene()['explode']['stale']:
        ses.command('replan_exploded')


@pytest.mark.parametrize('typed', [False, True])
def test_the_exploded_views_new_plan_belongs_to_the_rebuild(tmp_path, monkeypatch, typed):
    """In work Fusion Undo took two presses on an assembly (2026-12-24): the first took back only the new plan, and nothing
    changed that anyone could see."""
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// stand-in')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    ses, fusion = _open(tmp_path)
    _plan(ses)
    vid = ses.command('place_exploded_view', {'variant': 'all', 'x': 200.0, 'y': 150.0})['id']

    def planned_for():
        return links.find_view(ses.doc, vid)[1]['explode']['step']
    steps, old = len(ses.undo_stack), planned_for()
    _change(fusion, 's2', hole_x=60)
    ses.command('rebuild')
    if typed:                                   # the plan can come after the engineer went on
        _note(ses)
    _plan(ses)
    new = planned_for()
    assert new != old and not ses.scene()['explode']['stale']
    assert len(ses.undo_stack) == steps + 1 + typed == len(ses.geom_undo) == len(ses.from_undo)
    if typed:
        ses.command('undo')
        assert 'KEEP ME' not in _texts(ses.doc) and _hole_x(ses) == 60.0
    ses.command('undo')
    assert _hole_x(ses) == 30.0 and planned_for() == old and ses.scene()['model_changed']
    ses.command('redo')
    assert _hole_x(ses) == 60.0 and not ses.scene()['model_changed']
    assert typed or planned_for() == new


def test_a_plan_without_the_view_makes_no_step_to_undo(tmp_path, monkeypatch):
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// stand-in')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    ses, fusion = _open(tmp_path)
    _plan(ses, 'g:arm')
    vid = ses.command('place_exploded_view', {'variant': 'g:arm', 'x': 200.0, 'y': 150.0})['id']
    _change(fusion, 's2', hole_x=60)
    ses.command('rebuild')
    steps = len(ses.undo_stack)
    _plan(ses)                                  # the sub-assembly is gone from the model
    assert ses.scene()['explode']['stale'] == [vid] and len(ses.undo_stack) == steps


def test_undo_of_a_change_in_the_properties_only_is_behind_too_and_rebuild_brings_it_back(tmp_path):
    ses, fusion = _open(tmp_path)
    _change(fusion, 's2', name='Plate two')
    ses.command('rebuild')
    new = ses.doc['properties']['title']
    ses.command('undo')
    assert ses.doc['properties']['title'] != new and ses.scene()['model_changed']
    fusion.gone = True                          # also without Fusion: the last read is still there
    assert 'Fusion is not open' in ses.command('rebuild')['problem']
    assert ses.doc['properties']['title'] == new and not ses.scene()['model_changed']


def test_nothing_changed_makes_no_step_to_undo(tmp_path):
    ses, fusion = _open(tmp_path)
    _note(ses)
    before, steps = json.dumps(ses.doc, sort_keys=True), len(ses.undo_stack)
    assert ses.command('rebuild') == {'said': 'Nothing changed in the model.'}
    assert json.dumps(ses.doc, sort_keys=True) == before and len(ses.undo_stack) == steps
    ses.command('undo')                         # a step from before that Rebuild is no older than the model
    assert not ses.scene()['model_changed']


def test_a_rebuild_never_says_nothing_changed_right_after_the_save_said_it_did(tmp_path):
    """Work Fusion, 2026-12-25: a part number typed over in Fusion. The part keeps its own, so the drawing stays as it was."""
    ses, fusion = _open(tmp_path)
    fusion.stamp = 's2'                         # such as the description of a part that is on no list
    assert ses.command('rebuild') == {'said': 'The model changed, but nothing that this drawing shows.'}
    assert ses.command('rebuild') == {'said': 'Nothing changed in the model.'}
    records = Side.records
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Side, 'records', lambda self: [dict(r, fusion_number='PRT-9001', number_typed=True) for r in records(self)])
        fusion.stamp = 's3'
        said = ses.command('rebuild')['said']
    assert said.startswith('Fusion shows part number PRT-9001, but this part is PRT-0001 and stays PRT-0001. It was changed by hand')
    assert ses.doc['properties']['pn'] == 'PRT-0001'


def test_a_hole_that_moved_far_is_the_engineers_to_say_and_stops_the_save(tmp_path):
    ses, fusion = _open(tmp_path)
    _change(fusion, 's2', hole_x=80)            # filled here and drilled there, or moved: the model does not say
    ses.command('rebuild')
    assert any('lost its model geometry' in t for t in ses.model_checks())
    with pytest.raises(ValueError, match='lost its model geometry'):
        ses.command('save_to_vault', {})


def test_a_typed_title_goes_and_a_note_stays(tmp_path):
    ses, fusion = _open(tmp_path)
    ses.doc['properties']['title'] = 'MY OWN TITLE'            # an older version let an engineer type it (ADR-319)
    ses.command('add_note', {'text': 'MY OWN NOTE'})
    _change(fusion, 's2', hole_x=60, name='Plate two')
    ses.command('rebuild')
    assert ses.doc['properties']['title'] == 'PLATE TWO' and _hole_x(ses) == 60.0
    assert any(n['text'] == 'MY OWN NOTE' for n in ses.doc['notes'])


def test_a_description_or_material_changed_in_fusion_reaches_the_drawing_and_the_file_name_does_not_decide(tmp_path, monkeypatch):
    """Seen in work Fusion 2026-12-25: the Description property went from Y5 to Y13, the file kept its name. The title block kept Y5 and
    Rebuild said nothing changed, while sparkCAD's card got Y13."""
    ses, fusion = _open(tmp_path, name='PLATE Y5', description='PLATE, TEXT, Y5')
    assert ses.doc['properties']['title'] == 'PLATE, TEXT, Y5'
    _change(fusion, 's2', description='Plate, text, Y13')
    assert 'The description is PLATE, TEXT, Y13 now.' in ses.command('rebuild')['said']
    _change(fusion, 's3', metal='PLA')
    assert ses.command('rebuild')['said'] == 'The material is PLA now.' and ses.doc['properties']['material'] == 'PLA'
    assert ses.doc['properties']['title'] == 'PLATE, TEXT, Y13' and ses.command('rebuild')['said'] == 'Nothing changed in the model.'
    # a drawing that still says something else is stopped
    ses.vault_client = FakeVault(str(tmp_path / 'fv'))
    monkeypatch.setattr(type(ses), '_not_checked_out', lambda self, client, number: None)
    ses.doc['properties']['title'] = 'PLATE, TEXT, Y5'
    with pytest.raises(ValueError, match='the description is PLATE, TEXT, Y5, but the model says PLATE, TEXT, Y13. Click Rebuild'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    # closed and clicked again: the drawing on this PC follows too
    ses.command('save')
    again, work = _click(tmp_path, 'later', name='PLATE Y5', description='PLATE, TEXT, Y14', metal='PLA')
    assert _editor(again, work).doc['properties']['title'] == 'PLATE, TEXT, Y14'


def test_a_drawing_never_saved_can_be_rebuilt(tmp_path):
    ses, fusion = _open(tmp_path, design='')
    _change(fusion, 's2', hole_x=60)
    assert 'problem' not in ses.command('rebuild') and _hole_x(ses) == 60.0


# ---- when it cannot ----
def test_a_closed_fusion_and_another_design_are_said_plainly_and_nothing_changes(tmp_path):
    ses, fusion = _open(tmp_path)
    before, steps = json.dumps(ses.doc, sort_keys=True), len(ses.undo_stack)     # the helper picked the process
    fusion.gone = True
    said = ses.command('rebuild')['problem']
    assert 'Fusion is not open' in said and ses.doc['properties']['source'] in said
    fusion.gone, fusion.refuse = False, {'problem': 'Another design is in front in Fusion.'}
    assert ses.command('rebuild') == {'problem': 'Another design is in front in Fusion.'}
    fusion.refuse = {'busy': True}
    assert ses.command('rebuild') == {'problem': fusion_link.BUSY}
    assert json.dumps(ses.doc, sort_keys=True) == before and len(ses.undo_stack) == steps and not ses.rebuild.now


def test_the_request_says_which_design_and_which_drawing(tmp_path):
    ses, fusion = _open(tmp_path)
    ses.command('rebuild')
    what, body = fusion.asked[0]
    assert what == 'rebuild' and body['design_id'] == 'urn:plate' and body['number'] == 'PRT-0001'
    assert body['drawing'] == ses.path and os.path.isfile(os.path.join(body['folder'], 'occurrences.json'))


def test_a_read_that_fails_or_a_fusion_that_goes_away_ends_the_wait(tmp_path):
    ses, fusion = _open(tmp_path)

    def failed(what, body, timeout=None):
        return {'started': True} if what == 'rebuild' else {'state': 'failed', 'text': 'No.'}
    ses.rebuild.ask = failed
    assert ses.command('rebuild') == {'problem': 'No.'}

    def silent(what, body, timeout=None):
        if what == 'rebuild':
            return {'started': True}
        raise Closed()
    ses.rebuild.ask = silent
    assert 'Fusion is not open' in ses.command('rebuild')['problem']


def test_a_question_that_waits_in_fusion_is_no_closed_fusion(tmp_path):
    """Seen in work Fusion: a question of Fusion's own stops SR Tools too, and the editor said that Fusion is not open."""
    ses, fusion = _open(tmp_path)
    _change(fusion, 's2')
    real, asked, shown = ses.rebuild.ask, [], []

    def held(what, body, timeout=None):
        if what == 'status':
            asked.append(what)
            shown.append(ses.rebuild.now)
            if len(asked) <= fusion_link.LOST + 3:
                raise fusion_link.Held()
        return real(what, body)
    ses.rebuild.ask = held
    assert 'problem' not in ses.command('rebuild')
    assert fusion_link.HELD in shown and not ses.rebuild.now

    def never(what, body, timeout=None):
        raise fusion_link.Held()
    ses.rebuild.ask = never
    assert ses.command('rebuild')['problem'].startswith(fusion_link.BUSY)
    with pytest.raises(ValueError, match='Fusion is busy or shows a window'):
        ses.rebuild.changed_since()


def _held_door(tmp_path, monkeypatch):
    """An address where somebody listens and nobody answers, as SR Tools while a Yes/No box is open in Fusion."""
    line = socket.create_server(('127.0.0.1', 0), backlog=5)
    (tmp_path / 'fusion.json').write_text(json.dumps({'port': line.getsockname()[1], 'token': 't'}))
    monkeypatch.setattr(fusion_link, 'STATUS_S', 0.05)
    monkeypatch.setattr(fusion_link, 'POLL_S', 0.01)
    rebuild = fusion_link.Rebuild(None)
    rebuild.ask = lambda what, body, timeout=None: (
        {'started': True} if what == 'rebuild' else fusion_link.ask(what, body, timeout, folder=str(tmp_path)))
    out = {}

    def run():
        try:
            out['folder'] = rebuild._read({})
        except Exception as e:      # noqa: BLE001 - looked at below
            out['error'] = e
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    time.sleep(1.0)                 # 16 short questions would have come by now
    return line, rebuild, thread, out


def test_a_box_left_open_in_fusion_has_one_question_waiting_and_goes_on_after_the_answer(tmp_path, monkeypatch):
    """Seen in work Fusion: after 40 seconds the line was full, Windows refused the next question, and the editor gave up."""
    line, rebuild, thread, out = _held_door(tmp_path, monkeypatch)
    assert thread.is_alive() and rebuild.now == fusion_link.HELD
    line.settimeout(0.3)
    calls = []
    with pytest.raises(TimeoutError):
        while len(calls) < 5:
            calls.append(line.accept()[0])
    assert len(calls) == 2          # the one that found out, and the one that waits
    body = b'{"state": "done", "folder": "x"}'
    calls[1].recv(65536)
    calls[1].sendall(b'HTTP/1.0 200 OK\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
    thread.join(10)
    assert out == {'folder': 'x'}
    for call in calls + [line]:
        call.close()


def test_fusion_closed_while_its_box_was_open_ends_the_wait(tmp_path, monkeypatch):
    line, _rebuild, thread, out = _held_door(tmp_path, monkeypatch)
    line.close()
    thread.join(10)
    assert isinstance(out.get('error'), Closed)


def test_other_open_editors_do_not_fill_the_line(tmp_path):
    door = _door(tmp_path, lambda what, body: ({}, None))
    try:
        assert door.httpd.request_queue_size >= 100
    finally:
        door.close()


def test_no_answer_in_time_is_not_the_same_as_nobody_there(tmp_path):
    door = _door(tmp_path, lambda what, body: (time.sleep(0.6) or {}, None))
    try:
        with pytest.raises(fusion_link.Held):
            fusion_link.ask('stamp', {}, timeout=0.1, folder=str(tmp_path))
    finally:
        door.close()


def test_another_drawing_opened_meanwhile_is_left_alone(tmp_path):
    ses, fusion = _open(tmp_path)
    _change(fusion, 's2', hole_x=60)
    real = fusion.__call__

    def ask(what, body, timeout=None):
        if what == 'status':
            ses.path = str(tmp_path / 'other.srdrawing')
        return real(what, body)
    ses.rebuild.ask = ask
    before = json.dumps(ses.doc, sort_keys=True)
    assert 'Another drawing' in ses.command('rebuild')['problem']
    assert json.dumps(ses.doc, sort_keys=True) == before


def test_only_one_rebuild_at_a_time(tmp_path):
    ses, _fusion = _open(tmp_path)
    ses.rebuild.now = 'reading'
    with pytest.raises(ValueError, match='running'):
        ses.command('rebuild')


# ---- model and drawing match in the vault ----
def test_save_to_vault_asks_fusion_whether_the_model_changed_since(tmp_path):
    ses, fusion = _open(tmp_path)
    fusion.stamp = 's2'                         # changed in Fusion, not saved there
    with pytest.raises(ValueError, match='the model in Fusion changed'):
        ses.command('save_to_vault', {})
    ses.command('rebuild')
    assert not ses.rebuild.changed_since()
    fusion.gone = True                          # nobody to ask: the drawing and the model of its read are one pair
    fusion.stamp = 's3'
    assert not ses.rebuild.changed_since()


def test_a_save_in_fusion_still_counts_after_the_design_or_fusion_was_closed(tmp_path):
    ses, fusion = _open(tmp_path)
    fusion.stamp, fusion.saved = '', 's2'       # changed, saved and closed there
    with pytest.raises(ValueError, match='the model in Fusion changed'):
        ses.command('save_to_vault', {})
    fusion.gone = True
    with pytest.raises(ValueError, match='changed'):
        ses.command('save_to_vault', {})


def test_no_save_to_vault_while_nobody_can_say_that_the_model_matches(tmp_path):
    ses, fusion = _open(tmp_path)
    ses.rebuild.ask = lambda what, body, timeout=None: {'busy': True}
    with pytest.raises(ValueError, match='Fusion is busy'):
        ses.command('save_to_vault', {})
    ses.rebuild.ask, ses.rebuild.now = fusion, 'reading the model'
    with pytest.raises(ValueError, match='still running'):
        ses.command('save_to_vault', {})
    ses.rebuild.now = ''
    ses.source = {}                             # no record of the model the views came from
    with pytest.raises(ValueError, match='which model'):
        ses.command('save_to_vault', {})
    ses.command('rebuild')
    assert not ses.model_unknown()


def test_nothing_of_the_drawing_goes_into_the_model(tmp_path):
    """Daniel 2026-12-24: the drawing is made from the model, never the other way around."""
    ses, fusion = _open(tmp_path)
    ses.doc['properties'].update(title='MY OWN TITLE', material='GOLD')
    ses.command('rebuild')
    assert all(set(body) <= {'id', 'design_id', 'number', 'file', 'folder', 'drawing'} for _what, body in fusion.asked)
    assert 'GOLD' not in _texts([body for _what, body in fusion.asked]) and 'OWN' not in _texts([b for _w, b in fusion.asked])


def test_a_model_changed_while_it_was_read_needs_another_rebuild(tmp_path):
    ses, fusion = _open(tmp_path)
    fusion.moved = True
    _change(fusion, 's2', hole_x=60)
    ses.command('rebuild')
    assert ses.scene()['model_changed'] and ses.rebuild.changed_since()
    fusion.moved = False
    ses.command('rebuild')
    assert not ses.scene()['model_changed'] and not ses.rebuild.changed_since()


def test_a_save_in_fusion_is_noticed_and_nothing_is_rebuilt(tmp_path, monkeypatch):
    ses, fusion = _open(tmp_path)
    monkeypatch.setattr(fusion_link, 'WATCH_S', 0.02)
    told = threading.Event()
    ses.rebuild.watch(told.set)
    try:
        fusion.saved = 's1'                     # saved as it was read
        assert not told.wait(0.3) and not ses.scene()['model_changed']
        fusion.saved = 's2'
        assert told.wait(5) and ses.scene()['model_changed'] and _hole_x(ses) == 30.0 and fusion.reads == 0
    finally:
        ses.rebuild.stop()


def test_a_rebuild_after_a_change_that_is_not_saved_yet_is_not_behind_the_last_save(tmp_path):
    ses, fusion = _open(tmp_path)
    ses.rebuild.saved = 's2'                    # saved there, then changed again
    _change(fusion, 's3', hole_x=60)
    ses.command('rebuild')
    assert not ses.scene()['model_changed']


# ---- the way into Fusion ----
def _door(tmp_path, main, wait_s=2.0):
    """A door whose main thread is one worker thread, as Fusion's custom event would run it."""
    door = fusion_door.Door(main, lambda: threading.Thread(target=door.work, daemon=True).start(), str(tmp_path), wait_s)
    door.open()
    return door


def test_a_request_goes_to_fusions_main_thread_and_comes_back(tmp_path):
    ran = []
    door = _door(tmp_path, lambda what, body: ({'got': what, 'number': body['number']}, lambda: ran.append(what)))
    try:
        assert fusion_link.ask('stamp', {'number': 'PRT-1'}, folder=str(tmp_path)) == {'got': 'stamp', 'number': 'PRT-1'}
        deadline = time.time() + 5
        while not ran and time.time() < deadline:
            time.sleep(0.01)
        assert ran == ['stamp']
        door.begin('r1', 'reading the model')
        door.tell('done', folder='x')
        door.begin('r2', 'reading the model')
        assert fusion_link.ask('status', {'id': 'r1'}, folder=str(tmp_path))['folder'] == 'x'      # each its own
        assert fusion_link.ask('status', {'id': 'r2'}, folder=str(tmp_path))['state'] == 'reading'
        assert fusion_link.ask('status', {'id': 'r3'}, folder=str(tmp_path)) == {}
        door.saved(['urn:a', ''], 's9')
        assert fusion_link.ask('saved', {'design_id': 'urn:a'}, folder=str(tmp_path)) == {'stamp': 's9'}
        assert fusion_link.ask('saved', {'design_id': '', 'folder': ''}, folder=str(tmp_path)) == {'stamp': ''}
    finally:
        door.close()
    with pytest.raises(Closed):                 # Fusion took its address away
        fusion_link.ask('stamp', {}, folder=str(tmp_path))


def test_a_request_fusion_did_not_take_never_runs_later(tmp_path):
    ran = []
    door = fusion_door.Door(lambda what, body: (ran.append(what) or {}, None), lambda: None, str(tmp_path), 0.05)
    assert door.ask('rebuild', {}) == {'busy': True}
    door.work()
    assert ran == []


def test_an_error_in_fusion_is_an_answer(tmp_path):
    def main(what, body):
        raise RuntimeError('3 : object is invalid')
    door = _door(tmp_path, main)
    try:
        assert 'object is invalid' in fusion_link.ask('rebuild', {}, folder=str(tmp_path))['problem']
    finally:
        door.close()


def test_only_an_editor_of_this_user_is_answered(tmp_path):
    door = _door(tmp_path, lambda what, body: ({}, None))
    try:
        url = 'http://127.0.0.1:%d/rebuild' % door.httpd.server_address[1]
        for body in (b'{}', b'{"token": "guess"}'):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(url, body))
            assert e.value.code == 403
    finally:
        door.close()


def test_a_second_fusion_keeps_its_address_when_the_first_closes(tmp_path):
    one, two = _door(tmp_path, lambda w, b: ({'who': 1}, None)), _door(tmp_path, lambda w, b: ({'who': 2}, None))
    one.close()
    try:
        assert fusion_link.ask('stamp', {}, folder=str(tmp_path)) == {'who': 2}
    finally:
        two.close()


# ---- what the design looked like ----
class _Thing(object):
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _design(parts, hidden=()):
    return _Thing(allComponents=[_Thing(id=k, revisionId=v) for k, v in parts.items()],
                  rootComponent=_Thing(id='root', allOccurrences=[_Thing(isLightBulbOn=k not in hidden) for k in parts]))


def test_the_stamp_follows_every_part_and_what_is_hidden():
    one = model_stamp.stamp(_design({'a': 'r1', 'b': 'r1'}))
    assert one == model_stamp.stamp(_design({'a': 'r1', 'b': 'r1'}))
    others = [_design({'a': 'r1', 'b': 'r2'}), _design({'a': 'r1'}), _design({'a': 'r1', 'b': 'r1'}, hidden='b')]
    assert len({model_stamp.stamp(d) for d in others} | {one}) == 4
    assert model_stamp.stamp(object()) == ''


def test_a_stamp_says_whether_the_shape_or_only_the_words_changed():
    """Work Fusion, 2026-12-25: another description left the revision id as it was, so Save to vault asked for no Rebuild and
    sparkCAD got the old one."""
    mine = model_stamp.with_words('shape', [['root', 'PRT-0001', 'PLATE, Y5']])
    for words in (['root', 'PRT-0001', 'PLATE, Y13'], ['root', 'PRT-0002', 'PLATE, Y5']):
        assert model_stamp.differs(mine, model_stamp.with_words('shape', [words])) == 'words'
    assert model_stamp.differs(mine, model_stamp.with_words('another', [['root', 'PRT-0001', 'PLATE, Y5']])) == 'model'
    assert model_stamp.differs(mine, 'another') == 'model'
    for same in (mine, 'shape', '', model_stamp.with_words('', [])):        # no time for the words, or nothing known
        assert model_stamp.differs(mine, same) == ''


def test_save_to_vault_stops_after_only_the_description_changed(tmp_path):
    ses, fusion = _open(tmp_path, description='PLATE, Y5')

    def looks(number, text):
        fusion.stamp = model_stamp.with_words('shape', [['root', number, text]])
    looks('', 'PLATE, Y5')
    ses.command('rebuild')
    assert not ses.rebuild.changed_since()
    for number, text in (('', 'PLATE, Y13'), ('PRT-0002', 'PLATE, Y5')):
        looks(number, text)
        with pytest.raises(ValueError, match='a part number or a description in Fusion changed.*Click Rebuild'):
            ses.command('save_to_vault', {'wanted': ['drawing_pdf']})


def test_a_big_assembly_is_looked_at_in_slices(tmp_path):
    ses, fusion = _open(tmp_path)
    looks = []

    def slow(what, body, timeout=None):
        if what == 'stamp':
            looks.append(body['look'])
            if len(looks) % 3:
                return {'reading': True}
        return fusion(what, body)
    ses.rebuild.ask = slow
    assert not ses.rebuild.changed_since() and len(looks) == 3 and len(set(looks)) == 1
    fusion.stamp = 's2'
    assert ses.rebuild.changed_since() == 'model' and len(set(looks)) == 2


@pytest.mark.parametrize('phase', ['prepare', 'rename', 'number', 'split', 'solids', 'list', 'capture'])
def test_a_change_during_a_step_is_sr_drawings_own_and_one_between_two_steps_the_engineers(phase):
    """Fusion runs a step in one go: nobody else changes the design meanwhile. A step can write a number, or have Fusion
    work something out for an export; both give parts a new mark."""
    now = ['r1']
    steady = model_stamp.Steady(lambda: now[0])
    steady.before('prepare')
    steady.after('prepare')
    steady.before(phase)
    now[0] = 'r2'
    steady.after(phase)
    steady.before('list')
    steady.after('list')
    assert steady.end() == ('r2', False)
    now[0] = 'r3'                               # the engineer, just before a step
    steady.before(phase)
    steady.after(phase)
    assert steady.end() == ('r3', True)


def test_the_new_file_name_fusion_shows_later_is_no_change_of_the_engineer():
    """Work Fusion, 2026-12-25: every new assembly opened with "The model changed" after its Rename window. Fusion renames
    the design itself a second after SR Drawing asked, between two steps."""
    marks = {'root': 'r1', 'a': 'r1'}

    def steady_at_the_wait():
        marks.update(root='r1', a='r1')
        one = model_stamp.Steady(lambda: model_stamp.stamp(_design(marks)), lambda: model_stamp.stamp(_design(marks), inside=True))
        one.before('rename')
        one.after('rename')
        return one
    steady = steady_at_the_wait()
    steady.before('rename', renaming=True)
    marks['root'] = 'r2'                        # Fusion shows the new name
    steady.before('rename', renaming=True)
    steady.after('rename')
    steady.before('number')
    steady.after('number')
    assert steady.end() == (model_stamp.stamp(_design(marks)), False)

    steady = steady_at_the_wait()
    marks['a'] = 'r2'                           # the engineer changes a part meanwhile
    steady.before('rename', renaming=True)
    steady.after('rename')
    assert steady.end()[1]

    steady = steady_at_the_wait()
    marks['root'] = 'r2'                        # the design itself, when no new name is waited for
    steady.before('number')
    steady.after('number')
    assert steady.end()[1]


def test_the_read_keeps_its_stamp(tmp_path):
    import drawing_job
    _first, work = _click(tmp_path, 'one')
    drawing_job.keep_stamp(work, 'abc', True)
    data = flow.load_work(work)
    assert data['model_stamp'] == 'abc' and data['model_moved'] and data['step']


def test_a_rebuild_that_only_brings_the_cut_file_says_so_and_checks_names_a_missing_one(tmp_path, monkeypatch):
    """Seen in work Fusion 2026-12-25 (ADR-311): the engineer drew the sketch "Cut file", the shape stayed the same, and Rebuild
    said that nothing changed. Checks said "No problems found" while the save stopped on that file."""
    made = {}

    def export_shop(self, folder, name):
        if made.get('why'):
            return {'dxf': {'why': made['why']}}
        path = os.path.join(folder, name + '.dxf')
        with open(path, 'w') as f:
            f.write('2\nENTITIES\n0\nCIRCLE\n40\n%s\n0\nENDSEC\n' % made.get('r', 5))
        return {'dxf': {'path': path, 'from': made['from']}}
    monkeypatch.setattr(Side, 'export_shop', export_shop, raising=False)
    made['why'] = 'the part is not a plate cut square through: draw a sketch'
    ses, _fusion = _open(tmp_path)
    assert not [c for c in ses.scene()['model_checks'] if 'Cut file' in c]             # milled: made from the STEP
    ses.command('set_process', {'text': 'LASER CUT', 'confirm': True})
    line, = [c for c in ses.scene()['model_checks'] if c.startswith('Cut file (.dxf)')]
    assert 'not a plate cut square through' in line and line.endswith('Save to vault waits for it') and ': ' not in line
    assert ses.command('rebuild') == {'said': 'Nothing changed in the model.'}
    made.clear()
    made['from'] = 'the sketch "Cut file" in the model'
    assert ses.command('rebuild') == {'said': 'New: Cut file (.dxf), the sketch "Cut file" in the model.'}
    assert not [c for c in ses.scene()['model_checks'] if 'Cut file' in c]
    assert ses.command('rebuild') == {'said': 'Nothing changed in the model.'}
    made['r'] = 6                                       # the same solid, another cut (ADR-319)
    assert ses.command('rebuild') == {'said': 'The "Cut file" sketch changed.'}
    made['why'] = 'the sketch lost its link'
    assert ses.command('rebuild') == {'said': 'Cut file (.dxf) is missing now: see Checks.'}
