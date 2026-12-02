"""Read the open Fusion design's component list, in one short step (Fusion's hang detector fires when one call
runs too long).

  step 'list'  - visible bodies, their component and their placement, plus the title fields (fast).

The views are not read here: they are drawn from the STEP the flow exports (ADR-072, J4). Nothing in the design is
changed. The result goes to occurrences.json in out_dir, so the drawing work can run outside Fusion.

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
        'bodies': list(uniques.values()),
        'placements': placements,
    }
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'occurrences.json'), 'w', encoding='utf-8') as handle:
        json.dump(data, handle)
    return {'bodies': len(uniques), 'placements': len(placements), 'seconds': time.perf_counter() - t0}
