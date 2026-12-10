"""ADR-114 proof renders: small-part cutoff 1/2/4 %, thread symbol vs real threads in detail views, parent change ->
detail redraw, forced failure -> blank + "Out of date". Research, not the app.

Usage:
  python thread_proof.py <out_dir>                       # built-in M6 screw + tapped block (no vendor files)
  python thread_proof.py <out_dir> --step <model.step>   # cutoff sheets of a real model (FH-200, AOI, RTR V2)
        [--pcts 1,2,4]
Writes PDFs (and PNGs when pdftoppm is on PATH) and <out_dir>/thread_proof.json with every timing.
Run with a screen (xvfb-run -a on Linux). SRDP_CACHE may point at a scratch cache.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'SRDrawing'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))

from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.render import export_pdf, render_sheets  # noqa: E402
from sheet2d.viewsheet import build_step_sheet, mark_view_stale, refresh_sections, refresh_views  # noqa: E402


def _png(pdf):
    if shutil.which('pdftoppm'):
        subprocess.run(['pdftoppm', '-png', '-r', '150', '-singlefile', pdf, pdf[:-4]], check=False)


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def _save(doc, out, name):
    path = os.path.join(out, name + '.pdf')
    export_pdf(DrawingDocument.from_dict(doc), path)
    _png(path)
    return path


def _frame(doc, vid):
    for sheet in doc['sheets']:
        for el in sheet.get('elements') or []:
            if el.get('id') == vid:
                return el
    raise KeyError(vid)


def _point_on_sheet(doc, vid, u, v):
    """Sheet mm of model point (u, v) in view vid (the same mapping render.py uses)."""
    from sheet2d.annotate import scale_value
    from sheet2d.model import sheet_scale
    from sheet2d.viewsheet import view_geometry
    el = _frame(doc, vid)
    geom = view_geometry(el['geom'])
    s = scale_value(el.get('scale') or sheet_scale(DrawingDocument.from_dict(doc), doc['sheets'][0]))
    u0, u1, v0, v1 = geom['extent']
    return (float(el['x']) + float(el['w']) / 2 + (u - (u0 + u1) / 2) * s,
            float(el['y']) + float(el['h']) / 2 + (v - (v0 + v1) / 2) * s), s


def _time_render(doc, n=3):
    best = None
    for _ in range(n):
        t0 = time.perf_counter()
        render_sheets(DrawingDocument.from_dict(doc))
        dt = time.perf_counter() - t0
        best = dt if best is None else min(best, dt)
    return round(best, 4)


def threads(out, log):
    import thread_parts as tp
    step = os.path.join(out, 'm6_screw_and_tapped_block.step')
    tp.write_step(step, [(tp.moved(tp.screw(), 40, 25), 'M6 screw'), (tp.tapped_block(), 'tapped block')])
    t0 = time.perf_counter()
    doc, report = build_step_sheet(step, 'THREAD PROOF', key='proof', mode='exact', sheet_scale='1:1',
                                   small_pct=0)
    log['threads_sheet_s'] = round(time.perf_counter() - t0, 3)
    log['views'] = report['views']
    from sheet2d.viewsheet import view_geometry
    log['thread_symbol_s_per_view'] = {v['name']: v.get('thread_s') for v in report['views']}
    front = view_geometry(_frame(doc, 'v_front')['geom'])
    screw = [t for t in front['threads'] if not t['internal']][0]
    # The screw: a detail view of the front view. The tapped hole is hidden inside the block, so it gets a
    # section (Dan, 2026-12-09): Section A-A cut on the top view through the hole's axis (ADR-117).
    mid = ((screw['p0'][0] + screw['p1'][0]) / 2, (screw['p0'][1] + screw['p1'][1]) / 2)
    (cx, cy), s = _point_on_sheet(doc, 'v_front', *mid)
    doc, _ = _go(doc, 'add_detail_view', id='v_det_screw', sheet='s1', parent='v_front', letter='B',
                 x=150, y=200, w=72, h=72, cx=cx, cy=cy, r=7.0 * s, scale_mode='custom', scale='5:1')
    (hx, hy), _s = _point_on_sheet(doc, 'v_top', 0.0, 0.0)
    doc, _ = _go(doc, 'place_view', id='v_sec_hole', sheet='s1', kind='section', parent='v_top', letter='A',
                 x=250, y=125, w=124, h=70, scale='2:1', cut=[[hx - 22, hy], [hx + 22, hy]], flip=True)
    t0 = time.perf_counter()
    refresh_sections(doc, step)
    log['section_cut_s'] = round(time.perf_counter() - t0, 3)
    log['render_real_threads_off_s'] = _time_render(doc)
    _save(doc, out, '1_threads_off')
    doc, _ = _go(doc, 'add_detail_view', id='v_det_screw', real_threads=True)
    doc, _ = _go(doc, 'place_view', id='v_sec_hole', real_threads=True)
    t0 = time.perf_counter()
    refresh_sections(doc, step)
    log['section_cut_real_threads_s'] = round(time.perf_counter() - t0, 3)
    log['render_real_threads_on_s'] = _time_render(doc)
    _save(doc, out, '2_threads_on')
    # Parent change -> the detail redraws from the parent's new lines.
    doc, _ = _go(doc, 'set_view_style', id='v_front', tangent='hidden')
    _save(doc, out, '3_parent_changed_pending')  # blank + Out of date until the redraw
    t0 = time.perf_counter()
    refresh_views(doc, step)  # the parent first, then the section cut again from it
    log['parent_redraw_s'] = round(time.perf_counter() - t0, 3)
    _save(doc, out, '4_parent_redrawn')
    # Forced failure: the parent's redraw fails -> the detail stays blank with the warning.
    mark_view_stale(_frame(doc, 'v_front')['geom'], 'forced failure')
    mark_view_stale(_frame(doc, 'v_top')['geom'], 'forced failure')
    _save(doc, out, '5_forced_failure')
    return doc


def cutoffs(step, out, log, pcts):
    log['cutoffs'] = {}
    base = os.path.splitext(os.path.basename(step))[0]
    for pct in pcts:
        t0 = time.perf_counter()
        doc, report = build_step_sheet(step, base.upper(), key='cut%s' % pct, mode='exact', small_pct=pct)
        log['cutoffs'][str(pct)] = {'seconds': round(time.perf_counter() - t0, 3),
                                    'lines': sum(v['lines'] for v in report['views']),
                                    'per_view_s': {v['name']: v['seconds'] for v in report['views']}}
        _save(doc, out, '%s_cutoff_%spct' % (base, str(pct).replace('.', 'p')))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('out')
    parser.add_argument('--step')
    parser.add_argument('--pcts', default='1,2,4')
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    log = {}
    if args.step:
        cutoffs(args.step, args.out, log, [float(p) for p in args.pcts.split(',')])
    else:
        threads(args.out, log)
    path = os.path.join(args.out, 'thread_proof.json')
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(log, handle, indent=2)
    print(json.dumps(log, indent=2))


if __name__ == '__main__':
    main()
