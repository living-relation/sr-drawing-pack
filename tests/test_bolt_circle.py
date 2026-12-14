"""ADR-145 (Daniel f1a 2026-12-14: SOLIDWORKS parity): bolt circle centerline through three or more holes of a view,
kept in model units so it follows the view; plus the editor's right-click menus, bolt circle tool and constant-size
dots."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d.boltcircle import fit_circle  # noqa: E402

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'SRDrawing', 'drawing_editor', 'static')


def test_the_fit_finds_the_circle_through_three_or_more_centres():
    pts = [(10 + 30 * math.cos(a), -5 + 30 * math.sin(a)) for a in (0.3, 1.9, 4.0)]
    u, v, r = fit_circle(pts)
    assert abs(u - 10) < 1e-9 and abs(v + 5) < 1e-9 and abs(r - 30) < 1e-9
    six = [(25 * math.cos(k * math.pi / 3), 25 * math.sin(k * math.pi / 3)) for k in range(6)]
    assert abs(fit_circle(six)[2] - 25) < 1e-9
    with pytest.raises(ValueError):
        fit_circle([(0, 0), (1, 1), (2, 2)])
    with pytest.raises(ValueError):
        fit_circle([(0, 0), (1, 1)])


def flange():
    """A 100 mm disc, 10 thick, with six 8 mm holes on a 70 mm circle and a 30 mm bore."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    s = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 50, 10).Shape()
    holes = [(0, 0, 15.0)] + [(35 * math.cos(k * math.pi / 3), 35 * math.sin(k * math.pi / 3), 4.0) for k in range(6)]
    for x, y, r in holes:
        s = BRepAlgoAPI_Cut(s, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1)), r, 12).Shape()).Shape()
    return s


@needs_screen
def test_a_bolt_circle_runs_through_the_picked_holes_and_follows_its_view(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from drawing_editor.session import Session
    from sheet2d.render import render_sheets
    from sheet2d.model import DrawingDocument
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry
    clear_view_geometry()
    step = str(tmp_path / 'flange.step')
    tp.write_step(step, [(flange(), 'flange')])
    doc, _r = build_step_sheet(step, 'FLANGE', key='bolt', mode='exact', small_pct=0)
    ses = Session(doc, step=step)
    top = next(v for v in ses.command('agent_query', {'what': 'views'})['views'] if v['name'] == 'top')
    rounds = ses.command('agent_query', {'what': 'geometry', 'view': top['id']})['rounds']
    small = [r for r in rounds if r['kind'] == 'circle' and abs(r['dia'] - 8) < 1e-6]
    assert len(small) == 6
    with pytest.raises(ValueError):
        ses.command('place_bolt_circle', {'picks': [{'x': c['x'] + c['r_sheet'], 'y': c['y']} for c in small[:2]]})
    made = ses.command('place_bolt_circle', {'picks': [{'x': c['x'] + c['r_sheet'], 'y': c['y']} for c in small[:4]]})
    assert made['holes'] == 4 and abs(made['dia'] - 70) < 1e-3
    el = next(e for s in ses.doc['sheets'] for e in s['elements'] if e.get('type') == 'bolt_circle')
    assert len(el['holes']) == 4 and abs(el['r'] - 35) < 1e-3

    def chain_circles():
        sh = render_sheets(DrawingDocument.from_dict(ses.doc))[0]
        out = []
        for it in sh.items:
            if it[0] == 'pl' and it[2] == 'ctr' and len(it[1]) > 40:
                xs = [p[0] for p in it[1]]
                ys = [p[1] for p in it[1]]
                out.append(((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(xs) - min(xs)) / 2))
        return out
    (cx, cy, r), = chain_circles()
    scale = small[0]['r_sheet'] / 4.0   # sheet mm per model mm
    assert abs(r - 35 * scale) < 0.05
    ses.command('drag_view', {'id': top['id'], 'dx': 0, 'dy': 12})
    (cx2, cy2, r2), = chain_circles()
    assert abs(cy2 - cy - 12) < 1e-6 and abs(cx2 - cx) < 1e-6 and abs(r2 - r) < 1e-9
    ses.command('undo')
    ses.command('undo')
    assert not chain_circles()


def test_the_page_has_the_bolt_circle_tool_menus_and_screen_size_dots():
    html = open(os.path.join(STATIC, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(STATIC, 'editor.js'), encoding='utf-8').read()
    assert 'id="bolt-circle"' in html and "run('place_bolt_circle'" in js
    assert 'function sheetMenu(' in js and "'Project view above'" in js and "'Delete view'" in js
    assert 'function dotR(' in js and "r: 0.9}" not in js and 'non-scaling-stroke' in html
