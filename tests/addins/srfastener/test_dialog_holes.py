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
    inputs.pick()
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


def test_a_hole_that_cannot_be_read_is_not_called_a_match(dialog, monkeypatch):
    sr, inputs = dialog
    inputs.pick(rim(part('chamfered and tapped')))
    changed(sr, inputs, 'holes')
    assert inputs['warn'].text == 'Hardware matches.'

    def broken(*args):
        raise RuntimeError('no answer from Fusion')
    monkeypatch.setattr(sr.fp, 'read_hole', broken)
    changed(sr, inputs, 'holes')
    assert inputs['holeinfo'].text == 'Could not read that hole: no answer from Fusion'
    assert inputs['warn'].text == 'Check: the hole could not be read, so the size is not from it'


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


def placed(solid, code, size, length=None):
    """An SR part already in the design, as a body with what SR Fastener wrote on it."""
    it = fp.fc.item(fp.fc.load_catalog(), code, size, 'SS', length)
    values = {'kind': it['kind'], 'family': code, 'size': size, 'finish_key': 'SS', 'length': str(length or '')}
    comp = types.SimpleNamespace(entityToken=code, attributes=types.SimpleNamespace(
        itemByName=lambda g, n: types.SimpleNamespace(value=values[n]) if n in values else None),
        features=types.SimpleNamespace(holeFeatures=[], threadFeatures=[]))
    return occ.Body(solid, comp)


def test_the_order_is_on_screen_before_anything_is_picked(dialog):
    sr, inputs = dialog
    for kind in ('Screws', 'Washers', 'Nuts'):
        inputs.pick()
        choose(sr, inputs, 'kind', kind)
        assert inputs['holeinfo'].text.endswith(
            'Washer under the head: place it before the screw, or tick Stack nuts/washers to place them together. '
            'A nut on the far side can go on after the screw.')


@pytest.mark.parametrize('kind, code, said', [
    ('Washers', 'WGP-M', 'A washer under its head goes in first: take the screw out, place the M5 washer, then the screw, or '
                         'tick Stack nuts/washers to place them together.'),
    ('Nuts', 'NHX-M', 'For its M5 x 0.8 nut pick the far end of the hole.')])
def test_a_picked_screw_head_gives_its_threads_size_and_places_nothing(dialog, kind, code, said):
    sr, inputs = dialog
    screw = placed(occ.join(occ.rod(8.5, 0, 5), occ.rod(5, -16, 1)), 'SSH-M', 'M5', 16)
    choose(sr, inputs, 'kind', kind)
    choose(sr, inputs, 'family', dict(sr._st.items['family'])[code])
    for edge in (e for e in screw.edges if e.geometry.kind == 'circle'):     # the head, under it, and the tip
        sr._st.size = 'M8'
        inputs.pick(edge)
        changed(sr, inputs, 'holes')
        assert sr._st.size == 'M5' and said in inputs['holeinfo'].text and inputs['holeinfo'].text.endswith(' Size set to M5.')
        parts, notes = fp.place_stack(None, None, sr._catalog(), sr._main_item(), [], [edge])
        assert parts == [] and len(notes) == 1 and said in notes[0]


def test_a_screw_picked_for_another_screw(dialog):
    sr, inputs = dialog
    screw = placed(occ.join(occ.rod(8.5, 0, 5), occ.rod(5, -16, 1)), 'SSH-M', 'M5', 16)
    inputs.pick(rim(screw))
    changed(sr, inputs, 'holes')
    assert sr._st.size == 'M3'
    assert inputs['holeinfo'].text == 'That screw (M5 x 0.8) is already in place. Pick a hole.'


@pytest.mark.parametrize('kind, code', [('Screws', 'SSH-M'), ('Nuts', 'NHX-M'), ('Washers', 'WSL-M')])
def test_a_picked_washer_gives_its_own_size_not_its_width(dialog, kind, code):
    """A 10 mm wide M5 washer takes M5 parts, from its outer edge and from its bore, on top of it."""
    sr, inputs = dialog
    washer = placed(occ.cut(occ.rod(10, 0, 1), occ.rod(5.3, -1, 2)), 'WGP-M', 'M5')
    if kind != 'Screws':
        choose(sr, inputs, 'kind', kind)
    choose(sr, inputs, 'family', dict(sr._st.items['family'])[code])
    for edge in (e for e in washer.edges if e.geometry.kind == 'circle' and e.geometry.center.z > 0):
        sr._st.size = 'M8'
        inputs.pick(edge)
        changed(sr, inputs, 'holes')
        assert sr._st.size == 'M5' and 'already in place. Size set to M5.' in inputs['holeinfo'].text
        hole = fp.read_hole(edge)
        assert hole.centre.z == pytest.approx(0.1) and hole.into.z == -1.0


@pytest.mark.parametrize('dia, size, said', [(5.5, 'M4', 'Size set to M4.'), (4.22, 'M6', 'M2.5 and M3 fit this hole equally well'),
                                             (7.0, 'M6', 'No PEM size is close to this hole')])
def test_a_pem_part_takes_the_closest_size(dialog, monkeypatch, dia, size, said):
    sr, inputs = dialog
    monkeypatch.setattr(sr.fp, 'measure_mount', lambda edge: (None, None))
    choose(sr, inputs, 'kind', 'Press-in')
    choose(sr, inputs, 'family', dict(sr._st.items['family'])['S'])
    sr._st.size = 'M6'
    sr._refresh(inputs, 'family')
    inputs.pick(rim(holes.body(occ.cut(occ.plate(2), occ.rod(dia, -5, 5)))))
    changed(sr, inputs, 'holes')
    assert sr._st.size == size and said in inputs['holeinfo'].text
    if dia == 5.5:
        assert '0.090 mm off the PEM hole' in inputs['warn'].text
