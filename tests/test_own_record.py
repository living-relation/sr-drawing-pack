"""ADR-322: a file made with Save As uses the record of the file it came from until it has a part number of its own, so what an
SR tool writes on the copy changed the first file too. The stand-in answers as work Fusion did on 2026-12-24 (made-up files)."""
import os
import types

import pytest

import lifecycle_fusion as lf
from srdp_lifecycle import own_record as own
from test_vault_lock import Attrs

NS = types.SimpleNamespace
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Cloud(object):
    """Autodesk's records: {model id: record}; a record is {'first': model id, 'name', 'partNumber', 'description'}."""

    def __init__(self):
        self.at, self.sent, self.down, self.lag, self.now, self.asked = {}, [], False, {}, 100.0, []

    def file(self, model, name, number, text='', of=None):
        self.at[model] = self.at[of] if of else {'first': model, 'name': name, 'partNumber': number, 'description': text}
        comp = Comp(self, model, name)
        return comp.parentDesign

    def send(self, query, given):
        self.sent.append(query.split('(')[0])
        if self.down:
            raise RuntimeError('no connection')
        if 'sharedPartNumber' in query:
            used = [r for r in self.at.values() if r['partNumber'] == given['partNumber']]
            if used and used[0].get('trashed'):
                return {'sharedPartNumber': {'isPresent': True, 'isModeled': False, 'component': None}}
            return {'sharedPartNumber': {'isPresent': bool(used), 'isModeled': bool(used), 'component': {
                'primaryModel': {'designItem': {'name': used[0]['name']}}} if used else None}}
        if 'updateComponentDescription' in query:
            given = given['input']
            record = next(r for r in self.at.values() if given['componentId'] == 'c-' + r['first'])
            record['description'] = given['description']
            return {'updateComponentDescription': {'id': given['componentId'], 'description': {'value': record['description']}}}
        if 'mutation' in query:
            given = given['input']
            old = self.at[given['modelId']]
            self.at[given['modelId']] = dict(old, first=given['modelId'], partNumber=given['partNumber'])
            self.lag[given['modelId']] = old         # Fusion itself still writes to the old one, until it had a moment to itself
        if 'modelId' not in given:          # several models in one question (ADR-344)
            self.asked += given.values()
            return {key: self.model(m) for key, m in given.items()}
        return {'model': self.model(given['modelId'])}

    def model(self, model):
        record = self.at[model]
        alone = sum(r is record for r in self.at.values()) == 1
        return {'id': model, 'component': {
            'id': 'c-' + record['first'], 'isStandalone': alone, 'name': {'value': record['name']}, 'partNumber': {'value': record['partNumber']},
            'description': {'value': record['description'] or None},
            'primaryModel': {'id': record['first'], 'designItem': {
                'name': record.get('inside') or record['name'],
                'tipRootModel': {'id': 'top' if record.get('inside') else record['first']}}}}}


class Comp(object):
    def __init__(self, cloud, model, name):
        self.__dict__.update(cloud=cloud, model=model, id='root', name=name, attributes=Attrs({}), material=None)
        self.allOccurrences = self.occurrences = NS(count=0)
        self.allOccurrencesByComponent = lambda c: NS(count=1, item=lambda _i: NS(dataComponent=NS(mfgdmModelId=c.model)))
        self.body = NS(material=None, name='Body1')
        self.bRepBodies = NS(count=1, item=lambda _i: self.body)
        self.dataComponent = NS(mfgdmModelId='')       # as in Fusion: a top component's own entry is empty
        self.parentDesign = NS(rootComponent=self, rootDataComponent=NS(mfgdmModelId=model), parentDocument=NS(isSaved=True, dataFile=NS(id='urn:' + model)))

    def _record(self):
        return self.cloud.lag.get(self.model) or self.cloud.at[self.model]

    def _number(self, number):
        there = [r for r in self.cloud.at.values() if r['partNumber'] == number and r is not self._record()]
        if there:
            self.cloud.at[self.model] = there[0]        # Fusion ties the two files and says nothing
        else:
            self._record().update(partNumber=number)

    partNumber = property(lambda s: s.cloud.at[s.model]['partNumber'], _number)
    description = property(lambda s: s.cloud.at[s.model]['description'], lambda s, v: s._record().update(description=v))


def twice(cloud, write):
    """The write as the job does it: once more, a step later, when Fusion's cloud is not ready."""
    told = write()
    if own.WAIT not in str(told):
        return told
    cloud.now += own.GIVEN_WAIT_S       # by the clock only: a job of many steps gives Fusion no moment to itself, so `lag` stays (2026-12-26)
    return write()


@pytest.fixture
def pair(monkeypatch):
    cloud = Cloud()
    monkeypatch.setattr(own, 'time', NS(monotonic=lambda: cloud.now))
    monkeypatch.setattr(own, '_given', {})
    monkeypatch.setattr(own, '_send', cloud.send)
    monkeypatch.setattr(own, '_hub', lambda: 'hub')
    first = cloud.file('A', 'PAIR A', '2026-10-05-15-28-15-864', 'BEFORE')
    return cloud, first, cloud.file('B', 'PAIR A COPY', '', of='A')


def told(design):
    return design.rootComponent.partNumber, design.rootComponent.description


def test_a_copy_gets_its_own_number_before_anything_else_is_written(pair):
    _cloud, first, copy = pair
    new = {'name': 'PLATE', 'number': 'PRT-0050', 'description': 'CHANGED'}
    assert own.WAIT in lf.rename_part(copy, 'root', new)[0][1]
    assert told(copy) == ('PRT-0050', 'BEFORE') and told(first) == ('2026-10-05-15-28-15-864', 'BEFORE')
    assert twice(_cloud, lambda: lf.rename_part(copy, 'root', new)) == []
    assert told(copy) == ('PRT-0050', 'CHANGED') and told(first) == ('2026-10-05-15-28-15-864', 'BEFORE')
    _cloud.lag.clear()          # a later click: Fusion had its moment
    assert lf.write_numbers(copy, {'root': 'PRT-0051'}) == []
    assert told(copy)[0] == 'PRT-0051' and told(first)[0] == '2026-10-05-15-28-15-864'


def test_the_file_others_were_copied_from_does_not_change_its_copies(pair):
    cloud, first, copy = pair
    assert twice(cloud, lambda: lf.write_numbers(first, {'root': 'PRT-0050'})) == []
    assert told(first) == ('PRT-0050', 'BEFORE') and told(copy) == ('2026-10-05-15-28-15-864', 'BEFORE')


def test_a_number_in_use_stops_the_write_and_names_the_file(pair):
    cloud, first, copy = pair
    cloud.file('C', 'OTHER', 'PRT-0050')
    (_name, text), = lf.write_numbers(copy, {'root': 'PRT-0050'})
    assert 'the file "PAIR A"' in text and 'PRT-0050 is in use already' in text
    assert told(first) == told(copy) == ('2026-10-05-15-28-15-864', 'BEFORE')
    assert lf.file_note(copy)['number'] == ''


def test_a_copy_never_notes_the_first_files_number_as_its_own(pair):
    cloud, _first, _copy = pair
    cloud.file('P', 'PRT-0034 PLATE', 'PRT-0034', 'PLATE')
    copy = cloud.file('Q', '', '', of='P')
    new = {'name': 'PLATE', 'number': 'PRT-0034', 'description': 'CHANGED'}
    for problems in (lf.write_numbers(copy, {'root': 'PRT-0034'}), lf.rename_part(copy, 'root', new)):
        assert 'its own part number first' in problems[0][1] and 'all the same' not in problems[0][1]
    assert lf.file_note(copy)['number'] == '' and told(copy) == ('PRT-0034', 'PLATE')


def test_no_answer_means_nothing_is_written(pair):
    cloud, first, copy = pair
    cloud.down = True
    (_name, text), = lf.rename_part(copy, 'root', {'name': 'PLATE', 'number': 'PRT-0050', 'description': 'CHANGED'})
    assert 'no connection' in text and told(first) == ('2026-10-05-15-28-15-864', 'BEFORE')
    assert lf.file_note(copy)['number'] == 'PRT-0050'      # the vault gave it to this file (ADR-210)


def test_our_own_part_can_still_change_after_someone_copied_it(monkeypatch, pair):
    cloud, _first, _copy = pair
    ours = cloud.file('P', 'PRT-0034 PLATE', 'PRT-0034', 'PLATE')
    theirs = cloud.file('Q', '', '', of='P')
    lf.stamp(ours, 'PRT-0034')
    assert lf.rename_part(ours, 'root', {'name': 'PRT-0034 PLATE', 'number': 'PRT-0034', 'description': 'PLATE, NEW'}) == []
    theirs.rootComponent.attributes = Attrs({'vault_file': 'urn:P', 'vault_number': 'PRT-0034'})
    monkeypatch.setattr(lf, '_find_material', lambda _d, _n: NS(name='Steel'))
    monkeypatch.setattr(lf, 'default_material', lambda _d: '')
    (_name, text), = lf.write_material(theirs, 'root', 'Steel')
    assert 'the material Steel was not written' in text and 'the file "PRT-0034 PLATE"' in text
    assert theirs.rootComponent.body.material is None


def test_a_file_still_on_its_way_to_the_cloud_waits_and_a_new_one_is_free(pair):
    cloud, first, _copy = pair
    first.rootDataComponent = None
    assert own.ready(first.rootComponent, first, 'PRT-0050') == own.WAIT
    first.rootComponent.parentDesign = NS(parentDocument=NS(dataFile=None))
    assert own.ready(first.rootComponent, first, 'PRT-0050') == '' and cloud.sent == []


def sr_bom(monkeypatch):
    import importlib
    import sys
    for name in ('adsk', 'adsk.core', 'adsk.fusion'):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    package = types.ModuleType('srbom_here')
    package.__path__ = [os.path.join(ROOT, 'SRBom')]
    monkeypatch.setitem(sys.modules, 'srbom_here', package)
    ops = importlib.import_module('srbom_here.bom_ops')
    monkeypatch.setattr(ops, 'drawing', lambda: (lf, None, None))
    monkeypatch.setattr(ops.core, 'merge_edits', lambda rows: rows)
    monkeypatch.setattr(ops.core, 'edits', lambda row: row['typed'])
    return ops


def test_sr_bom_writes_nothing_on_a_copy_that_gets_no_number(monkeypatch, pair):
    cloud, first, copy = pair
    ops = sr_bom(monkeypatch)
    (_name, field, why), = ops.apply_rows(copy, [{'id': 'root', 'name': 'COPY', 'typed': {'description': 'CHANGED'}}])
    assert field == 'description' and 'the file "PAIR A"' in why and 'its own part number first' in why
    assert told(first) == told(copy) == ('2026-10-05-15-28-15-864', 'BEFORE')
    both = [{'id': 'root', 'name': 'COPY', 'typed': {'description': 'CHANGED', 'part_number': 'MY-1'}}]
    # the number is written at once, so only the description is named, and it says what to do
    assert ops.apply_rows(copy, both) == [('COPY', 'description', ops.AGAIN)] and 'open SR BOM again' in ops.AGAIN
    assert told(copy) == ('MY-1', 'BEFORE')
    cloud.now += own.GIVEN_WAIT_S
    assert ops.apply_rows(copy, both) == []
    assert told(copy) == ('MY-1', 'CHANGED') and told(first) == ('2026-10-05-15-28-15-864', 'BEFORE')


def test_sr_bom_says_when_a_number_is_written_but_not_shown_yet(monkeypatch, pair):
    cloud, _first, copy = pair
    ops = sr_bom(monkeypatch)
    monkeypatch.setattr(Comp, 'partNumber', property(lambda s: s._record()['partNumber'], Comp._number))
    only = [{'id': 'root', 'name': 'COPY', 'typed': {'part_number': 'MY-1'}}]
    assert ops.apply_rows(copy, only) == [('COPY', 'part_number', ops.NOT_SHOWN)]
    assert cloud.at['B']['partNumber'] == 'MY-1'


def test_a_number_another_file_has_is_not_written_on_a_file_of_its_own(pair):
    cloud, first, _copy = pair
    other = cloud.file('F', 'OTHER', 'PRT-0060', 'OTHER')
    cloud.file('G', 'TAKEN', 'PRT-0050', 'KEEP')
    (_name, text), = lf.write_numbers(other, {'root': 'PRT-0050'})
    assert 'PRT-0050 is in use already by the file "TAKEN"' in text and told(other) == ('PRT-0060', 'OTHER')
    assert lf.file_note(other)['number'] == ''
    assert lf.write_numbers(other, {'root': 'PRT-0061'}) == [] and told(other) == ('PRT-0061', 'OTHER')


def test_a_number_that_is_in_the_same_file_already_or_moved_with_its_part_is_no_clash(pair):
    cloud, _first, _copy = pair
    one = cloud.file('F', 'MOTOR', 'SGM-1', 'MOTOR')
    cloud.file('G', 'MOTOR', 'SGM-2', 'MOTOR')
    comp = one.rootComponent
    assert own.ready(comp, one, 'SGM-2') and own.ready(comp, one, 'SGM-2', had=lambda: True) == ''
    # work Fusion 2026-12-25: 55 new numbers in one file took 27 minutes, because each one first read the numbers of all 62 parts
    assert own.ready(comp, one, 'SGM-3', had=lambda: pytest.fail('a free number needs no look at the other parts')) == ''
    assert lf.shared_by(one, comp, 'SGM-2') and lf.shared_by(one, comp, 'SGM-2', moved=True) == ''


def test_the_job_writes_again_until_the_cloud_is_ready_and_waits_only_once(monkeypatch):
    import drawing_job
    clock = [10.0]
    monkeypatch.setattr(drawing_job, 'time', NS(monotonic=lambda: clock[0]))
    wait = [('PLATE', 'could not write PRT-0050. ' + own.WAIT)]
    state = {'phase': 'number', 'numbers': {'a': 'PRT-0050'}, 'problems': ['before']}
    done = dict(state, numbers={})
    held = drawing_job._written(state, done, wait)
    assert held['numbers'] == state['numbers'] and held['problems'] == ['before']
    clock[0] += 20
    assert drawing_job._written(held, dict(held, numbers={}), [])['problems'] == ['before']
    clock[0] += drawing_job.CLOUD_WAIT_S
    late = drawing_job._written(held, dict(held, numbers={}), wait)
    assert late['numbers'] == {} and late['problems'] == ['before'] + wait
    assert drawing_job._written(late, dict(late, numbers={}), wait)['problems'] == ['before'] + wait * 2


def test_a_number_in_the_trash_still_counts_and_the_text_says_so(pair):
    cloud, _first, _copy = pair
    cloud.file('T', 'GONE', 'PRT-0070')
    cloud.at['T']['trashed'] = True
    other = cloud.file('F', 'OTHER', 'PRT-0060')
    (_name, text), = lf.write_numbers(other, {'root': 'PRT-0070'})
    assert 'PRT-0070 is in use already' in text and 'maybe one in the trash' in text and told(other)[0] == 'PRT-0060'


def test_a_linked_part_is_found_through_its_placement(pair):
    """A split-off part shares the record of the part inside the assembly's older version; the number is its own."""
    cloud, _first, _copy = pair
    cloud.file('IN', 'PIN', 'PRT-0032', 'PIN')
    pin = cloud.file('PIN', '', '', of='IN')
    pin.rootComponent.id = 'pin'
    top = cloud.file('ASY', 'BRACKET', 'ASY-0005')
    assert own.look(pin.rootComponent, top, cloud.send)[:2] == ('copy', 'PIN')
    assert 'its own part number first' in lf.shared_by(top, pin.rootComponent, 'PRT-0032')
    assert lf.shared_by(top, pin.rootComponent, 'PRT-0032', moved=True) == ''
    assert lf.shared_by(pin, pin.rootComponent, 'PRT-0032')
    lf.stamp(pin, 'PRT-0032')
    assert lf.shared_by(pin, pin.rootComponent, 'PRT-0032') == ''


def test_a_copy_of_a_vault_part_gets_the_description_too(pair):
    """Seen live 2026-12-25: what was read before the new number came made the second try stop without a word."""
    cloud, _first, _copy = pair
    ours = cloud.file('P', 'PRT-0034 COVER', 'PRT-0034', 'COVER')
    lf.stamp(ours, 'PRT-0034')
    copy = cloud.file('Q', 'PRT-0034 COVER', '', of='P')
    copy.rootComponent.attributes = Attrs({'vault_file': 'urn:P', 'vault_number': 'PRT-0034'})
    known = {}
    assert lf.component_records(copy, known)[0]['copy_of'] == 'PRT-0034' and known['root'] == ['PRT-0034', 'COVER']
    new = {'name': 'PRT-0050 LID', 'number': 'PRT-0050', 'description': 'LID'}
    assert own.WAIT in lf.rename_part(copy, 'root', new, known)[0][1]
    assert own.WAIT in lf.rename_part(copy, 'root', new, known)[0][1]        # a moment later the cloud is still busy
    assert twice(cloud, lambda: lf.rename_part(copy, 'root', new, known)) == []
    assert told(copy) == ('PRT-0050', 'LID') and told(ours) == ('PRT-0034', 'COVER') and known['root'] == ['PRT-0050', 'LID']
    lf.settle(copy, known)
    assert lf.component_records(copy, known)[0]['part_number'] == 'PRT-0050' and not lf.is_copy(copy)


def test_a_description_that_cannot_be_written_is_said(pair):
    cloud, _first, _copy = pair
    cloud.file('P', 'OTHER', 'PRT-0050', 'OTHER')
    mine = cloud.file('Q', 'PLATE', '', of='P')
    cloud.file('R', 'THIRD', 'PRT-0034', 'THIRD')
    lf.stamp(mine, 'PRT-0034')                  # its own note says PRT-0034, Fusion shows the number it shares
    new = {'name': 'PLATE', 'number': 'PRT-0034', 'description': 'OTHER'}
    assert lf.rename_part(mine, 'root', new) == []
    (_name, text), = lf.rename_part(mine, 'root', dict(new, description='PLATE'))
    assert 'was not written' in text and 'the file "OTHER"' in text and told(mine)[1] == 'OTHER'


def _copied_assembly(cloud):
    """A hub copy of ASY-0001 with PRT-0002 inside; both files still use the first one's records."""
    cloud.file('A1', 'ASY-0001 FRAME', 'ASY-0001', 'FRAME')
    cloud.file('I1', 'PRT-0002 BLOCK', 'PRT-0002', 'BLOCK')
    copy, inside = cloud.file('A2', 'ASY-0001 FRAME', '', of='A1'), cloud.file('I2', 'PRT-0002 BLOCK', '', of='I1').rootComponent
    inside.id, inside.parentDesign = 'in', copy
    occ = NS(component=inside, isReferencedComponent=False, assemblyContext=None, name='BLOCK:1', fullPathName='BLOCK:1')
    copy.rootComponent.allOccurrences = copy.rootComponent.occurrences = NS(count=1, item=lambda _i: occ)
    copy.rootComponent.attributes = Attrs({'vault_file': 'urn:A1', 'vault_number': 'ASY-0001'})
    return copy, inside


def test_a_number_given_in_a_copy_is_not_taken_for_the_first_models(pair):
    """Seen live 2026-12-25: SR BOM gave a part in a copy its number, and the next SR Drawing click gave it another one."""
    cloud, _first, _copy = pair
    copy, inside = _copied_assembly(cloud)

    def numbers(design=copy):
        return [(r['name'], r['part_number']) for r in lf.component_records(design)]
    assert numbers() == [('FRAME', ''), ('BLOCK', '')]
    assert own.WAIT in lf.shared_by(copy, inside, 'PRT-0005')                   # the number is there from now on
    assert numbers() == [('FRAME', ''), ('BLOCK', 'PRT-0005')]
    copy.parentDocument.dataFile.id = 'urn:A3'                                  # a copy of the copy asks again
    assert numbers() == [('FRAME', ''), ('BLOCK', '')]


def test_a_copy_numbered_in_sr_bom_is_settled_by_the_next_click(pair, monkeypatch, tmp_path):
    import drawing_job
    from fake_vault import FakeVault
    from test_drawing_job import Side
    cloud, _first, _copy = pair
    copy, _inside = _copied_assembly(cloud)
    copy.rootComponent.partNumber = 'ASY-0007'
    lf.note_numbered(copy, copy.rootComponent, 'ASY-0007')
    top = lf.component_records(copy)[0]
    assert top['part_number'] == 'ASY-0007' and top['numbered_here'] and lf.is_copy(copy) and top['copy_of'] == 'ASY-0001'
    lf.settle(copy)
    assert not lf.is_copy(copy) and lf.file_note(copy)['number'] == 'ASY-0007'
    side = Side(tmp_path, client=FakeVault(str(tmp_path / 'v')))
    side.pn, records = {'r': 'ASY-0007', 'b': 'PRT-0005'}, side.records
    side.records = lambda: [dict(r, numbered_here=True) for r in records()]
    assert drawing_job.step(drawing_job.fresh_state(), str(tmp_path / 'w'), side)['phase'] == 'number'     # settle runs there


def _off_an_assembly(cloud):
    """A part that was split off: its record still has the part inside the assembly as its first owner (62 of 62, work Fusion 2026-12-26)."""
    cloud.at['INNER'] = {'first': 'INNER', 'name': 'BLOCK, FRONT', 'partNumber': 'PRT-0591', 'description': 'BLOCK, FRONT', 'inside': 'RIG'}
    return cloud.file('S', 'PRT-0591 BLOCK, FRONT', '', of='INNER')


def test_a_part_that_was_split_off_takes_a_new_description_before_it_ever_noted_its_number(pair, monkeypatch):
    """The Save to vault window refused it: "It shares its part number with the file", and named the part's own old name."""
    cloud, split = pair[0], _off_an_assembly(pair[0])
    assert own.look(split.rootComponent, split, cloud.send)[0] == 'split' and lf.own_number(split) == ''
    new = {'name': 'PRT-0591 BLOCK, FRONT, LONG', 'number': 'PRT-0591', 'description': 'BLOCK, FRONT, LONG'}
    assert lf.rename_part(split, 'root', new) == [] and told(split) == ('PRT-0591', 'BLOCK, FRONT, LONG')
    monkeypatch.setattr(lf, '_find_material', lambda _d, _n: NS(name='Steel'))
    monkeypatch.setattr(lf, 'default_material', lambda _d: '')
    lf.write_material(split, 'root', 'Steel')
    assert split.rootComponent.body.material is not None


def test_a_copy_of_a_part_that_was_split_off_still_writes_nothing(pair):
    split = _off_an_assembly(pair[0])
    split.rootComponent.attributes = Attrs({'vault_file': 'urn:OTHER', 'vault_number': 'PRT-0591'})
    (_name, text), = lf.rename_part(split, 'root', {'name': 'X', 'number': 'PRT-0591', 'description': 'X'})
    assert 'the file "RIG"' in text and told(split) == ('PRT-0591', 'BLOCK, FRONT')


def test_a_refused_part_keeps_its_file_name_too(pair):
    """Work Fusion 2026-12-26: the file had the new name already when the description was refused."""
    cloud, _first, copy = pair
    cloud.file('C', 'OTHER', 'PRT-0050')
    copy.parentDocument = copy.rootComponent.parentDesign.parentDocument
    copy.parentDocument.dataFile.name = 'PAIR A COPY'
    (_name, text), = lf.rename_file(copy, {'name': 'PRT-0050 PLATE', 'number': 'PRT-0050', 'description': 'PLATE'})
    assert 'in use already' in text and copy.parentDocument.dataFile.name == 'PAIR A COPY'
    sent = len([q for q in cloud.sent if 'mutation' in q])
    assert lf.rename_file(copy, {'name': 'PRT-0060 PLATE', 'number': 'PRT-0060', 'description': 'PLATE'}) == []
    assert copy.parentDocument.dataFile.name == 'PRT-0060 PLATE' and len([q for q in cloud.sent if 'mutation' in q]) == sent == 0


def test_a_description_the_cloud_does_not_take_is_not_written_at_all(pair):
    """Fusion's own field would still write it into the other file."""
    cloud, first, copy = pair
    new = {'name': 'PLATE', 'number': 'PRT-0050', 'description': 'CHANGED'}
    send = cloud.send

    def refuses(query, given):
        if 'updateComponentDescription' in query:
            raise RuntimeError('refused')
        return send(query, given)
    own._send, known = refuses, {}
    (_name, text), = twice(cloud, lambda: lf.rename_part(copy, 'root', new, known))
    assert 'did not keep the description' in text and 'root' not in known       # read again before it is shown
    assert told(copy) == ('PRT-0050', 'BEFORE') and told(first) == ('2026-10-05-15-28-15-864', 'BEFORE')
