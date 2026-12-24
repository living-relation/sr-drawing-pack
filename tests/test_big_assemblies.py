"""ADR-292, from drawings of a 1,007-solid, a 432-solid and a 47-solid assembly: the 3D view never lands on the parts list,
balloons stay inside the border, and a part's name is read whole."""
import math

import generate_sheet
import lifecycle_fusion as lf
from sheet2d.callouts import CLEAR, layout_balloons
from sheet2d.canvas import BALLOON_R
from sheet2d.commands import execute
from sheet2d.meshparts import component_name, path_steps
from sheet2d.model import FRAME_MARGIN, DrawingDocument
from sheet2d.viewsheet import STAMP_MM, VIEW_NAMES, _plan, parts_list_room, revlog_rect
from srdp_lifecycle import handover, part_numbers
from srdp_lifecycle.hardware import typed_fastener
from test_rename_in_fusion import _Comp, _Design

ROWS = [{'component_name': 'P%d' % i, 'description': 'PLATE %d' % i, 'part_number': 'PRT-%04d' % i, 'qty': 1} for i in range(86)]


def _extents(w, d, h):
    return {'front': (0, w, 0, h), 'top': (0, w, 0, d), 'right': (0, d, 0, h),
            'trimetric': (0, 0.72 * (w + d), 0, 0.85 * h + 0.3 * (w + d))}


def _planned(size):
    rev = revlog_rect(DrawingDocument.from_dict(execute(None, 'add_sheet', {'id': 's1'})['document']).revlog)
    return _plan(_extents(*size), VIEW_NAMES, rev, None, None, 'third', parts_list_room(ROWS))


def test_the_flat_views_give_way_when_a_long_parts_list_leaves_the_3d_view_no_place():
    for size in ((5000, 900, 1645), (2500, 1500, 1600), (400, 300, 2000), (600, 270, 620)):
        _sv, scales, plan = _planned(size)
        assert plan['problems'] == [], size
        assert plan['frames']['trimetric'][2] >= 20.0
    _sv, scales, plan = _planned((5000, 900, 1645))         # was 1:30 with the 3D view across the list and the rev table
    assert scales['front'] == 0.02 and plan['frames']['trimetric'][2] > STAMP_MM


def test_a_line_of_machines_still_fits_on_a_sheet():
    assert _planned((12000, 2000, 2000))[2]['problems'] == []        # was refused: no scale under 1:50


def test_balloons_stay_inside_the_border():
    view, sheet = (14.0, 120.0, 100.0, 130.0), (431.8, 279.4)
    tips = [{'x': 16.0 + (i % 6) * 18.0, 'y': 125.0 + (i // 6) * 20.0} for i in range(36)]
    placed, _lines = layout_balloons(view, tips, 'square', False, [(14.0, 120.0, 114.0, 250.0)], sheet, False)
    edge = FRAME_MARGIN + BALLOON_R
    assert len(placed) == 36
    for x, y, _ax, _ay in placed:
        assert edge <= x <= sheet[0] - edge and edge <= y <= sheet[1] - edge
    assert min(math.hypot(a[0] - b[0], a[1] - b[1]) for i, a in enumerate(placed) for b in placed[:i]) >= 2.0 * CLEAR - 0.01


def test_a_plus_in_a_name_is_part_of_the_name():
    assert path_steps('Motor + Gearbox:1') == ['Motor + Gearbox:1'] and path_steps('') == ['']
    assert path_steps('Axis+Drive:2+Motor + Gearbox v3:1+Pin:12') == ['Axis+Drive:2', 'Motor + Gearbox v3:1', 'Pin:12']
    assert component_name('Axis:2+Motor + Gearbox:1') == 'Motor + Gearbox' and component_name('L+R:1') == 'L+R'
    rows = generate_sheet.component_rows({'parts': [{'occ': 'Axis:1+Motor + Gearbox:1'}, {'occ': 'Motor + Gearbox:2'}]})
    assert [(r['component_name'], r['qty']) for r in rows] == [('Motor + Gearbox', 2)]


def test_a_part_with_a_plus_in_its_name_is_not_lost_from_the_save():
    comps = [{'id': 'a', 'name': 'Motor + Gearbox', 'part_number': 'ACME-7', 'occurrences': ['Motor + Gearbox:1', 'Arm:1+Motor + Gearbox:2']}]
    (row,) = handover.children_from_sidecar({'components': comps})
    assert row['part_number'] == 'ACME-7' and row['qty'] == 1


def test_the_split_order_counts_levels_not_plus_signs():
    a, b = _Comp('a', 'L + R + S', bodies=1), _Comp('b', 'Pin', bodies=1)
    design = _Design(inside=[a, _Comp('m', 'Arm', [b])])
    for occ, path in zip(design.rootComponent.allOccurrences, ('L + R + S:1', 'Arm:1', 'Arm:1+Pin:1')):
        occ.fullPathName = path
    assert lf.split_order(design, ['a', 'b'])[0] == 'b'


def _rec(name, number=''):
    return part_numbers.with_name_fields([dict(id='a', name=name, part_number=number, description='', material='Steel')])[0]


def test_our_number_counts_when_the_name_also_says_a_hardware_word():
    for name, number in (('CC-804 Clamp cross-bolt block', 'CC-804'), ('CC-921_Thumb-screw knob', 'CC-921'),
                         ('PRT-0007 PLATE, NUT', 'PRT-0007')):
        rec = _rec(name)
        assert rec['part_number'] == number and part_numbers.classify(rec)['source'] == 'made', name
    for name in ('DIN-912 M4x10 Screw', 'ISO-4762 screw M4', 'MS-35338 washer', 'SHCS_M4x0.7x14_A2-70_SS', 'SBH-M4 x 10', 'Hex Bolt'):
        assert not _rec(name).get('number_from_name') and part_numbers.is_shop_hardware(_rec(name)), name


def test_a_ball_nut_is_not_asked_to_come_from_sr_fastener():
    assert not typed_fastener('', 'Ball Nut SFU1610', '') and not typed_fastener('', 'Ball-Nut, SFU1610', '')
    assert typed_fastener('', 'Hex Nut, M6', '')
