"""What does not fit on the drawing, in the engineer's words, for the Checks tab (ADR-190): views on top of each other,
and anything on the title block, tolerance block, revision table, BOM table or border. It only tells; nothing here moves
an item or stops a save. The boxes are the agent helper's (agent._boxes), so both say the same."""
from sheet2d.layoutcheck import _touches
from sheet2d.model import FRAME_MARGIN, DrawingDocument, _sheet_wh, item_of, note_number

SLACK = 1.5          # mm: frames this close to each other share only empty paper
BLOCKS = {'the rev log': 'the revision table'}


def _short(text, n=28):
    text = ' '.join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rstrip() + '\u2026'


def _name(doc, sheet, el):
    kind = el.get('type')
    if kind == 'view':
        return el.get('label') or 'A view'
    if kind == 'dim':
        from sheet2d.render import dimension_text
        return 'Dimension %s' % _short(dimension_text(doc, sheet, el))
    if kind == 'hole':
        from sheet2d.annotate import hole_callout_lines
        return 'Hole callout %s' % _short(hole_callout_lines(el, doc.hole_tol, doc.properties)[0])
    if kind == 'balloon':
        return 'Balloon %s' % (item_of(doc, el.get('bom_key')) or '')
    if kind == 'text_note':
        from sheet2d.richtext import plain_text
        return 'Note %s' % _short(plain_text(el.get('paras')))
    if kind == 'note_flag':
        return 'Flag %s' % (note_number(doc, el.get('note_key')) or '')
    return {'rev_mark': 'Rev marker %s' % (el.get('rev') or ''), 'weld': 'Weld symbol', 'weld_key': 'The weld key',
            'notes': 'The notes list'}.get(kind)


def _no_balloon(doc):
    """One line for the BOM items no balloon on any sheet points at (ADR-201)."""
    has = {el.get('bom_key') for sheet in doc.sheets for el in sheet.get('elements') or [] if el.get('type') == 'balloon'}
    left = [str(item_of(doc, row.get('key'))) for row in doc.bom if row.get('shown', True) and row.get('key') not in has]
    if not has or not left:
        return []
    return [{'text': 'No balloon for BOM item%s %s' % ('' if len(left) == 1 else 's', _some(left)),
             'sheet': doc.sheets[0].get('id'), 'id': '', 'kind': ''}]


def _typed_fasteners(doc):
    """One line for the screws, nuts and washers whose number is not SR Fastener's (ADR-201)."""
    from srdp_lifecycle.hardware import typed_fastener
    bad = [str(item_of(doc, row.get('key'))) for row in doc.bom
           if row.get('shown', True) and typed_fastener(row.get('pn'), row.get('desc'), row.get('mfr'))]
    if not bad:
        return []
    return [{'text': 'BOM item%s %s: insert with SR Fastener' % ('' if len(bad) == 1 else 's', _some(bad)),
             'sheet': doc.sheets[0].get('id'), 'id': '', 'kind': ''}]


def _some(items):
    return ', '.join(items[:8]) + (' and %d more' % (len(items) - 8) if len(items) > 8 else '')


def sheet_checks(ses):
    """[{text, sheet, id, kind}]: one line per problem; id and kind name the item a click selects."""
    from .agent import _boxes
    doc = DrawingDocument.from_dict(ses.doc)
    out = _no_balloon(doc) + _typed_fasteners(doc)
    for index, sheet in enumerate(doc.sheets):
        by_id = {el.get('id'): el for el in sheet.get('elements') or []}
        wide, high = _sheet_wh(doc, sheet)
        room = (FRAME_MARGIN, FRAME_MARGIN, wide - FRAME_MARGIN, high - FRAME_MARGIN)
        zones, items = [], {}
        for x0, y0, x1, y1, what in _boxes(ses, sheet_id=sheet.get('id')):
            ident = what.split(' ')[-1]
            if ident in by_id and not what.startswith('the '):
                items.setdefault(ident, []).append((x0, y0, x1, y1))
            else:
                zones.append((BLOCKS.get(what, what), (x0, y0, x1, y1)))
        where = ' (sheet %d)' % (index + 1) if len(doc.sheets) > 1 else ''

        def add(el, text):
            out.append({'text': text + where, 'sheet': sheet.get('id'), 'id': el['id'], 'kind': el['type']})
        views = []
        for ident, boxes in items.items():
            el = by_id[ident]
            name = _name(doc, sheet, el)
            if not name:
                continue
            hit = [z for z, rect in zones if any(_touches(b, rect) for b in boxes)]
            if any(b[0] < room[0] - 0.05 or b[1] < room[1] - 0.05 or b[2] > room[2] + 0.05 or b[3] > room[3] + 0.05 for b in boxes):
                add(el, '%s runs over the border' % name)
            for z in hit:
                add(el, '%s is on %s' % (name, z))
            if el['type'] == 'view':
                b = boxes[0]
                for other, name2, c in views:
                    if min(b[2], c[2]) - max(b[0], c[0]) > SLACK and min(b[3], c[3]) - max(b[1], c[1]) > SLACK:
                        add(el, '%s is on top of %s' % (name, name2))
                views.append((el, name, b))
    return out
