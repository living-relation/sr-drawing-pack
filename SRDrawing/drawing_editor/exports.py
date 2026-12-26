"""PDF export of what the editor shows.

The PDF goes through the engine's own sheet item list (sheet2d.render.render_sheets), the same list the screen
draws (sheet2d.scene), so the PDF and the screen cannot drift apart.

The engine writes no DXF at all (ADR-127, Daniel 2026-12-12): the machines run on the DXF Fusion exports itself, and
any error in a second DXF path could break a cut. The shop DXF is Fusion's, attached at Save to vault or uploaded in
sparkCAD.
"""
from drawing_editor.csv_text import as_text
from sheet2d.model import DrawingDocument
from sheet2d.render import export_pdf as _engine_pdf


def export_pdf(doc, path, info=None):
    pages, missing = _engine_pdf(DrawingDocument.from_dict(doc), path, info)
    return {'path': path, 'pages': pages, 'missing_glyphs': sorted(missing or [])}


def write_parts_list(doc, path):
    """The assembly's parts list for the vault: the drawing's own BOM rows (same cells as the sheet's table, ADR-134
    locks them to the part files) as a CSV. sparkCAD's Assembly part type asks for a parts list, and the editor is
    the one place that has the finished rows (found in the 12-14 and 12-17 walk-throughs: Save to vault refused
    'parts_list: no file')."""
    import csv
    from sheet2d.canvas import BOM_HEADS, bom_row_cells
    rows = (doc.get('bom') if isinstance(doc, dict) else getattr(doc, 'bom', None)) or []
    if not rows:
        raise ValueError('this assembly drawing has no parts list, and an assembly always sends one. Click Rebuild to read it again')
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(BOM_HEADS)
        for row in rows:
            item, qty, *words = bom_row_cells(row)
            w.writerow([item, qty] + [as_text(c) for c in words])
    return {'path': path, 'rows': len(rows)}
