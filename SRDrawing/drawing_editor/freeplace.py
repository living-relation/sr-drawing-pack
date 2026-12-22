"""Where a view goes when the engineer double-clicks it instead of dragging it: the empty place nearest the middle of
the sheet that holds the view and its caption (ADR-192). On a full sheet it goes where it covers the least, and the
Checks tab says what it covers."""
GAP = 4.0           # mm of paper left round the view
CAPTION = 9.0       # mm under it for its caption
STEP = 5.0


def free_centre(ses, doc, el):
    """(cx, cy) on the sheet that holds view `el` of the drawing dict `doc`."""
    from sheet2d.model import FRAME_MARGIN, DrawingDocument, _sheet_wh
    from .agent import _boxes
    model = DrawingDocument.from_dict(doc)
    sheet = next(s for s in model.sheets if any(e.get('id') == el['id'] for e in s.get('elements') or []))
    wide, high = _sheet_wh(model, sheet)
    taken = [b[:4] for b in _boxes(ses, doc, sheet['id']) if b[4].split(' ')[-1] != el['id']]
    half_w, up, down = float(el['w']) / 2.0 + GAP, float(el['h']) / 2.0 + GAP, float(el['h']) / 2.0 + CAPTION
    mx, my = wide / 2.0, high / 2.0
    best = None
    x = FRAME_MARGIN + half_w
    while x <= wide - FRAME_MARGIN - half_w:
        y = FRAME_MARGIN + down
        while y <= high - FRAME_MARGIN - up:
            covers = sum(max(0.0, min(x + half_w, b[2]) - max(x - half_w, b[0]))
                         * max(0.0, min(y + up, b[3]) - max(y - down, b[1])) for b in taken)
            cost = (round(covers, 1), (x - mx) ** 2 + (y - my) ** 2)
            if best is None or cost < best[0]:
                best = (cost, x, y)
            y += STEP
        x += STEP
    return (best[1], best[2]) if best else (mx, my)
