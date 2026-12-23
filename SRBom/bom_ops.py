"""Fusion-side BOM work: read components, count them, write fields back. Separate from the UI for testing."""
import adsk.core
import adsk.fusion

from . import bom_core as core

ATTR_GROUP = 'srbom'


def _attr(obj, name):
    a = obj.attributes.itemByName(ATTR_GROUP, name)
    return a.value if a else ''


def components_in_order(design):
    """[(component, count)] for every component used by an occurrence, in browser order."""
    names, comps = [], {}
    for occ in design.rootComponent.allOccurrences:
        c = occ.component
        comps.setdefault(c.id, c)
        names.append(c.id)
    counts = core.count_parts(names)
    return [(comps[cid], n) for cid, n in counts.items()]


def default_material(design):
    """The material Fusion gives every new body by itself: the preference, or the design's own when that cannot be
    read (the same rule as SR Drawing, ADR-201)."""
    try:
        return adsk.core.Application.get().preferences.materialPreferences.defaultMaterial.name or ''
    except Exception:
        return design.rootComponent.material.name if design.rootComponent.material else ''


def _chosen(comp):
    """The material an engineer picked in SR Drawing's window, kept on the component."""
    try:
        a = comp.attributes.itemByName(core.CHOSEN_GROUP, core.CHOSEN_NAME)
        return a.value if a else ''
    except Exception:
        return ''


def _fields(comp, default_mat):
    soft = []
    if (comp.partNumber or '') == comp.name:
        soft.append('part_number')
    if comp.material and core.material_unchosen(comp.material.name, default_mat, _chosen(comp)):
        soft.append('material')
    return {
        '_soft': soft,
        'id': comp.id,
        'name': comp.name,
        'part_number': comp.partNumber or '',
        'description': comp.description or '',
        'material': comp.material.name if comp.material else '',
    }


def collect_tree(design):
    """Root's occurrences as nested dicts for bom_core.build_rows (read-only)."""
    root_mat = default_material(design)
    cache = {}

    def walk(occs):
        out = []
        for i in range(occs.count):
            occ = occs.item(i)
            c = occ.component
            if c.id not in cache:
                cache[c.id] = _fields(c, root_mat)
            node = dict(cache[c.id])
            node['children'] = walk(occ.childOccurrences)
            out.append(node)
        return out
    return walk(design.rootComponent.occurrences)


def collect_rows(design, style='parts'):
    return core.build_rows(collect_tree(design), style)



def find_material(app, design, name):
    want = name.strip().lower()
    for i in range(design.materials.count):
        m = design.materials.item(i)
        if m.name.lower() == want:
            return m
    for li in range(app.materialLibraries.count):
        lib = app.materialLibraries.item(li)
        try:
            mats = lib.materials
        except Exception:
            continue
        for i in range(mats.count):
            m = mats.item(i)
            if m.name.lower() == want:
                return m
    return None


def apply_rows(design, rows):
    """Write edited rows back. Returns [(name, field, reason)] for anything that could not be written."""
    app = adsk.core.Application.get()
    by_id = {c.id: c for c, _ in components_in_order(design)}
    linked = {o.component.id for o in design.rootComponent.allOccurrences if o.isReferencedComponent}
    blocked = []
    for r in core.merge_edits(rows):
        comp = by_id.get(r.get('id'))
        if comp is None:
            blocked.append((r['name'], 'all', 'component not found'))
            continue
        if comp.id in linked:
            blocked.append((r['name'], 'all', 'linked (external) component - edit it in its own design'))
            continue
        for k, attr in (('part_number', 'partNumber'), ('description', 'description')):
            val = (r.get(k) or '').strip()
            if val and val != (getattr(comp, attr) or ''):
                try:
                    setattr(comp, attr, val)
                except Exception as e:
                    blocked.append((r['name'], k, str(e).splitlines()[0]))
        mat = (r.get('material') or '').strip()
        if mat and (not comp.material or comp.material.name != mat):
            m = find_material(app, design, mat)
            if m is None:
                blocked.append((r['name'], 'material', 'no material named "%s" in your libraries' % mat))
            else:
                try:
                    comp.material = m
                except Exception as e:
                    blocked.append((r['name'], 'material', str(e).splitlines()[0]))
    return blocked
