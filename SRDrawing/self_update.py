"""SR Tools keeps itself up to date on every PC, the same way for every engineer (ADR-159).

When SR Drawing starts with Fusion it starts one small hidden helper outside Fusion and carries on. The helper:
    1. downloads the latest version from this clone's own GitHub address (at once, then once a day while Fusion is open);
    2. waits until Fusion and every Python window running from this clone (the drawing editor) are closed, then downloads
       once more, so a version released while Fusion was open needs one restart, not two;
    3. moves the clone forward (fast-forward only, never a merge), so the next Fusion start loads the new version.
Files never change under a running Fusion. Nothing is installed in Windows (no scheduled task, no service).

It leaves a clone alone that is not on `main` (a developer's branch). When an update keeps failing, `notice` gives the
one message Fusion shows at start: what is wrong and what to do. Standard library only: this runs in Fusion's Python.

    python self_update.py CLONE FUSION_PROCESS_ID
"""
import json
import os
import shutil
import subprocess
import sys
import time

BRANCH = 'main'
GUIDE = 'https://github.com/living-relation/sr-tools/blob/main/docs/engine/install.md'
CHECK_EVERY_S = 24 * 3600.0
POLL_S = 20.0
TELL_AFTER_S = 3 * 24 * 3600.0      # a short network or GitHub outage is never shown
TELL_EVERY_S = 24 * 3600.0
STATE_FILE = 'update.json'
LOCK_FILE = 'update.lock'
WAIT_FILE = 'update.waiting'    # there while a downloaded version waits for the drawing editor to close (ADR-223)
WAIT_STALE_S = 2 * 24 * 3600.0      # a helper that died left it: not believed for ever
_NO_WINDOW = 0x08000000


def state_dir(env=None):
    env = os.environ if env is None else env
    base = env.get('LOCALAPPDATA') or env.get('APPDATA') or os.path.expanduser('~')
    return os.path.join(base, 'SRDrawing')


def load_state(folder=None):
    try:
        with open(os.path.join(folder or state_dir(), STATE_FILE), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(data, folder=None):
    folder = folder or state_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, STATE_FILE)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1)
    os.replace(path + '.tmp', path)


def _quiet(cmd):
    """Run a command with no window and no sign-in pop-up. Returns (exit code, output)."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')
    try:
        done = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                              creationflags=_NO_WINDOW if os.name == 'nt' else 0, timeout=600)
    except FileNotFoundError:
        return 127, '%s was not found on this PC' % cmd[0]
    except subprocess.TimeoutExpired:
        return 124, '%s took too long' % cmd[0]
    return done.returncode, done.stdout.decode('utf-8', 'replace').strip()


def _git(clone, *args):
    return _quiet(['git', '-C', clone] + list(args))


def follows_main(clone):
    return _git(clone, 'rev-parse', '--abbrev-ref', 'HEAD') == (0, BRANCH)


def _note(ok, text, folder, now):
    """Keep the date of the first failure in a row, so `notice` can tell a short outage from a real problem."""
    data = load_state(folder)
    if ok:
        data.pop('problem', None)
        data.pop('since', None)
    else:
        data['problem'] = text.splitlines()[-1][:300] if text else 'unknown reason'
        data.setdefault('since', now)
    save_state(data, folder)
    return ok


def download(clone, folder=None, now=None):
    """Fetch the latest version. The files Fusion uses do not change."""
    code, out = _git(clone, 'fetch', '--quiet', 'origin', '+refs/heads/%s:refs/remotes/origin/%s' % (BRANCH, BRANCH))
    return _note(code == 0, out, folder, time.time() if now is None else now)


def apply(clone, folder=None, now=None):
    """Move the clone to the downloaded version. Fast-forward only: local edits in the way are never overwritten."""
    if not follows_main(clone):
        return False
    code, out = _git(clone, 'merge', '--ff-only', '--quiet', 'origin/' + BRANCH)
    return _note(code == 0, out, folder, time.time() if now is None else now)


def behind(clone):
    """True when a downloaded version is newer than the files in use."""
    code, out = _git(clone, 'rev-list', '--count', 'HEAD..origin/' + BRANCH)
    return code == 0 and out.strip() not in ('', '0')


def set_waiting(on, folder=None, now=None):
    """Tell the drawing editor that an update waits for it (it reads `waiting`). Also keeps since when, for `notice`."""
    folder = folder or state_dir()
    path = os.path.join(folder, WAIT_FILE)
    data = load_state(folder)
    if on:
        os.makedirs(folder, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write('an SR Tools update is waiting for the drawing editor to close\n')
        data.setdefault('waiting_since', time.time() if now is None else now)
    else:
        try:
            os.remove(path)
        except OSError:
            pass
        data.pop('waiting_since', None)
    save_state(data, folder)


def waiting(folder=None, now=None):
    """True while an update waits for the drawing editor to close. The editor asks this (drawing_editor/server.py)."""
    try:
        age = (time.time() if now is None else now) - os.path.getmtime(os.path.join(folder or state_dir(), WAIT_FILE))
    except OSError:
        return False
    return age < WAIT_STALE_S


def in_use(clone, run=_quiet, me=None):
    """True while Fusion, or a Python started from this clone (the editor, a sheet build), is running. When Windows
    does not answer, True: waiting is always safe."""
    script = ("$ErrorActionPreference='Stop'; Get-CimInstance Win32_Process -Filter \"Name='Fusion360.exe' OR "
              "Name LIKE 'python%'\" | ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.Name, $_.CommandLine }; 'END'")
    code, out = run(['powershell', '-NoProfile', '-Command', script])
    lines = out.splitlines()
    if code != 0 or not lines or lines[-1].strip() != 'END':
        return True
    me = str(os.getpid() if me is None else me)
    root = os.path.normcase(os.path.abspath(clone)).replace('\\', '/').rstrip('/').lower() + '/'
    for line in lines[:-1]:
        pid, _, rest = line.partition('|')
        name, _, command = rest.partition('|')
        if name.lower() == 'fusion360.exe':
            return True
        command = command.replace('\\', '/').lower()
        if pid.strip() != me and root in command and 'self_update.py' not in command:
            return True
    return False


def wait_for_exit(pid, seconds):
    """Sleep until process `pid` ends or `seconds` pass, using no processor time. True when it has ended."""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = k.OpenProcess(0x00100000, False, int(pid))     # SYNCHRONIZE
        if not handle:
            return True
        try:
            return k.WaitForSingleObject(handle, int(seconds * 1000)) == 0
        finally:
            k.CloseHandle(handle)
    end = time.time() + seconds
    while time.time() < end:
        try:
            os.kill(int(pid), 0)
        except OSError:
            return True
        time.sleep(0.2)
    return False


def _only_one(folder):
    """An open, locked file while this is the only helper; None when another one is running."""
    os.makedirs(folder, exist_ok=True)
    f = open(os.path.join(folder, LOCK_FILE), 'a+')
    try:
        f.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def helper(clone, pid, folder=None, busy=in_use, wait=wait_for_exit, sleep=time.sleep):
    """The hidden helper: download now and once a day, and again once Fusion (process `pid`) has closed and nothing else
    uses the clone; then apply. Without a network at that point it applies the last download. Returns what it did."""
    folder = folder or state_dir()
    lock = _only_one(folder)
    if lock is None:
        return 'already running'
    try:
        if not follows_main(clone):
            return 'not on main'
        got = download(clone, folder)
        while not wait(pid, CHECK_EVERY_S):
            got = download(clone, folder) or got
        flagged = False
        while True:
            while busy(clone):
                if not flagged and behind(clone):   # the editor ends itself sooner when it knows (ADR-223)
                    set_waiting(True, folder)
                    flagged = True
                sleep(POLL_S)
            got = download(clone, folder) or got
            if not busy(clone):     # Fusion may have been started again during the download
                break
        if not got:
            return 'no download'
        done = apply(clone, folder)
        if done:
            set_waiting(False, folder)
        return 'up to date' if done else 'refused'
    finally:
        lock.close()


def notice(clone, folder=None, now=None):
    """The message for Fusion's start when updates have failed for days, at most once a day; else ''."""
    now = time.time() if now is None else now
    data = load_state(folder)
    if now - data.get('told', 0) < TELL_EVERY_S:
        return ''
    if not data.get('problem') and now - data.get('waiting_since', now) >= TELL_AFTER_S:
        data['told'] = now
        save_state(data, folder)
        return ('An SR Tools update has been waiting since %s for the drawing editor to close, so this PC is on an older '
                'version.\n\nTo get it: save your drawings, close every SR Drawing editor window and Fusion, wait a '
                'minute, then start Fusion again.' % time.strftime('%Y-%m-%d', time.localtime(data['waiting_since'])))
    if not data.get('problem') or now - data.get('since', now) < TELL_AFTER_S:
        return ''
    data['told'] = now
    save_state(data, folder)
    return ('SR Tools has not been able to update itself since %s, so this PC may be on an older version.\n\n'
            'To fix it: close Fusion, then double-click pull.cmd in\n%s\nand start Fusion again.\n\nReason: %s'
            % (time.strftime('%Y-%m-%d', time.localtime(data['since'])), clone, data['problem']))


def install_problem(clone, which=shutil.which):
    """Why this PC can never update itself, however long it waits, and the fix; '' when it can."""
    if not which('git'):
        return ('SR Tools cannot update itself: Git is not installed on this PC.\n\nTo fix it: install Git for Windows '
                'from git-scm.com (keep every default), then restart Fusion.')
    if not os.path.exists(os.path.join(clone, '.git')):
        return ('SR Tools cannot update itself: this copy was downloaded as a zip or copied, not cloned with Git.\n\n'
                'To fix it, follow "Moving from a zip or a copied folder" in the install guide:\n%s\n\nThe copy in use '
                'now:\n%s' % (GUIDE, clone))
    return ''


def _once_a_day(text, folder, now):
    data = load_state(folder)
    if not text or now - data.get('told', 0) < TELL_EVERY_S:
        return ''
    data['told'] = now
    save_state(data, folder)
    return text


def start(addin_dir, popen=None, which=shutil.which):
    """Called when SR Drawing starts. Starts the helper, never waits, and returns the notice to show ('' = none)."""
    from sheet_job import base_python, popen_quiet
    clone = os.path.dirname(os.path.abspath(addin_dir))
    problem = install_problem(clone, which)
    if problem:         # waiting never fixes these, so they are told at once, not after three days (ADR-187)
        return _once_a_day(problem, None, time.time())
    popen_quiet([base_python(), os.path.abspath(__file__), clone, str(os.getpid())], popen)
    return notice(clone)


if __name__ == '__main__':
    helper(sys.argv[1], int(sys.argv[2]))
