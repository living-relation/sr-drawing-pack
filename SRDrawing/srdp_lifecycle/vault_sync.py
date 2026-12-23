"""What was changed on sparkCAD's Data Card reaches the Fusion file, and otherwise the file's own values win (ADR-260,
Daniel 2026-12-23; before that ADR-216, ADR-224).

A description or material changed on the card after the item's last save is offered at the next SR Drawing click and
written into Fusion on approval. It never stops Save to vault: the save sends the file's description and material, and
those replace the card's. A blank in the file is never sent, so it wipes nothing. Mass is never sent down; Fusion works
it out from the model. Plain Python; the writing is the Rename step's (lifecycle_fusion.rename_part)."""
from . import naming, part_numbers
from .vault_client import VaultError

FIELD = 'vault_description'         # sparkCAD's text, to be written into Fusion
NOTE = 'vault_description_note'     # sparkCAD's text where it cannot be edited there: shown, never written
LINKED_HINT = 'Open its own design and click SR Drawing'
MATERIAL = 'vault_material'             # sparkCAD's material, to be set in Fusion (ADR-224)
MATERIAL_NOTE = 'vault_material_note'   # sparkCAD's material where Fusion has none of that name: shown, never written


def card(client):
    """(descriptions, whether they are offered, materials): each {part number: text}, changed on the Data Card after the
    last save. A sparkCAD that does not mark a changed description yet offers every one that differs (told)."""
    try:
        edits = client.card_edits() if hasattr(client, 'card_edits') else None
    except VaultError:
        return {}, False, {}
    if edits is None:
        return told(client) + (told_materials(client),)
    said, materials = ({n: e[key].strip() for n, e in edits.items() if (e.get(key) or '').strip()}
                       for key in ('description', 'material'))
    return said, bool(said), materials


def told(client):
    """({part number: description} as sparkCAD has them, whether sparkCAD drives). ({}, False) with no vault or when it
    does not answer (the click goes on)."""
    if client is None or not hasattr(client, 'descriptions'):
        return {}, False
    try:
        said = {n: d for n, d in (client.descriptions() or {}).items() if naming.tidy(d)}
        return said, bool(said) and bool(client.can_edit_descriptions())
    except VaultError:
        return {}, False


def mark(records, descriptions, drives=True):
    """The records, each with sparkCAD's description under FIELD (NOTE when sparkCAD does not drive) where Fusion's
    differs. Hardware and parts without a vault number have no item, so they are left alone."""
    out = []
    for rec in records or []:
        number = (rec.get('part_number') or '').strip()
        text = naming.tidy((descriptions or {}).get(number)) if part_numbers.is_vault_number(number) else ''
        if text and text != naming.tidy(rec.get('description')) and not rec.get('fastener_pn'):
            rec = dict(rec, **{FIELD if drives else NOTE: text})
        out.append(rec)
    return out


def kept(records, descriptions):
    """The part of sparkCAD's answer these records need, for the work file."""
    numbers = {(r.get('part_number') or '').strip() for r in records or []}
    return {n: d for n, d in (descriptions or {}).items() if n in numbers}


def told_materials(client):
    """{part number: material} of the items whose material was changed on sparkCAD's Data Card after the last save from
    Fusion (ADR-224). {} with no vault, when it does not answer, or from a sparkCAD that keeps no material."""
    if client is None or not hasattr(client, 'materials'):
        return {}
    try:
        return {n: m.strip() for n, m in (client.materials() or {}).items() if (m or '').strip()}
    except VaultError:
        return {}


def _fusion_material(rec):
    return '' if rec.get('material_soft') else (rec.get('material') or '').strip()


def _has_material(rec):
    """Only a made part carries a material of its own (ADR-201); hardware and assemblies do not."""
    c = part_numbers.classify(rec)
    return c['source'] == 'made' and c['kind'] == 'PRT' and not rec.get('fastener_pn')


def material_changes(records, materials, has):
    """{part number: {'name', 'in_fusion'}} for the parts whose material in Fusion is not sparkCAD's. has(name) says
    whether Fusion's material libraries hold that name; it is asked only for these."""
    out = {}
    for rec in records or []:
        number = (rec.get('part_number') or '').strip()
        name = (materials or {}).get(number) if part_numbers.is_vault_number(number) else ''
        if name and number not in out and _has_material(rec) and name != _fusion_material(rec):
            out[number] = {'name': name, 'in_fusion': bool(has(name))}
    return out


def mark_materials(records, changes):
    """The records, each with sparkCAD's material under MATERIAL where Fusion's differs and Fusion has that material,
    under MATERIAL_NOTE where it has not."""
    out = []
    for rec in records or []:
        change = (changes or {}).get((rec.get('part_number') or '').strip())
        if change and _has_material(rec) and change['name'] != _fusion_material(rec):
            rec = dict(rec, **{MATERIAL if change.get('in_fusion') else MATERIAL_NOTE: change['name']})
        out.append(rec)
    return out
