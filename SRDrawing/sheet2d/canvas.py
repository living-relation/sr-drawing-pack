"""Sheet chrome: border, zones, title block, rev table, BOM, notes, balloons.

Coordinates are millimetres, origin at the bottom left. Size B is 431.8 x 279.4.
Text width for wrapping uses the same 0.82*height estimate as the drawings this
matches. The PDF writer centres text with real Helvetica widths.
"""
import math

PW, PH = 431.8, 279.4
TH = 3.0

STY = {
    'vis': (0.50, None),
    'hid': (0.25, (3.0, 1.5)),
    'ctr': (0.18, (8, 1.5, 1.5, 1.5)),
    'thin': (0.18, None),
    'dim': (0.18, None),
    'border': (0.70, None),
    'tb': (0.35, None),
    'phantom': (0.25, (8, 1.5, 1.5, 1.5, 1.5, 1.5)),
    'expl': (0.30, (0.4, 1.4)),
    'cut': (0.60, (10, 2, 2, 2)),
    'detail': (0.50, (7, 1.8)),
    'thr': (0.18, None),  # thread symbol (ASME Y14.6 simplified)
    'tan': (0.18, (1.2, 0.9)),   # tangent edge: thinner, shorter dashes than a hidden line (ADR-164)
}

# No edge-break line. A drawing that wants one passes its own tol text.


def default_tol():
    """The block tolerance text when a drawing has none: built from the drawing's tiers, with no unit line until the
    model's unit is read (never fixed to inches or mm)."""
    from .annotate import block_text
    return block_text({})


# Block tolerance box: 92 mm wide, full title-block height (52 mm); text starts 9 mm below its top.
TOL_W = 92.0
TOL_H = 2.2
TOL_TOP = 36.0    # the rows start this far above the bottom of their box, which ends at the projection box (ADR-218)
TOL_HMIN = 2.0    # a row a little too long prints this small before it is wrapped (ADR-168)


def tol_height(tol):
    """Text height of the tolerance block: TOL_H, or a little less (never under TOL_HMIN) when that keeps every row of
    a table on its own line, like handbuilt-cad's block (ADR-168). One long line of text still wraps."""
    from .font import text_width_mm
    rows = str(tol or default_tol()).split('\n')
    if len(rows) == 1:
        return TOL_H
    widest = max(text_width_mm(line, TOL_H) for line in rows)
    h = TOL_H * min(1.0, (TOL_W - 4.0) / max(widest, 1e-9))
    return h if h >= TOL_HMIN else TOL_H


def tol_lines(tol):
    """The tolerance text wrapped to the block width, one string per line.

    A line that already fits is kept as written, so aligned columns keep their spaces.
    """
    from .font import text_width_mm
    if tol_height(tol) < TOL_H:
        return str(tol or default_tol()).split('\n')
    avail = TOL_W - 4.0
    lines = []
    for line in str(tol or default_tol()).split('\n'):
        if text_width_mm(line, TOL_H) <= avail:
            lines.append(line)
        else:
            lines.extend(_wrap(line, avail + 1.0, TOL_H))
    return lines


def tol_max_lines():
    """How many tolerance lines fit inside the block."""
    from .pdf import _cap_mm
    return int((TOL_TOP - _cap_mm(TOL_H, False) - 1.0) // (TOL_H * 1.6)) + 1


REVLOG_COLS = (9, 66, 18, 15)
REVLOG_RH = 4.2
REVLOG_H = (1.8, 1.7)
REVLOG_HMIN = 1.3
REVLOG_MAX_H = 48.0
REVLOG_LP = 1.45

BOM_COLS = (9, 8, 34, 63, 32, 36)
# Bottom-left anchor: 140 mm, clears the block tolerance box on size B.
BOM_COLS_COMPACT = (9, 8, 31, 39, 22, 31)
# handbuilt-cad drawing/asm.py bom_table(..., h=2.0). There is no bom_table.py.
# dwg.py turns that into points as h * (72/25.4) / 0.72, which is 7.874 pt
# in the filed FH-200 BOM.
BOM_TEXT_MM = 2.0
# MFR P/N is filled for bought parts only (N4).
BOM_HEADS = ('ITEM', 'QTY', 'PART NUMBER', 'DESCRIPTION', 'MFR P/N', 'MATERIAL / FINISH')
BALLOON_R = 5.2
BALLOON_TEXT_H = 4.4


class Sheet:
    """A list of drawing primitives. Items are tuples the PDF writer understands."""

    def __init__(self):
        self.items = []
        self.rects = []
        self.sizes = []         # the sizes an item wrote by itself, for the editor to pick (ownsize.hit, ADR-295)
        self.ordinates = []     # indexes of the ordinates' lines in items (ordlines)
        self.tables = []        # (x0, y0, x1, y1) of each ruled table: solid, empty cells too (ADR-336)
        self.table_of = []      # the sheet element that drew each of `tables`
        self.drawn = []         # (index of its first item, sheet element) in drawing order; None: what comes after them
        self.page_size = (PW, PH)

    def pl(self, pts, sty='thin', closed=False):
        self.items.append(('pl', [tuple(float(a) for a in p) for p in pts], sty, closed))

    def line(self, a, b, sty='thin'):
        self.pl([a, b], sty)

    def circle(self, c, r, sty='thin', n=48):
        pts = []
        for i in range(n + 1):
            t = 2 * math.pi * i / n
            pts.append((c[0] + r * math.cos(t), c[1] + r * math.sin(t)))
        self.pl(pts, sty)

    def txt(self, x, y, t, h=TH, ha='center', va='center', rot=0, bold=False, bg=False, layer='TEXT'):
        self.items.append(('tx', float(x), float(y), str(t), h, ha, va, rot, bool(bold), bool(bg), layer))

    def tri(self, pts):
        self.items.append(('tri', [tuple(float(a) for a in p) for p in pts]))

    def shade(self, x, y, w, h, picture):
        """A view's shaded picture in the box x, y, w, h (mm). picture: {'w', 'h', 'rgb', 'alpha'}, top row first.
        Drawn in item order, so it goes before the view's lines."""
        self.items.append(('sh', float(x), float(y), float(w), float(h), picture))


def _wrap(t, w, h, bold=False):
    """Wrap t to the column width w (mm) using the real font width. Never truncates."""
    from .font import text_width_mm
    avail = max(2.0, float(w) - 1.0)
    text = str(t)
    if text == '':
        return ['']
    lines = []
    for para in text.split('\n'):
        words = para.split(' ')
        cur = ''
        for word in words:
            pieces = _pieces(word, avail, h, bold)
            for extra, piece in enumerate(pieces):
                if extra and cur:
                    lines.append(cur)
                    cur = ''
                trial = piece if not cur else cur + ' ' + piece
                if cur and text_width_mm(trial, h, bold) > avail:
                    lines.append(cur)
                    cur = piece
                else:
                    cur = trial
        lines.append(cur)
    return lines or ['']


def _pieces(word, avail, h, bold):
    """Split a word that is wider than the column: after a _ - / or , so a part name breaks between its parts, unless
    that takes more lines than filling each one. Shorter words stay whole."""
    from .font import text_width_mm
    if text_width_mm(word, h, bold) <= avail:
        return [word]

    def split(nice):
        parts, cur = [], ''
        for ch in word:
            if cur and text_width_mm(cur + ch, h, bold) > avail:
                cut = (max(cur.rfind(c) for c in '_-/,') + 1 if nice else 0) or len(cur)
                parts.append(cur[:cut])
                cur = cur[cut:]
            cur += ch
        return parts + [cur]
    full, nice = split(False), split(True)
    return nice if len(nice) == len(full) else full


def _edges(x0, cols):
    xs = [x0]
    for w in cols:
        xs.append(xs[-1] + w)
    return xs


def revlog_layout(rows, max_h=REVLOG_MAX_H):
    """Wrapped cell lines and row heights for the rev log.

    Returns (cells, heights, (hd, ho), total_height).
    """
    if isinstance(rows, int):
        rows = [None] * rows
    hd, ho = REVLOG_H
    while True:
        cells = []
        hts = []
        for e in (rows or [None]):
            c = ('-', '(NO REV LOG)', '', '') if e is None else (e.rev, e.desc, e.by, e.date)
            ls = []
            for k, x in enumerate(c):
                if k in (1, 2):
                    ls.append(_wrap(x, REVLOG_COLS[k], hd if k == 1 else ho))
                else:
                    ls.append([str(x)])
            n = max(len(line) for line in ls)
            cells.append(ls)
            hts.append(max(REVLOG_RH, n * max(hd, ho) * REVLOG_LP + 1.4))
        tot = REVLOG_RH * 2 + sum(hts)
        if tot <= max_h or max(hd, ho) <= REVLOG_HMIN + 1e-9:
            return cells, hts, (hd, ho), tot
        hd = round(max(REVLOG_HMIN, hd - 0.1), 2)
        ho = round(max(REVLOG_HMIN, ho - 0.1), 2)


def revlog_rect(rows, x1=PW - 10, y1=PH - 10):
    tot = revlog_layout(rows)[3]
    return (x1 - sum(REVLOG_COLS), y1 - tot, x1, y1)


def revlog_table(sh, rows, x1=PW - 10, y1=PH - 10):
    """Rev | Description | By | Date in the top-right corner. Returns the rect."""
    cells, hts, (hd, ho), tot = revlog_layout(rows)
    x0, y0 = x1 - sum(REVLOG_COLS), y1 - tot
    rh = REVLOG_RH
    xs = _edges(x0, REVLOG_COLS)
    sh.pl([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 'tb', closed=True)
    sh.line((x0, y1 - rh), (x1, y1 - rh), 'thin')
    sh.items.append(('tx', (x0 + x1) / 2, y1 - rh / 2, 'REVISIONS', 2.2, 'center', 'center', 0, True, False, 'TEXT'))
    yt = y1 - rh
    for k, hdr in enumerate(('REV', 'DESCRIPTION', 'BY', 'DATE')):
        sh.items.append(('tx', (xs[k] + xs[k + 1]) / 2, yt - rh / 2, hdr, 1.8, 'center', 'center', 0, True, False, 'TEXT'))
    yt -= rh
    sh.line((x0, yt), (x1, yt), 'thin')
    for ls, r in zip(cells, hts):
        for k, lines in enumerate(ls):
            h = hd if k == 1 else ho
            lp = max(hd, ho) * REVLOG_LP
            ytop = yt - r / 2 + (len(lines) - 1) * lp / 2
            for i, t in enumerate(lines):
                y = ytop - i * lp
                if k == 1:
                    sh.items.append(('tx', xs[k] + 1, y, t, h, 'left', 'center', 0, False, False, 'TEXT'))
                else:
                    sh.items.append(('tx', (xs[k] + xs[k + 1]) / 2, y, t, h, 'center', 'center', 0, k == 0, False, 'TEXT'))
        yt -= r
        if yt > y0 + 1e-6:
            sh.line((x0, yt), (x1, yt), 'thin')
    for a in xs[1:-1]:
        sh.line((a, y0), (a, y1 - rh), 'thin')
    sh.rects.append((x0, y0, x1, y1))
    return (x0, y0, x1, y1)


def _row_label(j):
    if 0 <= j < 26:
        return chr(ord('A') + j)
    return str(j + 1)


def draw_frame(sh, info, sheet_no, n_sheets, width=None, height=None, zones=(8, 4)):
    """Border,  zone grid, title block, projection symbol, tolerance block.

    Sheet 2 and on use the continuation format (formats.default_template, continuation=True).
    Sheet 1 also gets the rev table when info['revlog'] is a list (maybe empty).
    info['draft'] (an int) adds the draft stamp and a watermark item.
    """
    from .settings import title_info
    info = title_info(dict(info))
    width = PW if width is None else float(width)
    height = PH if height is None else float(height)
    cols, rows = int(zones[0]), int(zones[1])
    m = 10.0
    sh.pl([(m, m), (width - m, m), (width - m, height - m), (m, height - m)], 'border', closed=True)
    sh.pl([(5, 5), (width - 5, 5), (width - 5, height - 5), (5, height - 5)], 'thin', closed=True)
    for i in range(1, cols):
        x = m + i * (width - 2 * m) / cols
        sh.line((x, 5), (x, m), 'thin')
        sh.line((x, height - 5), (x, height - m), 'thin')
    for i in range(cols):
        x = m + (i + 0.5) * (width - 2 * m) / cols
        lab = str(cols - i)
        sh.txt(x, 7.5, lab, h=2.5)
        sh.txt(x, height - 7.5, lab, h=2.5)
    for j in range(1, rows):
        y = m + j * (height - 2 * m) / rows
        sh.line((5, y), (m, y), 'thin')
        sh.line((width - 5, y), (width - m, y), 'thin')
    for j in range(rows):
        y = m + (j + 0.5) * (height - 2 * m) / rows
        lab = _row_label(j)
        sh.txt(7.5, y, lab, h=2.5)
        sh.txt(width - 7.5, y, lab, h=2.5)

    from .formats import default_template, draw_template
    size_name = str(info.get('size') or 'B')
    template = info.get('title_template') or default_template(size_name if size_name in (
        'A', 'B', 'C', 'D', 'A4', 'A3', 'A2', 'A1', 'A0') else 'B', continuation=sheet_no > 1)
    if template.get('width') != width or template.get('height') != height:
        template = dict(template, width=width, height=height)
    draw_template(sh, template, info, sheet_no, n_sheets)
    from .formats import _in_tol_block
    title_boxes = [b for b in template.get('boxes') or [] if not _in_tol_block(template, b)]
    if title_boxes and (info.get('draft') or info.get('stamp')):
        x0 = min(float(b['x']) for b in title_boxes)
        x1 = max(float(b['x']) + float(b['w']) for b in title_boxes)
        y1 = max(float(b['y']) + float(b['h']) for b in title_boxes)
        # A sheet metal part that fails its checks says so in place of the draft number (ADR-158, rule 99).
        label = info.get('stamp') or 'DRAFT %s, NOT RELEASED' % int(info['draft'])
        sh.pl([(x0, y1), (x1, y1), (x1, y1 + 7), (x0, y1 + 7)], 'tb', closed=True)
        sh.txt((x0 + x1) / 2, y1 + 3.5, label, h=3.0, bold=True)
        sh.items.append(('wm', width / 2, height / 2, label, 16, 32))

    if sheet_no == 1 and info.get('revlog') is not None:
        revlog_table(sh, info['revlog'], x1=width - 10, y1=height - 10)


def bom_row_cells(row):
    desc = str(row.get('desc') or '')
    if not row.get('shown', True) and '(NOT SHOWN)' not in desc:
        desc = desc + ' (NOT SHOWN)'
    return [
        str(row.get('item', '')),
        str(row.get('qty', '')),
        str(row.get('pn') or ''),
        desc,
        str(row.get('mfr') or ''),
        str(row.get('mat') or ''),
    ]


def bom_row_height(cells, colw, h):
    wrapped = [_wrap(c, colw[i], h) for i, c in enumerate(cells)]
    nl = max(len(w) for w in wrapped)
    rh = h * 2.1
    hh = rh * (1 + 0.75 * (nl - 1))
    return hh, wrapped


def bom_header_height(h, continued):
    rh = h * 2.1
    band = rh * 1.2
    if continued:
        band += rh
    return band


BOM_NOTE_H = 2.6                        # 'BOM CONTINUED ON SHEET 2' under the last row (ADR-346)
BOM_NOTE_ROOM = BOM_NOTE_H * 1.6 + 1.5


def draw_bom(sh, rows, el, continued, cut=None, up=False, goes_on=None):
    """Draw one BOM segment. `rows` are already the rows that fit here. cut: a weldment's cut list columns
    (`weldment.table`), printed instead of the BOM's. up: only in a drawing saved before ADR-346: the header row at the
    bottom and later rows stacked upward. goes_on: the number of the sheet the list goes on, printed under the last row."""
    if up:
        return _draw_bom_up(sh, rows, el, continued, cut)
    heads = cut[0] if cut else BOM_HEADS
    h = float(BOM_TEXT_MM if el.get('text_h') is None else el.get('text_h'))
    colw = el.get('colw')
    colw = tuple(float(c) for c in (colw if colw and len(colw) == len(heads) else BOM_COLS))
    x1 = float(el['x1'])
    top = float(el['ytop'])
    x0 = x1 - sum(colw)
    rh = h * 2.1
    y = top
    if continued:
        sh.pl([(x0, y), (x1, y), (x1, y - rh), (x0, y - rh)], 'tb', closed=True)
        sh.txt((x0 + x1) / 2, y - rh / 2, 'CUT LIST (CONT.)' if cut else 'BILL OF MATERIALS (CONT.)', h=h, bold=True)
        y -= rh
    grid_top = y
    sh.pl([(x0, y), (x1, y), (x1, y - rh * 1.2), (x0, y - rh * 1.2)], 'tb', closed=True)
    xs = _edges(x0, colw)
    for i, hd in enumerate(heads):
        sh.txt((xs[i] + xs[i + 1]) / 2, y - rh * 0.6, hd, h=h, bold=True)
    y -= rh * 1.2
    for row in rows:
        cells = cut[3](row) if cut else bom_row_cells(row)
        hh, wrapped = bom_row_height(cells, colw, h)
        sh.pl([(x0, y), (x1, y), (x1, y - hh), (x0, y - hh)], 'thin', closed=True)
        for i, lines in enumerate(wrapped):
            t = '\n'.join(lines)
            if i < 2 or (cut and i > 3):
                sh.txt((xs[i] + xs[i + 1]) / 2, y - hh / 2, t, h=h)
            else:
                sh.txt(xs[i] + 1, y - hh / 2, t, h=h, ha='left')
        y -= hh
    for xx in xs[1:-1]:
        sh.line((xx, grid_top), (xx, y), 'thin')
    sh.pl([(x0, top), (x1, top), (x1, y), (x0, y)], 'tb', closed=True)
    sh.tables.append((x0, y, x1, top))
    if goes_on:
        sh.txt(x0, y - 1.5, '%s CONTINUED ON SHEET %d' % ('CUT LIST' if cut else 'BOM', goes_on), h=BOM_NOTE_H, ha='left', va='top', bold=True)
        y -= BOM_NOTE_ROOM
    return y


def _draw_bom_up(sh, rows, el, continued, cut=None):
    heads = cut[0] if cut else BOM_HEADS
    h = float(BOM_TEXT_MM if el.get('text_h') is None else el.get('text_h'))
    colw = el.get('colw')
    colw = tuple(float(c) for c in (colw if colw and len(colw) == len(heads) else BOM_COLS))
    x1 = float(el['x1'])
    top = float(el['ytop'])
    x0 = x1 - sum(colw)
    rh = h * 2.1
    cells = [cut[3](row) if cut else bom_row_cells(row) for row in rows]
    sized = [bom_row_height(c, colw, h) for c in cells]
    base = top - bom_header_height(h, continued) - sum(hh for hh, _w in sized)
    xs = _edges(x0, colw)
    y = base
    sh.pl([(x0, y), (x1, y), (x1, y + rh * 1.2), (x0, y + rh * 1.2)], 'tb', closed=True)
    for i, hd in enumerate(heads):
        sh.txt((xs[i] + xs[i + 1]) / 2, y + rh * 0.6, hd, h=h, bold=True)
    y += rh * 1.2
    for hh, wrapped in sized:
        sh.pl([(x0, y), (x1, y), (x1, y + hh), (x0, y + hh)], 'thin', closed=True)
        for i, lines in enumerate(wrapped):
            t = '\n'.join(lines)
            if i < 2 or (cut and i > 3):
                sh.txt((xs[i] + xs[i + 1]) / 2, y + hh / 2, t, h=h)
            else:
                sh.txt(xs[i] + 1, y + hh / 2, t, h=h, ha='left')
        y += hh
    for xx in xs[1:-1]:
        sh.line((xx, base), (xx, y), 'thin')
    if continued:
        sh.pl([(x0, y), (x1, y), (x1, y + rh), (x0, y + rh)], 'tb', closed=True)
        sh.txt((x0 + x1) / 2, y + rh / 2, 'CUT LIST (CONT.)' if cut else 'BILL OF MATERIALS (CONT.)', h=h, bold=True)
    sh.pl([(x0, top), (x1, top), (x1, base), (x0, base)], 'tb', closed=True)
    sh.tables.append((x0, base, x1, top))
    return base


def draw_notes(sh, x, y, notes, h=2.6, width=136):
    sh.txt(x, y, 'NOTES:', h=3.0, ha='left', va='top', bold=True)
    yy = y - 5
    for i, note in enumerate(notes, 1):
        text = note.get('text') if isinstance(note, dict) else str(note)
        body = '\n'.join(_wrap(str(text).replace('\n', ' '), width, h))
        # Hang the wrapped lines under the number.
        if '\n' in body:
            first, rest = body.split('\n', 1)
            rest = '\n'.join('     ' + line for line in rest.split('\n'))
            body = first + '\n' + rest
        line = '%d.  %s' % (i, body)
        sh.txt(x, yy, line, h=h, ha='left', va='top')
        nh = h * 1.6 * (line.count('\n') + 1)
        yy -= nh + 1.0
    return yy


def balloon_radius(number):
    """Radius of the circle drawn for this item number: wider numbers get a bigger circle."""
    from .font import text_width_mm
    return max(BALLOON_R, text_width_mm(str(number), BALLOON_TEXT_H, True) / 2.0 + 1.4)


def draw_balloon(sh, x, y, ax, ay, number, r=None):
    """Circled item number; its leader ends in the one arrowhead on the part."""
    label = str(number)
    h = BALLOON_TEXT_H
    if r is None:
        r = balloon_radius(label)
    sh.circle((x, y), r, 'tb')
    sh.txt(x, y, label, h=h, bold=True)
    dx, dy = ax - x, ay - y
    dist = math.hypot(dx, dy)
    if dist > r:
        leader(sh, [(ax, ay), (x + dx / dist * r, y + dy / dist * r)])


NOTE_FLAG_H = 6.0          # flag height, mm on paper
NOTE_FLAG_TEXT_H = 3.2


def note_flag_shape(x, y, number, ax=None):
    """A note flag is a flag pentagon (SOLIDWORKS "Flag Pentagon" note border): a box with its number and a point on
    one end, centred on x, y. Every annotation type has its own shape (Daniel 2026-12-19, ADR-154): item balloons are
    circles, rev markers triangles. The point faces the leader's side (right unless the tip is to the left).
    Returns (outline points, the point, the number's centre)."""
    h = NOTE_FLAG_H
    t = h / 2.0                                       # depth of the point
    body = max(h, len(str(number)) * NOTE_FLAG_TEXT_H * 0.8 + 2.4)
    w = body + t
    side = -1.0 if ax is not None and ax < x else 1.0
    back, front = x - side * w / 2.0, x + side * w / 2.0
    shoulder = front - side * t
    pts = [(back, y + h / 2.0), (shoulder, y + h / 2.0), (front, y), (shoulder, y - h / 2.0), (back, y - h / 2.0)]
    return pts, (front, y), ((back + shoulder) / 2.0, y)


def note_flag_box(x, y, number, ax=None):
    pts, _tip, _c = note_flag_shape(x, y, number, ax)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def draw_note_flag(sh, x, y, ax, ay, number):
    pts, tip, centre = note_flag_shape(x, y, number, ax)
    sh.pl(pts, 'tb', closed=True)
    sh.txt(centre[0], centre[1] - 0.2, str(number), h=NOTE_FLAG_TEXT_H, bold=True)
    if math.hypot(ax - tip[0], ay - tip[1]) > 0.5 and not (min(p[0] for p in pts) <= ax <= max(p[0] for p in pts)
                                                             and min(p[1] for p in pts) <= ay <= max(p[1] for p in pts)):
        leader(sh, [(ax, ay), tip])


VIEW_CAPTION_H = 3.4
VIEW_SUB_H = 2.6
CAPTION_WIDE = 110.0    # a view title wider than this goes on: half an A sheet inside its border


def caption_height(line):
    """The letter height of a caption line: the title's, or the smaller scale line's."""
    return VIEW_SUB_H if line.startswith('SCALE ') else VIEW_CAPTION_H


def draw_view_box(sh, el, caption=None):
    """An empty view frame and its caption.

    The caption goes under the frame. `caption` is the list from
    annotate.view_caption: empty for a view at the sheet scale, so a default
    view (front, top, trimetric, ...) draws no label at all. The small
    bracketed name in the corner marks the empty frame for the editor only.
    """
    x, y = float(el['x']), float(el['y'])
    w, h = float(el['w']), float(el['h'])
    sh.pl([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], 'thin', closed=True)
    t = 3.0
    sh.line((x, y + t), (x + t, y), 'thin')
    sh.line((x + w - t, y + h), (x + w, y + h - t), 'thin')
    tag = el.get('label') or el.get('kind') or 'view'
    if el.get('letter') and (el.get('kind') in ('detail', 'section', 'auxiliary')):
        tag = '%s %s' % (el.get('kind'), el.get('letter'))
    sh.txt(x + 1.2, y + h - 1.2, '[%s]' % str(tag).lower(), h=1.8, ha='left', va='top')
    yy = y - 2.0 - float(el.get('caption_drop') or 0.0)
    for line in caption or []:
        hh = caption_height(line)
        sh.txt(x + w / 2, yy, line, h=hh, bold=(hh == VIEW_CAPTION_H), va='top')
        yy -= hh * 1.6


def draw_out_of_date(sh, el, caption, text):
    """A linked view whose parent changed and is not redrawn yet (ADR-114): no lines at all, the warning in the
    middle of its frame, and its caption so the view can still be found."""
    x, y = float(el['x']), float(el['y'])
    w, h = float(el['w']), float(el['h'])
    sh.txt(x + w / 2, y + h / 2, text, h=2.5, bold=True)
    yy = y - 2.0
    for line in caption or []:
        hh = caption_height(line)
        sh.txt(x + w / 2, yy, line, h=hh, bold=(hh == VIEW_CAPTION_H), va='top')
        yy -= hh * 1.6


ARROW_L = 3.0       # the one arrowhead, length x width: dimension lines and every annotation leader (ADR-239,
ARROW_W = 1.0       # handbuilt-cad DRAWING-RULES 108, `dwg.ARROW_L`, `dwg.ARROW_W`)
DIM_TEXT_H = 2.5
DIM_GAP = 1.0       # an extension line starts this far from the edge it measures (handbuilt-cad `dwg.EXT_GAP`) ...
DIM_EXT = 1.0       # ... and ends this far past the arrow (`dwg.EXT_OVER`)
DIM_TEXT_GAP = 1.0  # the dimension line stops this far before and after its value (`dwg.TEXT_GAP`)


def _arrow(sh, tip, ux, uy):
    """Filled arrowhead with its tip at `tip`, pointing along (ux, uy)."""
    bx, by = tip[0] - ux * ARROW_L, tip[1] - uy * ARROW_L
    px, py = -uy * ARROW_W / 2.0, ux * ARROW_W / 2.0
    sh.tri([tip, (bx + px, by + py), (bx - px, by - py)])


def leader(sh, pts):
    """An annotation leader from its tip pts[0], on what it names, back to the annotation. The tip always gets the
    one filled arrowhead along the first leg, inside a face too: never a dot, a ring or a bare end (ADR-239,
    handbuilt-cad `Sheet.leader`). Every kind of leader is drawn here, so a new one gets the arrowhead as well."""
    tip = pts[0]
    back = next((p for p in pts[1:] if math.hypot(p[0] - tip[0], p[1] - tip[1]) > 1e-6), None)
    if back is None:
        return
    if len(pts) == 2:
        sh.line(pts[1], tip, 'dim')
    else:
        sh.pl(list(reversed(pts)), 'dim')
    d = math.hypot(tip[0] - back[0], tip[1] - back[1])
    _arrow(sh, tip, (tip[0] - back[0]) / d, (tip[1] - back[1]) / d)


def dim_text_size(text):
    """(width, height) of a dimension's text block on the sheet: a tolerance or the engineer's own line under the
    value is part of it (handbuilt-cad `dwg.dim_text_box`)."""
    from .font import text_width_mm
    lines = str(text).split('\n')
    return max(text_width_mm(t, DIM_TEXT_H) for t in lines), len(lines) * DIM_TEXT_H * 1.6


def dimension_layout(el, text):
    """Where a linear dimension's parts go (ADR-218, handbuilt-cad DRAWING-RULES 62, `dwg.dim_lin`; Daniel
    2026-12-22: "center on the dimension line. break the line under and just next to the value").

    {'a', 'b': the dimension line's ends, 'u': its direction, 'ext': [(from, to)] extension lines, 'text': the middle
    of the text block, 'size': its (width, height), 'inside': the value is between the arrows, 'gap': half the break
    in the line}. The text is level in every direction and sits in the middle of the line; a value too long for its
    line goes just past the far end, with the arrows outside.

    orient 'h' measures x, 'v' measures y, 'aligned' measures along the points.
    offset moves the dimension line off the points (mm, + is up / left of the line).
    """
    x1, y1, x2, y2 = (float(el[k]) for k in ('x1', 'y1', 'x2', 'y2'))
    off = float(el.get('offset') or 10.0)
    orient = el.get('orient') or 'aligned'
    if orient == 'h':
        ly = max(y1, y2) + off if off >= 0 else min(y1, y2) + off
        a, b = (x1, ly), (x2, ly)
    elif orient == 'v':
        lx = min(x1, x2) - off if off >= 0 else max(x1, x2) - off
        a, b = (lx, y1), (lx, y2)
    else:
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        a = (x1 + nx * off, y1 + ny * off)
        b = (x2 + nx * off, y2 + ny * off)
    ext = []
    for p, q in (((x1, y1), a), ((x2, y2), b)):
        vx, vy = q[0] - p[0], q[1] - p[1]
        d = math.hypot(vx, vy)
        if d > DIM_GAP:
            ux, uy = vx / d, vy / d
            ext.append(((p[0] + ux * DIM_GAP, p[1] + uy * DIM_GAP), (q[0] + ux * DIM_EXT, q[1] + uy * DIM_EXT)))
    if b[0] < a[0] - 1e-9 or (abs(b[0] - a[0]) <= 1e-9 and b[1] < a[1]):
        a, b = b, a             # left to right, or upward: a value that does not fit goes right of or above the line
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    ux, uy = ((b[0] - a[0]) / L, (b[1] - a[1]) / L) if L > 1e-9 else (1.0, 0.0)
    w, tall = dim_text_size(text)
    # how far the level text block reaches along the line from its middle
    half = min(w / 2.0 / abs(ux) if abs(ux) > 1e-9 else 1e9, tall / 2.0 / abs(uy) if abs(uy) > 1e-9 else 1e9)
    inside = L >= 2.0 * half + 2.0 * DIM_TEXT_GAP + 2.0 * ARROW_L + 1.0
    if inside:
        at = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
    else:
        reach = 4.0 + 2.0 * DIM_TEXT_GAP + half
        at = (b[0] + ux * reach, b[1] + uy * reach)
    return {'a': a, 'b': b, 'u': (ux, uy), 'ext': ext, 'text': at, 'size': (w, tall), 'inside': inside,
            'gap': half + DIM_TEXT_GAP, 'length': L}


def dimension_text_box(el, text, pad=0.0):
    """(x0, y0, x1, y1) of a linear dimension's text on the sheet."""
    lay = dimension_layout(el, text)
    (x, y), (w, tall) = lay['text'], lay['size']
    return (x - w / 2.0 - pad, y - tall / 2.0 - pad, x + w / 2.0 + pad, y + tall / 2.0 + pad)


def draw_dimension(sh, el, text, basic=None):
    """Linear dimension: extension lines, the dimension line with its arrows, and the value in the middle of the
    line, which is broken round it (dimension_layout).
    basic: the value to box, without the engineer's own text round it.
    """
    lay = dimension_layout(el, text)
    a, b, (ux, uy) = lay['a'], lay['b'], lay['u']
    for p, q in lay['ext']:
        sh.line(p, q, 'dim')
    tx, ty = lay['text']
    if lay['inside']:
        g = lay['gap']
        mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        sh.line(a, (mx - ux * g, my - uy * g), 'dim')
        sh.line((mx + ux * g, my + uy * g), b, 'dim')
        _arrow(sh, a, -ux, -uy)
        _arrow(sh, b, ux, uy)
    else:
        # too short for its value: the arrows outside, pointing in, and the value just past the far end
        sh.line((a[0] - ux * 7.0, a[1] - uy * 7.0), a, 'dim')
        sh.line(b, (b[0] + ux * (4.0 + DIM_TEXT_GAP), b[1] + uy * (4.0 + DIM_TEXT_GAP)), 'dim')
        if lay['length'] > 2.0 * ARROW_L:
            sh.line(a, b, 'dim')
        _arrow(sh, a, ux, uy)
        _arrow(sh, b, -ux, -uy)
    sh.txt(tx, ty, text, h=DIM_TEXT_H, bg=False)
    if basic:
        nlines = text.count('\n') + 1
        x0, x1, w = _boxed_part(text, basic)
        up = DIM_TEXT_H * 1.6 * (nlines - 1) / 2.0      # the value is on the first line
        hh = DIM_TEXT_H / 2 + 0.8
        sh.pl([(tx + x0 - w / 2, ty + up - hh), (tx + x1 - w / 2, ty + up - hh), (tx + x1 - w / 2, ty + up + hh),
               (tx + x0 - w / 2, ty + up + hh)], 'thin', closed=True)


def _boxed_part(text, value):
    """(x0, x1, w): where the box of a basic value starts and ends along the first line of `text`, and that line's
    width."""
    from .font import text_width_mm
    line = text.split('\n')[0]
    w = text_width_mm(line, DIM_TEXT_H)
    at = max(line.find(value), 0)
    start = text_width_mm(line[:at], DIM_TEXT_H) if at else 0.0
    return start - 0.8, start + text_width_mm(value, DIM_TEXT_H) + 0.8, w


def draw_hole_callout(sh, el, lines):
    """Hole callout text with a leader that ends in an arrow on the hole."""
    x, y = float(el['x']), float(el['y'])
    ax, ay = float(el['ax']), float(el['ay'])
    from .font import text_width_mm
    from .symbols import draw_lines, has_symbols, line_width
    h = DIM_TEXT_H
    wmax = max([line_width(t, h) if has_symbols(t) else text_width_mm(t, h) for t in lines] or [0])
    left = ax <= x
    if any(has_symbols(t) for t in lines):
        # Counterbore and countersink symbols are drawn as lines (the font has no glyph for them).
        draw_lines(sh, x + (1.0 if left else -1.0), y + 0.6, lines, h, ha='left' if left else 'right')
    else:
        sh.txt(x + (1.0 if left else -1.0), y + 0.6, '\n'.join(lines), h=h, ha='left' if left else 'right',
               va='bottom')
    shelf_end = x + (wmax + 2.0 if left else -(wmax + 2.0))
    sh.line((x, y), (shelf_end, y), 'dim')
    dx, dy = ax - x, ay - y
    d = math.hypot(dx, dy)
    if d > 0.5:
        leader(sh, [(ax, ay), (x, y)])


def draw_radial_dimension(sh, el, text, basic=None):
    """A diameter or radius dimension (ADR-135): a leader from the text through the centre side of the circle,
    the arrow on the rim, the text on a short shelf. el: x1, y1 (centre), r (sheet mm), tx, ty (text)."""
    cx, cy, r = float(el['x1']), float(el['y1']), float(el.get('r') or 0.0)
    tx, ty = float(el.get('tx', cx + r + 8.0)), float(el.get('ty', cy + r + 8.0))
    dx, dy = tx - cx, ty - cy
    d = math.hypot(dx, dy) or 1.0
    ux, uy = dx / d, dy / d
    rim = (cx + ux * r, cy + uy * r)
    if el.get('measure') == 'radius':
        # ISO 129-1: the line comes from the centre, the arrow touches the arc from inside.
        sh.line((cx, cy), (tx, ty), 'dim')
        _arrow(sh, rim, ux, uy)
    else:
        # A diameter on a leader: the arrow on the rim, pointing at the centre.
        leader(sh, [rim, (tx, ty)])
    _shelf_text(sh, tx, ty, text, ux >= 0)
    if basic:
        x0, x1, w = _boxed_part(text, basic)
        base = tx + 1.0 if ux >= 0 else tx - 1.0 - w
        y0 = ty + 0.6 + DIM_TEXT_H * 1.6 * text.count('\n')
        sh.pl([(base + x0, y0 - 0.6), (base + x1, y0 - 0.6), (base + x1, y0 + DIM_TEXT_H + 0.8),
               (base + x0, y0 + DIM_TEXT_H + 0.8)], 'thin', closed=True)


def angle_layout(el, text=None):
    """Where an angle dimension's arc and text go on the sheet: {c, R, a0, sweep, phi, text: (x, y), rays}.
    el: cx, cy (where the two lines cross), ends (each edge's ends, sheet mm), bis (the side, a direction),
    tx, ty (the text spot: its distance from the corner is the arc's radius), clear (the text stands off the arc by its own width too; absent: a
    drawing from before ADR-305)."""
    from .anchors import angle_sector
    from .font import text_width_mm
    cx, cy = float(el['cx']), float(el['cy'])
    dirs = []
    for e in el['ends']:
        dx, dy = float(e[2]) - float(e[0]), float(e[3]) - float(e[1])
        L = math.hypot(dx, dy) or 1.0
        dirs.append((dx / L, dy / L))
    tx, ty = float(el.get('tx', cx + 10.0)), float(el.get('ty', cy + 10.0))
    bis = el.get('bis') or [tx - cx, ty - cy]
    a0, sweep = angle_sector((cx, cy), dirs[0], dirs[1], bis)
    R = max(4.0, math.hypot(tx - cx, ty - cy))
    phi = math.atan2(ty - cy, tx - cx) % (2 * math.pi)
    p = phi if phi >= a0 else phi + 2 * math.pi
    if not a0 <= p <= a0 + sweep:
        p = a0 + sweep / 2.0      # text outside the side it measures: it sits on the arc's middle
    lift = DIM_TEXT_H * 0.9
    if el.get('clear'):
        lift = 1.2 + abs(math.cos(p)) * text_width_mm(text or '00.0°', DIM_TEXT_H) / 2 + abs(math.sin(p)) * DIM_TEXT_H / 2
    return {'c': (cx, cy), 'R': R, 'a0': a0, 'sweep': sweep, 'phi': p, 'dirs': dirs,
            'text': (cx + (R + lift) * math.cos(p), cy + (R + lift) * math.sin(p))}


def draw_angle_dimension(sh, el, text):
    """An angle between two lines (ADR-137): an arc round the corner across the side the engineer picked,
    arrows on both lines, extension lines where an edge stops short of the arc, the text level at the arc."""
    lay = angle_layout(el, text)
    (cx, cy), R, a0, sweep = lay['c'], lay['R'], lay['a0'], lay['sweep']
    n = max(8, int(math.degrees(sweep) / 3))
    pts = [(cx + R * math.cos(a0 + sweep * i / n), cy + R * math.sin(a0 + sweep * i / n)) for i in range(n + 1)]
    sh.pl(pts, 'dim')
    for ang, sign in ((a0, -1.0), (a0 + sweep, 1.0)):
        tip = (cx + R * math.cos(ang), cy + R * math.sin(ang))
        _arrow(sh, tip, -math.sin(ang) * sign, math.cos(ang) * sign)
        ray = (math.cos(ang), math.sin(ang))
        reach = None
        for e, (dx, dy) in zip(el['ends'], lay['dirs']):
            if abs(dx * ray[1] - dy * ray[0]) > 1e-6:
                continue
            s_ = [(float(e[0]) - cx) * ray[0] + (float(e[1]) - cy) * ray[1],
                  (float(e[2]) - cx) * ray[0] + (float(e[3]) - cy) * ray[1]]
            reach = max(max(s_), 0.0)
            break
        if reach is not None and R > reach + DIM_GAP:
            start = reach + DIM_GAP if reach > 0 else DIM_GAP
            far = R + DIM_EXT
            sh.line((cx + ray[0] * start, cy + ray[1] * start), (cx + ray[0] * far, cy + ray[1] * far), 'dim')
    x, y = lay['text']
    sh.txt(x, y, text, h=DIM_TEXT_H)


def _shelf_text(sh, x, y, text, right):
    from .font import text_width_mm
    from .symbols import draw_lines, has_symbols, line_width
    h = DIM_TEXT_H
    lines = str(text).split('\n')
    w = max([line_width(t, h) if has_symbols(t) else text_width_mm(t, h) for t in lines] or [0])
    end = x + (w + 2.0 if right else -(w + 2.0))
    sh.line((x, y), (end, y), 'dim')
    if any(has_symbols(t) for t in lines):
        draw_lines(sh, x + (1.0 if right else -1.0), y + 0.6, lines, h, ha='left' if right else 'right')
    else:
        sh.txt(x + (1.0 if right else -1.0), y + 0.6, '\n'.join(lines), h=h, ha='left' if right else 'right',
               va='bottom')


def draw_leader_note(sh, el, text):
    """A note on a leader (a chamfer, ADR-135): arrow at x1, y1, text on a shelf at tx, ty."""
    ax, ay = float(el['x1']), float(el['y1'])
    tx, ty = float(el.get('tx', ax + 8.0)), float(el.get('ty', ay + 8.0))
    dx, dy = ax - tx, ay - ty
    d = math.hypot(dx, dy)
    if d > 0.5:
        leader(sh, [(ax, ay), (tx, ty)])
    _shelf_text(sh, tx, ty, text, tx >= ax)


CENTER_OVER = 2.5    # a bolt circle's radial lines run this far past each hole
CMARK_FRAC = 0.6     # a centre mark's arm, as a part of the circle's radius on paper (handbuilt-cad DRAWING-RULES 15)
CMARK_MAX = 2.5      # and never longer than this, mm


def draw_center_mark(sh, x, y, r):
    """A centre mark: a small plain cross in the middle of a circle of paper radius `r`. It never reaches the circle
    and nothing is drawn outside it (ADR-167, handbuilt-cad `dwg.centermark`)."""
    arm = max(0.0, min(CMARK_FRAC * r, CMARK_MAX))
    if arm > 0:
        sh.line((x - arm, y), (x + arm, y), 'thin')
        sh.line((x, y - arm), (x, y + arm), 'thin')
