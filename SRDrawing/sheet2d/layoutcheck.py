"""Layout checks for the `check` command (ADR-121).

- Nothing touches the title block, tolerance block, rev log or border (handbuilt-cad DRAWING-RULES 13a,
  `dwg.layout_problems`; credit: handbuilt-cad, read-only, ADR-009).
- Balloons never overlap or crowd, and their leaders do not cross (DRAWING-RULES 27; counts as handbuilt-cad
  `asm.BalloonLog`).
Each problem is one warning line; export still works, as for every other check.
"""
import math
from .canvas import DIM_TEXT_H, TOL_W, balloon_radius, note_flag_box, revlog_rect
from .callouts import _through, balloon_counts
from .model import FRAME_MARGIN, TITLE_H, TITLE_W, item_of, layout_bom, note_number, table_rows, title_height

PAD = 0.05
TABLE_PAD = 0.3     # sheet mm a line may run into a table's edge
TABLES = {'bom': 'the BOM table', 'weld_table': 'the weld table', 'part_tables': 'the hole table'}


def keepouts(doc, sheet, index, width, height):
    """[(name, rect)]: the areas nothing may touch on this sheet (title block, tolerance block, rev log)."""
    from .revs import REVLOG_MAX_ROWS
    m = FRAME_MARGIN
    if index:
        from .formats import block_rects, template_for
        out = block_rects(template_for(doc, sheet.get('size') or 'B', continuation=True))
        if doc.draft:   # the draft stamp sits on top of the title block or strip
            out = [(n, (r[0], r[1], r[2], r[3] + 7.0) if n == 'the title block' else r) for n, r in out]
        return out
    top = m + title_height(doc, sheet)
    if doc.draft:
        top += 7.0
    out = [('the title block', (width - m - TITLE_W, m, width - m, top)),
           ('the tolerance block', (width - m - TITLE_W - TOL_W, m, width - m - TITLE_W, m + TITLE_H))]
    out.append(('the rev log', revlog_rect(table_rows(doc.revlog, REVLOG_MAX_ROWS), x1=width - m, y1=height - m)))
    return out


def bom_rect(seg):
    """(x0, y0, x1, y1) of one piece of the parts list, from `layout_bom`."""
    from .canvas import BOM_COLS, BOM_COLS_COMPACT
    wide = sum(BOM_COLS_COMPACT if seg.get('anchor') == 'bottom_left' else BOM_COLS)
    return seg['x1'] - wide, seg['bottom'], seg['x1'], seg['ytop']


def caption_box(doc, sheet, el):
    """(x0, y0, x1, y1) of the caption printed under a view (SCALE 1:2, SECTION A-A ...), or None."""
    from .annotate import view_caption
    from .canvas import VIEW_CAPTION_H, caption_height
    from .font import text_width_mm
    from .model import resolved_view, sheet_scale
    try:
        shown = resolved_view(doc, sheet, el)
        lines = view_caption(shown, sheet_scale(doc, sheet))
        x, y, w = float(shown['x']), float(shown['y']), float(shown['w'])
    except (KeyError, TypeError, ValueError):
        return None
    if not lines:
        return None
    heights = [caption_height(t) for t in lines]
    y -= float(shown.get('caption_drop') or 0.0)
    half = max(text_width_mm(t, hh, hh == VIEW_CAPTION_H) for t, hh in zip(lines, heights)) / 2.0 + 1.0
    return (x + w / 2 - half, y - 2.0 - sum(hh * 1.6 for hh in heights), x + w / 2 + half, y - 1.5)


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
        if kind == 'rev_mark':
            from .revmarks import box_of
            return box_of(float(el['x']), float(el['y']), el.get('rev') or '')
        if kind == 'note_flag':
            number = note_number(doc, el.get('note_key'))
            return note_flag_box(float(el['x']), float(el['y']), number if number is not None else 0,
                                 float(el['ax']) if el.get('ax') is not None else None)
        if kind == 'weld':
            from .weldment import box as weld_box, props_of
            return weld_box(el, props_of(doc))
        if kind == 'weld_table':
            from .weldment import table_size
            w, h = table_size(doc)
            return (float(el['x']), float(el['y']) - h, float(el['x']) + w, float(el['y']))
        if kind == 'weld_key':
            from .weldment import KEY_H, KEY_W
            return (float(el['x']), float(el['y']) - KEY_H, float(el['x']) + KEY_W, float(el['y']))
        if kind == 'dim':
            sheet = next((s for s in doc.sheets if any(e is el for e in s.get('elements') or [])), None)
            if el.get('measure') in ('diameter', 'radius', 'chamfer', 'angle'):
                from .smartdim import text_box
                return text_box(doc, sheet, el) if sheet is not None else None
            from .render import dimension_text
            return _dim_box(el, dimension_text(doc, sheet, el) if sheet is not None else None)
        if kind == 'hole':
            return _hole_box(doc, el)
    except (KeyError, TypeError, ValueError):
        return None
    return None


EXT_ROOM = 9.0      # how much of an extension line counts as the dimension's own room (autodims.DIM_OFF)


def _dim_box(el, text=None):
    """The room a linear dimension takes: its points, its line and its text (canvas.dimension_layout)."""
    from .canvas import dimension_layout
    if text is None:
        text = '0000.00' + ('\n0' if el.get('below') else '')
    lay = dimension_layout(el, text)
    (tx, ty), (w, tall) = lay['text'], lay['size']
    xs = [lay['a'][0], lay['b'][0], tx - w / 2.0, tx + w / 2.0]
    ys = [lay['a'][1], lay['b'][1], ty - tall / 2.0, ty + tall / 2.0]
    for _start, end in lay['ext']:
        # the last stretch of each extension line: an overall size measures from the real edge, which can lie far
        # inside its view (ADR-218), and the whole line would close the view to everything else
        back = min(range(2), key=lambda i: math.hypot(end[0] - lay['ab'[i]][0], end[1] - lay['ab'[i]][1]))
        tip = lay['ab'[back]]
        d = math.hypot(_start[0] - tip[0], _start[1] - tip[1])
        k = min(1.0, EXT_ROOM / d) if d > 1e-9 else 0.0
        xs.append(tip[0] + (_start[0] - tip[0]) * k)
        ys.append(tip[1] + (_start[1] - tip[1]) * k)
    return (min(xs), min(ys), max(xs), max(ys))


def _hole_box(doc, el):
    from .font import text_width_mm
    from .render import hole_lines
    lines = hole_lines(doc, el)
    x, y = float(el['x']), float(el['y'])
    from .symbols import has_symbols, line_width
    wmax = max([line_width(t, DIM_TEXT_H) if has_symbols(t) else text_width_mm(t, DIM_TEXT_H)
                for t in lines] or [0]) + 2.0
    tall = 0.6 + DIM_TEXT_H * 1.6 * max(1, len(lines))
    left = float(el['ax']) <= x
    return (x, y, x + wmax, y + tall) if left else (x - wmax, y, x, y + tall)


def _touches(a, b):
    return a[0] < b[2] - PAD and b[0] < a[2] - PAD and a[1] < b[3] - PAD and b[1] < a[3] - PAD


def clear_of_blocks(doc, el):
    """(dx, dy): the smallest move that takes a view and its caption off the title block, tolerance block, rev log and
    border (ADR-190). (0, 0) when it is clear, or when no move of up to four steps clears it."""
    from .model import _sheet_wh
    index, sheet = next((i, s) for i, s in enumerate(doc.sheets) if any(e.get('id') == el['id'] for e in s.get('elements') or []))
    width, height = _sheet_wh(doc, sheet)
    m = FRAME_MARGIN
    box, cap = element_box(doc, el), caption_box(doc, sheet, el)
    if cap:
        box = (min(box[0], cap[0]), min(box[1], cap[1]), max(box[2], cap[2]), max(box[3], cap[3]))
    room = (m + 1.0, m + 1.0, width - m - 1.0, height - m - 1.0)
    if box[2] - box[0] > room[2] - room[0] or box[3] - box[1] > room[3] - room[1]:
        return 0.0, 0.0
    zones = [r for _n, r in keepouts(doc, sheet, index, width, height)]
    dx = max(room[0] - box[0], 0.0) + min(room[2] - box[2], 0.0)
    dy = max(room[1] - box[1], 0.0) + min(room[3] - box[3], 0.0)
    for _ in range(4):
        now = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
        hit = next((z for z in zones if _touches(now, z)), None)
        if hit is None:
            return round(dx, 4), round(dy, 4)
        moves = [(hit[0] - now[2] - 1.0, 0.0), (hit[2] - now[0] + 1.0, 0.0),
                 (0.0, hit[1] - now[3] - 1.0), (0.0, hit[3] - now[1] + 1.0)]
        inside = [(mx, my) for mx, my in moves if now[0] + mx >= room[0] - PAD and now[2] + mx <= room[2] + PAD
                  and now[1] + my >= room[1] - PAD and now[3] + my <= room[3] + PAD]
        if not inside:
            break
        mx, my = min(inside, key=lambda q: abs(q[0]) + abs(q[1]))
        dx, dy = dx + mx, dy + my
    return 0.0, 0.0


def layout_warnings(doc):
    """Warnings for every item that touches the title block, tolerance block, rev log or border."""
    from .formats import box_problems, template_for
    from .model import _sheet_wh, resolved_title
    out = []
    if any(el.get('type') == 'flat_item' for sheet in doc.sheets for el in sheet.get('elements') or []):
        from .flatsheet import column_bottom
        from .sheetmetal import state
        st = state(doc.properties)
        if st and st['blank'] and column_bottom(st) < FRAME_MARGIN + 10.0 + (7.0 if doc.draft or st['mode'] == 'draft' else 0.0):
            out.append('the tables on the flat pattern sheet run into the title strip')
    for index, sheet in enumerate(doc.sheets):
        width, height = _sheet_wh(doc, sheet)
        zones = keepouts(doc, sheet, index, width, height)
        template = template_for(doc, sheet.get('size') or 'B', continuation=index > 0)
        out += ['title block on sheet %d: %s' % (index + 1, p) for p in box_problems(
            template, resolved_title(doc, sheet, index + 1, len(doc.sheets)), index + 1, len(doc.sheets))]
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


def _crosses(p, q, r):
    """True when the line p - q has a point inside the rectangle r."""
    lo, hi = 0.0, 1.0
    for k in (0, 1):
        d = q[k] - p[k]
        if abs(d) < 1e-9:
            if not r[k] < p[k] < r[k + 2]:
                return False
            continue
        a, b = sorted(((r[k] - p[k]) / d, (r[k + 2] - p[k]) / d))
        lo, hi = max(lo, a), min(hi, b)
    return lo < hi


def printed_on_blocks(doc, rendered=None):
    """[(sheet, element or None, its first words there, [names])]: what prints on the title block, tolerance block, rev
    log, border or a table that is not its own (handbuilt-cad `dwg.layout_problems`, DRAWING-RULES 13a, ADR-289, ADR-336). It goes by the lines and letters
    themselves, not by the frames round them, so an empty corner of a view is no hit. The room of the draft number does
    not count: the vault's PDF has none. rendered: the sheets of `render_sheets`, when they are drawn already."""
    from .draftcheck import _printed
    from .formats import block_rects, template_for
    from .model import _sheet_wh
    from .render import render_sheets
    from .revs import REVLOG_MAX_ROWS
    out, m = [], FRAME_MARGIN
    for index, (sheet, canvas) in enumerate(zip(doc.sheets, render_sheets(doc) if rendered is None else rendered)):
        width, height = _sheet_wh(doc, sheet)
        zones = block_rects(template_for(doc, sheet.get('size') or 'B', continuation=index > 0))
        if index == 0:
            zones.append(('the rev log', revlog_rect(table_rows(doc.revlog, REVLOG_MAX_ROWS), x1=width - m, y1=height - m)))
        zones = [(name, (r[0] + PAD, r[1] + PAD, r[2] - PAD, r[3] - PAD)) for name, r in zones]
        tables = [(TABLES.get(own.get('type'), 'a table'), (r[0] + TABLE_PAD, r[1] + TABLE_PAD, r[2] - TABLE_PAD, r[3] - TABLE_PAD), own)
                  for r, own in zip(canvas.tables, canvas.table_of)]
        found = {}
        ends = canvas.drawn[1:] + [(len(canvas.items), None)]
        for (first, el), (end, _next) in zip(canvas.drawn, ends):
            solid = zones + [(name, r) for name, r, own in tables if own is not el]
            for it in canvas.items[first:end]:
                if it[0] == 'tx' and it[3].strip():
                    box, runs = _printed(it), None
                elif it[0] in ('pl', 'tri') and it[1]:
                    xs, ys = [p[0] for p in it[1]], [p[1] for p in it[1]]
                    box = (min(xs), min(ys), max(xs), max(ys))
                    pts = it[1] + it[1][:1] if it[0] == 'tri' or it[3] else it[1]
                    runs = list(zip(pts, pts[1:]))
                else:
                    continue
                hits = [name for name, r in solid if box[0] < r[2] and r[0] < box[2] and box[1] < r[3] and r[1] < box[3]
                        and (runs is None or any(_crosses(p, q, r) for p, q in runs))]
                if box[0] < m - PAD or box[1] < m - PAD or box[2] > width - m + PAD or box[3] > height - m + PAD:
                    hits.append('the border')
                if hits:
                    row = found.setdefault(id(el), [sheet, el, '', []])
                    if it[0] == 'tx' and not row[2]:
                        row[2] = ' '.join(it[3].split())
                    row[3] += [h for h in hits if h not in row[3]]
        out += [tuple(row) for row in found.values()]
    return out


def balloon_warnings(doc):
    """Warnings for balloons that overlap, leader tips closer than 2.4 mm, leaders that cross or run through another
    balloon, and leaders over the parts list (ADR-292), per view."""
    out, segments = [], layout_bom(doc)['segments']
    for index, sheet in enumerate(doc.sheets):
        tables = [bom_rect(seg) for seg in segments if seg.get('sheet') == sheet.get('id') and seg.get('rows')]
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
            through = sum(any(o is not p and _through(p, o, radius) for o in placed) for p in placed)
            if through:
                out.append('%s: %d balloon leader(s) run through another balloon' % (where, through))
            over = [el for el, p in zip(els, placed) if any(_crosses(p[:2], p[2:], t) for t in tables)]
            if over:
                items = sorted({str(item_of(doc, el.get('bom_key')) or '?') for el in over}, key=lambda t: (len(t), t))
                out.append('%s: the leader of balloon %s runs over the parts list' % (where, ', '.join(items)))
    return out
