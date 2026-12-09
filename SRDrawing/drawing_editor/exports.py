"""PDF and DXF exports of what the editor shows.

The PDF and the full-sheet DXF go through the engine's own sheet item list (sheet2d.render.render_sheets), the
same list the screen draws (sheet2d.scene), so the PDF, the DXF and the screen cannot drift apart.

The engineer picks the DXF content at export (ADR-077):
- 'sheet', the full sheet: AutoCAD R12 text DXF (AC1009), millimetres, origin at the bottom left of the sheet,
  one file per sheet. Each line style is a layer with its dash pattern as a linetype. Text keeps its height,
  turn and alignment; the plus-minus, diameter and degree signs use the DXF codes %%p, %%c and %%d. A logo
  picture and the shaded picture of a shaded-with-edges view are not written (R12 has no picture entity): DXF
  gets lines only. The export result counts what was left out.
- 'views', the cut outline at true 1:1 size for laser, plasma and router tables (ADR-116, replacing ADR-077's one
  DXF per view): ONE R12 DXF, `<part number>_<rev>.dxf`, of the face seen through the part's thickness. Its contours
  come from a section of the solid through the middle of the thickness (vieweng.cut), not from the view's paper
  lines, so every contour is closed: one closed POLYLINE per contour (arcs as bulges) or a CIRCLE.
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
CUT_LAYER = 'CUT'
SHEET, VIEWS = 'sheet', 'views'
DXF_CONTENTS = (SHEET, VIEWS)
DXF_LABELS = {SHEET: 'Full sheet (as the PDF)', VIEWS: 'Cut outline, 1:1 (laser, plasma, router)'}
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
    """The DXF the engineer picked (ADR-077): content 'sheet' (the full sheet, as the PDF) or 'views' (the one cut
    outline at true 1:1 size, for cutting tables; export_cut_dxf, ADR-116)."""
    if check_dxf_content(content) == VIEWS:
        return export_cut_dxf(doc, path)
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


def cut_file_name(doc, fallback):
    """`<part number>_<rev>.dxf` (ADR-116); `<part number>.dxf` while the rev is blank (before approval, the vault
    stamps it); the drawing's own name when it has no part number yet."""
    props = (doc or {}).get('properties') or {}
    pn = re.sub(r'[^A-Za-z0-9._-]+', '_', str(props.get('pn') or '').strip()).strip('_.')
    rev = re.sub(r'[^A-Za-z0-9._-]+', '_', str(props.get('rev') or '').strip()).strip('_.')
    if not pn:
        return fallback
    return '%s_%s.dxf' % (pn, rev) if rev and rev != '-' else pn + '.dxf'


def find_cut(doc):
    """(view label, cut outline) of the view that looks through the part's thickness, or (None, None)."""
    from sheet2d.viewsheet import view_geometry
    for sheet in doc.get('sheets') or []:
        for el in sheet.get('elements') or []:
            if el.get('type') != 'view' or el.get('kind') == 'detail':
                continue
            geom = view_geometry(el.get('geom'))
            if geom and geom.get('cut'):
                return el.get('label') or el.get('id'), geom['cut']
    return None, None


def export_cut_dxf(doc, path):
    """ONE DXF, `<part number>_<rev>.dxf` beside `path` (ADR-116): the cut outline of the face seen through the
    part's thickness, in model millimetres (true 1:1, whatever the sheet or view scale), the part's lower-left
    corner on the origin, on one layer CUT. Every contour is closed: a closed POLYLINE (arcs as bulges) or a CIRCLE.
    No frame, title block, text, dimensions, centre, hidden or tangent lines, no other view.

    Raises ValueError when the drawing has no cut outline (not a flat one-body part, or views not drawn from its
    model) or when a contour of the section did not close."""
    label, cut = find_cut(doc)
    if cut is None:
        raise ValueError('no cut outline: the cut DXF needs a flat, one-body part with a front, top or right view '
                         'that looks through its thickness, drawn from its model; redraw the views from the model, '
                         'or pick Full sheet')
    if cut.get('open'):
        raise ValueError('the cut outline has %d open piece(s): the model is not a closed solid, so no cut DXF was '
                         'written' % cut['open'])
    out = os.path.join(os.path.dirname(path), cut_file_name(doc, os.path.basename(path)))
    with open(out, 'w', encoding='ascii', newline='\n') as handle:
        handle.write(cut_dxf_text(cut['loops']))
    return {'paths': [out], 'content': VIEWS, 'view': label, 'contours': len(cut['loops']),
            'thickness_mm': cut.get('thickness'), 'pictures_left_out': 0}


def _bulge_points(a, b, bulge, n=16):
    """Points along one bulged segment from a to b (a straight segment when bulge is 0)."""
    if not bulge:
        return [a, b]
    turn = 4.0 * math.atan(bulge)
    chord = math.hypot(b[0] - a[0], b[1] - a[1])
    r = chord / (2.0 * math.sin(abs(turn) / 2.0))
    mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
    d = r * math.cos(turn / 2.0)
    nx, ny = -(b[1] - a[1]) / chord, (b[0] - a[0]) / chord      # left of a -> b
    cx, cy = mx + nx * d * (1 if turn > 0 else -1), my + ny * d * (1 if turn > 0 else -1)
    a0 = math.atan2(a[1] - cy, a[0] - cx)
    return [(cx + r * math.cos(a0 + turn * k / n), cy + r * math.sin(a0 + turn * k / n)) for k in range(n + 1)]


def _loop_box(loops):
    xs, ys = [], []
    for lp in loops:
        if lp['kind'] == 'circle':
            (cx, cy), r = lp['c'], lp['r']
            xs += [cx - r, cx + r]
            ys += [cy - r, cy + r]
            continue
        pts, bulge = lp['pts'], lp.get('bulge') or [0.0] * len(lp['pts'])
        for i, a in enumerate(pts):
            for p in _bulge_points(a, pts[(i + 1) % len(pts)], bulge[i] if i < len(bulge) else 0.0):
                xs.append(p[0])
                ys.append(p[1])
    return min(xs), min(ys), max(xs), max(ys)


def cut_dxf_text(loops):
    """R12 DXF text of the cut contours in model mm, moved so their lower-left corner is on the origin."""
    x0, y0, x1, y1 = _loop_box(loops)
    ents = _Out()
    for lp in loops:
        if lp['kind'] == 'circle':
            _circle(ents, (lp['c'][0] - x0, lp['c'][1] - y0), lp['r'])
            continue
        pts = [(p[0] - x0, p[1] - y0) for p in lp['pts']]
        _poly(ents, pts, CUT_LAYER, True, lp.get('bulge'))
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
    o.pair(8, CUT_LAYER)
    for code, v in ((10, c[0]), (20, c[1]), (30, 0), (40, r)):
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


def _poly(o, pts, layer, closed, bulge=None):
    if len(pts) < 2 and not (closed and len(pts) == 1 and bulge):
        return
    if len(pts) == 2 and not closed and not bulge:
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
    for i, (x, y) in enumerate(pts):
        o.pair(0, 'VERTEX')
        o.pair(8, layer)
        o.pair(10, _num(x))
        o.pair(20, _num(y))
        o.pair(30, 0)
        if bulge and i < len(bulge) and bulge[i]:
            o.pair(42, '%.9f' % bulge[i])    # the arc to the next vertex: tan(turn / 4), counter-clockwise positive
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
