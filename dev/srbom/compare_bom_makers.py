"""Run SR BOM and SR Drawing's own BOM on the design open in Fusion and write every difference (Daniel 2026-12-24: one
BOM maker, SR BOM). Reads only: nothing in the design is changed, saved or closed.

In Fusion's script runner: set SRDP_ROOT to the clone and SRDP_COMPARE_OUT to an empty folder, then run(None).
Writes <design>.compare.json (both lists, the raw reads, the differences) and <design>.compare.txt.
"""
import importlib
import json
import os
import re
import sys

CELLS = (('qty', 'QTY'), ('pn', 'PART NUMBER'), ('mfr', 'MFR P/N'), ('desc', 'DESCRIPTION'), ('mat', 'MATERIAL'))


def compare(bom, drawing):
    """bom, drawing: rows of {'name', 'qty', 'pn', 'mfr', 'desc', 'mat'} in list order. One line per difference."""
    out = []
    names = lambda rows: list(dict.fromkeys(r['name'] for r in rows))   # noqa: E731
    group = lambda rows, n: [r for r in rows if r['name'] == n]         # noqa: E731
    for n in names(bom):
        a, b = group(bom, n), group(drawing, n)
        if not b:
            out.append('only in SR BOM: %s (qty %s)' % (n, sum(r['qty'] for r in a)))
            continue
        if len(a) != len(b):
            out.append('%s: %d rows in SR BOM, %d in SR Drawing' % (n, len(a), len(b)))
        if len(a) == len(b) == 1:
            for key, head in CELLS:
                if a[0][key] != b[0][key]:
                    out.append('%s: %s "%s" in SR BOM, "%s" in SR Drawing' % (n, head, a[0][key], b[0][key]))
    out += ['only in SR Drawing: %s (qty %s)' % (n, sum(r['qty'] for r in group(drawing, n)))
            for n in names(drawing) if n not in names(bom)]
    both = [n for n in names(bom) if n in names(drawing)]
    if both != [n for n in names(drawing) if n in names(bom)]:
        out.append('the order of the rows differs')
    return out


def rows_of_sr_bom(rows):
    return [{'name': r['name'], 'qty': r['qty'], 'pn': r.get('part_number') or '', 'mfr': '',
             'desc': r.get('description') or '', 'mat': r.get('material') or ''} for r in rows]


def rows_of_sr_drawing(rows):
    return [{'name': r['component_name'], 'qty': r['qty'], 'pn': r.get('part_number') or '', 'mfr': r.get('mfr_pn') or '',
             'desc': r.get('description') or '', 'mat': r.get('material') or ''} for r in rows]


def no_description(records, drawing):
    """The rows whose part has no description in Fusion, with what DESCRIPTION shows instead: [(part number, shown)]. The
    file name, the part number and the description are three separate properties (Daniel 2026-12-24)."""
    blank = {(r.get('fusion_name') or r.get('name') or '').strip() for r in records if not (r.get('description') or '').strip()}
    return [(r['pn'] or r['mfr'] or 'no part number', r['desc']) for r in drawing if r['name'] in blank]


def run(_context):
    import adsk.core
    import adsk.fusion
    root, out = os.environ['SRDP_ROOT'], os.environ['SRDP_COMPARE_OUT']
    for path in (root, os.path.join(root, 'SRDrawing')):
        if path not in sys.path:
            sys.path.insert(0, path)
    core = importlib.import_module('SRBom.bom_core')
    ops = importlib.import_module('SRBom.bom_ops')
    import fusion_read
    import generate_sheet
    import lifecycle_fusion
    from srdp_lifecycle import flow
    app = adsk.core.Application.get()
    design = adsk.fusion.Design.cast(app.activeProduct)
    name = re.sub(r'[^\w.-]+', '_', app.activeDocument.name)
    work = os.path.join(out, name)
    os.makedirs(work, exist_ok=True)
    tree = ops.collect_tree(design)
    styles = {style: core.build_rows(tree, style) for style, _label in core.STYLES}
    fusion_read.list_step(work)
    records = lifecycle_fusion.component_records(design)
    flow.write_work(work, {'records': records, 'checks': [], 'step': None, 'bom_json': None, 'f3d': None})
    drawing = rows_of_sr_drawing(generate_sheet.model_bom_rows(work))
    lines = compare(rows_of_sr_bom(styles['parts']), drawing)
    blank = no_description(records, drawing)
    lines += ['no description in Fusion: %s shows "%s"' % row for row in blank]
    counts = {style: len(rows) for style, rows in styles.items()}
    head = ('%s: SR BOM rows %s; SR Drawing rows %d; differences %d; no description %d'
            % (name, counts, len(drawing), len(lines) - len(blank), len(blank)))
    with open(os.path.join(out, name + '.compare.json'), 'w', encoding='utf-8') as f:
        json.dump({'sr_bom': styles, 'sr_drawing': drawing, 'tree': tree, 'records': records, 'differences': lines}, f,
                  indent=1, default=str)
    with open(os.path.join(out, name + '.compare.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join([head] + lines) + '\n')
    print(head)
