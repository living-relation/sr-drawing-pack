"""The folders of what was opened from the vault view only (ADR-303, ADR-338): copies to look at, in this PC's temp folder. They go when
the editor closes; what a crash left there goes when an editor starts next."""
import glob
import os
import shutil
import tempfile
import time

PREFIXES = ('sr-drawing-view-', 'sr-drawing-compare-')
HELD = 'open-in-the-editor'     # held open while an editor uses the folder: Windows deletes no open file
UNMARKED_S = 24 * 3600          # a folder without that file (being made now, or from before it existed) goes when it is this old

_held = {}                      # {folder: its open file}


def new():
    folder = tempfile.mkdtemp(prefix=PREFIXES[0])
    _held[folder] = open(os.path.join(folder, HELD), 'w')
    return folder


def drop(folder):
    held = _held.pop(folder, None)
    if held:
        held.close()
    shutil.rmtree(folder, ignore_errors=True)


def sweep(remove=os.remove, now=time.time):
    """Delete the folders no editor uses any more. Only right on Windows, where an open file refuses to go."""
    for prefix in PREFIXES:
        for folder in glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), prefix + '*')):
            mark = os.path.join(folder, HELD)
            try:
                if os.path.isfile(mark):
                    remove(mark)
                elif now() - os.path.getmtime(folder) < UNMARKED_S:
                    continue
            except OSError:
                continue            # another editor shows it
            shutil.rmtree(folder, ignore_errors=True)
