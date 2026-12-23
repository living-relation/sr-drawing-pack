"""Detail views drawn sharp at their own scale (ADR-165, Daniel F7a 2026-12-21).

A detail view is drawn again from the model inside its boundary, at the detail's own scale, with the same display
mode, tangent and small-part rules as every other view: the mesh, edge samples and depth pixels are sized for the
detail's paper (vieweng.xq.render_detail). Before ADR-165 a detail was its parent's lines clipped and enlarged, so a
4:1 detail printed lines made for the parent's scale, four times coarser.

The source is the view the detail looks into: a standard or named view, a section (cut again, ADR-117) or an
exploded view (its moved parts, ADR-123). A detail of a detail looks into the same source. A view that has no model
behind it (a flat pattern, drawn from exact 2D curves) is clipped: its lines are already exact at any scale.

The lines are kept under the detail's geometry key like any view's, saved in the drawing file, and drawn again when
the model, the parent, the boundary, the scale or the display changes (detail_out_of_date). Until then the detail
draws blank with "Out of date", never old lines (ADR-114).
"""
from .detail import boundary_center, clip_lines

PAD = 1.05   # the window reaches a little past the boundary, so no line ends early at its edge


def source_of(doc, el):
    """(sheet, view element) the detail looks into: its parent, or for a detail of a detail, that one's source."""
    from .model import find_element
    seen = set()
    sheet, view = find_element(doc, el.get('parent'))
    while view is not None and view.get('kind') == 'detail' and view.get('id') not in seen:
        seen.add(view.get('id'))
        sheet, view = find_element(doc, view.get('parent'))
    return sheet, view


def detail_window(doc, el):
    """{'boundary', 'window', 'extent', 'parent_geom'} in the parent's model units, or None while the parent has no
    lines or no scale. The boundary is in sheet mm on the parent view; the parent's frame and scale take it back to
    the model, the same way the parent's own lines are placed."""
    from .annotate import scale_value
    from .model import find_element, resolved_view, sheet_scale
    from .viewsheet import view_geometry
    sheet, _el = find_element(doc, el.get('id'))
    psheet, parent = find_element(doc, el.get('parent'))
    if parent is None or parent.get('type') != 'view' or not el.get('detail'):
        return None
    pgeom = view_geometry(parent.get('geom'))
    if pgeom is None:
        return None
    ps = scale_value(resolved_view(doc, psheet, parent).get('scale') or sheet_scale(doc, psheet))
    ds = scale_value(resolved_view(doc, sheet, el).get('scale') or sheet_scale(doc, sheet)) if sheet else None
    if not ps or not ds:
        return None
    u0, u1, v0, v1 = pgeom['extent']
    uc, vc = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    fx = float(parent['x']) + float(parent['w']) / 2.0
    fy = float(parent['y']) + float(parent['h']) / 2.0

    def to_model(p):
        return (uc + (float(p[0]) - fx) / ps, vc + (float(p[1]) - fy) / ps)

    d = el['detail']
    cx, cy, r = boundary_center(d)
    mu, mv = to_model((cx, cy))
    rm = r / ps
    if d.get('boundary') == 'profile':
        boundary = {'boundary': 'profile', 'points': [to_model(p) for p in d['points']]}
    else:
        boundary = {'boundary': 'circle', 'center': (mu, mv), 'r': rm}
    side = 2.0 * rm * PAD
    return {'boundary': boundary, 'parent_geom': pgeom,
            'window': {'center': (mu, mv), 'ext': (side, side), 'scale': float(ds)},
            'extent': (mu - rm, mu + rm, mv - rm, mv + rm)}


def detail_display(doc, el):
    """(style, quality): the detail's own, else its source view's (a new detail looks like its parent)."""
    from .engines import check_display
    _s, src = source_of(doc, el)
    src = src or {}
    return check_display(el.get('style') or src.get('style'), el.get('quality') or src.get('quality'))


def detail_signature(doc, el):
    """What the detail's lines depend on, as text, or None while it cannot be drawn."""
    from .engines import small_part_pct
    info = detail_window(doc, el)
    _s, src = source_of(doc, el)
    if info is None or src is None:
        return None
    from .viewsheet import view_geometry
    sgeom = view_geometry(src.get('geom')) or {}
    w = info['window']
    b = info['boundary']
    pts = b.get('points') or [b.get('center'), (b.get('r'), 0.0)]
    return '|'.join([
        src.get('kind') or 'view', str(sgeom.get('name')), str(sgeom.get('basis')), str(sgeom.get('cut_sig')),
        str(sgeom.get('explode_sig')), ','.join('%.4f' % v for v in w['center']), '%.4f' % w['ext'][0],
        '%.6f' % w['scale'], ';'.join('%.4f,%.4f' % (float(p[0]), float(p[1])) for p in pts),
        '%s,%s' % detail_display(doc, el), str(small_part_pct(doc.properties.get('small_part_pct'))),
        str(bool(el.get('real_threads')))])


def detail_out_of_date(doc, el):
    """True when the detail has lines but they were made for another window, parent, display or model."""
    from .viewsheet import view_geometry
    if el.get('kind') != 'detail':
        return False
    geom = view_geometry(el.get('geom'))
    if geom is None:
        return False
    want = detail_signature(doc, el)
    return want is None or geom.get('detail_sig') != want


def project_detail(step, doc, el, workers=None):
    """Draw the detail view from the model at its own scale and keep its lines under its geometry key. Returns the
    key. ValueError while the parent has no lines (or its plan or cut cannot be drawn)."""
    from .engines import small_part_pct
    from .project import is_view_name
    from .section import parent_basis, section_view
    from .exploded import exploded_view
    from .viewsheet import mark_view_stale, register_view_geometry, view_geometry
    from vieweng.xq import render_detail
    info = detail_window(doc, el)
    _ssheet, src = source_of(doc, el)
    if info is None or src is None:
        raise ValueError('%s: the detail needs its parent view drawn' % (el.get('id') or 'detail'))
    key = el.get('geom') or 'detail:%s' % el['id']
    el['geom'] = key
    mark_view_stale(key, 'detail redraw')
    style, quality = detail_display(doc, el)
    window = info['window']
    sgeom = view_geometry(src.get('geom')) or {}
    kind = src.get('kind')
    own = dict(src, style=style, quality=quality)
    if kind == 'section':
        view = section_view(step, doc, dict(own, real_threads=bool(el.get('real_threads'))), workers, window)
    elif kind == 'exploded':
        view = exploded_view(step, doc, own, workers, window)
    elif sgeom.get('basis') or is_view_name(sgeom.get('name') or ''):
        view, _timing = render_detail(step, parent_basis(sgeom), window,
                                      small_pct=small_part_pct(doc.properties.get('small_part_pct')),
                                      style=style, quality=quality, workers=workers)
    else:
        # No model behind the source (a flat pattern's exact 2D curves): its lines are already exact at any scale.
        view = {'lines': list(sgeom.get('lines') or []), 'style': style, 'quality': quality,
                'small_pct': sgeom.get('small_pct')}
    view = dict(view, name=sgeom.get('name') or view.get('name'), extent=info['extent'], clip=info['boundary'],
                lines=clip_lines(view.get('lines') or [], info['boundary']))
    register_view_geometry(key, view)
    view_geometry(key)['detail_sig'] = detail_signature(doc, el)
    return key


def lines_to_draw(el, geom):
    """The detail's lines as printed: with "Show real threads" (ADR-114) the realistic thread, clipped again."""
    if el.get('real_threads') and geom.get('threads'):
        from .threads import with_real_threads
        return clip_lines(with_real_threads(geom['lines'], geom['threads']), geom['clip']) \
            if geom.get('clip') else with_real_threads(geom['lines'], geom['threads'])
    return geom['lines']


def explode_lines_in(doc, el, geom):
    """The explode lines of the exploded view a detail looks into, cut at the detail's boundary, as (u, v) polylines
    (ADR-236). Read from the source each time, so a new line mode or hand line shows in the detail at once."""
    from .exploded import trail_lines
    from .viewsheet import view_geometry
    _s, src = source_of(doc, el)
    sgeom = view_geometry(src.get('geom')) if src is not None and src.get('kind') == 'exploded' else None
    if sgeom is None or not geom.get('clip'):
        return []
    lines = [{'kind': 'poly', 'pts': pts, 'style': 'vis'} for pts in trail_lines(src, sgeom)]
    return [line['pts'] for line in clip_lines(lines, geom['clip'])]
