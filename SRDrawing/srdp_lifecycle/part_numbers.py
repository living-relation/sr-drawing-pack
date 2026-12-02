"""Which components get a vault part number, and of which kind (ADR-058, ADR-064).

A component record is a dict: id, name, part_number, description, material, material_soft, is_root, has_children,
source_override ('' | made | bought | customer), kind_override ('' | PRT | SUB | ASY | CBL | WIR).
"""
import re

from sheet2d.meshparts import is_hardware

from .vault_client import VaultError, VaultUnavailable

KINDS = ('PRT', 'SUB', 'ASY', 'CBL', 'WIR')
SOURCES = ('made', 'bought', 'customer')
PN_RE = re.compile(r'^(PRT|SUB|ASY|CBL|WIR)-(\d{4,})$')
FUSION_STAMP_RE = re.compile(r'^\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}-\d{3}$')


def is_vault_number(part_number):
    """True for a number in the vault's format, KIND-#### (4 or more digits)."""
    return bool(PN_RE.match(part_number or ''))


def kind_of_number(part_number):
    m = PN_RE.match(part_number or '')
    return m.group(1) if m else None


def is_blank(part_number, name):
    """No part number typed. Fusion fills one in by itself: the component name, or (new components, seen live on
    2026-11-30) a creation time stamp like 2026-11-30-08-01-52-630. Both count as blank."""
    value = (part_number or '').strip()
    return not value or value == (name or '').strip() or bool(FUSION_STAMP_RE.match(value))


def default_kind(is_root, has_children):
    """ASY for the top of an assembly, SUB for an assembly inside it, PRT for a part (a single-part design too)."""
    if has_children:
        return 'ASY' if is_root else 'SUB'
    return 'PRT'


def classify(rec):
    """{'source', 'kind', 'needs_number', 'blank'} for one component record.

    Order: the user's choice saved on the component, then the part number itself (a vault number means made; any
    other number is a maker's number, so bought), then the hardware name rule the engine uses, then made.
    """
    name = rec.get('name') or ''
    number = (rec.get('part_number') or '').strip()
    blank = is_blank(number, name)
    source = rec.get('source_override') or ''
    if source not in SOURCES:
        if not blank and is_vault_number(number):
            source = 'made'
        elif not blank:
            source = 'bought'
        elif is_hardware(name):
            source = 'bought'
        else:
            source = 'made'
    kind = None
    if source == 'made':
        kind = rec.get('kind_override') or ''
        if kind not in KINDS:
            kind = kind_of_number(number) or default_kind(bool(rec.get('is_root')), bool(rec.get('has_children')))
    return {'source': source, 'kind': kind, 'needs_number': source == 'made' and blank, 'blank': blank}


def bom_cells(rec):
    """{'pn', 'desc', 'mfr', 'mat'} for one component's BOM row (N4, J7).

    SR Fastener parts: the add-in's universal part number, no MFR P/N, and the add-in's finish name, which already
    says the material ('18-8 Stainless Steel', 'Alloy Steel Black Oxide').
    Bought parts: Fusion's part number is the maker's number, so it goes in MFR P/N and PART NUMBER stays blank.
    Made and customer parts: their own number (blank until numbered), no MFR P/N.
    The engineer can type over any cell in the drawing.
    """
    name = (rec.get('name') or '').strip()
    desc = (rec.get('description') or '').strip() or name
    mat = '' if rec.get('material_soft') else (rec.get('material') or '').strip()
    fastener_pn = (rec.get('fastener_pn') or '').strip()
    if fastener_pn:
        return {'pn': fastener_pn, 'desc': desc, 'mfr': '', 'mat': (rec.get('finish') or '').strip() or mat}
    c = classify(rec)
    number = '' if c['blank'] else (rec.get('part_number') or '').strip()
    if c['source'] == 'bought':
        return {'pn': '', 'desc': desc, 'mfr': number, 'mat': mat}
    return {'pn': number, 'desc': desc, 'mfr': '', 'mat': mat}


def plan(records):
    """The made components with a blank number, in tree order, each with its kind: what SR Drawing numbers automatically."""
    rows = []
    for rec in records:
        c = classify(rec)
        if c['needs_number']:
            rows.append(dict(rec, kind=c['kind'], source=c['source']))
    return rows


def request_numbers(rows, client, user):
    """{component id: number}, one vault call per kind. Raises VaultError and returns nothing if the vault is
    missing or its answer is short, of the wrong kind, malformed or repeated: no number is ever made up here.

    Every VaultError raised here carries `taken`, {component id: number} of the earlier kinds the vault had already
    handed out before the failing call. Those numbers stay reserved in the vault and are never reissued."""
    out = {}
    try:
        if client is None:
            raise VaultUnavailable('no vault is set up; the drawing stays DRAFT with no number')
        by_kind = {}
        for row in rows:
            by_kind.setdefault(row['kind'], []).append(row['id'])
        seen = set()
        for kind, ids in by_kind.items():                   # first-seen order, so the tree order is kept
            numbers = list(client.reserve(kind, len(ids), user) or [])
            if len(numbers) != len(ids):
                raise VaultError('vault gave %d %s numbers for %d components' % (len(numbers), kind, len(ids)))
            for number in numbers:
                if kind_of_number(number) != kind:
                    raise VaultError('vault gave %r for a %s component' % (number, kind))
                if number in seen:
                    raise VaultError('vault gave %s twice' % number)
                seen.add(number)
            out.update(zip(ids, numbers))
    except VaultError as e:
        e.taken = dict(out)
        raise
    return out
