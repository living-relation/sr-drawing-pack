"""PDF export of what the editor shows.

The PDF goes through the engine's own sheet item list (sheet2d.render.render_sheets), the same list the screen
draws (sheet2d.scene), so the PDF and the screen cannot drift apart.

The engine writes no DXF at all (ADR-127, Daniel 2026-12-12): the machines run on the DXF the engineer makes in their
own software, and any error in a second DXF path could break a cut. That DXF is attached at Save to vault or uploaded
in sparkCAD.
"""
from sheet2d.model import DrawingDocument
from sheet2d.render import export_pdf as _engine_pdf


def export_pdf(doc, path):
    pages, missing = _engine_pdf(DrawingDocument.from_dict(doc), path)
    return {'path': path, 'pages': pages, 'missing_glyphs': sorted(missing or [])}
