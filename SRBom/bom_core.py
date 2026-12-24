"""Pure BOM helpers for the SR BOM add-in (no adsk import, unit-tested in tests/test_bom.py)."""
import csv
import io
import zipfile
from xml.sax.saxutils import escape

# Column key, header, in BOM order. Item is auto-numbered (1, 2 / 1.1, 1.2) and never editable.
# Fusion-writable: part_number, description, material (written to the component).
# Component name, vendor, vendor part number and notes are never BOM columns (Daniel's rule). The component
# name is still read so the report can say which component a message is about.
COLUMNS = [
    ('item', 'Item'),
    ('qty', 'QTY'),
    ('part_number', 'Part Number'),
    ('description', 'Part Description'),
    ('material', 'Material'),
]
KEYS = [k for k, _ in COLUMNS]
HEADERS = dict(COLUMNS)
EDITABLE = ['part_number', 'description', 'material']
REQUIRED = ['part_number', 'description', 'material']
DEFAULT_COLUMNS = ['item', 'qty', 'part_number', 'description', 'material']
STYLES = [('top', 'Top level'), ('indented', 'Indented (layered)'), ('parts', 'Parts only')]
DEFAULTS = {'folder': '', 'style': 'top', 'columns': DEFAULT_COLUMNS}
# Where SR Drawing keeps the material an engineer picked in its window (SRDrawing/lifecycle_fusion.py, ADR-201).
CHOSEN_GROUP, CHOSEN_NAME = 'SRDrawingPack', 'material_chosen'
NODE_FIELDS = ['id', 'name', 'part_number', 'description', 'material', '_soft']


def pick_columns(selected):
    """Selected column keys in BOM order (unknown keys dropped; never empty)."""
    sel = set(selected or [])
    out = [k for k in KEYS if k in sel]
    return out or list(DEFAULT_COLUMNS)


def _group(nodes):
    """[(first node, count)] grouping sibling occurrences by component id, first-seen order."""
    order, first, count = [], {}, {}
    for n in nodes:
        i = n['id']
        if i not in first:
            order.append(i)
            first[i] = n
            count[i] = 0
        count[i] += 1
    return [(first[i], count[i]) for i in order]


def _row(node, qty, item, level):
    r = {k: (list(node[k]) if k == '_soft' else node[k]) for k in NODE_FIELDS if k in node}
    r.update(item=item, qty=qty, level=level, top=level == 0, has_children=bool(node.get('children')))
    r['_orig'] = {k: r.get(k, '') for k in EDITABLE}
    return r


def build_rows(tree, style='top'):
    """tree: root's occurrences as nested dicts (NODE_FIELDS + 'children'). Styles:
    top = root's direct children only, qty per assembly; indented = every level, item 1, 1.1, 1.1.1,
    qty per one parent; parts = leaf parts only, total qty across the whole assembly."""
    rows = []
    if style == 'parts':
        totals, first, order = {}, {}, []

        def walk(nodes, mult):
            for n, c in _group(nodes):
                if n.get('children'):
                    walk(n['children'], mult * c)
                else:
                    if n['id'] not in first:
                        first[n['id']] = n
                        order.append(n['id'])
                        totals[n['id']] = 0
                    totals[n['id']] += mult * c
        walk(tree, 1)
        return [_row(first[i], totals[i], str(k), 0) for k, i in enumerate(order, 1)]

    def add(nodes, prefix, level):
        for k, (n, c) in enumerate(_group(nodes), 1):
            item = prefix + str(k)
            rows.append(_row(n, c, item, level))
            if style == 'indented' and n.get('children'):
                add(n['children'], item + '.', level + 1)
    add(tree, '', 0)
    return rows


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


def count_parts(component_names):
    """Ordered {component name: count} from the list of every occurrence's component name."""
    counts = {}
    for n in component_names:
        counts[n] = counts.get(n, 0) + 1
    return counts


def empty_cells(rows, required=REQUIRED):
    return [(r['name'], k) for r in rows for k in required if not str(r.get(k) or '').strip()]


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


def report(rows, blocked):
    """blocked: list of (row name, field, reason)."""
    lines = ['SR BOM report', '', 'Parts: %d rows, %d pieces' % (len(rows), sum(int(r.get('qty') or 0) for r in rows))]
    rows = merge_edits(rows) if any('id' in r for r in rows) else rows
    lines += ['', 'Blocked (%d):' % len(blocked)] + ['  %s: %s - %s' % b for b in blocked]
    emp = empty_cells(rows)
    lines += ['', 'Still empty (%d):' % len(emp)] + ['  %s: %s' % e for e in emp]
    return '\n'.join(lines) + '\n'


def material_unchosen(name, default, chosen=''):
    """True when a component only carries the material Fusion gives every new body: nobody chose it. Fusion's
    default counts as chosen once it was picked in SR Drawing's window (the same rule as SR Drawing, ADR-201)."""
    return bool(name and default and name == default and chosen != default)
