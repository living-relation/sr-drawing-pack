"""Layout checks for the `check` command (ADR-121).

- Nothing touches the title block, tolerance block, rev log or border (handbuilt-cad DRAWING-RULES 13a,
  `dwg.layout_problems`; credit: handbuilt-cad, read-only, ADR-009).
- Balloons never overlap or crowd, and their leaders do not cross (DRAWING-RULES 27; counts as handbuilt-cad
  `asm.BalloonLog`).
Each problem is one warning line; export still works, as for every other check.
"""
from .canvas import DIM_TEXT_H, TOL_W, balloon_radius, revlog_rect
from .callouts import balloon_counts
from .model import FRAME_MARGIN, TITLE_H, TITLE_W, item_of, table_rows, title_height

PAD = 0.05
FLAG_R = 4.2


def keepouts(doc, sheet, index, width, height):
    """[(name, rect)]: the areas nothing may touch on this sheet (title block, tolerance block, rev log)."""
    from .revs import REVLOG_MAX_ROWS
    m = FRAME_MARGIN
    top = m + title_height(doc, sheet)
    if index == 0 and doc.draft:
        top += 7.0
    out = [('the title block', (width - m - TITLE_W, m, width - m, top)),
           ('the tolerance block', (width - m - TITLE_W - TOL_W, m, width - m - TITLE_W, m + TITLE_H))]
    if index == 0:
        out.append(('the rev log', revlog_rect(table_rows(doc.revlog, REVLOG_MAX_ROWS), x1=width - m, y1=height - m)))
    return out


def element_box(doc, el):
    """(x0, y0, x1, y1) a placed item covers on the sheet, or None for one this check does not judge."""
    kind = el.get('type')
    try:
        if kind == 'view':
            x, y, w, h = (float(el[k]) for k in ('x', 'y', 'w', 'h'))
            return (x, y, x + w, y + h)
        if kind == 'balloon':
            number = item_of(doc, el.get('bom_key'))
            r = balloon_radius(number if number is not None else 0)
            return (float(el['x']) - r, float(el['y']) - r, float(el['x']) + r, float(el['y']) + r)
        if kind == 'note_flag':
            return (float(el['x']) - FLAG_R, float(el['y']) - FLAG_R, float(el['x']) + FLAG_R, float(el['y']) + FLAG_R)
        if kind == 'dim':
            return _dim_box(el)
        if kind == 'hole':
            return _hole_box(doc, el)
    except (KeyError, TypeError, ValueError):
        return None
    return None


def _dim_box(el):
    x1, y1, x2, y2 = (float(el[k]) for k in ('x1', 'y1', 'x2', 'y2'))
    off = float(el.get('offset') or 10.0)
    orient = el.get('orient') or 'aligned'
    text = DIM_TEXT_H * 1.6 + 1.5
    if orient == 'h':
        ly = max(y1, y2) + off if off >= 0 else min(y1, y2) + off
        return (min(x1, x2), min(y1, y2, ly) - (0 if off >= 0 else 0.5), max(x1, x2), max(y1, y2, ly + text))
    if orient == 'v':
        lx = min(x1, x2) - off if off >= 0 else max(x1, x2) - off
        return (min(x1, x2, lx - text), min(y1, y2), max(x1, x2, lx), max(y1, y2))
    return (min(x1, x2) - text, min(y1, y2) - text, max(x1, x2) + text, max(y1, y2) + text)


def _hole_box(doc, el):
    from .annotate import hole_callout_lines
    from .font import text_width_mm
    lines = hole_callout_lines(el, doc.hole_tol, doc.properties)
    x, y = float(el['x']), float(el['y'])
    wmax = max([text_width_mm(t, DIM_TEXT_H) for t in lines] or [0]) + 2.0
    tall = 0.6 + DIM_TEXT_H * 1.6 * max(1, len(lines))
    left = float(el['ax']) <= x
    return (x, y, x + wmax, y + tall) if left else (x - wmax, y, x, y + tall)


def _touches(a, b):
    return a[0] < b[2] - PAD and b[0] < a[2] - PAD and a[1] < b[3] - PAD and b[1] < a[3] - PAD


def layout_warnings(doc):
    """Warnings for every item that touches the title block, tolerance block, rev log or border."""
    from .model import _sheet_wh
    out = []
    for index, sheet in enumerate(doc.sheets):
        width, height = _sheet_wh(doc, sheet)
        zones = keepouts(doc, sheet, index, width, height)
        m = FRAME_MARGIN
        for el in sheet.get('elements') or []:
            box = element_box(doc, el)
            if box is None:
                continue
            what = '%s %s' % (el.get('type'), el.get('id'))
            for name, rect in zones:
                if _touches(box, rect):
                    out.append('%s on sheet %d touches %s' % (what, index + 1, name))
            if box[0] < m - PAD or box[1] < m - PAD or box[2] > width - m + PAD or box[3] > height - m + PAD:
                out.append('%s on sheet %d touches the border' % (what, index + 1))
    return out


def balloon_warnings(doc):
    """Warnings for balloons that overlap, leader tips closer than 2.4 mm, and leaders that cross, per view."""
    out = []
    for index, sheet in enumerate(doc.sheets):
        by_view = {}
        for el in sheet.get('elements') or []:
            if el.get('type') == 'balloon':
                by_view.setdefault(el.get('view') or '', []).append(el)
        for view, els in by_view.items():
            placed = [(float(e['x']), float(e['y']), float(e['ax']), float(e['ay'])) for e in els]
            radius = max(balloon_radius(item_of(doc, e.get('bom_key')) or 0) for e in els)
            counts = balloon_counts(placed, radius)
            where = 'sheet %d%s' % (index + 1, (' view %s' % view) if view else '')
            for key, words in (('overlaps', 'balloon pair(s) overlap'), ('crowded', 'leader tip pair(s) closer than 2.4 mm'),
                               ('crossings', 'balloon leader pair(s) cross')):
                if counts[key]:
                    out.append('%s: %d %s' % (where, counts[key], words))
    return out
