"""Title-block templates, one per sheet size.

This is the sheet-format editor SOLIDWORKS calls Edit Sheet Format
(https://help.solidworks.com/2021/english/SolidWorks/sldworks/c_sheet_formats.htm).
Boxes can be moved, resized, added and removed. A company logo is a picture
on the format. The drawing uses the template saved for its sheet size.

Company and project text still come from the design. An unknown name stays blank.
"""
import copy
import json
import os
import re

# Landscape millimetres. ANSI A-D and ISO A-series.
SIZES = {
    'A': (279.4, 215.9, 'A (8.5x11)'),
    'B': (431.8, 279.4, 'B (11x17)'),
    'C': (558.8, 431.8, 'C (17x22)'),
    'D': (863.6, 558.8, 'D (22x34)'),
    'A4': (297.0, 210.0, 'A4'),
    'A3': (420.0, 297.0, 'A3'),
    'A2': (594.0, 420.0, 'A2'),
    'A1': (841.0, 594.0, 'A1'),
    'A0': (1189.0, 841.0, 'A0'),
}

FIELDS = (
    'project', 'title', 'pn', 'rev', 'material', 'scale', 'units', 'size',
    'sheet', 'date', 'drawn', 'approved', 'source', 'tol', 'angle', 'static', 'logo',
    'size_letter', 'sheet1',
)

# Where the company's saved formats live on this PC until the vault serves them: <size>.json and
# <size>-continuation.json. SR_DRAWING_FORMATS points somewhere else.
FORMATS_ENV = 'SR_DRAWING_FORMATS'

# The label sits in a band at the top of the box. The value stays below that band.
LABEL_H = 1.8
LABEL_TOP_GAP = 1.0
VALUE_GAP = 0.8


def standard_size(name):
    row = SIZES.get(name)
    if not row:
        return None
    width, height, label = row
    zones = [8, 4] if name == 'B' else [6, 4] if width < 450 else [8, 6]
    return {'width': width, 'height': height, 'label': label, 'zones': zones}


PROJECTIONS = ('third', 'first')
PROJECTION_H = 8.0      # the projection box under the tolerance block (handbuilt-cad `dwg.PROJ_H`)
CONTINUATION = 'continuation'


def projection_text(info):
    """'1ST ANGLE' or '3RD ANGLE' from info['projection'] (third angle unless set)."""
    return '1ST ANGLE' if (info or {}).get('projection') == 'first' else '3RD ANGLE'


def format_key(size, continuation=False):
    """Where a drawing keeps a format: the size, or '<size>:continuation' for sheet 2 and on."""
    return '%s:%s' % (size, CONTINUATION) if continuation else size


def default_template(size='B', continuation=False):
    """The built-in format. Size B matches the title block the sheets already draw.

    continuation=True is the format for sheet 2 and on (SPEC "Sheets"): one
    thin strip that points to sheet 1 for the tolerances (ADR-155).
    """
    if continuation:
        return _continuation_template(size)
    spec = standard_size(size)
    if spec is None:
        raise ValueError('unknown sheet size %r' % size)
    width, height = spec['width'], spec['height']
    margin = 10.0
    block_w, block_h, tol_w = 178.0, 52.0, 92.0
    room = width - 2 * margin
    scale = 1.0 if room >= block_w + tol_w else room / (block_w + tol_w)
    block_w *= scale
    block_h *= scale
    tol_w *= scale
    x1 = width - margin
    x0 = x1 - block_w
    y0 = margin
    y1 = y0 + block_h

    def box(bid, x, y, w, h, field, label):
        return {'id': bid, 'x': round(x, 3), 'y': round(y, 3), 'w': round(w, 3),
                'h': round(h, 3), 'field': field, 'label': label}

    boxes = [
        # The whole top row is the company: the logo picture, or the company name as plain text (Daniel 2026-12-15).
        box('logo', x0, y1 - 10 * scale, block_w, 10 * scale, 'logo', 'COMPANY'),
        box('title', x0, y1 - 24 * scale, block_w, 14 * scale, 'title', 'DESCRIPTION'),
        box('pn', x0, y1 - 34 * scale, 90 * scale, 10 * scale, 'pn', 'PART / DWG NO.'),
        box('rev', x0 + 90 * scale, y1 - 34 * scale, 20 * scale, 10 * scale, 'rev', 'REV'),
        box('material', x0 + 110 * scale, y1 - 34 * scale, block_w - 110 * scale, 10 * scale, 'material', 'MATERIAL'),
        box('scale', x0, y0 + 8 * scale, 26 * scale, block_h - 42 * scale, 'scale', 'SCALE'),
        box('units', x0 + 26 * scale, y0 + 8 * scale, 20 * scale, block_h - 42 * scale, 'units', 'UNITS'),
        box('size', x0 + 46 * scale, y0 + 8 * scale, 20 * scale, block_h - 42 * scale, 'size', 'SIZE'),
        box('sheet', x0 + 66 * scale, y0 + 8 * scale, 26 * scale, block_h - 42 * scale, 'sheet', 'SHEET'),
        # Initials, initials and approval date (stamped at release), the day it was drawn (Daniel 2026-12-22, ADR-209).
        box('drawn', x0 + 92 * scale, y0 + 8 * scale, 25 * scale, block_h - 42 * scale, 'drawn', 'DRAWN BY'),
        box('approved', x0 + 117 * scale, y0 + 8 * scale, 34 * scale, block_h - 42 * scale, 'approved', 'APPROVED BY'),
        box('date', x0 + 151 * scale, y0 + 8 * scale, block_w - 151 * scale, block_h - 42 * scale, 'date', 'DATE'),
        box('source', x0, y0, block_w, 8 * scale, 'source', 'SOURCE'),
        # The projection symbol and 3RD ANGLE: a box across the bottom of the tolerance block, level with SOURCE
        # (Daniel 2026-12-22, ADR-218; handbuilt-cad `dwg.projection_box`).
        box('tol', x0 - tol_w, y0 + PROJECTION_H * scale, tol_w, block_h - PROJECTION_H * scale, 'tol', 'BLOCK TOLERANCE'),
        box('angle', x0 - tol_w, y0, tol_w, PROJECTION_H * scale, 'angle', ''),
    ]
    return {
        'size': size, 'width': width, 'height': height,
        'boxes': boxes, 'logo': None,
    }


# Sheets 2 and on: (id, field, label, width in mm). 270 mm in all, the width of the tolerance and title blocks together.
CONTINUATION_H = 10.0
CONTINUATION_COLS = (
    ('sheet1', 'sheet1', 'UNLESS OTHERWISE SPECIFIED', 86.0), ('logo', 'logo', 'COMPANY', 46.0),
    ('pn', 'pn', 'PART / DWG NO.', 45.0), ('rev', 'rev', 'REV', 14.0), ('size', 'size_letter', 'SIZE', 12.0),
    ('scale', 'scale', 'SCALE', 27.0), ('units', 'units', 'UNITS', 18.0), ('sheet', 'sheet', 'SHEET', 22.0),
)


def _continuation_template(size):
    """Sheet 2 and on: one thin strip, bottom right (ADR-155, handbuilt-cad DRAWING-RULES 98). It holds what ASME
    Y14.1 asks of a continuation sheet (drawing number, scale, company, size, sheet) plus REV and UNITS, and points
    to sheet 1 for the tolerances and notes. SCALE is this sheet's scale (ADR-075)."""
    first = default_template(size)
    tol = next(b for b in first['boxes'] if b['id'] == 'tol')
    x = float(tol['x'])
    bottom = min(float(b['y']) for b in first['boxes'])
    k = (float(first['width']) - 10.0 - x) / sum(col[3] for col in CONTINUATION_COLS)
    boxes = []
    for bid, field, label, w in CONTINUATION_COLS:
        boxes.append({'id': bid, 'x': round(x, 3), 'y': bottom, 'w': round(w * k, 3),
                      'h': CONTINUATION_H, 'field': field, 'label': label})
        x += w * k
    return {
        'size': size, 'kind': CONTINUATION, 'width': first['width'], 'height': first['height'],
        'boxes': boxes, 'logo': None,
    }


def _in_tol_block(template, box):
    """True for the tolerance box and for a box under or over it (the projection box), which make one block."""
    if box.get('field') == 'tol':
        return True
    tol = next((b for b in template.get('boxes') or [] if b.get('field') == 'tol'), None)
    if tol is None:
        return False
    mid = float(box['x']) + float(box['w']) / 2.0
    return float(tol['x']) < mid < float(tol['x']) + float(tol['w'])


def block_rects(template):
    """[(name, (x0, y0, x1, y1))] of the blocks a format draws: the title block (or strip) and, when the format has
    one, the tolerance block."""
    groups = {}
    for box in template.get('boxes') or []:
        name = 'the tolerance block' if _in_tol_block(template, box) else 'the title block'
        groups.setdefault(name, []).append(tuple(float(box[key]) for key in ('x', 'y', 'w', 'h')))
    return [(name, (min(b[0] for b in g), min(b[1] for b in g), max(b[0] + b[2] for b in g), max(b[1] + b[3] for b in g)))
            for name, g in groups.items()]


def field_text(field, info, sheet_no=1, n_sheets=1, static=''):
    """The words a box shows. An unknown company or project stays blank."""
    info = info or {}
    if field == 'sheet':
        return '%s OF %s' % (sheet_no, n_sheets)
    if field == 'size':
        return str(info.get('size') or '')
    if field == 'size_letter':
        return str(info.get('size') or '').split(' ')[0]
    if field == 'sheet1':
        if info.get('no_tolerances'):
            return 'NO TOLERANCES (AS MODELED)'     # ADR-158, rule 99
        # Notes are named only when sheet 1 holds them and this sheet has no notes block of its own (ADR-098).
        return 'TOLERANCES + NOTES: SEE SHEET 1' if info.get('notes_on_sheet1') else 'TOLERANCES: SEE SHEET 1'
    if field == 'project':
        return info.get('project') or ''
    if field == 'angle':
        return projection_text(info)
    if field == 'units':
        # Whatever the model uses (ADR-135, Daniel 2026-12-15): never fixed to inches or mm. Blank until the unit is read.
        unit = str(info.get('units') or '').strip().lower()
        if not unit:
            return ''
        return 'inches' if unit in ('in', 'inch', 'inches') else 'mm'
    if field == 'static':
        return static or ''
    if field == 'tol':
        return info.get('tol') or ''
    if field == 'logo':
        return static or COMPANY_NAME       # the owner's name (with_owner); the drawing code skips it beside a picture
    if field == 'date':
        return str(info.get('date') or info.get('drawn_date') or '')
    if field == 'drawn' and info.get('has_date_box'):
        return str(info.get('drawn') or '').strip()
    if field in ('drawn', 'approved'):
        # Initials, then the date they signed. A format with a DATE box shows the drawn date there.
        who = str(info.get(field) or '').strip()
        when = str(info.get(field + '_date') or '').strip()
        return ('%s  %s' % (who, when)).strip() if who else ''
    return str(info.get(field) or '')


def _with_date_box(template, info):
    """`info` for a format that has a DATE box: DRAWN BY then shows the initials alone."""
    return dict(info or {}, has_date_box=any(b.get('field') == 'date' for b in template.get('boxes') or []))


def add_box(template, field='static', label='NOTE', x=20, y=20, w=40, h=12, text=''):
    if field not in FIELDS:
        raise ValueError('field must be one of %s' % ', '.join(FIELDS))
    out = copy.deepcopy(template)
    n = 1 + max([_num(b.get('id')) for b in out['boxes']] or [0])
    out['boxes'].append({
        'id': 'box%d' % n, 'x': float(x), 'y': float(y), 'w': float(w), 'h': float(h),
        'field': field, 'label': label or field.upper(), 'text': text or '',
    })
    return out


def move_box(template, box_id, x, y):
    return _edit(template, box_id, x=float(x), y=float(y))


def resize_box(template, box_id, w, h):
    if float(w) <= 0 or float(h) <= 0:
        raise ValueError('a box needs a width and a height')
    return _edit(template, box_id, w=float(w), h=float(h))


def remove_box(template, box_id):
    out = copy.deepcopy(template)
    before = len(out['boxes'])
    out['boxes'] = [b for b in out['boxes'] if b.get('id') != box_id]
    if len(out['boxes']) == before:
        raise ValueError('no box %r' % box_id)
    return out


def set_logo(template, name, data, x=None, y=None, w=40, h=16):
    """data is a data URI (PNG or SVG) or raw SVG text."""
    if not data:
        raise ValueError('a logo needs image data')
    kind = 'svg' if ('<svg' in str(data)[:400].lower() or str(data).startswith('data:image/svg')) else 'png'
    out = copy.deepcopy(template)
    cell = next((b for b in out.get('boxes') or [] if b.get('field') == 'logo'), None)
    if cell is not None and x is None and y is None:
        # Fit the logo's own shape inside the title block's logo box, centred, with a 1 mm margin.
        bw, bh = float(cell['w']) - 2.0, float(cell['h']) - 2.0
        aspect = _logo_aspect(data, kind) or (float(w) / float(h))
        w, h = (bw, bw / aspect) if bw / aspect <= bh else (bh * aspect, bh)
        x = float(cell['x']) + (float(cell['w']) - w) / 2.0
        y = float(cell['y']) + (float(cell['h']) - h) / 2.0
    out['logo'] = {
        'name': name or 'logo',
        'data': data,
        'kind': kind,
        # With no logo box: top-left, inside the border. The top-right is the revision table.
        'x': float(14 if x is None else x),
        'y': float(out['height'] - 10 - h if y is None else y),
        'w': float(w), 'h': float(h),
    }
    return out


def _logo_aspect(data, kind):
    """Width over height of an SVG logo (viewBox, else width and height), or None."""
    import re
    if kind != 'svg':
        return None
    text = str(data)
    if text.startswith('data:'):
        from urllib.parse import unquote
        import base64
        header, _, body = text.partition(',')
        text = base64.b64decode(body).decode('utf-8', 'replace') if ';base64' in header else unquote(body)
    head = text[:2000]
    box = re.search(r'viewBox\s*=\s*["\']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', head)
    if box and float(box.group(2)) > 0:
        return float(box.group(1)) / float(box.group(2))
    w = re.search(r'\bwidth\s*=\s*["\']([\d.]+)', head)
    h = re.search(r'\bheight\s*=\s*["\']([\d.]+)', head)
    if w and h and float(h.group(1)) > 0:
        return float(w.group(1)) / float(h.group(1))
    return None


def clear_logo(template):
    out = copy.deepcopy(template)
    out['logo'] = None
    return out


def move_logo(template, x, y):
    if not template.get('logo'):
        raise ValueError('this format has no logo')
    out = copy.deepcopy(template)
    out['logo']['x'] = float(x)
    out['logo']['y'] = float(y)
    return out


def save_template(template, path):
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(template, handle, indent=1)
        handle.write('\n')
    return path


def load_template(path):
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    if data.get('size') not in SIZES:
        raise ValueError('template size must be one of %s' % ', '.join(SIZES))
    if not isinstance(data.get('boxes'), list):
        raise ValueError('template needs boxes')
    return data


def attach_template(document, template):
    """Store the template on the drawing under its sheet size (and kind, for a continuation format)."""
    doc = copy.deepcopy(document)
    formats = dict(doc.get('formats') or {})
    formats[format_key(template['size'], template.get('kind') == CONTINUATION)] = template
    doc['formats'] = formats
    return doc


def template_for(document, size, continuation=False):
    """The format a sheet draws: the one saved on the drawing, else the built-in one.

    continuation=True asks for the sheet 2-and-on format.
    """
    key = format_key(size, continuation)
    found = (document.get('formats') or {}).get(key) if isinstance(document, dict) else None
    if found is None and document is not None and not isinstance(document, dict):
        found = (getattr(document, 'formats', None) or {}).get(key)
    template = found or company_template(size, continuation) or default_template(size, continuation)
    return with_owner(template, document)


LOGO_FILE = 'spark-logo.svg'        # the logo as sparkCAD served it at the last sign-in (this repo is public: never in it)
COMPANY_NAME = 'SPARK ROBOTIC'      # what the company row says until this PC has the logo
LOGO_MAX_BYTES = 1_500_000


def picture_kind(data):
    """'svg' or 'png' of a data URI or SVG text; ValueError for anything else or a file that is too big."""
    data = str(data or '')
    if len(data) > LOGO_MAX_BYTES:
        raise ValueError('the logo picture is too big: keep it under 1 MB')
    if '<svg' in data[:400].lower() or data.startswith('data:image/svg'):
        return 'svg'
    if data.startswith('data:image/png'):
        return 'png'
    raise ValueError('the logo must be a PNG or SVG picture')


def keep_spark_logo(svg, environ=None):
    """Keep the logo sparkCAD served, for every drawing made on this PC. One that cannot be drawn is not kept."""
    from .logodraw import prepare
    try:
        picture_kind(svg)
        prepare(svg, 0, 0, 100, 10)
        folder = formats_dir(environ)
        os.makedirs(folder, exist_ok=True)
        tmp = os.path.join(folder, LOGO_FILE + '.tmp')
        with open(tmp, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(svg)
        os.replace(tmp, os.path.join(folder, LOGO_FILE))
    except (OSError, ValueError):
        return False
    return True


def spark_logo(properties=None, environ=None):
    """The Spark logo: this PC's copy, else the one the drawing carries (the server draws it again at release, with no
    copy of its own), else None."""
    try:
        with open(os.path.join(formats_dir(environ), LOGO_FILE), encoding='utf-8') as handle:
            return handle.read() or None
    except (OSError, ValueError):
        return (properties or {}).get('spark_logo') or None


def owner_of(document):
    """{'name', 'logo', 'spark'}: who the title block's top row says the design belongs to (ADR-204). A Spark design
    always shows the Spark logo; only a drawing marked as a customer's (its `customer`: name, logo) shows theirs."""
    props = (document.get('properties') if isinstance(document, dict) else getattr(document, 'properties', None)) or {}
    customer = props.get('customer') or {}
    if (customer.get('name') or '').strip():
        return {'name': customer['name'].strip(), 'logo': customer.get('logo') or None, 'spark': False}
    svg = spark_logo(props)
    return {'name': COMPANY_NAME, 'logo': {'name': LOGO_FILE, 'data': svg} if svg else None, 'spark': True}


def with_owner(template, document):
    """The template with its owner's logo fitted into the logo box, or their name in it. A Spark design's wins over a
    picture saved in the format itself."""
    owner = owner_of(document)
    if not owner['spark'] and not owner['logo'] and template.get('logo'):
        return template
    out = dict(template, logo=None, boxes=[dict(b, text=owner['name']) if b.get('field') == 'logo' else b
                                           for b in template.get('boxes') or []])
    if not owner['logo'] or not any(b.get('field') == 'logo' for b in out['boxes']):
        return out
    return set_logo(out, owner['logo'].get('name'), owner['logo']['data'])


def formats_dir(environ=None):
    environ = os.environ if environ is None else environ
    return environ.get(FORMATS_ENV) or os.path.join(os.path.expanduser('~'), '.sr-drawing', 'formats')


def company_template(size, continuation=False, environ=None):
    """The company's saved format for this size (and kind), or None when none is saved on this PC.
    A damaged file counts as none, so a drawing still gets the built-in format."""
    path = os.path.join(formats_dir(environ), '%s%s.json' % (size, '-' + CONTINUATION if continuation else ''))
    if not os.path.isfile(path):
        return None
    try:
        template = load_template(path)
    except (OSError, ValueError):
        return None
    if template.get('size') != size or (template.get('kind') == CONTINUATION) != bool(continuation):
        return None
    return template


def label_rect(w, h, label):
    """The label's box, origin at the box bottom-left. It hugs the top edge."""
    from .font import text_width_mm
    tw = text_width_mm(label or '', LABEL_H, False)
    top = float(h) - LABEL_TOP_GAP
    return (1.0, top - LABEL_H, tw, LABEL_H)


VALUE_H = 3.2    # every title-block value is this size (Daniel 2026-12-14: one standard size) ...
TITLE_H = 4.6    # ... except the drawing title, which is larger ...
SOURCE_H = 2.2   # ... and the source file name, which is smaller.


CELL_PAD = 1.0   # a value keeps 0.5 mm clear of each side of its box (ADR-258, handbuilt-cad `dwg.CELL_PAD`)
LINE_PITCH = 1.6  # two lines of a value: this many text heights apart, as the PDF and the screen draw them
BOLD_FIELDS = ('logo', 'project', 'title', 'pn', 'rev', 'size', 'size_letter')


def value_size(field):
    """The one standard size of a title-block value, on every format. Only a value too long for its box prints smaller."""
    if field == 'title':
        return TITLE_H
    if field == 'source':
        return SOURCE_H
    return VALUE_H


def value_place(w, h, value, preferred, bold=False):
    """Center of the value, below the label. None when the box is only a label row.

    The returned rect is (left, bottom, width, height) in the same box space.
    Its top edge stays VALUE_GAP below the label. A value of several lines is placed as one block.
    """
    text = value or ''
    if not text.strip():
        return None
    from .font import text_width_mm
    ceiling = float(h) - LABEL_TOP_GAP - LABEL_H - VALUE_GAP
    floor = 0.6
    if ceiling - floor < 1.5:
        return None
    lines = text.split('\n')
    block = LINE_PITCH * (len(lines) - 1) + 1.0         # in text heights
    size = min(float(preferred), (ceiling - floor) * 0.85 if len(lines) == 1 else (ceiling - floor) / (block + 0.15))
    wide = max(text_width_mm(line, size, bold) for line in lines)
    size = min(size, size * (float(w) - CELL_PAD) / max(wide, 1e-6))
    half = size * block / 2.0
    cy = (floor + ceiling) / 2.0
    if cy + half > ceiling:
        cy = ceiling - half
    tw = max(text_width_mm(line, size, bold) for line in lines)
    rect = (float(w) / 2.0 - tw / 2.0, cy - half, tw, 2.0 * half)
    return {'size': size, 'x': float(w) / 2.0, 'y': cy, 'rect': rect}


def _broken(value, size_of_lines):
    """[(size, lines)] of every way to break a value at a space into two lines."""
    words = value.split(' ')
    ways = [[' '.join(words[:i]).strip(), ' '.join(words[i:]).strip()] for i in range(1, len(words))]
    return [(size_of_lines(lines), lines) for lines in ways if all(lines)]


def cell_text(field, w, h, value):
    """How a value prints in its box, or None: {'text', 'size', 'x', 'y', 'va', 'bold'} (ADR-258, handbuilt-cad
    `dwg.cell_text`, DRAWING-RULES 43). It changes if and only if it is too long for its box: then it is broken at a
    space into two lines or shrunk on one line, whichever prints larger (of equal ones a break before a bracket, else
    the shorter longest line). Lines the engineer broke stay as they are."""
    from .font import text_width_mm
    value, bold, standard = value or '', field in BOLD_FIELDS, value_size(field)
    if field == 'material':
        lines = value.split('\n')
        if len(lines) == 1:
            lines = material_lines(value, w, h, standard)
        if len(lines) > 1:      # sheet metal: gauge line, then the spec (ADR-158)
            put = two_line_place(w, h, lines)
            return {'text': '\n'.join(lines[:2]), 'size': put['size'], 'x': w / 2.0, 'y': put['y'], 'va': 'bottom', 'bold': bold}
        value = lines[0]
    place = value_place(w, h, value, standard, bold)
    if place is None:
        return None
    one = float(h) - LABEL_TOP_GAP - LABEL_H - VALUE_GAP - 0.6      # a box too low for the standard size is no reason to break
    if '\n' not in value and place['size'] < min(standard, one * 0.85) - 1e-9:
        ways = _broken(value, lambda two: value_place(w, h, '\n'.join(two), standard, bold)['size'])
        if ways:
            size, two = max(ways, key=lambda way: (round(way[0], 6), way[1][1][0] in '([',
                                                   -max(text_width_mm(line, 1.0, bold) for line in way[1])))
            if size > place['size'] + 1e-9:
                value = '\n'.join(two)
                place = value_place(w, h, value, standard, bold)
    return {'text': value, 'size': place['size'], 'x': place['x'], 'y': place['y'], 'va': 'center', 'bold': bold}


MATERIAL_2_H = 2.2      # mm: two lines of MATERIAL (handbuilt-cad `dwg.MAT2_H`, DRAWING-RULES 43, 76)


def two_line_place(w, h, lines):
    """{'size', 'y'}: two lines of MATERIAL in their box: inside its width and height, and clear of the MATERIAL label
    when the top line is long enough to reach it (handbuilt-cad `dwg._on_label`)."""
    from .font import text_width_mm
    y = 1.0 if lines[1].startswith('(') else 0.6      # brackets hang below the line of text
    size, block = _two_line_size(lines, w), 2.6 + 0.15     # two lines 1.6 x the height apart, and room for marks
    size = min(size, (float(h) - 0.6 - y) / block)
    left, bottom, label_w, _lh = label_rect(w, h, 'MATERIAL')
    if (float(w) - text_width_mm(lines[0], size)) / 2.0 < left + label_w + 0.5:
        size = min(size, (bottom - 0.3 - y) / block)
    return {'size': size, 'y': y}


def box_problems(template, info, sheet_no=1, n_sheets=1):
    """What does not fit its own title block or strip box: a label wider than it, or a value with no room under its
    label. Every other value is shrunk to fit, so only a changed format can do this (handbuilt-cad
    `dwg.cell_problems`, DRAWING-RULES 13a)."""
    from .font import text_width_mm
    info, out = _with_date_box(template, info), []
    for box in template.get('boxes') or []:
        field, label = box.get('field'), box.get('label') or ''
        w, h = float(box['w']), float(box['h'])
        if field in ('angle', 'tol') or (field == 'logo' and template.get('logo')):
            continue
        if text_width_mm(label, LABEL_H) > w - 1.0 + 0.05:
            out.append('the label %s is wider than its box' % label)
        value = field_text(field, info, sheet_no, n_sheets, box.get('text') or '')
        if value.strip() and value_place(w, h, value, VALUE_H) is None:
            out.append('%s does not fit under its label' % (label or value))
    return out


def _two_line_size(lines, w):
    """The text height at which two lines of MATERIAL fit a box w wide."""
    from .font import text_width_mm
    return min([MATERIAL_2_H] + [2.2 * (w - CELL_PAD) / max(text_width_mm(t, 2.2), 1e-6) for t in lines[:2]])


READABLE = 1.75     # mm: a material name that would print smaller than this is broken up (ADR-194)


def material_lines(value, w, h, preferred):
    """MATERIAL as it prints (handbuilt-cad `dwg.material_value`, DRAWING-RULES 43): one line when it fits at the
    standard size. A longer one is broken at a space into two lines before it is shrunk: the break that leaves the
    larger text; of equal ones the break before closing brackets, else the shortest first line. A name ending in brackets that is still too small to read
    on two lines loses its brackets on the sheet; the record keeps the full name (ADR-194)."""
    value = value or ''
    place = value_place(w, h, value, preferred)
    if place is None or place['size'] >= preferred - 1e-9:
        return [value]
    best, size = [value], place['size']
    for two, lines in _broken(value, lambda lines: _two_line_size(lines, w)):
        if two > size + 1e-9:
            best, size = lines, two
    found = re.match(r'^(.*\S)\s*(\(.*\))$', value)
    if found and _two_line_size(list(found.groups()), w) >= size - 1e-9:
        best = list(found.groups())             # as large with the brackets whole on the second line: reads better
    if size < READABLE and found:
        return [found.group(1)]
    return best


def template_svg(template, info=None, sheet_no=1, n_sheets=1):
    """SVG of one title-block format, for the format editor. y grows up in the data and down in the SVG."""
    width, height = float(template['width']), float(template['height'])
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %.3f %.3f">' % (width, height),
        '<rect width="100%%" height="100%%" fill="#f7f6f2"/>',
        '<rect x="10" y="10" width="%.3f" height="%.3f" fill="none" stroke="#222" stroke-width="0.6"/>'
        % (width - 20, height - 20),
    ]
    logo = template.get('logo')
    if logo:
        parts.append(_logo_svg(logo, height))
    info = _with_date_box(template, info)
    for box in template.get('boxes') or []:
        x, y, w, h = float(box['x']), float(box['y']), float(box['w']), float(box['h'])
        top = height - (y + h)
        parts.append(
            '<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" fill="#fff" stroke="#222" '
            'stroke-width="0.35" data-box="%s"/>' % (x, top, w, h, _esc(box.get('id') or '')))
        parts.append(
            '<text x="%.3f" y="%.3f" font-size="%.2f" font-family="sans-serif" fill="#666">%s</text>'
            % (x + 1.0, top + LABEL_TOP_GAP + LABEL_H * 0.92, LABEL_H, _esc(box.get('label') or '')))
        value = field_text(box.get('field'), info, sheet_no, n_sheets, box.get('text') or '')
        if box.get('field') == 'logo' and logo:
            value = ''          # the picture is the logo
        put = None if box.get('field') in ('angle', 'tol') else cell_text(box.get('field'), w, h, value)
        lines = put['text'].split('\n') if put else []
        for i, line in enumerate(lines):
            up = put['y'] + LINE_PITCH * put['size'] * (len(lines) - 1 - i - (0 if put['va'] == 'bottom' else (len(lines) - 1) / 2.0))
            up += put['size'] / 2.0 if put['va'] == 'bottom' else 0.0
            parts.append(
                '<text x="%.3f" y="%.3f" font-size="%.2f" font-family="sans-serif" fill="#111" '
                'text-anchor="middle" dominant-baseline="central">%s</text>'
                % (x + put['x'], top + (h - up), put['size'], _esc(line[:120])))
    parts.append('</svg>')
    return ''.join(parts)


def draw_template(sheet, template, info, sheet_no, n_sheets):
    """Draw the format onto a sheet canvas. Coordinates are millimetres, origin bottom left."""
    info = _with_date_box(template, info)
    groups = {}
    for box in template.get('boxes') or []:
        groups.setdefault('tol' if _in_tol_block(template, box) else 'title', []).append(box)
    for group in groups.values():
        x0 = min(float(b['x']) for b in group)
        y0 = min(float(b['y']) for b in group)
        x1 = max(float(b['x']) + float(b['w']) for b in group)
        y1 = max(float(b['y']) + float(b['h']) for b in group)
        sheet.pl([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 'tb', closed=True)
    for box in template.get('boxes') or []:
        x, y, w, h = (float(box[k]) for k in ('x', 'y', 'w', 'h'))
        sheet.pl([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], 'thin', closed=True)
        field = box.get('field')
        label = box.get('label') or ''
        if field == 'logo' and template.get('logo'):
            label = ''          # the picture fills the box
        if field == 'angle' and label in ('3RD ANGLE', '1ST ANGLE'):
            label = projection_text(info)
        if field in ('tol', 'sheet1') and info.get('no_tolerances'):
            label = ''
        sheet.txt(x + 1, y + h - LABEL_TOP_GAP, label, h=LABEL_H, ha='left', va='top')
        if field == 'angle':
            _angle_mark(sheet, x, y, w, h, (info or {}).get('projection'))
            continue
        if field == 'tol':
            from .canvas import tol_height, tol_lines
            if not info.get('no_tolerances'):       # drawn as modeled: the block says no tolerance applies
                sheet.txt(x + 2, y + h - 4.5, 'UNLESS OTHERWISE SPECIFIED:', h=2.2, ha='left', va='top', bold=True)
            sheet.txt(x + 2, y + min(h - 8, 43.0 * h / 52.0), '\n'.join(tol_lines(info.get('tol'))),
                      h=tol_height(info.get('tol')), ha='left', va='top')
            continue
        value = field_text(field, info, sheet_no, n_sheets, box.get('text') or '')
        if field == 'logo' and template.get('logo'):
            value = ''
        put = cell_text(field, w, h, value)
        if put:
            sheet.txt(x + put['x'], y + put['y'], put['text'], h=put['size'], va=put['va'], bold=put['bold'])
    logo = template.get('logo')
    if logo:
        sheet.items.append(('im', float(logo['x']), float(logo['y']), float(logo['w']), float(logo['h']),
                             logo_href(logo), logo.get('kind') or 'png'))


def _angle_mark(sheet, x, y, w, h, projection=None):
    """The projection symbol and 3RD ANGLE (or 1ST ANGLE), together in the middle of the box, the words at the value
    size (handbuilt-cad `dwg.projection_box`). A narrow box (a format saved before ADR-218, when the box was the
    title block's bottom right corner) keeps the symbol left and the small words right.

    The circles (end view of a truncated cone) sit right of the cone's side
    view. Third angle: the cone's narrow end points toward the circles. First
    angle: it points away (ISO 5456-2 / ASME Y14.3 symbols).
    """
    from .font import text_width_mm
    text = projection_text({'projection': projection})
    wide_box = w >= 60.0
    ceiling = h - (0.8 if wide_box else LABEL_TOP_GAP + LABEL_H + 0.4)
    cy = y + (h / 2.0 if wide_box else max(1.6, ceiling / 2.0))
    reach = max(1.0, ceiling / 2.0 - 0.2)
    size = min(VALUE_H, 2.0 * reach) if wide_box else min(1.8, reach)
    left = x + (w - (16.5 + text_width_mm(text, size, True))) / 2.0 - 4.0 if wide_box else x
    wide, narrow = (0.4, 0.7) if projection == 'first' else (0.7, 0.4)
    sheet.pl([(left + 5, cy - reach * wide), (left + 9.5, cy - reach * narrow),
              (left + 9.5, cy + reach * narrow), (left + 5, cy + reach * wide)], 'thin', closed=True)
    sheet.line((left + 4, cy), (left + 10.5, cy), 'ctr')
    sheet.circle((left + 15, cy), min(2.2, reach), 'thin')
    sheet.circle((left + 15, cy), min(1.0, reach / 2.0), 'thin')
    if wide_box:
        sheet.txt(left + 20.5, cy, text, h=size, ha='left', bold=True)
    else:
        sheet.txt(x + w - 1.5, cy, text, h=size, ha='right')


def logo_href(logo):
    """A browser image href. Raw SVG text becomes a data URI."""
    href = logo.get('data') or ''
    if logo.get('kind') == 'svg' and str(href).lstrip().startswith('<svg'):
        href = 'data:image/svg+xml;utf8,' + str(href).replace('#', '%23')
    return href


def _logo_svg(logo, height):
    x, y, w, h = float(logo['x']), float(logo['y']), float(logo['w']), float(logo['h'])
    top = height - (y + h)
    return (
        '<image x="%.3f" y="%.3f" width="%.3f" height="%.3f" href="%s" data-logo="1"/>'
        % (x, top, w, h, _esc(logo_href(logo))))


def _edit(template, box_id, **fields):
    out = copy.deepcopy(template)
    for box in out['boxes']:
        if box.get('id') == box_id:
            box.update(fields)
            return out
    raise ValueError('no box %r' % box_id)


def _num(text):
    digits = ''.join(ch for ch in str(text or '') if ch.isdigit())
    return int(digits) if digits else 0


def _esc(text):
    return (str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def template_dir(root):
    folder = os.path.join(root, 'formats')
    os.makedirs(folder, exist_ok=True)
    return folder
