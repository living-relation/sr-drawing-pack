"""From a list of every part to one row for every sub-assembly that is its own file (Daniel 2026-12-24, ADR-317).

A drawing made before that rule keeps the list it has, also when its model changes. After a Rebuild the page shows the new
list beside what goes; nothing changes until the engineer says so (`offer`, `take`). One step to undo.
"""
import copy

from sheet2d.bomlink import NO_NUMBER, numberless
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument, layout_bom

TAKEN = 'bom_by_file'       # the drawing's property: its list goes by files (generate_sheet sets it on a new drawing)


def _balloons(doc):
    return [(sheet, el) for sheet in doc['sheets'] for el in sheet.get('elements') or [] if el.get('type') == 'balloon']


def _said(row):
    return {'item': row.get('item'), 'qty': row.get('qty'), 'desc': row.get('desc') or '',
            'number': NO_NUMBER if numberless(row.get('pn'), row.get('mfr')) else row.get('pn') or row.get('mfr')}


def _changed(doc, rows):
    """(the drawing with the new list, what changed)."""
    out = execute(copy.deepcopy(doc), 'refresh_bom', {'components': rows})
    return out['document'], out['result']


def offer(doc, rows):
    """What the page shows: the new list, and the rows that go."""
    new, report = _changed(doc, rows)
    was = {row['key']: row for row in doc['bom']}
    gone = [was[rec['key']] for rec in report['removed']]
    return {'rows': [dict(_said(row), sub=bool(row.get('sub')), was=(was.get(row['key']) or {}).get('qty')) for row in new['bom']],
            'gone': [dict(_said(row), typed=row.get('mfr') if row.get('mfr_edited') else '') for row in gone],
            'before': len(doc['bom'])}


def take(doc, rows, step=None, spot=None):
    """The drawing with the new list. A balloon on a part that now belongs to a sub-assembly becomes that sub-assembly's: one
    for each view the engineer put one on, else one in all. BOM sheets left without a row go. spot(doc, sheet id, view, x, y,
    radius): where a balloon has room (Session._bubble_spot)."""
    at = _parts_under(doc, step) if step else {}
    old = [(sheet['id'], copy.deepcopy(el)) for sheet, el in _balloons(doc)]
    kept = {row['key']: row.get('review') for row in doc['bom']}
    earlier = copy.deepcopy(doc.get('properties', {}).get('bom_removed'))
    new, report = _changed(doc, rows)
    for row in new['bom']:                  # the engineer has just looked the whole list over
        row.pop('review', None)
        row.pop('balloon_new', None)
        if kept.get(row['key']):
            row['review'] = kept[row['key']]
    new['properties'].update({TAKEN: True, 'bom_removed': earlier})
    _hand_over(new, old, at, step, spot)
    drawing = DrawingDocument.from_dict(new)
    used = {seg['sheet'] for seg in layout_bom(drawing)['segments'] if seg.get('rows')}
    first = new['sheets'][0]['id']
    new['sheets'] = [s for s in new['sheets'] if s['id'] == first or s['id'] in used or not s.get('elements')
                     or any(e.get('type') != 'bom' for e in s['elements'])]
    return new, {'before': len(doc['bom']), 'rows': len(new['bom']), 'removed': len(report['removed'])}


def _parts_under(doc, step):
    """{balloon id: the solid its line points at}."""
    from sheet2d.partpick import solid_at

    from . import links
    drawing, out = DrawingDocument.from_dict(doc), {}
    for _sheet, el in _balloons(doc):
        solid = (el.get('link') or {}).get('solid')
        if solid is None and el.get('view') and el.get('ax') is not None:
            try:
                solid = solid_at(step, drawing, links.find_view(doc, el['view'])[1], el['ax'], el['ay'])[0]
            except Exception:  # noqa: BLE001 - a view without lines: nobody can say, so the balloon stays its row's
                solid = None
        if solid is not None and solid >= 0:
            out[el['id']] = solid
    return out


def _hand_over(doc, old, at, step, spot):
    """Each sub-assembly takes over a balloon of a part in it."""
    from sheet2d.partpick import _owned, bom_key_of, names_apart
    subs = {row['key'] for row in doc['bom'] if row.get('sub')}
    if not at or not subs:
        return
    drawing = DrawingDocument.from_dict(doc)
    names = names_apart(step, drawing, _owned(step)[0])
    sheets = {s['id']: s for s in doc['sheets']}
    exploded = {e['id'] for s in doc['sheets'] for e in s.get('elements') or [] if e.get('type') == 'view' and e.get('kind') == 'exploded'}
    has, views, lost = set(), set(), []
    # the engineer's own first, then the exploded views', then the first sheet's
    for sid, el in sorted(old, key=lambda b: (bool(b[1].get('auto')), b[1].get('view') not in exploded)):
        solid = at.get(el['id'])
        key = bom_key_of(drawing, names[solid]) if solid is not None and solid < len(names) else None
        if key not in subs:
            continue
        sheet = sheets[sid]
        sheet['elements'] = [e for e in sheet['elements'] if e['id'] != el['id']]
        lost.append(el)
        if key in has if el.get('auto') else (key, el.get('view')) in views:
            continue
        has.add(key)
        views.add((key, el.get('view')))
        sheet['elements'].append(dict(el, bom_key=key))
    _on_another_piece(doc, lost, step, spot)


def _on_another_piece(doc, lost, step, spot):
    """A part that sits in the design as well keeps a balloon: on a piece of its own, in the view that had one."""
    from sheet2d.canvas import balloon_radius
    from sheet2d.model import item_of
    from sheet2d.partpick import _frame, _geom, bom_key_of, leader_tips, link_for, parts_shown

    from . import links
    rows, tips = {row['key'] for row in doc['bom']}, {}
    for el in lost:
        key, vid = el.get('bom_key'), el.get('view')
        if key not in rows or any(b.get('bom_key') == key for _s, b in _balloons(doc)):
            continue
        sheet, view = links.find_view(doc, vid)
        drawing = DrawingDocument.from_dict(doc)
        geom = _geom(view)
        if vid not in tips:
            found = leader_tips(drawing, view, geom, parts_shown(step, drawing, view, geom))
            tips[vid] = {bom_key_of(drawing, name): tip for name, tip in found.items()}
        tip = tips[vid].get(key)
        if tip is None:
            continue
        x, y = spot(doc, sheet['id'], view, tip['x'], tip['y'], balloon_radius(item_of(drawing, key) or ''))
        u, v = _frame(drawing, view, geom)[0](tip['x'], tip['y'])
        sheet['elements'].append(dict(el, x=x, y=y, ax=tip['x'], ay=tip['y'], link=link_for(drawing, view, geom, tip['solid'], u, v)))
