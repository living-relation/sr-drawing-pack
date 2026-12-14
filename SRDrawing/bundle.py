"""One SR Tools package (ADR-138): SR Drawing switches on the add-ins that ship beside it in the same clone.

Engineers link only the SRDrawing folder in Fusion. When SR Drawing starts, it adds SR Export, SR BOM and SR Fastener
from this clone to Fusion's Scripts and Add-Ins list, sets them to run on startup and runs them, so one install gives
every SR button. A copy of the same add-in linked from another folder (an old separate clone) is stopped and its run
on startup turned off, so nothing loads twice and the packaged copy is the one that runs. Fusion cannot unlink those
old entries through the API (they stay listed, off).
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
            for other in [s for s in (scripts.itemsByName(name) or []) if not _same(_folder(s), folder)]:
                if other.isRunning:
                    other.stop()
                if other.isRunOnStartup:
                    other.isRunOnStartup = False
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
