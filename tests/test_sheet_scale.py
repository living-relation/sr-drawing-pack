"""ADR-332: every sheet's SCALE box prints the ratio that sheet is drawn at, never words (handbuilt-cad rule 44a)."""
import pytest

from drawing_editor import links
from sheet2d import family
from sheet2d.commands import execute
from sheet2d.drawingfile import read_drawing_file, write_drawing_file
from sheet2d.model import DrawingDocument, sheet_scale
from sheet2d.viewsheet import register_view_geometry


def _go(doc, command, **args):
    return execute(doc, command, args)['document']


def _box(doc, sheet):
    return execute(doc, 'title_block', {'sheet': sheet})['result']['scale']


def _view(doc, sheet, vid, name='exploded', **more):
    key = register_view_geometry('scale:%s' % vid, {'name': name, 'extent': (0.0, 100.0, 0.0, 50.0),
                                                    'lines': [{'kind': 'line', 'pts': [(0, 0), (100, 50)], 'style': 'vis'}]})
    return _go(doc, 'place_view', id=vid, sheet=sheet, x=30, y=60, w=100, h=50, geom=key, label=name.upper(), **more)


@pytest.fixture
def two():
    return _go(_go(None, 'add_sheet', id='s1'), 'add_sheet', id='s2')


def test_a_sheet_with_no_scale_prints_the_drawings_else_one_to_one(two):
    assert _box(two, 's1') == _box(two, 's2') == '1:1'
    doc = _go(two, 'set_title', field='scale', value='1:4')
    assert _box(doc, 's1') == _box(doc, 's2') == '1:4'
    assert _box(_go(doc, 'set_sheet_scale', sheet='s2', scale='2:1'), 's2') == '2:1'


@pytest.mark.parametrize('words', ('AS SHOWN', 'AS NOTED', 'NONE', 'NTS', 'NOT TO SCALE', '-', '0:1'))
def test_words_are_refused_wherever_a_scale_is_set(two, words):
    for command, args in (('add_sheet', {'id': 's3'}), ('set_sheet_scale', {'sheet': 's2'}), ('place_view', {'id': 'v', 'sheet': 's1', 'x': 1, 'y': 1, 'w': 1, 'h': 1})):
        with pytest.raises(ValueError, match='ratio'):
            execute(two, command, dict(args, scale=words))
    with pytest.raises(ValueError, match='ratio'):
        execute(two, 'set_title', {'field': 'scale', 'value': words})


def test_a_file_with_words_in_the_box_keeps_them_until_rebuild(two, tmp_path, monkeypatch):
    from sheet2d import model
    path = str(tmp_path / 'old.srdrawing')
    two['sheets'][1]['scale'] = 'AS SHOWN'
    was = model.sheet_scale
    monkeypatch.setattr(model, 'sheet_scale', lambda doc, sheet: sheet.get('scale') or was(doc, sheet))       # as before ADR-332
    write_drawing_file(path, two)
    monkeypatch.setattr(model, 'sheet_scale', was)
    old = read_drawing_file(path)['document']
    assert _box(old, 's2') == 'AS SHOWN'
    assert _box({k: v for k, v in old.items() if k != 'words'}, 's2') == '1:1'         # as Rebuild does
    assert _box(_go(old, 'set_sheet_scale', sheet='s2', scale='1:2'), 's2') == '1:2'


def test_a_tables_only_sheet_follows_sheet_1(two):
    doc = _view(_go(two, 'set_title', field='scale', value='1:2'), 's1', 'v1', 'front')
    doc = _view(_go(doc, 'add_sheet', id='s3'), 's3', 'v3', 'front')
    doc = _go(doc, 'set_sheet_scale', sheet='s1', scale='1:5')
    assert [_box(doc, s) for s in ('s1', 's2', 's3')] == ['1:5', '1:5', '1:2']         # s3 has a view, so it keeps its own


@pytest.mark.parametrize('kind', ('exploded', 'flat', None))
def test_the_only_view_of_a_sheet_sets_the_box(two, kind):
    doc = _view(two, 's2', 'v', 'trimetric' if kind is None else kind)
    if kind:
        next(e for e in doc['sheets'][1]['elements'] if e['id'] == 'v')['kind'] = kind
    doc = links.set_view_scale(doc, 'v', '1:4')[0]
    drawing = DrawingDocument.from_dict(doc)
    assert _box(doc, 's2') == '1:4' and execute(doc, 'view_caption', {'id': 'v'})['result']['caption'] == []
    assert family.main_view(drawing.sheets[1])['id'] == 'v' and sheet_scale(drawing, drawing.sheets[0]) == '1:1'


def test_what_a_rebuild_did_to_the_scales_is_told_apart(two):
    doc = _view(_view(two, 's2', 'a'), 's2', 'b')
    now = links.set_view_scale(doc, 'a', '1:2')[0]
    assert links.rescaled(doc, now) == {'a': ('1:1', '1:2')} and links.rescaled(now, now) == {}


def test_a_sheet_whose_views_all_have_their_own_scale_takes_the_first_ones(two):
    """Two exploded views of a drawing from before ADR-332: the box said sheet 1's scale, which neither was drawn at."""
    doc = _go(two, 'set_title', field='scale', value='1:4')
    doc = _view(_view(doc, 's2', 'a', scale='1:2'), 's2', 'b', scale='1:5')
    assert (_box(doc, 's1'), _box(doc, 's2')) == ('1:4', '1:2')
    assert [execute(doc, 'view_caption', {'id': v})['result']['caption'][-1:] for v in 'ab'] == [[], ['SCALE 1:5']]


def test_checks_names_a_view_a_rebuild_drew_at_another_scale(two, monkeypatch):
    from drawing_editor.session import Session
    ses = Session(_view(_view(two, 's2', 'a'), 's2', 'b'))
    was = ses.doc
    ses.doc = links.set_view_scale(was, 'a', '1:2')[0]
    ses.rescaled = links.rescaled(was, ses.doc)
    lines = [c['text'] for c in ses.scene()['sheet_checks'] if 'last Rebuild' in c['text']]
    assert len(lines) == 1 and 'from scale 1:1 to 1:2' in lines[0]
    ses.command('set_view_scale', {'id': 'a', 'scale': '1:1'})
    assert not [c for c in ses.scene()['sheet_checks'] if 'last Rebuild' in c['text']]
