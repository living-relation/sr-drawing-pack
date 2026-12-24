"""ADR-264: a drawing made by an older version says so and offers Update views. Its overall sizes can be wrong (ADR-256),
and the model did not change, so nothing said it before."""
import json

import pytest

import test_existing_drawing as ted
from sheet2d.viewsheet import VIEW_RULES, outdated_views, view_geometry


def _top(ses):
    return next(e for e in ses.doc['sheets'][0]['elements'] if e.get('label') == 'TOP')


def _width(ses):
    extent = view_geometry(_top(ses)['geom'])['extent']
    return round(extent[1] - extent[0], 2)


def _made_before(path, wide=0.9):
    """The file as v0.2.2 wrote it: no word on who drew the views, and the top view too wide."""
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    for key, view in data['views'].items():
        assert view.pop('rules') == VIEW_RULES
        if key == next(e['geom'] for e in data['document']['sheets'][0]['elements'] if e.get('label') == 'TOP'):
            view['extent'][1] += wide
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f)


def test_an_older_drawing_offers_update_views_and_gets_its_true_size(tmp_path):
    first, work = ted._click(tmp_path, 'one')
    ses = ted._editor(first, work)
    assert not ses.scene()['views_old'] and not [c for c in ses.model_checks() if 'older version' in c]
    ted._note(ses)
    ses.command('save')
    _made_before(first['drawing'])

    ses = ted._editor(first, work)
    scene = ses.scene()
    assert _width(ses) == 100.9 and scene['views_old'] and not scene['model_changed']
    assert [c for c in ses.model_checks() if 'older version' in c and 'Update views' in c]
    assert not [c for c in scene['model_checks'] if 'older version' in c]       # the yellow bar says it, with the button
    ses.command('update_views')
    assert _width(ses) == 100.0 and not ses.scene()['views_old'] and 'KEEP ME' in ted._texts(ses.doc)
    ses.command('undo')
    assert _width(ses) == 100.9 and ses.scene()['views_old']                    # the old lines are back, and so is the word
    ses.command('redo')
    assert not ses.scene()['views_old']
    ses.command('save')
    assert not ted._editor(first, work).scene()['views_old']


def test_a_drawing_with_the_old_hole_callouts_offers_it_too(tmp_path):
    """Tenth look in work Fusion, 2026-12-24: a 90 degree sink kept its X 9 and nothing offered the update (ADR-280)."""
    first, work = ted._click(tmp_path, 'one')
    with open(first['drawing'], encoding='utf-8') as f:
        data = json.load(f)
    for view in data['views'].values():
        view['rules'] = 1
    with open(first['drawing'], 'w', encoding='utf-8') as f:
        json.dump(data, f)
    ses = ted._editor(first, work)
    assert ses.scene()['views_old']
    ses.command('update_views')
    assert not ses.scene()['views_old']


def test_without_its_model_the_checks_say_where_to_get_it(tmp_path):
    from drawing_editor import docio
    from drawing_editor.session import Session
    first, _work = ted._click(tmp_path, 'one')
    _made_before(first['drawing'])
    opened = docio.open_file(first['drawing'])
    scene = Session(opened['document'], path=first['drawing'], source=opened['source']).scene()
    assert not scene['views_old'] and [c for c in scene['model_checks'] if 'click SR Drawing in Fusion' in c]


def test_a_changed_model_is_said_once(tmp_path):
    first, work = ted._click(tmp_path, 'one')
    ted._save(first, work)
    _made_before(first['drawing'])
    second, work2 = ted._click(tmp_path, 'two', hole_x=60, stamp='2')
    ses = ted._editor(second, work2)
    scene = ses.scene()
    assert scene['model_changed'] and not scene['views_old'] and not [c for c in ses.model_checks() if 'older version' in c]


@pytest.mark.parametrize('kind', ['detail', 'section', 'exploded'])
def test_views_that_are_drawn_another_way_never_keep_the_word_up(tmp_path, kind):
    first, work = ted._click(tmp_path, 'one')
    ses = ted._editor(first, work)
    for sheet in ses.doc['sheets']:         # the Dimensions sheet shows the same lines once more
        for el in sheet['elements']:
            if el.get('geom') == _top(ses)['geom']:
                el['kind'] = kind
    view_geometry(_top(ses)['geom'])['rules'] = 0
    assert outdated_views(ses.doc) == []
