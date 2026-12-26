"""An exploded view's balloon ends where its own part clearly is, and a long view title stays inside the border (ADR-205)."""
import numpy as np

from sheet2d.annotate import view_caption
from sheet2d.canvas import CAPTION_WIDE, VIEW_CAPTION_H, VIEW_SUB_H, caption_height
from sheet2d.font import text_width_mm

LONG = 'Z Assembly - Servo Ballscrew - Motor with brake, 700 mm travel'


def _picture():
    """Part 0 a wide plate whose left half sits right beside part 1, part 2 the same item as part 1, below it."""
    ids = np.full((200, 300), -1)
    ids[80:120, 40:260] = 0
    ids[40:79, 40:120] = 1          # a one pixel gap to the plate
    ids[20:40, 40:120] = 2
    return ids


def _points(got, index):
    """The edge points of a part as (row, column)."""
    return [(round(200 - v - 0.5), round(u - 0.5)) for u, v in got[index]]


def test_a_tip_is_never_in_the_gap_between_two_parts():
    from vieweng.owners import CLEAR_PX, _edge_points
    edges, clear = _edge_points(_picture(), (0.0, 300.0, 0.0, 200.0), keep=10000)
    plate = _points(edges, 0)
    assert 0 in clear and plate
    assert not [p for p in plate if p[0] == 80 and p[1] < 120]                      # its top edge, along the other part
    assert [p for p in plate if p[0] == 80 and p[1] > 120 + CLEAR_PX]               # and where nothing is beside it


def test_the_parts_of_one_item_are_not_in_each_others_way():
    from vieweng.owners import _edge_points
    apart = _points(_edge_points(_picture(), (0.0, 300.0, 0.0, 200.0), keep=10000)[0], 1)
    item = _points(_edge_points(_picture(), (0.0, 300.0, 0.0, 200.0), keep=10000, item=[0, 1, 1])[0], 1)
    assert not [p for p in apart if p[0] < 46] and [p for p in item if p[0] < 46]    # beside part 2


def test_a_part_with_no_clear_edge_keeps_the_edge_it_has():
    from vieweng.owners import _edge_points
    ids = np.full((100, 100), 1)
    ids[40:60, 40:60] = 0
    edges, clear = _edge_points(ids, (0.0, 100.0, 0.0, 100.0))
    assert edges[0] and 0 not in clear


def test_the_copy_that_stands_clear_gets_the_balloon_on_an_exploded_view_only():
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument
    from sheet2d.partpick import leader_tips
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v', 'x': 0.0, 'y': 0.0, 'w': 100.0, 'h': 100.0})['document']
    drawing = DrawingDocument.from_dict(doc)
    el = drawing.sheets[0]['elements'][0]
    parts = [{'index': 0, 'name': 'Duct', 'px': 900, 'u': 10.0, 'v': 10.0, 'edge': [], 'clear': False},
             {'index': 1, 'name': 'Duct', 'px': 100, 'u': 80.0, 'v': 80.0, 'edge': [], 'clear': True}]
    geom = {'extent': (0.0, 100.0, 0.0, 100.0), 'lines': []}
    assert leader_tips(drawing, el, geom, parts)['Duct']['solid'] == 0
    assert leader_tips(drawing, el, geom, parts, outer=True)['Duct']['solid'] == 1


def test_a_long_view_title_goes_over_more_lines():
    lines = view_caption({'kind': 'exploded', 'label': LONG, 'scale': '1:10'}, '1:30')
    assert len(lines) == 3 and ' '.join(lines[:2]) == LONG.upper() and lines[2] == 'SCALE 1:10'
    assert [caption_height(t) for t in lines] == [VIEW_CAPTION_H, VIEW_CAPTION_H, VIEW_SUB_H]
    assert all(text_width_mm(t, VIEW_CAPTION_H, True) <= CAPTION_WIDE for t in lines[:2])
    assert view_caption({'kind': 'exploded', 'label': 'Gantry', 'scale': '1:10'}, '1:30') == ['GANTRY', 'SCALE 1:10']


def test_the_checks_measure_a_long_title_as_it_prints():
    from sheet2d.commands import execute
    from sheet2d.layoutcheck import caption_box
    from sheet2d.model import DrawingDocument
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v', 'x': 100.0, 'y': 100.0, 'w': 100.0, 'h': 50.0})['document']
    el = doc['sheets'][0]['elements'][0]
    el.update(kind='exploded', label=LONG, scale='1:10')
    drawing = DrawingDocument.from_dict(doc)
    x0, y0, x1, _y1 = caption_box(drawing, drawing.sheets[0], drawing.sheets[0]['elements'][0])
    assert x1 - x0 <= CAPTION_WIDE + 2.0 and y0 < 100.0 - 2 * 1.6 * VIEW_CAPTION_H
