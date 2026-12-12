"""Draw exploded views (ADR-123) of a STEP from a planner result and write a PDF: one sheet per variant, each in
every line mode asked. For renders and timing; the editor does the same through its Model views panel.

Usage:
  python dev/exploded_demo.py <model.step> <plan.json> <out.pdf> [variant ...] [--style visible,shaded] [--view trimetric]
      [--lines simple,all]

plan.json is the explode planner's answer for the engine's view copy of the same STEP
(tools/explode_bundle/drawing.ts planDrawing; dev/explode_plan.cjs runs it with Node).
"""
import json
import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ADDIN = os.path.join(_ROOT, 'SRDrawing')
if _ADDIN not in sys.path:
    sys.path.insert(0, _ADDIN)

from sheet2d.commands import execute  # noqa: E402


def _go(doc, command, **args):
    out = execute(doc, command, args)
    return out['document'], out['result']


def fit_scale(extent, w, h):
    from sheet2d.viewsheet import STD_SCALES
    du, dv = extent[1] - extent[0], extent[3] - extent[2]
    for value, label in STD_SCALES:
        if du * value <= w and dv * value <= h:
            return label
    return STD_SCALES[-1][1]


def main(argv):
    args, opts, rest = [], {}, list(argv[1:])
    while rest:
        a = rest.pop(0)
        if a.startswith('--'):
            opts[a] = rest.pop(0) if rest else ''
        else:
            args.append(a)
    if len(args) < 3:
        print(__doc__)
        return 2
    step, plan_path, out = args[0], args[1], args[2]
    styles = (opts.get('--style') or 'visible').split(',')
    view = opts.get('--view', 'trimetric')
    modes = (opts.get('--lines') or 'simple').split(',')
    with open(plan_path, encoding='utf-8') as handle:
        plan = json.load(handle)
    want = args[3:] or [v['id'] for v in plan['variants']]
    from sheet2d.exploded import element_explode
    from sheet2d.viewsheet import CAPTION_ROOM, REGION, refresh_exploded, view_geometry
    from vieweng.xq import _hash
    sha = _hash(step)
    doc = None
    doc, _ = _go(doc, 'set_title', field='title', value=os.path.basename(step).rsplit('.', 1)[0].upper()[:40])
    x0, y0, x1, y1 = REGION
    y0 += CAPTION_ROOM * 2
    placed = []
    for variant in plan['variants']:
        if variant['id'] not in want:
            continue
        for style, mode in [(st, m) for st in styles for m in modes]:
            doc, sheet = _go(doc, 'add_sheet', name='%s (%s lines)' % (variant['label'], mode))
            ex = element_explode(variant, plan['version'], plan['model'], sha)
            vid = 'vx%d' % (len(placed) + 1)
            doc, _ = _go(doc, 'place_view', id=vid, sheet=sheet['id'], kind='exploded', view=view, explode=ex,
                         explode_lines=mode, style=style, x=x0, y=y0, w=x1 - x0, h=y1 - y0, show_label=True)
            placed.append((vid, variant['id'], mode))
    t0 = time.perf_counter()
    done = refresh_exploded(doc, step)
    seconds = time.perf_counter() - t0
    for sheet in doc['sheets']:
        for el in sheet['elements']:
            if el.get('kind') == 'exploded':
                geom = view_geometry(el['geom'])
                if geom is not None:
                    doc, _ = _go(doc, 'set_view_scale', id=el['id'], scale=fit_scale(geom['extent'], x1 - x0, y1 - y0))
    res = execute(doc, 'export_pdf', {'path': out})['result']
    print(json.dumps({'views': done, 'seconds': round(seconds, 1), 'pdf': res['path'], 'pages': res['pages'],
                      'warnings': res['warnings'][:5]}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
