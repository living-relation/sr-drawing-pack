"""ADR-172: tapped holes come from Fusion (a cosmetic thread is not in the STEP), and a hidden part stays in the BOM."""
import json
import math
import os
import sys
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adsk_stub  # noqa: E402

import fusion_read  # noqa: E402
import generate_sheet  # noqa: E402
from sheet2d.features import hole_note  # noqa: E402
from sheet2d.tapped import unplaced, with_threads  # noqa: E402


@pytest.fixture
def stub():
    names = ('adsk', 'adsk.core', 'adsk.fusion')
    saved = {n: sys.modules[n] for n in names if n in sys.modules}
    adsk_stub.install(sys.modules)
    yield adsk_stub
    for n in names:
        sys.modules.pop(n, None)
    sys.modules.update(saved)


class _Coll(list):
    @property
    def count(self):
        return len(self)

    def item(self, i):
        return self[i]


def _pt(x, y, z):
    return NS(x=x, y=y, z=z)


def _bore(comp, x, y, z0, z1, r):
    """A cylinder face along Z with its two rim circles, cm."""
    def rim(z):
        return NS(evaluator=NS(getParameterExtents=lambda: (True, 0.0, 2 * math.pi),
                               getPointAtParameter=lambda t: (True, _pt(x + r * math.cos(t), y + r * math.sin(t), z))))
    return NS(geometry=NS(objectType='adsk::core::Cylinder', axis=_pt(0, 0, 1), origin=_pt(x, y, 0), radius=r),
              edges=_Coll([rim(z0), rim(z1)]), body=NS(name='Body1', parentComponent=comp))


def _info(name='M6x1', cls='6H', major=0.6, internal=True):
    return NS(isInternal=internal, isTapered=False, majorDiameter=major, threadDesignation=name, threadClass=cls,
              threadType='ISO Metric profile')


def _comp(cid='c1'):
    comp = NS(id=cid, bRepBodies=NS(count=1))
    comp.features = NS(threadFeatures=_Coll(), rectangularPatternFeatures=_Coll(), circularPatternFeatures=_Coll(),
                       pathPatternFeatures=_Coll(), mirrorFeatures=_Coll())
    return comp


def _tapped(comp, name, faces, length=None, **info):
    hole = NS(name=name, sideFaces=_Coll(faces), objectType='adsk::fusion::HoleFeature')
    comp.features.threadFeatures.append(NS(
        name='Thread' + name, threadInfo=_info(**info), hole=hole, isFullLength=length is None, isSuppressed=False,
        isModeled=False, threadLength=NS(value=length), faces=_Coll()))
    return hole


def _moved(dx, dy):
    return NS(isSuppressed=False, transform=NS(asArray=lambda: (1, 0, 0, dx, 0, 1, 0, dy, 0, 0, 1, 0, 0, 0, 0, 1)))


def _design(comp, occs=()):
    return NS(rootComponent=NS(id=comp.id, features=comp.features, bRepBodies=comp.bRepBodies, allOccurrences=_Coll(occs)))


def test_a_counterbored_tapped_hole_is_read_once_from_its_smallest_bore():
    comp = _comp()
    _tapped(comp, 'Hole1', [_bore(comp, 1, 1, 1.5, 2, 0.5), _bore(comp, 1, 1, 0, 1.5, 0.25)], length=1.0)
    got = fusion_read.tapped_holes(_design(comp))
    assert got == {'missed': 0, 'studs': [], 'studs_missed': 0, 'holes': [{'a': [10, 10, 0], 'b': [10, 10, 15], 'dia': 5.0, 'major': 6.0, 'length': 10.0,
                                          'designation': 'M6x1', 'class': '6H'}]}


def test_patterns_and_mirrors_repeat_the_thread_and_outside_threads_are_left_out():
    """Seen live in Fusion 2707.1.38: a repeat keeps the bore's size but no thread, and cannot name its source."""
    comp = _comp()
    r = 0.251775
    _tapped(comp, 'Hole1', [_bore(comp, 1, 1, 0, 2, r)])
    _tapped(comp, 'Stud', [_bore(comp, 9, 9, 0, 2, 0.3)], internal=False)
    comp.features.rectangularPatternFeatures.append(NS(isSuppressed=False, faces=_Coll([
        _bore(comp, 3, 1, 0, 2, r), _bore(comp, 5, 1, 0, 2, 0.25), _bore(comp, 7, 1, 0, 2, 0.3)])))
    comp.features.mirrorFeatures.append(NS(isSuppressed=False, faces=_Coll([_bore(comp, 1, 5, 0, 1, r)])))
    got = fusion_read.tapped_holes(_design(comp))
    assert sorted((h['a'][0], h['a'][1]) for h in got['holes']) == [(10, 10), (10, 50), (30, 10)] and not got['missed']
    assert sorted(h['a'][0] for h in got['studs']) == [70, 90] and not got['studs_missed']        # on their own list (ADR-319)


def test_the_record_says_every_thread_and_the_bends():
    """ADR-319: sparkCAD sees a thread or a K factor changed in Fusion, which the STEP does not hold."""
    from srdp_lifecycle.handover import model_facts
    comp = _comp()
    for x in (1, 2):
        _tapped(comp, 'Hole%d' % x, [_bore(comp, x, 1, 0, 2, 0.25)], length=1.0)
    _tapped(comp, 'Stud', [_bore(comp, 9, 9, 0, 2, 0.5)], internal=False)
    comp.features.threadFeatures[-1].threadInfo = NS(isInternal=False, isRightHanded=False, majorDiameter=1.0,
                                                     threadDesignation='M10x1.25', threadClass='6g')
    read = {'tapped': fusion_read.tapped_holes(_design(comp)), 'sheet_metal': {'k': 0.44, 'radius': 1.0, 'thickness': 2.0, 'flat': None}}
    assert model_facts(read) == {
        'threads': [{'size': 'M10x1.25-6g LH', 'dia_mm': 10.0, 'internal': False, 'depth_mm': None, 'qty': 1},
                    {'size': 'M6x1-6H', 'dia_mm': 5.0, 'internal': True, 'depth_mm': 10.0, 'qty': 2}],
        'flat': {'k': 0.44, 'radius_mm': 1.0, 'thickness_mm': 2.0}}
    assert model_facts({'tapped': {'holes': [], 'missed': 0, 'studs': [], 'studs_missed': 0}}) == {'threads': []}
    # not read, or not all of it: unknown, never "none"
    assert model_facts({}) == model_facts({'tapped': {'holes': [], 'missed': 0}}) == {}
    assert model_facts({'tapped': dict(read['tapped'], studs_missed=1)}) == {}


def test_a_left_hand_thread_says_so():
    rec = {'dia': 5.0, 'depth': 10.0, 'through': False, 'thread': {'designation': 'M6x1', 'class': '6H', 'length': 10.0, 'major': 6.0, 'left': True}}
    assert hole_note(rec)[0].startswith('M6x1 - 6H-LH ')


def test_a_repeat_that_fits_two_threads_is_not_guessed():
    comp = _comp()
    _tapped(comp, 'Hole1', [_bore(comp, 1, 1, 0, 2, 0.25)], length=1.0)
    _tapped(comp, 'Hole2', [_bore(comp, 2, 1, 0, 3, 0.25)], length=1.5)
    comp.features.mirrorFeatures.append(NS(isSuppressed=False, faces=_Coll([
        _bore(comp, 1, 5, 0, 2, 0.25), _bore(comp, 2, 5, 0, 1, 0.25)])))
    got = fusion_read.tapped_holes(_design(comp))
    assert got['missed'] == 1                                                   # neither depth fits the second one
    assert [(h['a'][:2], h['length']) for h in got['holes']][2:] == [([10, 50], 10.0)]


def test_a_thread_put_on_a_plain_bore_says_which_end_it_starts_at():
    """Work Fusion, 2026-12-23: two 8 mm threads from opposite faces shared one note (ADR-245). High end: 0, low end: 1."""
    comp = _comp()

    def thread(x, end, length=0.8, offset=0.0):
        comp.features.threadFeatures.append(NS(
            name='Thread', threadInfo=_info(), hole=None, isFullLength=length is None, isSuppressed=False, isModeled=False,
            threadLength=NS(value=length), threadLocation=end, threadOffset=NS(value=offset),
            faces=_Coll([_bore(comp, x, 1, 0, 2, 0.25)])))
    thread(1, 0)
    thread(2, 1)
    thread(3, 0, length=None)
    thread(4, 0, offset=0.3)        # it starts below the face: its start is left open
    got = fusion_read.tapped_holes(_design(comp))['holes']
    assert [(h['a'][2], h['b'][2], h.get('starts')) for h in got] == [(20, 0, 'a'), (0, 20, 'a'), (0, 20, None), (0, 20, None)]


def test_a_placed_part_gives_its_holes_in_the_assembly_and_a_lost_bore_is_counted():
    part, top = _comp('part'), _comp('top')
    _tapped(part, 'Hole1', [_bore(part, 1, 1, 0, 2, 0.25)])
    _tapped(part, 'Gone', [])
    occ = NS(component=part, transform2=_moved(10, 5).transform)
    got = fusion_read.tapped_holes(_design(top, [occ]))
    assert got['missed'] == 1 and [h['a'] for h in got['holes']] == [[110, 60, 0]]


def _tap(x, y, z0, z1, **kw):
    return dict({'a': [x, y, z0], 'b': [x, y, z1], 'dia': 5.0, 'major': 6.0, 'length': None, 'designation': 'M6x1',
                 'class': '6H'}, **kw)


def _hole(x, y, z0, z1, through=True, dia=5.0):
    return ({'axis': 'Z', 'dir': [0, 0, 1], 'center': [x, y, z1], 'dia': dia, 'through': through,
             'depth': None if through else z1 - z0, 'rmax': dia / 2, 'cbore': None, 'fcbore': None, 'csk': None,
             'thread': None}, [[x, y, z0], [x, y, z1]])


def _features(*rows):
    return {'holes': [r[0] for r in rows], 'bores': [r[1] for r in rows]}


def test_only_the_hole_fusion_taps_gets_the_thread():
    """A plain hole of the same size, one above the tapped one, and a hole of another size stay plain."""
    feats = _features(_hole(0, 0, 0, 10), _hole(0, 0, 10, 20), _hole(30, 0, 0, 20), _hole(50, 0, 0, 20, dia=6.6))
    props = {'tapped': [_tap(0, 0, 10, 20), _tap(50, 0, 0, 20)]}
    got = with_threads(feats, props)
    assert [bool(h['thread']) for h in got['holes']] == [False, True, False, False]
    assert not any(h['thread'] for h in feats['holes'])         # the model's own list is not changed
    assert unplaced(feats, props) == 1                          # the 6.6 hole is not the 5.0 bore Fusion taps
    assert with_threads(feats, {}) is feats and with_threads(None, props) is None


@pytest.mark.parametrize('hole, tap, units, want', [
    (_hole(0, 0, 0, 20), {'length': 12.0}, 'mm', ['M6x1 - 6H ↧ 12.0', '⌀5.0 THRU']),
    (_hole(0, 0, 0, 20), {}, 'mm', ['M6x1 - 6H THRU']),
    (_hole(0, 0, 0, 20, through=False), {'length': 12.0}, 'mm', ['M6x1 - 6H ↧ 12.0', '⌀5.0 ↧ 20.0']),
    (_hole(0, 0, 0, 20), {'designation': '1/4-20 UNC', 'class': '2B'}, 'in',
     ['1/4-20 UNC-2B THRU']),
    (_hole(0, 0, 0, 20), {'designation': '1/8-27 NPT', 'class': ''}, 'in', ['1/8-27 NPT THRU'])])
def test_the_callout_is_fusions_thread_and_the_bore_only_when_it_is_deeper(hole, tap, units, want):
    rec = with_threads(_features(hole), {'tapped': [_tap(0, 0, 0, 20, **tap)]})['holes'][0]
    assert hole_note(rec, units) == want
    assert hole_note(rec, units, 4)[0] == '4X ' + want[0]


def test_a_part_length_thread_from_the_other_side_says_far_side():
    """Two equal through holes, one tapped from the top and one from the bottom, never share a note (ADR-243)."""
    from sheet2d.features import holes_in_view
    top, bottom = ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (1, 0, 0), (0, -1, 0))
    feats = _features(_hole(0, 0, 0, 20), _hole(30, 0, 0, 20), _hole(60, 0, 0, 20))
    taps = [_tap(0, 0, 20, 0, length=8.0, starts='a'), _tap(30, 0, 0, 20, length=8.0, starts='a')]

    def notes(basis, *more):
        got = holes_in_view(with_threads(feats, {'tapped': taps + list(more)}), basis)
        return [hole_note(h['rec'])[0] for h in got], len({h['key'] for h in got})
    near, far = 'M6x1 - 6H ↧ 8.0', 'M6x1 - 6H ↧ 8.0 FAR SIDE'
    assert notes(top) == ([near, far, '⌀5.0 THRU'], 3)
    assert notes(bottom) == ([far, near, '⌀5.0 THRU'], 3)
    # a side Fusion does not say is not guessed, and a full-length thread has no side
    assert notes(top, _tap(60, 0, 0, 20, length=8.0))[0][2] == near
    assert notes(top, _tap(60, 0, 0, 20, starts='a'))[0][2] == 'M6x1 - 6H THRU'


def _plate_step(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    shape = BRepPrimAPI_MakeBox(100.0, 60.0, 20.0).Shape()
    for x, z, h in ((10, 8, 30), (30, 8, 30), (70, -5, 40)):        # two blind, one through, all 5 mm
        tool = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 20, z), gp_Dir(0, 0, 1)), 2.5, h).Shape()
        shape = BRepAlgoAPI_Cut(shape, tool).Shape()
    step = str(tmp_path / 'plate.step')
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(step) == 1
    return step


def test_a_new_part_drawing_calls_out_the_thread_and_keeps_it_when_saved(tmp_path, monkeypatch):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    from sheet2d.annotate import hole_callout_lines
    from sheet2d.model import DrawingDocument
    from srdp_lifecycle.flow import write_work
    step = _plate_step(tmp_path)
    (tmp_path / 'occurrences.json').write_text(json.dumps({
        'document': 'Plate', 'length_units': 'mm', 'bodies': [{'key': 'a', 'name': 'Plate'}], 'parts': [],
        'placements': [{'key': 'a', 'occ': ''}],
        'tapped': {'missed': 0, 'holes': [_tap(10, 20, 8, 20, length=10.0), _tap(30, 20, 8, 20, length=10.0)]}}))
    write_work(str(tmp_path), {'step': step, 'records': [{'name': 'Plate', 'has_children': False}], 'render_mode': 'Quick Look'})
    doc = DrawingDocument.from_dict(generate_sheet.build_drawing(str(tmp_path))).to_dict()
    notes = sorted(' / '.join(hole_callout_lines(e, doc['properties'])) for sh in doc['sheets']
                   for e in sh['elements'] if e.get('type') == 'hole')
    assert notes == ['2X M6x1 - 6H ↧ 10.0 / ⌀5.0 ↧ 12.0', '⌀5.0 THRU']
    assert len(doc['properties']['tapped']) == 2                # travels with the drawing


def test_a_tilted_hole_is_counted_and_the_drawing_check_says_so(tmp_path, monkeypatch):
    """BACKLOG 2026-12-21 (ADR-160): it had no callout and no warning. A tilted pin or inside corner is no hole."""
    pytest.importorskip('OCP')
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from sheet2d import partdims
    from sheet2d.model import DrawingDocument
    from vieweng.holes import analyze

    def tilted_holes(solid):
        return len(analyze(solid, tilted=True))

    def tool(x, z, r, h):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 20, z), gp_Dir(1, 0, 1)), r, h).Shape()
    shape = BRepPrimAPI_MakeBox(100.0, 60.0, 20.0).Shape()
    assert tilted_holes(shape) == 0
    shape = BRepAlgoAPI_Fuse(shape, tool(70, 15, 3, 20)).Shape()
    assert tilted_holes(shape) == 0
    for cut in (tool(0, -10, 2, 60), tool(18, 8, 4, 30), tool(40, -10, 2.5, 60)):       # a stepped hole and a plain one
        shape = BRepAlgoAPI_Cut(shape, cut).Shape()
    assert tilted_holes(shape) == 2
    doc = DrawingDocument.from_dict({'sheets': [{'id': 's1', 'elements': []}]})
    partdims.build(doc, {'holes': [], 'tilted': 2}, [])
    assert [w for w in partdims.warnings(DrawingDocument.from_dict(doc.to_dict())) if '2 holes in an angled face have no callout, because no view' in w]
    partdims.build(doc, {'holes': [], 'tilted': 0}, [])
    assert not partdims.warnings(doc)


def test_hidden_parts_stay_in_the_bom_and_many_bodies_are_one_part():
    rows = generate_sheet.component_rows({
        'bodies': [{'key': 'a', 'name': 'Two Body'}, {'key': 'b', 'name': 'Two Body'}],
        'parts': [{'occ': 'Two Body:1', 'name': 'Two Body', 'shown': True},
                  {'occ': 'Pin:1', 'name': 'Pin', 'shown': True}, {'occ': 'Pin:2', 'name': 'Pin', 'shown': False},
                  {'occ': 'Sub:1+Guard:1', 'name': 'Guard', 'shown': False}],
        'placements': [{'key': 'a', 'occ': 'Two Body:1'}, {'key': 'b', 'occ': 'Two Body:1'}]})
    assert [(r['component_name'], r['qty']) for r in rows] == [('Two Body', 1), ('Pin', 2), ('Guard', 1)]


def test_the_fusion_read_lists_hidden_parts(stub, tmp_path, monkeypatch):
    def comp(name):
        return NS(id=name, name=name, bRepBodies=_Coll([NS(isLightBulbOn=True, isVisible=True)]),
                  features=_comp().features, attributes=_Coll())

    def occ(name, on):
        return NS(component=comp(name), fullPathName=name + ':1', isLightBulbOn=on, isVisible=on,
                  transform2=_moved(0, 0).transform)
    root = NS(id='r', name='Top', bRepBodies=_Coll(), features=_comp().features, attributes=_Coll(),
              occurrences=_Coll([1, 2]), allOccurrences=_Coll([occ('Frame', True), occ('Guard', False)]))
    monkeypatch.setattr(fusion_read, '_design', lambda: (NS(name='Top'), NS(rootComponent=root)))
    fusion_read.list_step(str(tmp_path))
    data = json.loads((tmp_path / 'occurrences.json').read_text())
    assert [(p['occ'], p['shown']) for p in data['parts']] == [('Frame:1', True), ('Guard:1', False)]
    assert [p['occ'] for p in data['placements']] == ['Frame:1']
    assert data['tapped'] == {'holes': [], 'missed': 0} and 'tapped_error' not in data
    assert [r['component_name'] for r in generate_sheet.component_rows(data)] == ['Frame', 'Guard']


def test_two_equal_screws_in_one_imported_component_are_two_in_the_bom():
    def comp(name, *volumes):
        return NS(name=name, bRepBodies=_Coll([NS(volume=v, area=2 * v) for v in volumes]))
    assert fusion_read.pieces(comp('SHCS_M4x0.7x14', 0.33, 0.33)) == 2
    assert fusion_read.pieces(comp('SHCS_M4x0.7x14', 0.33)) == 1
    assert fusion_read.pieces(comp('Screw with washer M4', 0.33, 0.05)) == 1      # one thing made of two
    assert fusion_read.pieces(comp('Frame', 5.0, 5.0)) == 1
    rows = generate_sheet.component_rows({'parts': [
        {'occ': 'S (1):1+S:1', 'name': 'S', 'shown': True, 'pieces': 2}, {'occ': 'S (1):2+S:1', 'name': 'S', 'shown': True, 'pieces': 2}]})
    assert [(r['component_name'], r['qty']) for r in rows] == [('S', 4)]


def test_a_rounded_corner_on_a_slant_is_listed_until_something_gives_its_radius(tmp_path, monkeypatch):
    """BACKLOG 2026-12-22 (handbuilt-cad rule 54, ADR-227): no front, top or right view draws the arc of a corner that
    runs along no model axis. A full cylinder there is a hole or a pin, and a corner along an axis is drawn."""
    pytest.importorskip('OCP')
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakePrism
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt, gp_Vec
    from sheet2d import partdims
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument
    from vieweng.holes import tilted_radii
    from vieweng.xq import _cast

    def rounded(shape, r):
        fillet, edges = BRepFilletAPI_MakeFillet(shape), TopExp_Explorer(shape, TopAbs_EDGE)
        while edges.More():
            fillet.Add(r, _cast(TopoDS, 'Edge')(edges.Current()))
            edges.Next()
        return fillet.Shape()
    assert tilted_radii(rounded(BRepPrimAPI_MakeBox(100.0, 60.0, 20.0).Shape(), 3.0)) == []
    poly = BRepBuilderAPI_MakePolygon(gp_Pnt(0, 0, 0), gp_Pnt(80, 0, 0), gp_Pnt(80, 0, 10), gp_Pnt(0, 0, 50), True)
    wedge = BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(poly.Wire()).Face(), gp_Vec(0, 40, 0)).Shape()
    found = tilted_radii(rounded(wedge, 2.5))
    assert found == [[2.5, False, 2]]                   # the two edges that run down the slope; the rest run along X, Y, Z
    doc = DrawingDocument.from_dict({'sheets': [{'id': 's1', 'elements': []}]})
    partdims.build(doc, {'holes': [], 'tilted_radii': found}, [])
    doc = DrawingDocument.from_dict(doc.to_dict())      # it travels with the drawing
    assert [w for w in partdims.warnings(doc) if w.startswith('2X R2.5 OUTSIDE has no view that looks straight at it')]
    noted = execute(doc.to_dict(), 'add_note', {'text': 'ALL SLOPED CORNERS R2.5'})['document']
    assert not partdims.warnings(DrawingDocument.from_dict(noted))
    other = execute(doc.to_dict(), 'add_note', {'text': 'BREAK EDGES R0.5'})['document']
    assert partdims.warnings(DrawingDocument.from_dict(other))
    partdims.build(doc, {'holes': []}, [])
    assert not partdims.warnings(doc)


def test_fusions_hole_says_which_end_it_starts_from():
    """ADR-243: a repeat keeps its thread but not its side, and a thread put on a plain bore has none."""
    comp = _comp()
    _tapped(comp, 'Down', [_bore(comp, 1, 1, 0, 2, 0.25)], length=0.8).direction = _pt(0, 0, -1)
    _tapped(comp, 'Up', [_bore(comp, 2, 1, 0, 2, 0.26)], length=0.8).direction = _pt(0, 0, 1)
    comp.features.mirrorFeatures.append(NS(isSuppressed=False, faces=_Coll([_bore(comp, 1, 5, 0, 2, 0.25)])))
    comp.features.threadFeatures.append(NS(name='T', threadInfo=_info(), hole=None, isFullLength=False, isSuppressed=False,
                                           isModeled=False, threadLength=NS(value=0.8), faces=_Coll([_bore(comp, 4, 1, 0, 2, 0.27)])))
    got = {tuple(h['a'][:2]): (h['a'][2], h.get('starts')) for h in fusion_read.tapped_holes(_design(comp))['holes']}
    assert got == {(10, 10): (20, 'a'), (20, 10): (0, 'a'), (10, 50): (0, None), (40, 10): (0, None)}


def test_a_new_assembly_drawing_knows_its_blind_threads_and_plain_holes_in_front(tmp_path, monkeypatch):
    """A tapped plate under a second plate whose plain hole is the tap's own bore size (ADR-245): no thread circle there from
    above. The clearance hole beside it shows the thread, and a blind part-length thread starts at its open end."""
    pytest.importorskip('OCP')
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    import thread_parts as tp
    from sheet2d.model import DrawingDocument
    from srdp_lifecycle.flow import write_work

    def plate(z, *bores):
        shape = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, z), gp_Pnt(100, 60, z + 20)).Shape()
        for x, at, r in bores:
            tool = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 20, at), gp_Dir(0, 0, 1)), r, 30).Shape()
            shape = BRepAlgoAPI_Cut(shape, tool).Shape()
        return shape
    step = str(tmp_path / 'stack.step')
    tp.write_step(step, [(plate(0, (20, 5, 2.5), (50, 5, 2.5), (80, -20, 2.5)), 'Base'),
                         (plate(20, (20, 15, 2.5), (50, 15, 3.3), (80, 15, 3.3)), 'Cover')])
    taps = [_tap(20, 20, 5, 20), _tap(50, 20, 5, 20, length=10.0), _tap(80, 20, 0, 10)]
    names = ('Base', 'Cover')
    (tmp_path / 'occurrences.json').write_text(json.dumps({
        'document': 'Stack', 'length_units': 'mm', 'bodies': [{'key': n, 'name': n} for n in names], 'parts': [],
        'placements': [{'key': n, 'occ': n + ':1'} for n in names], 'tapped': {'missed': 0, 'holes': taps}}))
    write_work(str(tmp_path), {'step': step, 'records': [{'name': 'Stack', 'has_children': True}], 'render_mode': 'Quick Look'})
    props = DrawingDocument.from_dict(generate_sheet.build_drawing(str(tmp_path))).to_dict()['properties']
    near = [[round(v, 3) for v in p] for p in props['tapped_behind']]
    assert near == [[20, 20, 20]]
    assert sorted([round(v, 3) for v in p] for p in props['tapped_open']) == [[20, 20, 20], [50, 20, 20], [80, 20, 0]]


def test_cut_threads_that_measure_a_hair_apart_share_one_note():
    """The five M4 holes of a real shell measured 4.1096 to 4.1101 across, so each printed its own note with no 5X."""
    from sheet2d.features import holes_in_view, hole_note, match_hole
    def hole(x, major, pitch, through=True):
        return {'dia': 3.332, 'through': through, 'depth': None if through else 9.0, 'rmax': 2.055, 'cbore': None, 'fcbore': None,
                'csk': None, 'dir': (0, 0, 1), 'center': (x, 0.0, 0.0),
                'thread': {'major': major, 'pitch': pitch, 'length': 1.77, 'through': through}}
    feats = {'holes': [hole(0, 4.11006, 0.700055), hole(10, 4.10963, 0.700033), hole(20, 4.10995, 0.699972),
                       hole(30, 4.11, 0.7, through=False)]}
    seen = holes_in_view(feats, ((0, 0, 1), (1, 0, 0), (0, 1, 0)))
    found, count = match_hole(seen, 10, 0, 3.332 / 2)
    assert count == 3 and hole_note(found['rec'], 'mm', count) == ['3X THREAD ⌀4.1 X 0.7 PITCH THRU']
    assert match_hole(seen, 30, 0, 3.332 / 2)[1] == 1
