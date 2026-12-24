"""The dialog's Hole line and size: read from the whole hole, and never over a size the engineer chose."""
import importlib
import types

import pytest

from test_place_reuse import fp

pytest.importorskip('OCP')
import holes  # noqa: E402
import occ_fusion as occ  # noqa: E402

SOLIDS = holes.solids()


class Inputs(dict):
    """Just enough command inputs: a text box, checkbox or list for every id asked for."""

    class Rows(list):
        def clear(self):
            del self[:]

        def add(self, name, selected):
            self.append(types.SimpleNamespace(name=name, isSelected=selected))

    def itemById(self, iid):
        if iid not in self:
            self[iid] = types.SimpleNamespace(id=iid, text='', value=iid == 'auto', isVisible=True, isEnabled=True, listItems=self.Rows(),
                                              maximumVisibleRows=2)
        return self[iid]

    def pick(self, *picks):
        rows = [types.SimpleNamespace(entity=p[0], point=p[1]) if isinstance(p, tuple)
                else types.SimpleNamespace(entity=p, point=None) for p in picks]
        self['holes'] = types.SimpleNamespace(id='holes', selectionCount=len(rows), selection=rows.__getitem__)


@pytest.fixture
def dialog(monkeypatch):
    core = fp.adsk.core
    for name in ('CommandCreatedEventHandler', 'InputChangedEventHandler', 'ValidateInputsEventHandler', 'CommandEventHandler',
                 'SelectionEventHandler', 'CustomEventHandler'):
        monkeypatch.setattr(core, name, object, raising=False)
    monkeypatch.setitem(importlib.sys.modules, 'srf_pkg.SRFastener', None)
    del importlib.sys.modules['srf_pkg.SRFastener']
    sr = importlib.import_module('srf_pkg.SRFastener')
    occ.patch(monkeypatch, fp)
    root = types.SimpleNamespace(allOccurrences=[], entityToken='root', occurrences=[])
    design = types.SimpleNamespace(rootComponent=root, activeOccurrence=None)
    monkeypatch.setattr(core, 'Application', types.SimpleNamespace(get=lambda: types.SimpleNamespace(
        activeProduct=design, userInterface=types.SimpleNamespace(messageBox=lambda text, title: pytest.fail(text)))), raising=False)
    monkeypatch.setattr(fp.adsk.fusion, 'Design', types.SimpleNamespace(cast=lambda d: d), raising=False)
    sr._st.kind, sr._st.system, sr._st.code, sr._st.size, sr._st.length = 'screw', 'metric', 'SSH-M', 'M3', 12
    inputs = Inputs()
    inputs['stack'] = types.SimpleNamespace(value=False)
    inputs['flip'] = types.SimpleNamespace(id='flip', value=False)
    sr._refresh(inputs, 'system')
    return sr, inputs


def changed(sr, inputs, iid):
    args = types.SimpleNamespace(input=inputs.itemById(iid), firingEvent=types.SimpleNamespace(sender=types.SimpleNamespace(commandInputs=inputs)))
    sr._Changed().notify(args)


def choose(sr, inputs, iid, label):
    inputs.itemById(iid).selectedItem = types.SimpleNamespace(name=label)
    changed(sr, inputs, iid)


def part(name):
    solid, thread = SOLIDS[name][:2]
    return holes.body(solid, thread)


def rim(body):
    """The round edge at the top."""
    return max((e for e in body.edges if e.geometry.kind == 'circle'), key=lambda e: e.geometry.center.z)


@pytest.mark.parametrize('name, line, size', [
    ('countersunk', '1 hole(s). First hole: 5.50 mm, countersunk, not tapped. Size set to M5.', 'M5'),
    ('counterbored and tapped', '1 hole(s). First hole: 5.04 mm, counterbored, tapped M6x1. Size set to M6.', 'M6'),
    ('chamfered and tapped', '1 hole(s). First hole: 5.04 mm, tapped M6x1. Size set to M6.', 'M6')])
def test_the_hole_line_and_the_size(dialog, name, line, size):
    sr, inputs = dialog
    spots = [p for _w, p, z in holes.spots(part(name)) if z > -4.5]
    for pick in spots:
        sr._st.size = 'M3'
        inputs.pick(pick)
        changed(sr, inputs, 'holes')
        assert inputs['holeinfo'].text == line and sr._st.size == size


def test_a_size_the_engineer_chose_stays(dialog):
    sr, inputs = dialog
    choose(sr, inputs, 'size', dict(sr._st.items['size'])['M4'])
    assert sr._st.size == 'M4' and sr._st.picked_size
    inputs.pick(rim(part('countersunk')))
    changed(sr, inputs, 'holes')
    changed(sr, inputs, 'flip')
    choose(sr, inputs, 'family', dict(sr._st.items['family'])['SFH-M'])
    assert (sr._st.code, sr._st.size) == ('SFH-M', 'M4') and 'Your size M4 is kept.' in inputs['holeinfo'].text
    changed(sr, inputs, 'auto')     # ticked again: the hole picks it
    assert sr._st.size == 'M5' and 'Size set to M5.' in inputs['holeinfo'].text


def test_a_type_without_the_chosen_size_takes_the_holes(dialog):
    sr, inputs = dialog
    choose(sr, inputs, 'size', dict(sr._st.items['size'])['M2'])
    inputs.pick(rim(part('countersunk')))
    choose(sr, inputs, 'family', dict(sr._st.items['family'])['SFH-M'])
    assert sr._st.size == 'M5'


def test_an_unclear_hole_leaves_the_size_alone(dialog):
    sr, inputs = dialog
    stepped = holes.body(occ.cut(occ.plate(10), occ.rod(5.5, -20, 5), occ.rod(8, -6, 5), occ.rod(12, -3, 5)))
    inputs.pick(rim(stepped))
    changed(sr, inputs, 'holes')
    assert sr._st.size == 'M3'
    assert 'No size picked: it has 3 different diameters (12 mm, 8 mm, 5.5 mm). Pick the size yourself.' in inputs['holeinfo'].text


def test_a_pick_that_is_no_hole(dialog):
    sr, inputs = dialog
    boss = holes.body(occ.join(occ.plate(10), occ.rod(8, -1, 6)))
    inputs.pick((next(f for f in boss.faces if f.geometry.surfaceType == 'cylinder'), None))
    changed(sr, inputs, 'holes')
    assert inputs['holeinfo'].text.startswith('The first pick is not on a hole.') and sr._st.size == 'M3'


def test_only_hole_walls_light_up(dialog):
    sr, _inputs = dialog
    body = part('counterbored')
    lit = []
    for f in list(body.faces) + [body.edges.item(0)]:
        args = types.SimpleNamespace(selection=types.SimpleNamespace(entity=f), isSelectable=True)
        sr._PreSelect().notify(args)
        lit.append(args.isSelectable)
    assert lit.count(True) == 4     # the two bores, the counterbore's floor, and the edge


def test_the_warning_line_says_when_the_head_does_not_suit_the_hole(dialog):
    sr, inputs = dialog
    inputs.pick(rim(part('countersunk')))
    changed(sr, inputs, 'holes')
    assert 'does not suit a countersunk hole' in inputs['warn'].text
