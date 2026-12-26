"""A saved drawing keeps the words it was saved with (ADR-330, a condition for go-live).

What a sheet prints is made again from the drawing's data each time it is drawn. A newer SR Tools can make other words from the
same data, and a released drawing must not change because SR Tools was updated. So the drawing file also holds what it printed when
it was saved. At opening each of those is put beside what this version makes of the same data. Where they differ the pair is
kept: as long as this version still makes the same, the saved words print. Once the engineer changes that very thing, this version
makes something else, and that prints. Rebuild and Update views take the new words everywhere: they drop `doc.words`.

Two kinds are kept: single texts (a size, the material, the tolerance block, the notes) by `keep`, and the whole of what a table
or a view's automatic sizes draw by `keep_items`."""
from .drawingfile import as_saved

DRAWN = ('bolt_circle', 'flat_item', 'part_dims', 'part_tables', 'weld', 'weld_table', 'weld_key')      # drawn as one: kept as one

ORDER = 'parts list order'      # 'down'; 'up' in a drawing saved before ADR-346, whose list on the title block has its header at the bottom


def keep(doc, key, made):
    """What prints for `key`: the saved words while this version still makes `made` as it did at opening, else `made`."""
    pair = doc.words.get(key)
    out = pair[1] if pair and pair[0] == as_saved(made) else made
    if doc.said is not None:
        doc.said[key] = as_saved(out)
    return out


def _item(row):
    kind = row[0]
    if kind in ('pl', 'tri'):
        return (kind, [tuple(p) for p in row[1]]) + tuple(row[2:])
    return tuple(row)


def keep_items(doc, canvas, el, first, n_sizes, n_ord):
    """`keep` for all that `el` just drew: canvas.items from `first`, with the sizes to pick and the ordinates' lines in it."""
    key = 'el:%s' % el.get('id')
    if el.get('type') not in DRAWN or (key not in doc.words and doc.said is None):
        return
    made = {'items': canvas.items[first:], 'ordinates': [i - first for i in canvas.ordinates[n_ord:]],
            'sizes': [{k: v for k, v in s.items() if k != 'el'} for s in canvas.sizes[n_sizes:]]}
    out = keep(doc, key, made)
    if out is not made:
        canvas.items[first:] = [_item(r) for r in out['items']]
        canvas.ordinates[n_ord:] = [first + i for i in out['ordinates']]
        canvas.sizes[n_sizes:] = [dict(s, el=el) for s in out['sizes']]


def kept_rows(doc, table):
    """A weldment's cut list (`weldment.table`) with `keep` on the cells of each row; None stays None."""
    if table is None:
        return None
    heads, wide, compact, cells = table
    return heads, wide, compact, lambda row: keep(doc, 'cut:%s' % row.get('key'), cells(row))


def printed(document):
    """{key: what prints now} for a drawing dict, for its file."""
    from .model import DrawingDocument
    from .render import render_sheets
    doc = DrawingDocument.from_dict(document)
    if not doc.sheets:
        return {}
    doc.said = {}
    render_sheets(doc)
    return doc.said


def for_file(document):
    """{key: [what printed]} for the drawing file, with a second entry where the same data, rounded as the file keeps it, prints
    otherwise: a last digit that this very version would change by opening the file."""
    exact = printed(document)
    rounded = printed(as_saved({k: v for k, v in document.items() if k != 'words'})) if exact else {}
    out = {key: [was] if rounded.get(key, was) == was else [was, rounded[key]] for key, was in exact.items()}
    for key, (now, was, changed) in (document.get('words') or {}).items():
        if exact.get(key) == was:
            out[key] = [was] if changed else [was, now]
    return out


def differences(document, saved):
    """{key: [what this version makes, what was saved, True when another version saved it]} where the two differ, for a drawing
    just read with its views."""
    if any(el.get('type') == 'bom' for s in document.get('sheets') or [] for el in s.get('elements') or []):
        saved = dict({ORDER: ['up']}, **(saved or {}))
    if not saved:
        return {}
    now = printed(dict(document, words={}))
    return {key: [now[key], was[0], now[key] != was[-1]] for key, was in saved.items() if key in now and now[key] != was[0]}


def older(document):
    """True when some words are those of another version: Rebuild takes the new ones."""
    return any(pair[2] for pair in (document.get('words') or {}).values())
