"""sparkCAD's data card drives Fusion (ADR-216): where an item's description in sparkCAD differs from the one in Fusion, the
Fusion file follows. Plain Python; the writing is the Rename step's (lifecycle_fusion.rename_part)."""
from . import naming, part_numbers
from .vault_client import VaultError

FIELD = 'vault_description'
LINKED_HINT = 'Open its own design and click SR Drawing'


def told(client):
    """{part number: description} as sparkCAD has them; {} with no vault or when it does not answer (the click goes on)."""
    if client is None or not hasattr(client, 'descriptions'):
        return {}
    try:
        return {n: d for n, d in (client.descriptions() or {}).items() if naming.tidy(d)}
    except VaultError:
        return {}


def mark(records, descriptions):
    """The records, each with sparkCAD's description under FIELD where Fusion's differs. Hardware and parts without a vault
    number have no item, so they are left alone."""
    out = []
    for rec in records or []:
        number = (rec.get('part_number') or '').strip()
        text = naming.tidy((descriptions or {}).get(number)) if part_numbers.is_vault_number(number) else ''
        if text and text != naming.tidy(rec.get('description')) and not rec.get('fastener_pn'):
            rec = dict(rec, **{FIELD: text})
        out.append(rec)
    return out


def kept(records, descriptions):
    """The part of sparkCAD's answer these records need, for the work file."""
    numbers = {(r.get('part_number') or '').strip() for r in records or []}
    return {n: d for n, d in (descriptions or {}).items() if n in numbers}
