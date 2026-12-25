"""ADR-292 (Daniel 2026-12-24: "you cannot just look at names because every fastener has the same name you have to look at
just part numbers mainly"): the part number decides what is one BOM row, and a balloon never points at another part."""
import json
from types import SimpleNamespace as NS

import pytest

import fusion_read
import generate_sheet
from sheet2d.callouts import identity, rollup_components
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.partpick import bom_key_of, names_apart, parts_shown, told_apart
from srdp_lifecycle import flow
from test_part_balloons import _point_on, _session

SCREW = 'SOCKET HEAD SCREW, M6'
# x, length: three screws of one description, two lengths; the plate they sit in
PLACES = [(10, 20, 'a'), (30, 20, 'a'), (50, 35, 'b')]


def _box(x, length):
    return [x, 10.0, 10.0, x + 6.0, 16.0, 10.0 + length]


def _read(tmp_path, boxes=True):
    parts = [{'occ': 'Plate:1', 'name': 'Plate', 'shown': True, 'pieces': 1, 'ids': ['p']}]
    for n, (x, length, cid) in enumerate(PLACES, 1):
        part = {'occ': '%s:%d' % (SCREW, n), 'name': SCREW, 'shown': True, 'pieces': 1, 'ids': [cid]}
        parts.append(dict(part, boxes=[_box(x, length)]) if boxes else part)
    records = [dict(id=cid, name=name, fusion_name=name, part_number=pn, description=name, material='Steel')
               for cid, name, pn in (('p', 'Plate', 'PRT-0001'), ('a', SCREW, 'SHC-M6x20'), ('b', SCREW, 'SHC-M6x35'))]
    records[0]['is_root'] = False
    (tmp_path / 'occurrences.json').write_text(json.dumps({'parts': parts}))
    flow.write_work(str(tmp_path), {'records': [dict(records[0], id='r', name='Top', fusion_name='Top', is_root=True)] + records})
    return generate_sheet.model_bom_rows(str(tmp_path))


@pytest.fixture(scope='module')
def step(tmp_path_factory):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt

    def box(a, b):
        return BRepPrimAPI_MakeBox(gp_Pnt(*a), gp_Pnt(*b)).Shape()
    path = str(tmp_path_factory.mktemp('same') / 'screws.step')
    screws = [(box(_box(x, n)[:3], _box(x, n)[3:]), SCREW) for x, n, _cid in PLACES]
    tp.write_step(path, [(box((0, 0, 0), (80, 50, 10)), 'Plate')] + screws)
    return path


def _doc(rows):
    return DrawingDocument.from_dict(execute(None, 'bom_from_components', {'components': rows})['document'])


def test_screws_of_one_description_and_two_lengths_are_two_rows(tmp_path):
    bom, _tips = rollup_components(_read(tmp_path))
    said = [(r['pn'] or r['mfr'], r['desc'], r['qty']) for r in bom]
    assert said == [('PRT-0001', 'Plate', 1), ('SHC-M6x20', SCREW, 2), ('SHC-M6x35', SCREW, 1)]
    assert len({r['key'] for r in bom}) == 3
    assert 'boxes' not in bom[0] and len(bom[1]['boxes']) == 2 and len(bom[2]['boxes']) == 1


def test_one_number_is_one_row_whatever_the_description_says():
    rows, _tips = rollup_components([
        {'component_name': 'Motor left', 'mfr_pn': 'SGM-08', 'qty': 1}, {'component_name': 'Motor right', 'mfr_pn': 'SGM-08', 'qty': 2},
        {'component_name': 'Guard', 'qty': 1}, {'component_name': 'Guard', 'qty': 1},
        {'component_name': 'Shim', 'part_number': '2026-10-05-15-36-16-983', 'qty': 1}])
    assert [(r['mfr'], r['qty']) for r in rows] == [('SGM-08', 3), ('', 2), ('', 1)]       # no number: the description
    assert rows[0]['names'] == ['Motor left', 'Motor right'] and rows[0]['key'] == 'mfr:SGM-08'
    assert identity({'component_name': 'Shim', 'part_number': '2026-10-05-15-36-16-983'}) == 'name:Shim'    # Fusion's date


def test_a_read_from_before_counts_by_description(tmp_path):
    rows = generate_sheet.component_rows({'parts': [{'occ': 'Pin:1', 'name': 'Pin'}, {'occ': 'Arm:1+Pin:1', 'name': 'Pin'}]})
    assert [(r['component_name'], r['qty']) for r in rows] == [('Pin', 2)] and 'comp' not in rows[0]
    flow.write_work(str(tmp_path), {'records': [dict(id=c, name='Pin', part_number=n, description='', material='')
                                                for c, n in (('a', 'PRT-1'), ('b', 'PRT-2'))]})
    # an id the records do not know never takes a number by a description two parts share
    assert generate_sheet.with_part_numbers([{'component_name': 'Pin', 'description': 'Pin', 'part_number': '', 'comp': 'z', 'qty': 1}],
                                            str(tmp_path))[0]['part_number'] == ''


def test_each_solid_finds_its_own_row(step, tmp_path):
    doc = _doc(_read(tmp_path))
    names = names_apart(step, doc, ['Plate', SCREW, SCREW, SCREW])
    a, b = doc.bom[1]['key'], doc.bom[2]['key']
    assert [bom_key_of(doc, n) for n in names] == [doc.bom[0]['key'], a, a, b]
    assert bom_key_of(doc, SCREW) is None               # the description alone: no part, never the wrong one


def test_no_place_known_means_no_balloon_on_either(step, tmp_path):
    doc = _doc(_read(tmp_path, boxes=False))
    assert [bom_key_of(doc, n) for n in names_apart(step, doc, ['Plate', SCREW, SCREW, SCREW])] == [doc.bom[0]['key'], None, None, None]


def test_the_click_and_the_first_balloons_land_on_the_right_length(step, tmp_path, monkeypatch):
    ses = _session(step, tmp_path, monkeypatch)
    rows = _read(tmp_path)
    ses.doc = execute(ses.doc, 'bom_from_components', {'components': rows, 'replace': True})['document']
    ses.panel.start(wait=True)
    made = ses.command('place_model_view', {'view': 'trimetric', 'x': 200.0, 'y': 150.0})
    keys = [r['key'] for r in ses.doc['bom']]
    for solid, key in ((1, keys[1]), (2, keys[1]), (3, keys[2])):
        x, y = _point_on(ses, made['id'], solid)
        got = ses.command('part_at', {'view': made['id'], 'x': x, 'y': y})
        assert got['name'] == SCREW and got['bom_key'] == key
    from drawing_editor import links
    from sheet2d.partpick import _geom, leader_tips
    drawing = DrawingDocument.from_dict(ses.doc)
    _s, el = links.find_view(ses.doc, made['id'])
    tips = leader_tips(drawing, el, _geom(el), parts_shown(step, drawing, el, _geom(el)))
    at = {identity(r): r['at']['solid'] for r in generate_sheet.tipped(rows, tips)}
    assert at[keys[1]] in (1, 2) and at[keys[2]] == 3 and told_apart(SCREW, keys[2]) in tips


def test_the_read_says_where_parts_of_one_description_sit():
    def occ(name, cid, x, inside=None):
        point = lambda *p: NS(x=p[0], y=p[1], z=p[2])       # noqa: E731
        return NS(component=NS(id=cid, name=name), fullPathName=(inside.fullPathName + '+' if inside else '') + name + ':1',
                  assemblyContext=inside, preciseBoundingBox=NS(minPoint=point(x, 0, 0), maxPoint=point(x + 1, 1, 2)))
    arm = occ('Arm', 'arm', 0)
    occs = [occ('Pin', 'a', 1, arm), occ('Pin', 'b', 3), occ('Lid', 'l', 5)]
    chains = [fusion_read._chain(o) for o in occs]
    parts = [{'name': o.component.name, 'ids': [c.component.id for c in chain]} for o, chain in zip(occs, chains)]
    fusion_read._tell_apart(parts, chains)
    assert parts[0]['ids'] == ['arm', 'a'] and parts[0]['boxes'][-1] == [10.0, 0.0, 0.0, 20.0, 10.0, 20.0] and len(parts[0]['boxes']) == 2
    assert parts[1]['boxes'] == [[30.0, 0.0, 0.0, 40.0, 10.0, 20.0]] and 'boxes' not in parts[2]
