"""A parent view drives its child views (ADR-209).

A child is a view projected from another one (its link, SPEC "Views") or a section cut from it. It always shows its
parent's scale, display mode and quality, until the engineer breaks its link; after that it is a view of its own. A
detail view draws its parent's lines, so it shows the parent's display anyway; its scale is its own, and moves up or
down the scale list with its parent's.

The sheet scale (title block) is set per sheet. A new one moves every view on that sheet by the same number of steps
up or down the scale list. The scale of a sheet's main view is the sheet's scale, so the title block always agrees
with the drawing.

Every function changes the DrawingDocument it is given.
"""
from .annotate import scale_value
from .model import find_element, resolved_view, sheet_scale
from .viewsheet import STD_SCALES, scale_label, view_geometry

SAME = 1e-6


def views_on(sheet):
    return [el for el in sheet.get('elements') or [] if el.get('type') == 'view']


def driver_of(el):
    """The id of the view that drives `el`, or None: a view of its own (or freed with Break link)."""
    link = el.get('link') or {}
    if link.get('linked') and link.get('parent'):
        return link['parent']
    if el.get('kind') == 'section' and el.get('parent') and not el.get('own'):
        return el['parent']
    return None


def driver(doc, el):
    """The view that drives `el`, or None when it has none on this drawing."""
    vid = driver_of(el)
    found = find_element(doc, vid)[1] if vid else None
    return found if found is not None and found is not el else None


def refuse_driven(doc, el):
    """Scale and display are set on the parent: a child follows."""
    parent = driver(doc, el)
    if parent is not None:
        raise ValueError('%s follows %s. Change %s, or Break link first.' % (
            el.get('label') or el['id'], parent.get('label') or parent['id'], parent.get('label') or parent['id']))


def followers(doc, vid):
    """[(sheet, view)] driven by view `vid`, down the line, parents before children."""
    out, line, seen = [], [vid], {vid}
    for i in line:
        for sheet in doc.sheets:
            for el in views_on(sheet):
                if el['id'] not in seen and driver_of(el) == i:
                    seen.add(el['id'])
                    line.append(el['id'])
                    out.append((sheet, el))
    return out


def shown_value(doc, sheet, el):
    return scale_value(resolved_view(doc, sheet, el).get('scale') or sheet_scale(doc, sheet)) or 1.0


def _own_text(doc, sheet, value):
    """The scale a view keeps for itself: None when it is the sheet's."""
    have = scale_value(sheet_scale(doc, sheet))
    return None if have and abs(have - value) < SAME * value else scale_label(value)


def step_value(value, old, new):
    """`value` moved as `old` moves to `new`: the same number of steps on the scale list. A scale that is not on the list,
    or would leave it, changes by the same factor instead."""
    ladder = [v for v, _label in STD_SCALES]

    def spot(v):
        return next((i for i, x in enumerate(ladder) if abs(x - v) < SAME * v), None)
    i, a, b = spot(value), spot(old), spot(new)
    if None not in (i, a, b) and 0 <= i + b - a < len(ladder):
        return ladder[i + b - a]
    return value * new / old


def _step_details(doc, vid, old, new):
    """The details drawn from view `vid`, whose scale went from `old` to `new`."""
    for sheet in doc.sheets:
        for el in views_on(sheet):
            if el.get('kind') == 'detail' and el.get('parent') == vid:
                step_detail(doc, sheet, el, old, new)


def step_detail(doc, sheet, el, old, new):
    d = el.get('detail') or {}
    if d.get('scale') and (d.get('scale_mode') or 'custom') == 'custom' and scale_value(d['scale']):
        d['scale'] = scale_label(step_value(scale_value(d['scale']), old, new))


class _Frames(object):
    """Keeps each detail's frame round its circle when its scale changes: the centre stays, the size follows."""
    def __init__(self, doc):
        self.doc = doc
        self.was = {el['id']: shown_value(doc, s, el) for s in doc.sheets for el in views_on(s)
                    if el.get('kind') == 'detail'}

    def fit(self):
        for sheet in self.doc.sheets:
            for el in views_on(sheet):
                was = self.was.get(el['id'])
                k = shown_value(self.doc, sheet, el) / was if was else 1.0
                if abs(k - 1.0) > SAME:
                    w, h = float(el['w']), float(el['h'])
                    el['x'] = round(float(el['x']) + w * (1.0 - k) / 2.0, 4)
                    el['y'] = round(float(el['y']) + h * (1.0 - k) / 2.0, 4)
                    el['w'], el['h'] = round(w * k, 4), round(h * k, 4)


def _follow_scale(doc, vid):
    """Give every view driven by `vid` its scale; their own details step along. Returns the ids changed."""
    sheet, el = find_element(doc, vid)
    want = shown_value(doc, sheet, el)
    changed = []
    for s, child in followers(doc, vid):
        have = shown_value(doc, s, child)
        child['scale'] = _own_text(doc, s, want)
        if abs(have - want) > SAME * want:
            changed.append(child['id'])
            _step_details(doc, child['id'], have, want)
    return changed


def _put_sheet_scale(doc, sheet, text):
    """This sheet's scale. Sheet 1's is also the drawing's (what a new sheet starts at); the other sheets keep theirs: written down only
    where they took it from sheet 1, as one whose views say it goes on following them."""
    if doc.sheets and sheet is doc.sheets[0]:
        others = [(other, sheet_scale(doc, other)) for other in doc.sheets[1:]
                  if not other.get('scale') and views_on(other)]        # a sheet with only tables prints sheet 1's (ADR-332)
        doc.properties['scale'] = text
        sheet.pop('scale', None)
        for other, was in others:
            if sheet_scale(doc, other) != was:
                other['scale'] = was
    else:
        sheet['scale'] = text


def main_view(sheet):
    """The view whose scale is the sheet's: the first straight-on view of its own that drives another view on the sheet,
    or the only straight-on one, or the only view there is, such as an exploded view or a flat pattern (ADR-332). None on a sheet of
    details or of several pictorial views."""
    from .project import PICTORIAL
    own = [el for el in views_on(sheet) if (el.get('kind') or 'standard') == 'standard' and driver_of(el) is None
           and (view_geometry(el.get('geom')) or {}).get('name') not in (None,) + tuple(PICTORIAL)]
    alone = [el for el in views_on(sheet) if el.get('kind') != 'detail']
    if not own and len(alone) == 1 and driver_of(alone[0]) is None:
        return alone[0]
    driving = {driver_of(el) for el in views_on(sheet)}
    return next((el for el in own if el['id'] in driving), own[0] if len(own) == 1 else None)


def set_view_scale(doc, sheet, el, text):
    """One view's scale (None: the sheet's), and its children's with it. Returns the ids of the children changed."""
    refuse_driven(doc, el)
    frames = _Frames(doc)
    was = shown_value(doc, sheet, el)
    now = scale_value(text or sheet_scale(doc, sheet)) or 1.0
    if el is main_view(sheet) and _own_text(doc, sheet, now):
        # The title block follows the main view; what followed the sheet scale before keeps its size.
        stay = [(o, shown_value(doc, sheet, o)) for o in views_on(sheet) if o is not el and driver_of(o) is None
                and (o.get('kind') != 'detail' or (o.get('detail') or {}).get('scale_mode') == 'sheet')]
        _put_sheet_scale(doc, sheet, scale_label(now))
        for other, value in stay:
            if other.get('kind') == 'detail':
                other['detail'].update(scale_mode='custom', scale=scale_label(value))
            else:
                other['scale'] = _own_text(doc, sheet, value)
    el['scale'] = _own_text(doc, sheet, now)
    if abs(was - now) > SAME * now:
        _step_details(doc, el['id'], was, now)
    changed = _follow_scale(doc, el['id'])
    frames.fit()
    return changed


def set_sheet_scale(doc, sheet, text):
    """One sheet's scale: every view on it moves the same number of steps; children on other sheets follow."""
    frames = _Frames(doc)
    old, new = scale_value(sheet_scale(doc, sheet)), scale_value(text)
    on = views_on(sheet)
    before = {el['id']: shown_value(doc, sheet, el) for el in on}
    _put_sheet_scale(doc, sheet, text)
    for el in on:
        if el.get('kind') == 'detail':
            if old:
                step_detail(doc, sheet, el, old, new)
        elif el.get('scale') and scale_value(el['scale']):
            el['scale'] = _own_text(doc, sheet, step_value(before[el['id']], old, new) if old else before[el['id']])
    mine = {el['id'] for el in on}
    for el in on:
        now = shown_value(doc, sheet, el)
        for s in doc.sheets:
            if s is sheet:
                continue
            for other in views_on(s):
                if other.get('kind') == 'detail' and other.get('parent') == el['id'] and abs(now - before[el['id']]) > SAME * now:
                    step_detail(doc, s, other, before[el['id']], now)
        if driver_of(el) not in mine:
            _follow_scale(doc, el['id'])
    frames.fit()


def follow_display(doc, vid):
    """Give every view driven by `vid` its display mode and quality. Returns the ids changed."""
    from .engines import display_of
    want = display_of(find_element(doc, vid)[1])
    changed = []
    for _s, child in followers(doc, vid):
        if display_of(child) != want:
            child['style'], child['quality'] = want
            child.pop('tangent', None)
            changed.append(child['id'])
    return changed


def orphan(el):
    """Break link: the view keeps what it shows now and stops following."""
    from .viewsheet import FREE_LINK
    el['link'] = dict(FREE_LINK)
    if el.get('kind') == 'section':
        el['own'] = True
