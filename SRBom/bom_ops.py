"""Fusion-side BOM work: read the parts list, write edited cells back. Separate from the UI for testing.

What is a row, how many and under which number is SR Drawing's own rule (srdp_lifecycle.bom_list, ADR-317), read from the
SRDrawing folder beside this one in the same package, so the two lists can never differ.
"""
import os
import sys

from . import bom_core as core

AGAIN = 'Fusion is still working on this file in its cloud. In a minute, open SR BOM again and type it again.'
NOT_SHOWN = 'Fusion took the number but does not show it yet, so this list has the old one. In a minute, open SR BOM and export again.'
_DRAWING = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRDrawing')


class NoRules(RuntimeError):
    """SR Drawing's part of the package cannot be used, so SR BOM makes no list: half a list is worse than none."""


def drawing():
    """(lifecycle_fusion, bom_list, lost_parts) from SR Drawing. Its folder goes last on the path: this add-in's own
    sr_fusion_common must win. Raises NoRules with what the engineer reads when that folder is missing or damaged."""
    if _DRAWING not in sys.path:
        sys.path.append(_DRAWING)
    try:
        import fusion_read  # noqa: F401 - the reader needs it later; a damaged package must show before anything is read
        import lifecycle_fusion
        from srdp_lifecycle import bom_list, imported, lost_parts, same_shape  # noqa: F401
    except Exception as e:      # any fault in those files, not only a missing one
        raise NoRules('SR BOM cannot make a list: the SR Drawing part of SR Tools is missing or damaged on this PC. Nothing was '
                      'changed or exported.\n\nRestart Fusion. If this message comes back, install SR Tools again.\n\n(%s)' % e) from e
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
        if field == 'description':
            kept = drawing()[0].describe(design, comp, val)     # never into the file its number came from
        else:
            comp.partNumber = val
            kept = comp.partNumber
        if kept != val:
            return 'Fusion did not keep "%s"' % val
        if field == 'partNumber':
            drawing()[0].note_numbered(design, comp, val)      # in a copy: not the first model's number (ADR-322)
        return ''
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
                # a file that shares its number takes the new one first, or nothing at all is written (ADR-322)
                number, got = changed.get('part_number') or changed.get('mfr_pn'), []
                shared = drawing()[0].shared_by(design, comp, number or comp.partNumber, given=lambda: got.append(True))
                if shared:
                    for key in changed:
                        if not (got and key in ('part_number', 'mfr_pn')):
                            blocked.append((r['name'], key, shared))
                        elif comp.partNumber != number:
                            blocked.append((r['name'], key, NOT_SHOWN))
                    continue
                for key, val in changed.items():
                    why = _write(design, cid, comp, key, val)
                    if why:
                        blocked.append((r['name'], key, why))
    from srdp_lifecycle.own_record import WAIT      # drawing() put its folder on the path
    return [(name, key, why.replace(WAIT, AGAIN)) for name, key, why in blocked]
