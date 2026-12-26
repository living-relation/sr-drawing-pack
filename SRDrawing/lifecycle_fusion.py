"""Fusion side of the lifecycle buttons: read components, write part numbers and choices, export STEP + bom.json.

Only plain Fusion object calls; no module-level adsk import, so tests can pass stand-in objects. Every write is
read back and every failure is reported per component, never skipped silently.
"""
import os
import sys
import time

from srdp_lifecycle.part_ids import ids_in

ATTR_GROUP = 'SRDrawingPack'
MATERIAL_CHOSEN = 'material_chosen'      # the material an engineer picked in SR Drawing's window (ADR-201)
# sr-fastener writes its universal part number and finish here (fastener_place.make_component).
FASTENER_GROUP = 'srfastener'
SREXPORT_FILES = ('sidecar_ops.py', 'sidecar_core.py', 'part_ids.py')


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _attr(comp, name, group=ATTR_GROUP):
    a = _safe(lambda: comp.attributes.itemByName(group, name))
    return (_safe(lambda: a.value, '') or '') if a else ''


# The design's own note of the Fusion file it is and its vault number (ADR-203). Save As copies the note with the design, so
# a copy carries another file's id.
FILE, NUMBER = 'vault_file', 'vault_number'


def raw_file_id(design):
    """Fusion's id of the design's file, '' before the first save. While a first save is still being sent it is a path."""
    return _safe(lambda: design.parentDocument.dataFile.id if design.parentDocument.isSaved else '', '') or ''


def file_id(design):
    """The lasting id of the design's Fusion file (it stays the same from version to version), '' when there is none yet."""
    raw = raw_file_id(design)
    return raw if raw.startswith('urn:') else ''


def file_version(design):
    """Which version of its Fusion file the open design is (ADR-303), for the hand-over record: {'fusion_version',
    'fusion_newest', 'fusion_unsaved'}; {} before the first save. fusion_unsaved: it has changes no version holds yet."""
    if not file_id(design):
        return {}
    data = design.parentDocument.dataFile
    version = _safe(lambda: int(data.versionNumber))
    if not version:
        return {}
    return {'fusion_version': version, 'fusion_newest': _safe(lambda: int(data.latestVersionNumber)) or version,
            'fusion_unsaved': bool(_safe(lambda: design.parentDocument.isModified, False))}


def file_note(design):
    root = design.rootComponent
    return {'file': _attr(root, FILE), 'number': _attr(root, NUMBER)}


def is_copy(design):
    """True when the design says it is another file: it was made with Save As from a vault model."""
    note = file_note(design)
    return bool(note['file']) and note['file'] != raw_file_id(design)


def other_file(design):
    """The id of the file this design was copied from, by its own note; '' when it is no copy."""
    return file_note(design)['file'] if is_copy(design) else ''


def typed_anew(design):
    """True when the engineer typed another part number in a copy's properties (ADR-337): not the file's name, which Fusion fills in
    by itself, and not a vault number that came from a file it shares its record with."""
    from srdp_lifecycle.own_record import look
    from srdp_lifecycle.part_numbers import is_blank, is_vault_number
    shown = (_safe(lambda: design.rootComponent.partNumber, '') or '').strip()
    if is_vault_number(shown):
        if shown == file_note(design)['number']:
            return False
        state, model_id = (_safe(lambda: look(design.rootComponent, design)) or ('', ''))[:2]
        return state == 'own' and bool(model_id)
    return not is_blank(shown, design.rootComponent.name) and not is_blank(shown, file_name(design))


def stamp(design, number, file=None):
    """Note in the design which file it is and which vault number it has. file: another file's id, for a design that is a copy of it."""
    attributes = design.rootComponent.attributes
    attributes.add(ATTR_GROUP, FILE, file_id(design) if file is None else file)
    attributes.add(ATTR_GROUP, NUMBER, number)


def own_number(design):
    """The vault number the design itself notes, '' when it has none or is a copy. It wins over the number Fusion shows,
    which can change with another file that shares it (ADR-210)."""
    from srdp_lifecycle.part_numbers import is_vault_number
    note = file_note(design)
    return note['number'] if is_vault_number(note['number']) and note['file'] in ('', raw_file_id(design)) else ''


def _by_note(rec, design):
    """The record with the number the design notes for itself; 'fusion_number' keeps what Fusion shows instead. 'number_typed': no
    other file uses this one's record, so somebody typed that number over."""
    from srdp_lifecycle.own_record import look
    own = _safe(lambda: own_number(design), '')
    if own and rec['part_number'] != own:
        rec.update(fusion_number=rec['part_number'], part_number=own)
        state, model_id = (_safe(lambda: look(design.rootComponent, design)) or ('', ''))[:2]
        if state == 'own' and model_id:
            rec['number_typed'] = True
    return rec


def _linked_design(comp):
    """The design a linked component comes from, or None when it is not that design's own top component."""
    design = _safe(lambda: comp.parentDesign)
    return design if design is not None and _safe(lambda: design.rootComponent.id) == comp.id else None


def settle(design, known=None):
    """After SR Drawing wrote the numbers: the design is its own model now, a copy no longer. A copy that got no number yet
    stays a copy, and a design that has its number keeps it."""
    number = _fields(design.rootComponent, {} if known is None else known, ids_in(design.rootComponent))[0]
    from srdp_lifecycle.part_numbers import is_vault_number
    if own_number(design) not in ('', number):
        return
    if is_vault_number(number) and not (is_copy(design) and number == file_note(design)['number']):
        stamp(design, number)


NUMBERED = 'numbered_in'        # on a component of a copy: the file it got a number of its own in, and that number


def note_numbered(design, comp, number):
    """Note on a part of a copy that this number is its own, not the first model's (as_copy). It names the file, so a copy
    of the copy does not take it for its own."""
    from srdp_lifecycle.part_numbers import is_vault_number
    if is_vault_number(number) and is_copy(design) and file_id(design):
        _safe(lambda: comp.attributes.add(ATTR_GROUP, NUMBERED, '%s %s' % (file_id(design), number)))


def _numbered(design, comp):
    """The number a part got in this very file, '' when it has none by that note."""
    file, _space, number = _attr(comp, NUMBERED).rpartition(' ')
    return number if file and file == file_id(design) else ''


def as_copy(records, numbered=None):
    """The records of a Save As copy: the parts in this file still carry the first model's numbers, so they are taken off
    here (and from the names) and SR Drawing gives new ones. A linked part is its own file and keeps its number, and so does
    a part that got its number in this copy: numbered = {part id: that number} (typed in SR BOM, for example)."""
    from srdp_lifecycle.part_numbers import is_vault_number, kind_of_number, parse_name
    out = []
    for rec in records:
        rec = dict(rec)
        named = parse_name(rec['name']) or {}
        ours = is_vault_number(named.get('pn'))
        number = rec['part_number'] if is_vault_number(rec['part_number']) else named.get('pn') if ours else ''
        if number and number == (numbered or {}).get(rec['id']):
            rec['numbered_here'] = True
            if ours and named['pn'] != number:
                rec['name'] = named['desc'] or 'Copy'       # the first model's number is still in the name
        elif number and (rec['is_root'] or rec.get('in_file')):
            rec.update(copy_of=number, part_number='', kind_override=rec['kind_override'] or kind_of_number(number))
            if ours:
                rec['name'] = named['desc'] or 'Copy'
        out.append(rec)
    return out


def _fields(comp, known, part_id):
    """(part number, description) of a component. Fusion fetches each from the cloud, about 0.4 s a field (measured
    2026-12-22), so a value read or written once in this flow is kept in `known` {part id: [number, text]}. part_id: gives a component its id (srdp_lifecycle.part_ids)."""
    cid = part_id(comp)
    if cid not in known:
        known[cid] = [_safe(lambda: comp.partNumber, '') or '', _safe(lambda: comp.description, '') or '']
    return known[cid]


def default_material(design):
    """The material Fusion gives every new body by itself: the preference, or the design's own when it cannot be read."""
    def preferred():
        import adsk.core
        return adsk.core.Application.get().preferences.materialPreferences.defaultMaterial.name
    name = _safe(preferred)
    return name if isinstance(name, str) else ''


def _material(comp, default):
    """(name, True when nobody chose it). Fusion shows a component's material only when all its bodies share one, so
    mixed bodies are read one by one (seen live 2026-12-22). Fusion's default counts once it was picked here."""
    own = _safe(lambda: comp.material.name, '') if _safe(lambda: comp.material) else ''
    names = [own] if own else list(dict.fromkeys(n for n in (_safe(lambda: b.material.name, '') for b in _bodies(comp)) if n))
    chosen = _attr(comp, MATERIAL_CHOSEN)
    return ' / '.join(names), bool(default and default in names and chosen != default)


def _bodies(comp):
    bodies = _safe(lambda: comp.bRepBodies)
    return [bodies.item(i) for i in range(_safe(lambda: bodies.count, 0) or 0)]


def _part_fields(comp, around, known, part_id):
    """(part number, description) of a part; an imported part without a number takes what was typed on the outermost of
    the components that only hold it."""
    from srdp_lifecycle.part_numbers import is_blank
    number, description = _fields(comp, known, part_id)
    if not around or not is_blank(number, comp.name):
        return number, description
    outer = around[-1]                          # the one an engineer sees and may have filled in
    oid = part_id(outer)
    if oid not in known:
        typed = _safe(lambda: outer.partNumber, '') or ''
        known[oid] = [typed, '' if is_blank(typed, outer.name) else _safe(lambda: outer.description, '') or '']
    typed, text = known[oid]
    return ('' if is_blank(typed, outer.name) else typed), description or text


def _record(comp, is_root, default, linked, around=(), known=None, in_file=False, part_id=lambda comp: comp.id):
    """around: the components of an imported part that only hold this one, nearest first (srdp_lifecycle.imported).
    in_file: the part lives only inside this design, not in a linked one (ADR-213 refuses it at Save to vault)."""
    from fusion_read import pieces
    from srdp_lifecycle.imported import best_name
    known = {} if known is None else known
    material, unchosen = _material(comp, default)
    number, description = _part_fields(comp, around, known, part_id)
    name = best_name([comp.name] + [c.name for c in around]) if around else comp.name
    return {
        'id': part_id(comp),
        'name': name,
        'fusion_name': comp.name,
        'around': [part_id(c) for c in around],
        'part_number': number,
        'description': description,
        'material': material,
        'material_soft': unchosen,          # Fusion's default material: nobody has chosen one yet (ADR-201)
        'is_root': is_root,
        'has_children': (_safe(lambda: comp.occurrences.count, 0) or 0) > 0,
        'is_linked': linked,
        'in_file': in_file,
        'kind_override': _attr(comp, 'kind'),
        'fastener_pn': _attr(comp, 'part_number', FASTENER_GROUP),
        'finish': _attr(comp, 'finish', FASTENER_GROUP),
        'inside': _inside(comp),
        'solids': len(_solids(comp)),
        'empty': not any(_safe(lambda n=n: getattr(comp, n).count, 0) for n in ('bRepBodies', 'meshBodies', 'occurrences')),
        'pieces': _safe(lambda: pieces(comp), 1),
    }


def _solids(comp):
    """The solids that sit in the component itself, not in a part it holds. Surface and construction bodies are not parts."""
    bodies = _safe(lambda: comp.bRepBodies)
    found = [bodies.item(i) for i in range(_safe(lambda: bodies.count, 0) or 0)]
    return [b for b in found if _safe(lambda b=b: b.isSolid, True)]


def placements(design):
    """[{'id', 'children'}]: everything placed in the design, as it is built, for srdp_lifecycle.bom_list. The design itself
    comes last when it has a solid of its own."""
    root = design.rootComponent
    part_id = ids_in(root)

    def walk(occs):
        placed = (occs.item(i) for i in range(occs.count))
        return [{'id': part_id(o.component), 'children': walk(o.childOccurrences)} for o in placed]
    return walk(root.occurrences) + ([{'id': root.id, 'children': []}] if _solids(root) else [])


def shape_twins(design, records):
    """[(part ids, how far off in cm)]: parts under different numbers that are the same solid in the same material (ADR-317).
    Only parts that agree in volume and area are looked at closely."""
    from srdp_lifecycle import bom_list, same_shape
    comps, sizes = components_by_id(design), {}
    for rec in bom_list.may_be_twins(records):
        solids = _solids(comps[rec['id']])
        size = _safe(lambda: (sum(b.volume for b in solids), sum(b.area for b in solids)))
        if size:
            sizes.setdefault((rec['material'], len(solids)), []).append((rec, solids, size))
    out = []
    for found in sizes.values():
        shapes = [(rec, dict(volume=size[0], area=size[1], points=_points(solids))) for rec, solids, size in found
                  if any(other is not rec and same_shape.like(size[0], big[0]) and same_shape.like(size[1], big[1])
                         for other, _solids_of, big in found)]
        for same, off in same_shape.groups([(rec['id'], shape) for rec, shape in shapes if shape['points']]):
            numbers = [bom_list.cells(next(r for r in records if r['id'] == cid)) for cid in same]
            if len({c['part_number'] or c['mfr_pn'] or cid for c, cid in zip(numbers, same)}) > 1:
                out.append((same, off))
    return out


def _points(solids):
    """The centre of every face, and every corner. A round edge's own start point is left out: it can sit anywhere on it."""
    def at(p):
        return p.x, p.y, p.z
    out = []
    try:
        for body in solids:
            out += [(f.area,) + at(f.centroid) for f in (body.faces.item(i) for i in range(body.faces.count))]
            corners = set()
            for e in (body.edges.item(i) for i in range(body.edges.count)):
                a, b = at(e.startVertex.geometry), at(e.endVertex.geometry)
                if max(abs(a[i] - b[i]) for i in range(3)) > 1e-6:
                    corners.update(tuple(round(c, 6) for c in p) for p in (a, b))
            out += [(0.0,) + p for p in sorted(corners)]
    except Exception:  # noqa: BLE001 - a shape Fusion cannot read is not compared
        return []
    return out


def _held(parts, records, part_id):
    """{part id: the names of the parts placed right in it}: the parts that count on a parts list, so not SR Fastener
    hardware, not the pieces of a bought part, and not a component with nothing in it (ADR-316)."""
    count = {r['id']: r for r in records if not r['fastener_pn'] and (r['solids'] or r['has_children'] or r['part_number'])}
    stands_for = {(part_id(around[-1]) if around else cid): cid for cid, _comp, _linked, around in parts}
    out = {}
    for cid, comp, _linked, _around in parts:
        items = _safe(lambda: comp.occurrences)
        ids = [stands_for.get(_safe(lambda: part_id(items.item(i).component)))
               for i in range(_safe(lambda: items.count, 0) or 0)]
        out[cid] = [count[i]['name'] for i in dict.fromkeys(ids) if i in count]
    return out


def _inside(comp):
    """The names in a component that may say what it is, for a rename suggestion: its parts, then its bodies."""
    names = []
    for items, name in ((_safe(lambda: comp.occurrences), lambda o: o.component.name),
                        (_safe(lambda: comp.bRepBodies), lambda b: b.name)):
        count = _safe(lambda: items.count, 0) or 0
        if count == 1:                          # more than one: no single name stands for the whole
            names.append(_safe(lambda: name(items.item(0)), '') or '')
    return [n for n in names if n]


def _parts(design):
    """[(part id, component, is_linked, the components round it)]: the design first, then every part once in Fusion's order.
    The outer components of an imported part are not parts of their own (ADR-174)."""
    from srdp_lifecycle.imported import wrappers
    root = design.rootComponent
    part_id = ids_in(root)
    found = [(root.id, root, False)]
    seen = {root.id}
    occs = root.allOccurrences
    for i in range(occs.count):
        occ = occs.item(i)
        comp = occ.component
        cid = part_id(comp)
        if cid not in seen:
            seen.add(cid)
            found.append((cid, comp, bool(_safe(lambda: occ.isReferencedComponent, False))))

    def inside(comp):
        items = _safe(lambda: comp.occurrences)
        found = [_safe(lambda: part_id(items.item(i).component)) for i in range(_safe(lambda: items.count, 0) or 0)]
        return found if all(found) else [None, None]        # not readable: never taken for a wrapper
    around = wrappers([{'id': cid, 'name': c.name, 'bodies': _safe(lambda: c.bRepBodies.count, 0) or 0,
                        'children': inside(c), 'is_root': cid == root.id, 'is_linked': linked} for cid, c, linked in found])
    skip = {cid for ids in around.values() for cid in ids}
    by_id = {cid: c for cid, c, _linked in found}
    return [(cid, c, linked, [by_id[i] for i in around.get(cid, [])]) for cid, c, linked in found if cid not in skip]


def _read_at_once(design, parts, known):
    """Fill an empty `known` from one question to Fusion's cloud. An imported part is read with the components round it (_part_fields)."""
    from srdp_lifecycle.own_record import words
    if known == {} and len(parts) > 3:          # as slow as the question itself
        known.update(words({cid: comp for cid, comp, _linked, around in parts if not around}, design))


def read_some(design, known, seconds=1.0, clock=time.monotonic):
    """Read the slow fields of the next parts for about `seconds`, so Fusion never freezes on a big assembly. Returns
    (parts read, parts in all); component_records is quick once they are equal."""
    parts, part_id = _parts(design), ids_in(design.rootComponent)
    _read_at_once(design, parts, known)
    end = clock() + seconds
    for n, (cid, comp, linked, around) in enumerate(parts):
        if cid in known:
            continue
        if clock() >= end:
            return n, len(parts)
        _record(comp, n == 0, '', linked, around, known, part_id=part_id)
    return len(parts), len(parts)


def said(design, known):
    """[[part id, part number, description]] of every part, for the second half of the stamp (model_stamp.with_words). known: what
    was read or written so far; the rest is read now. A number Fusion filled in itself counts as none: it follows the name."""
    from srdp_lifecycle.part_numbers import is_blank
    part_id, out = ids_in(design.rootComponent), []
    for cid, comp, _linked, around in _parts(design):
        number, description = _part_fields(comp, around, known, part_id)
        out.append([cid, '' if is_blank(number, comp.name) else number, description])
    return out


def component_records(design, known=None):
    """One record per part used in the design, the design itself first, then in Fusion's occurrence order."""
    root = design.rootComponent
    default = default_material(design)
    parts, part_id = _parts(design), ids_in(root)
    known = {} if known is None else known
    _read_at_once(design, parts, known)
    away = _from_other_files(root, part_id)
    found = [_record(comp, cid == root.id, default, linked, around, known, cid not in away, part_id)
             for cid, comp, linked, around in parts]
    found = _whole_units(root, found, part_id)
    held = _held(parts, found, part_id)
    found = [dict(r, holds_parts=held.get(r['id']) or []) for r in found]
    linked = {cid: _linked_design(comp) for cid, comp, is_linked, _around in parts if is_linked}
    for rec in found:
        source = design if rec['is_root'] else linked.get(rec['id'])
        if source is not None:
            _by_note(rec, source)
            rec['file_name'] = file_name(source)     # the hub's own: a part's name can stay behind when its file is renamed (ADR-296)
            if not rec['is_root']:
                rec['from_file'] = raw_file_id(source)      # one number on two files: preflight.clashes (ADR-310)
    if is_copy(design):
        shown = found[0].get('part_number') or ''           # what the engineer sees in Fusion's properties
        found = as_copy(found, {cid: _numbered(design, comp) for cid, comp, is_linked, _around in parts if not is_linked})
        # The number the other file has; this one's Part Number can be another (ADR-325). Also when it got its number in SR BOM.
        copied = file_note(design)['number'] or found[0].get('copy_of')
        if copied:
            found[0].update(copy_of=copied, copy_shows=shown)
    found[0].update(fusion_file=file_id(design), **built_as(design), **file_version(design))
    named = file_name(design)
    if named and named != root.name and (found[0].get('part_number') or '').strip() != root.name:
        found[0]['name'] = named
    return found


def _whole_units(root, records, part_id):
    """The records with each bought part made of several components as one part (srdp_lifecycle.imported.units): the pieces
    are left out, and 'holds' on the whole keeps their names, which the STEP and the views know them by."""
    from srdp_lifecycle.imported import units
    if not any(r['is_linked'] and r['has_children'] for r in records):
        return records
    chains, names = [], {}
    occs = root.allOccurrences
    for i in range(occs.count):
        at, chain = occs.item(i), []
        while at is not None:
            cid = part_id(at.component)
            names[cid] = at.component.name
            chain.insert(0, cid)
            at = _safe(lambda: at.assemblyContext)
        chains.append(chain)
    whole = units(records, chains)
    inside = {cid for ids in whole.values() for cid in ids}
    return [dict(r, holds=sorted({names[c] for c in whole[r['id']]})) if r['id'] in whole else r
            for r in records if r['id'] not in inside]


def file_name(design):
    """The saved file's own name in the hub, '' for a design not saved yet. The file-name rule (ADR-090) is about this
    name. The open design can go on showing the name it had before a rename: seen live 2026-12-22, where it had not
    followed after minutes, a save or a reopen, so the rule read the old name and the rename was asked for again."""
    try:
        doc = design.parentDocument
        return (doc.dataFile.name or '').strip() if doc.isSaved else ''
    except Exception:
        return ''


def built_as(design):
    """How the design file is built, for the Save to vault checks (ADR-213): design_type 0 Part, 1 Assembly, 2 Hybrid
    (Fusion's DesignIntentTypes), None when this Fusion cannot say; configured: it is a configured design or one
    configuration of one."""
    return {'design_type': _safe(lambda: int(design.designIntent)),
            'configured': bool(_safe(lambda: design.isConfiguredDesign, False) or
                               _safe(lambda: design.isConfiguration, False))}


def _from_other_files(root, part_id):
    """Ids of the components that come from a linked design: the linked component and everything in it."""
    away = set()
    occs = root.allOccurrences
    for i in range(occs.count):
        occ = at = occs.item(i)
        while at is not None:
            if _safe(lambda: at.isReferencedComponent, False):
                away.add(part_id(occ.component))
                break
            at = _safe(lambda: at.assemblyContext)
    return away


UPLOAD_DONE, UPLOAD_FAILED = 1, 2       # adsk.core.UploadStates
ASSEMBLY, HYBRID = 1, 2                 # adsk.fusion.DesignIntentTypes
WITH_HISTORY = 1                        # adsk.fusion.DesignTypes.ParametricDesignType
SAME_PLACE_CM = 0.001                   # how far a linked file may sit from the part it replaces


def solids_out(design, cid):
    """Put the solids that sit in a component beside its parts into one new component in it, at the same place (ADR-316).
    Returns how many went. Fusion names the new component; the engineer is asked for its description after this."""
    comp = components_by_id(design)[cid]
    solids = _solids(comp)
    if not solids:
        return 0
    if len(solids) == 1:
        if solids[0].createComponent() is None:
            raise RuntimeError('Fusion did not make a component of the solid')
        return 1
    # One component's bodies are one part (ADR-172), so they stay together. An Assembly design refuses a solid moved into an
    # empty component; the same design set to Hybrid for that moment takes it (tried live 2026-12-25).
    place, kept, moved = comp.occurrences.addNewComponent(_unmoved()), _safe(lambda: int(design.designIntent)), 0
    try:
        if kept == ASSEMBLY:
            design.designIntent = HYBRID
        for body in solids:
            if body.moveToComponent(place) is None:
                raise RuntimeError('Fusion did not move the solid')
            moved += 1
    except Exception as e:
        if not moved:
            place.deleteMe()            # still empty: the design is as it was
            raise RuntimeError('Fusion does not put its %d solids together in one component: %s' % (len(solids), _first(e)))
        raise RuntimeError('Fusion moved only %d of its %d solids: %s' % (moved, len(solids), _first(e)))
    finally:
        if kept == ASSEMBLY:
            design.designIntent = ASSEMBLY
    return len(solids)


def _unmoved():
    import adsk.core
    return adsk.core.Matrix3D.create()


def split_order(design, ids):
    """The given components, deepest in the tree first: a sub-assembly is saved as its own file only after the parts
    in it are linked files (ADR-214)."""
    from sheet2d.meshparts import path_steps
    depth, part_id = {}, ids_in(design.rootComponent)
    occs = design.rootComponent.allOccurrences
    for i in range(occs.count):
        occ = occs.item(i)
        cid = part_id(occ.component)
        if cid in ids:
            path = _safe(lambda: occ.fullPathName, '') or ''
            depth[cid] = max(depth.get(cid, 0), len(path_steps(path)))
    return sorted(depth, key=lambda cid: -depth[cid])


def split_save(design, cid, name, description=''):
    """Start saving one component that lives only inside the design as a Fusion file of its own, in the design's
    folder. Returns Fusion's upload (DataFileFuture); split_saved asks it."""
    comp = components_by_id(design)[cid]
    folder = design.parentDocument.dataFile.parentFolder
    return comp.saveCopyAs(name, folder, description or '', '')


def split_saved(upload):
    """The new file once Fusion has it, None while it is still going up. Raises when Fusion says it failed."""
    state = _safe(lambda: int(upload.uploadState))
    if state == UPLOAD_FAILED:
        raise RuntimeError('Fusion could not save the new file')
    return _safe(lambda: upload.dataFile) if state == UPLOAD_DONE else None


def _only_holds(comp):
    """True when nothing but the next component lives in this one, so nothing is lost when it goes."""
    return not any(_safe(lambda n=name: getattr(comp, n).count, 0) for name in (
        'sketches', 'meshBodies', 'constructionPlanes', 'constructionAxes', 'constructionPoints', 'joints',
        'asBuiltJoints'))


def _box(occ):
    """The occurrence's box as six numbers (cm), or None when Fusion gives none (a hidden part, for example). The
    precise box: boundingBox is all zeros for a moment after a file is linked in (measured 2026-12-23)."""
    box = _safe(lambda: occ.preciseBoundingBox)
    ends = _safe(lambda: [box.minPoint.x, box.minPoint.y, box.minPoint.z, box.maxPoint.x, box.maxPoint.y, box.maxPoint.z])
    return ends if ends and any(ends) and all(ends[k] <= ends[k + 3] for k in range(3)) else None


def _solid_count(comp, seen=None):
    """How many solids are placed in a component, those of the parts in it included."""
    seen = {} if seen is None else seen         # {Fusion's own key of a component: its count}: one placed often is counted once
    key = _safe(lambda: comp.entityToken) or id(comp)
    if key not in seen:
        items = _safe(lambda: comp.occurrences)
        seen[key] = len(_solids(comp)) + sum(_solid_count(items.item(i).component, seen) for i in range(_safe(lambda: items.count, 0) or 0))
    return seen[key]


def _take_out(design, parent, occ, new):
    """Take an inside part out once its linked file `new` is in place. In a design with history Delete takes back the step that
    made the part, so one made from a solid puts that solid back where it was drawn (seen live 2026-12-25); Remove is a step of
    its own and leaves everything before it alone. When the part does not go, or a solid stays, the linked file is taken out
    again: the design is as it was before."""
    mine, had, placed = _solid_count(occ.component), _solid_count(design.rootComponent), parent.occurrences.count
    step = None
    try:
        if _safe(lambda: int(design.designType)) == WITH_HISTORY:
            step = parent.features.removeFeatures.add(occ)
            done = step is not None
        else:
            done = occ.deleteMe()
        if not done or parent.occurrences.count >= placed:
            raise RuntimeError('Fusion kept the inside copy too')
        if mine and _solid_count(design.rootComponent) > had - mine:
            raise RuntimeError('its solid came back into the assembly')
    except Exception as e:  # noqa: BLE001 - never leave one part there twice
        if step is not None:
            _safe(step.deleteMe)
        _safe(new.deleteMe)
        raise RuntimeError('%s, so the linked file was taken out again and nothing is there twice. By hand: right-click it, '
                           'choose Remove (not Delete), then insert its new file from the design\'s folder' % _first(e))


def split_swap(design, cid, data_file, known=None, around=()):
    """Put the new file, linked, where each placement of the inside component is, then delete those placements. around:
    the components of an imported part that only hold this one, nearest first (srdp_lifecycle.imported): the file takes
    the place of the outermost, so one part stays one file. Returns what went wrong, one line each; when Fusion would not
    replace a placement, or would put it somewhere else, all of them are left as they were. known then holds the
    part's number and description under the linked part's id."""
    known, part_id = {} if known is None else known, ids_in(design.rootComponent)
    comps = components_by_id(design)
    inside = comps.get(cid)
    chain = [comps[c] for c in around if c in comps]
    fields = list(_part_fields(inside, chain, known, part_id)) if inside is not None else ['', '']
    if len(chain) != len(around) or not all(_only_holds(c) for c in chain):
        chain = []
    outer = part_id(chain[-1]) if chain else cid
    held = [c.occurrences.item(0) for c in chain]       # from the part outwards, each in the component round it
    spots = []
    for parent in comps.values():
        items = _safe(lambda: parent.occurrences)
        for i in range(_safe(lambda: items.count, 0) or 0):
            occ = items.item(i)
            if _safe(lambda: part_id(occ.component)) == outer and not _safe(lambda: occ.isReferencedComponent, False):
                spots.append((parent, occ))
    problems, pairs = [], []

    def wrong(occ, e):
        problems.append('%s: not turned into a linked file (%s)' % (_safe(lambda: occ.name, '') or cid, _first(e)))
    for parent, occ in spots:
        try:
            at = occ.transform2
            if held:
                at = held[0].transform2.copy()
                for around_it in held[1:] + [occ]:
                    at.transformBy(around_it.transform2)
            was = _box(occ)
            new = parent.occurrences.addByInsert(data_file, at, True)
            if new is None:
                raise RuntimeError('Fusion did not insert the new file')
            pairs.append((parent, occ, new))
            now = _box(new)
            if was and now and max(abs(a - b) for a, b in zip(was, now)) > SAME_PLACE_CM:
                raise RuntimeError('the new file did not land in the same place, so it was taken out again')
            shown = all(_safe(lambda o=o: o.isLightBulbOn, True) for o in held + [occ])
            for field, value in (('isLightBulbOn', shown), ('isGrounded', _safe(lambda: occ.isGrounded))):
                if value is not None and _safe(lambda: getattr(new, field)) != value:
                    _safe(lambda: setattr(new, field, value))
        except Exception as e:  # noqa: BLE001 - said in the editor
            wrong(occ, e)
    if problems:
        for _parent, _occ, new in pairs:
            _safe(new.deleteMe)
        return problems
    linked = next((c for c in (_safe(lambda n=n: n.component) for _parent, _occ, n in pairs) if c), None)
    for parent, occ, new in reversed(pairs):        # the first one last: the others can be copies of it
        try:
            _take_out(design, parent, occ, new)
        except Exception as e:  # noqa: BLE001 - said in the editor
            wrong(occ, e)
    if linked is not None and not problems:
        known[part_id(linked)] = fields               # what the next read takes; split_keep puts it into the file
    return problems


def part_fields(design, part, known):
    """{'name', 'part_number', 'description'} of an inside part, for split_keep: read before the split takes it away. A
    number Fusion made up itself is left out."""
    from srdp_lifecycle.part_numbers import is_blank
    comps = components_by_id(design)
    comp = comps.get(part['id'])
    around = [comps[c] for c in part.get('around') or () if c in comps]
    number, description = _part_fields(comp, around, known, ids_in(design.rootComponent)) if comp is not None else ('', '')
    return {'name': part['name'], 'part_number': '' if is_blank(number, part['name']) else number,
            'description': description}


def split_keep(design, cid, part):
    """True when the linked file made from an inside part still has the part's number and description ({'name',
    'part_number', 'description'}); else they are written again. Fusion's cloud gives a new file a date-style number of
    its own a few seconds after it is made, over anything written before that; what is written later stays, without a
    save (seen live 2026-12-22). The linked part has the inside part's component id (seen live too), else it is found by name. Without this a bought part would lose its maker's number and count as made (ADR-232)."""
    comps = components_by_id(design)
    same = [c for c in comps.values() if c.id == cid]
    named = [c for c in same or comps.values() if c.name == part['name']]
    comp = comps.get(cid) or next(iter(named or same), None)
    if comp is None:
        raise RuntimeError('the linked part was not found')
    from srdp_lifecycle.own_record import WAIT
    values = [(field, value) for field, value in (('partNumber', part['part_number']), ('description', part['description'])) if value]
    if all(getattr(comp, field) == value for field, value in values):
        return True         # nothing to write, so nobody has to be asked
    shared = shared_by(design, comp, part['part_number'], moved=True)
    if shared == WAIT:
        return False
    if shared:
        raise RuntimeError(shared)
    for field, value in values:
        if getattr(comp, field) != value:
            setattr(comp, field, value)
    return False            # looked at once more: Fusion can write over it


def save_design(design):
    """Save the design, with the changed parts it uses, as a new version of its own file: '' or why not."""
    saved = design.parentDocument.save('SR Drawing: the parts inside are linked files now')
    return '' if saved else 'Fusion did not save it'


def design_saved(design):
    """True once nothing is left to save and Fusion's cloud has the whole file."""
    doc = design.parentDocument
    return not _safe(lambda: doc.isModified, False) and bool(_safe(lambda: doc.dataFile.isComplete, True))


def _first(e):
    text = str(e).strip()
    return text.splitlines()[0] if text else type(e).__name__


def has_bodies(design):
    """False when there is nothing to draw: no solid or surface body anywhere in the design."""
    return any((_safe(lambda: comp.bRepBodies.count, 1) or 0) > 0 for comp in components_by_id(design).values())


def components_by_id(design):
    """{part id: component}: the design and every part in it (srdp_lifecycle.part_ids)."""
    root = design.rootComponent
    found, part_id = {root.id: root}, ids_in(root)
    occs = root.allOccurrences
    for i in range(occs.count):
        comp = occs.item(i).component
        found.setdefault(part_id(comp), comp)
    return found


def _ask_to_save(design):
    """Fusion does not count a written Part Number or Description as a change: it closes the design without asking to
    save, and the number is gone (seen live 2026-12-22). A note on the design does count, so Fusion asks."""
    _safe(lambda: design.rootComponent.attributes.add(ATTR_GROUP, 'numbers_written', str(int(time.time()))))


def _note_refused(design, is_root, number, shared=''):
    """Fusion would not take the number (the file may share it with others): the design's own note carries it, so the
    drawing and the vault go on with it. shared: why shared_by held the write back; a number that another file has is
    never noted, or two files would call it their own (ADR-322). Returns what the engineer is told."""
    from srdp_lifecycle.own_record import OWN_FIRST
    from srdp_lifecycle.part_numbers import UNSHARE
    if shared and (not is_root or shared.endswith(OWN_FIRST)):
        return shared
    if shared:
        return '%s %s' % (shared, _note_refused(design, is_root, number))
    if not is_root:
        return 'If it shares its part number with another file: ' + UNSHARE
    stamp(design, number)
    return 'The drawing and sparkCAD use %s all the same. If this file shares its part number with another: %s' % (
        number, UNSHARE)


def _renote(design, number):
    """The design took this number. Its own note may still have the one from before, written at a save in Fusion before any
    click; left there it wins at the next read, and the old number comes back (ADR-325, seen live 2026-12-25)."""
    if own_number(design) not in ('', number):
        stamp(design, number)


def other_files(design, records):
    """{part id: [number, name of the other file]}: the parts inside this file whose number of ours is another file's (ADR-344)."""
    from srdp_lifecycle.own_record import of_other_files
    from srdp_lifecycle.part_numbers import is_vault_number
    typed = {r['id']: r['part_number'] for r in records if r.get('in_file') and not r.get('is_root') and is_vault_number(r.get('part_number'))}
    if not typed:
        return {}
    comps = components_by_id(design)
    found = of_other_files({cid: comps[cid] for cid in typed if cid in comps}, _in_file(design), design)
    return {cid: [typed[cid], name] for cid, name in found.items()}


def write_numbers(design, numbers, known=None, anew=False):
    """Write {part id: number} into Fusion's part numbers. anew: the part had another file's number, and with it that file's
    description, which is taken off (ADR-344). Returns [(component name, problem)]."""
    comps = components_by_id(design)
    problems = []
    for cid, number in numbers.items():
        comp = comps.get(cid)
        if comp is None:
            problems.append((cid, 'component not found'))
            continue
        shared = shared_by(design, comp, number)
        if shared:
            _forget(known, cid, shared)
            problems.append((comp.name, 'could not write %s. %s' % (
                number, _note_refused(design, cid == design.rootComponent.id, number, shared))))
            continue
        try:
            if comp.partNumber != number:       # a file that shared its record has it by now
                comp.partNumber = number
        except Exception as e:
            why = 'a linked component is numbered in its own design'
            if cid == design.rootComponent.id:
                why = _note_refused(design, True, number)
            problems.append((comp.name, 'could not write %s (%s); %s' % (
                number, str(e).splitlines()[0] if str(e) else 'error', why)))
            continue
        _ask_to_save(design)
        kept = _safe(lambda: comp.partNumber)
        note_numbered(design, comp, kept)
        text = describe(design, comp, '') if anew and kept == number else None
        if anew and kept == number and text != '':
            problems.append((comp.name, 'it still has the description of the file that has its old number. Type its own'))
        if known is not None and cid in known:
            known[cid] = [kept or '', known[cid][1] if text is None else text]
        if kept == number and cid == design.rootComponent.id:
            _renote(design, number)
        if kept != number:
            problems.append((comp.name, 'Fusion did not keep %s. %s' % (number, _note_refused(design, cid == design.rootComponent.id, number))))
    return problems


def describe(design, comp, text):
    """Write a part's description, never into another file (srdp_lifecycle.own_record.describe). Returns what it says now, None when
    it was not written."""
    from srdp_lifecycle import own_record
    written = own_record.describe(comp, design, text)
    if written is None:
        _safe(lambda: setattr(comp, 'description', text))
        return _safe(lambda: comp.description)
    return text if written else None


def shared_by(design, comp, number, moved=False, given=None, only_ask=False):
    """Why nothing may be written to the part: another file would change too (srdp_lifecycle.own_record, ADR-322).
    moved: the part had this number inside the assembly before it got a file of its own. given(): called once the part got
    the number, although the rest has to wait."""
    from srdp_lifecycle.own_record import ready
    from srdp_lifecycle.part_numbers import is_vault_number

    def had():
        return moved or any(_safe(lambda c=c: c.partNumber, '') == number for c in _in_file(design))
    top = comp.id == design.rootComponent.id
    keeps = ('first', 'copy', 'split') if moved or (top and is_vault_number(number) and own_number(design) == number) else (
        ('first',) + (('split',) if top else ()) if is_vault_number(number) and not is_copy(design) else ())

    def got():
        note_numbered(design, comp, number)
        if given is not None:
            given()
    return ready(comp, design, number, keeps=keeps, had=had, given=got, only_ask=only_ask)


def _forget(known, cid, shared):
    """While Fusion's cloud works on a part, what was read of it before may be the other file's: read it again later."""
    from srdp_lifecycle.own_record import WAIT
    if known is not None and shared == WAIT:
        known.pop(cid, None)


def _in_file(design):
    """The parts that are in this file itself, not linked from another one."""
    return [c for c in components_by_id(design).values() if c.id == design.rootComponent.id or _linked_design(c) is None]


def _why(old, new, e):
    return old, 'could not be renamed to "%s" (%s)' % (new['name'], str(e).splitlines()[0] if str(e) else 'error')


def rename_file(design, new):
    """Give the design its approved name (ADR-169): {'name', 'number', 'description'}. The top component takes its name
    from its file, so the saved file is renamed; assemblies that use it follow by themselves (Fusion links by file id, not
    by name). Fusion shows the new name a moment later (file_renamed). Returns [(old name, problem)]."""
    old = design.rootComponent.name
    if file_name(design) == new['name'] == old:         # only the description was missing
        return []
    from srdp_lifecycle.own_record import WAIT
    why = '' if own_number(design) == new['number'] else shared_by(design, design.rootComponent, new['number'], only_ask=True)
    if why and why != WAIT:         # asked before the file gets its name: else a refused part keeps the new name and its old description
        return [(old, '"%s" was not written. %s' % (new['name'], _note_refused(design, True, new['number'], why)))]
    try:
        doc = design.parentDocument
        if doc.isSaved:
            doc.dataFile.name = new['name']
        else:
            doc.name = new['name']
    except Exception as e:
        return [_why(old, new, e)]
    return []


def file_renamed(design, new):
    return not design.parentDocument.isSaved or design.rootComponent.name == new['name']


def _has_anothers(design, number, known):
    """True when Fusion shows another vault number for this design: one it shares with a file that was numbered later."""
    from srdp_lifecycle.part_numbers import is_vault_number
    shown = _fields(design.rootComponent, {} if known is None else known, ids_in(design.rootComponent))[0]
    return is_vault_number(shown) and shown != number


def rename_part(design, cid, new, known=None):
    """Write one part's approved name, number and description. For the design itself call this only once file_renamed:
    Fusion reloads those fields when the file's name changes, and drops anything written just before (seen live
    2026-12-21). new['around']: the outer components of an imported part; they take the same name, which Fusion shows
    with " (1)". Returns [(old name, problem)]."""
    from srdp_lifecycle.own_record import WAIT, on_record
    from srdp_lifecycle.part_numbers import UNSHARE
    comps = components_by_id(design)
    comp = comps.get(cid)
    if comp is None:
        return [(cid, 'component not found')]
    old, is_root = comp.name, cid == design.rootComponent.id
    shared = shared_by(design, comp, new['number'])
    _forget(known, cid, shared)
    if shared and shared != WAIT and is_root and own_number(design) == new['number'] \
            and _has_anothers(design, new['number'], known) and _safe(lambda: comp.description) == new['description']:
        return []       # the drawing and the vault go by the design's own note (ADR-210), and nothing else was to be written
    if shared:
        return [(old, '"%s" was not written. %s' % (new['name'], _note_refused(design, is_root, new['number'], shared)))]
    try:
        if not is_root:
            comp.name = new['name']
        for outer in new.get('around') or []:
            comps[outer].name = new['name']
    except Exception as e:
        return [_why(old, new, e)]
    if is_root and not on_record(design) and own_number(design) == new['number'] and _has_anothers(design, new['number'], known):
        return []       # writing it back would give this number to the other file too; shared_by could not ask here
    number = None if is_root else _safe(lambda: comp.partNumber)        # a new file name can take the design's own number off
    if number != new['number']:
        _safe(lambda: setattr(comp, 'partNumber', new['number']))       # over a second each, so not when it is there already
        number = None
    text = describe(design, comp, new['description'])
    _ask_to_save(design)        # both are read back: a shared number can be read-only
    kept = [number or _safe(lambda: comp.partNumber), text]
    note_numbered(design, comp, kept[0])
    if known is not None:
        known[cid] = [k or '' for k in kept]
        if text is None:
            known.pop(cid)      # read again: nobody knows what it says now
    if kept[0] != new['number']:
        return [(old, 'Fusion did not keep the number of "%s". %s' % (new['name'], _note_refused(design, is_root, new['number'])))]
    if is_root:
        _renote(design, new['number'])
    if kept[1] != new['description']:
        return [(old, 'Fusion did not keep the description of "%s". If it shares its part number with another file: %s' % (
            new['name'], UNSHARE))]
    return []


def material_names(design):
    """What the material drop-downs offer: {'short': [...], 'all': [...]} (materials.choices)."""
    import adsk.core
    from srdp_lifecycle.materials import choices
    app = adsk.core.Application.get()

    def names(get):
        items = _safe(get)
        return [items.item(i).name for i in range(_safe(lambda: items.count, 0) or 0)]
    libraries = app.materialLibraries
    every = [n for i in range(libraries.count) for n in names(lambda: libraries.item(i).materials)]
    default = default_material(design)
    return {'short': choices([n for n in names(lambda: design.materials) if n != default],
                             names(lambda: app.favoriteMaterials), every) + ([default] if default else []),
            'all': sorted(set(every), key=str.lower)}


def _find_material(design, name):
    import adsk.core
    libraries = adsk.core.Application.get().materialLibraries
    for get in [lambda: design.materials] + [lambda i=i: libraries.item(i).materials for i in range(libraries.count)]:
        found = _safe(lambda: get().itemByName(name))
        if found:
            return found
    return None


def has_material(design, name):
    """True when this design or one of Fusion's material libraries has a material of that name."""
    return _find_material(design, name) is not None


def write_material(design, cid, name, replace=False):
    """Give a part the material the engineer picked (ADR-201): every body that has none or Fusion's default takes it; a
    body with its own material keeps it. replace: sparkCAD's Data Card names the material (ADR-224), so every body
    takes it. Returns [(component name, problem)]."""
    comp = components_by_id(design).get(cid)
    if comp is None:
        return [(cid, 'component not found')]
    material, default = _find_material(design, name), default_material(design)
    if material is None:
        return [(comp.name, 'Fusion has no material called %s' % name)]
    shared = shared_by(design, comp, _safe(lambda: comp.partNumber, '') or '')
    if shared:
        return [(comp.name, 'the material %s was not written. %s' % (name, shared))]
    try:
        for body in _bodies(comp):
            if replace or (_safe(lambda: body.material.name, '') or '') in ('', default):
                body.material = material
        comp.attributes.add(ATTR_GROUP, MATERIAL_CHOSEN, name)
    except Exception as e:
        return [(comp.name, 'could not take the material %s (%s)' % (name, str(e).splitlines()[0] if str(e) else 'error'))]
    left, unchosen = _material(comp, default)
    if unchosen or name not in left.split(' / '):
        return [(comp.name, 'Fusion did not keep the material %s' % name)]
    return []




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


def write_sidecar(design, step_path, srexport_dir, known=None):
    """sr-export's <name>.bom.json next to the STEP (ADR-029), through sr-export's own code. The numbers and
    descriptions already read are handed over, and an imported part is one row (ADR-174)."""
    if srexport_dir not in sys.path:
        sys.path.insert(0, srexport_dir)
    import sidecar_ops
    known = {} if known is None else known
    fields = {r['id']: (r['name'], r['part_number'], r['description']) for r in component_records(design, known)}
    part_id = ids_in(design.rootComponent)
    around = [part_id(c) for _cid, _comp, _linked, outer in _parts(design) for c in outer]
    return sidecar_ops.write_sidecar(design, step_path, thumbnails=False, assembly_thumb=False, fields=fields,
                                     around=around)
