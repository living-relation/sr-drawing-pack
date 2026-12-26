"""Agent helpers (ADR-144, Daniel f1a 2026-12-14): four editor commands an AI agent (or a script) drives the drawing
editor with, through the same session, sign-in and undo as the engineer's mouse.

- `agent_apply`: a batch of editor commands, run in order as ONE undo step; `dry_run` runs them and puts the drawing
  back. The first failing command stops the batch and nothing of it is kept.
- `agent_query`: what is on the sheet, as plain JSON with stable ids: views, a view's edges, circles and corners,
  the model's holes, notes, dimensions and free space (empty rectangles inside the border).
- `agent_render`: a PNG of a sheet (matplotlib, which the editor's Python already has), for an agent to look at.
- `agent_check`: the drawing checks the PDF export runs, the model-link checks (ADR-135) and layout rules: views and
  notes overlapping each other or the title block, anything off the sheet.

Ids are made from the geometry itself (view id + kind + rounded model coordinates), so the same model gives the same
ids after a redraw, and an id can be handed back to `agent_query` or used for the x, y of any editor command.
"""
import base64
import copy
import io
import math

from sheet2d.model import layout_bom
from sheet2d.viewsheet import register_view_geometry

from . import links

AGENT_COMMANDS = ('agent_apply', 'agent_query', 'agent_render', 'agent_check')
AGENT_READS = ('agent_query', 'agent_render', 'agent_check')
MAX_BATCH = 200
NOT_IN_A_BATCH = ('undo', 'redo', 'save', 'save_as', 'open', 'load', 'save_to_vault', 'open_from_vault', 'sign_in', 'sign_out',
                  'export_pdf', 'accept_limit', 'words_mean', 'rebuild') + AGENT_COMMANDS


# The session's own commands an agent may batch, with what they take (the engine's command docs cover the rest of
# ENGINE_EDITS and READ_ONLY). A test checks every name here is one the session runs.
SESSION_DOCS = {
    'drag_view': 'Move a view by dx, dy (mm); views linked to it follow their alignment. Args: id, dx, dy.',
    'delete_view': 'Delete a view. Args: id.',
    'move_items': 'Move views, notes, balloons and marks together. Args: ids, dx, dy (mm).',
    'delete_items': 'Delete several things in one step. Args: ids.',
    'line_up': 'Line up with the first id, or spread three or more evenly. Args: ids, how (left, center, right, top, '
               'middle, bottom, spread_h, spread_v).',
    'views_to_sheet': 'Move views, with what is tied to them, to another sheet and show it. Args: ids, sheet.',
    'break_link': 'Make a projected or section view independent of its parent (place, scale, display). Args: id.',
    'project_view': 'Project a new view off a view. Args: id, side (left, right, above, below).',
    'place_model_view': 'Place a standard or named model view (needs the Model views panel ready). Args: view, x, y (leave x and y out for a free place).',
    'add_section_view': 'Section view from a cut line drawn on a parent view (ADR-140). Args: parent, cut [[x, y], ...] '
                        '(sheet mm, 2+ points), x, y, flip, letter, mark.',
    'set_section': 'Change a section view: cut, flip, letter, mark. Args: id and the fields.',
    'set_real_threads': 'Show real threads on a detail or section view. Args: id, on.',
    'set_sheet_scale': 'Sheet scale. Args: scale (e.g. "1:2"), sheet.',
    'set_view_scale': 'A view\'s scale, or null for the sheet scale; views that follow it take it too. Args: id, scale.',
    'add_sheet': 'Add a sheet and show it.',
    'remove_sheet': 'Remove a sheet. Args: sheet.',
    'set_sheet': 'Show another sheet. Args: sheet.',
    'select_view': 'Select a view (or none). Args: id.',
    'update_views': 'Redraw every view whose model changed.',
    'balloon_part': 'Balloon the part under a sheet point on a view (ADR-131). Args: view, x, y.',
    'set_explode_direction': 'Turn an exploded view to another direction. Args: id, view.',
    'set_explode_lines': 'Explode line style on an exploded view. Args: id, lines (none, simple, smart).',
}


# ---- apply ----
def apply(ses, a):
    """Run `commands` ([{name, args}, ...]) in order as one undo step. Returns each command's result; with dry_run
    the drawing is put back afterwards (the results show what would happen)."""
    cmds = a.get('commands')
    if not isinstance(cmds, list) or not cmds:
        raise ValueError('commands: a list of {name, args}')
    if len(cmds) > MAX_BATCH:
        raise ValueError('at most %d commands in one batch' % MAX_BATCH)
    for i, c in enumerate(cmds):
        if not isinstance(c, dict) or not isinstance(c.get('name'), str):
            raise ValueError('command %d: {name, args}' % (i + 1))
        if c['name'] in NOT_IN_A_BATCH:
            raise ValueError('command %d: %s cannot run inside a batch' % (i + 1, c['name']))
    mark = len(ses.undo_stack)
    start = (ses.doc, ses.sheet_id, ses.selected_view, ses.dirty, ses.source)
    results = []
    ses.in_batch = True
    try:
        try:
            for i, c in enumerate(cmds):
                try:
                    results.append({'name': c['name'], 'result': ses.command(c['name'], dict(c.get('args') or {}))})
                except ValueError as exc:
                    raise ValueError('command %d (%s): %s' % (i + 1, c['name'], exc))
        except Exception:
            _back_to(ses, mark, start)
            raise
        changed = len(ses.undo_stack) > mark
        if a.get('dry_run'):
            _back_to(ses, mark, start)
            return {'dry_run': True, 'results': results, 'would_change': changed}
        one_step(ses, mark)
    finally:
        ses.in_batch = False
    ses.trim_undo()
    return {'dry_run': False, 'results': results, 'changed': changed}


def _back_to(ses, mark, start):
    """Put the drawing back as it was before the batch: each kept view's lines too."""
    while len(ses.undo_stack) > mark:
        ses.doc = ses.undo_stack.pop()
        ses.from_undo.pop()
        for key, geom in (ses.geom_undo.pop() or {}).items():
            if geom is not None:
                register_view_geometry(key, geom)
    ses.doc, ses.sheet_id, ses.selected_view, ses.dirty, ses.source = start


def one_step(ses, mark):
    """The batch's edits become one undo step: the drawing before the batch, and for each view's lines the oldest
    copy the batch kept."""
    n = len(ses.undo_stack) - mark
    if n <= 1:
        return
    merged = {}
    for kept in ses.geom_undo[mark:]:
        for key, geom in (kept or {}).items():
            merged.setdefault(key, geom)
    first, made_from = ses.undo_stack[mark], ses.from_undo[mark]
    for stack in (ses.undo_stack, ses.geom_undo, ses.from_undo):
        del stack[mark:]
    ses.undo_stack.append(first)
    ses.geom_undo.append(merged or None)
    ses.from_undo.append(made_from)


# ---- query ----
def _r(v, nd=3):
    return round(float(v), nd) + 0.0


def _xy(x, y):
    """A sheet point the way editor commands take it (smart_dimension picks, at)."""
    return {'x': _r(x), 'y': _r(y)}


def _views(ses):
    out = []
    for f in ses.scene().get('frames') or []:
        out.append({k: f.get(k) for k in ('id', 'name', 'label', 'kind', 'x', 'y', 'w', 'h', 'scale', 'direction',
                                         'link', 'section') if f.get(k) is not None})
    return out


def _place(ses, vid):
    from sheet2d.anchors import view_place
    from sheet2d.model import DrawingDocument
    doc = DrawingDocument.from_dict(ses.doc)
    sheet, el = links.find_view(ses.doc, vid)
    place = view_place(doc, sheet, el)
    if place is None or place.get('geom') is None:
        raise ValueError('view %s has no lines yet' % vid)
    return place


def _geometry(ses, vid, limit):
    """A view's snap targets with stable ids: corners and centres, circles and arcs, straight edges. Sheet mm (x, y)
    to use in any editor command; u, v, r, length are true model size in mm (the drawing may show inches)."""
    from sheet2d.anchors import snap_index, to_sheet
    place = _place(ses, vid)
    idx = snap_index(place['geom'])
    pts, rounds, edges = [], [], []
    for u, v, kind, _info in idx.points:
        x, y = to_sheet(place, u, v)
        pts.append({'id': '%s/p/%s,%s' % (vid, _r(u), _r(v)), 'kind': kind, 'u': _r(u), 'v': _r(v),
                    'x': _r(x), 'y': _r(y)})
    for rd in idx.rounds:
        c = rd.get('c') or (0, 0)
        r = rd.get('r') or rd.get('rx') or 0.0
        x, y = to_sheet(place, c[0], c[1])
        item = {'id': '%s/%s/%s,%s,%s' % (vid, rd.get('kind', 'circle')[0], _r(c[0]), _r(c[1]), _r(r)),
                'kind': rd.get('kind', 'circle'), 'u': _r(c[0]), 'v': _r(c[1]), 'r': _r(r), 'dia': _r(2 * r),
                'x': _r(x), 'y': _r(y), 'r_sheet': _r(r * place['s'])}
        if rd.get('a0') is not None and rd.get('kind') == 'arc':
            item['a0'], item['a1'] = _r(rd['a0']), _r(rd['a1'])
        rounds.append(item)
    for e in idx.edges:
        if e.get('curved'):
            continue
        (u1, v1), (u2, v2) = e['a'], e['b']
        if (u2, v2) < (u1, v1):
            (u1, v1), (u2, v2) = (u2, v2), (u1, v1)
        a, b = to_sheet(place, u1, v1), to_sheet(place, u2, v2)
        edges.append({'id': '%s/e/%s,%s,%s,%s' % (vid, _r(u1), _r(v1), _r(u2), _r(v2)), 'style': e.get('style'),
                      'length': _r(math.hypot(u2 - u1, v2 - v1)), 'a': _xy(a[0], a[1]), 'b': _xy(b[0], b[1]),
                      'mid': _xy((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)})
    edges.sort(key=lambda e: -e['length'])
    rounds.sort(key=lambda r: -r['r'])
    total = {'points': len(pts), 'rounds': len(rounds), 'edges': len(edges)}
    return {'view': vid, 'scale': _r(place['s'], 6), 'model_units': 'mm', 'total': total, 'points': pts[:limit], 'rounds': rounds[:limit],
            'edges': edges[:limit], 'cut_short': any(v > limit for v in total.values())}


def _holes(ses):
    from sheet2d.tapped import with_threads
    feats = with_threads(ses.model_features(wait=True), ses.doc.get('properties')) or {}
    out = []
    for i, h in enumerate(feats.get('holes') or []):
        c = h.get('center') or (0, 0, 0)
        out.append({'id': 'hole/%s,%s,%s' % (_r(c[0]), _r(c[1]), _r(c[2])), 'axis': h.get('axis'),
                    'center': [_r(v) for v in c], 'dia': _r(h.get('dia') or 0), 'through': bool(h.get('through')),
                    'depth': None if h.get('depth') is None else _r(h['depth']),
                    'steps': h.get('steps'), 'thread': h.get('thread')})
    return out


def _boxes(ses, doc=None, sheet_id=None):
    """Every taken rectangle on the current sheet, (x0, y0, x1, y1, what): the title block, tolerance block and rev
    log (the same keep-outs the PDF check uses), views with their captions, dimensions, hole notes, balloons, rich
    notes and BOM tables. `doc`, `sheet_id`: another drawing dict or sheet than the open one."""
    from sheet2d.canvas import BOM_COLS, BOM_COLS_COMPACT
    from sheet2d.layoutcheck import caption_box, element_box, keepouts
    from sheet2d.model import DrawingDocument, _sheet_wh
    from sheet2d.richtext import note_box
    doc = DrawingDocument.from_dict(copy.deepcopy(doc if doc is not None else ses.doc))
    sheet_id = sheet_id or ses.sheet_id
    index = [s.get('id') for s in doc.sheets].index(sheet_id)
    sheet = doc.sheets[index]
    width, height = _sheet_wh(doc, sheet)
    out = [(r[0], r[1], r[2], r[3], name) for name, r in keepouts(doc, sheet, index, width, height)]
    for el in sheet.get('elements') or []:
        what = '%s %s' % (el.get('type'), el.get('id'))
        if el.get('type') == 'text_note':
            try:
                box = note_box(el)
            except (KeyError, TypeError, ValueError):
                box = None
        elif el.get('type') == 'notes':
            box = _notes_box(doc, el, sheet)
        else:
            box = element_box(doc, el)
        if box:
            out.append((box[0], box[1], box[2], box[3], what))
        if el.get('type') == 'view':
            cap = caption_box(doc, sheet, el)
            if cap:
                out.append((cap[0], cap[1], cap[2], cap[3], 'caption of view %s' % el.get('id')))
    for seg in layout_bom(doc)['segments']:
        if seg.get('sheet') != sheet_id or not seg.get('rows'):
            continue
        table_w = sum(BOM_COLS_COMPACT if seg.get('anchor') == 'bottom_left' else BOM_COLS)
        out.append((seg['x1'] - table_w, seg['bottom'], seg['x1'], seg['ytop'], 'the BOM table'))
    return out


def _notes_box(doc, el, sheet=None):
    """The general notes list's box, measured by drawing it the way the sheet does."""
    from sheet2d.canvas import Sheet, draw_notes
    from sheet2d.draftcheck import _printed
    from sheet2d.font import text_width_mm
    from sheet2d.render import notes_with_auto
    try:
        x, y, width = float(el['x']), float(el['y']), float(el.get('width') or 136)
        h = float(el.get('text_h') or 2.6)
        sh = Sheet()
        draw_notes(sh, x, y, notes_with_auto(doc, sheet), h=h, width=width)
    except (KeyError, TypeError, ValueError):
        return None
    right = x + max([text_width_mm(line, it[4]) for it in sh.items if it[0] == 'tx'
                     for line in str(it[3]).split('\n')] or [width])
    bottom = min(_printed(it)[1] for it in sh.items if it[0] == 'tx')      # the last line's letters, as what stops Save to vault goes by
    return (x, bottom, max(right, x + 20.0), y)


def _sheet_frame(ses, sheet_id=None):
    """(width, height), and the inside of the border (x0, y0, x1, y1) in sheet mm."""
    from sheet2d.model import FRAME_MARGIN, DrawingDocument, _sheet_wh
    doc = DrawingDocument.from_dict(ses.doc)
    sheet = next(s for s in doc.sheets if s.get('id') == (sheet_id or ses.sheet_id))
    w, h = _sheet_wh(doc, sheet)
    m = FRAME_MARGIN
    return (float(w), float(h)), (m, m, float(w) - m, float(h) - m)


def _free_space(ses, min_w=20.0, min_h=15.0, cell=5.0):
    """Empty rectangles inside the border, biggest first: a grid of cells, each free row run grown downwards."""
    _wh, (x0, y0, x1, y1) = _sheet_frame(ses)
    taken = [(b[0] - 2, b[1] - 2, b[2] + 2, b[3] + 2) for b in _boxes(ses)]
    nx, ny = int((x1 - x0) // cell), int((y1 - y0) // cell)
    free = [[not any(b[0] < x0 + (i + 1) * cell and b[2] > x0 + i * cell and b[1] < y0 + (j + 1) * cell and
                     b[3] > y0 + j * cell for b in taken) for i in range(nx)] for j in range(ny)]
    found = []
    for j in range(ny):
        for i in range(nx):
            if not free[j][i]:
                continue
            w = 0
            while i + w < nx and free[j][i + w]:
                w += 1
            h = 1
            while j + h < ny and all(free[j + h][i + k] for k in range(w)):
                h += 1
            found.append((w * h, x0 + i * cell, y0 + j * cell, w * cell, h * cell))
    found.sort(reverse=True)
    out = []
    for _area, x, y, w, h in found:
        if w < min_w or h < min_h:
            continue
        if any(x >= o['x'] - 1e-6 and y >= o['y'] - 1e-6 and x + w <= o['x'] + o['w'] + 1e-6 and
               y + h <= o['y'] + o['h'] + 1e-6 for o in out):
            continue
        out.append({'x': _r(x, 1), 'y': _r(y, 1), 'w': _r(w, 1), 'h': _r(h, 1)})
        if len(out) >= 12:
            break
    return out


def query(ses, a):
    what = a.get('what') or 'summary'
    limit = max(1, min(int(a.get('limit') or 200), 5000))
    if what == 'summary':
        sc = ses.scene()
        wh, inner = _sheet_frame(ses)
        return {'sheet': ses.sheet_id, 'sheets': [s['id'] for s in ses.doc['sheets']], 'size': list(wh),
                'inside_border': list(inner), 'units': sc.get('units') or 'mm', 'projection': sc.get('projection'),
                'views': _views(ses), 'notes': len(sc.get('text_notes') or []),
                'dimensions': len(sc.get('dimensions') or []), 'model': ses.step is not None,
                'can_undo': bool(sc.get('can_undo'))}
    if what == 'views':
        return {'views': _views(ses)}
    if what in ('geometry', 'edges'):
        if not a.get('view'):
            raise ValueError('view: the id of the view to list')
        return _geometry(ses, a['view'], limit)
    if what == 'holes':
        if ses.step is None:
            raise ValueError('holes come from the model: open the drawing with its model')
        return {'model_units': 'mm', 'holes': _holes(ses)[:limit]}
    if what == 'notes':
        return {'notes': ses.scene().get('text_notes') or []}
    if what == 'dimensions':
        sc = ses.scene()
        return {'dimensions': sc.get('dimensions') or [], 'callouts': sc.get('callouts') or []}
    if what == 'free_space':
        return {'free': _free_space(ses, float(a.get('min_w') or 20.0), float(a.get('min_h') or 15.0))}
    raise ValueError('what: summary, views, geometry, holes, notes, dimensions or free_space')


# ---- render ----
def render_png(doc, sheet_index=0, dpi=100):
    """PNG bytes of one sheet, drawn from the same item list as the PDF and the screen."""
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib.figure import Figure
    from matplotlib.patches import Polygon
    from sheet2d.canvas import STY
    from sheet2d.model import DrawingDocument
    from sheet2d.render import render_sheets
    d = DrawingDocument.from_dict(copy.deepcopy(doc)) if isinstance(doc, dict) else doc
    sheets = render_sheets(d)
    if not 0 <= sheet_index < len(sheets):
        raise ValueError('sheet %d: the drawing has %d sheet(s)' % (sheet_index + 1, len(sheets)))
    sh = sheets[sheet_index]
    pw, ph = sh.page_size
    fig = Figure(figsize=(pw / 25.4, ph / 25.4), dpi=dpi)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, pw)
    ax.set_ylim(0, ph)
    ax.set_axis_off()
    pt = 72.0 / 25.4
    for it in sh.items:
        k = it[0]
        if k == 'pl':
            _k, pts, sty, closed = it
            if len(pts) < 2:
                continue
            w, dash = STY.get(sty, (0.18, None))
            xs = [p[0] for p in pts] + ([pts[0][0]] if closed else [])
            ys = [p[1] for p in pts] + ([pts[0][1]] if closed else [])
            ln, = ax.plot(xs, ys, color='#111111', linewidth=w * pt, solid_capstyle='butt')
            if dash:
                ln.set_dashes([v * pt / max(w * pt, 1e-3) for v in dash])
        elif k == 'tri':
            ax.add_patch(Polygon(it[1], closed=True, facecolor='#111111', edgecolor='none'))
        elif k in ('tx', 'it'):
            if k == 'tx':
                _k, x, y, text, h, ha, va, rot, bold, _bg, _layer = it
            else:
                _k, x, y, text, h, bold = it
                ha, va, rot = 'left', 'baseline', 0
            ax.text(x, y, str(text), fontsize=float(h) / 0.72 * pt, fontweight='bold' if bold else 'normal',
                    fontstyle='italic' if k == 'it' else 'normal', family='DejaVu Sans',
                    ha={'left': 'left', 'right': 'right'}.get(ha, 'center'),
                    va={'top': 'top', 'bottom': 'bottom', 'baseline': 'baseline'}.get(va, 'center'),
                    rotation=rot or 0, rotation_mode='anchor', color='#111111', linespacing=1.6)
        elif k == 'sh':
            _k, x, y, w, h, pic = it
            import numpy as np
            img = np.frombuffer(pic['rgb'], dtype=np.uint8).reshape(int(pic['h']), int(pic['w']), 3)
            ax.imshow(img, extent=(x, x + w, y, y + h), interpolation='bilinear', zorder=0)
        elif k == 'wm':
            continue   # the DRAFT watermark: left out so the agent sees the drawing itself
    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=dpi, facecolor='white')
    return buf.getvalue()


def render(ses, a):
    ids = [s['id'] for s in ses.doc['sheets']]
    sid = a.get('sheet') or ses.sheet_id
    if sid not in ids:
        raise ValueError('no sheet %r' % (sid,))
    dpi = max(30, min(int(a.get('dpi') or 100), 300))
    data = render_png(ses.doc, ids.index(sid), dpi)
    return {'sheet': sid, 'dpi': dpi, 'bytes': len(data), 'png_base64': base64.b64encode(data).decode('ascii')}


# ---- check ----
def _overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w > 0.5 and h > 0.5


def check(ses, a):
    """The PDF export's warnings (rev, initials, BOM, balloons, keep-outs, border), the model-link checks (ADR-135)
    and what only the editor sees: views, notes and tables overlapping each other, and notes whose leader lost its
    model edge."""
    from sheet2d.commands import execute
    warnings = list(execute(copy.deepcopy(ses.doc), 'check', {})['result']['warnings'])
    warnings += [w for w in ses.model_checks() if w not in warnings]
    layout = []
    # views and notes against each other and the BOM table; the keep-outs and border are in the warnings above
    boxes = [b for b in _boxes(ses) if b[4].startswith(('view ', 'text_note ')) or b[4] == 'the BOM table']
    for i, b in enumerate(boxes):
        for c in boxes[i + 1:]:
            if _overlap(b, c):
                layout.append('%s overlaps %s' % (b[4], c[4]))
    for n in ses.scene().get('text_notes') or []:
        if n.get('lost'):
            layout.append('text_note %s: its leader lost its model edge' % n['id'])
    return {'ok': not warnings and not layout, 'warnings': warnings, 'layout': layout}


def run(ses, name, a):
    if name == 'agent_apply':
        return apply(ses, a)
    if name == 'agent_query':
        return query(ses, a)
    if name == 'agent_render':
        return render(ses, a)
    if name == 'agent_check':
        return check(ses, a)
    raise ValueError('unknown agent command %r' % (name,))


def command_docs():
    """{name: what it does} for every command a batch may hold."""
    from sheet2d.commands import COMMAND_DOCS
    from .session import ENGINE_EDITS
    out = {k: COMMAND_DOCS.get(k, '') for k in ENGINE_EDITS if k not in NOT_IN_A_BATCH}
    out.update(SESSION_DOCS)
    return dict(sorted(out.items()))


__all__ = ['AGENT_COMMANDS', 'AGENT_READS', 'SESSION_DOCS', 'command_docs', 'run', 'render_png']
