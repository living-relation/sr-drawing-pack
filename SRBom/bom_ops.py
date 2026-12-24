"""Fusion-side BOM work: read the parts list, write edited cells back. Separate from the UI for testing.

What is a row, how many and under which number is SR Drawing's own rule (srdp_lifecycle.bom_list, ADR-314), read from the
SRDrawing folder beside this one in the same package, so the two lists can never differ.
"""
import os
import sys

from . import bom_core as core

_DRAWING = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRDrawing')


def drawing():
    """(lifecycle_fusion, bom_list, lost_parts) from SR Drawing. Its folder goes last on the path: this add-in's own
    sr_fusion_common must win."""
    if not os.path.isfile(os.path.join(_DRAWING, 'lifecycle_fusion.py')):
        raise RuntimeError('The SRDrawing folder is missing beside SRBom. Install SR Tools again.')
    if _DRAWING not in sys.path:
        sys.path.append(_DRAWING)
    import lifecycle_fusion
    from srdp_lifecycle import bom_list, lost_parts
    return lifecycle_fusion, bom_list, lost_parts


def lost(design):
    """What to tell the engineer when parts of the design have lost their Fusion file, else '' (ADR-292)."""
    _fusion, _rows, parts = drawing()
    return parts.lost_message(parts.lost_parts(design.rootComponent), 'SR BOM')


def read(design):
    """{'tree': the placements as the list counts them, 'checks': what to put right, 'linked': ids of the parts that come
    from another file}. Read-only."""
    fusion, bom_list, _lost = drawing()
    records = fusion.component_records(design)
    return {'tree': bom_list.tidy(fusion.placements(design), records),
            'checks': bom_list.checks(records, fusion.shape_twins(design, records)),
            'linked': {r['id'] for r in records if not r['in_file']}}


def rules():
    """What a row is, what it lacks and how a blank shows: srdp_lifecycle.bom_list."""
    return drawing()[1]


def _write(design, cid, comp, key, val):
    """Write one cell on one component. Returns why not, or ''."""
    if key == 'material':
        return ''.join(why for _name, why in drawing()[0].write_material(design, cid, val, replace=True))
    field = 'description' if key == 'description' else 'partNumber'
    try:
        setattr(comp, field, val)
        return '' if getattr(comp, field) == val else 'Fusion did not keep "%s"' % val
    except Exception as e:
        return (str(e).splitlines() or ['Fusion refused it'])[0]


def apply_rows(design, rows, linked=()):
    """Write the cells the engineer changed, and only those, on every part of the row. Returns [(name, field, reason)] for
    what could not be written. Fusion has one number per part, so a typed MFR P/N goes there too."""
    by_id = drawing()[0].components_by_id(design)
    blocked = []
    for r in core.merge_edits(rows):
        changed = {k: v for k, v in core.edits(r).items() if v}
        if 'part_number' in changed:
            changed.pop('mfr_pn', None)
        for cid in (r.get('ids') or [r.get('id')]) if changed else ():
            comp = by_id.get(cid)
            if comp is None:
                blocked.append((r['name'], 'all', 'component not found'))
            elif cid in linked:
                blocked.append((r['name'], 'all', 'linked (external) component - edit it in its own design'))
            else:
                for key, val in changed.items():
                    why = _write(design, cid, comp, key, val)
                    if why:
                        blocked.append((r['name'], key, why))
    return blocked
