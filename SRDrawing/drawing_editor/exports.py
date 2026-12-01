"""PDF and DXF exports of what the editor shows.

Both go through the engine's own sheet item list (sheet2d.render.render_sheets), the same list the screen
draws (sheet2d.scene), so the PDF, the DXF and the screen cannot drift apart.

DXF: AutoCAD R12 text DXF (AC1009), millimetres, origin at the bottom left of the sheet, one file per sheet.
Each line style is a layer with its dash pattern as a linetype. Text keeps its height, turn and alignment;
the plus-minus, diameter and degree signs use the DXF codes %%p, %%c and %%d. A logo picture and the shaded
picture of a shaded-with-edges view are not written (R12 has no picture entity): DXF gets lines only. The export
result counts what was left out.
"""
import math
import os

from sheet2d.canvas import STY
from sheet2d.model import DrawingDocument
from sheet2d.render import export_pdf as _engine_pdf
from sheet2d.render import render_sheets

LAYERS = {
    'vis': 'VISIBLE', 'thin': 'THIN', 'tan': 'TANGENT', 'ctr': 'CENTER', 'hid': 'HIDDEN', 'dim': 'DIMENSION',
    'border': 'BORDER', 'tb': 'TITLE', 'phantom': 'PHANTOM', 'expl': 'EXPLODE', 'cut': 'CUTTING',
    'detail': 'DETAIL', 'tand': 'TANGENT_DASHED',
}
TEXT_LAYER = 'TEXT'
FILL_LAYER = 'DIMENSION'
WATERMARK_LAYER = 'WATERMARK'
_SIGNS = {'±': '%%p', '⌀': '%%c', 'Ø': '%%c', '°': '%%d'}
_HJUST = {'left': 0, 'center': 1, 'right': 2}


def export_pdf(doc, path):
    pages, missing = _engine_pdf(DrawingDocument.from_dict(doc), path)
    return {'path': path, 'pages': pages, 'missing_glyphs': sorted(missing or [])}


def export_dxf(doc, path):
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
    return {'paths': paths, 'sheets': len(canvases), 'pictures_left_out': skipped}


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


def dxf_text(canvas):
    """(DXF text, pictures left out) for one engine sheet canvas."""
    w, h = canvas.page_size
    o = _Out()
    o.pair(0, 'SECTION')
    o.pair(2, 'HEADER')
    for name, code, value in (('$ACADVER', 1, 'AC1009'), ('$DWGCODEPAGE', 3, 'ANSI_1252'),
                              ('$INSUNITS', 70, 4), ('$MEASUREMENT', 70, 1)):
        o.pair(9, name)
        o.pair(code, value)
    for name, (x, y) in (('$EXTMIN', (0, 0)), ('$EXTMAX', (w, h)), ('$LIMMIN', (0, 0)), ('$LIMMAX', (w, h))):
        o.pair(9, name)
        o.pair(10, _num(x))
        o.pair(20, _num(y))
    o.pair(0, 'ENDSEC')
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
