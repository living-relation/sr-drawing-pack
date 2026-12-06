"""PDF and DXF exports of what the editor shows.

The PDF and the full-sheet DXF go through the engine's own sheet item list (sheet2d.render.render_sheets), the
same list the screen draws (sheet2d.scene), so the PDF, the DXF and the screen cannot drift apart.

The engineer picks the DXF content at export (ADR-077):
- 'sheet', the full sheet: AutoCAD R12 text DXF (AC1009), millimetres, origin at the bottom left of the sheet,
  one file per sheet. Each line style is a layer with its dash pattern as a linetype. Text keeps its height,
  turn and alignment; the plus-minus, diameter and degree signs use the DXF codes %%p, %%c and %%d. A logo
  picture and the shaded picture of a shaded-with-edges view are not written (R12 has no picture entity): DXF
  gets lines only. The export result counts what was left out.
- 'views', views only at true 1:1 size for laser, plasma and router tables: one R12 DXF per view
  (export_views_dxf), the part outline in model millimetres on one layer, with true circles and arcs.
"""
import math
import os
import re

from sheet2d.canvas import STY
from sheet2d.model import DrawingDocument
from sheet2d.render import export_pdf as _engine_pdf
from sheet2d.render import render_sheets

LAYERS = {
    'vis': 'VISIBLE', 'thin': 'THIN', 'tan': 'TANGENT', 'ctr': 'CENTER', 'hid': 'HIDDEN', 'dim': 'DIMENSION',
    'border': 'BORDER', 'tb': 'TITLE', 'phantom': 'PHANTOM', 'expl': 'EXPLODE', 'cut': 'CUTTING',
    'detail': 'DETAIL', 'tand': 'TANGENT_DASHED', 'thr': 'THREAD',
}
TEXT_LAYER = 'TEXT'
FILL_LAYER = 'DIMENSION'
WATERMARK_LAYER = 'WATERMARK'
OUTLINE_LAYER = LAYERS['vis']
CUT_STYLES = ('vis',)           # the part outline; centre, hidden and tangent lines are not cut
SHEET, VIEWS = 'sheet', 'views'
DXF_CONTENTS = (SHEET, VIEWS)
DXF_LABELS = {SHEET: 'Full sheet (as the PDF)', VIEWS: 'Views only, 1:1 (laser, plasma, router)'}
_SIGNS = {'±': '%%p', '⌀': '%%c', 'Ø': '%%c', '°': '%%d'}
_HJUST = {'left': 0, 'center': 1, 'right': 2}


def export_pdf(doc, path):
    pages, missing = _engine_pdf(DrawingDocument.from_dict(doc), path)
    return {'path': path, 'pages': pages, 'missing_glyphs': sorted(missing or [])}


def check_dxf_content(content):
    """'sheet' or 'views' (ADR-077); None means 'sheet'. Anything else is refused."""
    content = content or SHEET
    if content not in DXF_CONTENTS:
        raise ValueError('DXF content must be one of %s' % ', '.join(DXF_CONTENTS))
    return content


def export_dxf(doc, path, content=SHEET):
    """The DXF the engineer picked (ADR-077): content 'sheet' (the full sheet, as the PDF) or 'views' (each
    view's part outline at true 1:1 size, for cutting tables; export_views_dxf)."""
    if check_dxf_content(content) == VIEWS:
        return export_views_dxf(doc, path)
    return export_sheet_dxf(doc, path)


def export_sheet_dxf(doc, path):
    """One DXF per sheet: `path` itself for a one-sheet drawing, else `<stem>-sheet<n>.dxf`."""
    model = DrawingDocument.from_dict(doc)
    canvases = render_sheets(model)
    stem, ext = os.path.splitext(path)
    paths, skipped = [], 0
    for n, canvas in enumerate(canvases, 1):
        out = path if len(canvases) == 1 else '%s-sheet%d%s' % (stem, n, ext or '.dxf')
        text, left_out = dxf_text(canvas)
        with open(out, 'w', encoding='ascii', newline='\n') as handle:
            handle.write(text)
        paths.append(out)
        skipped += left_out
    return {'paths': paths, 'content': SHEET, 'sheets': len(canvases), 'pictures_left_out': skipped}


def _true_size(geom):
    """A view looking straight along a model axis shows faces square to it at their real size; a pictorial
    view (trimetric) does not."""
    from sheet2d.project import _TOWARD
    toward = _TOWARD.get(geom.get('name'))
    return toward is not None and sum(1 for c in toward if abs(c) > 1e-9) == 1


def _file_label(text, used):
    label = re.sub(r'[^A-Za-z0-9_-]+', '_', str(text)).strip('_') or 'VIEW'
    base, n = label, 1
    while label.upper() in used:
        n += 1
        label = '%s-%d' % (base, n)
    used.add(label.upper())
    return label


def export_views_dxf(doc, path):
    """One DXF per view, `<stem>-<view label>.dxf`: the view's visible part outline in model millimetres
    (true 1:1, whatever the sheet or view scale), the part's lower-left corner on the origin. No frame, title
    block, text, dimensions, centre, hidden or tangent lines. Circles and arcs are true CIRCLE and ARC entities.

    Only views that look along a model axis are written; pictorial views and detail views are left out (named
    in 'left_out'). Raises ValueError when no view can be written."""
    from sheet2d.viewsheet import view_geometry
    stem, ext = os.path.splitext(path)
    paths, left_out, used = [], [], set()
    for sheet in doc.get('sheets') or []:
        for el in sheet.get('elements') or []:
            if el.get('type') != 'view':
                continue
            label = el.get('label') or el.get('id')
            geom = view_geometry(el.get('geom'))
            lines = _once([ln for ln in (geom or {}).get('lines') or [] if ln.get('style') in CUT_STYLES])
            if el.get('kind') == 'detail' or geom is None or not _true_size(geom) or not lines:
                left_out.append(label)
                continue
            out = '%s-%s%s' % (stem, _file_label(label, used), ext or '.dxf')
            with open(out, 'w', encoding='ascii', newline='\n') as handle:
                handle.write(outline_dxf_text(lines))
            paths.append(out)
    if not paths:
        raise ValueError('no view on this drawing can be written at 1:1: views only needs a front, top or right '
                         'view with lines; pictorial and detail views are not true size')
    return {'paths': paths, 'content': VIEWS, 'left_out': left_out, 'pictures_left_out': 0}


SAME_MM = 0.001   # two lines this close are one line on a cutting table


def _key(ln):
    """The same line gives the same key, whichever way it was drawn."""
    def q(v):
        return int(round(float(v) / SAME_MM))
    kind = ln['kind']
    if kind == 'circle':
        return ('c', q(ln['c'][0]), q(ln['c'][1]), q(ln['r']))
    if kind == 'arc':
        a, b = sorted((ln['a0'], ln['a1']))
        return ('a', q(ln['c'][0]), q(ln['c'][1]), q(ln['r']), round(a, 4), round(b, 4))
    if kind == 'ellipse':
        return ('e', q(ln['c'][0]), q(ln['c'][1]), q(ln['rx']), q(ln['ry']), round(ln.get('rot') or 0.0, 4))
    pts = tuple((q(p[0]), q(p[1])) for p in ln['pts'])
    return ('p', bool(ln.get('closed')), min(pts, pts[::-1]))


def _once(lines):
    """Each line once: a through hole's far edge lies right under its near edge, and a cutting table would cut
    it twice."""
    seen, out = set(), []
    for ln in lines:
        key = _key(ln)
        if key not in seen:
            seen.add(key)
            out.append(ln)
    return out


def _line_box(lines):
    from sheet2d.engines.curves import arc_points
    xs, ys = [], []
    for ln in lines:
        if ln['kind'] == 'circle':
            (cx, cy), r = ln['c'], ln['r']
            pts = [(cx - r, cy - r), (cx + r, cy + r)]
        elif ln['kind'] == 'ellipse':
            pts = _ellipse(ln, 72)
        elif ln['kind'] == 'arc':
            pts = arc_points(ln, 72)
        else:
            pts = ln['pts']
        xs += [p[0] for p in pts]
        ys += [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _ellipse(ln, n):
    cx, cy = ln['c']
    rot = ln.get('rot') or 0.0
    c, s = math.cos(rot), math.sin(rot)
    out = []
    for i in range(n + 1):
        t = 2 * math.pi * i / n
        lx, ly = ln['rx'] * math.cos(t), ln['ry'] * math.sin(t)
        out.append((cx + c * lx - s * ly, cy + s * lx + c * ly))
    return out


def outline_dxf_text(lines):
    """R12 DXF text of view lines in model mm, moved so their lower-left corner is on the origin."""
    x0, y0, x1, y1 = _line_box(lines)
    ents = _Out()
    for ln in lines:
        kind = ln['kind']
        if kind == 'circle':
            _circle(ents, (ln['c'][0] - x0, ln['c'][1] - y0), ln['r'])
        elif kind == 'arc':
            _arc(ents, (ln['c'][0] - x0, ln['c'][1] - y0), ln['r'], ln['a0'], ln['a1'])
        else:
            pts = _ellipse(ln, 72) if kind == 'ellipse' else ln['pts']
            closed = kind == 'ellipse' or bool(ln.get('closed'))
            _poly(ents, [(p[0] - x0, p[1] - y0) for p in pts], OUTLINE_LAYER, closed)
    o = _Out()
    _header(o, (0, 0), (x1 - x0, y1 - y0))
    _tables(o, ents.layers)
    o.pair(0, 'SECTION')
    o.pair(2, 'ENTITIES')
    o.parts.extend(ents.parts)
    o.pair(0, 'ENDSEC')
    o.pair(0, 'EOF')
    return o.text()


def _circle(o, c, r):
    o.pair(0, 'CIRCLE')
    o.pair(8, OUTLINE_LAYER)
    for code, v in ((10, c[0]), (20, c[1]), (30, 0), (40, r)):
        o.pair(code, _num(v))


def _arc(o, c, r, a0, a1):
    """DXF arcs run counter-clockwise from the start angle; an arc drawn from a0 down to a1 is the same arc
    from a1 up to a0. A full turn or more is a circle."""
    if abs(a1 - a0) >= 2 * math.pi - 1e-9:
        _circle(o, c, r)
        return
    start, end = (a0, a1) if a1 >= a0 else (a1, a0)
    o.pair(0, 'ARC')
    o.pair(8, OUTLINE_LAYER)
    for code, v in ((10, c[0]), (20, c[1]), (30, 0), (40, r),
                    (50, math.degrees(start) % 360.0), (51, math.degrees(end) % 360.0)):
        o.pair(code, _num(v))


def _num(v):
    text = ('%.4f' % float(v)).rstrip('0').rstrip('.')
    return '0' if text in ('-0', '') else text


def _ascii(text):
    out = []
    for ch in str(text):
        if ch in _SIGNS:
            out.append(_SIGNS[ch])
        elif ord(ch) < 128:
            out.append(ch)
        else:
            out.append('\\U+%04X' % ord(ch))
    return ''.join(out)


class _Out(object):
    def __init__(self):
        self.parts = []
        self.layers = set()

    def pair(self, code, value):
        if code == 8:
            self.layers.add(value)
        self.parts.append('%3d\n%s\n' % (code, value))

    def text(self):
        return ''.join(self.parts)


def _layer_of(sty):
    return LAYERS.get(sty, str(sty or 'THIN').upper())


def _header(o, lo, hi):
    """HEADER section: R12, millimetres, extents and limits from lo to hi."""
    o.pair(0, 'SECTION')
    o.pair(2, 'HEADER')
    for name, code, value in (('$ACADVER', 1, 'AC1009'), ('$DWGCODEPAGE', 3, 'ANSI_1252'),
                              ('$INSUNITS', 70, 4), ('$MEASUREMENT', 70, 1)):
        o.pair(9, name)
        o.pair(code, value)
    for name, (x, y) in (('$EXTMIN', lo), ('$EXTMAX', hi), ('$LIMMIN', lo), ('$LIMMAX', hi)):
        o.pair(9, name)
        o.pair(10, _num(x))
        o.pair(20, _num(y))
    o.pair(0, 'ENDSEC')


def dxf_text(canvas):
    """(DXF text, pictures left out) for one engine sheet canvas."""
    w, h = canvas.page_size
    o = _Out()
    _header(o, (0, 0), (w, h))
    ents = _Out()
    skipped = 0
    for it in canvas.items:
        kind = it[0]
        if kind == 'pl':
            _poly(ents, it[1], _layer_of(it[2]), it[3])
        elif kind == 'tri':
            _solid(ents, it[1])
        elif kind == 'tx':
            _text(ents, it)
        elif kind == 'wm':
            _x, x, y, text, th, ang = it
            _one_text(ents, WATERMARK_LAYER, x, y, th, ang, text, 1, 2)
        else:
            skipped += 1
    _tables(o, ents.layers)
    o.pair(0, 'SECTION')
    o.pair(2, 'ENTITIES')
    o.parts.extend(ents.parts)
    o.pair(0, 'ENDSEC')
    o.pair(0, 'EOF')
    return o.text(), skipped


def _tables(o, used):
    o.pair(0, 'SECTION')
    o.pair(2, 'TABLES')
    ltypes = [('CONTINUOUS', None)] + [('SR_' + _layer_of(sty), dash) for sty, (_lw, dash) in sorted(STY.items())
                                       if dash]
    o.pair(0, 'TABLE')
    o.pair(2, 'LTYPE')
    o.pair(70, len(ltypes))
    for name, dash in ltypes:
        o.pair(0, 'LTYPE')
        o.pair(2, name)
        o.pair(70, 0)
        o.pair(3, 'Solid line' if dash is None else 'SR Drawing Pack %s' % name[3:].lower())
        o.pair(72, 65)
        pattern = list(dash or [])
        o.pair(73, len(pattern))
        o.pair(40, _num(sum(pattern)))
        for i, d in enumerate(pattern):
            o.pair(49, _num(d if i % 2 == 0 else -d))
    o.pair(0, 'ENDTAB')
    layers = {}
    for sty, (_lw, dash) in STY.items():
        layers[_layer_of(sty)] = ('SR_' + _layer_of(sty)) if dash else 'CONTINUOUS'
    for extra in sorted(set(used) | {TEXT_LAYER, WATERMARK_LAYER}):
        layers.setdefault(extra, 'CONTINUOUS')
    layers.pop('0', None)
    o.pair(0, 'TABLE')
    o.pair(2, 'LAYER')
    o.pair(70, len(layers) + 1)
    for name, ltype in [('0', 'CONTINUOUS')] + sorted(layers.items()):
        o.pair(0, 'LAYER')
        o.pair(2, name)
        o.pair(70, 0)
        o.pair(62, 8 if name == WATERMARK_LAYER else 7)
        o.pair(6, ltype)
    o.pair(0, 'ENDTAB')
    o.pair(0, 'ENDSEC')


def _poly(o, pts, layer, closed):
    if len(pts) < 2:
        return
    if len(pts) == 2 and not closed:
        (x1, y1), (x2, y2) = pts
        o.pair(0, 'LINE')
        o.pair(8, layer)
        for code, v in ((10, x1), (20, y1), (30, 0), (11, x2), (21, y2), (31, 0)):
            o.pair(code, _num(v))
        return
    o.pair(0, 'POLYLINE')
    o.pair(8, layer)
    o.pair(66, 1)
    o.pair(10, 0)
    o.pair(20, 0)
    o.pair(30, 0)
    o.pair(70, 1 if closed else 0)
    for x, y in pts:
        o.pair(0, 'VERTEX')
        o.pair(8, layer)
        o.pair(10, _num(x))
        o.pair(20, _num(y))
        o.pair(30, 0)
    o.pair(0, 'SEQEND')
    o.pair(8, layer)


def _solid(o, pts):
    if len(pts) < 3:
        return
    a, b, c = pts[:3]
    o.pair(0, 'SOLID')
    o.pair(8, FILL_LAYER)
    for code, (x, y) in ((10, a), (11, b), (12, c), (13, c)):
        o.pair(code, _num(x))
        o.pair(code + 10, _num(y))
        o.pair(code + 20, 0)


def _text(o, it):
    """One TEXT per line, placed as the screen places it (sheet2d.scene._text): 1.6 x height line pitch."""
    _k, x, y, text, th, ha, va, rot, _bold, _bg, layer = it
    lines = str(text).split('\n')
    pitch = th * 1.6
    n = len(lines)
    if va == 'top':
        base0 = y - th
    elif va == 'bottom':
        base0 = y + pitch * (n - 1)
    else:
        base0 = y + pitch * (n - 1) / 2.0 - th / 2.0
    ang = math.radians(rot or 0)
    c, s = math.cos(ang), math.sin(ang)
    for i, line in enumerate(lines):
        if not line:
            continue
        oy = base0 - y - i * pitch
        _one_text(o, layer or TEXT_LAYER, x - s * oy, y + c * oy, th, rot or 0, line, _HJUST.get(ha, 1), 0)


def _one_text(o, layer, x, y, th, rot, line, hjust, vjust):
    o.pair(0, 'TEXT')
    o.pair(8, layer)
    o.pair(10, _num(x))
    o.pair(20, _num(y))
    o.pair(30, 0)
    o.pair(40, _num(th))
    o.pair(1, _ascii(line))
    if rot:
        o.pair(50, _num(rot))
    if hjust or vjust:
        o.pair(72, hjust)
        o.pair(11, _num(x))
        o.pair(21, _num(y))
        o.pair(31, 0)
        o.pair(73, vjust)
