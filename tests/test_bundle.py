"""One SR Tools package (ADR-138): SR Drawing adds and runs the add-ins shipped beside it."""
import os

import bundle


class FakeScript:
    def __init__(self, folder, running=False, startup=False):
        self.folder = folder
        self.isRunning = running
        self.isRunOnStartup = startup
        self.runs = 0

    def run(self, wait=False):
        self.runs += 1
        self.isRunning = True
        return True

    def stop(self):
        self.isRunning = False
        return True


class FakeScripts:
    def __init__(self, items=()):
        self.items = list(items)
        self.added = []

    def itemsByName(self, name):
        return [s for s in self.items if os.path.basename(s.folder) == name]

    def itemByPath(self, folder):
        return next((s for s in self.items if s.folder == folder), None)

    def addExisting(self, folder):
        s = FakeScript(folder)
        self.items.append(s)
        self.added.append(folder)
        return s


def _package(tmp_path, names=bundle.BUNDLED):
    root = tmp_path / 'sr-drawing-pack'
    (root / 'SRDrawing').mkdir(parents=True)
    for n in names:
        (root / n).mkdir()
        (root / n / (n + '.manifest')).write_text('{}')
    return root


def test_fresh_install_adds_sets_startup_and_runs_every_bundled_addin(tmp_path):
    root = _package(tmp_path)
    scripts = FakeScripts()
    assert bundle.ensure_bundled(scripts, str(root / 'SRDrawing')) == []
    assert sorted(os.path.basename(f) for f in scripts.added) == sorted(bundle.BUNDLED)
    assert all(s.isRunning and s.isRunOnStartup and s.runs == 1 for s in scripts.items)


def test_already_linked_and_running_is_left_alone(tmp_path):
    root = _package(tmp_path)
    s = FakeScript(str(root / 'SRBom'), running=True, startup=True)
    scripts = FakeScripts([s])
    bundle.ensure_bundled(scripts, str(root / 'SRDrawing'), names=('SRBom',))
    assert s.runs == 0 and scripts.added == []


def test_old_separate_clone_is_stopped_and_switched_off_and_the_packaged_copy_runs(tmp_path):
    root = _package(tmp_path)
    old = FakeScript(str(tmp_path / 'sr-export' / 'SRExport'), running=True, startup=True)
    scripts = FakeScripts([old])
    notes = bundle.ensure_bundled(scripts, str(root / 'SRDrawing'), names=('SRExport',))
    assert notes == []
    assert not old.isRunning and not old.isRunOnStartup
    new = scripts.itemByPath(str(root / 'SRExport'))
    assert new.isRunning and new.isRunOnStartup


def test_missing_folder_is_a_note_not_a_crash(tmp_path):
    root = _package(tmp_path, names=())
    notes = bundle.ensure_bundled(FakeScripts(), str(root / 'SRDrawing'))
    assert len(notes) == len(bundle.BUNDLED)


def test_the_real_package_has_every_bundled_addin():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for n in bundle.BUNDLED:
        assert os.path.isfile(os.path.join(root, n, n + '.manifest')), n
