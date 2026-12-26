"""ADR-330: a newer SR Tools never changes the words of a saved drawing by itself."""
import json

import pytest

import test_weldment as TW
from sheet2d import flatsheet, render, savedwords, sheetmetal
from sheet2d.commands import execute
from sheet2d.drawingfile import read_drawing_file, write_drawing_file
from sheet2d.model import DrawingDocument
from sheet_metal_sample import drawing


def _texts(doc):
    return [it[3] for sh in render.render_sheets(DrawingDocument.from_dict(doc)) for it in sh.items if it[0] == 'tx']


@pytest.fixture
def newer(monkeypatch):
    """What a newer version could do: other words for the material, the notes, the block, every size and every item of the flat pattern."""
    def go():
        for owner, name in ((sheetmetal, 'material_text'), (render, '_value_text')):
            monkeypatch.setattr(owner, name, (lambda was: lambda *a: was(*a) and 'NEW ' + was(*a))(getattr(owner, name)))
        was_notes, was_lines, was_draw = sheetmetal.part_notes, render.hole_callout_lines, flatsheet.draw_item
        monkeypatch.setattr(sheetmetal, 'part_notes', lambda props: ['NEW ' + t for t in was_notes(props)][:-1])
        monkeypatch.setattr(render, 'hole_callout_lines', lambda *a: ['NEW ' + t for t in was_lines(*a)])
        from sheet2d import annotate
        was_block = annotate.block_text
        monkeypatch.setattr(annotate, 'block_text', lambda props: 'NEW ' + was_block(props))

        def draw(sh, doc, sheet, el):
            was_draw(sh, doc, sheet, el)
            sh.txt(1, 1, 'NEW MARK')
        monkeypatch.setattr(flatsheet, 'draw_item', draw)
    return go


@pytest.fixture
def saved(tmp_path):
    doc = drawing('in')
    path = str(tmp_path / 'part.srdrawing')
    write_drawing_file(path, doc)
    return path


def test_a_saved_drawing_prints_what_it_printed_when_it_was_saved(saved):
    """The file rounds what it keeps, so the same version could print a last digit otherwise too: .113 came back as .112."""
    with open(saved, encoding='utf-8') as handle:
        data = json.load(handle)
    assert data['words']['material'] and data['words']['metal notes'] and 'words' not in data['document']
    assert _texts(read_drawing_file(saved)['document']) == _texts(drawing('in'))


def test_a_newer_version_prints_the_saved_words_and_saves_them_again(saved, newer, tmp_path):
    before = _texts(read_drawing_file(saved)['document'])
    newer()
    doc = read_drawing_file(saved)['document']
    assert doc['words'] and _texts(doc) == before
    again = str(tmp_path / 'again.srdrawing')
    write_drawing_file(again, doc)
    assert _texts(read_drawing_file(again)['document']) == before
    assert any(t.startswith('NEW') for t in _texts(dict(doc, words={})))        # what it would print without them


def test_only_what_the_engineer_changes_takes_the_new_words(saved, newer):
    newer()
    doc = read_drawing_file(saved)['document']
    out = execute(doc, 'set_title', {'field': 'title', 'value': 'OTHER BRACKET'})['document']
    assert not any('NEW' in t for t in _texts(out)) and 'OTHER BRACKET' in _texts(out)
    out = execute(doc, 'sheet_metal', {'key': 'cut', 'value': 'plasma'})['document']
    said = _texts(out)
    assert any(t.startswith('NEW DIMENSIONS ARE') for t in said)            # the block follows the new cut
    assert not any(t.startswith('NEW') and 'STEEL' in t for t in said)      # the material did not change


def test_update_views_takes_the_new_words(saved, newer, tmp_path):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    step = str(tmp_path / 'box.step')
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(30.0, 20.0, 5.0).Shape(), STEPControl_AsIs)
    writer.Write(step)
    newer()
    out = execute(read_drawing_file(saved)['document'], 'update_views', {'step': step})['document']
    assert 'words' not in out and any('NEW' in t for t in _texts(out))


def test_a_weldments_cut_list_and_notes_stay_too(tmp_path, monkeypatch):
    path = str(tmp_path / 'w.srdrawing')
    write_drawing_file(path, execute(TW._weldment(), 'place_weld', dict(TW.SYMBOL, size=0.125))['document'])
    before = _texts(read_drawing_file(path)['document'])
    from sheet2d import weldment
    was, notes = weldment.cut_row, weldment.notes
    monkeypatch.setattr(weldment, 'cut_row', lambda props, row: dict(was(props, row), stock='NEW STOCK'))
    monkeypatch.setattr(weldment, 'notes', lambda props: ['NEW ' + t for t in notes(props)])
    assert _texts(read_drawing_file(path)['document']) == before


def test_a_file_with_no_words_opens_as_before(saved, newer):
    with open(saved, encoding='utf-8') as handle:
        data = json.load(handle)
    data.pop('words')
    with open(saved, 'w', encoding='utf-8') as handle:
        json.dump(data, handle)
    newer()
    assert any('NEW' in t for t in _texts(read_drawing_file(saved)['document']))


def test_a_save_after_an_update_still_knows_the_words_are_older(saved, newer, tmp_path):
    again = str(tmp_path / 'again.srdrawing')
    doc = read_drawing_file(saved)['document']
    write_drawing_file(again, doc)
    for path in (saved, again):
        assert not savedwords.older(read_drawing_file(path)['document'])       # this version saved it: only a last digit was rounded
    newer()
    doc = read_drawing_file(saved)['document']
    write_drawing_file(again, doc)
    assert savedwords.older(doc) and savedwords.older(read_drawing_file(again)['document'])
