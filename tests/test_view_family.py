"""A parent view drives its children, and a sheet's scale moves every view on it (Daniel 2026-12-22, ADR-209)."""
import pytest

from drawing_editor import links
from drawing_editor.session import Session
from sheet2d.commands import execute
from sheet2d.family import driver_of, step_value
from sheet2d.model import DrawingDocument, find_element, resolved_title
from test_drawing_editor import _centre, _generated, _view


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def _title_scale(doc, n=0):
    d = DrawingDocument.from_dict(doc)
    return resolved_title(d, d.sheets[n], n + 1, len(d.sheets))['scale']


def _shown(doc, vid):
    sheet, el = links.find_view(doc, vid)
    return links._shown_scale(doc, sheet, el)


def _with_children_elsewhere():
    """Sheet 1 as generated, a section of the front view and a detail of it on sheet 2."""
    doc, s2 = links.add_sheet(_generated('fam'))
    doc, _ = _go(doc, 'place_view', id='sec', sheet=s2, kind='section', parent='v_front', cut=[[30, 100], [150, 100]],
                 letter='A', label='Section A-A', x=50, y=100, w=40, h=40)
    doc, _ = _go(doc, 'add_detail_view', id='det', sheet=s2, parent='v_front', cx=60, cy=100, r=10, scale='2:1',
                 x=200, y=100, w=40, h=40)
    return doc, s2


def test_children_take_the_parents_scale_and_the_title_block_follows():
    doc = _generated('fam')
    doc, _ = links.set_view_scale(doc, 'v_front', '1:2')
    assert [_shown(doc, v) for v in ('v_front', 'v_top', 'v_right')] == [0.5, 0.5, 0.5]
    assert _view(doc, 'v_top')['w'] == pytest.approx(50.0) and _view(doc, 'v_right')['h'] == pytest.approx(25.0)
    assert _title_scale(doc) == '1:2'
    # the 3D view is no child: it keeps its size, and now says its scale
    assert _shown(doc, 'v_trimetric') == 1.0 and _view(doc, 'v_trimetric')['scale'] == '1:1'


def test_a_child_cannot_be_changed_by_itself_until_its_link_is_broken():
    doc = _generated('fam')
    for command, args in (('set_view_scale', {'scale': '2:1'}), ('set_view_style', {'style': 'wireframe'})):
        with pytest.raises(ValueError, match='Break link'):
            _go(doc, command, id='v_top', **args)
    doc, _ = links.break_link(doc, 'v_top')
    doc, _ = links.set_view_scale(doc, 'v_top', '2:1')
    assert _shown(doc, 'v_top') == 2.0 and _shown(doc, 'v_front') == 1.0 and _title_scale(doc) == '1:1'
    doc, _ = links.set_view_scale(doc, 'v_front', '1:2')
    assert _shown(doc, 'v_top') == 2.0 and _shown(doc, 'v_right') == 0.5


def test_children_take_the_parents_display():
    doc = _generated('fam')
    doc, out = _go(doc, 'set_view_style', id='v_front', style='wireframe', quality='draft')
    assert sorted(out['followed']) == ['v_right', 'v_top'] and sorted(out['redraw']) == ['v_front', 'v_right', 'v_top']
    for vid in ('v_top', 'v_right'):
        assert (_view(doc, vid)['style'], _view(doc, vid)['quality']) == ('wireframe', 'draft')
    assert _view(doc, 'v_trimetric').get('style', 'visible') == 'visible'


def test_a_section_and_a_detail_on_another_sheet_follow_their_parent():
    doc, _s2 = _with_children_elsewhere()
    doc, _ = links.set_view_scale(doc, 'v_front', '1:2')
    assert _shown(doc, 'sec') == 0.5
    assert _shown(doc, 'det') == 1.0            # 1:1 to 1:2 is two steps down the list; so is 2:1 to 1:1
    assert _view(doc, 'det')['w'] == pytest.approx(20.0) and _centre(_view(doc, 'det')) == (220.0, 120.0)
    doc, _ = links.break_link(doc, 'sec')
    assert driver_of(_view(doc, 'sec')) is None and _view(doc, 'sec')['parent'] == 'v_front'    # still its cut
    doc, _ = links.set_view_scale(doc, 'v_front', '1:1')
    assert _shown(doc, 'sec') == 0.5


def test_a_sheet_scale_moves_every_view_on_that_sheet_the_same_steps_and_no_other_sheet():
    doc = _generated('fam')
    doc, _ = links.set_view_scale(doc, 'v_trimetric', '2:1')
    doc, s2 = links.add_sheet(doc)
    doc, _ = _go(doc, 'place_view', id='other', sheet=s2, x=50, y=60, w=100, h=50, label='FRONT', geom='fam:front')
    spots = {v: _centre(_view(doc, v)) for v in ('v_front', 'v_top', 'v_right', 'v_trimetric', 'other')}
    doc, _ = links.set_sheet_scale(doc, 's1', '1:2')              # two steps down
    assert [_shown(doc, v) for v in ('v_front', 'v_top', 'v_right')] == [0.5] * 3
    assert _shown(doc, 'v_trimetric') == 1.0                      # 2:1, two steps down
    assert _shown(doc, 'other') == 1.0
    assert (_title_scale(doc, 0), _title_scale(doc, 1)) == ('1:2', '1:1')
    doc, _ = links.set_sheet_scale(doc, s2, '5:1')
    assert _shown(doc, 'other') == 5.0 and _shown(doc, 'v_front') == 0.5
    assert (_title_scale(doc, 0), _title_scale(doc, 1)) == ('1:2', '5:1')
    assert {v: _centre(_view(doc, v)) for v in spots} == spots    # ADR-037: views stay where they are
    doc, _ = links.set_sheet_scale(doc, 's1', '1:1')
    assert _shown(doc, 'v_trimetric') == 2.0                      # and back


def test_children_on_another_sheet_follow_a_sheet_scale_change():
    doc, _s2 = _with_children_elsewhere()
    doc, _ = links.set_sheet_scale(doc, 's1', '1:2')
    assert _shown(doc, 'sec') == 0.5 and _shown(doc, 'det') == 1.0


def test_an_older_drawing_whose_children_drifted_comes_right_with_the_next_change():
    doc = _generated('fam')
    doc['properties']['scale'] = '5:1'
    _view(doc, 'v_front')['scale'] = '2:1'                        # Daniel's screenshot: title 5:1, front 2:1, children 5:1
    doc, _ = links.set_view_scale(doc, 'v_front', '3:1')
    assert [_shown(doc, v) for v in ('v_front', 'v_top', 'v_right')] == [3.0] * 3
    assert _title_scale(doc) == '3:1'


def test_steps_on_the_scale_list():
    assert step_value(2.0, 1.0, 0.5) == 1.0
    assert step_value(1.7, 1.0, 0.5) == pytest.approx(0.85)       # not on the list: the same factor
    assert step_value(10.0, 1.0, 2.0) == pytest.approx(20.0)      # off the end of the list: the same factor


def test_the_editor_draws_the_children_again_and_undo_puts_all_back(tmp_path):
    from sheet2d.viewsheet import view_geometry
    from test_display_modes import _step_session
    ses = _step_session(tmp_path, 'fa')
    ses.command('set_view_display', {'id': 'v_front', 'style': 'wireframe'})
    keys = ['fa:front', 'fa:top', 'fa:right']
    assert [view_geometry(k)['style'] for k in keys] == ['wireframe'] * 3
    frames = {f['id']: f for f in ses.scene()['frames']}
    assert frames['v_top']['follows'] == 'v_front' and frames['v_front']['follows'] is None
    made = ses.command('project_view', {'id': 'v_front', 'side': 'left'})
    left = next(f for f in ses.scene()['frames'] if f['label'] == 'LEFT')
    assert left['style'] == 'wireframe' and made is not None
    ses.command('undo')
    ses.command('undo')
    assert [view_geometry(k)['style'] for k in keys] == ['visible'] * 3


def test_a_new_section_starts_as_its_parent(tmp_path):
    from test_section_tool import _plate_step
    from sheet2d.viewsheet import build_step_sheet
    step = _plate_step(tmp_path)
    doc, _r = build_step_sheet(step, 'PLATE', key='fs', mode='quick')
    ses = Session(doc, step=step)
    ses.command('set_view_display', {'id': 'v_front', 'style': 'hidden_dashed'})
    ses.command('add_sheet', {})
    ses.command('set_sheet_scale', {'scale': '1:5'})
    front = _view(ses.doc, 'v_front')
    y = front['y'] + front['h'] / 2.0
    ses.command('add_section_view', {'parent': 'v_front', 'cut': [[front['x'] - 4, y], [front['x'] + front['w'] + 4, y]],
                                     'x': 200, 'y': 150})
    sec = next(e for e in ses.doc['sheets'][1]['elements'] if e.get('kind') == 'section')
    assert sec['style'] == 'hidden_dashed' and _shown(ses.doc, sec['id']) == _shown(ses.doc, 'v_front')
    ses.command('set_view_scale', {'id': 'v_front', 'scale': '1:2'})
    assert _shown(ses.doc, sec['id']) == 0.5
    assert find_element(DrawingDocument.from_dict(ses.doc), sec['id'])[1]['w'] > 0


def test_the_page_knows_where_each_sheets_scale_box_is():
    doc, s2 = links.add_sheet(_generated('fam'))
    ses = Session(doc)
    first = ses.scene()['scale_box']
    ses.command('set_sheet', {'sheet': s2})
    second = ses.scene()['scale_box']
    assert first and second and first != second
