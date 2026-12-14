"""One SR Tools package (ADR-138): SR Drawing switches on the add-ins that ship beside it in the same clone.

Engineers link only the SRDrawing folder in Fusion. When SR Drawing starts, it adds SR Export, SR BOM and SR Fastener
from this clone to Fusion's Scripts and Add-Ins list, sets them to run on startup and runs them, so one install gives
every SR button. An add-in of the same name that Fusion already runs from another folder (an old separate clone) is
left alone, so nothing loads twice; the note says which folder to unlink.
"""
import os

BUNDLED = ('SRExport', 'SRBom', 'SRFastener')


def _same(a, b):
    return os.path.normcase(os.path.abspath(a or '')) == os.path.normcase(os.path.abspath(b or ''))


def _folder(script):
    try:
        return script.folder
    except Exception:
        return ''


def ensure_bundled(scripts, addin_dir, names=BUNDLED):
    """Add, set to run on startup and run each bundled add-in found beside `addin_dir`.

    `scripts` is Fusion's app.scripts. Returns a list of short notes (empty when all is well). Never raises.
    """
    root = os.path.dirname(os.path.abspath(addin_dir))
    notes = []
    for name in names:
        folder = os.path.join(root, name)
        if not os.path.isfile(os.path.join(folder, name + '.manifest')):
            notes.append('%s is missing from this package' % name)
            continue
        try:
            others = [s for s in (scripts.itemsByName(name) or []) if not _same(_folder(s), folder)]
            if any(s.isRunning for s in others):
                notes.append('%s already runs from %s; unlink that one to use the packaged copy'
                             % (name, _folder(next(s for s in others if s.isRunning))))
                continue
            script = scripts.itemByPath(folder) or scripts.addExisting(folder)
            if script is None:
                notes.append('Fusion would not add %s' % name)
                continue
            if not script.isRunOnStartup:
                script.isRunOnStartup = True
            if not script.isRunning:
                script.run(False)
        except Exception as exc:
            notes.append('%s could not start: %s' % (name, exc))
    return notes
