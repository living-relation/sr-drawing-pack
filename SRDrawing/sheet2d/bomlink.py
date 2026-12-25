"""BOM cells are tied to the part files (ADR-134, Daniel 2026-12-12).

Every BOM cell comes from the model: ITEM, QTY, PART NUMBER, DESCRIPTION and MATERIAL / FINISH can never be typed
on the drawing. The one exception is MFR P/N: it fills from the part (the N4 rule, part_numbers.bom_cells) and an
engineer may type over it. A typed MFR P/N keeps the part's value beside it, so "Reset to linked" brings it back and
a model refresh never loses the typed one.

Row fields used here (all optional, so older drawings open as they are):
  mfr          the MFR P/N shown on the sheet
  mfr_edited   True when an engineer typed it
  mfr_linked   the part's own MFR P/N, kept only while mfr_edited
  name         the component name the row was made from (the stable match key for a refresh)
  review       {'state': 'added' | 'changed', 'fields': [...], 'was': {field: old value}} until the engineer marks the row checked
Removed rows are listed in the drawing property bom_removed until checked.

Pure Python: the sheet engine must load without OCP (bundle test).
"""
import re

# Cells an engineer may type into. Everything else is locked to the part file.
EDITABLE = ('mfr',)
LOCKED = ('item', 'qty', 'pn', 'desc', 'mat', 'shown')
# Cells a model refresh compares (item is the drawing's own order: kept, never re-read).
MODEL_CELLS = ('qty', 'pn', 'desc', 'mfr', 'mat', 'shown')
CELL_WORDS = {'qty': 'QTY', 'pn': 'PART NUMBER', 'desc': 'DESCRIPTION', 'mfr': 'MFR P/N', 'mat': 'MATERIAL / FINISH',
              'shown': 'SHOWN', 'item': 'ITEM'}
LOCK_MESSAGE = ('%s is locked to the part file: change it in the model, then click Rebuild. '
                'Only MFR P/N can be typed on the drawing.')


# What Fusion or a STEP import writes into Part Number by itself: a creation time stamp, a shape word (ADR-174, ADR-195).
_NOT_A_NUMBER = re.compile(r'^(?:\d{4}(?:-\d{2}){5}-\d{3}|solid|compound|compsolid|shell)(?:_\d+)?$'
                           r'|^open cascade step translator\b', re.I)
NO_NUMBER = 'NO PART NUMBER'


def numberless(pn, mfr):
    """THE rule for a blank number (Daniel 2026-12-23, ADR-227): "Every part must have a part number and must be listed
    on bom. No exceptions ... It must have spark part number, or mfr part number at least." True when a part shows
    neither: both empty, or holding only what Fusion fills in by itself. An SR Fastener's hardware number and a
    maker's number an engineer typed on the drawing both count as a number. Every check of a blank number uses this
    It reads the row's two cells as the drawing shows them, so it agrees with `srdp_lifecycle.part_numbers.has_number`
    on the Fusion side (that one reads a component record; `bom_cells` already leaves out what Fusion fills in)."""
    def real(value):
        value = ' '.join(str(value or '').split())
        return bool(value) and not _NOT_A_NUMBER.match(value)
    return not real(pn) and not real(mfr)


def rows_without_number(doc):
    """The BOM rows that show no Spark part number and no maker's number, in item order; hidden parts count too."""
    return [row for row in doc.bom if numberless(row.get('pn'), row.get('mfr'))]


def locked_fields(args):
    """The locked cells a command tries to set (empty when it sets only MFR P/N or row links)."""
    return [f for f in LOCKED if f in args]


def refuse_locked(args):
    bad = locked_fields(args)
    if bad:
        raise ValueError(LOCK_MESSAGE % ', '.join(CELL_WORDS[f] for f in bad))


def linked_mfr(row):
    """The part's own MFR P/N for this row."""
    if row.get('mfr_edited'):
        return row.get('mfr_linked') or ''
    return row.get('mfr') or ''


def set_mfr(row, value):
    """An engineer types MFR P/N. Typing the part's own value back is the same as a reset."""
    value = '' if value is None else str(value).strip()
    linked = linked_mfr(row)
    if value == linked:
        reset_mfr(row)
        return
    if _VAULT_NUMBER.match(value.upper()):
        raise ValueError('%s is a Spark part number. MFR P/N takes the maker\'s own number.' % value)
    row['mfr_linked'] = linked
    row['mfr_edited'] = True
    row['mfr'] = value


def typed_mfr(doc):
    """{the part's own maker's number: the one an engineer typed over it}, for the hand-over record (ADR-307)."""
    return {row['mfr_linked'].strip(): row['mfr'].strip() for row in doc.bom
            if row.get('mfr_edited') and (row.get('mfr_linked') or '').strip() and (row.get('mfr') or '').strip()}


def typed_beside(doc):
    """{the part's own number: the maker's number an engineer typed beside it}, for a part whose model has no maker's
    number, a screw for example (ADR-318)."""
    return {row['pn'].strip(): row['mfr'].strip() for row in doc.bom
            if row.get('mfr_edited') and not (row.get('mfr_linked') or '').strip()
            and (row.get('pn') or '').strip() and (row.get('mfr') or '').strip()}


def reset_mfr(row):
    """Reset to linked: the part's own MFR P/N comes back."""
    row['mfr'] = linked_mfr(row)
    row.pop('mfr_linked', None)
    row.pop('mfr_edited', None)


def _norm(value):
    if isinstance(value, float) and value == int(value):
        return int(value)
    if isinstance(value, str):
        return value.strip()
    return value


# Spark's own number from the vault, an old number of ours it replaces, and words that stand in for a number to come.
_VAULT_NUMBER = re.compile(r'^(?:PRT|SUB|ASY|CBL|WIR)-\d{4,}$')
_OLD_NUMBER = re.compile(r'^[A-Z]{1,5}-\d{2,}[A-Z]?$')
_STAND_IN = re.compile(r'\bTB[DA]\b', re.I)


def model_number(row):
    """The one number that tells this row's part from every other: its part number, else its maker's number, as the model
    gives them (never one typed on the drawing). '' where the model has no real one."""
    for value in (row.get('pn'), linked_mfr(row)):
        value = ' '.join(str(value or '').split())
        if value and not _NOT_A_NUMBER.match(value) and not _STAND_IN.search(value):
            return value
    return ''


def _pairs(old_rows, new_rows):
    """The index of the drawing row each model row belongs to, None for a new one. The number decides (Daniel 2026-12-24,
    ADR-297): the same number is the same part and another number is another part, whatever the names say, since names
    repeat. The name, then the row key, is used only where one of the two has no number yet, or an old number of ours."""
    old_numbers = [model_number(r) for r in old_rows]
    out, used = [None] * len(new_rows), set()

    def name_of(row):
        return (row.get('name') or '').strip()

    def take(test):
        for n, new in enumerate(new_rows):
            if out[n] is None:
                out[n] = next((i for i, old in enumerate(old_rows) if i not in used and test(new, old, old_numbers[i])), None)
                used.add(out[n])

    def same_number(new, old, number):
        return bool(number) and model_number(new).casefold() == number.casefold()

    def may_be(new, old, number):
        now, was = model_number(new), (old.get('pn') or '').strip()
        return not number or not now or bool(_VAULT_NUMBER.match(now) and _OLD_NUMBER.match(was)
                                             and not _VAULT_NUMBER.match(was))

    def same_name(new, old):
        return bool(name_of(new)) and name_of(new) == name_of(old)

    take(lambda new, old, number: same_number(new, old, number) and same_name(new, old))
    take(same_number)
    take(lambda new, old, number: may_be(new, old, number) and same_name(new, old))
    take(lambda new, old, number: may_be(new, old, number) and new.get('key') == old.get('key'))
    return out


def refresh(doc, model_rows):
    """Refresh every locked cell of doc.bom from the model's rows (callouts.rollup_components output).

    Rows keep their key, so balloons keep following them, and their item number unless a removed row leaves a gap
    (then the list is numbered 1..n again). A typed MFR P/N stays with its part; the part's new
    value goes beside it. Another part number is another part, so a new row (_pairs). New rows are added at the end,
    rows whose part left the model are removed with their balloons, and each is flagged for the engineer. Returns a report dict; changes the doc in place.
    """
    old_rows = list(doc.bom)
    model_rows = list(model_rows)
    pairs = _pairs(old_rows, model_rows)
    used = set(pairs)
    out = []
    added, changed = [], []
    for new, i in zip(model_rows, pairs):
        if i is None:
            out.append(('new', new))
            continue
        row = old_rows[i]
        fields, was = [], {}
        for cell in MODEL_CELLS:
            want = _norm(new.get(cell, '' if cell != 'shown' else True))
            if cell == 'mfr':
                if _norm(linked_mfr(row)) != want:
                    fields.append(cell)
                    was[cell] = _norm(linked_mfr(row))
                    if row.get('mfr_edited'):
                        row['mfr_linked'] = want
                        if _norm(row.get('mfr')) == want:
                            reset_mfr(row)
                    else:
                        row['mfr'] = want
                continue
            have = _norm(row.get(cell, '' if cell != 'shown' else True))
            if have != want:
                fields.append(cell)
                was[cell] = have
                row[cell] = want
        for link in ('name', 'names', 'thumbnail', 'component'):
            if new.get(link) and row.get(link) != new.get(link):
                row[link] = new[link]
        if new.get('boxes'):
            row['boxes'] = new['boxes']         # where its parts sit: only while several rows share a description
        else:
            row.pop('boxes', None)
        if new.get('sub'):
            row['sub'] = True
        else:
            row.pop('sub', None)
        if new.get('mat_default'):
            row['mat_default'] = new['mat_default']
        else:
            row.pop('mat_default', None)
        if fields:
            review = row.get('review') or {}
            had = list(review.get('fields') or []) if review.get('state') == 'changed' else []
            if review.get('state') == 'added':
                row['review'] = review
            else:
                row['review'] = {'state': 'changed', 'fields': had + [f for f in fields if f not in had],
                                 'was': dict(was, **(review.get('was') or {}))}     # the value last checked
            changed.append({'key': row.get('key'), 'item': row.get('item'), 'fields': fields})
        out.append(('kept', row))
    keys = {r.get('key') for r in old_rows}
    top = max([r.get('item') or 0 for r in old_rows if isinstance(r.get('item'), (int, float))] or [0])
    rows = []
    for kind, row in out:
        if kind == 'kept':
            rows.append(row)
            continue
        new = dict(row)
        key = new.get('key') or 'bom'
        n = 2
        base = key
        while key in keys:
            key = '%s#%d' % (base, n)
            n += 1
        keys.add(key)
        top += 1
        new['key'] = key
        new['item'] = int(top)
        new['review'] = {'state': 'added', 'fields': []}
        if any(el.get('type') == 'balloon' for sheet in doc.sheets for el in sheet.get('elements') or []):
            new['balloon_new'] = True           # the editor gives it one (drawing_editor.grown)
        rows.append(new)
        added.append({'key': key, 'item': new['item'], 'pn': new.get('pn') or '', 'desc': new.get('desc') or ''})
    removed = []
    gone_keys = set()
    for i, row in enumerate(old_rows):
        if i in used:
            continue
        gone_keys.add(row.get('key'))
        removed.append({'key': row.get('key'), 'item': row.get('item'), 'pn': row.get('pn') or '',
                        'desc': row.get('desc') or '', 'mfr': row.get('mfr') or ''})
    balloons = 0
    if gone_keys:
        for sheet in doc.sheets:
            kept = []
            for el in sheet.get('elements') or []:
                if el.get('type') == 'balloon' and el.get('bom_key') in gone_keys:
                    balloons += 1
                    for rec in removed:
                        if rec['key'] == el.get('bom_key'):
                            rec['balloons'] = rec.get('balloons', 0) + 1
                    continue
                kept.append(el)
            sheet['elements'] = kept
    if removed:
        # Close the gaps the removed rows left (balloons follow keys, so their numbers move with the rows).
        for n, row in enumerate(rows, 1):
            row['item'] = n
        for rec in added:
            rec['item'] = next(r['item'] for r in rows if r.get('key') == rec['key'])
    doc.bom = rows
    if removed:
        doc.properties['bom_removed'] = list(doc.properties.get('bom_removed') or []) + removed
    return {'added': added, 'changed': changed, 'removed': removed, 'balloons_removed': balloons,
            'unchanged': not (added or changed or removed)}


def mark_checked(doc, key=None, removed=None):
    """The engineer has checked a flagged row (key), a removed-row note (its key, `removed`), or all (neither)."""
    hit = 0
    for row in doc.bom:
        if row.get('review') and (key is None and removed is None or row.get('key') == key):
            row.pop('review', None)
            hit += 1
    gone = list(doc.properties.get('bom_removed') or [])
    if removed is not None or (key is None and removed is None):
        left = [r for r in gone if removed is not None and r.get('key') != removed]
        hit += len(gone) - len(left)
        doc.properties['bom_removed'] = left or None
    return hit


def review_list(doc):
    """What the editor shows the engineer to check after a model change, in BOM order."""
    out = []
    for row in doc.bom:
        review = row.get('review')
        if not review:
            continue
        if review.get('state') == 'added':
            text = 'Item %s %s: new in the model. Check it and give it a balloon.' % (row.get('item'), _label(row))
        else:
            text = 'Item %s %s: %s' % (row.get('item'), _label(row),
                                       ', '.join(_change(row, review, f) for f in review.get('fields') or []))
        out.append({'key': row.get('key'), 'state': review.get('state'), 'fields': review.get('fields') or [],
                    'text': text})
    for rec in doc.properties.get('bom_removed') or []:
        n = rec.get('balloons') or 0
        extra = ' Its %d balloon%s went with it.' % (n, '' if n == 1 else 's') if n else ''
        out.append({'key': rec.get('key'), 'state': 'removed', 'fields': [],
                    'text': 'Was item %s, %s: no longer in the model, row removed.%s'
                            % (rec.get('item'), _label(rec), extra)})
    return out


def _change(row, review, field):
    word = CELL_WORDS.get(field, field)
    was = review.get('was') or {}
    if field not in was or field == 'shown':
        return '%s changed' % word
    return '%s %s to %s' % (word, was[field] if was[field] not in (None, '') else '(blank)',
                            (linked_mfr(row) if field == 'mfr' else row.get(field)) or '(blank)')


def _label(row):
    return (row.get('pn') or row.get('desc') or row.get('mfr') or row.get('key') or '').strip()
