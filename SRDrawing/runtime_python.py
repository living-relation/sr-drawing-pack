"""SR Drawing's own Python, set up once per Windows user the first time it is needed (ADR-092).

The sheet build, the drawing editor and the AP242 copy run outside Fusion and need OpenCascade (OCP) and VTK, which
Fusion's own Python does not have. So SR Drawing sets up a Python of its own for each user, with no admin rights,
from pinned parts only (the engine of the editor's own window is the other part: window_engine.py):

    %LOCALAPPDATA%\\SRDrawing\\python\\
        uv-<UV_VERSION>\\uv.exe   the installer, downloaded once from its GitHub release and checked by sha256
        cpython\\                 the Python uv downloads (PYTHON_VERSION)
        cache\\                   uv's download cache
        env-<spec>\\              the environment with the packages in runtime-requirements.txt (exact versions and
                                 hashes); <spec> changes when a pin changes, so an update sets up a new one
        ready.json               written last, after an import check passed: names the environment's python.exe
        setup.log                what the last setup did
        setup.lock               while a setup runs; failed.txt after one failed (the reason)

SRDRAWING_PYTHON, set to a python.exe, is an optional override: SR Drawing then uses that Python and sets up
nothing. Standard library only: this runs inside Fusion and in Fusion's own Python.

    python runtime_python.py setup [--then SCRIPT ARG ...]
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

PYTHON_ENV = 'SRDRAWING_PYTHON'
UV_VERSION = '0.12.22'
UV_ASSET = 'uv-x86_64-pc-windows-msvc.zip'
UV_URL = 'https://github.com/astral-sh/uv/releases/download/%s/%s' % (UV_VERSION, UV_ASSET)
UV_SHA256 = 'ea1397797a0ca15f63516dd0f49c2dde9776db9be5861cab152ebe8ad199894d'
PYTHON_VERSION = '3.13.16'
_HERE = os.path.dirname(os.path.abspath(__file__))
REQUIREMENTS = os.path.join(_HERE, 'runtime-requirements.txt')
IMPORT_CHECK = 'import OCP.STEPCAFControl, OCP.XCAFApp, vtk, numpy'
LOCK_STALE_S = 3600.0
WAIT_STEP_S = 5.0
SHOWN_HOME = '%LOCALAPPDATA%\\SRDrawing\\python'

READY, SETTING_UP, FAILED, NOT_SET_UP = 'ready', 'setting up', 'failed', 'not set up'


class SetupError(Exception):
    """The Python could not be set up; the message says why."""


def home(env=None):
    """The per-user folder, or None when the user has no LOCALAPPDATA (not Windows)."""
    env = os.environ if env is None else env
    base = env.get('LOCALAPPDATA') or ''
    return os.path.join(base, 'SRDrawing', 'python') if base else None


def spec_id(requirements=REQUIREMENTS):
    """Short hash of every pin (uv, Python, packages). A new pin gives a new environment folder."""
    h = hashlib.sha256()
    h.update(('%s|%s|%s|' % (UV_VERSION, UV_SHA256, PYTHON_VERSION)).encode('ascii'))
    with open(requirements, 'rb') as f:
        h.update(f.read().replace(b'\r\n', b'\n'))
    return h.hexdigest()[:12]


def env_dir(base, spec=None):
    return os.path.join(base, 'env-%s' % (spec or spec_id()))


def env_python(folder):
    if os.name == 'nt':
        return os.path.join(folder, 'Scripts', 'python.exe')
    return os.path.join(folder, 'bin', 'python')


def _path(base, name):
    return os.path.join(base, name)


def ready_python(base, isfile=os.path.isfile, spec=None):
    """The environment's python.exe when the last setup finished for today's pins and the file is there; else None.
    Never guesses: a missing, unreadable or older ready.json is 'not ready'."""
    if not base:
        return None
    try:
        with open(_path(base, 'ready.json'), encoding='utf-8') as f:
            info = json.load(f)
    except (OSError, ValueError):
        return None
    python = info.get('python') if isinstance(info, dict) else None
    if not python or info.get('spec') != (spec or spec_id()) or not isfile(python):
        return None
    return python


def _lock_age(base, now=None):
    try:
        return (now or time.time()) - os.path.getmtime(_path(base, 'setup.lock'))
    except OSError:
        return None


def state(base, now=None):
    """(READY / SETTING_UP / FAILED / NOT_SET_UP, reason). The reason is only set for FAILED."""
    if not base:
        return NOT_SET_UP, ''
    if ready_python(base):
        return READY, ''
    age = _lock_age(base, now)
    if age is not None and age < LOCK_STALE_S:
        return SETTING_UP, ''
    try:
        with open(_path(base, 'failed.txt'), encoding='utf-8') as f:
            return FAILED, f.read().strip()
    except OSError:
        return NOT_SET_UP, ''


def status_message(base, now=None, started=False):
    """What to tell the engineer while the Python is not ready, in plain words. started: a setup was just started
    (its lock may not be there yet)."""
    where = SHOWN_HOME
    st, reason = state(base, now)
    if st == READY:
        return 'SR Drawing\'s own Python is ready.'
    if st == SETTING_UP or started:
        return ('SR Drawing is setting up its own Python for this Windows user (first use on this PC, a few '
                'minutes, one time only; progress in %s\\setup.log).' % where)
    if st == FAILED:
        return ('SR Drawing could not set up its own Python. Check the internet connection (a company network must allow '
                'github.com and pypi.org), then click SR Drawing in Fusion again. Reason: %s. Details: %s\\setup.log.'
                % (reason or 'unknown', where))
    if not base:
        return 'SR Drawing has no per-user folder to set up its own Python in (LOCALAPPDATA is not set).'
    return 'SR Drawing\'s own Python is not set up yet; it is set up the first time it is needed (a few minutes).'


# ---- setting it up ----

def _log(base, text):
    line = '%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), text)
    try:
        with open(_path(base, 'setup.log'), 'a', encoding='utf-8') as f:
            f.write(line)
    except OSError:
        pass


def _download(url, dest, timeout=120):
    import urllib.request
    with urllib.request.urlopen(url, timeout=timeout) as resp, open(dest, 'wb') as out:
        shutil.copyfileobj(resp, out)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def find_uv(base, download=_download, which=shutil.which):
    """uv.exe: the pinned one in the per-user folder, downloaded and checked by sha256 when missing. When the
    download fails or does not match, uv on PATH is used if there is one. Raises SetupError otherwise."""
    folder = _path(base, 'uv-%s' % UV_VERSION)
    exe = os.path.join(folder, 'uv.exe' if os.name == 'nt' else 'uv')
    if os.path.isfile(exe):
        return exe
    why = ''
    if os.name == 'nt':
        os.makedirs(folder, exist_ok=True)
        zpath = os.path.join(folder, UV_ASSET + '.part')
        try:
            download(UV_URL, zpath)
            got = _sha256(zpath)
            if got != UV_SHA256:
                why = 'the uv download did not match its sha256'
            else:
                with zipfile.ZipFile(zpath) as z:
                    member = next((n for n in z.namelist() if os.path.basename(n) == 'uv.exe'), None)
                    if member is None:
                        why = 'the uv download has no uv.exe'
                    else:
                        tmp = exe + '.part'
                        with z.open(member) as src, open(tmp, 'wb') as dst:
                            shutil.copyfileobj(src, dst)
                        os.replace(tmp, exe)
        except Exception as e:  # noqa: BLE001 - any download trouble falls back to uv on PATH
            why = 'uv could not be downloaded (%s)' % e
        finally:
            if os.path.exists(zpath):
                os.remove(zpath)
        if not why:
            return exe
    else:
        why = 'the pinned uv download is for Windows'
    on_path = which('uv')
    if on_path:
        _log(base, '%s; using uv on PATH: %s' % (why, on_path))
        return on_path
    raise SetupError(why + ', and no uv is on PATH')


def uv_env(base, environ=None):
    """uv's settings for the setup: Python and cache inside the per-user folder; only uv's own Pythons."""
    env = dict(os.environ if environ is None else environ)
    env.pop('VIRTUAL_ENV', None)
    env.update({'UV_PYTHON_INSTALL_DIR': _path(base, 'cpython'), 'UV_CACHE_DIR': _path(base, 'cache'),
                'UV_PYTHON_PREFERENCE': 'only-managed', 'UV_PYTHON_DOWNLOADS': 'automatic'})
    return env


def _run(base, label, argv, run, env):
    _log(base, '$ ' + ' '.join(argv))
    out = run(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0)
    text = out.stdout.decode('utf-8', 'replace') if isinstance(out.stdout, bytes) else (out.stdout or '')
    if text.strip():
        _log(base, text.rstrip())
    if out.returncode != 0:
        last = [ln for ln in text.strip().splitlines() if ln.strip()][-1:] or ['exit code %s' % out.returncode]
        raise SetupError('%s failed: %s' % (label, last[0].strip()))
    return text


def _take_lock(base, now=None):
    """True when this process now holds the lock. A lock older than LOCK_STALE_S is taken over."""
    path = _path(base, 'setup.lock')
    for _attempt in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            age = _lock_age(base, now)
            if age is not None and age >= LOCK_STALE_S:
                try:
                    os.remove(path)
                except OSError:
                    return False
                continue
            return False
        with os.fdopen(fd, 'w') as f:
            f.write('%d\n' % os.getpid())
        return True
    return False


def setup(base=None, run=subprocess.run, download=_download, which=shutil.which, sleep=time.sleep,
          requirements=REQUIREMENTS):
    """Set up the per-user Python (or wait for a setup another process is running). Returns its python.exe.
    Raises SetupError, and leaves failed.txt with the reason, when it cannot."""
    base = base or home()
    if not base:
        raise SetupError('LOCALAPPDATA is not set, so there is no per-user folder for SR Drawing\'s Python')
    os.makedirs(base, exist_ok=True)
    spec = spec_id(requirements)
    waited = 0.0
    while not _take_lock(base):
        found = ready_python(base, spec=spec)
        if found:
            return found
        if waited >= LOCK_STALE_S:
            raise SetupError('another setup is still running after %d s' % waited)
        sleep(WAIT_STEP_S)
        waited += WAIT_STEP_S
    try:
        found = ready_python(base, spec=spec)
        if found:
            return found
        _log(base, 'setup %s: Python %s, uv %s' % (spec, PYTHON_VERSION, UV_VERSION))
        uv = find_uv(base, download, which)
        env = uv_env(base)
        folder = env_dir(base, spec)
        python = env_python(folder)
        _run(base, 'making the Python %s environment' % PYTHON_VERSION,
             [uv, 'venv', '--clear', '--python', PYTHON_VERSION, folder], run, env)
        _run(base, 'installing OCP and VTK', [uv, 'pip', 'install', '--python', python, '--require-hashes',
                                              '--only-binary', ':all:', '-r', requirements], run, env)
        _run(base, 'the OCP and VTK import check', [python, '-c', IMPORT_CHECK], run, env)
        tmp = _path(base, 'ready.json.part')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'python': python, 'spec': spec, 'python_version': PYTHON_VERSION, 'uv': UV_VERSION,
                       'made': time.strftime('%Y-%m-%dT%H:%M:%S')}, f, indent=1)
        os.replace(tmp, _path(base, 'ready.json'))
        if os.path.exists(_path(base, 'failed.txt')):
            os.remove(_path(base, 'failed.txt'))
        _log(base, 'ready: %s' % python)
        return python
    except SetupError as e:
        _fail(base, str(e))
        raise
    except Exception as e:  # noqa: BLE001 - any other trouble is reported the same way
        _fail(base, '%s: %s' % (type(e).__name__, e))
        raise SetupError('%s: %s' % (type(e).__name__, e))
    finally:
        try:
            os.remove(_path(base, 'setup.lock'))
        except OSError:
            pass


def _fail(base, reason):
    _log(base, 'FAILED: ' + reason)
    with open(_path(base, 'failed.txt'), 'w', encoding='utf-8') as f:
        f.write(reason + '\n')


def popen_quiet(argv, popen=None, env=None):
    """Start argv without a console window on Windows. Does not wait. env: the new process's environment (default:
    this one's)."""
    popen = popen or subprocess.Popen
    extra = {} if env is None else {'env': env}
    if os.name == 'nt' and popen is subprocess.Popen:
        return popen(argv, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000), **extra)
    return popen(argv, **extra)


def setup_command(base_python, then=None):
    """The command line that sets the Python up and then, when `then` ([script, args...]) is given, runs it."""
    argv = [base_python, os.path.abspath(__file__), 'setup']
    if then:
        argv += ['--then'] + list(then)
    return argv


def start_setup(base_python, base=None, popen=None, then=None):
    """Start the setup in the background when it is needed and not already running. Returns the process, or None
    when nothing was started (ready, or another setup is running and nothing is to run after it)."""
    base = base or home()
    st, _reason = state(base)
    if st == READY or (st == SETTING_UP and not then):
        return None
    return popen_quiet(setup_command(base_python, then), popen)


def main(argv, popen=None, **kw):
    if len(argv) < 2 or argv[1] != 'setup' or (len(argv) > 2 and (argv[2] != '--then' or len(argv) < 4)):
        print('usage: python runtime_python.py setup [--then SCRIPT ARG ...]')
        return 2
    then = argv[3:]
    try:
        python = setup(**kw)
    except SetupError as e:
        print('SR Drawing Python not set up: %s' % e)
        python = None
    if then:
        # The script runs even when the setup failed, so the engineer still gets the editor and its message.
        popen_quiet([python or sys.executable] + then, popen)
        return 0 if python else 1
    return 0 if _window() and python else 1


def _window():
    """The engine of the editor's own window (ADR-276), set up with the Python so the first drawing waits for neither."""
    import window_engine
    try:
        window_engine.setup()
    except Exception as e:  # noqa: BLE001 - its own class of the same name when this file runs as the program
        print('SR Drawing window not set up: %s' % e)
        return False
    return True


if __name__ == '__main__':
    sys.exit(main(sys.argv))
