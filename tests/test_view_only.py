"""ADR-303 (Daniel 2026-12-24): Open from vault opens the Fusion model, the drawing, or both. Checked out to the engineer it
opens to be changed; anything else opens view only, and nothing done to it goes to the vault or over the Fusion file, also
when it is checked out afterwards."""
import json
import os
import types

import pytest

import vault_open
from drawing_editor import docio, fusion_link
from drawing_editor.session import Session
from fake_vault import FakeVault
from srdp_lifecycle import checkout, flow
from srdp_lifecycle import vault_client as vc
from test_open_from_vault import _saved
from test_vault_lock import MINE, RELEASED, SAVE, Design, make, stopped

NS = types.SimpleNamespace


@pytest.fixture
def fake(tmp_path):
    return FakeVault(str(tmp_path / 'vault'))


def _again(fake, number, data):
    """The drawing of an item in the vault is saved a second time."""
    files = {'step': (number + '.step', b'ISO-10303-21; STEP ' + number.encode()), 'drawing_source': (number + '.srdrawing', data)}
    folder = str(fake.folder) + '-pkg'
    os.rename(os.path.join(folder, number), os.path.join(folder, number + '-1'))
    return _saved(fake, number, files)


# ---- which version opens ----
def test_not_checked_out_opens_the_one_version_sparkcad_gives(fake):
    _saved(fake, 'PRT-0017')
    _again(fake, 'PRT-0017', b'{"drawing": 2}')
    fake.released_version = {'PRT-0017': 1}
    fake.check_in('PRT-0017')
    fake.not_in = ('PRT-0017',)
    out = flow.open_from_vault(fake, 'prt-0017', 'never used')
    assert open(out['drawing'], 'rb').read() == b'{"drawing": 1}' and not os.path.exists('never used')
    assert out['view_only'] == {'number': 'PRT-0017', 'which': 'released', 'rev': 'A', 'held_by': '', 'change_open': True}
    assert out['message'] == ('PRT-0017 is open view only (Rev A, released). To change it, check it out in sparkCAD, then open it '
                              'from the vault again.')
    fake.not_in = ()
    out = flow.open_from_vault(fake, 'PRT-0017', 'never used')
    assert open(out['drawing'], 'rb').read() == b'{"drawing": 2}' and '(under change, last checked-in version)' in out['message']
    assert not fake._load()['checked_out']


def test_the_one_who_has_it_checked_out_gets_the_work_in_progress_to_change(fake, tmp_path):
    _saved(fake, 'PRT-0017')
    _again(fake, 'PRT-0017', b'{"drawing": 2}')
    fake.released_version = {'PRT-0017': 1}
    out = flow.open_from_vault(fake, 'PRT-0017', str(tmp_path / 'open-again'))
    assert open(out['drawing'], 'rb').read() == b'{"drawing": 2}' and out['view_only'] == {}
    assert out['work'] == str(tmp_path / 'open-again' / 'PRT-0017')


def test_a_sparkcad_without_the_call_refuses_as_before(fake):
    _saved(fake, 'PRT-0017')
    fake.check_in('PRT-0017')
    fake.no_view = True
    with pytest.raises(vc.NotCheckedOut, match='check it out, then open it again'):
        flow.ask_vault(fake, 'PRT-0017')


def test_what_to_do_is_said_for_each_state():
    seen = {'number': 'PRT-1', 'which': 'released', 'rev': 'B', 'held_by': '', 'change_open': False}
    assert 'start a change in sparkCAD' in checkout.look_only(seen) and '(Rev B, released)' in checkout.look_only(seen)
    assert 'A. Engineer has it checked out' in checkout.look_only(dict(seen, held_by='A. Engineer', change_open=True))


# ---- the drawing in the editor ----
@pytest.fixture
def editor(tmp_path, monkeypatch):
    """(an editor with a drawing open, the vault with ASY-0001 saved and checked in)."""
    import test_drawing_job as tdj
    from generate_sheet import generate
    appdata = tmp_path / 'appdata'
    (appdata / 'SRDrawing').mkdir(parents=True)
    monkeypatch.setenv('APPDATA', str(appdata))
    fv = FakeVault(str(tmp_path / 'fv'))
    side = tdj.Side(tmp_path, client=fv)
    side.renamed = True
    work = str(tmp_path / 'work')
    tdj._run(work, side)
    made = generate(work, open_editor=False)
    opened = docio.open_file(made['drawing'])
    opened['document']['draft'] = 1             # as every drawing with views has
    opened['document']['properties']['drawn'] = 'DG'
    ses = Session(opened['document'], path=made['drawing'], source=opened['source'], work=flow.load_work(work))
    ses.vault_client = fv
    assert ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']['uploaded']
    fv.check_in('ASY-0001')
    fv.item_url = lambda n: 'https://vault.example/spark_cad/?item=' + n
    return ses, fv


def test_a_view_only_drawing_can_be_changed_on_screen_and_never_goes_to_the_vault(editor, tmp_path):
    ses, fv = editor
    got = ses.command('open_from_vault', {'part_number': 'ASY-0001'})
    assert got['vault']['opened'] and 'view only' in got['vault']['message']
    scene = ses.scene()
    assert scene['view_only']['number'] == 'ASY-0001' and 'check it out in sparkCAD' in scene['view_only']['text']
    assert not ses.dirty and not scene['model_changed'] and not scene['views_old']
    ses.command('add_sheet')
    assert ses.dirty
    saves = len(fv._load()['uploads'])
    fv.check_out('ASY-0001')            # checking it out afterwards changes nothing for what is open already
    no = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert not no['uploaded'] and 'view only' in no['message'] and len(fv._load()['uploads']) == saves
    with pytest.raises(ValueError, match='view only'):
        ses.command('rebuild')
    with pytest.raises(ValueError, match='Save as'):
        ses.command('save')
    # a copy of the engineer's own can be saved, over and over, and stays out of the vault
    copy = str(tmp_path / 'mine' / 'ASY-0001.srdrawing')
    ses.command('save', {'path': copy})
    ses.command('save')
    ses.command('open', {'path': copy})
    assert ses.scene()['view_only'] and not ses.command('save_to_vault', {})['vault']['uploaded']
    # opened from the vault again, now that it is checked out: to change
    assert 'checked out to you' in ses.command('open_from_vault', {'part_number': 'ASY-0001'})['vault']['message']
    assert ses.scene()['view_only'] is None and ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']['uploaded']


def _mark(ses):
    """The band over the title block, as the page draws it."""
    from sheet2d.model import DrawingDocument
    from sheet2d.render import render_sheets
    return 'NOT RELEASED' in repr([sh.items for sh in render_sheets(DrawingDocument.from_dict(ses.doc))])


def test_a_released_rev_does_not_say_draft_until_it_is_changed(editor, tmp_path, monkeypatch):
    """Seen in work Fusion 2026-12-25: "Rev A, released" over a drawing that printed DRAFT 1, NOT RELEASED (ADR-319)."""
    from drawing_editor import exports
    printed = []
    real = exports.export_pdf
    monkeypatch.setattr(exports, 'export_pdf', lambda doc, path, *a: printed.append(doc.get('draft')) or real(doc, path, *a))
    ses, fv = editor
    ses.command('open_from_vault', {'part_number': 'ASY-0001'})
    assert _mark(ses)                                                   # saved, not released
    fv.released_version, fv.released = {'ASY-0001': 1}, {'ASY-0001': {'A': '2026-12-20'}}
    ses.command('open_from_vault', {'part_number': 'ASY-0001'})
    assert not _mark(ses) and not ses.dirty and ses.doc['properties']['rev'] == 'A'
    assert [(r['rev'], r['date'], bool(r.get('draft'))) for r in ses.doc['revlog']] == [('A', '20/12/26', False)]
    ses.command('export_pdf', {'path': str(tmp_path / 'look.pdf')})
    ses.command('add_sheet')
    assert _mark(ses)
    ses.command('export_pdf', {'path': str(tmp_path / 'changed.pdf')})
    ses.command('undo')
    assert not _mark(ses)
    ses.command('redo')
    assert _mark(ses)
    ses.command('undo')
    copy = str(tmp_path / 'mine' / 'ASY-0001.srdrawing')
    ses.command('save', {'path': copy})
    assert _mark(ses) and docio.open_file(copy)['document']['draft'] == 1 and printed == [None, 1]


def test_what_was_only_looked_at_leaves_nothing_on_the_pc(editor, tmp_path):
    ses, fv = editor
    ses.command('open_from_vault', {'part_number': 'ASY-0001'})
    look, copy = ses.work['folder'], str(tmp_path / 'mine' / 'ASY-0001.srdrawing')
    ses.command('save', {'path': copy})
    fv.check_out('ASY-0001')
    ses.command('open_from_vault', {'part_number': 'ASY-0001'})
    mine = ses.work['folder']
    ses.drop_looks()
    assert not os.path.exists(look) and os.path.isfile(copy) and os.path.isdir(mine)


def test_what_a_crash_left_goes_at_the_next_start_and_another_editors_stays(tmp_path, monkeypatch):
    import tempfile
    import time
    from srdp_lifecycle import looks
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path))
    crashed, shown = looks.new(), looks.new()
    looks._held.pop(crashed).close()
    fresh, old, other = tempfile.mkdtemp(prefix='sr-drawing-compare-'), tempfile.mkdtemp(prefix='sr-drawing-view-'), tempfile.mkdtemp()
    os.utime(old, (time.time() - 2 * 24 * 3600,) * 2)

    def remove(path):                       # as Windows does with a file that is open
        if os.path.dirname(path) in looks._held:
            raise PermissionError(path)
        os.remove(path)
    looks.sweep(remove)
    assert sorted(os.listdir(str(tmp_path))) == sorted(os.path.basename(p) for p in (shown, fresh, other))
    looks.drop(shown)
    assert not os.path.exists(shown) and shown not in looks._held


def test_what_was_only_looked_at_is_not_the_drawing_the_next_click_opens(editor):
    ses, _fv = editor
    from srdp_lifecycle import existing
    before = existing.local('ASY-0001', '')
    ses.command('open_from_vault', {'part_number': 'ASY-0001'})
    ses._remember(path='elsewhere')
    assert existing.local('ASY-0001', '') == before


def test_the_model_and_the_drawing_open_together_or_alone(editor, monkeypatch):
    ses, _fv = editor
    path, asked = ses.path, []
    monkeypatch.setattr(flow, 'model_wanted', lambda answer: {'number': answer['number'], 'view_only': 'why'})

    def ask(what, body, **_more):
        asked.append((what, body))
        return {'started': True} if what == 'open_model' else {'state': 'done', 'text': 'open'}
    monkeypatch.setattr(fusion_link, 'ask', ask)
    got = ses.command('open_from_vault', {'part_number': 'ASY-0001', 'what': 'model'})
    assert ses.path == path and asked[0][1]['number'] == 'ASY-0001' and asked[0][1]['id'] == got['vault']['model']
    assert ses.command('model_opening', {'id': got['vault']['model']}) == {'state': 'done', 'text': 'open'}
    got = ses.command('open_from_vault', {'part_number': 'ASY-0001', 'what': 'both'})
    assert got['vault']['opened'] and got['vault']['model'] and ses.view_only()

    def closed(*_a, **_k):
        raise fusion_link.Closed()
    monkeypatch.setattr(fusion_link, 'ask', closed)
    got = ses.command('open_from_vault', {'part_number': 'ASY-0001', 'what': 'both'})['vault']
    assert got['opened'] and 'Fusion is not open' in got['model_problem']


def test_a_box_open_in_fusion_is_said_and_the_window_goes_on_waiting(editor, monkeypatch):
    from drawing_editor import fusion_link
    ses, _fv = editor
    monkeypatch.setattr(flow, 'model_wanted', lambda a: {'number': a['number'], 'view_only': 'x'})
    asked, answers = [], [fusion_link.Held(), fusion_link.Held(), {'state': 'done', 'text': 'ASY-0001 is open in Fusion'}]

    def ask(what, body, **_k):
        asked.append((what, body['id']))
        got = answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got
    monkeypatch.setattr(fusion_link, 'ask', ask)
    this = ses.command('open_from_vault', {'part_number': 'ASY-0001', 'what': 'model'})['vault']['model']
    held = ses.command('model_opening', {'id': this})
    assert held['state'] == 'held' and 'it may wait for your answer' in held['text']
    assert ses.command('model_opening', {'id': this})['state'] == 'done'
    assert asked == [('open_model', this), ('status', this), ('status', this)]


def test_an_item_saved_before_the_file_was_kept_says_why_its_model_does_not_open():
    answer = {'number': 'PRT-1', 'handover': {}, 'view_only': {}}
    with pytest.raises(vc.VaultError, match='does not know which Fusion file'):
        flow.model_wanted(answer)
    answer['handover'] = {'fusion_file': 'urn:one', 'fusion_version': 4, 'fusion_unsaved': True}
    assert flow.model_wanted(answer) == {'number': 'PRT-1', 'file': 'urn:one', 'version': 4, 'unsaved': True, 'view_only': ''}


def test_the_editor_can_start_on_the_vault_window_with_nothing_open():
    from drawing_editor.server import blank_session
    ses = blank_session('PRT-0017')
    scene = ses.scene()
    assert scene['from_vault'] == 'PRT-0017' and scene['vault'] is None and not scene['file']['name']
    json.dumps(scene)


# ---- the model in Fusion ----
class Doc:
    def __init__(self, app, file, version, modified=False):
        self.app, self.isValid, self.isModified = app, True, modified
        self.dataFile = NS(id=file.id, versionNumber=version, latestVersionNumber=file.latestVersionNumber)

    def activate(self):
        self.app.activeDocument = self


class App:
    """Fusion with one file of `newest` versions in the hub."""

    def __init__(self, newest):
        self.file = NS(id='urn:one', versionNumber=newest, latestVersionNumber=newest)
        self.file.versions = [NS(id='urn:one', versionNumber=n, latestVersionNumber=newest) for n in range(newest, 0, -1)]
        self.data = NS(findFileById=lambda i: self.file if i == 'urn:one' else None)
        self.open_docs, self.activeDocument = [], None
        self.documents = self

    def __iter__(self):
        return iter(self.open_docs)

    def open(self, data, _visible):
        doc = Doc(self, self.file, data.versionNumber)
        self.open_docs.append(doc)
        self.activeDocument = doc
        return doc


def _lock(app):
    lock = make(Design(), {'PRT-0034': MINE})
    lock.app = NS(activeDocument=None, fireCustomEvent=lambda *_a: None)
    return lock


def _wanted(**more):
    return dict({'number': 'PRT-0034', 'file': 'urn:one', 'version': 3, 'unsaved': False, 'view_only': 'why'}, **more)


def test_looking_opens_the_version_the_vault_has_and_marks_it():
    app = App(5)
    lock = _lock(app)
    said = vault_open.open_model(app, lock, _wanted())
    assert app.activeDocument.dataFile.versionNumber == 3 and lock.seen(app.activeDocument) == ('PRT-0034', 'why')
    assert 'view only: version 3' in said and 'newest in Fusion is version 5' in said
    vault_open.open_model(app, lock, _wanted())
    assert len(app.open_docs) == 1                                  # not a second time
    # checked out now, opened from the vault again: the newest version, to change; the old one stays view only
    said = vault_open.open_model(app, lock, _wanted(view_only=''))
    assert [d.dataFile.versionNumber for d in app.open_docs] == [3, 5] and 'checked out to you' in said and 'newer than' in said
    assert lock.seen(app.open_docs[0]) and not lock.seen(app.open_docs[1])


def test_the_same_window_goes_from_view_only_to_change_unless_it_was_changed_on_screen():
    app = App(3)
    lock = _lock(app)
    vault_open.open_model(app, lock, _wanted())
    app.activeDocument.isModified = True
    for again in ('', 'why'):
        with pytest.raises(ValueError, match='keep them with Save As, or close it') as no:
            vault_open.open_model(app, lock, _wanted(view_only=again))
        assert 'Save it' not in str(no.value)           # a save is refused on this one
    assert lock.seen(app.activeDocument)
    app.activeDocument.isModified = False
    vault_open.open_model(app, lock, _wanted(view_only=''))
    assert len(app.open_docs) == 1 and not lock.seen(app.activeDocument)


def test_an_engineers_own_unsaved_work_is_kept_and_not_marked():
    app = App(3)
    lock = _lock(app)
    mine = Doc(app, app.file, 3, modified=True)
    app.open_docs.append(mine)
    with pytest.raises(ValueError, match='changes that are not saved'):
        vault_open.open_model(app, lock, _wanted())
    assert not lock.seen(mine)
    vault_open.open_model(app, lock, _wanted(view_only=''))         # checked out: just brought to the front
    assert app.activeDocument is mine


@pytest.mark.parametrize('kept, newest, unsaved, opens, says', [
    (0, 4, False, 4, 'before SR Drawing kept the version'), (4, 4, False, 4, ''), (3, 4, True, 4, 'next version saved'),
    (4, 4, True, 4, 'never saved in Fusion'), (2, 4, False, 2, 'newest in Fusion is version 4')])
def test_which_version_is_shown_and_what_is_said_about_it(kept, newest, unsaved, opens, says):
    version, note = vault_open._version(kept, newest, unsaved)
    assert version == opens and says in note and bool(says) == bool(note)


def test_a_file_that_is_gone_or_not_opened_is_said():
    app = App(5)
    with pytest.raises(ValueError, match='cannot find the file'):
        vault_open.open_model(app, _lock(app), _wanted(file='urn:other'))
    app.open = lambda *_a: app.open_docs[0]             # Fusion hands back what was open already
    app.open_docs.append(Doc(app, app.file, 5))
    with pytest.raises(ValueError, match='open in Fusion at version 5'):
        vault_open.open_model(app, _lock(app), _wanted())
    with pytest.raises(ValueError, match='nothing stops a save'):
        vault_open.open_model(app, None, _wanted(version=5))


# ---- a view-only model is not saved over ----
def test_a_view_only_model_is_stopped_at_every_save_also_after_a_check_out():
    design = Design()
    lock = make(design, {'PRT-0034': MINE})
    assert not stopped(lock, SAVE)
    lock.look_only(design.parentDocument, 'PRT-0034', 'PRT-0034 is open view only (Rev A, released).')
    assert lock.ui.statusMessage.startswith('VIEW ONLY: PRT-0034')
    assert stopped(lock, SAVE) and stopped(lock, 'PLM360SaveAsLatestCommand') and stopped(lock, 'CreateVersionCommand')
    args = NS(document=design, isOperationCancelled=False)
    lock.saving(args)                                               # the prompt when it is closed
    assert args.isOperationCancelled and 'view only' in args.cancelReason
    lock.stopped_doc.clear()
    lock._say('stopped', 'PRT-0034', 'why')
    assert 'then open it from the vault again.' in lock.picked[0][0]
    assert not stopped(lock, 'PLM360SaveAsCommand')
    design.parentDocument.dataFile = NS(id='urn:two')               # saved as another file: the engineer's own
    lock.copying = False
    assert lock.seen(design.parentDocument) is None and not stopped(lock, SAVE)


def test_an_older_version_is_never_saved_over_the_newer_one():
    design = Design()
    lock = make(design, {'PRT-0034': MINE})
    design.parentDocument.dataFile = NS(id='urn:one', versionNumber=3, latestVersionNumber=5)
    assert stopped(lock, SAVE) and 'version 5 is the newest' in lock.said[0][2]
    assert not stopped(lock, 'PLM360SaveAsCommand')
    assert make(design, {'PRT-0034': RELEASED}).free(design)[0] is False
    design.parentDocument.dataFile.versionNumber = 5
    assert not stopped(lock, SAVE)


def test_a_drawing_of_an_older_version_does_not_go_to_the_vault():
    found = flow.built_blockers([{'name': 'PRT-0034 FLANGE', 'fusion_version': 3, 'fusion_newest': 5}])
    assert len(found) == 1 and 'version 5 is the newest' in found[0]
    assert flow.built_blockers([{'name': 'PRT-0034 FLANGE', 'fusion_version': 5, 'fusion_newest': 5}]) == []


# ---- the add-in's own part: the button and the editor's request ----
@pytest.fixture
def addin(monkeypatch):
    from test_addin_own_common import _load_srdrawing
    mod = _load_srdrawing(monkeypatch)
    mod.told = []
    monkeypatch.setattr(mod, '_door', NS(begin=lambda i, t: mod.told.append((i, t)), tell=lambda s, t='', **_m: mod.told.append((s, t))))
    monkeypatch.setattr(mod, '_app_ui', lambda: (None, NS(activeCommand=mod.running[0])))
    mod.running = ['SelectCommand']
    return mod


def test_the_button_with_no_model_or_a_view_only_one_opens_the_vault_window(addin, monkeypatch):
    import sheet_job
    started = []
    monkeypatch.setattr(sheet_job, 'spawn_from_vault', lambda number='': started.append(number))
    monkeypatch.setattr(sheet_job, 'first_use', lambda: '')
    monkeypatch.setattr(addin, '_front_design', lambda: None)
    assert addin.begin() is None
    design = Design()
    monkeypatch.setattr(addin, '_front_design', lambda: design)
    lock = make(design, {})
    lock.look_only(design.parentDocument, 'PRT-0034', 'why')
    monkeypatch.setattr(addin, '_lock', lock)
    assert addin.begin() is None and started == ['', 'PRT-0034']


@pytest.mark.parametrize('saved, sketches, meshes, parts, opens', [
    (False, 0, 0, 0, True),             # the empty Untitled Fusion shows when no model is open
    (True, 0, 0, 0, False), (False, 1, 0, 0, False), (False, 0, 1, 0, False), (False, 0, 0, 1, False)])
def test_the_button_on_an_empty_new_design_opens_the_vault_window(addin, monkeypatch, saved, sketches, meshes, parts, opens):
    import lifecycle_fusion
    started, told = [], []
    root = NS(sketches=NS(count=sketches), meshBodies=NS(count=meshes), allOccurrences=NS(count=parts))
    design = NS(parentDocument=NS(isSaved=saved), rootComponent=root)
    monkeypatch.setattr(addin, '_front_design', lambda: design)
    monkeypatch.setattr(addin, '_lock', None)
    monkeypatch.setattr(addin, '_from_vault', started.append)
    monkeypatch.setattr(addin, '_message', told.append)
    monkeypatch.setattr(lifecycle_fusion, 'has_bodies', lambda _d: False)
    import srdp_lifecycle.lost_parts as lost
    monkeypatch.setattr(lost, 'lost_parts', lambda _r: [])
    assert addin.begin() is None
    assert started == ([''] if opens else []) and ['nothing to draw yet' in t for t in told] == ([] if opens else [True])


def test_the_model_opens_after_the_answer_and_a_rebuild_never_takes_a_view_only_model(addin, monkeypatch):
    import adsk.core
    app = App(3)
    monkeypatch.setattr(adsk.core.Application, 'get', staticmethod(lambda: app))
    app.log = lambda *_a: None
    lock = _lock(app)
    monkeypatch.setattr(addin, '_lock', lock)
    answer, after = addin._asked('open_model', _wanted(id='one'))
    assert answer == {'started': True} and not app.open_docs
    after()
    assert addin.told[0][0] == 'one' and addin.told[1][0] == 'done' and lock.seen(app.activeDocument)
    assert not addin._is_drawn(app.activeDocument, {'design_id': 'urn:one', 'number': 'PRT-0034'})
    assert 'open view only' in addin._asked('rebuild', {'design_id': 'urn:one', 'number': 'PRT-0034', 'file': 'X'})[0]['problem']
    addin._asked('open_model', _wanted(id='two', file='urn:gone'))[1]()
    assert addin.told[-1][0] == 'failed' and 'cannot find the file' in addin.told[-1][1]
    addin.running[0] = 'Extrude'
    assert 'a command is open' in addin._asked('open_model', _wanted())[0]['problem']


def test_the_editor_is_started_on_its_vault_window(monkeypatch):
    import sheet_job
    ran = []
    monkeypatch.setattr(sheet_job, 'popen_quiet', lambda argv, popen=None: ran.append(argv))
    monkeypatch.setattr(sheet_job, 'own_python', lambda: 'py')
    sheet_job.spawn_from_vault('PRT-0034')
    sheet_job.spawn_from_vault()
    assert ran[0][0] == 'py' and ran[0][1].endswith('server.py') and ran[0][2:] == ['--open', '--from-vault', 'PRT-0034']
    assert ran[1][2:] == ['--open', '--from-vault']
