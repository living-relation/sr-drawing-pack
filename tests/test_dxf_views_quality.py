"""DXF content picked at export (ADR-077): the full sheet, or the views only at true 1:1 size for laser, plasma
and router tables. And the drawing-wide View quality: the default quality of every new view (ADR-077)."""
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


# ---- views only, true size ----

def test_views_only_dxf_is_the_part_outline_at_true_size_with_no_sheet(tmp_path, plate_step):
    from drawing_editor import exports
    doc = _plate_sheet(plate_step, 'dxv')  # sheet scale 1:2: the sheet shows the plate at half size
    out = exports.export_dxf(doc, str(tmp_path / 'p.dxf'), content='views')
    assert out['content'] == 'views'
    assert [os.path.basename(p) for p in out['paths']] == ['p-FRONT.dxf', 'p-TOP.dxf', 'p-RIGHT.dxf']
    assert out['left_out'] == ['TRIMETRIC']  # a pictorial view is not true size
    sizes = {}
    for path in out['paths']:
        ents = _entities(path)
        assert ents, path
        assert {e['layer'] for e in ents} == {'VISIBLE'}
        assert not [e for e in ents if e['type'] in ('TEXT', 'SOLID')]
        x0, y0, x1, y1 = _bbox(ents)
        assert abs(x0) < 1e-6 and abs(y0) < 1e-6  # the part sits on the origin
        sizes[os.path.basename(path)] = (round(x1 - x0, 1), round(y1 - y0, 1))
    # The model is 80 x 30 x 6 mm; the DXF lines are that size, not the sheet's half size.
    assert sizes == {'p-FRONT.dxf': (80.0, 6.0), 'p-TOP.dxf': (80.0, 30.0), 'p-RIGHT.dxf': (30.0, 6.0)}
    text = open(out['paths'][1], encoding='ascii').read()
    assert '$INSUNITS\n 70\n4\n' in text  # millimetres


def test_full_sheet_dxf_still_has_the_frame_title_block_and_text(tmp_path, plate_step):
    from drawing_editor import exports
    doc = _plate_sheet(plate_step, 'dxs')
    out = exports.export_dxf(doc, str(tmp_path / 's.dxf'))
    assert out['content'] == 'sheet' and len(out['paths']) == 1
    ents = _entities(out['paths'][0])
    layers = {e['layer'] for e in ents}
    assert {'BORDER', 'TITLE', 'VISIBLE'} <= layers
    assert [e for e in ents if e['type'] == 'TEXT']


def test_views_only_writes_true_circles_and_arcs(tmp_path):
    from drawing_editor import exports
    from sheet2d.viewsheet import clear_view_geometry, register_view_geometry
    clear_view_geometry('dxa:')
    register_view_geometry('dxa:top', {'name': 'top', 'extent': (-5, 45, -5, 25), 'lines': [
        {'kind': 'poly', 'pts': [(0, 0), (40, 0), (40, 20), (0, 20)], 'closed': True, 'style': 'vis'},
        {'kind': 'circle', 'c': (10, 10), 'r': 4.0, 'style': 'vis'},
        {'kind': 'arc', 'c': (30, 10), 'r': 3.0, 'a0': 3.0, 'a1': 0.5, 'style': 'vis'},
        # The far edge of a through hole lies right under the near one: cut once, not twice.
        {'kind': 'circle', 'c': (10.0002, 10), 'r': 4.0, 'style': 'vis'},
        {'kind': 'arc', 'c': (30, 10), 'r': 3.0, 'a0': 0.5, 'a1': 3.0, 'style': 'vis'},
        {'kind': 'poly', 'pts': [(40, 20), (40, 0)], 'style': 'vis'},
        {'kind': 'poly', 'pts': [(40, 0), (40, 20)], 'style': 'vis'},
        {'kind': 'poly', 'pts': [(0, 10), (40, 10)], 'style': 'ctr'},
        {'kind': 'poly', 'pts': [(0, 5), (40, 5)], 'style': 'hid'},
        {'kind': 'poly', 'pts': [(0, 15), (40, 15)], 'style': 'thin'},
    ]})
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'set_sheet_scale', sheet='s1', scale='2:1')
    doc, _ = _go(doc, 'place_view', id='v1', sheet='s1', x=100, y=100, w=100, h=60, geom='dxa:top', label='TOP')
    out = exports.export_dxf(doc, str(tmp_path / 'c.dxf'), content='views')
    ents = _entities(out['paths'][0])
    circles = [e for e in ents if e['type'] == 'CIRCLE']
    arcs = [e for e in ents if e['type'] == 'ARC']
    assert len(circles) == 1 and circles[0]['g'][40] == [4.0]
    assert (circles[0]['g'][10], circles[0]['g'][20]) == ([10.0], [10.0])
    assert len(arcs) == 1 and arcs[0]['g'][40] == [3.0]
    # a0 = 3.0 down to a1 = 0.5 rad is the same arc as 0.5 up to 3.0 counter-clockwise (DXF arcs run CCW)
    assert (round(arcs[0]['g'][50][0], 3), round(arcs[0]['g'][51][0], 3)) == (28.648, 171.887)
    # centre, hidden and tangent lines are not part outline: only the 40 x 20 outline, the one edge line (drawn
    # twice, once each way), the circle and the arc are cut
    assert len([e for e in ents if e['type'] in ('POLYLINE', 'LINE')]) == 2
    assert _bbox(ents) == (0.0, 0.0, 40.0, 20.0)


def test_views_only_needs_view_lines_and_a_known_content(tmp_path):
    from drawing_editor import exports
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'place_view', id='v1', sheet='s1', x=100, y=100, w=40, h=40)
    with pytest.raises(ValueError, match='no view'):
        exports.export_dxf(doc, str(tmp_path / 'n.dxf'), content='views')
    with pytest.raises(ValueError, match='sheet, views'):
        exports.export_dxf(doc, str(tmp_path / 'n.dxf'), content='parts')


def test_views_only_dxf_of_an_exact_step_view_has_the_hole_as_a_circle(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from drawing_editor import exports
    from sheet2d.viewsheet import build_step_sheet
    plate = BRepPrimAPI_MakeBox(60.0, 40.0, 5.0).Shape()
    hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20.0, 20.0, -1.0), gp_Dir(0.0, 0.0, 1.0)), 4.0, 7.0).Shape()
    step = tmp_path / 'plate.step'
    writer = STEPControl_Writer()
    writer.Transfer(BRepAlgoAPI_Cut(plate, hole).Shape(), STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    doc, _report = build_step_sheet(str(step), 'PLATE', key='dxp', mode='exact', sheet_scale='1:2')
    out = exports.export_dxf(doc, str(tmp_path / 'pl.dxf'), content='views')
    top = next(p for p in out['paths'] if p.endswith('-TOP.dxf'))
    ents = _entities(top)
    x0, y0, x1, y1 = _bbox(ents)
    assert (round(x1 - x0, 2), round(y1 - y0, 2)) == (60.0, 40.0)
    holes = [e for e in ents if e['type'] == 'CIRCLE']
    assert len(holes) == 1 and abs(holes[0]['g'][40][0] - 4.0) < 1e-3
    assert abs(holes[0]['g'][10][0] - 20.0) < 1e-3 and abs(holes[0]['g'][20][0] - 20.0) < 1e-3


# ---- picked at export: the editor and Save to vault ----

def test_dxf_content_default_follows_the_part_type():
    from srdp_lifecycle import package
    # IAP U5: the shop DXF and NC come from Fusion; the engine's DXF is never the default, only ticked by hand
    for ptype in ('plate', 'laser', 'plasma', 'router'):        # older picks read as sparkCAD's laser / router
        assert package.default_dxf_content(ptype) == 'sheet'
        assert 'drawing_dxf' not in package.default_outputs(ptype)
    for ptype in ('machined', 'printed', 'print_fff', 'print_mjf', 'tube_laser', 'assembly', 'other', None):
        assert package.default_dxf_content(ptype) == 'sheet'


def test_editor_offers_both_dxf_contents_and_exports_the_one_picked(tmp_path, plate_step):
    from drawing_editor.session import Session
    ses = Session(_plate_sheet(plate_step, 'dxe'), path=str(tmp_path / 'e.srdrawing'))
    dxf = ses.scene()['dxf']
    assert dxf['default'] == 'sheet'
    assert [c[0] for c in dxf['choices']] == ['sheet', 'views']
    out = ses.command('export_dxf', {'content': 'views'})
    assert [os.path.basename(p) for p in out['paths']] == ['e-FRONT.dxf', 'e-TOP.dxf', 'e-RIGHT.dxf']
    assert ses.exports['dxf'] == out['paths'][0]
    out = ses.command('export_dxf', {})
    assert [os.path.basename(p) for p in out['paths']] == ['e.dxf']


def test_save_to_vault_sends_every_views_only_dxf(tmp_path, monkeypatch, plate_step):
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
    assert [os.path.basename(p) for p in seen['files']['drawing_dxf']] == ['w-FRONT.dxf', 'w-TOP.dxf', 'w-RIGHT.dxf']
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
