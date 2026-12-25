"""The drawing editor's one load / save module. Nothing else in the editor reads or writes a drawing file.

Two kinds of file:
- `.srdrawing`, the editable drawing file (ADR-059, lifecycle step 5; docs/engine/srdrawing-schema.md). Read and
  written only through the engine's sheet2d.drawingfile, so the editor and the add-in make the same bytes. It holds
  the view links and every view's 2D lines, so it opens without the STEP, and the STEP fingerprint it came from.
- any other name: the engine's drawing JSON (what sheet2d `save` writes, version 1). It has no view lines:
  `restore_geometry` makes them again from the model when the editor has it.
"""
import json
import os

from sheet2d import drawingfile
from sheet2d.model import DrawingDocument
from sheet2d.project import is_view_name
from sheet2d.viewsheet import view_geometry

from .links import ensure_links, views

SRDRAWING = drawingfile.EXTENSION
NO_SOURCE = {'step_name': None, 'step_sha256': None}


def is_srdrawing(path):
    return path.lower().endswith(SRDRAWING)


def open_file(path):
    """{'document', 'source'} from the file at path. `document` has every view linked; `source` is the STEP
    name and fingerprint the file records (both None when it records none, and always None for plain JSON)."""
    if is_srdrawing(path):
        info = _read_srdrawing(path)
        return {'document': ensure_links(info['document']), 'source': dict(info['source'])}
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    return {'document': ensure_links(DrawingDocument.from_dict(data).to_dict()), 'source': dict(NO_SOURCE)}


def load(path):
    """The drawing dict in the file at path, with every view linked."""
    return open_file(path)['document']


def save(doc, path, source=None):
    """Write the drawing to path; `source` is the STEP name and fingerprint to record (.srdrawing only).
    Written to a temporary file first, so a failed save leaves the old file."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    if is_srdrawing(path):
        _write_srdrawing(doc, path, source)
        return path
    text = json.dumps(DrawingDocument.from_dict(doc).to_dict(), indent=1) + '\n'
    tmp = path + '.saving'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(text)
    os.replace(tmp, path)
    return path


def _read_srdrawing(path):
    """The engine reads the file and registers each view's lines, so the sheet draws without the STEP."""
    return drawingfile.read_drawing_file(path, register=True)


def _write_srdrawing(doc, path, source):
    source = source or NO_SOURCE
    return drawingfile.write_drawing_file(path, doc, step_sha256=source.get('step_sha256'),
                                          step_name=source.get('step_name'), model_sha256=source.get('model_sha256'),
                                          outside=bool(source.get('outside')))


UNSAVED = '.unsaved'       # beside the drawing: changes the editor kept when it ended for an SR Tools update (ADR-223)


def keep_unsaved(doc, path, source=None):
    """Keep changes that were not saved, beside the drawing at `path` (.srdrawing only). The drawing is untouched."""
    if not path or not is_srdrawing(path):
        return None
    _write_srdrawing(doc, path + UNSAVED, source)
    return path + UNSAVED


def take_unsaved(path):
    """{'document', 'source'} of the changes kept for the drawing at `path`, once; None when there are none, or when
    the drawing was saved after they were kept."""
    kept = (path or '') + UNSAVED
    if not path or not os.path.isfile(kept):
        return None
    try:
        fresh = not os.path.isfile(path) or os.path.getmtime(kept) >= os.path.getmtime(path)
        info = _read_srdrawing(kept) if fresh else None
    except Exception:
        info = None
    os.remove(kept)
    return {'document': ensure_links(info['document']), 'source': dict(info['source'])} if info else None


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
            if is_view_name(name) and make_geometry(name, key):
                done.append(el['id'])
    return done
