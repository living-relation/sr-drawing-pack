"""SPEC step 8 (ADR-173): clicking SR Drawing on a design that already has a drawing opens that drawing with the new
model beside it, instead of making a new one. Unsaved work is kept, and Save to vault never pairs two models."""
import functools
import json
import os
import threading
import urllib.request

import pytest

import test_drawing_job as tdj
from fake_vault import FakeVault
from srdp_lifecycle import existing, flow, vault_client


def _plate(path, hole_x, stamp='1', length=100):
    """A plate with one hole at hole_x, as Fusion would export it: `stamp` changes only the header and a name."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    box = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), gp_Pnt(length, 40, 10)).Shape()
    pin = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(hole_x, 20, -1), gp_Dir(0, 0, 1)), 5.0, 12.0).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(BRepAlgoAPI_Cut(box, pin).Shape(), STEPControl_AsIs)
    assert writer.Write(path) == 1
    with open(path, encoding='utf-8') as f:
        text = f.read()
    head, data = text.split('DATA;', 1)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(head.replace("ENDSEC;", '/* %s */ENDSEC;' % stamp) + 'DATA;'
                + data.replace("Open CASCADE", 'Plate v%s' % stamp))
    return path


class Side(tdj.Side):
    """One saved Fusion design, a single part."""

    def __init__(self, tmp, hole_x=30, stamp='1', number='PRT-0001', name='Plate', client=None, design='urn:plate', description=None, metal='Steel'):
        tdj.Side.__init__(self, tmp, client=client)
        self.hole_x, self.stamp, self.number, self.name, self.design = hole_x, stamp, number, name, design
        self.description, self.metal = name.upper() if description is None else description, metal
        self.reader = self

    def list_step(self, out_dir):
        with open(os.path.join(out_dir, 'occurrences.json'), 'w', encoding='utf-8') as f:
            json.dump({'document': ('%s %s' % (self.number, self.name)).strip(), 'design_id': self.design,
                       'length_units': 'mm', 'bodies': [{'key': 'a', 'name': self.name, 'comp': 'r'}],
                       'placements': [{'key': 'a', 'occ': ''}]}, f)
        return {'seconds': 0.1}

    def records(self):
        return [dict(id='r', name=('%s %s' % (self.number, self.name.upper())).strip(), part_number=self.number,
                     description=self.description, material=self.metal, material_soft=False, is_root=True,
                     has_children=False, source_override='', kind_override='')]

    def export_step(self, path):
        return _plate(path, self.hole_x, self.stamp)

    def write_sidecar(self, step_path):
        bom = os.path.splitext(step_path)[0] + '.bom.json'
        with open(bom, 'w', encoding='utf-8') as f:
            json.dump({'components': []}, f)
        return bom


class NowACopy(Side):
    """The same Fusion file once the item is not checked out to the engineer any more (ADR-337): the item's number is taken off (lifecycle_fusion.as_copy)."""

    first = 'PRT-0001'

    def file(self):
        return self.design

    def records(self):
        recs = Side.records(self)
        return [dict(r, copy_of=self.first, part_number='', name=self.name.upper()) for r in recs] if self.number == self.first else recs

    def write_numbers(self, numbers):
        self.number = numbers['r']
        return []


class Started(object):
    """Popen stand-in: keeps the command lines."""

    def __init__(self):
        self.argv = []

    def __call__(self, argv, **_kw):
        self.argv.append(argv)
        return self


def _click(tmp_path, folder, client=None, monkeypatch=None, kind=Side, **side):
    """One click on SR Drawing. Returns (the result, the read folder)."""
    import generate_sheet
    work = str(tmp_path / folder)
    tdj._run(work, kind(tmp_path, **side))
    if monkeypatch is not None:
        monkeypatch.setattr(generate_sheet, 'signed_in_client', lambda: client)
    return generate_sheet.generate(work, open_editor=True, popen=Started()), work


def _editor(result, work):
    from drawing_editor import docio
    from drawing_editor.session import Session
    opened = docio.open_file(result['drawing'])
    data = flow.load_work(work)
    ses = Session(opened['document'], path=result['drawing'], step=data['step'], source=opened['source'], work=data)
    if ses.doc['properties'].get('process_confirmed') is False:
        ses.command('set_process', {'text': 'CNC MILLED', 'confirm': True})       # the first drawing's question (ADR-301)
    return ses


def _note(ses, text='KEEP ME'):
    ses.command('place_text_note', {'text': text, 'x': 300, 'y': 200})


def _save(result, work):
    ses = _editor(result, work)
    _note(ses)
    ses.command('save')


def _texts(doc):
    return json.dumps(doc)


def _hole_x(ses):
    from sheet2d.viewsheet import view_geometry
    top = next(e for e in ses.doc['sheets'][0]['elements'] if e.get('label') == 'TOP')
    geom = view_geometry(top['geom'])
    ring = next(ln for ln in geom['lines'] if ln['kind'] == 'circle')
    return round(ring['c'][0] - geom['extent'][0], 1)


def test_the_second_click_opens_the_same_drawing_and_update_views_brings_the_new_model_in(tmp_path):
    first, work = _click(tmp_path, 'one')
    ses = _editor(first, work)
    assert not ses.model_changed() and _hole_x(ses) == 30.0
    _note(ses)
    ses.command('save')

    second, work2 = _click(tmp_path, 'two', hole_x=60, stamp='2')
    assert second.get('existing') and second['drawing'] == first['drawing']
    ses = _editor(second, work2)
    assert 'KEEP ME' in _texts(ses.doc)
    assert ses.model_changed() and _hole_x(ses) == 30.0           # asked, not done behind the engineer's back
    with pytest.raises(ValueError, match='Rebuild'):
        ses.command('save_to_vault', {})
    ses.command('update_views')
    assert not ses.model_changed() and _hole_x(ses) == 60.0 and 'KEEP ME' in _texts(ses.doc)


def test_a_drawing_nobody_touched_is_made_new_from_the_model(tmp_path):
    first, _work = _click(tmp_path, 'one')
    second, work2 = _click(tmp_path, 'two', hole_x=60, stamp='2')
    assert not second.get('existing') and second['drawing'] == first['drawing']
    ses = _editor(second, work2)
    assert not ses.model_changed() and _hole_x(ses) == 60.0


def test_the_same_model_exported_again_does_not_ask_for_new_views(tmp_path):
    first, work = _click(tmp_path, 'one')
    _save(first, work)
    second, work2 = _click(tmp_path, 'two', stamp='2')
    ses = _editor(second, work2)
    step = flow.load_work(work2)['step']
    assert not ses.model_changed()
    assert ses.source['step_sha256'] == vault_client.sha256_file(step)     # Save to vault sends this STEP


def test_a_hole_tapped_since_asks_for_new_views_although_the_geometry_is_the_same(tmp_path):
    first, work = _click(tmp_path, 'one')
    _save(first, work)
    second, work2 = _click(tmp_path, 'two', stamp='2')
    path = os.path.join(work2, 'occurrences.json')
    with open(path, encoding='utf-8') as f:
        read = json.load(f)
    read['tapped'] = {'holes': [{'a': [0.24774, 1.0, 2.0], 'b': [0.24774, 1.0, 8.0], 'dia': 5.0, 'major': 6.0,
                                 'designation': 'M6x1', 'class': '6H', 'length': None}]}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(read, f)
    ses = _editor(second, work2)
    assert ses.model_changed()
    ses.command('update_views')
    ses.command('save')
    # The file keeps four decimals: the same thread read once more is not a changed model (fuel hanger, 2026-12-22).
    assert not _editor(second, work2).model_changed()


def test_a_draft_is_found_again_after_it_got_its_number_and_a_new_name(tmp_path):
    first, work = _click(tmp_path, 'one', number='')
    _save(first, work)
    assert os.path.basename(first['drawing']) == 'DRAFT-PLATE.srdrawing'
    second, work2 = _click(tmp_path, 'two', number='PRT-0001', name='Base Plate')
    assert second['drawing'] == first['drawing']
    ses = _editor(second, work2)
    props = ses.doc['properties']
    assert (props['pn'], props['title'], props['source']) == ('PRT-0001', 'BASE PLATE', 'PRT-0001 Base Plate.f3d')
    saved = ses.command('save')
    assert os.path.basename(saved['path']) == 'PRT-0001.srdrawing'
    assert _click(tmp_path, 'three', number='PRT-0001')[0]['drawing'] == saved['path']


def test_the_title_is_always_the_models(tmp_path):
    """ADR-319: a title an older version let the engineer type goes back to the model's description."""
    first, work = _click(tmp_path, 'one')
    ses = _editor(first, work)
    ses.doc['properties']['title'] = 'MY OWN WORDS'
    ses.command('save')
    second, work2 = _click(tmp_path, 'two', name='Other')
    assert _editor(second, work2).doc['properties']['title'] == 'OTHER'


def test_another_design_and_an_unsaved_one_get_their_own_drawing(tmp_path):
    first, _w = _click(tmp_path, 'one')
    other, _w = _click(tmp_path, 'two', number='PRT-0002', design='urn:other')
    assert not other.get('existing') and other['drawing'] != first['drawing']
    a, _w = _click(tmp_path, 'three', number='', design='')
    b, _w = _click(tmp_path, 'four', number='', design='')
    assert not b.get('existing') and a['drawing'] != b['drawing']


@pytest.mark.parametrize('signed_in', [True, False])
def test_a_file_that_is_a_different_part_after_all_gets_its_own_drawing(tmp_path, monkeypatch, signed_in):
    """Seen in work Fusion 2026-12-25: Yes at the first click, a save, then No. The new part had the first item's drawing, with
    its revision rows."""
    client = _vault(tmp_path) if signed_in else None
    first, w1 = _click(tmp_path, 'one')
    ses = _editor(first, w1)
    _note(ses, 'REV A, FIRST PART')
    ses.command('save')
    was = open(first['drawing'], encoding='utf-8').read()
    second, w2 = _click(tmp_path, 'two', kind=functools.partial(NowACopy, client=client), number='PRT-0001', name='Rail', monkeypatch=monkeypatch, client=client)
    doc = _editor(second, w2).doc
    assert not second.get('existing') and second['drawing'] != first['drawing'] and 'FIRST PART' not in _texts(doc)
    assert (doc['properties']['pn'] not in ('', 'PRT-0001')) is signed_in
    assert open(first['drawing'], encoding='utf-8').read() == was                       # the item keeps its own
    again, _w = _click(tmp_path, 'three', number='PRT-0001', design='urn:first')
    assert again['drawing'] == first['drawing']


def test_rebuild_in_the_first_items_drawing_never_makes_it_the_new_parts(tmp_path, monkeypatch):
    first, w1 = _click(tmp_path, 'one')
    ses = _editor(first, w1)
    _note(ses)
    ses.command('save')
    client = _vault(tmp_path)
    second, w2 = _click(tmp_path, 'two', kind=functools.partial(NowACopy, client=client), name='Rail', monkeypatch=monkeypatch, client=client)
    new = _editor(second, w2).doc['properties']['pn']
    before = _texts(ses.doc)
    answer = ses.rebuilt(w2, ses.path)
    assert new in answer['problem'] and 'stays the drawing of PRT-0001' in answer['problem'] and _texts(ses.doc) == before


def test_a_number_from_another_vault_still_keeps_its_drawing_at_a_rebuild(tmp_path):
    first, w1 = _click(tmp_path, 'one', number='PRT-0001')
    ses = _editor(first, w1)
    _note(ses)
    ses.command('save')
    work = str(tmp_path / 'two')
    tdj._run(work, Side(tmp_path, number='PRT-0431'))
    assert 'said' in ses.rebuilt(work, ses.path) and ses.doc['properties']['pn'] == 'PRT-0431' and 'KEEP ME' in _texts(ses.doc)


def test_a_drawing_that_was_moved_away_is_said_plainly(tmp_path):
    first, work = _click(tmp_path, 'one')
    ses = _editor(first, work)
    away = str(tmp_path / 'away.srdrawing')
    ses.command('save', {'path': away})
    os.remove(away)
    again, work2 = _click(tmp_path, 'two')
    assert not again.get('existing')
    assert any('is not there any more' in f for f in flow.flags(flow.load_work(work2)))


# ---- the vault ----
def _vault(tmp_path):
    fake = FakeVault(str(tmp_path / 'fv'))
    state = fake._load()
    state['issued']['PRT-0001'] = {'kind': 'PRT', 'by': 'dan', 'at': ''}
    state['counters']['PRT'] = 1
    fake._save(state)
    return fake


def _forget():
    import shutil
    shutil.rmtree(existing.root())


def test_a_pc_without_the_drawing_gets_it_from_sparkcad_and_nothing_is_checked_out(tmp_path, monkeypatch):
    fake = _vault(tmp_path)
    first, work = _click(tmp_path, 'one', fake, monkeypatch)
    ses = _editor(first, work)
    ses.vault_client = fake
    _note(ses)
    assert ses.command('save_to_vault', {})['vault']['uploaded']
    fake.check_in('PRT-0001')
    _forget()                                                         # another PC
    second, work2 = _click(tmp_path, 'two', fake, monkeypatch, hole_x=45, stamp='2')
    assert second.get('existing') and not fake._load().get('checked_out')
    ses = _editor(second, work2)
    ses.vault_client = fake
    assert 'KEEP ME' in _texts(ses.doc) and ses.model_changed()
    ses.command('update_views')
    assert not ses.command('save_to_vault', {})['vault']['uploaded']      # finding it checked nothing out (ADR-202)
    fake.check_out('PRT-0001')
    sent = ses.command('save_to_vault', {})['vault']
    record = json.load(open(os.path.join(sent['folder'], 'PRT-0001' + vault_client.HANDOVER_SUFFIX), encoding='utf-8'))
    assert record['step_sha256'] == vault_client.sha256_file(flow.load_work(work2)['step'])


def test_a_newer_drawing_in_sparkcad_wins_only_over_an_unchanged_one_here(tmp_path, monkeypatch):
    fake = _vault(tmp_path)
    first, work = _click(tmp_path, 'one', fake, monkeypatch)
    ses = _editor(first, work)
    ses.vault_client = fake
    ses.command('save_to_vault', {})
    link = existing.read_link(existing.folders('PRT-0001', '')[0])

    _forget()                                                         # a colleague saves a newer one from their PC
    other, work2 = _click(tmp_path, 'two', fake, monkeypatch)
    ann = _editor(other, work2)
    ann.vault_client = fake
    _note(ann, 'FROM ANN')
    ann.command('save_to_vault', {})
    newer = open(other['drawing'], 'rb').read()

    _forget()                                                         # back here, nothing changed since
    ses._save(first['drawing'])
    existing.remember('PRT-0001', 'urn:plate', **dict(link, path=first['drawing'],
                                                      vault_sha256=vault_client.sha256_file(first['drawing'])))
    got, _w = _click(tmp_path, 'three', fake, monkeypatch)
    assert open(got['drawing'], 'rb').read() == newer

    existing.remember('PRT-0001', 'urn:plate', vault_sha256='an older one')     # both changed: never thrown away
    mine = _editor(got, _w)
    _note(mine, 'MINE')
    mine.command('save')
    kept, work4 = _click(tmp_path, 'four', fake, monkeypatch)
    ses = _editor(kept, work4)
    assert 'MINE' in _texts(ses.doc)
    assert any('another version of this drawing (saved by Ann)' in f for f in flow.flags(flow.load_work(work4)))


def test_open_from_vault_beside_the_open_design_uses_that_model(tmp_path, monkeypatch):
    """BACKLOG 2026-12-12: the BOM followed Fusion while the STEP was the vault's older copy, and Save sent both."""
    fake = _vault(tmp_path)
    first, work = _click(tmp_path, 'one', fake, monkeypatch)
    ses = _editor(first, work)
    ses.vault_client = fake
    ses.command('save_to_vault', {})
    second, work2 = _click(tmp_path, 'two', fake, monkeypatch, hole_x=60, stamp='2')
    ses = _editor(second, work2)
    ses.vault_client = fake
    monkeypatch.setattr(ses, '_start_model', lambda: None)
    ses.command('open_from_vault', {'part_number': 'PRT-0001'})
    assert ses.step == flow.load_work(work2)['step'] and ses.model_changed()
    with pytest.raises(ValueError, match='Rebuild'):
        ses.command('save_to_vault', {})


def test_a_drawing_of_another_design_never_goes_out_with_this_model(tmp_path, monkeypatch):
    other, _w = _click(tmp_path, 'other', number='PRT-0002', design='urn:other')
    first, work = _click(tmp_path, 'one')
    ses = _editor(first, work)
    monkeypatch.setattr(ses, '_start_model', lambda: None)
    ses.command('open', {'path': other['drawing']})
    assert ses.step is None and ses.vault_panel() is None
    with pytest.raises(ValueError, match='click Rebuild'):
        ses.command('save_to_vault', {})
    ses.command('open', {'path': first['drawing']})
    assert ses.step == flow.load_work(work)['step']


# ---- the drawing is still open in an editor ----
def test_the_open_editor_takes_the_new_read_and_keeps_unsaved_work(tmp_path, monkeypatch):
    from drawing_editor import server, window
    first, work = _click(tmp_path, 'one')
    ses = _editor(first, work)
    monkeypatch.setattr(ses, '_start_model', lambda: None)
    httpd = server.make_server(ses, 0, token='secret')
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    pages = []
    monkeypatch.setattr(window, 'open_page', pages.append)
    try:
        port = httpd.server_address[1]
        ses._remember(editor={'port': port, 'token': 'secret'})
        _note(ses, 'NOT SAVED YET')
        second, work2 = _click(tmp_path, 'two', hole_x=60, stamp='2')
        assert second['editor'] is None and pages == ['http://127.0.0.1:%d/' % port]
        assert 'NOT SAVED YET' in _texts(ses.doc) and ses.dirty and ses.can_undo()
        assert ses.model_changed() and ses.step == flow.load_work(work2)['step']

        body = json.dumps({'token': 'guess', 'drawing': first['drawing'], 'folder': work}).encode()
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d/api/new-read' % port, body))
        assert e.value.code == 403 and ses.step == flow.load_work(work2)['step']
    finally:
        httpd.shutdown()
        httpd.server_close()
    ses.command('save')
    third, _w = _click(tmp_path, 'three')                             # that editor is closed: a new one opens the file
    assert third['editor'] is not None and third['drawing'] == first['drawing']


def _alive(port):
    page = urllib.request.urlopen('http://127.0.0.1:%d/api/alive' % port, timeout=5)
    assert page.readline() == b': open\n' and page.readline() == b'\n'
    return page


def _next(page):
    """The next thing the server tells this page."""
    for line in page:
        if line.startswith(b'data: '):
            return line[6:].strip().decode()


@pytest.mark.parametrize('own', [True, False])
def test_a_second_click_never_leaves_two_windows_of_one_drawing(tmp_path, monkeypatch, own):
    """ADR-276: the own window comes forward and reads the drawing anew. In a browser a new page opens and the older one
    is told to close (ADR-259)."""
    from drawing_editor import server, window
    first, work = _click(tmp_path, 'one')
    ses = _editor(first, work)
    monkeypatch.setattr(ses, '_start_model', lambda: None)
    httpd = server.make_server(ses, 0, token='secret')
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port, pages = httpd.server_address[1], []
    monkeypatch.setattr(window, 'open_page', pages.append)
    monkeypatch.setattr(window, 'own', lambda: own)
    try:
        ses._remember(editor={'port': port, 'token': 'secret'})
        _note(ses, 'NOT SAVED YET')
        old = _alive(port)
        _click(tmp_path, 'two', hole_x=60, stamp='2')
        assert _next(old) == 'read' and pages == ['http://127.0.0.1:%d/' % port]
        assert 'NOT SAVED YET' in _texts(ses.doc) and ses.dirty
        new = _alive(port)              # in the own window: only a reload
        assert httpd.page.moved == (0 if own else 1)
        if not own:
            assert _next(old) == 'moved'
            third = _alive(port)        # a page opened by hand takes nothing over
            assert httpd.page.moved == 1
            third.close()
        new.close()
        body = json.dumps({'token': 'guess'}).encode()
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d/api/show' % port, body))
        assert e.value.code == 403
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_model_panel_never_reuses_lines_of_the_old_model(tmp_path):
    first, work = _click(tmp_path, 'one')
    ses = _editor(first, work)
    names = ['front', 'top']
    ses.command('save')
    _note(ses)
    ses.command('save')
    assert set(ses.panel._reuse(ses.doc, names, ses.panel.wanted_display(ses.doc))) == set(names)
    second, work2 = _click(tmp_path, 'two', hole_x=60, stamp='2')
    ses = _editor(second, work2)
    assert ses.panel._reuse(ses.doc, names, ses.panel.wanted_display(ses.doc)) == {}
