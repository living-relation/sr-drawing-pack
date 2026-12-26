"""Turn a drawing document into sheet primitives and a PDF."""
from .annotate import dim_measure, dim_text, hole_callout_lines, scale_value, view_caption
from .detail import draw_detail_mark, draw_detail_outline
from .canvas import (
    Sheet, draw_angle_dimension, draw_balloon, draw_bom, draw_center_mark, draw_dimension, draw_frame,
    draw_hole_callout, draw_leader_note, draw_note_flag, draw_notes, draw_out_of_date, draw_radial_dimension, draw_view_box,
)
from .model import (
    _bom_colw, _bom_text_h, find_element, item_of, layout_bom, note_number, notes_with_auto, resolved_title,
    resolved_view, sheet_scale, size_of,
)
from .engines import SHADED
from .pdf import write_pdf
from .section import draw_section_mark, section_out_of_date
from .exploded import exploded_out_of_date, view_trails
from . import auxview, ordlines
from .detailview import detail_out_of_date
from .viewsheet import draw_view_lines, geometry_pct, min_line_mm, small_feature_mm, view_geometry, view_stale

LINKED_KINDS = ('detail', 'section')
OUT_OF_DATE = 'Out of date: parent view changed'
EXPLODE_OUT_OF_DATE = 'Out of date: model or explode plan changed'  # exploded views (ADR-123)


def render_sheets(doc):
    """One canvas.Sheet per document sheet, in order."""
    if not doc.sheets:
        raise ValueError('the drawing has no sheets')
    from .anchors import reanchor
    from .savedwords import keep, keep_items, kept_rows
    reanchor(doc)   # annotations tied to views follow them (ADR-135)
    layout = layout_bom(doc)
    by_region = {seg['id']: seg for seg in layout['segments']}
    row_by_key = {r.get('key'): r for r in doc.bom}
    first_bom = None
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'bom':
                first_bom = el
                break
        if first_bom is not None:
            break
    n = len(doc.sheets)
    out = []
    for index, sheet in enumerate(doc.sheets, 1):
        spec = size_of(doc, sheet.get('size') or 'B')
        canvas = Sheet()
        canvas.page_size = (float(spec['width']), float(spec['height']))
        info = resolved_title(doc, sheet, index, n)
        from .formats import template_for
        info['title_template'] = template_for(doc, sheet.get('size') or 'B', continuation=index > 1)
        info['size'] = sheet.get('size') or info.get('size') or 'B'
        zones = spec.get('zones') or [8, 4]
        draw_frame(
            canvas, info, index, n,
            width=spec['width'], height=spec['height'], zones=tuple(zones))
        elements = sheet.get('elements') or []
        for el in elements:
            if el.get('type') == 'magline':
                canvas.line((float(el['x1']), float(el['y1'])), (float(el['x2']), float(el['y2'])), 'thin')
        for el in elements:
            kind = el.get('type')
            if kind == 'magline':
                continue
            canvas.drawn.append((len(canvas.items), el))
            start = len(canvas.items), len(canvas.sizes), len(canvas.ordinates)
            if kind == 'view':
                shown = resolved_view(doc, sheet, el)
                caption = keep(doc, 'caption:%s' % el.get('id'), view_caption(shown, sheet_scale(doc, sheet)))
                old = out_of_date(doc, el)
                if old:
                    draw_out_of_date(canvas, shown, caption, old)
                    continue
                geom = view_geometry(el.get('geom'))
                if geom is not None and el.get('kind') == 'detail':
                    from .detailview import lines_to_draw   # drawn sharp at its own scale (ADR-165)
                    lines = lines_to_draw(el, geom)
                    if lines is not geom['lines']:
                        geom = dict(geom, lines=lines)
                if geom is not None:
                    vscale = scale_value(shown.get('scale') or sheet_scale(doc, sheet))
                    if geom.get('shade') and el.get('style') in SHADED:
                        from .picture import frame_box
                        canvas.shade(*frame_box(geom['shade'], shown, geom['extent'], vscale), geom['shade'])
                    from .tapsymbol import for_view     # threads only marked in Fusion (ADR-235)
                    draw_view_lines(canvas, shown, geom, vscale, caption,
                                    min_line_mm(doc.properties), small_feature_mm(doc.properties),
                                    extra=for_view(doc, el, geom, vscale or 1.0), trails=view_trails(doc, el, geom))
                else:
                    draw_view_box(canvas, shown, caption)
                if el.get('kind') == 'detail' and el.get('detail'):
                    draw_detail_outline(canvas, el['detail'], el, _detail_ratio(doc, sheet, el, shown))
            elif kind in ('dim', 'center_mark', 'hole'):
                draw_annotation(canvas, doc, sheet, el)
            elif kind == 'flat_item':
                from .flatsheet import draw_item     # a flat pattern sheet's own marks, tables and notes (ADR-158)
                draw_item(canvas, doc, sheet, el)
            elif kind in ('part_dims', 'part_tables'):
                from .partdims import draw_item     # a part's dimensions sheet (ADR-160)
                draw_item(canvas, doc, sheet, el)
            elif kind == 'weld':
                from .weldment import draw_symbol, props_of
                draw_symbol(canvas, el, props_of(doc))
            elif kind == 'weld_table':
                from .weldment import draw_weld_table
                draw_weld_table(canvas, el, doc)
            elif kind == 'weld_key':
                from .weldment import draw_key
                draw_key(canvas, el, doc.properties)
            elif kind == 'bolt_circle':
                from .boltcircle import draw_bolt_circle
                draw_bolt_circle(canvas, doc, sheet, el)
            elif kind == 'bom':
                seg = by_region.get(el.get('id'))
                if seg and seg['rows']:
                    from .weldment import table     # a weldment prints its cut list (ADR-161)
                    cuts = kept_rows(doc, table(doc.properties))
                    styled = dict(el)
                    styled['text_h'] = _bom_text_h(el, first_bom, seg['continued'])
                    styled['colw'] = list(_bom_colw(el, first_bom, seg['continued'], cuts))
                    styled['x1'] = seg['x1']
                    styled['ytop'] = seg['ytop']
                    draw_bom(canvas, [row_by_key[k] for k in seg['rows'] if k in row_by_key], styled, seg['continued'],
                             cuts, up=seg['up'], goes_on=seg['goes_on'])
            elif kind == 'notes' and notes_with_auto(doc, sheet):   # no notes, no NOTES heading (ADR-155)
                draw_notes(
                    canvas, float(el['x']), float(el['y']), notes_with_auto(doc, sheet),
                    h=float(el.get('text_h') or 2.6), width=float(el.get('width') or 136))
            elif kind == 'balloon':
                number = item_of(doc, el.get('bom_key'))
                if number is not None:
                    from .partpick import balloon_tip   # a balloon on a part follows the part (ADR-131)
                    ax, ay = balloon_tip(doc, el)
                    draw_balloon(canvas, float(el['x']), float(el['y']), ax, ay, number)
            elif kind == 'text_note':
                from .richtext import draw_text_note
                draw_text_note(canvas, el)
            elif kind == 'rev_mark':
                from .revmarks import draw_rev_mark, mark_xy   # ADR-148: follows what it marks
                mx, my = mark_xy(doc, sheet, el)
                draw_rev_mark(canvas, mx, my, el.get('rev') or '')
            elif kind == 'note_flag':
                number = note_number(doc, el.get('note_key'))
                if number is not None:
                    draw_note_flag(canvas, float(el['x']), float(el['y']), float(el['ax']), float(el['ay']), number)
            keep_items(doc, canvas, el, *start)
            canvas.table_of += [el] * (len(canvas.tables) - len(canvas.table_of))
        canvas.drawn.append((len(canvas.items), None))
        _detail_marks(doc, sheet, canvas)
        ordlines.stop_at_words(canvas)
        out.append(canvas)
    return out



def _mark_radius(doc, sheet, el):
    """Paper radius a dimension's centre mark is sized to: the smallest circle its view shows on that centre, so the
    cross stays inside a hole when its counterbore was the one dimensioned (ADR-167)."""
    from .anchors import to_sheet, view_place
    from .viewsheet import center_marks
    r = float(el.get('r') or 2.0)
    view = next((v for v in sheet.get('elements') or [] if v.get('id') == el.get('view')), None)
    place = view_place(doc, sheet, view)
    if place is None:
        return r
    for (u, v), mr, _arc in center_marks(place['geom']['lines'], place['s']):
        x, y = to_sheet(place, u, v)
        if abs(x - float(el['x'])) < 0.05 and abs(y - float(el['y'])) < 0.05:
            return min(r, mr * place['s'])
    return r


def draw_annotation(canvas, doc, sheet, el):
    """Draw one dimension, centre mark or hole callout (also the smart dimension tool's live preview)."""
    kind = el.get('type')
    if kind == 'dim':
        measure = el.get('measure') or 'linear'
        if measure in ('diameter', 'radius'):
            draw_radial_dimension(canvas, el, dimension_text(doc, sheet, el),
                                  basic=value_text(doc, sheet, el) if (el.get('tol') or {}).get('kind') == 'basic' else None)
        elif measure == 'chamfer':
            draw_leader_note(canvas, el, dimension_text(doc, sheet, el))
        elif measure == 'angle':
            if 'cx' in el and el.get('ends'):
                draw_angle_dimension(canvas, el, dimension_text(doc, sheet, el))
        else:
            draw_dimension(canvas, el, dimension_text(doc, sheet, el),
                           basic=value_text(doc, sheet, el) if (el.get('tol') or {}).get('kind') == 'basic' else None)
    elif kind == 'center_mark':
        draw_center_mark(canvas, float(el['x']), float(el['y']), _mark_radius(doc, sheet, el))
    elif kind == 'hole':
        draw_hole_callout(canvas, el, hole_lines(doc, el))

def out_of_date(doc, el):
    """The warning a view prints in place of its lines, or '': never old lines (ADR-114), blank until it is drawn from the
    new plan or its parent's new lines."""
    if el.get('kind') == 'exploded' and (exploded_out_of_date(doc, el) or view_stale(el.get('geom'))):
        return EXPLODE_OUT_OF_DATE
    if linked_out_of_date(doc, el) or section_out_of_date(doc, el) or detail_out_of_date(doc, el) or \
            auxview.out_of_date(doc, el):
        return OUT_OF_DATE
    return ''


def linked_out_of_date(doc, el):
    """True when a detail or section view's parent view has changed and its lines are not redrawn yet: the
    parent's lines are marked out of date (a redraw is running or failed), or were made with another display or
    small-part cutoff than the parent now asks for (ADR-114). A detail view is then drawn again at its own scale
    (sheet2d.detailview, ADR-165); until it is, it draws blank with the warning."""
    if el.get('kind') not in LINKED_KINDS or not el.get('parent'):
        return False
    from .engines import display_of, small_part_pct
    _psheet, parent = find_element(doc, el['parent'])
    if parent is None or parent.get('type') != 'view':
        return True
    key = parent.get('geom')
    if view_stale(key):
        return True
    pgeom = view_geometry(key)
    if pgeom is None:
        return False  # never drawn: the empty frame, as before
    return display_of(pgeom) != display_of(parent) or \
        geometry_pct(pgeom) != small_part_pct(doc.properties.get('small_part_pct'))


def _detail_ratio(doc, sheet, el, shown):
    """Detail scale over parent scale: how much bigger the area is in the detail frame."""
    dv = scale_value(shown.get('scale'))
    pv = None
    if el.get('parent'):
        psheet, parent = find_element(doc, el['parent'])
        if parent is not None:
            pv = scale_value(parent.get('scale') or sheet_scale(doc, psheet))
    if pv is None:
        pv = scale_value(sheet_scale(doc, sheet))
    return (dv / pv) if dv and pv else 2.0


def _detail_marks(doc, sheet, canvas):
    """Detail circles and section cut lines drawn on parent views that sit on this sheet."""
    auxview.draw_marks(doc, sheet, canvas)
    ids = {el.get('id') for el in sheet.get('elements') or []}
    for other in doc.sheets:
        for el in other.get('elements') or []:
            if el.get('type') == 'view' and el.get('kind') == 'detail' and el.get('detail') \
                    and el.get('parent') in ids:
                frame = el if other is sheet else None
                draw_detail_mark(canvas, el['detail'], el.get('letter') or '?', frame)
            elif el.get('type') == 'view' and el.get('kind') == 'section' and len(el.get('cut') or []) >= 2 \
                    and el.get('parent') in ids:
                draw_section_mark(canvas, el, el.get('letter') or '?')


def hole_lines(doc, el):
    """The lines of a hole callout, as saved while nothing about it changed (savedwords)."""
    from .savedwords import keep
    lines = hole_callout_lines(el, doc.properties)
    return keep(doc, 'hole:%s' % el['id'], lines) if el.get('id') else lines


def dimension_text(doc, sheet, el):
    """The text a dimension prints: its value (value_text) with the engineer's own text round it (ADR-190)."""
    from .annotate import with_own_text
    return '\n'.join(with_own_text(el, value_text(doc, sheet, el).split('\n')))


def value_text(doc, sheet, el):
    """The value part of a dimension, as saved while nothing about it changed (savedwords)."""
    from .savedwords import keep
    text = _value_text(doc, sheet, el)
    return keep(doc, 'size:%s' % el['id'], text) if el.get('id') else text


def _value_text(doc, sheet, el):
    """The value part of a dimension as this version makes it: its value plus its own tolerance, and its alternate unit when it has one.

    With no tol of its own it prints the value only (the title-block general
    tolerance applies). A dimension tied to the model (ADR-135) shows the true model size
    between its anchors; others measure their sheet points at their view's scale. Values print in the drawing's
    units (sheet2d.units): model millimetres are converted for an inch drawing.
    """
    from .anchors import feature_test, measure as true_size
    from .features import num
    from .bendplaces import dimension_units
    from .units import alt_text, from_mm, primary_decimals, printed, units_of
    tol = el.get('tol')
    from .units import degrees_text, shown_units
    units = shown_units(doc.properties)
    kind = el.get('measure') or 'linear'
    if kind == 'chamfer':
        from .ownsize import angled, sized
        leg = float(el.get('leg') or 0.0)
        angle = float(el.get('angle') or 45.0)
        if abs(angle - 45.0) <= 0.5:
            return sized(el, 'size', leg, units, doc.properties, 'C', el.get('decimals'), 'cham')
        return '%s X %s' % (sized(el, 'size', leg, units, doc.properties, '', el.get('decimals'), 'cham'), angled(el, 'angle', angle))
    if kind == 'angle':
        deg = el.get('value')
        if deg in (None, ''):
            deg = true_size(doc, sheet, el)
        if deg is None:
            return '?\u00b0'
        return _with_degrees(dim_text(degrees_text(deg, el.get('decimals'), .005), tol))      # as modeled: 22.25 prints 22.25
    value = el.get('value')
    value_mm = None
    if value in (None, ''):
        value_mm = true_size(doc, sheet, el)
        if value_mm is None:
            value_mm = round(dim_measure(el) / _paper_scale(doc, sheet, el), 6)
        units = dimension_units(doc, el, units)
        value = from_mm(value_mm, units)
        asked = {'diameter': 'dia', 'radius': 'rad'}.get(kind), feature_test(doc, el) if getattr(units, 'typed', None) else None
        decimals = primary_decimals(value_mm, units, el.get('decimals'), *asked)
    else:
        value, decimals = _with_zeros(doc, sheet, el, value, units), None
    prefix = el.get('prefix')
    if prefix is None:
        prefix = {'diameter': '\u2300', 'radius': 'R'}.get(kind, '')
    text = dim_text(value, tol, prefix=prefix, decimals=decimals, props=doc.properties, exact=value if value_mm is not None else None)
    if value_mm is not None and not tol:
        printed(num(value_mm, units, decimals, *asked), units)
    if el.get('alt_units') and value_mm is not None and units_of(el['alt_units']) != units:
        # ISO 129-1: the alternate value in brackets after the value.
        lines = text.split('\n')
        lines[0] = '%s %s' % (lines[0], alt_text(value_mm, el['alt_units'], el.get('alt_decimals')))
        text = '\n'.join(lines)
    return text


def _with_zeros(doc, sheet, el, value, units):
    """A size kept as text (an overall size) with the decimals the engineer asked for, when it is the model's size: words and a number that
    is not the model's stay as they are (ADR-326)."""
    from .anchors import measure as true_size
    from .units import from_mm, places_text, printed
    said, asked = str(value).strip(), el.get('decimals')
    if asked is None:
        return value
    if isinstance(value, (int, float)):
        return places_text(value, asked)
    model = true_size(doc, sheet, el)
    short = lambda t: t[1:] if t.startswith('0.') else t
    if model is None or int(asked) <= len(said.partition('.')[2]) or short(places_text(from_mm(model, units), len(said.partition('.')[2]))) != short(said):
        return value
    text = places_text(from_mm(model, units), asked)
    if not el.get('tol'):
        printed(short(text), units)
    return text


def _with_degrees(text):
    """An angle's text with a degree sign after each number: 45\u00b0 \u00b10.5\u00b0."""
    import re
    return re.sub(r'(\d+(?:\.\d+)?)', '\\1\u00b0', text)


def _paper_scale(doc, sheet, el):
    """The scale a sheet-only dimension is read at: its view's shown scale (a detail view's own), else the
    sheet's."""
    scale = None
    if el.get('view'):
        vsheet, view = find_element(doc, el['view'])
        if view is not None:
            shown = resolved_view(doc, vsheet, view)
            scale = scale_value(shown.get('scale') or sheet_scale(doc, vsheet))
    return scale or scale_value(sheet_scale(doc, sheet)) or 1.0


def export_pdf(doc, path, info=None):
    sheets = render_sheets(doc)
    missing = write_pdf(sheets, path, info)
    return len(sheets), missing
