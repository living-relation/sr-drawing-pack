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
        self.at, self.sent, self.down = {}, [], False

    def file(self, model, name, number, text='', of=None):
        self.at[model] = self.at[of] if of else {'first': model, 'name': name, 'partNumber': number, 'description': text}
        comp = Comp(self, model, name)
        return NS(rootComponent=comp, parentDocument=comp.parentDesign.parentDocument)

    def send(self, query, given):
        self.sent.append(query.split('(')[0])
        if self.down:
            raise RuntimeError('no connection')
        if 'sharedPartNumber' in query:
            used = any(r['partNumber'] == given['partNumber'] for r in self.at.values())
            return {'sharedPartNumber': {'isPresent': used, 'isModeled': used}}
        if 'mutation' in query:
            given = given['input']
            old = self.at[given['modelId']]
            self.at[given['modelId']] = dict(old, first=given['modelId'], partNumber=given['partNumber'])
        model, record = given['modelId'], self.at[given['modelId']]
        alone = sum(r is record for r in self.at.values()) == 1
        return {'model': {'id': model, 'component': {
            'id': 'c', 'isStandalone': alone, 'name': {'value': record['name']}, 'partNumber': {'value': record['partNumber']},
            'primaryModel': {'id': record['first']}}}}


class Comp(object):
    def __init__(self, cloud, model, name):
        self.__dict__.update(cloud=cloud, model=model, id='root', name=name, attributes=Attrs({}), material=None)
        self.allOccurrences = self.occurrences = NS(count=0)
        self.body = NS(material=None, name='Body1')
        self.bRepBodies = NS(count=1, item=lambda _i: self.body)
        self.dataComponent = NS(mfgdmModelId=model)
        self.parentDesign = NS(rootComponent=self, parentDocument=NS(isSaved=True, dataFile=NS(id='urn:' + model)))

    partNumber = property(lambda s: s.cloud.at[s.model]['partNumber'], lambda s, v: s.cloud.at[s.model].update(partNumber=v))
    description = property(lambda s: s.cloud.at[s.model]['description'], lambda s, v: s.cloud.at[s.model].update(description=v))


@pytest.fixture
def pair(monkeypatch):
    cloud = Cloud()
    monkeypatch.setattr(own, '_send', cloud.send)
    monkeypatch.setattr(own, '_hub', lambda: 'hub')
    first = cloud.file('A', 'PAIR A', '2026-10-05-15-28-15-864', 'BEFORE')
    return cloud, first, cloud.file('B', 'PAIR A COPY', '', of='A')


def told(design):
    return design.rootComponent.partNumber, design.rootComponent.description


def test_a_copy_gets_its_own_number_before_anything_else_is_written(pair):
    _cloud, first, copy = pair
    assert lf.rename_part(copy, 'root', {'name': 'PLATE', 'number': 'PRT-0050', 'description': 'CHANGED'}) == []
    assert told(copy) == ('PRT-0050', 'CHANGED') and told(first) == ('2026-10-05-15-28-15-864', 'BEFORE')
    assert lf.write_numbers(copy, {'root': 'PRT-0051'}) == []
    assert told(copy)[0] == 'PRT-0051' and told(first)[0] == '2026-10-05-15-28-15-864'


def test_the_file_others_were_copied_from_does_not_change_its_copies(pair):
    _cloud, first, copy = pair
    assert lf.write_numbers(first, {'root': 'PRT-0050'}) == []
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
    first.rootComponent.dataComponent = None
    assert own.ready(first.rootComponent, 'PRT-0050') == own.WAIT
    first.rootComponent.parentDesign = NS(parentDocument=NS(dataFile=None))
    assert own.ready(first.rootComponent, 'PRT-0050') == '' and cloud.sent == []


def test_sr_bom_writes_nothing_on_a_copy_that_gets_no_number(monkeypatch, pair):
    import importlib
    import sys
    _cloud, first, copy = pair
    for name in ('adsk', 'adsk.core', 'adsk.fusion'):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    package = types.ModuleType('srbom_here')
    package.__path__ = [os.path.join(ROOT, 'SRBom')]
    monkeypatch.setitem(sys.modules, 'srbom_here', package)
    ops = importlib.import_module('srbom_here.bom_ops')
    monkeypatch.setattr(ops, 'drawing', lambda: (lf, None, None))
    monkeypatch.setattr(ops.core, 'merge_edits', lambda rows: rows)
    monkeypatch.setattr(ops.core, 'edits', lambda row: row['typed'])
    (_name, field, why), = ops.apply_rows(copy, [{'id': 'root', 'name': 'COPY', 'typed': {'description': 'CHANGED'}}])
    assert field == 'description' and 'the file "PAIR A"' in why and 'its own part number first' in why
    assert told(first) == told(copy) == ('2026-10-05-15-28-15-864', 'BEFORE')
    assert ops.apply_rows(copy, [{'id': 'root', 'name': 'COPY', 'typed': {'description': 'CHANGED', 'part_number': 'MY-1'}}]) == []
    assert told(copy) == ('MY-1', 'CHANGED') and told(first) == ('2026-10-05-15-28-15-864', 'BEFORE')
