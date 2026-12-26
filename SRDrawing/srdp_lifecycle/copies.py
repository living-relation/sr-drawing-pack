"""A design that is a copy of a vault item, and that the engineer has not checked out, becomes a new part (ADR-337, Daniel
2026-12-25). Fusion's own properties are the home of its part number and description: the window shows what the engineer already
changed there, to confirm or edit, and SR Drawing writes the answer into the same properties. Plain Python.
"""
from . import naming, part_numbers
from .vault_client import VaultError


def number_problem(number, kind, client, design_id):
    """Why the design `design_id` can't have this part number, or '' when it can: the vault gave it out, nothing is saved under it and
    it is no other file's. kind: PRT, ASY, ... Raises VaultError when sparkCAD does not say."""
    if not part_numbers.is_vault_number(number):
        return '"%s" is not a part number of ours' % number
    if part_numbers.kind_of_number(number) != kind:
        return '%s is not a number for this kind of item (%s)' % (number, kind)
    if not client.issued_numbers([number])[number]:
        return 'sparkCAD never gave out %s' % number
    state = client.checkout_state(number)
    if state.get('known'):
        return '%s is another part in sparkCAD already' % number
    return '' if (state.get('fusion_file') or design_id) == design_id else '%s belongs to another Fusion file' % number


def typed_number(first, client, design_id):
    """The part number typed in the copy's properties when it may have it: the vault gave it out, nothing is saved under it and it
    is no other file's. Else ''. first: the design's record."""
    shown = (first.get('copy_shows') or '').strip()
    if client is None or not first.get('copy_of') or shown == first['copy_of']:
        return ''
    try:
        return '' if number_problem(shown, first.get('kind_override'), client, design_id) else shown
    except VaultError:
        return ''


def mark(records, told):
    """The records, with what the window needs to know on a copy. told: {part number: description} as sparkCAD has them.
    copy_ready: number and description were both changed in Fusion's properties, so there is only something to confirm. copy_taken: the
    number typed there, when it is not free."""
    first = (records or [{}])[0]
    if not first.get('copy_of') or first.get('numbered_here') or not part_numbers.is_vault_number(first.get('part_number')):
        return records
    said, shown = naming.tidy(told.get(first['copy_of'])), (first.get('copy_shows') or '').strip()
    free = shown == first['part_number'] or not part_numbers.is_vault_number(shown)
    own = said and not naming.problem(first['part_number'], first.get('description'), copied=(first['copy_of'], said))
    out = dict(first, copy_said=said, copy_ready=bool(free and own))
    if not free and shown != first['copy_of']:
        out['copy_taken'] = shown
    return [out] + records[1:]

