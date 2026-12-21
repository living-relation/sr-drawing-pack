"""Fusion side of the lifecycle buttons: read components, write part numbers and choices, export STEP + bom.json.

Only plain Fusion object calls; no module-level adsk import, so tests can pass stand-in objects. Every write is
read back and every failure is reported per component, never skipped silently.
"""
import os
import sys
import time

ATTR_GROUP = 'SRDrawingPack'
# sr-fastener writes its universal part number and finish here (fastener_place.make_component).
FASTENER_GROUP = 'srfastener'
SREXPORT_FILES = ('sidecar_ops.py', 'sidecar_core.py')


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _attr(comp, name, group=ATTR_GROUP):
    a = _safe(lambda: comp.attributes.itemByName(group, name))
    return (_safe(lambda: a.value, '') or '') if a else ''


def _record(comp, is_root, root_material, linked):
    material = _safe(lambda: comp.material.name, '') if _safe(lambda: comp.material) else ''
    return {
        'id': comp.id,
        'name': comp.name,
        'part_number': _safe(lambda: comp.partNumber, '') or '',
        'description': _safe(lambda: comp.description, '') or '',
        'material': material or '',
        # sr-bom's rule: a part showing the design's own default material has no material chosen yet.
        'material_soft': bool(not is_root and material and material == root_material),
        'is_root': is_root,
        'has_children': (_safe(lambda: comp.occurrences.count, 0) or 0) > 0,
        'is_linked': linked,
        'source_override': _attr(comp, 'source'),
        'kind_override': _attr(comp, 'kind'),
        'fastener_pn': _attr(comp, 'part_number', FASTENER_GROUP),
        'finish': _attr(comp, 'finish', FASTENER_GROUP),
        'inside': _inside(comp),
    }


def _inside(comp):
    """The names in a component that may say what it is, for a rename suggestion: its parts, then its bodies."""
    names = []
    for items, name in ((_safe(lambda: comp.occurrences), lambda o: o.component.name),
                        (_safe(lambda: comp.bRepBodies), lambda b: b.name)):
        count = _safe(lambda: items.count, 0) or 0
        if count == 1:                          # more than one: no single name stands for the whole
            names.append(_safe(lambda: name(items.item(0)), '') or '')
    return [n for n in names if n]


def component_records(design):
    """One record per component used in the design, top first, then in Fusion's occurrence order."""
    root = design.rootComponent
    root_material = _safe(lambda: root.material.name, '') if _safe(lambda: root.material) else ''
    out = [_record(root, True, root_material, False)]
    seen = {root.id}
    occs = root.allOccurrences
    for i in range(occs.count):
        occ = occs.item(i)
        comp = occ.component
        if comp.id in seen:
            continue
        seen.add(comp.id)
        out.append(_record(comp, False, root_material, bool(_safe(lambda: occ.isReferencedComponent, False))))
    return out


def components_by_id(design):
    root = design.rootComponent
    found = {root.id: root}
    occs = root.allOccurrences
    for i in range(occs.count):
        comp = occs.item(i).component
        found.setdefault(comp.id, comp)
    return found


def write_numbers(design, numbers):
    """Write {component id: number} into Fusion's part numbers. Returns [(component name, problem)]."""
    comps = components_by_id(design)
    problems = []
    for cid, number in numbers.items():
        comp = comps.get(cid)
        if comp is None:
            problems.append((cid, 'component not found'))
            continue
        try:
            comp.partNumber = number
        except Exception as e:
            problems.append((comp.name, 'could not write %s (%s); a linked component is numbered in its own '
                                        'design' % (number, str(e).splitlines()[0] if str(e) else 'error')))
            continue
        if _safe(lambda: comp.partNumber) != number:
            problems.append((comp.name, 'Fusion did not keep %s' % number))
    return problems


RENAME_WAIT_S = 5.0


def rename(design, approved, settle=None, clock=time.monotonic):
    """Give components the approved names (ADR-168). approved: {component id: {'name', 'number', 'description'}}.
    Returns [(old name, problem)].

    The top component takes its name from its file, so the saved file is renamed; assemblies that use it follow by
    themselves (Fusion links by file id, not by name). The number and description are written AFTER the file rename:
    Fusion reloads those fields from the file when its name changes, and drops anything written just before (seen live
    2026-12-21). settle: lets Fusion work through its events, since the open design shows the new name a moment later.
    """
    comps = components_by_id(design)
    problems = []
    for cid, new in approved.items():
        comp = comps.get(cid)
        if comp is None:
            problems.append((cid, 'component not found'))
            continue
        old = comp.name
        try:
            if comp.id == design.rootComponent.id:
                doc = design.parentDocument
                if doc.isSaved:
                    doc.dataFile.name = new['name']
                else:
                    doc.name = new['name']
                end = clock() + RENAME_WAIT_S
                while settle and doc.isSaved and comp.name != new['name'] and clock() < end:
                    settle()
            else:
                comp.name = new['name']
            comp.partNumber = new['number']
            comp.description = new['description']
        except Exception as e:
            problems.append((old, 'could not be renamed to "%s" (%s)' % (new['name'], str(e).splitlines()[0] if str(e)
                                                                       else 'error')))
            continue
        if _safe(lambda: comp.partNumber) != new['number'] or _safe(lambda: comp.description) != new['description']:
            problems.append((old, 'Fusion did not keep the number and description of "%s"' % new['name']))
    return problems


def save_choice(comp, source, kind):
    """Remember the user's made / bought / customer and kind choice on the component (Fusion attributes)."""
    comp.attributes.add(ATTR_GROUP, 'source', source or '')
    comp.attributes.add(ATTR_GROUP, 'kind', kind or '')


def bundled_srexport(addin_dir):
    """SR Export's folder in this package (ADR-138: it sits beside SRDrawing in the same clone), or None when its
    sidecar code is missing."""
    folder = os.path.join(os.path.dirname(os.path.abspath(addin_dir)), 'SRExport')
    if all(os.path.isfile(os.path.join(folder, f)) for f in SREXPORT_FILES):
        return folder
    return None


def export_step(design, path):
    """Fusion's own STEP export of the whole design. Returns the path; raises when Fusion reports a failure."""
    em = design.exportManager
    opts = em.createSTEPExportOptions(path, design.rootComponent)
    if not em.execute(opts) or not os.path.isfile(path):
        raise RuntimeError('Fusion could not export the STEP to %s' % path)
    return path


def export_f3d(design, path):
    """Fusion's own archive (.f3d) of the whole design, the read-only copy kept with each version (P10a, ADR-110).
    Returns the path; raises when Fusion reports a failure."""
    em = design.exportManager
    opts = em.createFusionArchiveExportOptions(path, design.rootComponent)
    if not em.execute(opts) or not os.path.isfile(path):
        raise RuntimeError('Fusion could not export the F3D archive to %s' % path)
    return path


def write_sidecar(design, step_path, srexport_dir):
    """sr-export's <name>.bom.json next to the STEP (ADR-029), through sr-export's own code."""
    if srexport_dir not in sys.path:
        sys.path.insert(0, srexport_dir)
    import sidecar_ops
    return sidecar_ops.write_sidecar(design, step_path, thumbnails=False, assembly_thumb=False)
