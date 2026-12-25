"""Open from vault, the Fusion model (ADR-303, Daniel 2026-12-24): the engineers' own file, opened in Fusion.

Checked out to the engineer: the newest version of the file, to change and save. Anything else: the version the vault's copy
was read from, marked view only in the lock (vault_lock.py): it may be changed on screen, but no save goes over the file, and
checking it out afterwards does not change that; it is opened from the vault again. Nothing here closes or saves a file.

No adsk import: tests pass stand-ins. Runs in Fusion's main thread.
"""

NO_FILE = ('Fusion cannot find the file of %s. It was moved to a hub you are not in, deleted, or Fusion is offline. Look for it '
           'in Fusion\'s own file panel.')
CHANGED = ('%s is open in Fusion with changes that are not saved. Save it (or use Save As), or close it, then open it from the '
           'vault again.')
CHANGED_LOOK = ('%s is open in Fusion, view only, with changes on screen. They cannot be saved over the file: keep them with Save As, '
                'or close it without saving, then open it from the vault again.')
OTHER = ('%s is open in Fusion at version %d and Fusion did not open version %d beside it. Close it there, then open it from '
         'the vault again.')


def open_model(app, lock, wanted):
    """Open the model `wanted` names (srdp_lifecycle.flow.model_wanted); returns what to tell the engineer. Raises ValueError
    with why it was not opened."""
    number, look = wanted.get('number') or 'The model', wanted.get('view_only') or ''
    data = _safe(lambda: app.data.findFileById(wanted['file']))
    if data is None:
        raise ValueError(NO_FILE % number)
    newest = int(data.latestVersionNumber)
    kept = int(wanted.get('version') or 0)
    version, note = _version(kept, newest, bool(wanted.get('unsaved'))) if look else (newest, '')
    doc = next((d for d in list(app.documents) if _file(d) == (data.id, version)), None)
    if doc is None:
        if version != newest:
            data = next((v for v in list(data.versions) if int(v.versionNumber) == version), None)
        if data is None:
            raise ValueError('Fusion no longer has version %d of %s, the one the vault holds.' % (version, number))
        doc = app.documents.open(data, True)
        if doc is None:
            raise ValueError('Fusion did not open %s.' % number)
        if _file(doc)[1] != version:            # it gave the one that was open already
            raise ValueError(OTHER % (number, _file(doc)[1], version))
    else:
        seen = lock is not None and lock.seen(doc)
        if _safe(lambda: doc.isModified) and (look or seen):       # never lost, and never let into the vault by the back door
            raise ValueError((CHANGED_LOOK if seen else CHANGED) % number)
        doc.activate()
    if lock is not None:
        lock.look_only(doc, number, look)
    elif look:
        raise ValueError('SR Drawing\'s check-out watch is not running, so nothing stops a save over %s. Start Fusion again.'
                         % number)
    if look:
        return ' '.join(t for t in ('%s is open in Fusion, view only: version %d of its file.' % (number, version), note) if t)
    if kept and newest > kept:
        note = 'It is newer than the vault\'s copy, which was read from version %d.' % kept
    return ' '.join(t for t in ('%s is open in Fusion, checked out to you.' % number, note) if t)


def _version(kept, newest, unsaved):
    """(the version of the Fusion file to look at, what to say about it)."""
    if not kept:
        return newest, 'This is the newest version: the vault copy is from before SR Drawing kept the version, so the model may ' \
                       'have changed since.'
    if unsaved and kept < newest:
        return kept + 1, 'The vault copy was read while version %d had changes not saved yet; this is the next version saved.' % kept
    if unsaved:
        return kept, 'The vault copy also has changes that were never saved in Fusion, so the model can differ from it.'
    if kept < newest:
        return kept, 'That is the vault\'s version; the newest in Fusion is version %d.' % newest
    return min(kept, newest), ''


def _file(doc):
    """(Fusion's id of the document's file, its version); ('', 0) before the first save."""
    return _safe(lambda: (doc.dataFile.id, int(doc.dataFile.versionNumber))) or ('', 0)


def _safe(run, default=None):
    try:
        return run()
    except Exception:
        return default
