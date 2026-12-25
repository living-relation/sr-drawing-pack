"""What the local sheet editor draws.

Coordinates in the scene boxes are millimetres, origin at the bottom left,
the same as the sheet. The SVG uses the same numbers with y flipped so the
page is right side up in a browser.

Every primitive is drawn. Centerlines and hidden lines are not dropped and
are not turned into something else.
"""
import math

from .canvas import BALLOON_R, STY, bom_header_height, bom_row_cells, bom_row_height
from .commands import execute
from .font import text_width_mm
from .model import DrawingDocument, _bom_colw, _bom_text_h, bom_regions, layout_bom, size_of
from .render import dimension_text, render_sheets
from .suggest import status_bar
from .annotate import TEXT_FIELDS, hole_callout_lines
from .bomlink import NO_NUMBER, numberless

NO_NUMBER_RED = '#c62828'

# A highlight drawn over the sheet. It does not replace any line.
MARK = '#c98400'


def build_scene(document, sheet_id=None, selected_key=None, look=None):
    """JSON for one sheet: the SVG, BOM hit boxes, the selection, and suggestions. look: called with the drawing and its
    drawn sheets, so a check need not draw them again."""
    doc = document if isinstance(document, DrawingDocument) else DrawingDocument.from_dict(document)
    if not doc.sheets:
        raise ValueError('the drawing has no sheets')
    sheet = _sheet(doc, sheet_id)
    spec = size_of(doc, sheet.get('size') or 'B')
    width, height = float(spec['width']), float(spec['height'])
    rendered = render_sheets(doc)
    if look is not None:
        look(doc, rendered)
    canvas = rendered[doc.sheets.index(sheet)]
    pieces = piece_geometry(doc, sheet.get('id'))
    selection = _selection(doc, selected_key)
    marks = _marks(selection, sheet.get('id'))
    marks['boxes'] = _mark_boxes(sheet, marks)
    svg = render_svg(canvas.items, width, height, pieces, marks, _balloon_hits(doc, sheet))
    dims, callouts = _readouts(doc, sheet)
    from .partdims import readouts as ordinate_readouts     # ADR-160
    from .ownsize import readouts as size_readouts     # ADR-295
    from .weldment import summary as weldment_summary, symbols as weld_symbols     # ADR-161
    return {
        'ordinates': ordinate_readouts(doc, sheet),
        'sizes': size_readouts(doc, sheet),
        'sheet': {'id': sheet.get('id'), 'name': sheet.get('name') or '', 'width': width, 'height': height,
                  'size': sheet.get('size') or 'B'},
        'sheet_sizes': sheet_sizes(doc),       # the editor's Sheet size list (ADR-221)
        'sheets': [{'id': s.get('id'), 'name': s.get('name') or ''} for s in doc.sheets],
        'svg': svg,
        'pieces': pieces,
        'bom': [_bom_row(r, pieces) for r in doc.bom],
        'selection': selection,
        'status_bar': status_bar(doc.suggestions),
        'suggestions': [dict(s) for s in doc.suggestions if s.get('status', 'open') == 'open'],
        'dimensions': dims,
        'callouts': callouts,
        'text_notes': _text_notes(sheet),
        'numbered_notes': _numbered_notes(doc, sheet),
        'welds': weld_symbols(doc, sheet),
        'weldment': weldment_summary(doc),
        'views': _views(doc, sheet),
        'revisions': _revisions(doc, sheet),
    }


def _revisions(doc, sheet):
    """The editor's Revisions panel and rev-marker hits (ADR-098, ADR-148)."""
    from .revmarks import (box_of, cmd_new_rev_info, draft_letters, mark_xy, markable_letters, missing, needed_letters,
                           open_letter)
    drafts = draft_letters(doc)
    marks = []
    for el in sheet.get('elements') or []:
        if el.get('type') == 'rev_mark':
            x, y = mark_xy(doc, sheet, el)
            marks.append({'id': el.get('id'), 'rev': el.get('rev'), 'x': x, 'y': y,
                          'box': list(box_of(x, y, el.get('rev') or '')), 'pin': (el.get('pin') or {}).get('kind')})
    rows = [{'rev': e.rev, 'desc': e.desc, 'by': e.by, 'date': e.date, 'draft': e.rev in drafts} for e in doc.revlog]
    return {'rows': rows, 'marks': marks, 'needed': needed_letters(doc), 'missing': missing(doc),
            'markable': markable_letters(doc), 'open': open_letter(doc) or '',
            'current': doc.properties.get('rev') or '', 'new_rev': cmd_new_rev_info(doc, {})}


def _views(doc, sheet):
    """Scale controls: the sheet scale, each view's own scale, and the standard list."""
    from .model import resolved_view, sheet_scale
    from .engines import PRESETS, default_quality, mode_label, small_part_pct
    from .viewsheet import STD_SCALES, min_line_mm, small_feature_mm
    sc = sheet_scale(doc, sheet)
    rows = []
    for el in sheet.get('elements') or []:
        if el.get('type') != 'view':
            continue
        shown = resolved_view(doc, sheet, el)
        rows.append({
            'id': el.get('id'),
            'label': el.get('label') or el.get('id'),
            'kind': el.get('kind') or 'standard',
            'scale': el.get('scale') or None,
            'shown': shown.get('scale') or sc,
            'generated': bool(el.get('geom')),
        })
    return {
        'sheet_scale': sc,
        'options': [label for _v, label in STD_SCALES],
        'views': rows,
        'min_line_mm': min_line_mm(doc.properties),
        'small_feature_mm': small_feature_mm(doc.properties),
        'small_part_pct': small_part_pct(doc.properties.get('small_part_pct')),
        'preset': default_quality(doc.properties),
        'new_style': doc.properties.get('new_view_style') or '',
        'new_scale': doc.properties.get('new_view_scale') or '',
        'presets': [[q, mode_label(q)] for q in PRESETS],
    }


def sheet_sizes(doc):
    """[[key, label]] of the sheet sizes a drawing can take: the standard ones, then the drawing's own."""
    from .formats import SIZES
    out = [[key, spec[2]] for key, spec in SIZES.items()]
    return out + [[key, key] for key in sorted(doc.sizes) if key not in SIZES]


def piece_geometry(doc, sheet_id):
    """BOM pieces on one sheet, with a box for the header and for each row."""
    if isinstance(doc, dict):
        doc = DrawingDocument.from_dict(doc)
    layout = layout_bom(doc)
    regions = {el.get('id'): el for _s, el in bom_regions(doc)}
    first = None
    for el in regions.values():
        first = el
        break
    rows = {r.get('key'): r for r in doc.bom}
    out = []
    from .weldment import table as cut_table
    cut = cut_table(doc.properties)
    for seg in layout['segments']:
        if seg.get('sheet') != sheet_id or not seg.get('rows'):
            continue
        el = regions.get(seg.get('id')) or {}
        continued = bool(seg.get('continued'))
        h = _bom_text_h(el, first, continued)
        colw = _bom_colw(el, first, continued, cut)
        x1 = float(seg['x1'])
        top = float(seg['ytop'])
        x0 = x1 - sum(colw)
        header = bom_header_height(h, continued)
        boxes = []
        up = bool(seg.get('up'))       # header at the bottom, rows stacked upward (ADR-221)
        band = header - (h * 2.1 if continued else 0.0)       # the column heads without the "continued" line
        head_y0 = float(seg['bottom']) if up else top - header
        y = float(seg['bottom']) + band if up else top - header
        for key in seg['rows']:
            row = rows.get(key) or {}
            hh, _wrapped = bom_row_height(cut[3](row) if cut else bom_row_cells(row), colw, h)
            if up:
                y += hh
            boxes.append({
                'key': key,
                'item': row.get('item'),
                'pn': row.get('pn') or '',
                'desc': row.get('desc') or '',
                'x0': x0, 'y0': y - hh, 'x1': x1, 'y1': y,
                # The MFR P/N cell (column 5), its text height, and the ADR-134 marks the editor draws on it.
                'mfr_x0': None if cut else x0 + sum(colw[:4]), 'mfr_x1': None if cut else x0 + sum(colw[:5]), 'text_h': h,
                'mfr_edited': bool(row.get('mfr_edited')),
                'review': (row.get('review') or {}).get('state'),
                'no_number': numberless(row.get('pn'), row.get('mfr')),
                'pn_x0': None if cut else x0 + sum(colw[:2]), 'pn_x1': None if cut else x0 + sum(colw[:3]),
            })
            if not up:
                y -= hh
        out.append({
            'id': seg.get('id'),
            'sheet': seg.get('sheet'),
            'anchor': seg.get('anchor'),
            'x0': x0, 'y0': float(seg['bottom']), 'x1': x1, 'y1': top,
            'x1_edge': x1, 'ytop': top,
            'header': {'x0': x0, 'y0': head_y0, 'x1': x1, 'y1': head_y0 + (band if up else header)},
            'up': up,
            'rows': boxes,
        })
    return out


def render_svg(items, width, height, pieces=None, marks=None, balloons=None):
    """SVG text for one sheet. `items` are the canvas primitives, unchanged."""
    pieces = pieces or []
    marks = marks or {}
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %.3f %.3f" preserveAspectRatio="xMidYMid meet">'
        % (width, height),
        '<rect width="%.3f" height="%.3f" fill="#ffffff"/>' % (width, height),
    ]
    for it in items:
        if it[0] == 'wm':
            parts.append(_wm(it, height))
    for box in _under_marks(pieces, marks):
        parts.append(_box(box, height, 'fill="%s" fill-opacity="0.35" stroke="none"' % MARK))
    run_sty, run_d = None, []
    for it in items:
        if it[0] == 'wm':
            continue
        if it[0] == 'pl' and len(it[1]) >= 2:
            # Lines in a row with one style share one path: a real view is tens of thousands of lines.
            if it[2] != run_sty and run_d:
                parts.append(_path(''.join(run_d), height, run_sty))
                run_d = []
            run_sty = it[2]
            run_d.append(_d(it[1], height, it[3]))
            continue
        if run_d:
            parts.append(_path(''.join(run_d), height, run_sty))
            run_d = []
        parts.append(_item(it, height))
    if run_d:
        parts.append(_path(''.join(run_d), height, run_sty))
    for box in _over_marks(pieces, marks):
        parts.append(box if isinstance(box, str) else _box(
            box, height, 'fill="none" stroke="%s" stroke-width="1.1" data-highlight="%s"' % (MARK, _esc(box.get('id') or ''))))
    for el in balloons or []:
        parts.append(_balloon_hit(el, height))
    for piece in pieces:
        head = piece['header']
        parts.append(_hit(head, height, {
            'data-drag': piece['id'],
            'data-x1': '%.4f' % piece['x1_edge'],
            'data-ytop': '%.4f' % piece['ytop'],
        }))
        for row in piece['rows']:
            parts.extend(_row_marks(row, height))
            parts.append(_hit(row, height, {'data-key': row['key'], 'data-piece': piece['id']},
                              title=_row_tip(row)))
    parts.append('</svg>')
    return ''.join(parts)


def _sheet(doc, sheet_id):
    if sheet_id is None:
        return doc.sheets[0]
    for sheet in doc.sheets:
        if sheet.get('id') == sheet_id:
            return sheet
    raise ValueError('no sheet %r' % sheet_id)


def _selection(doc, key):
    if not key:
        return None
    try:
        return execute(doc.to_dict(), 'select_bom_row', {'key': key})['result']
    except ValueError:
        return None


def _marks(selection, sheet_id):
    if not selection:
        return {'views': set(), 'balloons': set(), 'row': None}
    views, balloons = set(), set()
    for hit in selection.get('highlight') or []:
        if hit.get('sheet') != sheet_id:
            continue
        if hit.get('type') == 'view':
            views.add(hit.get('element'))
        elif hit.get('type') == 'balloon':
            balloons.add(hit.get('element'))
    return {'views': views, 'balloons': balloons, 'row': selection.get('key')}


def _bom_row(row, pieces):
    on_sheet = False
    for piece in pieces:
        if any(r['key'] == row.get('key') for r in piece['rows']):
            on_sheet = True
    return {
        'key': row.get('key'),
        'item': row.get('item'),
        'pn': row.get('pn') or '',
        'desc': row.get('desc') or '',
        'mfr': row.get('mfr') or '',
        'mat': row.get('mat') or '',
        'on_sheet': on_sheet,
        'mfr_edited': bool(row.get('mfr_edited')),
        'review': (row.get('review') or {}).get('state'),
        'no_number': numberless(row.get('pn'), row.get('mfr')),
    }


def _numbered_notes(doc, sheet):
    """The sheet's numbered notes as they print, the box of its notes block and its flags (ADR-180)."""
    from .layoutcheck import element_box
    from .model import home_sheet, notes_with_auto, sheet_notes
    typed = {n.get('key') for n in sheet_notes(doc, sheet.get('id'))}
    els = sheet.get('elements') or []
    block = next((e for e in els if e.get('type') == 'notes'), None)
    printed = notes_with_auto(doc, sheet) if block or sheet.get('id') == home_sheet(doc) else []
    flags = []
    for el in els:
        box = element_box(doc, el) if el.get('type') == 'note_flag' else None
        if box:
            flags.append({'id': el['id'], 'key': el.get('note_key'), 'box': [round(float(v), 3) for v in box],
                          'tip': [float(el['ax']), float(el['ay'])]})
    box = None
    if block and printed:
        from .canvas import Sheet, draw_notes
        x, y, w = float(block['x']), float(block['y']), float(block.get('width') or 136)
        box = [x, draw_notes(Sheet(), x, y, printed, h=float(block.get('text_h') or 2.6), width=w), x + w, y]
    return {'rows': [{'key': n.get('key'), 'text': n.get('text') or '', 'number': i, 'auto': n.get('key') not in typed}
                     for i, n in enumerate(printed, 1)], 'flags': flags, 'block': block and block.get('id'), 'box': box}


def _text_notes(sheet):
    """Rich-text notes (ADR-141): their box for picking, their paragraphs for the editor and their leader."""
    from .richtext import note_box, plain_text
    out = []
    for el in sheet.get('elements') or []:
        if el.get('type') != 'text_note':
            continue
        try:
            box = note_box(el)
        except (KeyError, TypeError, ValueError):
            continue
        anchor = (el.get('anchors') or {}).get('a') or {}
        out.append({'id': el.get('id'), 'box': [round(float(v), 3) for v in box], 'x': float(el['x']),
                    'y': float(el['y']), 'h': float(el.get('h') or 3.0), 'width': float(el.get('width') or 0.0),
                    'paras': el.get('paras') or [], 'text': plain_text(el.get('paras')),
                    'leader': [float(el['ax']), float(el['ay'])] if el.get('ax') is not None else None,
                    'tied': bool(anchor), 'on': anchor.get('kind'), 'lost': bool(anchor.get('lost'))})
    return out


def _readouts(doc, sheet):
    """Dimensions and hole callouts of the sheet: their text, the box a click picks them by, their unit settings
    and whether they lost their model geometry (ADR-135)."""
    from .ownsize import part_rows
    from .smartdim import size_parts, text_box
    dims, callouts = [], []
    for el in sheet.get('elements') or []:
        if el.get('type') not in ('dim', 'hole'):
            continue
        try:
            box = text_box(doc, sheet, el)
        except (KeyError, TypeError, ValueError):
            box = None
        if el.get('type') == 'hole':
            spot = (el.get('x'), el.get('y'))
        elif el.get('measure') in ('diameter', 'radius', 'chamfer'):
            spot = (el.get('tx'), el.get('ty'))
        else:
            spot = ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0) if box else (None, None)
        common = {
            'id': el.get('id'),
            'spot': [round(float(v), 3) for v in spot] if None not in spot else None,
            'box': [round(float(v), 3) for v in box] if box else None,
            'lost': any(a.get('lost') for a in (el.get('anchors') or {}).values()),
            'tied': bool(el.get('anchors')),
        }
        parts = size_parts(doc, el)
        common['parts'] = part_rows(el, parts)
        common.update({k: el.get(k) or '' for k in TEXT_FIELDS})
        if el.get('type') == 'dim':
            ends = {k: (a.get('cond') or 'center') for k, a in (el.get('anchors') or {}).items()
                    if a.get('kind') in ('circle', 'arc', 'ellipse', 'center')}
            dims.append(dict(common, text=dimension_text(doc, sheet, el), measure=el.get('measure') or 'linear',
                             alt_units=el.get('alt_units') or '', decimals=el.get('decimals'),
                             alt_decimals=el.get('alt_decimals'),
                             arc_ends=ends if (el.get('measure') or 'linear') == 'linear' else {}))
        else:
            callouts.append(dict(common, text='\n'.join(hole_callout_lines(el, doc.properties))))
    return dims, callouts


def _under_marks(pieces, marks):
    key = marks.get('row')
    if not key:
        return []
    boxes = []
    for piece in pieces:
        for row in piece['rows']:
            if row['key'] == key:
                boxes.append(dict(row, id=key))
    return boxes


def _mark_boxes(sheet, marks):
    """Stroke boxes for highlighted views and balloons. The geometry under them stays."""
    boxes = []
    for el in sheet.get('elements') or []:
        if el.get('type') == 'view' and el.get('id') in marks['views']:
            pad = 1.2
            boxes.append({
                'id': el.get('id'),
                'x0': float(el['x']) - pad,
                'y0': float(el['y']) - pad,
                'x1': float(el['x']) + float(el['w']) + pad,
                'y1': float(el['y']) + float(el['h']) + pad,
            })
        elif el.get('type') == 'balloon' and el.get('id') in marks['balloons']:
            r = BALLOON_R + 1.6
            boxes.append({
                'id': el.get('id'),
                'x0': float(el['x']) - r,
                'y0': float(el['y']) - r,
                'x1': float(el['x']) + r,
                'y1': float(el['y']) + r,
            })
    return boxes


def _over_marks(pieces, marks):
    """Strokes only. The sheet lines underneath stay."""
    out = list(marks.get('boxes') or [])
    key = marks.get('row')
    for piece in pieces:
        for row in piece['rows']:
            if row['key'] == key:
                out.append(dict(row, id=key))
    return out


def _item(it, height):
    kind = it[0]
    if kind == 'pl':
        _k, pts, sty, closed = it
        return _poly(pts, height, sty, closed)
    if kind == 'tri':
        return _poly(it[1], height, None, True, fill='#111111')
    if kind == 'tx':
        return _text(it, height)
    if kind == 'it':
        # Italic note text (ADR-141): the same 12 degree slant as the PDF.
        _k, x, y, text, h, bold = it
        return ('<text x="0" y="0" transform="translate(%.3f %.3f) skewX(-12)" font-family="DejaVu Sans" '
                'font-size="%.3f" font-weight="%s" fill="#111111" text-anchor="start" dominant-baseline="alphabetic">'
                '%s</text>' % (x, height - y, float(h) / 0.72, '700' if bold else '400', _esc(text)))
    if kind == 'im':
        _k, x, y, w, h, data, _typ = it
        return (
            '<image x="%.3f" y="%.3f" width="%.3f" height="%.3f" href="%s"/>'
            % (x, height - (y + h), w, h, _esc(data)))
    if kind == 'sh':
        from .picture import data_uri
        _k, x, y, w, h, pic = it
        return (
            '<image x="%.3f" y="%.3f" width="%.3f" height="%.3f" preserveAspectRatio="none" '
            'pointer-events="none" href="%s"/>' % (x, height - (y + h), w, h, data_uri(pic)))
    return ''


def _poly(pts, height, sty, closed, fill='none'):
    if len(pts) < 2:
        return ''
    return _path(_d(pts, height, closed), height, sty, fill)


def _d(pts, height, closed):
    d = ['M %.3f %.3f' % (pts[0][0], height - pts[0][1])]
    for x, y in pts[1:]:
        d.append(' L %.3f %.3f' % (x, height - y))
    if closed:
        d.append(' Z')
    return ''.join(d) + ' '


def _path(d, height, sty, fill='none'):
    if sty is None:
        width, dash = 0.2, None
        cap = 'round'
    else:
        width, dash = STY.get(sty, STY['thin'])
        cap = 'butt' if sty == 'dim' else 'round'
    d = d.rstrip()
    dash_attr = ''
    if dash:
        dash_attr = ' stroke-dasharray="%s"' % ' '.join('%.3f' % n for n in dash)
    stroke = 'none' if fill != 'none' else '#111111'
    return '<path d="%s" fill="%s" stroke="%s" stroke-width="%.3f" stroke-linecap="%s" stroke-linejoin="round"%s/>' % (
        d, fill, stroke, width, cap, dash_attr)


def _text(it, height):
    _k, x, y, text, h, ha, va, rot, bold, _bg, _layer = it
    lines = str(text).split('\n')
    pitch = h * 1.6
    n = len(lines)
    if va == 'top':
        base0 = y - h
    elif va == 'bottom':
        base0 = y + pitch * (n - 1)
    else:
        base0 = y + pitch * (n - 1) / 2.0 - h / 2.0
    ang = math.radians(rot or 0)
    c, s = math.cos(ang), math.sin(ang)
    weight = '700' if bold else '400'
    size = float(h) / 0.72
    chunks = []
    for i, line in enumerate(lines):
        if line == '':
            continue
        tw = text_width_mm(line, h, bold)
        if ha == 'left':
            ox = 0.0
        elif ha == 'right':
            ox = -tw
        else:
            ox = -tw / 2.0
        oy = base0 - y - i * pitch
        lx = x + c * ox - s * oy
        ly = y + s * ox + c * oy
        sx, sy = lx, height - ly
        turn = ''
        if rot:
            turn = ' transform="rotate(%.3f %.3f %.3f)"' % (-(rot or 0), sx, sy)
        chunks.append(
            '<text x="%.3f" y="%.3f" font-family="DejaVu Sans" font-size="%.3f" font-weight="%s" '
            'fill="#111111" text-anchor="start" dominant-baseline="alphabetic"%s>%s</text>'
            % (sx, sy, size, weight, turn, _esc(line)))
    return ''.join(chunks)


def _wm(it, height):
    _k, x, y, text, h, ang = it
    sx, sy = x, height - y
    size = float(h) / 0.72
    return (
        '<text x="%.3f" y="%.3f" font-family="DejaVu Sans" font-size="%.3f" font-weight="700" '
        'fill="#e4e4e4" text-anchor="middle" dominant-baseline="central" '
        'transform="rotate(%.3f %.3f %.3f)" pointer-events="none">%s</text>'
        % (sx, sy, size, -(ang or 0), sx, sy, _esc(text)))


def _box(box, height, attrs):
    x = box['x0']
    y = height - box['y1']
    w = box['x1'] - box['x0']
    h = box['y1'] - box['y0']
    return '<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" %s/>' % (x, y, w, h, attrs)


def _balloon_hits(doc, sheet):
    from .partpick import balloon_tip
    out = []
    for el in sheet.get('elements') or []:
        if el.get('type') == 'balloon':
            ax, ay = balloon_tip(doc, el)   # where the leader is drawn now (ADR-131)
            out.append(dict(el, ax=ax, ay=ay))
    return out


def _balloon_hit(el, height):
    r = BALLOON_R + 1.2
    return (
        '<circle cx="%.3f" cy="%.3f" r="%.3f" fill="#000000" fill-opacity="0" stroke="none" '
        'data-balloon="%s" data-x="%.4f" data-y="%.4f" data-ax="%.4f" data-ay="%.4f"/>'
        % (float(el['x']), height - float(el['y']), r, _esc(el.get('id') or ''),
           float(el['x']), float(el['y']), float(el['ax']), float(el['ay'])))


def _hit(box, height, data, title=None):
    attrs = ' '.join('%s="%s"' % (k, _esc(v)) for k, v in data.items())
    rect = _box(box, height, 'fill="#000000" fill-opacity="0" stroke="none" %s' % attrs)
    if title:
        rect = rect[:-2] + '><title>%s</title></rect>' % _esc(title)
    return rect


# Editor-only BOM marks (ADR-134); the PDF never prints them.
EDITED = '#1c4fa0'
REVIEW = {'added': '#2b8a3e', 'changed': '#d9480f'}


def _row_marks(row, height):
    """A tint on a row the model changed (green new, orange changed) and a blue * after a typed MFR P/N."""
    out = []
    tint = REVIEW.get(row.get('review'))
    if tint:
        out.append(_box(row, height, 'fill="%s" fill-opacity="0.16" stroke="%s" stroke-width="0.35" '
                                     'data-review="%s"' % (tint, tint, _esc(row.get('review')))))
    if row.get('no_number'):            # on screen only: red, with the words where the number belongs (ADR-227)
        out.append(_box(row, height, 'fill="%s" fill-opacity="0.18" stroke="%s" stroke-width="0.5" data-no-number="%s"'
                        % (NO_NUMBER_RED, NO_NUMBER_RED, _esc(row.get('key')))))
        if row.get('pn_x0') is not None:
            wide = float(row['pn_x1']) - float(row['pn_x0'])
            size = min(float(row.get('text_h') or 2.5) * 1.15, wide / 9.5)
            out.append('<text x="%.3f" y="%.3f" font-size="%.3f" font-weight="700" fill="%s" text-anchor="middle">%s</text>'
                       % ((float(row['pn_x0']) + float(row['pn_x1'])) / 2.0,
                          height - (float(row['y0']) + float(row['y1'])) / 2.0 + size * 0.36, size, NO_NUMBER_RED, NO_NUMBER))
    if row.get('mfr_edited') and row.get('mfr_x1') is not None:
        size = float(row.get('text_h') or 2.5) * 1.5
        x = float(row['mfr_x1']) - 0.6
        y = height - (float(row['y0']) + float(row['y1'])) / 2.0 + size * 0.42
        out.append('<text x="%.3f" y="%.3f" font-size="%.3f" font-weight="700" fill="%s" text-anchor="end" '
                   'data-edited="%s">*</text>' % (x, y, size, EDITED, _esc(row.get('key'))))
    return out


def _row_tip(row):
    tip = 'Locked to the part file. Right-click: MFR P/N.'
    if row.get('no_number'):
        tip = "No part number. Give the part its number in Fusion, or right-click and type the maker's number in MFR P/N."
    if row.get('mfr_edited'):
        tip = 'MFR P/N typed by an engineer (*). Right-click: Reset to linked.'
    if row.get('review') == 'added':
        tip += ' New in the model: check it.'
    elif row.get('review') == 'changed':
        tip += ' Changed in the model: check it.'
    return tip


def _esc(text):
    return (str(text)
            .replace('&', '&amp;')
            .replace('<', '&lt;')
            .replace('>', '&gt;')
            .replace('"', '&quot;'))

