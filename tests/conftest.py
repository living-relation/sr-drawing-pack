import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDIN = os.path.join(ROOT, 'SRDrawing')
if ADDIN not in sys.path:
    sys.path.insert(0, ADDIN)

# The bundled add-ins (ADR-138) keep their own test folders under tests/addins/. Each has its own fake_fusion and
# test_panels modules, so tools/check.py runs each folder in its own pytest process; the main run skips them.
collect_ignore = ['addins']


@pytest.fixture(autouse=True)
def _own_settings_folder(monkeypatch, tmp_path_factory):
    """No test reads or writes this PC's own SR Drawing settings (ADR-162): a fake vault's part type list once landed in
    the engineer's settings folder and showed up in the real Save to vault window."""
    monkeypatch.setenv('APPDATA', str(tmp_path_factory.mktemp('appdata')))


@pytest.fixture(autouse=True)
def _no_windows(monkeypatch):
    """No test opens a window of SR Drawing or a page in this PC's own browser, or downloads the window engine (ADR-276)."""
    import window_engine
    from drawing_editor import window
    monkeypatch.setattr(window, '_popen', lambda argv: None)
    monkeypatch.setattr(window, '_webopen', lambda url: True)
    monkeypatch.setattr(window, 'find_chrome', lambda *a, **k: 'chrome.exe')
    monkeypatch.setattr(window_engine, 'home', lambda env=None: None)
