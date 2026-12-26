"""ADR-316 (Daniel 2026-12-24, on the RTR frame legs: "Parts of each tube leg and member need own part files"): a part with a
solid of its own that also holds other parts stops Save to vault, and one question moves that solid into a component of its
own; the split into files (ADR-214) goes on from there. Stand-ins for Fusion."""
import pytest

import drawing_job
import lifecycle_fusion as lf
from fake_vault import FakeVault
from srdp_lifecycle import flow
from test_built_for_the_vault import LINKED, SCREW, _asm, _rec
from test_drawing_job import Side
from test_rename_in_fusion import _Comp, _Design, _Occ

LEG = _rec('g', 'PRT-0005 LEG', is_linked=True, solids=1, holds_parts=['PRT-0006 LEG, REAR'])


def test_a_part_with_its_own_solid_and_a_part_in_it_stops_the_save_and_is_named():
    line, = flow.built_blockers(_asm(LEG))
    assert line.startswith('PRT-0005 LEG: it has a solid of its own and also holds other parts (PRT-0006 LEG, REAR)')
    assert 'in its own Fusion file, and save that file' in line         # a linked part is put right in its own file
    here = dict(LEG, is_linked=False, in_file=True, solids=2)
    line = flow.built_blockers(_asm(here))[-1]
    assert '2 solids of its own' in line and 'answer Yes' in line


def test_a_solid_drawn_in_the_assembly_itself_stops_it_too():
    line, = flow.built_blockers(_asm(LINKED, solids=1, holds_parts=['PRT-0009 HINGE']))
    assert line.startswith('ASY-0001 FRAME: it has a solid of its own')


def test_a_plate_with_hardware_a_bought_part_and_a_plain_sub_assembly_go_through():
    plate = _rec('p', 'PRT-0007 PLATE', is_linked=True, solids=1, holds_parts=[])
    motor = _rec('m', 'SGM7J-04A7D6E Servo Motor', is_linked=True, solids=1, holds_parts=['Shaft'])
    arm = _rec('a', 'ASY-0002 ARM', is_linked=True, solids=0, holds_parts=['PRT-0009 HINGE'])
    assert flow.built_blockers(_asm(plate, motor, arm, SCREW)) == []


def _read(*inside, **root):
    design = _Design(inside=list(inside))
    for _ in range(root.get('solids', 0)):
        design.rootComponent.bRepBodies.append(_body())
    return design, {r['id']: r for r in lf.component_records(design)}


def _body(solid=True):
    return type('Body', (), {'name': 'Body1', 'isSolid': solid})()


def test_the_model_says_how_many_solids_a_part_has_and_which_parts_sit_in_it():
    rear = _Comp('q', 'PRT-0006 LEG, REAR', bodies=1)
    leg = _Comp('g', 'PRT-0005 LEG', [rear, rear], bodies=1)
    _design, recs = _read(leg, solids=0)
    assert (recs['g']['solids'], recs['g']['holds_parts']) == (1, ['PRT-0006 LEG, REAR'])
    assert (recs['q']['solids'], recs['q']['holds_parts']) == (1, [])
    assert (recs['r']['solids'], recs['r']['holds_parts']) == (0, ['PRT-0005 LEG'])


def test_a_surface_an_empty_component_and_sr_hardware_do_not_count():
    empty = _Comp('e', 'Component3', number='')
    screw = _Comp('s', 'Socket Head Screw', bodies=1)
    screw.attributes = type('A', (), {'itemByName': staticmethod(
        lambda group, name: type('V', (), {'value': 'SSH-M4-12-SS'})() if (group, name) == (
            lf.FASTENER_GROUP, 'part_number') else None)})()
    plate = _Comp('p', 'PRT-0007 PLATE', [empty, screw], bodies=1)
    skin = _Comp('k', 'PRT-0008 LAYOUT', [_Comp('h', 'PRT-0009 HINGE', bodies=1)])
    skin.bRepBodies.append(_body(solid=False))
    _design, recs = _read(plate, skin)
    assert recs['p']['holds_parts'] == [] and recs['k']['solids'] == 0
    assert flow.mixed(list(recs.values())) == []


def test_an_imported_part_in_its_wrapper_counts_as_the_one_part_it_is():
    flange = _Comp('o', 'PRT-0010 FLANGE (1)', [_Comp('i', 'PRT-0010 FLANGE', bodies=1)])
    _design, recs = _read(_Comp('g', 'PRT-0005 LEG', [flange], bodies=1))
    assert recs['g']['holds_parts'] == ['PRT-0010 FLANGE']


class _Solid(object):
    isSolid, name = True, 'Body1'

    def __init__(self, comp, works=True):
        self.parentComponent, self.works = comp, works
        comp.bRepBodies.append(self)

    def _go(self, comp):
        self.parentComponent.bRepBodies.remove(self)
        comp.bRepBodies.append(self)
        self.parentComponent = comp
        return self

    def createComponent(self):
        if not self.works:
            return None
        new = _Comp('new', 'Component7')
        self.parentComponent.occurrences.append(_Occ(new))
        return self._go(new)

    def moveToComponent(self, place):
        if place.design.designIntent == 1 and not len(place.component.bRepBodies):
            raise RuntimeError('Cannot copy a body into this component')
        return self._go(place.component) if self.works else None


def _leg(monkeypatch, *works):
    monkeypatch.setattr(lf, '_unmoved', lambda: 'here')
    leg = _Comp('g', 'PRT-0005 LEG', [_Comp('q', 'PRT-0006 LEG, REAR', bodies=1)])
    solids = [_Solid(leg, w) for w in works]
    design = _Design(inside=[leg])
    design.designIntent = 1
    items = leg.occurrences

    class Places(type(items)):
        def addNewComponent(self, _at):
            place = _Occ(_Comp('new', 'Component7'))
            place.deleteMe = lambda: self.remove(place)
            place.design = design
            self.append(place)
            return place
    leg.occurrences = Places(items)
    return design, leg, solids


def test_one_solid_goes_into_a_new_component_beside_the_parts(monkeypatch):
    design, leg, solids = _leg(monkeypatch, True)
    leg.bRepBodies.append(_body(solid=False))
    assert lf.solids_out(design, 'g') == 1
    assert [o.component.id for o in leg.occurrences] == ['q', 'new'] and len(leg.bRepBodies) == 1       # the surface stays
    assert list(leg.occurrences[1].component.bRepBodies) == solids


def test_several_solids_go_into_one_new_component_and_the_design_is_an_assembly_again(monkeypatch):
    # tried live: an Assembly design refuses the first solid, "The target document is an Assembly design"
    design, leg, solids = _leg(monkeypatch, True, True)
    assert lf.solids_out(design, 'g') == 2
    assert [o.component.id for o in leg.occurrences] == ['q', 'new'] and design.designIntent == 1
    assert list(leg.occurrences[1].component.bRepBodies) == solids and len(leg.bRepBodies) == 0


@pytest.mark.parametrize('works, left, said', [((False,), 1, 'did not make'), ((False, True), 2, 'does not put its 2 solids together'),
                                               ((True, False), 1, 'moved only 1 of its 2')])
def test_what_fusion_does_not_move_is_an_error_and_no_empty_component_stays(monkeypatch, works, left, said):
    design, leg, _solids = _leg(monkeypatch, *works)
    with pytest.raises(RuntimeError, match=said):
        lf.solids_out(design, 'g')
    assert len(leg.bRepBodies) == left and design.designIntent == 1
    assert all(len(o.component.bRepBodies) for o in leg.occurrences)


class LegSide(Side):
    """A frame file with a leg in it that has its own solid and holds the rear leg."""
    refuses = False

    def __init__(self, *a, **k):
        Side.__init__(self, *a, **k)
        self.moved, self.renamed, self.is_locked = False, True, ''
        self.pn = {'r': 'ASY-0001', 'g': 'PRT-0005', 'q': 'PRT-0006', 'n': 'PRT-0007', 'b': ''}

    def records(self):
        rows = [_rec('r', 'ASY-0001 FRAME', is_root=True, has_children=True, solids=0, holds_parts=['PRT-0005 LEG']),
                _rec('g', 'PRT-0005 LEG', in_file=True, has_children=True, solids=0 if self.moved else 1,
                     holds_parts=['PRT-0006 LEG, REAR']),
                _rec('q', 'PRT-0006 LEG, REAR', in_file=True, solids=1, holds_parts=[])]
        return rows + ([_rec('n', 'PRT-0007 TUBE', in_file=True, solids=1, holds_parts=[])] if self.moved else [])

    def locked(self):
        return self.is_locked

    def solids_out(self, cid):
        self.calls.append('out ' + cid)
        if self.refuses:
            raise RuntimeError('no')
        self.moved = True


def _run(tmp_path, side, yes=None):
    work, state, asked = str(tmp_path / 'work'), drawing_job.fresh_state(), []
    while state['phase'] != 'done':
        if state['phase'] == 'solids_ask':
            asked.append(drawing_job.solids_question(state))
            state = drawing_job.solids_answered(state, yes)
        else:
            assert isinstance(drawing_job.progress(state), str)
            state = drawing_job.step(state, work, side)
    return flow.load_work(work), asked


def _side(tmp_path):
    return LegSide(tmp_path, client=FakeVault(str(tmp_path / 'vault')))


def test_yes_moves_the_solid_and_reads_the_design_again(tmp_path):
    side = _side(tmp_path)
    data, asked = _run(tmp_path, side, True)
    text, = asked
    assert 'PRT-0005 LEG: a solid of its own, and in it PRT-0006 LEG, REAR' in text and '%' not in text
    assert [c for c in side.calls if c.startswith('out')] == ['out g']
    assert 'PRT-0007 TUBE' in [r['name'] for r in data['records']] and flow.mixed(data['records']) == []


def test_no_asks_once_changes_nothing_and_the_save_stays_blocked(tmp_path):
    side = _side(tmp_path)
    data, asked = _run(tmp_path, side, False)
    assert len(asked) == 1 and not [c for c in side.calls if c.startswith('out')]
    assert 'PRT-0005 LEG: it has a solid of its own' in flow.built_blockers(data['records'])[-1]


def test_what_fusion_refuses_is_said_and_not_asked_again(tmp_path):
    side = _side(tmp_path)
    side.refuses = True
    data, asked = _run(tmp_path, side, True)
    assert len(asked) == 1
    assert data['number_problems'][0].startswith('PRT-0005 LEG: its own solid was not put in a component of its own (no)')


def test_a_model_not_checked_out_is_never_asked_about(tmp_path):
    side = _side(tmp_path)
    side.is_locked = 'PRT-0001 is not checked out to you.'
    assert _run(tmp_path, side)[1] == []
