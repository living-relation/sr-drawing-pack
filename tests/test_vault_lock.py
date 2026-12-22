"""ADR-203: a vault model can be changed in Fusion only by the engineer who has it checked out; Save As stays open."""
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
        self.parentDocument = NS(isSaved=bool(file), dataFile=NS(id=file), products=None)
        self.rootComponent = NS(name=name, partNumber=number, attributes=Attrs(note), id='root', description='')
        self.activeComponent = NS(parentDesign=self)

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
    lock.panels = {'Extrude': ['SolidCreatePanel'], 'MeasureCommand': ['InspectPanel', 'Package3DPanel']}
    lock.vault, lock.ran, lock.clock = client, ran, [0.0]
    lock.states.clock = lambda: lock.clock[0]
    lock.posted, lock.show_again = [], lambda: None
    lock.post = lock.posted.append
    return lock


def stopped(lock, command):
    args = NS(commandId=command, isCanceled=False)
    lock.starting(args)
    return args.isCanceled


@pytest.mark.parametrize('command, panels, said', [
    ('PLM360SaveCommand', (), 'save'), ('PLM360SaveAsLatestCommand', (), 'save'),
    ('Extrude', ('SolidCreatePanel',), 'edit'), ('FusionDragComponentsCommand', (), 'edit'), ('DeleteCommand', (), 'edit'),
    ('FusionDcFilletEditCommand', (), 'edit'), ('SketchActivate', (), 'edit'), ('FusionRollCommand', (), 'edit'),
    ('UnsuppressJointOccurrenceCmd', (), 'edit'), ('srFastenerInsertCmd', (), 'edit'), ('GetLatestCmd', (), 'edit'),
    ('PLM360SaveAsCommand', (), ''), ('FusionSaveAsComponentCommand', (), ''), ('FusionSaveAsSTLCommand', (), ''),
    ('MeasureCommand', ('InspectPanel', 'Package3DPanel'), ''), ('FusionHalfSectionViewCommand', ('InspectPanel',), ''),
    ('ExportCommand', (), ''), ('SketchExportToDXFCommand', (), ''), ('VisibilityToggleCmd', (), ''),
    ('PushDeriveCommand', ('SolidCreatePanel',), ''), ('UndoCommand', (), ''), ('SelectCommand', ('SelectPanel',), ''),
    ('BeginEditInPlaceCmd', (), ''), ('srDrawingCmd', (), ''), ('srExportCmd', (), ''), ('OrbitCommand', (), ''),
    ('ViewGroundShadowCommand', (), ''), ('SnapshotCmd', ('SnapshotPanel',), 'edit')])
def test_looking_and_save_as_stay_open_and_changes_are_known(command, panels, said):
    assert checkout.kind(command, panels) == said


def test_a_released_model_is_locked_and_a_checked_out_one_is_not():
    lock = make(Design(), {'PRT-0034': RELEASED})
    assert stopped(lock, 'Extrude') and stopped(lock, 'PLM360SaveCommand')
    assert 'start a change' in lock.said[0][2]
    assert not stopped(lock, 'MeasureCommand') and not stopped(lock, 'PLM360SaveAsCommand')
    lock.vault.answers['PRT-0034'] = MINE               # checked out in sparkCAD a moment ago: it counts at once
    assert not stopped(lock, 'Extrude') and not stopped(lock, 'PLM360SaveCommand')
    lock.vault.answers['PRT-0034'] = dict(MINE, mine=False)     # checked in again: the next save finds out
    lock.clock[0] = 30
    assert not stopped(lock, 'Extrude') and stopped(lock, 'PLM360SaveCommand')


def test_a_design_that_is_not_in_the_vault_is_never_locked():
    for design in (Design('gadget', number='gadget'), Design('9452K12', number='9452K12'), Design(number='PRT-0099',
                                                                                                name='PRT-0099 LID')):
        assert not stopped(make(design, {}), 'PLM360SaveCommand')
    assert make(Design('gadget', number='gadget'), {}).vault.asked == []


def test_no_answer_keeps_what_was_known_and_never_opens_a_locked_model():
    down = vault_client.VaultUnavailable('sparkCAD did not answer.')
    lock = make(Design(), {'PRT-0034': down})
    assert stopped(lock, 'Extrude') and 'did not answer' in lock.said[0][2]
    lock = make(Design(), {'PRT-0034': MINE})
    assert not stopped(lock, 'Extrude')
    lock.vault.answers['PRT-0034'], lock.clock[0] = down, 999
    assert not stopped(lock, 'PLM360SaveCommand')
    assert stopped(make(Design(), {'PRT-0034': MINE}, token=False), 'Extrude')      # nobody signed in


def test_a_save_as_copy_is_free_and_the_first_model_stays_locked():
    first = Design()
    lock = make(first, {'PRT-0034': RELEASED})
    assert not stopped(lock, 'PLM360SaveAsCommand')
    copy = first.save_as('urn:two')
    lock.app.activeDocument = copy
    assert not stopped(lock, 'Extrude') and not stopped(lock, 'PLM360SaveCommand')
    lock.app.activeDocument = first
    assert stopped(lock, 'Extrude')
    # made in the web hub, where SR Tools did not see it: sparkCAD's own file id tells
    away = make(Design(file='urn:three'), {'PRT-0034': dict(RELEASED, fusion_file='urn:one')})
    assert not stopped(away, 'Extrude')


def test_a_part_edited_in_place_needs_its_own_check_out():
    asm = Design('ASY-0007 HANGER', 'urn:asm', 'ASY-0007')
    asm.activeComponent = NS(parentDesign=Design())
    lock = make(asm, {'ASY-0007': MINE, 'PRT-0034': RELEASED})
    assert stopped(lock, 'Extrude') and lock.said[0][1] == 'PRT-0034'


def test_the_state_is_shown_when_a_model_comes_up():
    lock = make(Design(), {'PRT-0034': RELEASED})
    lock.answered({'number': 'PRT-0034', 'state': RELEASED})
    assert lock.ui.statusMessage.startswith('LOCKED: PRT-0034 has no open change')
    lock.answered({'number': 'PRT-0034', 'state': MINE})
    assert lock.ui.statusMessage == 'PRT-0034 is checked out by you.'
    lock.answered({'number': 'PRT-0034', 'state': RELEASED})
    lock.app.activeDocument = Design('SRDP_COPY', 'urn:copy', '')
    lock.came_up()      # Save As under a plain name: the old text would be about the first model
    assert lock.ui.statusMessage == ''
    lock.app.activeDocument = Design()
    lock.came_up()
    assert lock.ui.statusMessage.startswith('LOCKED')
    lock.ui.statusMessage = ''          # Fusion empties the bar after a model has come up
    lock.answered({'show': True})
    assert lock.ui.statusMessage.startswith('LOCKED')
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
    assert not lf.is_copy(copy) and lf.file_note(copy) == {'file': 'urn:two', 'number': 'PRT-0050', 'ok': False}


@pytest.mark.parametrize('yes', [True, False])
def test_the_engineer_says_whether_a_new_file_takes_the_items_place(yes):
    design = Design(file='urn:two')
    lock = make(design, {'PRT-0034': dict(MINE, fusion_file='urn:one')})
    lock._yes = lambda _text: yes
    lock.sort_out_copy(design)
    assert lf.is_copy(design) is not yes and lf.file_note(design)['ok'] is yes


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
    item = _rec(part_number='PRT-0034', source_override='made', fusion_file='urn:one', fusion_file_confirmed=False)
    record = handover.build(item, str(step))
    assert record['fusion_file'] == 'urn:one' and 'fusion_file_confirmed' not in record
