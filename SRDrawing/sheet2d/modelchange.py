"""Model changed: update the views in place (SPEC lifecycle step 8, ADR-135, Daniel X6a 2026-12-12).

When the model's STEP fingerprint is not the one the drawing was made from, every view is drawn again from the new
STEP where it stands: its position (frame centre), scale, display, quality, links and label are
kept; only its lines and frame size change. Section views are cut again; detail views follow their parent.
Exploded views wait for the explode planner's new plan (the editor plans again by itself, ADR-123).

Annotations are found again on the new lines (sheet2d.anchors.reattach): kept where the geometry did not move,
moved with it where it did, and flagged lost (with a drawing check) where it is gone. A balloon goes by its part, not by
a line (sheet2d.partpick.rejoin), on an exploded view as soon as its new lines are in.
"""
import json
import math

from . import anchors as A


def _frames(doc):
    out = {}
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'view':
                out[el['id']] = (sheet, el)
    return out


def _size(geom):
    if not geom:
        return None
    u0, u1, v0, v1 = geom['extent']
    return max(u1 - u0, v1 - v0)


def update_views(doc, step, workers=None, features=None):
    """Draw every view of `doc` (a DrawingDocument) again from `step`. Returns {'redrawn': [view ids], 'waiting':
    [exploded view ids], 'kept': [...], 'moved': [...], 'lost': [...], 'step_sha256'}."""
    from .drawingfile import step_fingerprint
    from .engines import display_of, get_engine, small_part_pct
    from .project import is_view_name
    from .section import project_section, section_plane
    from .partpick import balloon_tip, put_back, rejoin
    from .viewsheet import mark_view_stale, register_view_geometry, view_geometry
    pct = small_part_pct(doc.properties.get('small_part_pct'))
    frames = _frames(doc)
    old_sizes, old_idx = {}, {}
    # Every annotation and child mark is up to date with the old lines before they change.
    A.reanchor(doc)
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'balloon' and el.get('link'):
                el['ax'], el['ay'] = (round(c, 4) for c in balloon_tip(doc, el))      # its bubble keeps this distance (partpick.rejoin)
    todo = {}
    for vid, (sheet, el) in frames.items():
        geom = view_geometry(el.get('geom'))
        old_sizes[vid] = _size(geom)
        place = A.view_place(doc, sheet, el)
        old_idx[vid] = A.snap_index(place['geom']) if place else None
        if el.get('kind') in ('detail', 'section', 'exploded') or not el.get('geom'):
            continue
        name = (geom or {}).get('name') or str(el['geom']).rsplit(':', 1)[-1]
        if not is_view_name(name):
            continue
        todo.setdefault(el['geom'], (name, display_of(el), []))[2].append(vid)
    batches = []
    for key, (name, display, vids) in todo.items():
        for batch in batches:
            if name not in batch:
                batch[name] = (key, display, vids)
                break
        else:
            batches.append({name: (key, display, vids)})
    redrawn = []
    for batch in batches:
        for key, _d, _v in batch.values():
            mark_view_stale(key, 'model changed')
        views, _timing = get_engine('xq').project_views(
            tuple(batch), step=step, styles={n: b[1][0] for n, b in batch.items()},
            qualities={n: b[1][1] for n, b in batch.items()}, workers=workers, small_pct=pct)
        for name, (key, _display, vids) in batch.items():
            view = dict(views[name])
            view['name'] = name
            register_view_geometry(key, view)
            redrawn.extend(vids)
    _refit(doc, redrawn)
    # Detail circles and cut lines stay on their model spot on the redrawn parents.
    A.follow_parents(doc)
    for vid, (sheet, el) in frames.items():
        if el.get('kind') == 'section' and section_plane(doc, el) is not None:
            project_section(step, doc, el, workers)
            redrawn.append(vid)
    _refit(doc, [vid for vid in redrawn if frames[vid][1].get('kind') == 'section'])
    waiting = []
    for vid, (sheet, el) in frames.items():
        if el.get('kind') == 'exploded':
            mark_view_stale(el.get('geom'), 'model changed: plan the exploded view again')
            waiting.append(vid)
    # Detail views are drawn again at their own scale from the new model (ADR-165); one that looks into an exploded
    # view waiting for its new plan stays blank with the warning until it is planned.
    from .viewsheet import refresh_details
    for vid, (sheet, el) in frames.items():
        if el.get('kind') == 'detail':
            mark_view_stale(el.get('geom'), 'model changed')
    for vid in refresh_details(doc, step, workers):
        redrawn.append(vid)
    waiting.extend(vid for vid, (sheet, el) in frames.items() if el.get('kind') == 'detail' and vid not in redrawn)
    report = {'redrawn': redrawn, 'waiting': waiting, 'kept': [], 'moved': [], 'lost': []}
    for vid, (sheet, el) in frames.items():
        if vid in waiting:
            continue
        got = A.reattach(doc, vid, old_sizes.get(vid), old_idx.get(vid))
        for k in ('kept', 'moved', 'lost'):
            report[k].extend(got[k])
    A.reanchor(doc)
    found = {vid: rejoin(step, doc, vid) for vid in frames if vid not in waiting}
    off = [i for vid, got in found.items() for i in put_back(doc, vid, got)]
    report['bubbles'] = {vid: got[''] for vid, got in found.items() if got.get('')}      # the session finds these bubbles a free spot
    report['notes'] = refresh_hole_notes(doc, step, features)
    lost = {el.get('id') for el, _sheet, _keys in A.lost_annotations(doc)}
    report['lost'] = [i for i in report['lost'] if i in lost]       # a slanted hole's callout found its oval again
    report['lost'] += [i for i in off if i not in report['lost']]
    from . import partdims
    if any(sheet.get('id') == partdims.SHEET for sheet in doc.sheets):      # ADR-160: new holes and distances
        if features is None:
            from vieweng.features3d import model_features
            features = model_features(step)
        from vieweng.holes import round_faces_of, step_faces_of
        from .tapped import with_threads
        partdims.build(doc, with_threads(features, doc.properties), round_faces_of(step), steps=step_faces_of(step))
    from . import weldment
    if weldment.data_of(doc.properties) is not None:      # ADR-161: new lengths and cut angles
        from vieweng.cutlist import cuts_of
        weldment.mark(doc, True, cuts_of(step))
    from .ownsize import lost as lost_sizes
    report['lost'] += ['%s (%s)' % (el.get('id'), typed) for _sheet, el, typed in lost_sizes(doc)]      # typed on a size that went (ADR-295)
    report['step_sha256'] = step_fingerprint(step)
    return report


def refresh_hole_notes(doc, step, features=None):
    """Smart hole callouts read the changed model again: size, depth, counterbore, thread and the count of
    matching holes come from the new holes. A callout whose hole is no longer a hole there is flagged lost.
    Returns the ids whose note changed."""
    from . import formedpart
    from .features import match_hole, view_holes
    if features is None:
        from vieweng.features3d import model_features
        features = model_features(step)
    from .tapped import with_threads
    from .tapsymbol import mark_open
    mark_open(doc.properties, features)
    features = with_threads(features, doc.properties)
    changed = []
    views = A.views_of(doc)
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            a = (el.get('anchors') or {}).get('a')
            if el.get('type') != 'hole' or not el.get('feature') or not a or (a.get('lost') and not el['feature'].get('slanted')):
                continue
            hit = views.get((el.get('bind') or {}).get('view'))
            place = A.view_place(doc, hit[0], hit[1]) if hit else None
            if place is None:
                continue
            seen = view_holes(features, A.view_basis(place), place['geom'])
            hole = match_hole(seen, a['u'], a['v'], a.get('r') or 0)[0]
            count = formedpart.alike(doc, seen, hole) if hole else 0
            if hole is None and el['feature'].get('slanted'):
                hole, count = _slanted_again(seen, el, place)
            if hole is None:
                a['lost'] = True
                changed.append(el.get('id'))
                continue
            el['anchors']['a'].pop('lost', None)
            rec = json.loads(json.dumps({k: hole['rec'][k] for k in hole['rec'] if k != 'dir'}))
            old = json.loads(json.dumps(el['feature']))
            same = all(rec.get(k) == old.get(k) for k in set(rec) | set(old) if k != 'center')
            if not same or int(count) != int(el.get('count') or 1):
                el['feature'], el['count'], el['dia'] = rec, int(count), round(rec['dia'], 4)
                changed.append(el.get('id'))
    return changed


def _slanted_again(seen, el, place):
    """(hole, count) of a slanted hole whose oval moved or is drawn as short lines, which the anchors cannot follow: the nearest one
    that prints the same words, within a quarter of the view. Its anchor goes there."""
    from .features import hole_key
    a, key = el['anchors']['a'], hole_key(el['feature'])
    same = [h for h in seen if h.get('hit') and h['key'] == key]
    hole = min(same, key=lambda h: math.dist((h['u'], h['v']), (a['u'], a['v'])), default=None)
    if hole is None or math.dist((hole['u'], hole['v']), (a['u'], a['v'])) > A.SEARCH_FRAC * A.snap_index(place['geom']).size:
        return None, 0
    el['anchors']['a'] = dict(A.round_anchor(hole['hit']), rim=True)
    A._write(el, place, place)
    return hole, len(same)


def _refit(doc, vids):
    """Fit each redrawn view's frame to its new lines at its scale, around the same centre (its position)."""
    from .annotate import scale_value
    from .model import resolved_view, sheet_scale
    from .viewsheet import view_geometry
    frames = _frames(doc)
    for vid in vids:
        sheet, el = frames[vid]
        geom = view_geometry(el.get('geom'))
        if geom is None:
            continue
        shown = resolved_view(doc, sheet, el)
        s = scale_value(shown.get('scale') or sheet_scale(doc, sheet)) or 1.0
        u0, u1, v0, v1 = geom['extent']
        cx = float(el['x']) + float(el['w']) / 2.0
        cy = float(el['y']) + float(el['h']) / 2.0
        el['w'], el['h'] = round((u1 - u0) * s, 4), round((v1 - v0) * s, 4)
        el['x'], el['y'] = round(cx - el['w'] / 2.0, 4), round(cy - el['h'] / 2.0, 4)
