"""Steps too small to read on a part drawing (handbuilt-cad DRAWING-RULES 48, ADR-240).

A 1.5 mm lip at 1:2 is two lines 0.75 mm apart: nobody can read which size belongs to which line, so it needs a detail.
The engine never adds a detail by itself; it names the step and the view, for the editor's Checks tab, where one click
on Add detail draws the one `detail_for` proposes (ADR-248)."""
from .anchors import snap_index, to_sheet, view_place
from .features import num
from .partdims import SHEET, STEP_TOL, _model_axis, _view_name
from .sheetmetal import data_of
from .suggest import STANDARD_SCALES
from .units import shown_units

READ_MM = 1.0       # sheet mm: two lines closer than this run together (the small-corner limit, partdims.MIN_ROUND)
DETAIL_MM = 3.0     # sheet mm: what the suggested scale opens the step to
BESIDE_MM = 3.0     # sheet mm: lines further apart than this along their length are not one step
DETAIL_WIDE = 50.0  # sheet mm: how wide the proposed detail is drawn, where its circle can be that size
CIRCLE_R = (2.0, 8.0)     # sheet mm: smallest and largest circle on the parent
OVERVIEW = ('v_front', 'v_top', 'v_right')     # the first sheet's views: they carry no sizes beside a Dimensions sheet


def _lines(place, k, at):
    """[(from, to)] along the other axis: the solid straight lines that stand at `at` on axis k of the view."""
    other = 1 - k
    return [sorted((e['a'][other], e['b'][other])) for e in snap_index(place['geom']).edges if e['style'] == 'vis'
            and abs(e['a'][k] - at) <= STEP_TOL and abs(e['b'][k] - at) <= STEP_TOL and abs(e['a'][other] - e['b'][other]) > STEP_TOL]


def _meet(p, q):
    """Where two lines side by side start to run together, or the middle of the gap between them."""
    lo, hi = max(p[0], q[0]), min(p[1], q[1])
    return lo if hi > lo else (lo + hi) / 2.0


def small_steps(doc):
    """[(step mm, sheet, view, view scale, (x, y) of the step on the sheet)]: neighbouring flat faces drawn under READ_MM apart in every view that shows
    both as solid lines beside each other and can hold sizes; the view is the one that draws the step largest."""
    faces = {}
    for axis, at in doc.properties.get('model_steps') or []:
        faces.setdefault(int(axis), set()).add(float(at))
    sheet_metal = data_of(doc.properties)
    wall = float((sheet_metal or {'facts': {}})['facts'].get('thickness') or 0.0)       # the sheet's two sides are no step
    pairs = [(axis, a, b) for axis, ats in sorted(faces.items()) for a, b in zip(sorted(ats), sorted(ats)[1:])
             if b - a > STEP_TOL and abs(b - a - wall) > STEP_TOL]
    if doc.bom or not pairs:
        return []
    skip = OVERVIEW if any(s.get('id') == SHEET for s in doc.sheets) else ()
    places = [(sheet, el, view_place(doc, sheet, el)) for sheet in doc.sheets for el in sheet.get('elements') or []
              if el.get('type') == 'view' and el.get('id') not in skip]
    out = []
    for axis, a, b in pairs:
        best = None
        for sheet, el, place in places:
            for k in (0, 1) if place is not None else ():
                ax = _model_axis(place, k)
                if ax is None or ax[0] != axis or (best and place['s'] <= best[3]):
                    continue
                one, two = (_lines(place, k, at if ax[1] else -at) for at in (a, b))
                near = [(max(p[0], q[0]) - min(p[1], q[1]), _meet(p, q)) for p in one for q in two]
                near = [n for n in near if n[0] * place['s'] <= BESIDE_MM]
                if near:
                    mid = (a + b) / 2.0 if ax[1] else -(a + b) / 2.0
                    at = min(near)[1]
                    best = (b - a, sheet, el, place['s'], to_sheet(place, *((mid, at) if k == 0 else (at, mid))))
        if best and best[0] * best[3] < READ_MM:
            out.append(best)
    return out


def _opens(size):
    """The smallest standard scale that draws a step of `size` mm at least DETAIL_MM wide."""
    return next((s for s in STANDARD_SCALES if s * size >= DETAIL_MM), STANDARD_SCALES[-1])


def detail_for(doc, view_id):
    """{'cx', 'cy', 'r', 'scale'}: the circle (sheet mm) and scale of a detail that opens the first small step of a view, with
    every other small step the circle takes in; None when the view has none."""
    steps = [s for s in small_steps(doc) if s[2].get('id') == view_id]
    if not steps:
        return None
    (cx, cy), shown = steps[0][4], steps[0][3]
    sizes = [steps[0][0]]
    while True:
        scale = _opens(min(sizes))
        radius = min(CIRCLE_R[1], max(CIRCLE_R[0], DETAIL_WIDE / 2.0 * shown / scale))
        inside = [s[0] for s in steps if (s[4][0] - cx) ** 2 + (s[4][1] - cy) ** 2 <= (0.8 * radius) ** 2]
        if not inside or min(inside) >= min(sizes):
            return {'cx': round(cx, 4), 'cy': round(cy, 4), 'r': round(radius, 4), 'scale': '%g:1' % scale}
        sizes = inside


def step_checks(doc):
    """[(text, sheet, view)]: one line per view, with its steps and the scale a detail needs."""
    units, views = shown_units(doc.properties), {}
    for size, sheet, el, _s, _at in small_steps(doc):
        views.setdefault((sheet.get('id'), el.get('id')), (sheet, el, []))[2].append(size)
    out = []
    for sheet, el, sizes in views.values():
        scale = _opens(min(sizes))
        said = ' and '.join(num(s, units) for s in sorted({round(s, 3) for s in sizes})[:3])
        out.append(('%s of %s in the %s view on sheet %d %s too small to read at its scale: add a detail there, about %g:1'
                    % (('a step', said, _view_name(el), doc.sheets.index(sheet) + 1, 'is', scale) if len(sizes) == 1 else
                       ('%d steps' % len(sizes), said, _view_name(el), doc.sheets.index(sheet) + 1, 'are', scale)), sheet, el))
    return out
