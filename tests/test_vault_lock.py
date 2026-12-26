"""ADR-219: anyone edits any vault model in Fusion; only the engineer who has it checked out saves over it."""
import json
import types

import pytest

import drawing_job
import lifecycle_fusion as lf
import vault_lock
from fake_vault import FakeVault
from srdp_lifecycle import checkout, handover, vault_client
from test_drawing_job import Side

NS = types.SimpleNamespace
MINE = {'known': True, 'mine': True, 'change_open': True, 'rev': 'A', 'released': True}
RELEASED = {'known': True, 'mine': False, 'rev': 'A', 'released': True}


class Attrs:
    def __init__(self, values=None):
        self.values = dict(values or {})

    def itemByName(self, _group, name):
        if name not in self.values:
            return None
        return NS(value=self.values[name], deleteMe=lambda: self.values.pop(name))

    def add(self, _group, name, value):
        self.values[name] = value


class Design:
    def __init__(self, name='PRT-0034 FLANGE, STRUT', file='urn:one', number='PRT-0034', **note):
        self.parentDocument = NS(isSaved=bool(file), dataFile=NS(id=file), products=None, isModified=True,
                                 allDocumentReferences=[])
        self.rootComponent = NS(name=name, partNumber=number, attributes=Attrs(note), id='root', description='')
        self.activeComponent = NS(parentDesign=self)

    isModified = property(lambda self: self.parentDocument.isModified)     # in these tests a design is its document

    def save_as(self, file):
        return Design(self.rootComponent.name, file, self.rootComponent.partNumber, **self.rootComponent.attributes.values)


class Client:
    base_url = 'https://iap.example'

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def adopt(self, token):
        assert token == {'access_token': 't'}

    def checkout_state(self, number):
        self.asked.append(number)
        if isinstance(self.answers.get(number), Exception):
            raise self.answers[number]
        return self.answers.get(number) or {'known': False, 'mine': False}

    def item_url(self, number):
        return self.base_url + '/spark_cad/?item=' + number


def make(design, answers, token=True):
    ran, client = [], Client(answers)
    ui = NS(statusMessage='', workspaces=NS(itemById=lambda _i: None),
            commandDefinitions=NS(itemById=lambda i: NS(execute=lambda: ran.append(i) or True)))
    app = NS(activeDocument=design, fireCustomEvent=lambda *_a: None)
    lock = vault_lock.Lock(app, ui, lambda: {'access_token': 't'} if token else None, lambda: client, None, lambda d: d)
    lock.picked, lock.answer = [], 'cancel'
    lock._pick = lambda text, three: lock.picked.append((text, three)) or lock.answer
    lock.vault, lock.ran, lock.clock = client, ran, [0.0]
    lock.states.clock = lambda: lock.clock[0]
    lock.posted, lock.show_again = [], lambda: None
    lock.post = lock.posted.append
    return lock


def stopped(lock, command):
    args = NS(commandId=command, isCanceled=False)
    lock.starting(args)
    return args.isCanceled


SAVE = 'PLM360SaveCommand'


@pytest.mark.parametrize('command', ['Extrude', 'FusionDragComponentsCommand', 'DeleteCommand', 'SketchActivate',
                                     'ChangeParameterCommand', 'MeasureCommand', 'ExportCommand', 'PLM360SaveAsCommand',
                                     'BeginEditInPlaceCmd', 'srFastenerInsertCmd', 'UndoCommand'])
def test_anyone_edits_a_protected_model_and_only_the_save_is_stopped(command):
    lock = make(Design(), {'PRT-0034': RELEASED})
    assert not stopped(lock, command) and lock.said == [] and lock.vault.asked == []
    assert stopped(lock, SAVE) and stopped(lock, 'PLM360SaveAsLatestCommand') and stopped(lock, 'CreateVersionCommand')


def test_a_check_out_made_a_moment_ago_counts_and_a_check_in_is_found_at_the_next_save():
    lock = make(Design(), {'PRT-0034': RELEASED})
    assert stopped(lock, SAVE) and 'start a change' in lock.said[0][2] and 'save again' in lock.said[0][2]
    lock.vault.answers['PRT-0034'] = MINE
    assert not stopped(lock, SAVE)
    lock.vault.answers['PRT-0034'] = dict(MINE, mine=False)
    lock.clock[0] = 30
    assert stopped(lock, SAVE)


def test_a_design_that_is_not_in_the_vault_is_never_protected():
    for design in (Design('gadget', number='gadget'), Design('9452K12', number='9452K12'), Design(number='PRT-0099',
                                                                                                name='PRT-0099 LID')):
        assert not stopped(make(design, {}), SAVE)
    assert make(Design('gadget', number='gadget'), {}).vault.asked == []


def test_no_answer_keeps_what_was_known_and_never_opens_a_protected_model():
    down = vault_client.VaultUnavailable('sparkCAD did not answer.')
    lock = make(Design(), {'PRT-0034': down})
    assert stopped(lock, SAVE) and 'did not answer' in lock.said[0][2]
    lock = make(Design(), {'PRT-0034': MINE})
    assert not stopped(lock, SAVE)
    lock.vault.answers['PRT-0034'], lock.clock[0] = down, 999
    assert not stopped(lock, SAVE)
    assert stopped(make(Design(), {'PRT-0034': MINE}, token=False), SAVE)      # nobody signed in


def test_a_save_as_copy_is_free_and_the_first_model_stays_protected():
    first = Design()
    lock = make(first, {'PRT-0034': RELEASED})
    assert not stopped(lock, 'PLM360SaveAsCommand')
    copy = first.save_as('urn:two')
    lock.app.activeDocument = copy
    assert not stopped(lock, SAVE)
    lock.app.activeDocument = first
    assert stopped(lock, SAVE)
    # made in the web hub, where SR Tools did not see it: sparkCAD's own file id tells
    away = make(Design(file='urn:three'), {'PRT-0034': dict(RELEASED, fusion_file='urn:one')})
    assert not stopped(away, SAVE)


def _uses(asm, part, changed=True):
    part.parentDocument.isModified = changed
    asm.parentDocument.allDocumentReferences = [NS(referencedDocument=part)]
    return asm


def test_each_file_belongs_to_whoever_has_it_checked_out():
    """H4a: a save writes every changed file, and each one needs its own check-out."""
    asm, part = Design('ASY-0007 HANGER', 'urn:asm', 'ASY-0007'), Design()
    # my assembly, a changed part that is someone else's: stopped, and the part is named
    lock = make(_uses(asm, part), {'ASY-0007': MINE, 'PRT-0034': RELEASED})
    assert stopped(lock, SAVE) and lock.said[0][1] == 'PRT-0034'
    part.parentDocument.isModified = False               # the part was only looked at: my assembly saves
    assert not stopped(lock, SAVE)
    # my part, changed in place inside someone else's assembly that did not change. Fusion saves both files or neither
    # (tried 2026-12-22), so the save is stopped and the part is offered on its own, from its own window
    theirs = make(_uses(asm, part), {'ASY-0007': RELEASED, 'PRT-0034': MINE})
    asm.parentDocument.isModified = False
    saved, front = [], []
    part.parentDocument.activate = lambda: front.append('part')
    part.parentDocument.save = lambda text: saved.append(text) or True
    asm.parentDocument.activate = lambda: front.append('assembly')
    asm.parentDocument.name = 'ASY-0007 HANGER'
    theirs.app.activeDocument = asm.parentDocument
    theirs._active = lambda: asm
    assert stopped(theirs, SAVE) and theirs.said[0][:2] == ('alone', 'ASY-0007')
    theirs.answer = 'yes'
    theirs.answered({})
    text, three = theirs.picked[-1]
    assert 'PRT-0034' in text and 'Yes: save PRT-0034 now, on its own.' in text and not three
    assert saved == ['Saved on its own from ASY-0007 HANGER'] and front == ['part', 'assembly']
    asm.parentDocument.isModified = True                 # I moved it: that belongs to the assembly's engineer
    assert stopped(theirs, SAVE) and theirs.said[0][:2] == ('stopped', 'ASY-0007')


def test_save_on_a_model_with_nothing_to_save_says_nothing():
    """Tried in Fusion: Save on an unchanged model writes nothing, so there is nothing to stop."""
    part = Design()
    part.parentDocument.isModified = False
    lock = make(part, {'PRT-0034': RELEASED})
    lock.came_up()
    assert not stopped(lock, SAVE) and not lock.said


def test_a_save_that_is_no_command_is_stopped_at_the_save_itself():
    lock = make(Design(), {'PRT-0034': RELEASED})
    args = NS(document=lock.app.activeDocument, isOperationCancelled=False, cancelReason='')
    lock.saving(args)                                   # the prompt on close, an automatic save
    assert args.isOperationCancelled and 'no open change' in args.cancelReason and len(lock.said) == 1
    lock.saving(args)                                   # Fusion trying again by itself is not a second box
    assert len(lock.said) == 1
    assert stopped(lock, SAVE) and len(lock.said) == 2   # the engineer pressing Save always gets the answer
    mine = make(Design(), {'PRT-0034': MINE})
    args = NS(document=mine.app.activeDocument, isOperationCancelled=False, cancelReason='')
    mine.saving(args)
    assert not args.isOperationCancelled
    # Save As saves too: never stopped, whatever the new file still calls itself
    assert not stopped(lock, 'PLM360SaveAsCommand')
    args = NS(document=lock.app.activeDocument, isOperationCancelled=False, cancelReason='')
    lock.saving(args)
    assert not args.isOperationCancelled


def test_a_file_closed_on_fusions_own_prompt_gets_no_message():
    """Tried in Fusion: Save on the "unsaved changes" prompt is stopped, Fusion asks "close without save?", and our
    message comes after that answer. Closed: nothing to say. Kept open: the message, for that file."""
    part = Design()
    lock = make(part, {'PRT-0034': RELEASED})
    lock.came_up()
    for still_open, boxes in ((False, 0), (True, 1)):
        lock.told_at.clear()
        doc = NS(isValid=still_open, activate=lambda: None)
        lock.design_of = lambda d: part
        args = NS(document=doc, isOperationCancelled=False, cancelReason='')
        lock.saving(args)
        assert args.isOperationCancelled
        lock.answered({})
        assert len(lock.picked) == boxes


def test_a_save_that_got_through_is_said_plainly():
    lock = make(Design(), {'PRT-0034': RELEASED})
    args = NS(document=lock.app.activeDocument, isOperationCancelled=False, cancelReason='')
    lock.saving(args)
    lock.saved(args)                                    # Fusion saved all the same
    assert [m[0] for m in lock.said] == ['slipped']
    boxes = []
    lock.ui.messageBox = lambda text, *_a: boxes.append(text)
    lock.answered({})
    assert 'could not stop it' in boxes[0] and 'vault is unchanged' in boxes[0] and lock.said == []
    mine = make(Design(), {'PRT-0034': MINE})
    mine.states.take('PRT-0034', MINE)
    mine.saved(NS(document=mine.app.activeDocument))
    assert mine.said == []


def test_a_stopped_save_offers_save_as_the_check_out_or_keep_working(monkeypatch):
    lock = make(Design(), {'PRT-0034': RELEASED})
    opened = []
    monkeypatch.setattr(vault_lock.window, 'open_web', opened.append)
    for answer, ran, went in (('yes', ['PLM360SaveAsCommand'], []), ('cancel', [], []),
                              ('no', [], ['https://iap.example/spark_cad/?item=PRT-0034'])):
        lock.answer = answer
        del lock.ran[:], opened[:]
        assert stopped(lock, SAVE)
        lock.answered({})
        assert lock.ran == ran and opened == went
    text, three = lock.picked[-1]
    assert three and 'Your changes are still here' in text and 'Save As' in text and 'check it out' in text
    assert 'close the file without saving' in text
    away = make(Design(), {'PRT-0034': MINE}, token=False)      # nobody signed in: No is the sign-in
    asked = []
    away.ask_sign_in, away.answer = lambda: asked.append(1), 'no'
    assert stopped(away, SAVE)
    away.answered({})
    assert asked == [1] and 'sign in' in away.picked[-1][0]


def test_the_state_is_shown_quietly_when_a_model_comes_up():
    lock = make(Design(), {'PRT-0034': RELEASED})
    lock.answered({'number': 'PRT-0034', 'state': RELEASED})
    assert lock.ui.statusMessage.startswith('PROTECTED: PRT-0034 has no open change')
    assert lock.ui.statusMessage.endswith('You can edit it, but not save over it.') and lock.picked == []
    lock.answered({'number': 'PRT-0034', 'state': MINE})
    assert lock.ui.statusMessage == 'PRT-0034 is checked out by you.'
    lock.answered({'number': 'PRT-0034', 'state': RELEASED})
    lock.app.activeDocument = Design('SRDP_COPY', 'urn:copy', '')
    lock.came_up()      # Save As under a plain name: the old text would be about the first model
    assert lock.ui.statusMessage == ''
    lock.app.activeDocument = Design()
    lock.came_up()
    assert lock.ui.statusMessage.startswith('PROTECTED')
    lock.ui.statusMessage = ''          # Fusion empties the bar after a model has come up
    lock.answered({'show': True})
    assert lock.ui.statusMessage.startswith('PROTECTED')
    lock.app.activeDocument = None      # a drawing or no document
    lock.came_up()
    assert lock.ui.statusMessage == ''
    assert 'checked out to Ana' in checkout.problem('PRT-0034', dict(RELEASED, held_by='Ana'))


def _rec(**kw):
    return dict(dict(id='root', name='ASY-0008 FRAME', part_number='ASY-0008', kind_override='', is_root=True, in_file=True,
                     description='FRAME'), **kw)


def test_a_copy_takes_new_numbers_for_itself_and_the_parts_in_its_file():
    recs = lf.as_copy([_rec(), _rec(id='a', name='PRT-0041 RAIL, LONG', part_number='PRT-0041', is_root=False),
                       _rec(id='b', name='PRT-0036 FLANGE', part_number='PRT-0036', is_root=False, in_file=False),
                       _rec(id='c', name='M5 screw', part_number='91290A', is_root=False)])
    assert [(r['name'], r['part_number'], r['kind_override']) for r in recs] == [
        ('FRAME', '', 'ASY'), ('RAIL, LONG', '', 'PRT'), ('PRT-0036 FLANGE', 'PRT-0036', ''), ('M5 screw', '91290A', '')]


def test_a_copy_is_its_own_model_once_it_has_its_number():
    copy = Design(file='urn:two', vault_file='urn:one', vault_number='PRT-0034')
    lf.settle(copy)
    assert lf.is_copy(copy)                             # no number was given yet
    copy.rootComponent.partNumber = 'PRT-0050'
    lf.settle(copy)
    assert not lf.is_copy(copy) and lf.file_note(copy) == {'file': 'urn:two', 'number': 'PRT-0050'}


ONE = dict(fusion_file='urn:one')


@pytest.mark.parametrize('note', [{}, {'vault_file': 'urn:one', 'vault_number': 'PRT-0034'}])
def test_whoever_has_it_checked_out_goes_on_in_any_file_of_it(note):
    """Dan 2026-12-25: "Copies can only "take the originals place" if the user saving it has it checked out" (ADR-337)."""
    design = Design(file='urn:two', **note)
    lock = make(design, {'PRT-0034': dict(MINE, **ONE)})
    assert lock.in_the_vault(design) == ('', '') and lock.picked == []          # nothing is asked
    assert lf.file_note(design) == {'file': 'urn:two', 'number': 'PRT-0034'} and not lf.is_copy(design)
    assert lock.is_item(design, 'PRT-0034') and not lock.not_the_item(design, 'PRT-0034')
    assert not stopped(lock, SAVE)
    lock.vault.answers['PRT-0034'] = dict(RELEASED, **ONE)                       # checked in again without a save to the vault
    lock.clock[0] += 1000
    assert lock.in_the_vault(design) == ('', '') and lf.is_copy(design) and lock.not_the_item(design, 'PRT-0034')


@pytest.mark.parametrize('state', [RELEASED, dict(RELEASED, held_by='Ana'), dict(RELEASED, change_open=True), dict(RELEASED, obsolete=True)])
def test_an_item_that_is_not_checked_out_makes_no_drawing(state, monkeypatch):
    design, opened = Design(), []
    lock = make(design, {'PRT-0034': dict(state, **ONE)})
    number, why = lock.in_the_vault(design)
    assert number == 'PRT-0034' and why == checkout.problem(number, state, '', 'click SR Drawing again')
    monkeypatch.setattr(vault_lock.window, 'open_web', opened.append)
    lock.say_in_the_vault(number, why)
    (text, three), = lock.picked
    assert 'PRT-0034 is already in the vault' in text and why in text and 'Save As' in text and not three and opened == []
    lock.answer = 'yes'
    lock.say_in_the_vault(number, why)
    assert len(opened) == 1 and opened[0].endswith('PRT-0034')


def test_a_copy_of_somebody_elses_item_goes_on_as_a_new_part_and_a_first_save_is_free():
    for note in ({}, {'vault_file': 'urn:one', 'vault_number': 'PRT-0034'}):
        design = Design(file='urn:two', **note)
        lock = make(design, {'PRT-0034': dict(RELEASED, **ONE)})
        assert lock.in_the_vault(design) == ('', '') and lf.is_copy(design) and lf.other_file(design) == 'urn:one'
    design = Design()
    assert make(design, {'PRT-0034': {'known': False, 'mine': False}}).in_the_vault(design) == ('', '')
    assert make(design, {}, token=False).in_the_vault(design) == ('', '')       # nobody can be asked: a draft, nothing written


def test_a_copy_that_showed_no_number_while_it_opened_is_still_known():
    """Work Fusion 2026-12-25: a hub copy was read while it still opened, its empty number was kept, and it got a new number unasked."""
    design = Design(name='BLOCK', file='urn:two', number='')
    lock = make(design, {'PRT-0034': dict(RELEASED, **ONE)})
    assert lock.identity(design) == ('', False)
    design.rootComponent.partNumber = 'PRT-0034'
    assert lock.in_the_vault(design) == ('', '') and lf.is_copy(design)
    noted = Design(name='BLOCK', file='urn:two', number='', vault_file='urn:one', vault_number='PRT-0034')
    assert make(noted, {}).identity(noted) == ('PRT-0034', True)                # the note it brought along says so by itself


def test_a_part_number_typed_in_fusion_makes_the_holders_copy_a_new_part():
    for typed, new in (('BRACKET-2', True), ('PRT-0034', False), ('', False), ('PRT-0099', False)):
        design = Design(file='urn:two', number=typed, vault_file='urn:one', vault_number='PRT-0034')
        lock = make(design, {'PRT-0034': dict(MINE, **ONE)})
        lock.in_the_vault(design)
        assert lf.is_copy(design) is new, typed


def test_after_a_roll_back_the_older_file_is_the_item_again_for_whoever_has_it():
    design = Design(file='urn:two', vault_file='urn:two', vault_number='PRT-0034')
    lock = make(design, {'PRT-0034': dict(MINE, **ONE)})                        # sparkCAD went back to Rev A and its file
    assert lock.in_the_vault(design) == ('', '') and not lf.is_copy(design)
    lock.vault.answers['PRT-0034'] = dict(RELEASED, **ONE)
    assert lock.in_the_vault(design) == ('', '') and lf.is_copy(design)


def test_the_status_bar_says_what_sr_drawing_makes_of_a_copy():
    design = Design(file='urn:two', vault_file='urn:one', vault_number='PRT-0034')
    lock = make(design, {'PRT-0034': dict(RELEASED, **ONE)})
    lock.came_up()
    assert 'SR Drawing makes a new part of it' in lock.ui.statusMessage
    lock.answered({'number': 'PRT-0034', 'state': dict(MINE, **ONE)})
    assert 'SR Drawing makes it PRT-0034' in lock.ui.statusMessage


class LockedSide(Side):
    reason = 'PRT-0034 is checked out by Ana.'

    def locked(self):
        return self.reason

    def rename_part(self, *_a):
        raise AssertionError('a locked model was renamed')


def test_sr_drawing_draws_a_locked_model_but_writes_nothing_into_it(tmp_path):
    side = LockedSide(tmp_path, client=FakeVault(str(tmp_path / 'vault')))
    work = str(tmp_path / 'work')
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    assert state['phase'] == 'split' and side.client.issued() == {}
    assert drawing_job.step(state, work, side)['phase'] == 'list'       # a locked model is never asked to be split (ADR-214)
    data = json.load(open(work + '/' + [f for f in __import__('os').listdir(work) if f.endswith('.json')][0]))
    assert 'Nothing was changed in Fusion' in json.dumps(data)


def test_the_hand_over_names_the_fusion_file(tmp_path):
    step = tmp_path / 'a.step'
    step.write_text('ISO-10303-21;')
    item = _rec(part_number='PRT-0034', fusion_file='urn:one')
    record = handover.build(item, str(step))
    assert record['fusion_file'] == 'urn:one'


def test_sr_drawing_saving_a_part_as_its_own_file_is_let_through_and_only_then():
    """ADR-214: the split saves each inside part as a new file; that save writes nothing over the protected model."""
    lock = make(Design(), {'PRT-0034': RELEASED})
    own = [True]
    lock.own_save = lambda: own[0]
    args = NS(document=lock.app.activeDocument, isOperationCancelled=False, cancelReason='')
    lock.saving(args)
    assert not stopped(lock, SAVE) and not args.isOperationCancelled and lock.said == []
    lock.saved(args)                                    # Fusion says so afterwards too: no "could not stop it" box
    assert lock.said == []
    own[0] = False
    assert stopped(lock, SAVE)


def test_the_save_after_a_split_follows_the_rule_of_the_save_button_for_every_file_it_writes():
    """ADR-214: also when another model is in front, and for a changed part of someone else's."""
    frame, part = Design('ASY-0001 FRAME', 'urn:asm', 'ASY-0001'), Design()
    frame.parentDocument.allDocumentReferences = [NS(referencedDocument=part)]
    lock = make(Design('gadget', 'urn:other', 'gadget'), {'ASY-0001': MINE, 'PRT-0034': RELEASED})
    assert 'PRT-0034' in lock.save_problem(frame)
    lock.vault.answers['PRT-0034'] = MINE
    assert lock.save_problem(frame) == ''
    assert lock.save_problem(Design('gadget', 'urn:three', 'gadget')) == ''
