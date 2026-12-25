"""ADR-292: a design that holds parts whose Fusion file was deleted (found on a real enclosure: 34 screws). Fusion then refuses
the list of all placements, so SR Drawing says which parts are gone instead of failing."""
import filecmp
import os

from srdp_lifecycle.lost_parts import lost_message, lost_parts
from test_addin_own_common import ROOT, _load_srdrawing


class _Items(list):
    count = property(len)

    def item(self, i):
        return self[i]


class _Comp:
    def __init__(self, name, *inside):
        self.id, self.name = name, name
        self.occurrences = _Items(inside)

    @property
    def allOccurrences(self):
        raise RuntimeError('2 : InternalValidationError : occ')


class _Occ:
    def __init__(self, name, component=None):
        self.name, self._component = name, component

    @property
    def component(self):
        if self._component is None:
            raise RuntimeError("3 : The occurrence's referenced component is unavailable (broken or missing external reference).")
        return self._component


def _design():
    plate = _Comp('PLATE', _Occ('NUT:1', _Comp('NUT')), _Occ('SBH-M5-0.8 x 10'), _Occ('SBH-M5-0.8 x 10:2'))
    door = _Comp('DOOR', _Occ('PLATE:1', plate), _Occ('PLATE:2', plate), _Occ('HINGE'))
    return _Comp('BOX', _Occ('DOOR:1', door), _Occ('PLATE:3', plate))


def test_every_deleted_part_is_named_with_its_count_and_its_place():
    assert lost_parts(_design()) == [{'part': 'SBH-M5-0.8 x 10', 'within': 'PLATE', 'count': 6},
                                     {'part': 'HINGE', 'within': 'DOOR', 'count': 1}]
    assert lost_parts(_Comp('BOX', _Occ('NUT:1', _Comp('NUT')))) == []


def test_the_message_names_them_and_says_what_to_do():
    text = lost_message(lost_parts(_design()), 'SR Drawing')
    assert '- SBH-M5-0.8 x 10, 6 times in PLATE' in text and '- HINGE, 1 time in DOOR' in text and 'click SR Drawing again' in text
    assert lost_message([], 'SR Drawing') == ''
    many = lost_message([{'part': 'P%d' % i, 'within': 'BOX', 'count': 1} for i in range(12)], 'SR Export')
    assert '- P7,' in many and '- P8,' not in many and '- and 4 more' in many


def test_a_click_on_sr_drawing_stops_with_that_message(monkeypatch):
    mod = _load_srdrawing(monkeypatch)
    said = []
    monkeypatch.setattr(mod, '_message', said.append)
    monkeypatch.setattr(mod, '_app_ui', lambda: (None, None))
    import fusion_read
    design = type('D', (), {'rootComponent': _design()})()
    monkeypatch.setattr(fusion_read, '_design', lambda: (None, design))
    monkeypatch.setattr(mod, '_queue', lambda *a: said.append('started'))
    assert mod.begin() is None
    assert len(said) == 1 and 'SBH-M5-0.8 x 10' in said[0]


def test_sr_export_carries_the_same_check():
    assert filecmp.cmp(os.path.join(ROOT, 'SRExport', 'lost_parts.py'),
                       os.path.join(ROOT, 'SRDrawing', 'srdp_lifecycle', 'lost_parts.py'), shallow=False)
