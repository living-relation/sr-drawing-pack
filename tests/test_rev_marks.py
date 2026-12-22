"""New Rev and rev markers (ADR-098, ADR-100, ADR-148).

No missing markers (Daniel 2026-12-15), old markers kept, markers pinned to what changed and placed clear of
everything, the rev-log date a draft until sparkCAD's approval date (Daniel 2026-12-15 card: "Approval date").
"""
import json
import os

import pytest

from sheet2d import revmarks
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.sample import build_sample
from sheet2d.stampmap import stamp_map


def _run(doc, command, **args):
    out = execute(doc, command, args)
    return out['document'], out['result']


def _warnings(doc):
    return execute(doc, 'check', {})['result']['warnings']


def _boxes_overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def test_the_sample_has_a_marker_for_every_rev_after_a():
    doc = build_sample()
    marks = execute(doc, 'rev_marks', {})['result']
    assert marks['needed'] == ['B', 'C'] and marks['missing'] == []
    assert marks['counts'] == {'B': 2, 'C': 1}
    assert not [w for w in _warnings(doc) if 'rev marker' in w]


def test_new_rev_adds_the_next_letter_with_a_draft_date_and_needs_a_marker():
    doc, got = _run(build_sample(), 'new_rev', by='DG', desc='Clamp hole moved')
    assert got['rev'] == 'D' and got['draft_date'] and got['needs_marker']
    assert doc['properties']['rev'] == 'D'
    row = doc['revlog'][-1]
    assert (row['rev'], row['desc'], row['by'], row.get('draft')) == ('D', 'Clamp hole moved', 'DG', True)
    assert any(w.startswith('Rev D has no rev marker') for w in _warnings(doc))
    # one change at a time: the next New Rev waits for sparkCAD to approve D
    with pytest.raises(ValueError, match='not approved yet'):
        execute(doc, 'new_rev', {'by': 'DG'})
    assert execute(doc, 'new_rev_info', {})['result']['blocked']


def test_new_rev_refuses_an_agent_name_as_by():
    with pytest.raises(ValueError):
        execute(build_sample(), 'new_rev', {'by': 'Claude'})


def test_approval_date_replaces_the_draft_date_and_survives_a_round_trip():
    doc, _ = _run(build_sample(), 'new_rev', by='DG', desc='x')
    doc, got = _run(doc, 'approve_rev', rev='D', date='2026-12-20')
    assert got == {'rev': 'D', 'date': '20/12/26'}
    assert doc['revlog'][-1]['date'] == '20/12/26' and 'draft' not in doc['revlog'][-1]
    assert not execute(doc, 'new_rev_info', {})['result']['blocked']
    # a draft flag is kept through the drawing file's JSON
    doc2, _ = _run(doc, 'new_rev', by='DG', desc='y')
    again = DrawingDocument.from_dict(json.loads(json.dumps(doc2))).to_dict()
    assert again['revlog'][-1].get('draft') and 'draft' not in again['revlog'][-2]


def test_edit_rev_desc_changes_only_the_description_and_never_rev_a():
    doc, _ = _run(build_sample(), 'edit_rev_desc', rev='C', desc='New words')
    assert [r for r in doc['revlog'] if r['rev'] == 'C'][0]['desc'] == 'New words'
    with pytest.raises(ValueError, match='Initial'):
        execute(doc, 'edit_rev_desc', {'rev': 'A', 'desc': 'x'})


def test_every_older_letter_keeps_needing_its_marker():
    doc, _ = _run(build_sample(), 'new_rev', by='DG')
    doc, _ = _run(doc, 'delete_rev_mark', id='rm3')
    assert revmarks.missing(DrawingDocument.from_dict(doc)) == ['C', 'D']
    doc, got = _run(doc, 'delete_rev_mark', id='nothing')
    assert got['deleted'] is None


def test_rev_a_needs_no_marker_and_gets_none():
    doc, _ = _run(None, 'add_sheet', id='s1')
    doc, _ = _run(doc, 'new_rev', by='DG')
    assert doc['properties']['rev'] == 'A' and doc['properties']['drawn'] == 'DG'
    assert revmarks.missing(DrawingDocument.from_dict(doc)) == []
    with pytest.raises(ValueError, match='Rev A'):
        execute(doc, 'place_rev_mark', {'sheet': 's1', 'x': 100, 'y': 100})


def test_a_marker_on_a_balloon_follows_the_balloon():
    doc, _ = _run(build_sample(), 'new_rev', by='DG')
    doc, got = _run(doc, 'place_rev_mark', sheet='s1', x=210, y=155)     # balloon b1
    assert got['pin'] == {'kind': 'balloon', 'id': 'b1'} and got['rev'] == 'D'
    before = execute(doc, 'rev_marks', {})['result']['marks']
    mark = [m for m in before if m['id'] == got['id']][0]
    doc, _ = _run(doc, 'move_balloon', id='b1', x=230, y=165, ax=190, ay=145)
    after = [m for m in execute(doc, 'rev_marks', {})['result']['marks'] if m['id'] == got['id']][0]
    assert (round(after['x'] - mark['x'], 3), round(after['y'] - mark['y'], 3)) == (20.0, 10.0)


def test_a_marker_on_a_view_follows_the_view():
    doc, _ = _run(build_sample(), 'new_rev', by='DG')
    doc, got = _run(doc, 'place_rev_mark', sheet='s1', x=160, y=200)     # inside view v2
    assert got['pin']['kind'] == 'view' and got['pin']['id'] == 'v2'
    doc, _ = _run(doc, 'move_view', id='v2', x=[e for e in doc['sheets'][0]['elements'] if e['id'] == 'v2'][0]['x'] + 5)
    m = [m for m in execute(doc, 'rev_marks', {})['result']['marks'] if m['id'] == got['id']][0]
    assert round(m['x'] - got['x'], 3) == 5.0


def test_markers_land_clear_of_each_other_the_blocks_and_the_border():
    from sheet2d.layoutcheck import keepouts
    doc, _ = _run(build_sample(), 'new_rev', by='DG')
    for _ in range(6):                                  # six markers on the same BOM row: each finds its own spot
        doc, _ = _run(doc, 'place_rev_mark', sheet='s1', pin={'kind': 'bom', 'key': 'p2'})
    d = DrawingDocument.from_dict(doc)
    sheet = d.sheets[0]
    boxes = [revmarks.box_of(el['x'], el['y'], el['rev']) for el in sheet['elements'] if el['type'] == 'rev_mark']
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert not _boxes_overlap(a, b)
        for _name, rect in keepouts(d, sheet, 0, 431.8, 279.4):
            assert not _boxes_overlap(a, rect)
        assert a[0] >= 10 and a[1] >= 10 and a[2] <= 421.8 and a[3] <= 269.4
    assert not [w for w in _warnings(doc) if 'rev_mark' in w]


def test_a_marker_never_lands_on_a_drawn_line():
    doc, _ = _run(build_sample(), 'new_rev', by='DG')
    doc, got = _run(doc, 'place_rev_mark', sheet='s1', x=150, y=185)   # right on dimension d4's line
    box = revmarks.box_of(got['x'], got['y'], 'D')
    d = DrawingDocument.from_dict(doc)
    grid = revmarks._Grid(d, d.sheets[0], skip_id=got['id'])
    assert grid.free(box)


def test_marker_of_a_letter_not_in_the_log_is_refused():
    with pytest.raises(ValueError, match='not in the rev log'):
        execute(build_sample(), 'place_rev_mark', {'sheet': 's1', 'rev': 'F', 'x': 100, 'y': 100})


def test_the_vault_copy_leaves_rev_blank_on_every_sheet_for_the_stamp():
    """sparkCAD stamps only a blank box: a printed A stayed on a drawing it released as A.01 (ADR-191)."""
    doc = execute(build_sample(), 'new_rev', {'by': 'DG', 'desc': 'x'})['document']
    pages = stamp_map(DrawingDocument.from_dict(revmarks.vault_copy(doc)))['pages']
    assert len(pages) > 1 and all(p['fields']['rev']['blank'] for p in pages)
    assert doc['properties']['rev'] == 'D'


def test_vault_copy_prints_a_draft_date_blank_and_the_stamp_map_names_its_box():
    doc, _ = _run(build_sample(), 'new_rev', by='DG', desc='x')
    vault = revmarks.vault_copy(doc)
    assert vault['revlog'][-1]['date'] == '' and doc['revlog'][-1]['date']
    assert [r['date'] for r in vault['revlog'][:-1]] == [r['date'] for r in doc['revlog'][:-1]]
    field = stamp_map(DrawingDocument.from_dict(vault))['pages'][0]['fields']['revdate']
    assert field['blank'] and field['rev'] == 'D' and field['format'] == 'dd/mm/yy'
    x, y, w, h = field['box']
    assert w > 0 and h > 0 and x + w <= 431.8 * 72 / 25.4 + 0.01
    assert 'revdate' not in stamp_map(DrawingDocument.from_dict(vault))['pages'][1]['fields']
    approved, _ = _run(doc, 'approve_rev', rev='D', date='2026-12-20')
    assert not stamp_map(DrawingDocument.from_dict(revmarks.vault_copy(approved)))['pages'][0]['fields']['revdate']['blank']


def test_cli_reexport_writes_the_approval_dates_into_the_drawing(tmp_path):
    import engine_cli
    from drawing_editor import docio
    from sheet2d import drawingfile
    doc, _ = _run(build_sample(), 'new_rev', by='DG', desc='x')
    src = str(tmp_path / 'PRT-0043.srdrawing')
    drawingfile.write_drawing_file(src, doc)
    got = engine_cli.run({'command': 'reexport', 'drawing': src, 'out_folder': str(tmp_path / 'o'),
                          'revlog_dates': {'D': '2026-12-20'}})
    assert got['ok'], got
    row = docio.load(got['drawing'])['revlog'][-1]
    assert row['date'] == '20/12/26' and 'draft' not in row
    bad = engine_cli.run({'command': 'reexport', 'drawing': src, 'out_folder': str(tmp_path / 'p'),
                          'revlog_dates': {'Z': '2026-12-20'}})
    assert not bad['ok'] and 'revlog_dates' in bad['error']


def test_save_to_vault_stops_a_drawing_with_a_rev_that_has_no_marker(tmp_path):
    from drawing_editor.session import Session
    doc, _ = _run(build_sample(), 'new_rev', by='DG', desc='x')
    ses = Session(doc, path=str(tmp_path / 'd.json'), work={'folder': str(tmp_path)})
    with pytest.raises(ValueError, match='no rev marker for rev D'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    scene = ses.scene()
    assert scene['revisions']['missing'] == ['D'] and scene['revisions']['rows'][-1]['draft']
    ses.command('place_rev_mark', {'x': 210, 'y': 155, 'rev': 'D'})
    assert ses.scene()['revisions']['missing'] == []
    assert len(ses.scene()['revisions']['marks']) == 4


def test_the_editor_offers_new_rev_with_this_pcs_initials(tmp_path, monkeypatch):
    from drawing_editor.session import Session
    monkeypatch.setenv('DRAWING_INITIALS', 'DG')
    ses = Session(build_sample(), path=str(tmp_path / 'd.json'))
    info = ses.command('new_rev_info', {})
    assert (info['next'], info['by'], info['blocked']) == ('D', 'DG', False)
    ses.command('new_rev', {'by': 'DG', 'desc': 'x'})
    assert ses.can_undo()
    ses.command('undo', {})
    assert ses.scene()['revisions']['current'] == 'C'


def test_markers_change_only_while_a_letter_rev_is_open():
    """Daniel 2026-12-19 (ADR-153): a clerical rev (drawing-only change) adds no rev-log row and uses no rev markers;
    the rev-marker tool works only during a full letter rev that New Rev opened."""
    doc = build_sample()
    marks = execute(doc, 'rev_marks', {})['result']
    assert marks['open'] == '' and marks['markable'] == []
    with pytest.raises(ValueError, match='only during a letter rev'):
        execute(doc, 'place_rev_mark', {'sheet': 's1', 'rev': 'C', 'x': 210, 'y': 155})
    with pytest.raises(ValueError, match='only during a letter rev'):
        execute(doc, 'delete_rev_mark', {'id': 'rm3'})
    with pytest.raises(ValueError, match='clerical revs are not listed'):
        execute(doc, 'add_revision', {'rev': 'C.01', 'desc': 'typo', 'by': 'DG', 'date': '2026-12-19'})
    # New Rev opens D: the tool works for D, and older approved letters that already have markers stay as they are
    doc, _ = _run(doc, 'new_rev', by='DG', desc='Clamp hole moved')
    marks = execute(doc, 'rev_marks', {})['result']
    assert marks['open'] == 'D' and marks['markable'] == ['B', 'C', 'D']
    doc, got = _run(doc, 'place_rev_mark', sheet='s1', rev='D', x=210, y=155)
    doc, _ = _run(doc, 'delete_rev_mark', id=got['id'])          # on and off as often as needed
    doc, got = _run(doc, 'place_rev_mark', sheet='s1', rev='D', x=210, y=155)
    # an older letter missing its marker can be fixed during the open letter rev
    doc, _ = _run(doc, 'delete_rev_mark', id='rm3')
    doc, _ = _run(doc, 'place_rev_mark', sheet='s1', rev='C', pin={'kind': 'bom', 'key': 'p1'})
    # approved: the tool is off again until the next New Rev
    doc, _ = _run(doc, 'approve_rev', rev='D', date='2026-12-20')
    assert execute(doc, 'rev_marks', {})['result']['markable'] == []
    with pytest.raises(ValueError, match='only during a letter rev'):
        execute(doc, 'place_rev_mark', {'sheet': 's1', 'rev': 'D', 'x': 100, 'y': 100})
