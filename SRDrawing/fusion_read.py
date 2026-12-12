"""Read the open Fusion design's component list, in one short step (Fusion's hang detector fires when one call
runs too long).

  step 'list'  - visible bodies, their component and their placement, plus the title fields (fast).

The views are not read here: they are drawn from the STEP the flow exports (ADR-072, J4). Only the directions of the
design's Named Views (the engineer's custom views, ADR-120) are read: where each camera looks from and which way is
up, never a picture or Fusion's own drawing views. Nothing in the design is changed. The result goes to occurrences.json in out_dir, so the drawing work can run outside Fusion.

Never sleeps or polls. Fusion units are centimetres; the file keeps them.
"""
import json
import os
import time


def _design():
    import adsk.core
    import adsk.fusion
    app = adsk.core.Application.get()
    doc = app.activeDocument
    if doc is None:
        raise RuntimeError('no open document')
    design = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
    if design is None:
        raise RuntimeError('the active document has no design')
    return doc, design


def design_length_units(design):
    """The design's length unit as the engineer set it (Document Settings > Units), e.g. 'mm' or 'in', or None
    when Fusion does not say (ADR-135). Fusion's internal unit (cm) is not it."""
    try:
        import adsk.fusion
        du = adsk.fusion.DistanceUnits
        names = {du.MillimeterDistanceUnits: 'mm', du.CentimeterDistanceUnits: 'cm', du.MeterDistanceUnits: 'm',
                 du.InchDistanceUnits: 'in', du.FootDistanceUnits: 'ft'}
        got = names.get(adsk.fusion.FusionUnitsManager.cast(design.unitsManager).distanceDisplayUnits)
        if got:
            return got
    except Exception:  # noqa: BLE001 - an older Fusion or a fake: try the plain units manager
        pass
    try:
        return design.unitsManager.defaultLengthUnits or None
    except Exception:  # noqa: BLE001
        return None


def _visible_bodies(component):
    out = []
    for i in range(component.bRepBodies.count):
        body = component.bRepBodies.item(i)
        if body.isLightBulbOn and body.isVisible:
            out.append(i)
    return out


def design_fields(attrs, hub_project=''):
    """Company and project from names the design actually stores.

    `attrs` maps attribute names to values. `hub_project` is the cloud project
    name when the file is saved in one. Anything missing stays blank. The
    document file name is not a company or a project.
    """
    attrs = {str(key).strip().lower(): (value or '') for key, value in (attrs or {}).items()}

    def pick(*names):
        for name in names:
            value = str(attrs.get(name.lower()) or '').strip()
            if value:
                return value
        return ''

    return {
        'company': pick('company', 'company name', 'organization'),
        'project': pick('project', 'project name') or str(hub_project or '').strip(),
    }


def _attributes(entity):
    """Name -> value for one Fusion entity. Empty when the entity has none."""
    found = {}
    try:
        attrs = entity.attributes
        count = attrs.count
    except Exception:
        return found
    for i in range(count):
        try:
            item = attrs.item(i)
            name = (item.name or '').strip().lower()
            value = str(item.value or '').strip()
        except Exception:
            continue
        if name and value:
            found[name] = value
    return found


def _hub_project():
    """The cloud project name, or '' when this design is not in one."""
    try:
        import adsk.core
        project = adsk.core.Application.get().data.activeProject
        if project is not None:
            return str(project.name or '').strip()
    except Exception:
        return ''
    return ''


def _xyz(point):
    return [float(point.x), float(point.y), float(point.z)]


def named_view_cameras(design):
    """The design's own Named Views (Fusion's browser > Named Views) as [{'name', 'eye', 'target', 'up'}], model
    coordinates (cm; only the directions are used, ADR-120). Fusion's built-in HOME, FRONT, TOP and RIGHT views are
    left out: the collection lists them too (spike A, docs/RESEARCH.md), and the panel has its own standard views.
    A view that cannot be read is skipped; no Named Views gives []."""
    out = []
    try:
        views = design.namedViews
        count = views.count
    except Exception:  # noqa: BLE001 - an older Fusion or a product with no named views
        return out
    builtin = set()
    for attr in ('homeNamedView', 'frontNamedView', 'topNamedView', 'rightNamedView'):
        try:
            builtin.add(str(getattr(views, attr).name))
        except Exception:  # noqa: BLE001 - not offered: fall back to the names alone
            builtin.add(attr[:-len('NamedView')].upper())
    for i in range(count):
        try:
            view = views.item(i)
            if str(view.name) in builtin:
                continue
            cam = view.camera
            out.append({'name': str(view.name or ''), 'eye': _xyz(cam.eye), 'target': _xyz(cam.target),
                        'up': [float(cam.upVector.x), float(cam.upVector.y), float(cam.upVector.z)]})
        except Exception:  # noqa: BLE001 - skip one bad view, keep the rest
            continue
    return out


def list_step(out_dir):
    """Write occurrences.json: unique bodies and every visible placement."""
    t0 = time.perf_counter()
    doc, design = _design()
    fields = design_fields(_attributes(design.rootComponent), _hub_project())
    root = design.rootComponent
    uniques = {}
    placements = []

    def add(component, occ_key, matrix):
        for index in _visible_bodies(component):
            key = '%s#%d' % (component.id, index)
            if key not in uniques:
                uniques[key] = {'key': key, 'comp': component.id, 'body': index, 'name': component.name}
            placements.append({'key': key, 'occ': occ_key, 'xf': matrix})

    identity = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
    add(root, '', identity)
    occs = root.allOccurrences
    for i in range(occs.count):
        occ = occs.item(i)
        if not occ.isLightBulbOn or not occ.isVisible:
            continue
        add(occ.component, occ.fullPathName, list(occ.transform2.asArray()))
    data = {
        'document': doc.name,
        'company': fields['company'],
        'project': fields['project'],
        'units': 'cm',
        'length_units': design_length_units(design),
        'bodies': list(uniques.values()),
        'placements': placements,
        'named_views': named_view_cameras(design),
    }
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'occurrences.json'), 'w', encoding='utf-8') as handle:
        json.dump(data, handle)
    return {'bodies': len(uniques), 'placements': len(placements), 'seconds': time.perf_counter() - t0}
