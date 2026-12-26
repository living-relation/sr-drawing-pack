"""The first window of a big assembly came after 70 s, 49 of them for reading number and description of 63 parts one by one. One question
to Fusion's cloud has the same answers in 1.1 s (work Fusion 2026-12-26)."""
import types

import lifecycle_fusion as lf
import pytest
from srdp_lifecycle import own_record as own
from test_own_record import Comp, pair  # noqa: F401 - pair is a fixture
from test_typed_number_of_another_file import _assembly

NS = types.SimpleNamespace


@pytest.fixture
def slow(monkeypatch):
    """Which parts were read from Fusion itself, 0.4 s a field."""
    read, number = [], Comp.partNumber
    monkeypatch.setattr(Comp, 'partNumber', property(lambda c: (read.append(c.id), number.fget(c))[1], number.fset))
    return read


def test_every_number_and_description_comes_from_one_question(pair, slow):
    cloud = pair[0]
    design, _comps = _assembly(cloud, LEFT='', RIGHT='', REAR='', FRONT='')
    cloud.at['REAR']['description'] = ''
    cloud.sent[:], slow[:], known = [], [], {}
    assert lf.read_some(design, known) == (5, 5) and slow == [] and len(cloud.sent) == 1
    assert known == {'root': ['ASY-0070', 'STAND'], 'LEFT': ['PRT-0100', 'LEFT'], 'RIGHT': ['PRT-0101', 'RIGHT'], 'REAR': ['PRT-0102', ''],
                     'FRONT': ['PRT-0103', 'FRONT']}
    cloud.sent[:] = []
    records = lf.component_records(design, known)
    assert [r['part_number'] for r in records] == ['ASY-0070', 'PRT-0100', 'PRT-0101', 'PRT-0102', 'PRT-0103']
    assert slow == [] and cloud.sent == []      # what was read or written in this click is never asked again


def test_a_part_without_a_number_is_read_from_fusion(pair, slow):
    cloud = pair[0]
    design, _comps = _assembly(cloud, LEFT='', RIGHT='', REAR='', FRONT='')
    cloud.at['LEFT']['partNumber'] = ''
    slow[:], known = [], {}
    lf.read_some(design, known)
    assert set(slow) == {'LEFT'} and known['LEFT'] == ['', 'LEFT']


def test_without_an_answer_the_parts_are_read_as_before(pair, slow):
    """No connection, a design never saved, or one just saved for the first time: Fusion has no entry for its parts yet."""
    cloud = pair[0]
    design, _comps = _assembly(cloud, LEFT='', RIGHT='', REAR='', FRONT='')
    full, known = lf.component_records(design), {}
    cloud.down, slow[:] = True, []
    assert lf.component_records(design, known) == full and set(slow) == {'root', 'LEFT', 'RIGHT', 'REAR', 'FRONT'}
    cloud.down, design.rootDataComponent, known = False, None, {}
    design.rootComponent.allOccurrencesByComponent = lambda _c: NS(count=1, item=lambda _i: NS(dataComponent=None))
    cloud.sent[:] = []
    assert lf.component_records(design, known) == full and cloud.sent == []


def test_a_small_design_costs_no_question(pair):
    cloud = pair[0]
    design, _comps = _assembly(cloud, LEFT='')
    cloud.sent[:] = []
    lf.read_some(design, {})
    assert cloud.sent == [] and own.MANY > 3


def test_a_linked_part_with_no_entry_yet_is_the_only_one_read_from_fusion(pair, slow):
    """Seen in work Fusion for some seconds after a design was opened."""
    cloud = pair[0]
    design, comps = _assembly(cloud, LEFT='', RIGHT='', REAR='', LINKED='')
    placed = design.rootComponent.allOccurrencesByComponent
    design.rootComponent.allOccurrencesByComponent = lambda c: (
        NS(count=1, item=lambda _i: NS(dataComponent=None)) if c is comps['LINKED'] else placed(c))
    slow[:], known = [], {}
    assert lf.read_some(design, known) == (5, 5) and set(slow) == {'LINKED'} and known['LINKED'] == ['PRT-0103', 'LINKED']


def test_a_big_assembly_is_asked_in_groups_the_cloud_takes(pair, slow):
    """63 parts in one question were refused, and nobody said so: SR Drawing read them one by one, 60 s (work Fusion 2026-12-26)."""
    cloud, send = pair[0], pair[0].send
    design, _comps = _assembly(cloud, **{'P%d' % i: '' for i in range(130)})

    def strict(query, given):
        if len(given) > 58:
            raise RuntimeError("Fusion's cloud answered 400")
        return send(query, given)
    own._send, slow[:], known = strict, [], {}
    assert lf.read_some(design, known) == (131, 131) and slow == [] and len(known) == 131
