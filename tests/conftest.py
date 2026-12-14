import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDIN = os.path.join(ROOT, 'SRDrawing')
if ADDIN not in sys.path:
    sys.path.insert(0, ADDIN)

# The bundled add-ins (ADR-138) keep their own test folders under tests/addins/. Each has its own fake_fusion and
# test_panels modules, so tools/check.py runs each folder in its own pytest process; the main run skips them.
collect_ignore = ['addins']
