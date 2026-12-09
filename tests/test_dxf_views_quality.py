"""DXF content picked at export (ADR-077): the full sheet, or the cut outline at true 1:1 size for laser, plasma
and router tables (ADR-116: one closed-contour DXF, <part number>_<rev>.dxf). And the drawing-wide View quality: the
default quality of every new view (ADR-077)."""
import os

import pytest

from sheet2d.commands import execute


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


@pytest.fixture(scope='module')
def plate_step(tmp_path_factory):
    """An 80 x 30 x 6 mm plate, away from the model origin, as a STEP file."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Pnt
    step = tmp_path_factory.mktemp('plate') / 'plate.step'
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(gp_Pnt(15.0, -40.0, 7.0), 80.0, 30.0, 6.0).Shape(), STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def _plate_sheet(step, key):
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry
    clear_view_geometry(key + ':')
    doc, _report = build_step_sheet(step, 'PLATE', key=key, mode='quick', sheet_scale='1:2')
    return doc


# ---- a small R12 DXF reader for the checks ----

def _entities(path):
    raw = open(path, encoding='ascii').read().split('\n')
    pairs = [(int(raw[i]), raw[i + 1]) for i in range(0, len(raw) - 1, 2)]
    ents, cur, inside = [], None, False
    for code, value in pairs:
        if code == 2 and value == 'ENTITIES':
            inside = True
            continue
        if not inside:
            continue
        if code == 0:
            if value == 'ENDSEC':
                break
            cur = {'type': value, 'layer': None, 'g': {}}
            ents.append(cur)
        elif code == 8:
            cur['layer'] = value
        else:
            cur['g'].setdefault(code, []).append(float(value) if code in (10, 20, 11, 21, 40, 50, 51) else value)
    return ents


def _bbox(ents):
    xs, ys = [], []
    for e in ents:
        g = e['g']
        if e['type'] in ('POLYLINE', 'SEQEND'):
            continue  # a POLYLINE's own 10/20 is a dummy point; its VERTEX entities carry the points
        if e['type'] in ('CIRCLE', 'ARC'):
            r = g[40][0]
            xs += [g[10][0] - r, g[10][0] + r]
            ys += [g[20][0] - r, g[20][0] + r]
            continue
        for cx, cy in ((10, 20), (11, 21)):
            xs += g.get(cx, [])
            ys += g.get(cy, [])
    return min(xs), min(ys), max(xs), max(ys)


# ---- the cut outline, true size (ADR-116) ----

def _loose_ends(path, tol=0.01):
    import sys
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import dxf_check
    return dxf_check.check(path, tol)


def _named(doc, pn='PRT-0042', rev='B'):
    doc['properties'].update({'pn': pn, 'rev': rev})
    return doc


def test_cut_dxf_is_one_closed_outline_named_pn_rev_at_true_size(tmp_path, plate_step):
    from drawing_editor import exports
    doc = _named(_plate_sheet(plate_step, 'dxv'))  # sheet scale 1:2: the sheet shows the plate at half size
    out = exports.export_dxf(doc, str(tmp_path / 'p.dxf'), content='views')
    assert out['content'] == 'views' and out['view'] == 'TOP'   # the face seen through the 6 mm thickness
    assert [os.path.basename(p) for p in out['paths']] == ['PRT-0042_B.dxf']   # one file, not one per view
    ents = _entities(out['paths'][0])
    assert {e['layer'] for e in ents} == {'CUT'}
    assert not [e for e in ents if e['type'] in ('TEXT', 'SOLID', 'LINE', 'ARC')]
    x0, y0, x1, y1 = _bbox(ents)
    assert abs(x0) < 1e-6 and abs(y0) < 1e-6  # the part sits on the origin
    # The model is 80 x 30 x 6 mm; the DXF is that size, not the sheet's half size.
    assert (round(x1 - x0, 3), round(y1 - y0, 3)) == (80.0, 30.0)
    check = _loose_ends(out['paths'][0])
    assert check['loose_ends'] == 0 and check['closed_contours'] == 1
    text = open(out['paths'][0], encoding='ascii').read()
    assert '$INSUNITS\n 70\n4\n' in text  # millimetres


def test_cut_dxf_name_follows_part_number_and_rev():
    from drawing_editor.exports import cut_file_name
    assert cut_file_name({'properties': {'pn': 'PRT-0022', 'rev': 'A'}}, 'x.dxf') == 'PRT-0022_A.dxf'
    assert cut_file_name({'properties': {'pn': 'PRT-0022', 'rev': ''}}, 'x.dxf') == 'PRT-0022.dxf'   # before approval
    assert cut_file_name({'properties': {'pn': '', 'rev': 'A'}}, 'x.dxf') == 'x.dxf'                # no number yet


def test_cut_dxf_writes_each_contour_as_one_closed_polyline_with_true_arcs(tmp_path):
    import math
    from drawing_editor import exports
    from sheet2d.viewsheet import clear_view_geometry, register_view_geometry
    clear_view_geometry('dxa:')
    half = math.tan(math.pi / 4.0)          # a half turn: bulge tan(180 deg / 4) = 1
    register_view_geometry('dxa:top', {'name': 'top', 'extent': (0, 40, 0, 20), 'lines': [
        {'kind': 'poly', 'pts': [(0, 0), (40, 0)], 'style': 'vis'}], 'cut': {'thickness': 3.0, 'open': 0, 'loops': [
            {'kind': 'loop', 'pts': [(0, 0), (40, 0), (40, 20), (0, 20)], 'bulge': [0, 0, 0, 0], 'closed': True},
            {'kind': 'circle', 'c': (10, 10), 'r': 4.0},
            # an obround slot: two straight sides, two half-round ends
            {'kind': 'loop', 'pts': [(20, 8), (30, 8), (30, 12), (20, 12)], 'bulge': [0, half, 0, half],
             'closed': True}]}})
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'set_sheet_scale', sheet='s1', scale='2:1')
    doc, _ = _go(doc, 'place_view', id='v1', sheet='s1', x=100, y=100, w=100, h=60, geom='dxa:top', label='TOP')
    out = exports.export_dxf(doc, str(tmp_path / 'c.dxf'), content='views')
    path = out['paths'][0]
    ents = _entities(path)
    circles = [e for e in ents if e['type'] == 'CIRCLE']
    assert len(circles) == 1 and circles[0]['g'][40] == [4.0]
    assert (circles[0]['g'][10], circles[0]['g'][20]) == ([10.0], [10.0])
    polys = [e for e in ents if e['type'] == 'POLYLINE']
    assert len(polys) == 2 and all(e['g'][70] == ['1'] for e in polys)   # closed
    text = open(path, encoding='ascii').read()
    assert text.count(' 42\n1.000000000\n') == 2                         # the slot's two round ends
    check = _loose_ends(path)
    assert check['loose_ends'] == 0 and check['closed_contours'] == 3 and check['arcs'] == 2


def test_cut_dxf_needs_a_cut_outline_and_a_known_content(tmp_path):
    from drawing_editor import exports
    from sheet2d.viewsheet import clear_view_geometry, register_view_geometry
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'place_view', id='v1', sheet='s1', x=100, y=100, w=40, h=40)
    with pytest.raises(ValueError, match='no cut outline'):
        exports.export_dxf(doc, str(tmp_path / 'n.dxf'), content='views')
    with pytest.raises(ValueError, match='sheet, views'):
        exports.export_dxf(doc, str(tmp_path / 'n.dxf'), content='parts')
    clear_view_geometry('dxo:')
    register_view_geometry('dxo:top', {'name': 'top', 'extent': (0, 1, 0, 1), 'lines': [], 'cut': {
        'thickness': 1.0, 'open': 2, 'loops': [{'kind': 'circle', 'c': (0, 0), 'r': 1.0}]}})
    doc, _ = _go(doc, 'place_view', id='v2', sheet='s1', x=10, y=10, w=40, h=40, geom='dxo:top', label='TOP')
    with pytest.raises(ValueError, match='2 open piece'):
        exports.export_dxf(doc, str(tmp_path / 'n.dxf'), content='views')


def test_full_sheet_dxf_still_has_the_frame_title_block_and_text(tmp_path, plate_step):
    from drawing_editor import exports
    doc = _plate_sheet(plate_step, 'dxs')
    out = exports.export_dxf(doc, str(tmp_path / 's.dxf'))
    assert out['content'] == 'sheet' and len(out['paths']) == 1
    ents = _entities(out['paths'][0])
    layers = {e['layer'] for e in ents}
    assert {'BORDER', 'TITLE', 'VISIBLE'} <= layers
    assert [e for e in ents if e['type'] == 'TEXT']


def _jig_plate(path):
    """A 60 x 40 x 5 plate: a hole, a half-round notch in the edge (an arc that turns the other way), and a blind
    2 mm pocket from the top that a laser must not cut."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    shape = BRepPrimAPI_MakeBox(60.0, 40.0, 5.0).Shape()
    for x, y, r in ((20.0, 20.0, 4.0), (60.0, 30.0, 5.0)):
        tool = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, -1.0), gp_Dir(0.0, 0.0, 1.0)), r, 7.0).Shape()
        shape = BRepAlgoAPI_Cut(shape, tool).Shape()
    shape = BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeBox(gp_Pnt(35.0, 5.0, 3.0), 10.0, 10.0, 3.0).Shape()).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(path)) == 1
    return str(path)


def test_cut_dxf_of_an_exact_step_is_closed_and_leaves_blind_pockets_uncut(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from drawing_editor import docio, exports
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry
    step = _jig_plate(tmp_path / 'plate.step')
    clear_view_geometry('dxp:')
    doc, _report = build_step_sheet(step, 'PLATE', key='dxp', mode='exact', sheet_scale='1:2')
    doc = _named(doc, rev='A')
    out = exports.export_dxf(doc, str(tmp_path / 'pl.dxf'), content='views')
    assert [os.path.basename(p) for p in out['paths']] == ['PRT-0042_A.dxf']
    ents = _entities(out['paths'][0])
    x0, y0, x1, y1 = _bbox(ents)
    assert (round(x1 - x0, 2), round(y1 - y0, 2)) == (60.0, 40.0)
    holes = [e for e in ents if e['type'] == 'CIRCLE']
    assert len(holes) == 1 and abs(holes[0]['g'][40][0] - 4.0) < 1e-6
    assert abs(holes[0]['g'][10][0] - 20.0) < 1e-6 and abs(holes[0]['g'][20][0] - 20.0) < 1e-6
    check = _loose_ends(out['paths'][0])
    # the outline (with its notch) and the hole; the blind pocket is not a contour
    assert check['loose_ends'] == 0 and check['closed_contours'] == 2 and check['arcs'] == 1
    # The drawing file keeps the cut outline, so the release re-export (no STEP, engine_cli) writes the same file.
    saved = str(tmp_path / 'PRT-0042.srdrawing')
    docio.save(doc, saved)
    clear_view_geometry('dxp:')
    opened = docio.open_file(saved)['document']
    os.makedirs(str(tmp_path / 'again'))
    again = exports.export_dxf(opened, str(tmp_path / 'again' / 'x.dxf'), content='views')
    assert open(again['paths'][0]).read() == open(out['paths'][0]).read()


# ---- picked at export: the editor and Save to vault ----

def test_dxf_content_default_follows_the_part_type():
    from srdp_lifecycle import package
    for ptype in ('plate', 'laser', 'plasma', 'router'):        # older picks read as sparkCAD's laser / router
        assert package.default_dxf_content(ptype) == 'views'
    for ptype in ('laser', 'plate'):
        assert 'drawing_dxf' in package.default_outputs(ptype)
    for ptype in ('machined', 'printed', 'print_fff', 'print_mjf', 'tube_laser', 'assembly', 'other', None):
        assert package.default_dxf_content(ptype) == 'sheet'


def test_editor_offers_both_dxf_contents_and_exports_the_one_picked(tmp_path, plate_step):
    from drawing_editor.session import Session
    ses = Session(_plate_sheet(plate_step, 'dxe'), path=str(tmp_path / 'e.srdrawing'))
    dxf = ses.scene()['dxf']
    assert dxf['default'] == 'sheet'
    assert [c[0] for c in dxf['choices']] == ['sheet', 'views']
    out = ses.command('export_dxf', {'content': 'views'})
    assert [os.path.basename(p) for p in out['paths']] == ['e.dxf'] and out['view'] == 'TOP'
    assert ses.exports['dxf'] == out['paths'][0]
    out = ses.command('export_dxf', {})
    assert [os.path.basename(p) for p in out['paths']] == ['e.dxf']


def test_save_to_vault_sends_the_one_cut_dxf(tmp_path, monkeypatch, plate_step):
    from drawing_editor.session import Session
    from srdp_lifecycle import flow
    seen = {}

    def fake_save(work, files, wanted, attachments, out_root, client, part_type=None):
        seen['files'] = files
        return {'folder': out_root, 'message': 'ok', 'upload': None}
    monkeypatch.setattr(flow, 'save_to_vault', fake_save)
    monkeypatch.setattr(Session, '_vault', lambda self, a: None)
    ses = Session(_plate_sheet(plate_step, 'dxw'), path=str(tmp_path / 'w.srdrawing'), work={'folder': str(tmp_path)})
    ses.command('save_to_vault', {'wanted': ['drawing_pdf', 'drawing_dxf'], 'dxf_content': 'views'})
    assert [os.path.basename(p) for p in seen['files']['drawing_dxf']] == ['w.dxf']
    assert open(seen['files']['drawing_dxf'][0], encoding='ascii').read().count('POLYLINE') == 1
    ses.command('save_to_vault', {'wanted': ['drawing_pdf', 'drawing_dxf'], 'dxf_content': 'sheet'})
    assert [os.path.basename(p) for p in seen['files']['drawing_dxf']] == ['w.dxf']


def test_package_takes_several_files_for_one_role(tmp_path):
    from srdp_lifecycle import handover, package
    src = tmp_path / 'src'
    src.mkdir()
    step = src / 'model.step'
    step.write_text("ISO-10303-21;\nHEADER;\nFILE_SCHEMA (('AP242_X'));\nENDSEC;\n", encoding='ascii')
    item = dict(id='r', name='Plate', part_number='PRT-0001', description='Plate', material='Al',
                material_soft=False, is_root=True, has_children=False, source_override='', kind_override='PRT')
    h = handover.build(item, str(step))
    pdf = src / 'model.pdf'
    pdf.write_text('%PDF', encoding='ascii')
    dxfs = []
    for name in ('model-FRONT.dxf', 'model-TOP.dxf'):
        (src / name).write_text('0\nEOF', encoding='ascii')
        dxfs.append(str(src / name))
    files = {'step': str(step), 'drawing_pdf': str(pdf), 'drawing_dxf': dxfs}
    folder, rec = package.build_package(str(tmp_path / 'out'), h, files, ['drawing_pdf', 'drawing_dxf'])
    assert sorted(f['name'] for f in rec['files'] if f['role'] == 'drawing_dxf') == ['model-FRONT.dxf', 'model-TOP.dxf']
    assert {'model-FRONT.dxf', 'model-TOP.dxf'} <= set(os.listdir(folder))
    with pytest.raises(package.PackageError, match='drawing_dxf: no file'):
        package.build_package(str(tmp_path / 'o2'), h, dict(files, drawing_dxf=[]), ['drawing_dxf'])


# ---- the drawing-wide View quality is the default for new views ----

def test_drawing_quality_is_the_default_quality_of_a_new_view():
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'place_view', id='v0', sheet='s1', x=10, y=10, w=40, h=40)
    doc, out = _go(doc, 'set_view_preset', preset='draft')
    assert out['preset'] == 'draft'
    doc, _ = _go(doc, 'place_view', id='v1', sheet='s1', x=100, y=100, w=40, h=40)
    doc, _ = _go(doc, 'place_view', id='v2', sheet='s1', x=200, y=100, w=40, h=40, quality='high')
    from sheet2d.engines import display_of
    els = {e['id']: e for e in doc['sheets'][0]['elements']}
    assert display_of(els['v0'])[1] == 'high'   # an existing view keeps its own quality
    assert display_of(els['v1'])[1] == 'draft'  # a new view takes the drawing's quality
    assert display_of(els['v2'])[1] == 'high'   # a view's own quality wins
    doc, _ = _go(doc, 'place_view', id='v1', x=120)  # moving a view is not a new view
    assert display_of(next(e for e in doc['sheets'][0]['elements'] if e['id'] == 'v1'))[1] == 'draft'
    doc, _ = _go(doc, 'set_view_preset', preset='high')
    doc, _ = _go(doc, 'place_view', id='v3', sheet='s1', x=300, y=100, w=40, h=40)
    assert display_of(next(e for e in doc['sheets'][0]['elements'] if e['id'] == 'v3'))[1] == 'high'


def test_view_quality_setting_uses_the_per_view_words_and_reads_old_files():
    from sheet2d.engines import default_quality
    from sheet2d.scene import build_scene
    doc, _ = _go(None, 'add_sheet', id='s1')
    assert default_quality(doc['properties']) == 'high'
    assert build_scene(doc)['views']['preset'] == 'high'
    doc, out = _go(doc, 'set_view_preset', preset='hq')  # the old word for high, in older drawings
    assert out['preset'] == 'high' and doc['properties']['view_preset'] == 'high'
    assert default_quality({'view_preset': 'hq'}) == 'high'
    assert build_scene(doc)['views']['presets'] == [['draft', 'Draft'], ['high', 'High quality']]
    with pytest.raises(ValueError):
        _go(doc, 'set_view_preset', preset='ultra')


def test_editor_new_projected_view_is_drawn_at_the_drawing_quality(tmp_path, plate_step):
    from drawing_editor import links
    from drawing_editor.session import Session
    from sheet2d.engines import display_of
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, view_geometry
    clear_view_geometry('dq2:')
    doc, _report = build_step_sheet(plate_step, 'PLATE', key='dq2')
    ses = Session(doc, step=plate_step)
    ses.command('set_view_preset', {'preset': 'draft'})
    made = ses.command('project_view', {'id': 'v_front', 'side': 'right'})['id']
    _s, child = links.find_view(ses.doc, made)
    assert display_of(child)[1] == 'draft'
    assert view_geometry(child['geom'])['quality'] == 'draft'  # its lines are drawn at draft quality
    assert view_geometry('dq2:right')['quality'] == 'high'     # the old right view keeps its lines
    ses.command('set_view_display', {'id': made, 'quality': 'high'})  # the view's own Quality overrides
    _s, child = links.find_view(ses.doc, made)
    assert display_of(child)[1] == 'high' and view_geometry(child['geom'])['quality'] == 'high'


def test_step_sheet_keeps_a_high_view_in_a_quick_build(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from sheet2d.engines import display_of
    from sheet2d.viewsheet import build_step_sheet
    step = tmp_path / 'b.step'
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(30.0, 20.0, 10.0).Shape(), STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    doc, _report = build_step_sheet(str(step), 'B', key='qk', mode='quick', qualities={'front': 'high'})
    els = {e['id']: e for e in doc['sheets'][0]['elements'] if e.get('type') == 'view'}
    assert display_of(els['v_front'])[1] == 'high' and display_of(els['v_top'])[1] == 'draft'
