"""Tests for the BOM sidecar: pure helpers plus sidecar_ops against a small fake adsk module."""
import importlib
import json
import os
import sys
import types

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
ADDIN = os.path.join(ROOT, 'SRExport')
sys.path.insert(0, ADDIN)

import sidecar_core as core  # noqa: E402

ISO_XML = """<?xml version="1.0" encoding="UTF-8"?>
<ThreadType><Name>ISO Metric profile</Name><CustomName>ISO Metric Profile</CustomName><Unit>mm</Unit>
 <ThreadSize><Size>4.0</Size><Designation><ThreadDesignation>M4x0.7</ThreadDesignation><CTD>M4x0.7</CTD>
  <Pitch>0.7</Pitch>
  <Thread><Gender>external</Gender><Class>6g</Class><MajorDia>3.978</MajorDia><PitchDia>3.523</PitchDia>
   <MinorDia>3.12</MinorDia></Thread>
  <Thread><Gender>internal</Gender><Class>6H</Class><MajorDia>4.0</MajorDia><PitchDia>3.545</PitchDia>
   <MinorDia>3.242</MinorDia><TapDrill>3.3</TapDrill></Thread>
 </Designation></ThreadSize></ThreadType>"""

UN_XML = """<?xml version="1.0" encoding="UTF-8"?>
<ThreadType><Name>ANSI Unified Screw Threads</Name><CustomName>ANSI Unified Screw Threads</CustomName>
 <Unit>in</Unit><ThreadSize><Size>0.25</Size><Designation><ThreadDesignation>1/4-20 UNC</ThreadDesignation>
  <TPI>20.0</TPI><Thread><Gender>internal</Gender><Class>2B</Class><MajorDia>0.25</MajorDia>
  <TapDrill>0.201</TapDrill></Thread></Designation></ThreadSize></ThreadType>"""


def _tables(tmp_path):
    d = tmp_path / 'Fusion' / 'Server' / 'Fusion' / 'Configuration' / 'ThreadData'
    d.mkdir(parents=True)
    (d / 'ISOMetricprofile.xml').write_text(ISO_XML, encoding='utf-8')
    (d / 'ANSIUnifiedScrewThreads.xml').write_text(UN_XML, encoding='utf-8')
    (d / 'broken.xml').write_text('<not xml', encoding='utf-8')
    return d


# ---- pure helpers -----------------------------------------------------------------------------------

def test_sidecar_path_overwrites_in_place():
    assert core.sidecar_path(os.path.join('out', 'Part.step')) == os.path.join('out', 'Part.bom.json')
    assert core.thumb_dir(os.path.join('out', 'Part.step')) == os.path.join('out', 'Part.thumbs')


def test_count_components_extractbom_rule_keeps_first_seen_order():
    assert list(core.count_components(['b', 'a', 'b', 'c', 'b']).items()) == [('b', 3), ('a', 1), ('c', 1)]


def test_unit_conversions_from_fusion_internal_units():
    p = core.physical(0.25, 12.5, 30.0, 0.0027, (1.0, -2.0, 0.5))
    assert p['volume_mm3'] == 12500.0 and p['area_mm2'] == 3000.0
    assert p['center_of_mass_mm'] == [10.0, -20.0, 5.0]
    assert abs(p['density_kg_mm3'] - 2.7e-6) < 1e-12
    assert core.deg(3.141592653589793) == 180.0


def test_thread_tables_find_load_and_tap_drill(tmp_path):
    d = _tables(tmp_path)
    exe_dir = str(tmp_path)
    assert core.find_thread_data_dir([exe_dir], env={}) == str(d)
    assert core.find_thread_data_dir([str(tmp_path / 'nope')], env={'SREXPORT_THREAD_DATA': str(d)}) == str(d)
    t = core.load_thread_tables(str(d))
    assert 'iso metric profile' in t and 'ansi unified screw threads' in t
    td = core.lookup_tap_drill(t, 'ISO Metric profile', 'M4x0.7', '6H')
    assert td['diameter_mm'] == 3.3 and td['source'] == 'fusion_thread_table'
    assert td['table_file'] == 'ISOMetricprofile.xml'
    inch = core.lookup_tap_drill(t, 'ANSI Unified Screw Threads', '1/4-20 UNC', '2B')
    assert inch['diameter_mm'] == round(0.201 * 25.4, 4) and inch['diameter_native'] == 0.201
    # class not in table -> any internal class of the same designation
    assert core.lookup_tap_drill(t, 'ISO Metric Profile', 'M4x0.7', '')['diameter_mm'] == 3.3
    assert core.lookup_tap_drill(t, 'Nope', 'M4x0.7', '6H')['source'] == 'not_found'
    assert core.lookup_tap_drill(t, 'ISO Metric profile', 'M99', '6H')['diameter_mm'] is None


def test_hole_callouts():
    simple = {'instances': 4, 'diameter_mm': 5.5, 'depth': {'kind': 'through_all'}}
    assert core.hole_callout(simple) == '4X \u00d85.5 THRU'
    cb = {'instances': 1, 'diameter_mm': 4.5, 'depth': {'kind': 'distance', 'value_mm': 10},
          'counterbore': {'diameter_mm': 8.0, 'depth_mm': 4.4}}
    assert core.hole_callout(cb) == '\u00d84.5 \u21a710\n\u2334\u00d88 \u21a74.4'
    cs = {'diameter_mm': 4.5, 'depth': {'kind': 'through_all'}, 'countersink': {'diameter_mm': 9, 'angle_deg': 90}}
    assert core.hole_callout(cs).endswith('\u2335\u00d89 X 90\u00b0')
    tapped = {'instances': 2, 'diameter_mm': 3.3, 'depth': {'kind': 'distance', 'value_mm': 12},
              'thread': {'designation': 'M4x0.7', 'class': '6H', 'thread_length_mm': 10,
                         'tap_drill': {'diameter_mm': 3.3}}}
    assert core.hole_callout(tapped) == '2X \u00d83.3 \u21a712\nM4x0.7 - 6H \u21a710'
    # the size the engineer modeled, not the thread table's drill (ADR-301)
    assert core.hole_callout(dict(tapped, diameter_mm=3.5)).startswith('2X \u00d83.5 ')


def test_build_document_items_holes_groups_and_validate(tmp_path):
    comps = [{'id': 'c1', 'name': 'Plate', 'part_number': 'P-1', 'description': 'plate', 'material': 'Al',
              'quantity': 1},
             {'id': 'c2', 'name': 'Screw', 'part_number': 'S-1', 'description': '', 'material': '', 'quantity': 14}]
    holes = [{'id': '1-H1', 'component_id': 'c1', 'instances': 2, 'diameter_mm': 5, 'depth': {'kind': 'through_all'}},
             {'id': '1-H2', 'component_id': 'c1', 'instances': 3, 'diameter_mm': 5, 'depth': {'kind': 'through_all'}}]
    doc = core.build_document({'document_name': 'X v3'}, os.path.join('o', 'X.step'), comps, holes,
                              generator_version='t', exported_at='2026-11-22T13:50:00-05:00')
    assert doc['schema'] == 'sr-bom-sidecar' and doc['schema_version'] == 1 and doc['step_file'] == 'X.step'
    assert [c['item'] for c in doc['components']] == [1, 2]
    assert doc['components'][0]['hole_ids'] == ['1-H1', '1-H2'] and doc['components'][1]['hole_ids'] == []
    assert doc['hole_groups'] == [{'component_id': 'c1', 'callout': '\u00d85 THRU', 'count': 5,
                                   'hole_ids': ['1-H1', '1-H2']}]
    assert core.validate(doc) == []
    p = core.write_json(doc, str(tmp_path / 'X.bom.json'))
    assert json.loads(open(p, encoding='utf-8').read()) == doc
    assert not os.path.exists(p + '.tmp')
    bad = dict(doc, components=[dict(comps[0], quantity=0)])
    assert 'bad quantity for Plate' in core.validate(bad)
    assert any('unknown component' in e for e in core.validate(dict(doc, components=[])))


def test_now_iso_has_offset():
    s = core.now_iso()
    assert s[10] == 'T' and (s[-6] in '+-')


# ---- sidecar_ops against a fake adsk --------------------------------------------------------------

class Coll:
    def __init__(self, items):
        self._i = list(items)

    @property
    def count(self):
        return len(self._i)

    def item(self, i):
        return self._i[i]


class Param:
    def __init__(self, v):
        self.value = v


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _cast_factory(cls_name):
    def cast(o):
        return o if getattr(o, '_kind', None) == cls_name else None
    return staticmethod(cast)


def _install_fake_adsk(monkeypatch):
    adsk = types.ModuleType('adsk')
    acore = types.ModuleType('adsk.core')
    afus = types.ModuleType('adsk.fusion')
    app = Obj(activeViewport=Obj(saveAsImageFile=lambda p, w, h: False))
    acore.Application = Obj(get=lambda: app)
    afus.CalculationAccuracy = Obj(HighCalculationAccuracy=3)
    for n in ('DistanceExtentDefinition', 'ThroughAllExtentDefinition', 'ToEntityExtentDefinition'):
        setattr(afus, n, type(n, (), {'cast': _cast_factory(n)}))
    adsk.core, adsk.fusion = acore, afus
    monkeypatch.setitem(sys.modules, 'adsk', adsk)
    monkeypatch.setitem(sys.modules, 'adsk.core', acore)
    monkeypatch.setitem(sys.modules, 'adsk.fusion', afus)
    monkeypatch.delitem(sys.modules, 'sidecar_ops', raising=False)
    import sidecar_ops
    return sidecar_ops


def _pp(mass, vol, com):
    return lambda acc: Obj(mass=mass, volume=vol, area=1.0, density=0.0027,
                           centerOfMass=Obj(x=com[0], y=com[1], z=com[2]))


def _fake_design():
    tapped = Obj(name='Hole1', isSuppressed=False, holeType=0, holeTapType=2,
                 holeDiameter=Param(0.33), extentDefinition=Obj(_kind='DistanceExtentDefinition', distance=Param(1.2)),
                 tipAngle=Param(2.0943951), holePositionDefinition=Obj(sketchPoints=Coll([1, 2, 3, 4])),
                 clearanceHoleInfo=None,
                 tappedHoleInfo=Obj(threadType='ISO Metric profile', threadDesignation='M4x0.7', threadClass='6H',
                                    threadSize='4.0', isRightHanded=True, isTapered=False, majorDiameter=0.4,
                                    pitchDiameter=0.3545, minorDiameter=0.3242),
                 thread=Obj(isFullLength=False, threadLength=Param(1.0)))
    cbore = Obj(name='Hole2', isSuppressed=False, holeType=1, holeTapType=0, holeDiameter=Param(0.45),
                extentDefinition=Obj(_kind='ThroughAllExtentDefinition'), tipAngle=Param(2.0943951),
                holePositionDefinition=Obj(), counterboreDiameter=Param(0.8), counterboreDepth=Param(0.44),
                clearanceHoleInfo=None, tappedHoleInfo=None)
    gone = Obj(name='Hole3', isSuppressed=True)
    plate = Obj(id='plate-id', name='Plate', partNumber='CPDM-1', description='base plate',
                material=Obj(name='Aluminum 6061'), occurrences=Coll([]),
                bRepBodies=Coll([Obj(material=Obj(name='Aluminum 6061')), Obj(material=Obj(name='Steel'))]),
                features=Obj(holeFeatures=Coll([tapped, cbore, gone])), getPhysicalProperties=_pp(0.2, 74.0, (5, 2, 0.3)))
    screw = Obj(id='screw-id', name='SHCS M4x10', partNumber='91290A140', description='', material=None,
                occurrences=Coll([]), bRepBodies=Coll([1]), features=Obj(holeFeatures=Coll([])),
                getPhysicalProperties=_pp(0.002, 0.2, (0, 0, 0.5)))

    def occ(c, path, ref=False):
        return Obj(component=c, name=path.split('+')[-1], fullPathName=path, isReferencedComponent=ref,
                   documentReference=Obj(dataFile=Obj(name='91290A140'), version=2) if ref else None)
    occs = Coll([occ(plate, 'Plate:1'), occ(screw, 'SHCS M4x10:1', True), occ(screw, 'SHCS M4x10:2', True)])
    root = Obj(id='root-id', name='Box', allOccurrences=occs, getPhysicalProperties=_pp(0.204, 74.4, (5, 2, 0.31)))
    df = Obj(name='Box', versionNumber=15, latestVersionNumber=15, id='urn:x',
             parentFolder=Obj(name='enclosures'), parentProject=Obj(name='custom-pdm', parentHub=Obj(name='hub-a')))
    design = Obj(rootComponent=root, unitsManager=Obj(defaultLengthUnits='mm'),
                 parentDocument=Obj(name='Box v15', dataFile=df, isSaved=True, isModified=False))
    return design


def test_ops_build_full_document(monkeypatch, tmp_path):
    ops = _install_fake_adsk(monkeypatch)
    tables = core.load_thread_tables(str(_tables(tmp_path)))
    step = str(tmp_path / 'Box.step')
    doc = ops.build(_fake_design(), step, tables=tables)
    assert core.validate(doc) == []
    src = doc['source']
    assert (src['document_name'], src['version'], src['project'], src['hub']) == ('Box v15', 15, 'custom-pdm', 'hub-a')
    c = {x['name']: x for x in doc['components']}
    assert c['Plate']['quantity'] == 1 and c['SHCS M4x10']['quantity'] == 2
    assert c['SHCS M4x10']['is_linked'] and c['SHCS M4x10']['linked_source'] == {'document': '91290A140', 'version': 2}
    assert c['Plate']['material'] == 'Aluminum 6061' and c['SHCS M4x10']['material'] == ''
    assert c['Plate']['body_materials'] == ['Aluminum 6061', 'Steel'] and c['SHCS M4x10']['body_materials'] == []
    assert c['Plate']['physical']['volume_mm3'] == 74000.0 and c['Plate']['physical']['accuracy'] == 'high'
    assert c['SHCS M4x10']['occurrences'] == ['SHCS M4x10:1', 'SHCS M4x10:2']
    h1, h2 = doc['holes']
    assert len(doc['holes']) == 2  # suppressed hole skipped
    assert h1['tap_type'] == 'tapped' and h1['instances'] == 4 and h1['depth'] == {'kind': 'distance', 'value_mm': 12.0}
    assert h1['thread']['designation'] == 'M4x0.7' and h1['thread']['class'] == '6H'
    assert h1['thread']['tap_drill']['diameter_mm'] == 3.3 and h1['thread']['thread_length_mm'] == 10.0
    assert h1['callout'] == '4X \u00d83.3 \u21a712\nM4x0.7 - 6H \u21a710'
    assert round(h1['tip_angle_deg']) == 120
    assert h2['type'] == 'counterbore' and h2['counterbore'] == {'diameter_mm': 8.0, 'depth_mm': 4.4}
    assert h2['depth']['kind'] == 'through_all' and h2['thread'] is None
    assert c['Plate']['hole_ids'] == [h1['id'], h2['id']]
    assert doc['totals']['mass_kg'] == 0.204 and doc['scope']['is_root'] is True
    assert doc['assembly_thumbnail'] is None  # fake viewport returns False


def test_ops_single_part_and_warnings(monkeypatch, tmp_path):
    ops = _install_fake_adsk(monkeypatch)
    d = _fake_design()
    part = d.rootComponent
    part.allOccurrences = Coll([])
    part.partNumber, part.description, part.material = 'P', 'd', None
    part.occurrences, part.bRepBodies = Coll([]), Coll([1])
    part.features = Obj(holeFeatures=Coll([]))
    d.parentDocument.isModified = True
    p = ops.write_sidecar(d, str(tmp_path / 'Box.step'), assembly_thumb=False)
    doc = json.load(open(p, encoding='utf-8'))
    assert p.endswith('Box.bom.json')
    assert [(x['name'], x['quantity']) for x in doc['components']] == [('Box', 1)]
    assert any('unsaved changes' in w for w in doc['warnings'])


def test_ops_thumbnails_fail_cleanly_in_read_only_context(monkeypatch, tmp_path):
    ops = _install_fake_adsk(monkeypatch)
    d = _fake_design()

    class RO:
        def __setattr__(self, k, v):
            raise RuntimeError('Cannot modify the design from a read-only context')
    for i in range(d.rootComponent.allOccurrences.count):
        o = d.rootComponent.allOccurrences.item(i)
        o.__class__ = type('ROOcc', (Obj,), {'__setattr__': RO.__setattr__})
    import adsk.core as ac
    ac.Application.get().activeViewport.camera = 'cam'
    ac.Application.get().activeViewport.fit = lambda: None
    ac.Application.get().activeViewport.refresh = lambda: None
    doc = ops.build(d, str(tmp_path / 'Box.step'), thumbnails=True, tables={})
    assert all(c['thumbnail'] is None for c in doc['components'])
    assert core.validate(doc) == []


# ---- which exports get a BOM (ADR-156) --------------------------------------------------------------

def _export_ops(monkeypatch):
    """SR Export's export code, loaded as the add-in package against the fake adsk."""
    _install_fake_adsk(monkeypatch)
    for name in [n for n in sys.modules if n == 'SRExport' or n.startswith('SRExport.')]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.syspath_prepend(ROOT)
    return importlib.import_module('SRExport.export_ops')


def _exportable(design):
    """Give the fake design a working export manager, and its root the assembly's own component list."""
    def execute(path):
        with open(path, 'w', encoding='utf-8') as f:
            f.write('x')
        return True
    design.exportManager = Obj(createSTEPExportOptions=lambda p, c: p, createFusionArchiveExportOptions=lambda p, c: p,
                               execute=execute)
    design.rootComponent.occurrences = design.rootComponent.allOccurrences
    return design


def test_export_writes_the_bom_for_an_assembly(monkeypatch, tmp_path):
    ops = _export_ops(monkeypatch)
    res = ops.export(_exportable(_fake_design()), ['step', 'f3d'], str(tmp_path), 'Box')
    assert res['bom_json'][0] is True
    assert {'Box.bom.json', 'Box.f3d', 'Box.step'} <= set(os.listdir(tmp_path))


def test_export_writes_no_bom_for_a_single_part(monkeypatch, tmp_path):
    ops = _export_ops(monkeypatch)
    design = _exportable(_fake_design())
    design.rootComponent = design.rootComponent.occurrences.item(0).component  # Plate: two bodies, no components
    res = ops.export(design, ['step', 'f3d'], str(tmp_path), 'Plate')
    assert sorted(res) == ['f3d', 'step'] and all(ok for ok, _ in res.values())
    assert sorted(os.listdir(tmp_path)) == ['Plate.f3d', 'Plate.step']


def test_export_writes_no_bom_for_a_part_picked_in_an_assembly(monkeypatch, tmp_path):
    ops = _export_ops(monkeypatch)
    design = _exportable(_fake_design())
    occ = design.rootComponent.occurrences.item(0)
    res = ops.export(design, ['step'], str(tmp_path), 'Plate', occ.component, occ)
    assert sorted(res) == ['step'] and os.listdir(tmp_path) == ['Plate.step']


def test_an_imported_part_counts_where_its_outer_component_stood():
    recs = {'F': {'occurrences': ['Arm:1+Lid (1):1', 'Lid (1):2']}, 'f': {'occurrences': ['Arm:1+Lid (1):1+Lid:1', 'Lid (1):2+Lid:1']},
            'H': {'occurrences': ['Clamp (1):1']}, 'h': {'occurrences': ['Clamp (1):1+Clamp:1']},
            'c': {'occurrences': ['Clamp (1):1+Clamp:1+COMPOUND:1']}, 'a': {'occurrences': ['Arm:1']}}
    core.lift_parts(recs, ['F', 'H', 'h'])
    assert {k: v['occurrences'] for k, v in recs.items()} == {
        'f': ['Arm:1+Lid:1', 'Lid:1'], 'c': ['COMPOUND:1'], 'a': ['Arm:1']}


def test_a_plus_in_a_name_is_part_of_the_name():
    recs = {'o': {'occurrences': ['L + R:1+Lid (1):1', 'A + B (1):1']},
            'p': {'occurrences': ['L + R:1+Lid (1):1+Lid:1', 'A + B (1):1+A + B:1']}}
    core.lift_parts(recs, ['o'])
    assert recs == {'p': {'occurrences': ['L + R:1+Lid:1', 'A + B:1']}}


def test_two_files_that_show_one_id_are_two_rows(monkeypatch, tmp_path):
    """ADR-310: a Save As copy keeps the component ids of the file it came from."""
    ops = _install_fake_adsk(monkeypatch)
    design = _fake_design()
    occs = design.rootComponent.allOccurrences
    screw = occs.item(1).component
    copy = Obj(id=screw.id, name='SHCS M4x12', partNumber='91290A144', description='', material=None, occurrences=Coll([]),
               bRepBodies=Coll([1]), features=Obj(holeFeatures=Coll([])), getPhysicalProperties=_pp(0.003, 0.3, (0, 0, 0.6)))
    for comp, urn in ((screw, 'urn:l:S'), (copy, 'urn:l:C')):
        comp.parentDesign = Obj(parentDocument=Obj(dataFile=Obj(id=urn)))
    occs.item(2).component = copy
    doc = ops.build(design, str(tmp_path / 'Box.step'), tables={})
    rows = {c['id']: (c['part_number'], c['quantity']) for c in doc['components']}
    assert rows == {'plate-id': ('CPDM-1', 1), 'screw-id@S': ('91290A140', 1), 'screw-id@C': ('91290A144', 1)}


# ---- the decimals the engineer typed (SR Drawing's ADR-295) ----
def test_a_typed_number_keeps_its_end_zeros_and_a_formula_is_not_one():
    assert core.typed_number('2.150 mm', 'mm') == (2.15, 'mm', 3)
    assert core.typed_number('.250', 'in') == (6.35, 'in', 3) and core.typed_number('1/4 in', 'in') is None
    assert core.typed_number('10', 'mm') == (10.0, 'mm', 0) and core.typed_number('22.5 deg', 'deg') == (22.5, 'deg', 1)
    assert [core.typed_number(t, 'mm') for t in ('', None, 'width / 2', '2 * 5 mm', '.')] == [None] * 5
    # what Fusion fills in by itself in an inch design: hole and thread depth, countersink, extrude, a dragged size (ADR-295)
    for text in ('0.3937007874 in', '.3937008000 in', '0.1968503937', '3.937007874 in', '39.37007874 in', '12.3456789 mm', '81.9999999998 deg'):
        assert core.typed_number(text, 'in') is None, text
    assert core.typed_number('.015625', 'in') == (.396875, 'in', 6)         # 1/64, typed
    assert [core.typed_kind(*a) for a in (('SketchDiameterDimension', ''), ('SketchRadialDimension', ''), ('HoleFeature', 'HoleDepth'),
                                          ('SketchAngularDimension', ''), ('ExtrudeFeature', 'AlongDistance'))] == [
        'diameter', 'radius', 'depth', 'angle', 'distance']


def test_the_file_lists_each_size_typed_in_a_part_and_the_step_it_belongs_to(monkeypatch, tmp_path):
    ops = _install_fake_adsk(monkeypatch)
    d = _fake_design()
    part = d.rootComponent

    def param(name, text, value, made_by, unit='mm'):
        return Obj(name=name, expression=text, value=value, unit=unit, role='', createdBy=Obj(objectType='adsk::fusion::' + made_by))
    part.allOccurrences, part.occurrences, part.bRepBodies = Coll([]), Coll([]), Coll([1])
    part.partNumber, part.description, part.material, part.features = 'P', 'd', None, Obj(holeFeatures=Coll([]))
    d.userParameters = Coll([Obj(name='width', expression='40.00 mm', value=4.0, unit='mm')])
    part.modelParameters = Coll([
        param('d1', '2.150 mm', .215, 'SketchDiameterDimension'), param('d2', 'width', 4.0, 'SketchLinearDimension'),
        param('d3', 'width / 2', 2.0, 'SketchLinearDimension'), param('d4', '22.5 deg', 0.39269908, 'SketchAngularDimension', 'deg'),
        param('d5', '7 mm', .9, 'SketchLinearDimension')])          # its number is not its size: not trusted
    step = tmp_path / 'P.step'
    step.write_bytes(b'STEP')
    doc = json.load(open(ops.write_sidecar(d, str(step), assembly_thumb=False), encoding='utf-8'))
    row = {'component_id': 'root-id', 'kind': 'diameter', 'size_mm': 2.15, 'decimals': 3, 'unit': 'mm', 'text': '2.150 mm'}
    assert doc['typed_sizes'][0] == row
    assert [(r['kind'], r.get('size_mm', r.get('size_deg')), r['decimals'], r['text']) for r in doc['typed_sizes'][1:]] == [
        ('distance', 40.0, 2, '40.00 mm'), ('angle', 22.5, 1, '22.5 deg')]
    import hashlib
    assert doc['step_sha256'] == hashlib.sha256(b'STEP').hexdigest()


def test_a_typed_size_says_which_hole_or_distance_it_is(monkeypatch, tmp_path):
    """As work Fusion answered on 2026-12-24: a sketch parameter names only its sketch, so its dimension is found by the parameter."""
    ops = _install_fake_adsk(monkeypatch)
    pt = lambda x, y, z: Obj(x=x, y=y, z=z)  # noqa: E731
    part, sketch = _fake_design().rootComponent, Obj(objectType='adsk::fusion::Sketch', xDirection=pt(1, 0, 0), yDirection=pt(0, 1, 0),
                                                     sketchToModelSpace=lambda p: p)

    def param(name, text, value, role, made_by):
        return Obj(name=name, expression=text, value=value, unit='in', role=role, createdBy=made_by)

    def cylinder(x):
        return Obj(geometry=Obj(objectType='adsk::core::Cylinder', origin=pt(x, 3, .8), axis=pt(0, 0, -1)))
    dia = param('d1', '2.150 mm', .215, 'Diameter Dimension-2', sketch)
    far = param('d2', '20.10 mm', 2.01, 'Linear Dimension-4', sketch)
    hole = Obj(objectType='adsk::fusion::HoleFeature', sideFaces=Coll([cylinder(8), cylinder(9), cylinder(9)]))
    plate = Obj(objectType='adsk::fusion::ExtrudeFeature', startFaces=Coll([Obj(geometry=Obj(origin=pt(5, 3, 0), normal=pt(0, 0, 1)))]),
                endFaces=Coll([Obj(geometry=Obj(origin=pt(5, 3, 1.2), normal=pt(0, 0, 1)))]))
    sketch.sketchDimensions = Coll([
        Obj(objectType='adsk::fusion::SketchDiameterDimension', parameter=dia, parentSketch=sketch, entity=Obj(geometry=Obj(center=pt(2.01, 2, 0)))),
        Obj(objectType='adsk::fusion::SketchLinearDimension', parameter=far, parentSketch=sketch,
            entityOne=Obj(geometry=pt(0, 0, 0)), entityTwo=Obj(geometry=pt(2.01, 2, 0)))])
    part.sketches, part.allOccurrences = Coll([sketch]), Coll([])
    part.modelParameters = Coll([dia, far, param('d3', '5.00 mm', .5, 'HoleDiameter', hole), param('d4', '8.0 mm', .8, 'HoleDepth', hole),
                                 param('d5', '12.000 mm', 1.2, 'AlongDistance', plate)])
    design = Obj(rootComponent=part, userParameters=Coll([]), unitsManager=Obj(defaultLengthUnits='in'))
    places = [(r['size_mm'], r['decimals'], {k: r[k] for k in ('at', 'axis', 'from', 'to') if k in r}) for r in ops.typed_sizes(design, [part])]
    assert places == [
        (2.15, 3, {'at': [20.1, 20, 0], 'axis': [0, 0, 1]}), (20.1, 2, {'from': [0, 0, 0], 'to': [20.1, 0, 0]}),
        (5.0, 2, {'at': [80, 30, 8], 'axis': [0, 0, -1]}), (5.0, 2, {'at': [90, 30, 8], 'axis': [0, 0, -1]}),
        (8.0, 1, {'at': [80, 30, 8], 'axis': [0, 0, -1]}), (8.0, 1, {'at': [90, 30, 8], 'axis': [0, 0, -1]}),
        (12.0, 3, {'from': [50, 30, 0], 'to': [50, 30, 12]})]


def test_a_hole_as_far_across_as_up_has_both_distances(monkeypatch):
    """Look 20 in work Fusion: a hole typed 12.0 both ways printed 12.0 across and 12 up."""
    ops = _install_fake_adsk(monkeypatch)
    pt = lambda x, y, z: Obj(x=x, y=y, z=z)  # noqa: E731
    sketch = Obj(xDirection=pt(1, 0, 0), yDirection=pt(0, 1, 0), sketchToModelSpace=lambda p: p)

    def place(**orientation):
        return ops._dimension_place(Obj(objectType='adsk::fusion::SketchLinearDimension', parentSketch=sketch, entityOne=Obj(geometry=pt(0, 0, 0)),
                                        entityTwo=Obj(geometry=pt(1.2, 1.2, 0)), **orientation), 12.0)
    across, up = [{'from': [0, 0, 0], 'to': [12, 0, 0]}], [{'from': [0, 0, 0], 'to': [0, 12, 0]}]
    assert place(orientation=1) == across == place() and place(orientation=2) == up


def test_a_round_cut_says_which_hole_it_is_and_an_untyped_size_is_listed_for_sr_drawing_only(monkeypatch):
    """A cut from a sketch has no start face, so the corners of its side say how far it goes."""
    ops = _install_fake_adsk(monkeypatch)
    pt = lambda x, y, z: Obj(x=x, y=y, z=z)  # noqa: E731
    part = _fake_design().rootComponent
    side = Obj(geometry=Obj(objectType='adsk::core::Cylinder', origin=pt(7, 2, 0), axis=pt(0, 0, 1)),
               vertices=Coll([Obj(geometry=pt(7.25, 2, 2)), Obj(geometry=pt(7.25, 2, 1))]))
    cut = Obj(objectType='adsk::fusion::ExtrudeFeature', startFaces=Coll([]), sideFaces=Coll([side]),
              endFaces=Coll([Obj(geometry=Obj(origin=pt(7, 2, 1), normal=pt(0, 0, 1)))]))
    hole = Obj(objectType='adsk::fusion::HoleFeature', sideFaces=Coll([side]))

    def param(name, text, role, made_by):
        return Obj(name=name, expression=text, value=1.0, unit='in', role=role, createdBy=made_by)
    part.sketches, part.allOccurrences = Coll([]), Coll([])
    part.modelParameters = Coll([param('d1', '10.00 mm', 'AlongDistance', cut), param('d2', '0.3937007874 in', 'HoleDepth', hole)])
    design = Obj(rootComponent=part, userParameters=Coll([]), unitsManager=Obj(defaultLengthUnits='in'))
    typed, bare = ops.typed_sizes(design, [part], untyped=True)
    assert (typed['decimals'], typed['from'], typed['to'], typed['at']) == (2, [70, 20, 10], [70, 20, 20], [70, 20, 0])
    assert (bare['kind'], bare['size_mm'], bare['decimals'], bare['at']) == ('depth', 10.0, None, [70, 20, 0])
    assert ops.typed_sizes(design, [part]) == [typed]


def _pt(x, y, z):
    return Obj(x=x, y=y, z=z)


def _made(*params, features=None):
    part = _fake_design().rootComponent
    part.sketches, part.allOccurrences, part.modelParameters = Coll([]), Coll([]), Coll(params)
    part.features = features
    return Obj(rootComponent=part, userParameters=Coll([]), unitsManager=Obj(defaultLengthUnits='in')), part


def test_a_cut_that_goes_down_keeps_its_place(monkeypatch):
    """Fusion keeps a downward cut as a negative number, '-( 10.00 mm )' when no minus was typed (work Fusion, 2026-12-24)."""
    ops = _install_fake_adsk(monkeypatch)
    side = Obj(geometry=Obj(objectType='adsk::core::Cylinder', origin=_pt(7, 2, 0), axis=_pt(0, 0, 1)),
               vertices=Coll([Obj(geometry=_pt(7.25, 2, 2)), Obj(geometry=_pt(7.25, 2, 1))]))
    cut = Obj(objectType='adsk::fusion::ExtrudeFeature', startFaces=Coll([]), sideFaces=Coll([side]),
              endFaces=Coll([Obj(geometry=Obj(origin=_pt(7, 2, 1), normal=_pt(0, 0, 1)))]))
    for text in ('-10.00 mm', '-( 10.00 mm )', '-(10.00 mm)'):
        design, part = _made(Obj(name='d1', expression=text, value=-1.0, unit='in', role='AlongDistance', createdBy=cut))
        row, = ops.typed_sizes(design, [part])
        assert (row['size_mm'], row['decimals'], row['from'], row['to'], row['at']) == (10.0, 2, [70, 20, 10], [70, 20, 20], [70, 20, 0])
    assert core.typed_number('-( a / 2 )', 'mm') is None and core.typed_number('( 10 mm )', 'mm') is None


STILL = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def _bore(x, y, radius=.25):
    return Obj(geometry=Obj(objectType='adsk::core::Cylinder', origin=_pt(x, y, 0), axis=_pt(0, 0, 1), radius=radius))


def _element(faces, m=STILL, off=False):        # work Fusion: an element's faces are a plain list, not a collection
    return Obj(isSuppressed=off, faces=faces, transform=Obj(asArray=lambda: m))


def _shift(dx):
    return [1, 0, 0, dx] + STILL[4:]


def _pattern(at, *elements, **more):
    return Coll([Obj(timelineObject=Obj(index=at), patternElements=Coll(elements), **more)])


def _hole_rows(monkeypatch, holes, **patterns):
    """[(decimals, [x, y] in mm)] of holes {(x, y): text typed} in cm, all 5 mm, with these patterns."""
    ops, none = _install_fake_adsk(monkeypatch), Coll([])
    design, part = _made(*(Obj(name='d%d' % i, expression=text, value=.5, unit='mm', role='HoleDiameter', createdBy=Obj(
        objectType='adsk::fusion::HoleFeature', sideFaces=Coll([_bore(*at)]))) for i, (at, text) in enumerate(holes.items())),
        features=Obj(**dict({k + 'Features': none for k in ('rectangularPattern', 'circularPattern', 'pathPattern', 'mirror')},
                            **{k + 'Features': v for k, v in patterns.items()})))
    return sorted((r['decimals'] or 0, [round(v, 3) for v in r['at'][:2]]) for r in ops.typed_sizes(design, [part], untyped=True))


def _plane(x):
    return Obj(geometry=Obj(origin=_pt(x, 0, 0), normal=_pt(1, 0, 0)))


def test_the_copies_of_a_hole_stand_where_its_pattern_put_them(monkeypatch):
    """Two typed holes, one of them repeated twice and then mirrored with its copies; an untyped one of the same size stays untyped."""
    class Ghost(Obj):       # work Fusion: an element that is not in the part
        @property
        def faces(self):
            raise RuntimeError('2 : InternalValidationError : return_size > 0')
    row = _pattern(4, _element([_bore(1, 1)]), _element([_bore(3, 1)], _shift(2)), _element([_bore(5, 1)], _shift(4)),
                   _element([_bore(7, 1)], _shift(6), off=True), Ghost(isSuppressed=False, transform=Obj(asArray=lambda: _shift(2))))
    holes = [_bore(x, 1) for x in (1, 3, 5)]
    flip = _pattern(5, _element(holes), _element([_bore(20 - x, 1) for x in (1, 3, 5)]), mirrorPlane=_plane(10))
    assert _hole_rows(monkeypatch, {(1, 1): '5.00 mm', (1, 3): '5.00 mm', (9, 1): 'x / 2'}, rectangularPattern=row, mirror=flip) == [
        (0, [90, 10])] + [(2, at) for at in ([10, 10], [10, 30], [30, 10], [50, 10], [150, 10], [170, 10], [190, 10])]


def test_the_copies_are_found_where_fusion_mixes_up_the_moves(monkeypatch):
    """The part of the look in work Fusion (2026-12-25), with the numbers Fusion gave: a circular pattern of four whose moves are not
    those of their own copies, one of them none at all, and a mirror with no move."""
    half, quarter = [-1, 0, 0, 4.4, 0, -1, 0, 7, 0, 0, 1, 0, 0, 0, 0, 1], [0, -1, 0, 5.7, 1, 0, 0, 1.3, 0, 0, 1, 0, 0, 0, 0, 1]
    spun = _pattern(31, _element([_bore(2.2, 5)]), _element([_bore(3.7, 3.5)], half), _element([_bore(2.2, 2)], quarter), _element([_bore(.7, 3.5)]))
    flip = _pattern(33, _element([_bore(11.5, 3)]), _element([_bore(12.9, 3)]), mirrorPlane=_plane(12.2))
    assert _hole_rows(monkeypatch, {(12.5, 5.5): '5.0 mm', (2.2, 5): '5.00 mm', (11.5, 3): '5.00 mm'}, circularPattern=spun, mirror=flip) == [
        (1, [125, 55])] + [(2, at) for at in ([7, 35], [22, 20], [22, 50], [37, 35], [115, 30], [129, 30])]


def test_two_holes_repeated_together_keep_each_its_own_decimals_or_stay_untold(monkeypatch):
    holes = {(1, 1): '5.00 mm', (2, 1): '5.0 mm'}
    two = _element([_bore(1, 1), _bore(2, 1)])

    def got(copy, **more):
        return [r for r in _hole_rows(monkeypatch, holes, mirror=_pattern(5, two, copy, **more)) if r[1][0] > 25]
    mirrored = _element([_bore(8, 1), _bore(9, 1)])
    assert got(mirrored, mirrorPlane=_plane(5)) == [(1, [80, 10]), (2, [90, 10])]
    assert got(mirrored) == []                                                          # no plane: Checks says it
    other = _element([_bore(9, 1), _bore(8, 1, .4)])
    two = _element([_bore(1, 1), _bore(2, 1, .4)])
    assert got(other) == [(1, [80, 10]), (2, [90, 10])]                                 # their radii tell them apart
