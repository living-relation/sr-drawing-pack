"""The drawing editor's one load / save module. Nothing else in the editor reads or writes a drawing file.

Today the file is the engine's drawing JSON (what sheet2d `save` writes, version 1), with the editor's view
links on each view element (`link`, see links.py). View lines are not in that file: `restore_geometry` makes
them again from the model when the editor has it.

The editable drawing file `.srdrawing` (ADR-059, lifecycle step 5) is defined in
docs/engine/srdrawing-schema.md. When that schema is on main, its reader and writer go in
`_read_srdrawing` / `_write_srdrawing` below (view links included, and the 2D view lines it stores
registered with sheet2d.viewsheet.register_view_geometry), and the rest of the editor stays as it is.
"""
import json
import os

from sheet2d.model import DrawingDocument
from sheet2d.viewsheet import VIEW_NAMES, view_geometry

from .links import ensure_links, views

SRDRAWING = '.srdrawing'
_WAITING = ('the .srdrawing file is defined in docs/engine/srdrawing-schema.md, which is not on main yet; '
            'save as .json for now')


def load(path):
    """The drawing dict in the file at path, with every view linked."""
    if path.lower().endswith(SRDRAWING):
        with open(path, encoding='utf-8') as handle:
            return ensure_links(_read_srdrawing(handle.read()))
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    return ensure_links(DrawingDocument.from_dict(data).to_dict())


def save(doc, path):
    """Write the drawing to path. Written to a temporary file first, so a failed save leaves the old file."""
    if path.lower().endswith(SRDRAWING):
        text = _write_srdrawing(doc)
    else:
        text = json.dumps(DrawingDocument.from_dict(doc).to_dict(), indent=1) + '\n'
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + '.saving'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(text)
    os.replace(tmp, path)
    return path


def _read_srdrawing(text):
    raise NotImplementedError(_WAITING)


def _write_srdrawing(doc):
    raise NotImplementedError(_WAITING)


def restore_geometry(doc, make_geometry):
    """Make the lines again for views whose lines are not loaded. Their `geom` key ends in the view name
    (`asm:front`), as the generator writes it. make_geometry(name, key) registers the lines under key.
    Returns the ids of the views it restored."""
    done = []
    for sheet in doc.get('sheets') or []:
        for el in views(sheet):
            key = el.get('geom')
            if not key or view_geometry(key) is not None:
                continue
            name = key.rsplit(':', 1)[-1]
            if name in VIEW_NAMES and make_geometry(name, key):
                done.append(el['id'])
    return done
