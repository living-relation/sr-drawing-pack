"""Second half of the clean-server proof (proof.sh): run the unpacked engine's JSON command line with the server
venv. Checks version, that OCP loads with no screen, and a release re-export of a sample drawing.

    <venv>/bin/python -I tools/release/proof_run.py <unpacked engine folder>
"""
import json
import os
import subprocess
import sys
import tempfile

engine = os.path.join(sys.argv[1], 'SRDrawing')
cli = os.path.join(engine, 'engine_cli.py')


def call(req):
    proc = subprocess.run([sys.executable, '-I', cli], input=json.dumps(req), capture_output=True, text=True,
                          timeout=300)
    print('>', json.dumps(req))
    print('<', proc.stdout.strip() or proc.stderr.strip())
    answer = json.loads(proc.stdout)
    if proc.returncode != 0 or not answer.get('ok'):
        raise SystemExit('engine command failed: %s' % (answer.get('error') or proc.stderr))
    return answer


version = call({'command': 'version'})
assert version['ocp'] == '8.0.1.1.0', version
assert not os.environ.get('DISPLAY'), 'the proof must run with no display'
subprocess.run([sys.executable, '-I', '-c', 'from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox; '
                'assert not BRepPrimAPI_MakeBox(1, 2, 3).Shape().IsNull(); print("OCP loads with no screen")'],
               check=True, timeout=300)
work = tempfile.mkdtemp()
sys.path.insert(0, engine)
from sheet2d import drawingfile           # noqa: E402  (the unpacked engine, not this repo)
from sheet2d.sample import build_sample   # noqa: E402
src = os.path.join(work, 'PRT-0042.srdrawing')
drawingfile.write_drawing_file(src, build_sample())
got = call({'command': 'reexport', 'drawing': src, 'out_folder': os.path.join(work, 'out'),
            'title': {'rev': 'A', 'approved': 'DG', 'approved_date': '2026-12-09'}, 'draft': False})
assert open(got['pdf'], 'rb').read(5) == b'%PDF-' and 'dxf' not in got, got
print('PROOF PASSED: engine %s, OCP %s, Python %s' % (version['version'], version['ocp'], sys.version.split()[0]))
