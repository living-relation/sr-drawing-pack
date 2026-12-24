"""ADR-314: one place decides what a parts list row is. And two solids are the same part when one can be turned onto the other
(Daniel 2026-12-24: "Inspect the body of each of those legs so you can tell if they're identical")."""
import math
from types import SimpleNamespace as NS

import lifecycle_fusion as lf
from srdp_lifecycle import bom_list, same_shape


def _rec(cid, name='PLATE', number='', text='', **more):
    return dict({'id': cid, 'name': name, 'part_number': number, 'description': text, 'material': 'Steel', 'solids': 1, 'pieces': 1,
                 'around': []}, **more)


def _at(cid, *inside):
    return {'id': cid, 'children': list(inside)}


def _rows(placements, records, style='parts'):
    rows = bom_list.build_rows(bom_list.tidy(placements, records), style)
    return [(r['item'], r['qty'], r['part_number'] or r['mfr_pn'], r['description']) for r in rows]


# A tube with a hole nearer one end on one wall, a slot on the next wall: the same upside down only when turned, never as a mirror.
LEG = [(12.0, 0, 0, 50), (12.0, 10, 0, 50), (11.0, 5, -5, 50), (12.5, 5, 5, 50), (0.5, 5, -5, 20), (0.8, 10, 1, 70), (3.0, 5, 0, 0),
       (3.0, 5, 0, 100)] + [(0.0, x, y, z) for x in (0, 10) for y in (-5, 5) for z in (0, 100)]


def _shape(points, volume=900.0):
    return {'volume': volume, 'area': 400.0, 'points': points}


def _said(one, other):
    return same_shape.compare(one, other)[0]


def _turned(points, a, b, move=(0, 0, 0), mirror=1):
    out = []
    for kind, x, y, z in points:
        x = x * mirror
        x, y = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
        y, z = y * math.cos(b) - z * math.sin(b), y * math.sin(b) + z * math.cos(b)
        out.append((kind, x + move[0], y + move[1], z + move[2]))
    return out[::-1]


def test_a_turned_and_moved_copy_is_identical():
    for a, b in ((0, math.pi), (math.pi / 2, 0), (1.1, 2.3)):
        assert _said(_shape(LEG), _shape(_turned(LEG, a, b, (300, -20, 7)))) == 'identical'


def test_a_mirror_copy_is_another_part_unless_the_shape_is_its_own_mirror():
    assert _said(_shape(LEG), _shape(_turned(LEG, 0.4, 1.9, (5, 5, 5), mirror=-1))) == 'mirrored'
    plain = [p for p in LEG if p[0] not in (0.5, 0.8, 11.0, 12.5)] + [(12.0, 5, -5, 50), (12.0, 5, 5, 50), (0.5, 5, -5, 20)]
    assert _said(_shape(plain), _shape(_turned(plain, 0.4, 1.9, mirror=-1))) == 'identical'


def test_a_moved_hole_or_another_size_is_another_shape():
    moved = [(k, x, y, 21 if k == 0.5 else z) for k, x, y, z in LEG]
    assert _said(_shape(LEG), _shape(moved)) == ''
    assert _said(_shape(LEG), _shape(LEG, 901.0)) == '' and _said(_shape(LEG), _shape(LEG[1:])) == ''


def test_a_rounding_drawn_a_little_off_is_nearly_the_same_and_says_how_far():
    """The RTR frame's legs: every slot lines up after a half turn, two inside roundings are 0.12 mm apart."""
    points = [(k, x, y + (0.012 if k == 0.5 else 0), z) for k, x, y, z in LEG]
    said, off = same_shape.compare(_shape(LEG), _shape(_turned(points, 0, math.pi)))
    assert said == 'nearly' and 0.010 < off < 0.013
    line = bom_list.checks([_rec('a', number='PRT-0001', text='LEG'), _rec('b', number='PRT-0002', text='LEG')], [(['a', 'b'], off)])
    assert 'same solid up to 0.1' in line[0]
    assert _said(_shape(LEG), _shape([(k, x, y + (0.05 if k == 0.5 else 0), z) for k, x, y, z in LEG])) == ''


def test_a_plain_round_part_has_all_its_centres_in_one_line():
    rod = [(1.0, 0, 0, 0), (2.0, 0, 0, 10), (9.0, 0, 0, 5)]
    assert _said(_shape(rod), _shape(_turned(rod, 0.3, 1.2, (4, 4, 4)))) == 'identical'
    assert _said(_shape(rod), _shape([(1.0, 0, 0, 0), (2.0, 0, 0, 10), (9.0, 0, 0, 6)])) == ''


def test_one_number_is_one_row_and_the_difference_is_said():
    records = [_rec('a', number='PRT-0002', text='UPRIGHT'), _rec('b', number='PRT-0002', text='UPRIGHT, LEFT'), _rec('c', text='UPRIGHT'),
               _rec('d', text='UPRIGHT')]
    assert _rows([_at('a'), _at('b'), _at('b'), _at('c'), _at('d')], records) == [
        ('1', 3, 'PRT-0002', 'UPRIGHT'), ('2', 1, '', 'UPRIGHT'), ('3', 1, '', 'UPRIGHT')]      # no number: never joined
    (said,) = bom_list.checks(records)
    assert 'PRT-0002' in said and 'UPRIGHT | UPRIGHT, LEFT' in said


def test_a_solid_beside_parts_counts_as_a_part_and_is_said():
    """The RTR frame: a leg that holds the other leg. The parts list lost one of the two."""
    records = [_rec('leg', 'LEG', 'PRT-0001', 'LEG', holds_parts=['LEG 2'], has_children=True), _rec('in', 'LEG 2', 'PRT-0002', 'LEG, LEFT')]
    assert _rows([_at('leg', _at('in')), _at('leg', _at('in'))], records) == [('1', 2, 'PRT-0001', 'LEG'), ('2', 2, 'PRT-0002', 'LEG, LEFT')]
    assert any('solid of its own' in line for line in bom_list.checks(records))


def test_shells_bought_units_and_empty_components():
    records = [_rec('in', 'FLANGE', 'PRT-0005', 'FLANGE', around=['mid', 'out']),
               _rec('motor', 'SGMXJ-08AWA6CA4', 'SGMXJ-08AWA6CA4', 'Motor', holds=['Shaft', 'Case'], solids=0),
               _rec('none', 'Sketches', empty=True, solids=0), _rec('sub', 'GUARD', 'ASY-0009', 'GUARD', solids=0),
               _rec('label', 'LABEL', 'PRT-0010', 'LABEL', empty=True, solids=0)]
    placed = [_at('out', _at('mid', _at('in'))), _at('motor', _at('case'), _at('shaft')), _at('sub', _at('none'), _at('label'), _at('motor', _at('case')))]
    assert _rows(placed, records) == [('1', 1, 'PRT-0005', 'FLANGE'), ('2', 2, 'SGMXJ-08AWA6CA4', 'Motor'), ('3', 1, 'PRT-0010', 'LABEL')]
    assert [r[:3] for r in _rows(placed, records, 'indented')] == [('1', 1, 'PRT-0005'), ('2', 1, 'SGMXJ-08AWA6CA4'), ('3', 1, 'ASY-0009'),
                                                                   ('3.1', 1, 'PRT-0010'), ('3.2', 1, 'SGMXJ-08AWA6CA4')]


def test_a_part_the_read_does_not_know_stops_the_list():
    try:
        bom_list.tidy([_at('x')], [_rec('a')])
    except ValueError as e:
        assert 'missing' in str(e)
    else:
        raise AssertionError('a lost part went unseen')


def test_a_blank_description_stays_blank_and_shows():
    bracket, stamp = _rec('a', 'PRT-0012 BRACKET', 'PRT-0012'), _rec('b', 'PLATE', '2026-12-24-09-10-11-120', 'PLATE')
    screw = _rec('c', 'SHCS_M4x0.7x14_A2-70_SS')
    rows = bom_list.build_rows(bom_list.tidy([_at('a'), _at('b'), _at('c')], [bracket, stamp, screw]), 'top')
    assert [(r['part_number'], r['description']) for r in bom_list.shown(rows)] == [
        ('PRT-0012', 'NO DESCRIPTION'), ('NO PART NUMBER', 'PLATE'), ('SHCS_M4x0.7x14_A2-70_SS', 'Socket Head Screw, M4x0.7x14')]
    assert [(r['item'], what) for r, what in bom_list.missing(rows)] == [('1', 'description'), ('2', 'part number')]


class _Items(list):
    count = property(len)

    def item(self, i):
        return self[i]


def _point(x, y, z):
    return NS(x=x, y=y, z=z)


def _solid(points):
    faces = _Items(NS(area=k, centroid=_point(*p)) for k, *p in points if k)
    corners = [NS(geometry=_point(*p)) for k, *p in points if not k]
    round_edge = NS(geometry=_point(5, -5, 20 + len(corners) % 3))
    edges = _Items([NS(startVertex=a, endVertex=b) for a, b in zip(corners, corners[1:])] + [NS(startVertex=round_edge, endVertex=round_edge)])
    return NS(isSolid=True, volume=900.0, area=400.0, faces=faces, edges=edges, name='Body1')


def test_equal_solids_under_different_numbers_are_named(monkeypatch):
    legs = {'a': LEG, 'b': _turned(LEG, 0, math.pi), 'm': _turned(LEG, 0, 0, mirror=-1), 'same': LEG, 'alu': LEG}
    monkeypatch.setattr(lf, 'components_by_id', lambda design: {i: NS(bRepBodies=_Items([_solid(p)])) for i, p in legs.items()})
    records = [_rec('a', number='PRT-0001', text='LEG'), _rec('b', number='PRT-0002', text='BACK LEG'), _rec('m', number='PRT-0003', text='LEG, MIRROR'),
               _rec('alu', number='PRT-0004', text='LEG, ALUMINUM', material='Aluminum 6061')]
    twins = lf.shape_twins(None, records)
    assert twins == [(['a', 'b'], 0.0)]
    assert bom_list.checks(records, twins) == ['These look like the same part, same solid and same material: PRT-0001 (LEG) | PRT-0002 (BACK LEG). '
                                               'Give them one file and one number']
    assert lf.shape_twins(None, [records[0], _rec('same', number='PRT-0001', text='LEG')]) == []       # one number: one row already
    assert _rows([_at('a'), _at('b')], records) == [('1', 1, 'PRT-0001', 'LEG'), ('2', 1, 'PRT-0002', 'BACK LEG')]      # never joined
