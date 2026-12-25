"""ADR-319 (Daniel 2026-12-24): "The drawing may not control any physical attributes of the model. Everything that comes from the
model must be driven only by the model." One test for each way that was open before.
"""
import pytest

from sheet2d import modelrule
from sheet2d.model import DrawingDocument
from sheet2d.render import dimension_text


# ---- the words round a size
@pytest.mark.parametrize('words', ['WAS 100', '= 120', 'M12 TAP', 'DEPTH 99', '1/4-20 UNC', '\u230020', 'R5', '120', '120.5 mm', '.250', '2 DEEP',
                                   '90\u00b0', '\u00b10.1', 'ISO 4762 M6', '4X \u23006', 'LENGTH 99', 'M6X1', '2 HOLES 8 DEEP', '#10', '12,5'])
def test_words_round_a_size_hold_no_size(words):
    with pytest.raises(ValueError, match='comes from the model only'):
        modelrule.check_words(words)


@pytest.mark.parametrize('words', ['TYP', '4X', '2 PLACES', '(3 PL)', 'SEE NOTE 3', 'NOTES 2, 4', 'HOLE 2', 'BOTH SIDES', 'PER ISO 13715', 'DIN 74',
                                   'RA 1.6', 'REAM', 'DATUM A', 'KC 3', '45-50 HRC', '100% INSPECT', 'SEE SHEET 2', '', None])
def test_words_that_say_nothing_about_the_shape_stay(words):
    assert modelrule.check_words(words) == words


def test_a_reworded_note_may_only_repeat_our_numbers():
    assert modelrule.same_numbers('BEND R.071', 'INSIDE RADIUS .071. K = .40')
    assert not modelrule.same_numbers('BEND R9.99', 'INSIDE RADIUS .071. K = .40')
    assert not modelrule.same_numbers('.071 OR .071', 'INSIDE RADIUS .071.')


# ---- limits
def _editor(tmp_path, monkeypatch, length=100.0, mark='one'):
    import test_existing_drawing as ted
    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))
    plain = ted._plate
    monkeypatch.setattr(ted, '_plate', lambda p, h, st='1', length=length: plain(p, h, st, length))
    result, work = ted._click(tmp_path, mark, stamp=mark)
    monkeypatch.setattr(ted, '_plate', plain)
    return ted._editor(result, work)


def _width(s):
    from sheet2d.anchors import to_sheet, view_place
    d = DrawingDocument.from_dict(s.doc)
    top = next(e for e in d.sheets[0]['elements'] if e.get('label') == 'TOP')
    place = view_place(d, d.sheets[0], top)
    ext = place['geom']['extent']

    def at(u, v):
        return dict(zip('xy', to_sheet(place, ext[0] + u, ext[2] + v)))
    return s.command('smart_dimension', {'picks': [at(0, 20), at(ext[1] - ext[0], 20)], 'at': at(50, -15)})['id']


def _text(s, name):
    d = DrawingDocument.from_dict(s.doc)
    sheet, el = next((sh, e) for sh in d.sheets for e in sh['elements'] if e['id'] == name)
    return dimension_text(d, sheet, el), el


def _views_done(s):
    import time
    for _ in range(300):
        if not s.views.busy() and not s.views.updating:
            return
        time.sleep(.1)
    raise AssertionError('the views are still being drawn')


def test_limits_follow_the_model(tmp_path, monkeypatch):
    s = _editor(tmp_path, monkeypatch)
    name = _width(s)
    got = s.command('set_dimension_tol', {'id': name, 'tol': {'kind': 'limits', 'upper': 100.05, 'lower': 99.98}})
    assert got['text'] == '100.05\n99.98' and got['tol'] == {'kind': 'limits', 'plus': 0.05, 'minus': 0.02}
    s.command('save')
    s = _editor(tmp_path, monkeypatch, 120.0, 'two')
    assert s.model_changed()
    s.command('update_views')
    _views_done(s)
    assert _text(s, name)[0] == '120.05\n119.98'


def test_limits_on_one_side_of_the_size_stay(tmp_path, monkeypatch):
    s = _editor(tmp_path, monkeypatch)
    name = _width(s)
    got = s.command('set_dimension_tol', {'id': name, 'tol': {'kind': 'limits', 'upper': 100.04, 'lower': 100.02}})
    assert got['text'] == '100.04\n100.02' and got['tol'] == {'kind': 'limits', 'plus': 0.04, 'minus': -0.02}
    with pytest.raises(ValueError):
        s.command('set_dimension_tol', {'id': name, 'tol': {'kind': 'limits', 'upper': 99, 'lower': 100}})


def test_a_typed_value_in_an_older_file_goes(tmp_path, monkeypatch):
    s = _editor(tmp_path, monkeypatch)
    name = _width(s)
    for sheet in s.doc['sheets']:
        for el in sheet['elements']:
            if el['type'] == 'dim':
                el['value'] = '777'
            if el['id'] == name:
                el['tol'] = {'kind': 'limits', 'upper': 100.05, 'lower': 99.98}
    s.command('set_view_options', {'min_line_mm': .2})
    assert not any(el.get('value') == '777' for sheet in s.doc['sheets'] for el in sheet['elements'])
    assert _text(s, name)[0] == '100.05\n99.98' and _text(s, name)[1]['tol'] == {'kind': 'limits', 'plus': .05, 'minus': .02}


def test_fewer_decimals_than_the_model_needs_are_said(tmp_path, monkeypatch):
    s = _editor(tmp_path, monkeypatch, 119.7)
    name = _width(s)
    assert modelrule.rounded(DrawingDocument.from_dict(s.doc)) == []
    s.command('set_dimension_units', {'id': name, 'decimals': 0})
    assert _text(s, name)[0] == '120'
    assert modelrule.rounded(DrawingDocument.from_dict(s.doc)) == ['120 is rounded: the model says 119.7']
    s.command('set_dimension_units', {'id': name, 'decimals': 3})
    assert modelrule.rounded(DrawingDocument.from_dict(s.doc)) == []


# ---- the commands behind the page and the chat
def test_no_command_takes_facts_about_the_model(tmp_path, monkeypatch):
    s = _editor(tmp_path, monkeypatch)
    before = [dict(e) for e in s.doc['sheets'][0]['elements']]
    for name, args in (('part_dimensions', {'features': {'holes': []}, 'rounds': [], 'steps': []}), ('part_dimensions', {'step': s.step})):
        with pytest.raises(ValueError, match='id is required'):
            s.command(name, args)
    s.command('sheet_metal', {'facts': {'thickness': 9.9}, 'step': s.step})
    assert 'sheet_metal' not in s.doc['properties'] and s.doc['sheets'][0]['elements'] == before
    dims = next(e for sh in s.doc['sheets'] for e in sh['elements'] if e['type'] == 'part_dims')
    with pytest.raises(ValueError, match='comes from the model only'):
        s.command('part_dimensions', {'id': dims['id'], 'axis': 'u', 'at': 100.0, 'name': 'END 120.0'})
    s.command('part_dimensions', {'id': dims['id'], 'axis': 'u', 'at': 100.0, 'name': 'HOLE 2'})


# ---- the drawing file
def _spoil(path, change):
    import json
    data = json.loads(open(path, encoding='utf-8').read())
    change(data)
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(data, handle)


def _open_again(tmp_path, monkeypatch, s, length=100.0):
    import test_existing_drawing as ted
    return ted._editor({'drawing': s.path}, s.model_read)


def test_a_file_changed_outside_sr_drawing_is_made_right_by_rebuild(tmp_path, monkeypatch):
    s = _editor(tmp_path, monkeypatch)
    name = _width(s)
    s.command('save')
    s = _open_again(tmp_path, monkeypatch, s)
    assert not s.outside() and not any('something else changed' in t for t in s.model_checks())
    good = {k: v for k, v in s._texts(s.doc).items()}

    def change(data):
        doc = data['document']
        doc['properties'].update(material='GOLD', title='OTHER', units='in')
        for sheet in doc['sheets']:
            for el in sheet['elements']:
                if el['type'] == 'dim':
                    el['value'] = '777'
                if el['type'] == 'hole':
                    el['feature'] = dict(el.get('feature') or {}, dia=99.0, depth=3.0, through=False)
                    el['dia'] = 99.0
        for view in data['views'].values():
            view['lines'] = view['lines'][:2]
    _spoil(s.path, change)
    s = _open_again(tmp_path, monkeypatch, s)
    props = s.doc['properties']
    assert (props['title'], props['units']) == ('PLATE', 'mm') and props['material'] != 'GOLD'
    assert s.outside() and any('something else changed' in t for t in s.model_checks())
    s.command('save')                       # a save does not hide it
    s = _open_again(tmp_path, monkeypatch, s)
    assert s.outside()
    s.command('update_views')
    _views_done(s)
    assert not s.outside() and s._texts(s.doc) == good and good[name] == '100.0'
    s.command('save')
    assert not _open_again(tmp_path, monkeypatch, s).outside()


def test_another_parts_drawing_in_this_parts_place_is_not_taken(tmp_path, monkeypatch):
    s = _editor(tmp_path, monkeypatch)
    s.command('save')
    _spoil(s.path, lambda data: data['document']['properties'].update(pn='PRT-0999', design='urn:other'))
    path, read = s.path, s.model_read
    s = _open_again(tmp_path, monkeypatch, s)
    assert not s._own_read() and s.work is None and s.step is None     # never this model with that drawing
    assert any('PRT-0999' in t for t in s.model_checks())
    with pytest.raises(ValueError, match='Nothing was opened'):
        s.command('open', {'path': path})
