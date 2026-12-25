"""Hand the drawing to a background process so Fusion stays free.

Fusion calls one_step once: the component list. It has to finish in under 5 seconds. This module never sleeps and
never polls. When the read is done, spawn_background starts another process and returns at once. That process
builds the sheet from the exported STEP and opens the editor.
"""
import os
import shutil
import sys

import runtime_python

STEP_LIMIT_S = 5.0


def fresh_state():
    """The read has not started."""
    return {'phase': 'list', 'start': 0}


def one_step(state, out_dir, reader):
    """Run the next read step. Returns (new state, result).

    `reader` is fusion_read, or a stand-in with list_step. The new phase is 'ready' after the list.
    """
    os.makedirs(out_dir, exist_ok=True)
    if state.get('phase') != 'list':
        raise ValueError('the read is already finished')
    result = dict(reader.list_step(out_dir))
    result['step'] = 'list'
    nxt = {'phase': 'ready', 'start': 0}
    seconds = float(result.get('seconds') or 0)
    if seconds >= STEP_LIMIT_S:
        raise RuntimeError('read step took %.2f s; the limit is %s s' % (seconds, STEP_LIMIT_S))
    result['phase'] = nxt['phase']
    return nxt, result


PYTHON_ENV = runtime_python.PYTHON_ENV   # the one setting name: an optional override (ADR-092)
NO_PYTHON = ('No Python was found to build the sheet. Set %s to a python.exe (Fusion has one in its '
             '"Python" folder next to Fusion360.exe).' % PYTHON_ENV)
FIRST_USE = ('SR Drawing is setting up its own Python for this Windows user. This happens once, the first time '
             'it is used on this PC, and takes a few minutes (it downloads Python, OpenCascade and VTK into '
             '%s). Fusion stays free to use; the drawing editor opens by itself when it is done. If the '
             'setup fails, the editor still opens and says why.' % runtime_python.SHOWN_HOME)


WINDOW_FIRST = ('SR Drawing is setting up its own window for this Windows user. This happens once and takes a minute or two (it '
                'downloads about 160 MB). Fusion stays free to use; the drawing opens by itself when it is done.')


def first_use():
    """What to tell the engineer when this click sets something up first, or ''."""
    if needs_setup():
        return FIRST_USE
    import window_engine
    return WINDOW_FIRST if window_engine.home() and not window_engine.ready() and not window_engine.problem() else ''


def _is_python(path):
    """A python.exe / pythonw.exe / python3 file name, never Fusion360.exe."""
    name = os.path.basename(path or '').lower()
    return name.startswith('python') and 'fusion' not in name


def own_python(env=None, isfile=os.path.isfile):
    """The Python with OCP and VTK: SRDRAWING_PYTHON when it is set to a file, else SR Drawing's own per-user
    Python once it is set up (runtime_python). None while neither is there."""
    env = os.environ if env is None else env
    configured = env.get(PYTHON_ENV, '')
    if configured and isfile(configured):
        return configured
    return runtime_python.ready_python(runtime_python.home(env), isfile)


def needs_setup(env=None, isfile=os.path.isfile):
    """True when the sheet build has to set up SR Drawing's own Python first."""
    return own_python(env, isfile) is None


def find_python(executable=None, env=None, isfile=os.path.isfile, which=shutil.which):
    """The Python that builds the sheet and runs the editor, outside Fusion.

    SRDRAWING_PYTHON, then SR Drawing's own per-user Python (ADR-092), then base_python. Raises RuntimeError with
    NO_PYTHON when none is found."""
    found = own_python(env, isfile)
    if found:
        return found
    return base_python(executable, isfile, which)


def base_python(executable=None, isfile=os.path.isfile, which=shutil.which):
    """Any plain Python, to start the setup of SR Drawing's own Python with (standard library only).

    Inside Fusion sys.executable is Fusion360.exe; starting that with a .py file makes Fusion try to upload the
    script. So: sys.executable only when it is a Python, then Fusion's own Python folder next to it, then python on
    PATH. Raises RuntimeError with NO_PYTHON when none is found."""
    executable = sys.executable if executable is None else executable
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


popen_quiet = runtime_python.popen_quiet


def spawn_from_vault(number='', popen=None):
    """Start the editor on its Open from vault window, with no drawing of its own (ADR-303). SR Drawing's own Python is set
    up first when this PC does not have it yet. Does not wait."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'drawing_editor', 'server.py')
    tail = [script, '--open', '--from-vault'] + ([number] if number else [])
    python = own_python()
    return popen_quiet([python] + tail if python else runtime_python.setup_command(base_python(), then=tail), popen)


def background_command(out_dir, python=None, env=None):
    """The command line that builds the sheet. Fusion must not wait on it. While SR Drawing's own Python is not
    set up (and no SRDRAWING_PYTHON is set), the command sets it up first, then builds the sheet with it."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'generate_sheet.py')
    python = python or own_python(env)
    if python:
        return [python, script, out_dir]
    return runtime_python.setup_command(base_python(), then=[script, out_dir])


def spawn_background(out_dir, python=None, popen=None):
    """Start the sheet process and return it. Does not wait. It takes up the sparkCAD sign-in this PC remembers by
    itself (ADR-212)."""
    return popen_quiet(background_command(out_dir, python), popen)
