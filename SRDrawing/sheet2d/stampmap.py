"""Where the vault writes the three release fields into the PDF (ADR-126, IAP V4a).

At release sparkCAD stamps the rev letter, the approver's initials and the approval date into the title block of the
PDF the engine made at Save to vault. It cannot find those boxes by looking at the PDF, so the engine says where they
are: one `stamp_map` per saved drawing, in the hand-over record (schema stays v2, extra key only).

Units are PDF points, origin at the bottom left of the page, the same space the PDF's own content uses
(`pdf.MM` points per millimetre). Per page, per field:

    "rev":      the REV box on that sheet (sheet 1 and the continuation sheets have one);
    "approved": the APPROVED BY box (sheet 1 only; it holds the initials, then the date, as `field_text` does).

    {"box": [x, y, w, h],        the whole box
     "center": [x, y],           where the value's middle goes (centred on x, cap height centred on y)
     "max_width": w,             the value must fit in this width; shrink by 0.85 steps like the engine does
     "size": pt, "bold": bool,   the engine's own text size for that box
     "blank": bool}              True when the PDF holds no text in the box (the vault stamps it only then)

A field the format does not have is left out; a format with no REV and no APPROVED BY gives an empty `pages`
entry, and the vault falls back to its corner line.
"""
from .formats import LABEL_H, LABEL_TOP_GAP, VALUE_GAP, field_text, template_for
from .model import resolved_title, size_of
from .pdf import MM, font_pt

VERSION = 1
FIELDS = ('rev', 'approved')
BOLD = {'rev': True, 'approved': False}
PREFERRED_MM = 3.2          # formats.draw_template: the size for every box but the title
FLOOR_MM = 0.6              # formats.value_place


def _pt(v):
    return round(float(v) * MM, 2)


def _place(box, bold):
    """The text's centre and size for a box, from the same numbers formats.value_place uses."""
    x, y, w, h = (float(box[k]) for k in ('x', 'y', 'w', 'h'))
    ceiling = h - LABEL_TOP_GAP - LABEL_H - VALUE_GAP
    if ceiling - FLOOR_MM < 1.5:
        return None                       # a label-only box: the engine draws no value there either
    size = min(PREFERRED_MM, (ceiling - FLOOR_MM) * 0.85)
    cy = (FLOOR_MM + ceiling) / 2.0
    if cy + size / 2.0 > ceiling:
        cy = ceiling - size / 2.0
    return {'box': [_pt(x), _pt(y), _pt(w), _pt(h)], 'center': [_pt(x + w / 2.0), _pt(y + cy)],
            'max_width': _pt(max(4.0, w - 2.0)), 'size': round(font_pt(size, bold), 2), 'bold': bold}


def stamp_map(doc):
    """The stamp map for a DrawingDocument: {"version", "unit", "origin", "pages": [...]}, one page per sheet."""
    n = len(doc.sheets)
    pages = []
    for index, sheet in enumerate(doc.sheets, 1):
        spec = size_of(doc, sheet.get('size') or 'B')
        info = resolved_title(doc, sheet, index, n)
        template = template_for(doc, sheet.get('size') or 'B', continuation=index > 1)
        fields = {}
        for box in template.get('boxes') or []:
            field = box.get('field')
            if field not in FIELDS or field in fields:
                continue
            place = _place(box, BOLD[field])
            if place is None:
                continue
            place['blank'] = not field_text(field, info, index, n, box.get('text') or '').strip()
            fields[field] = place
        pages.append({'page': index, 'width': _pt(spec['width']), 'height': _pt(spec['height']), 'fields': fields})
    return {'version': VERSION, 'unit': 'pt', 'origin': 'bottom-left', 'pages': pages}
