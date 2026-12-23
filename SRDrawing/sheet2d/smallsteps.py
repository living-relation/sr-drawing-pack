"""Steps too small to read on a part drawing (handbuilt-cad DRAWING-RULES 48, ADR-240).

A 1.5 mm lip at 1:2 is two lines 0.75 mm apart: nobody can read which size belongs to which line, so it needs a detail.
The engine never adds a detail by itself; it names the step and the view, for the editor's Checks tab."""
from .anchors import snap_index, view_place
from .features import num
from .partdims import SHEET, STEP_TOL, _model_axis, _view_name
from .suggest import STANDARD_SCALES
from .units import shown_units

READ_MM = 1.0       # sheet mm: two lines closer than this run together (the small-corner limit, partdims.MIN_ROUND)
DETAIL_MM = 3.0     # sheet mm: what the suggested scale opens the step to
BESIDE_MM = 3.0     # sheet mm: lines further apart than this along their length are not one step
OVERVIEW = ('v_front', 'v_top', 'v_right')     # the first sheet's views: they carry no sizes beside a Dimensions sheet


def _lines(place, k, at):
    """[(from, to)] along the other axis: the solid straight lines that stand at `at` on axis k of the view."""
    other = 1 - k
    return [sorted((e['a'][other], e['b'][other])) for e in snap_index(place['geom']).edges if e['style'] == 'vis'
            and abs(e['a'][k] - at) <= STEP_TOL and abs(e['b'][k] - at) <= STEP_TOL and abs(e['a'][other] - e['b'][other]) > STEP_TOL]


def small_steps(doc):
    """[(step mm, sheet, view, view scale)]: neighbouring flat faces drawn under READ_MM apart in every view that shows
    both as solid lines beside each other and can hold sizes; the view is the one that draws the step largest."""
    faces = {}
    for axis, at in doc.properties.get('model_steps') or []:
        faces.setdefault(int(axis), set()).add(float(at))
    pairs = [(axis, a, b) for axis, ats in sorted(faces.items()) for a, b in zip(sorted(ats), sorted(ats)[1:]) if b - a > STEP_TOL]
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
                if any((max(p[0], q[0]) - min(p[1], q[1])) * place['s'] <= BESIDE_MM for p in one for q in two):
                    best = (b - a, sheet, el, place['s'])
        if best and best[0] * best[3] < READ_MM:
            out.append(best)
    return out


def step_checks(doc):
    """[(text, sheet, view)]: one line per view, with its steps and the scale a detail needs."""
    units, views = shown_units(doc.properties), {}
    for size, sheet, el, _s in small_steps(doc):
        views.setdefault((sheet.get('id'), el.get('id')), (sheet, el, []))[2].append(size)
    out = []
    for sheet, el, sizes in views.values():
        scale = next((s for s in STANDARD_SCALES if s * min(sizes) >= DETAIL_MM), STANDARD_SCALES[-1])
        said = ' and '.join(num(s, units) for s in sorted({round(s, 3) for s in sizes})[:3])
        out.append(('%s of %s in the %s view on sheet %d %s too small to read at its scale: add a detail there, about %g:1'
                    % (('a step', said, _view_name(el), doc.sheets.index(sheet) + 1, 'is', scale) if len(sizes) == 1 else
                       ('%d steps' % len(sizes), said, _view_name(el), doc.sheets.index(sheet) + 1, 'are', scale)), sheet, el))
    return out
