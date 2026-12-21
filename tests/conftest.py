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
