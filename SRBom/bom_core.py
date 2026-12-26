"""Pure BOM helpers for the SR BOM add-in (no adsk import, unit-tested in tests/test_bom.py)."""
import csv
import io
import zipfile
from xml.sax.saxutils import escape

# Column key, header, in BOM order. Item is auto-numbered (1, 2 / 1.1, 1.2) and never editable.
# Fusion-writable: part_number, description, mfr_pn, material (written to the component; Fusion has one number per part,
# so ours and the maker's go to the same place and the number itself says which column it shows in, as on the drawing).
# Component name, vendor and notes are never BOM columns (Daniel's rule). The component
# name is still read so the report can say which component a message is about.
COLUMNS = [
    ('item', 'Item'),
    ('qty', 'QTY'),
    ('part_number', 'Part Number'),
    ('description', 'Part Description'),
    ('mfr_pn', 'MFR P/N'),
    ('material', 'Material'),
]
KEYS = [k for k, _ in COLUMNS]
HEADERS = dict(COLUMNS)
EDITABLE = ['part_number', 'description', 'mfr_pn', 'material']
DEFAULT_COLUMNS = list(KEYS)
STYLES = [('top', 'Top level'), ('indented', 'Indented (layered)'), ('parts', 'Parts only')]
# 'shown_columns': a list saved before MFR P/N was a column ('columns') would hide a bought part's number, so it is not read.
DEFAULTS = {'folder': '', 'style': 'top', 'shown_columns': DEFAULT_COLUMNS}


def pick_columns(selected):
    """Selected column keys in BOM order (unknown keys dropped; never empty)."""
    sel = set(selected or [])
    out = [k for k in KEYS if k in sel]
    return out or list(DEFAULT_COLUMNS)


def edits(row):
    """{column: new text} for the cells that no longer say what the model says."""
    was = row.get('_orig') or {}
    return {k: row.get(k, '') for k in EDITABLE if row.get(k, '') != was.get(k, '')}


def merge_edits(rows):
    """One row per component id with the edited values (a component can show on several indented rows;
    a cell that differs from its original value wins)."""
    out, order = {}, []
    for r in rows:
        i = r.get('id')
        if i not in out:
            order.append(i)
            out[i] = dict(r)
            out[i].update(r.get('_orig') or {})
        for k in EDITABLE:
            if r.get(k, '') != (r.get('_orig') or {}).get(k, ''):
                out[i][k] = r.get(k, '')
    return [out[i] for i in order]


def spread_edits(rows, merged):
    """Copy merged values back onto every row of the same component."""
    by = {m.get('id'): m for m in merged}
    for r in rows:
        m = by.get(r.get('id'))
        if m:
            for k in EDITABLE:
                r[k] = m.get(k, '')
    return rows


def cell(row, key):
    v = row.get(key, '')
    return v if v is not None else ''


TEXT_LIMIT = 255        # Excel takes no longer quoted text; a longer cell is never read as a number or a date


def as_text(value):
    """A CSV cell that Google Sheets, LibreOffice and Excel all show as typed: ="0402" (ADR-293). Every column but ITEM
    and QTY is written this way, whatever it holds (Daniel 2026-12-24: format them all the same). Without it they turn
    the part number 0402 into 402 and 12E5 into 1200000. A blank cell stays blank."""
    text = str(value if value is not None else '')
    if not text or len(text) > TEXT_LIMIT:
        return text
    return '="%s"' % text.replace('"', '""')


def to_csv(rows, columns=None):
    cols = pick_columns(columns or KEYS)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n')
    w.writerow([HEADERS[k] for k in cols])
    # A layered list (items 1.1 to 1.10) writes its whole ITEM column as text too: as a number, 1.10 opens as 1.1.
    layered = any('.' in str(cell(r, 'item')) for r in rows)
    numbers = ('qty',) if layered else ('item', 'qty')
    for r in rows:
        w.writerow([cell(r, k) if k in numbers else as_text(cell(r, k)) for k in cols])
    return buf.getvalue()


def _col(i):
    s = ''
    i += 1
    while i:
        i, rem = divmod(i - 1, 26)
        s = chr(65 + rem) + s
    return s


def write_xlsx(path, rows, sheet='BOM', columns=None):
    """Minimal standard .xlsx (stdlib only; Fusion's Python has no openpyxl). Item is written as text."""
    cols = pick_columns(columns or KEYS)
    table = [[HEADERS[k] for k in cols]] + [[cell(r, k) for k in cols] for r in rows]
    xml_rows = []
    for ri, vals in enumerate(table, 1):
        cells = []
        for ci, v in enumerate(vals):
            ref = _col(ci) + str(ri)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cells.append('<c r="%s"><v>%s</v></c>' % (ref, v))
            else:
                cells.append('<c r="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                             % (ref, escape(str(v))))
        xml_rows.append('<row r="%d">%s</row>' % (ri, ''.join(cells)))
    ns = 'http://schemas.openxmlformats.org/'
    files = {
        '[Content_Types].xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="%spackage/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>' % ns,
        '_rels/.rels': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%spackage/2006/relationships"><Relationship Id="rId1" Type="%sofficeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>' % (ns, ns),
        'xl/workbook.xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="%sspreadsheetml/2006/main" xmlns:r="%sofficeDocument/2006/relationships"><sheets><sheet name="%s" sheetId="1" r:id="rId1"/></sheets></workbook>' % (ns, ns, escape(sheet)),
        'xl/_rels/workbook.xml.rels': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%spackage/2006/relationships"><Relationship Id="rId1" Type="%sofficeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>' % (ns, ns),
        'xl/worksheets/sheet1.xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="%sspreadsheetml/2006/main"><sheetData>%s</sheetData></worksheet>' % (ns, ''.join(xml_rows)),
    }
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, body in files.items():
            z.writestr(n, body)
    return path


FIELDS = {'part_number': 'part number', 'mfr_pn': 'MFR P/N', 'all': 'every change'}
SAID = 5        # lines the message box names; the rest is in the report file


def not_written(blocked, most=SAID):
    """What could not be written and why, for the message box: one line for each part and reason. blocked: as in `report`."""
    found = {}
    for name, field, why in blocked:
        found.setdefault((name, why), []).append(FIELDS.get(field, field))
    lines = ['%s (%s): %s' % (name, ', '.join(dict.fromkeys(fields)), why) for (name, why), fields in found.items()]
    if len(lines) > most:
        lines[most:] = ['%d more in the report file.' % (len(lines) - most)]
    return lines


def report(rows, blocked, missing=(), checks=()):
    """blocked: [(name, field, reason)]; missing: [(row, what it lacks)]; checks: lines on what to put right."""
    lines = ['SR BOM report', '', 'Parts: %d rows, %d pieces' % (len(rows), sum(int(r.get('qty') or 0) for r in rows))]
    lines += ['', 'Blocked (%d):' % len(blocked)] + ['  %s: %s - %s' % (name, FIELDS.get(field, field), why) for name, field, why in blocked]
    lines += ['', 'Checks (%d):' % len(checks)] + ['  %s' % c for c in checks]
    lines += ['', 'Still empty (%d):' % len(missing)] + ['  Item %s, %s: %s' % (r['item'], r['name'], what) for r, what in missing]
    return '\n'.join(lines) + '\n'
