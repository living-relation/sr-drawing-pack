"""Arranging the sheets (ADR-177): several things at once, line up, move views to another sheet, redo, New view settings."""
import copy
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'SRDrawing'))

from drawing_editor import arrange, links  # noqa: E402
from drawing_editor.session import Session  # noqa: E402
from sheet2d.commands import execute  # noqa: E402


def view(i, x, y, w=40.0, h=30.0, **more):
    return dict({'id': i, 'type': 'view', 'kind': 'standard', 'x': x, 'y': y, 'w': w, 'h': h, 'label': i.upper(),
                 'link': dict(links.FREE)}, **more)


def drawing():
    doc = execute(None, 'add_sheet', {'size': 'B'})['document']
    doc = execute(doc, 'add_sheet', {})['document']
    first, second = doc['sheets']
    first['elements'] = [
        view('front', 40, 100), view('top', 40, 150, link={'parent': 'front', 'side': 'top', 'linked': True}),
        view('iso', 200, 120, 60, 50),
        {'id': 'n1', 'type': 'text_note', 'x': 210.0, 'y': 90.0, 'h': 3.0, 'paras': [{'runs': [{'t': 'HI'}]}]},
        {'id': 'n2', 'type': 'text_note', 'x': 60.0, 'y': 95.0, 'h': 3.0, 'ax': 50.0, 'ay': 110.0, 'view': 'front',
         'bind': {'view': 'front', 'cx': 60.0, 'cy': 115.0, 's': 1.0, 'uc': 0.0, 'vc': 0.0},
         'paras': [{'runs': [{'t': 'TIED'}]}]},
        view('sec', 120, 60, kind='section', parent='front', letter='A', cut=[[30, 115], [90, 115]])]
    second.setdefault('elements', [])
    return doc


def at(doc, i):
    el = next(e for s in doc['sheets'] for e in s['elements'] if e['id'] == i)
    return el['x'], el['y']


def test_things_move_together_and_nothing_moves_twice():
    doc = drawing()
    before = copy.deepcopy(doc)
    out, _ = arrange.move_items(doc, ['front', 'top', 'n1', 'n2'], 10, 5)
    assert doc == before
    assert at(out, 'front') == (50, 105) and at(out, 'top') == (50, 155) and at(out, 'n1') == (220, 95)
    assert at(out, 'n2') == (60, 95)            # tied to the front view: following it is reanchor's job
    out, _ = arrange.move_items(doc, ['top'], 10, 5)
    assert at(out, 'top') == (40, 155)          # alone, a linked view keeps its line


def test_line_up_follows_the_first_and_linked_views_keep_their_line():
    out, got = arrange.line_up(drawing(), ['front', 'iso'], 'middle')
    assert at(out, 'iso') == (200, 90) and got['kept'] == []
    out, _ = arrange.line_up(drawing(), ['iso', 'front'], 'right')
    assert at(out, 'front') == (220, 100) and at(out, 'top') == (220, 150)
    out, got = arrange.line_up(drawing(), ['iso', 'top'], 'left')
    assert got['kept'] == ['TOP'] and at(out, 'top') == (40, 150)
    out, _ = arrange.line_up(drawing(), ['front', 'sec', 'iso'], 'spread_h')
    assert at(out, 'sec')[0] == 120.0           # 40-80, 120-160, 200-260: already even
    with pytest.raises(ValueError):
        arrange.line_up(drawing(), ['front', 'iso'], 'spread_h')


def test_a_view_moves_to_another_sheet_with_what_is_tied_to_it():
    out, got = arrange.views_to_sheet(drawing(), ['front'], drawing()['sheets'][1]['id'])
    first, second = out['sheets']
    assert got['ids'] == ['front', 'top']       # the linked view goes along
    assert {e['id'] for e in second['elements']} == {'front', 'top', 'n2'}
    assert {e['id'] for e in first['elements']} == {'iso', 'n1', 'sec'}
    assert links.find_view(out, 'top')[1]['link']['linked']
    assert links.find_view(out, 'sec')[1]['parent'] == 'front'      # the section stays, still cut from it
    out, _ = arrange.views_to_sheet(drawing(), ['top'], drawing()['sheets'][1]['id'])
    assert links.find_view(out, 'top')[1]['link'] == links.FREE


def test_it_lands_clear_of_what_is_there():
    doc = drawing()
    sid = doc['sheets'][1]['id']
    out, _ = arrange.views_to_sheet(doc, ['iso'], sid, lambda d: ((10, 10, 400, 260), [(180, 100, 280, 200)]))
    x, y = at(out, 'iso')
    assert x + 60 <= 175 or x >= 285 or y + 50 <= 95 or y >= 205


def test_delete_several_is_one_step_and_redo_brings_it_back():
    ses = Session(drawing())
    ses.command('delete_items', {'ids': ['iso', 'n1']})
    assert len(ses.undo_stack) == 1
    ses.command('undo')
    assert at(ses.doc, 'iso') == (200, 120) and ses.scene()['can_redo']
    ses.command('redo')
    with pytest.raises(ValueError):
        links.find_view(ses.doc, 'iso')
    ses.command('undo')
    ses.command('move_items', {'ids': ['iso'], 'dx': 1, 'dy': 0})
    assert ses.command('redo') == {'redone': False}      # a new edit drops what could be redone


def test_undo_and_redo_show_the_sheet_that_changed():
    ses = Session(drawing())
    first, second = [s['id'] for s in ses.doc['sheets']]
    ses.command('delete_items', {'ids': ['iso']})
    ses.command('set_sheet', {'sheet': second})
    ses.command('undo')
    assert ses.sheet_id == first
    ses.command('set_sheet', {'sheet': second})
    ses.command('redo')
    assert ses.sheet_id == first
    ses.command('add_sheet', {})
    third = ses.sheet_id
    ses.command('undo')
    assert ses.sheet_id == second               # the added sheet went: the one in front of it
    ses.command('set_sheet', {'sheet': first})
    ses.command('redo')
    assert ses.sheet_id == third


def test_moving_to_a_sheet_shows_it():
    ses = Session(drawing())
    sid = ses.doc['sheets'][1]['id']
    ses.command('views_to_sheet', {'ids': ['iso'], 'sheet': sid})
    assert ses.sheet_id == sid and ses.selected_view == 'iso'
    ses.command('undo')
    assert at(ses.doc, 'iso') == (200, 120)


def test_new_view_settings_are_kept_with_the_drawing():
    from sheet2d.engines import new_view_display
    ses = Session(drawing())
    ses.command('set_view_preset', {'style': 'hidden_dashed', 'scale': '1:4'})
    assert new_view_display(ses.doc['properties']) == ('hidden_dashed', 'high')
    views = ses.scene()['views']
    assert (views['new_style'], views['new_scale'], views['preset']) == ('hidden_dashed', '1:4', 'high')
    ses.command('set_view_preset', {'style': '', 'scale': ''})
    assert ses.scene()['views']['new_style'] == '' and ses.scene()['views']['new_scale'] == ''
    with pytest.raises(ValueError):
        ses.command('set_view_preset', {'style': 'sketchy'})
