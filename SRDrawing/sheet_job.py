"""Hand the drawing to a background process so Fusion stays free.

Fusion calls one_step once per turn: first the body list, then mesh chunks.
Each step has to finish in under 5 seconds. This module never sleeps and
never polls. When the read is done, spawn_background starts another process
and returns at once. That process builds the sheet and opens the editor.
"""
import os
import shutil
import subprocess
import sys

STEP_LIMIT_S = 5.0
MESH_BUDGET_S = 3.0


def fresh_state():
    """The read has not started."""
    return {'phase': 'list', 'start': 0}


def one_step(state, out_dir, reader, budget=MESH_BUDGET_S):
    """Run the next read step. Returns (new state, result).

    `reader` is fusion_read, or a stand-in with list_step and mesh_step.
    The new phase is 'mesh' after the list, and 'ready' when meshing is done.
    """
    if budget >= STEP_LIMIT_S:
        raise ValueError('a Fusion step must stay under %s seconds' % STEP_LIMIT_S)
    os.makedirs(out_dir, exist_ok=True)
    phase = state.get('phase')
    if phase == 'list':
        result = dict(reader.list_step(out_dir))
        result['step'] = 'list'
        nxt = {'phase': 'mesh', 'start': 0}
    elif phase == 'mesh':
        result = dict(reader.mesh_step(out_dir, state.get('start') or 0, budget=budget))
        result['step'] = 'mesh'
        nxt = {'phase': 'ready' if result.get('done') else 'mesh', 'start': result.get('next') or 0}
    else:
        raise ValueError('the read is already finished')
    seconds = float(result.get('seconds') or 0)
    if seconds >= STEP_LIMIT_S:
        raise RuntimeError('read step took %.2f s; the limit is %s s' % (seconds, STEP_LIMIT_S))
    result['phase'] = nxt['phase']
    return nxt, result


PYTHON_ENV = 'SRDRAWING_PYTHON'
NO_PYTHON = ('No Python was found to build the sheet. Set %s to a python.exe (Fusion has one in its '
             '"Python" folder next to Fusion360.exe).' % PYTHON_ENV)


def _is_python(path):
    """A python.exe / pythonw.exe / python3 file name, never Fusion360.exe."""
    name = os.path.basename(path or '').lower()
    return name.startswith('python') and 'fusion' not in name


def find_python(executable=None, env=None, isfile=os.path.isfile, which=shutil.which):
    """The Python that builds the sheet and runs the editor, outside Fusion.

    Inside Fusion sys.executable is Fusion360.exe; starting that with a .py file makes Fusion try to upload the
    script. So: SRDRAWING_PYTHON, then sys.executable only when it is a Python, then Fusion's own Python folder
    next to it, then python on PATH. Raises RuntimeError with NO_PYTHON when none is found."""
    executable = sys.executable if executable is None else executable
    env = os.environ if env is None else env
    configured = env.get(PYTHON_ENV, '')
    if configured and isfile(configured):
        return configured
    if _is_python(executable) and isfile(executable):
        return executable
    here = os.path.dirname(executable or '')
    for name in ('python.exe', 'pythonw.exe', 'python3', 'python'):
        path = os.path.join(here, 'Python', name)
        if isfile(path):
            return path
    for name in ('python', 'python3'):
        path = which(name)
        if path and _is_python(path):
            return path
    raise RuntimeError(NO_PYTHON)


def popen_quiet(argv, popen=None):
    """Start argv without a console window on Windows. Does not wait."""
    popen = popen or subprocess.Popen
    if os.name == 'nt' and popen is subprocess.Popen:
        return popen(argv, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000))
    return popen(argv)


def background_command(out_dir, python=None):
    """The command line that builds the sheet. Fusion must not wait on it."""
    python = python or find_python()
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'generate_sheet.py')
    return [python, script, out_dir]


def spawn_background(out_dir, python=None, popen=None):
    """Start the sheet process and return it. Does not wait."""
    return popen_quiet(background_command(out_dir, python), popen)
