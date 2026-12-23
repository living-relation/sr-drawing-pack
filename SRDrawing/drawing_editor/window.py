"""How the drawing editor opens (ADR-076, ADR-259): always in Google Chrome, as a tab (the default) or as an app window
with no address bar (--app). The engineer's choice is kept in %APPDATA%\\SRDrawing\\editor.json and changed from the
editor page. A drawing that is open already has its window brought to the front instead of a second one. A PC without
Chrome opens the page in its default browser, and the editor says so. Standard library only."""
import os
import shutil
import time

MODES = ('tab', 'app')
DEFAULT = 'tab'
LABELS = {'tab': 'Browser tab', 'app': 'App window (no address bar)'}
SETTINGS_NAME = 'editor'
NO_CHROME = 'Chrome is not on this PC, so your default browser was used. Install Google Chrome.'
# Where Chrome installs on Windows: the environment folder it is under.
_CHROME = ('Google', 'Chrome', 'Application', 'chrome.exe')
_FOLDERS = ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA')
_ON_PATH = ('chrome', 'google-chrome', 'google-chrome-stable')
FRONT_S = 2.0           # how long the open page may take to show its mark in the window title


def _settings(folder):
    from sr_fusion_common import settings
    return settings, folder or settings.settings_dir()


def load_mode(folder=None):
    """'tab' or 'app'. A missing or unknown value is the default, 'tab'."""
    settings, folder = _settings(folder)
    mode = settings.load(SETTINGS_NAME, {'window': DEFAULT}, folder).get('window')
    return mode if mode in MODES else DEFAULT


def save_mode(mode, folder=None):
    if mode not in MODES:
        raise ValueError('the editor window must be one of %s' % ', '.join(MODES))
    settings, folder = _settings(folder)
    data = settings.load(SETTINGS_NAME, {'window': DEFAULT}, folder)
    data['window'] = mode
    settings.save(SETTINGS_NAME, data, folder)
    return mode


def find_chrome(env=None, isfile=os.path.isfile, which=shutil.which):
    """The path of Google Chrome, or None. Never another browser."""
    env = os.environ if env is None else env
    for var in _FOLDERS:
        if env.get(var):
            path = os.path.join(env[var], *_CHROME)
            if isfile(path):
                return path
    return next((path for path in map(which, _ON_PATH) if path), None)


def _webopen(url):
    import webbrowser
    return webbrowser.open(url)


def _popen(argv):
    import subprocess
    return subprocess.Popen(argv)


def open_page(url, mode='tab', webopen=None, popen=None, find=None):
    """Open a page in Chrome: a tab in the Chrome window that is open, or an app window of its own. Returns 'tab' or
    'app', or NO_CHROME when the default browser had to take it."""
    chrome = (find or find_chrome)()
    if not chrome:
        (webopen or _webopen)(url)
        return NO_CHROME
    (popen or _popen)([chrome, '--app=%s' % url if mode == 'app' else url])
    return mode


def open_web(url):
    """A web page of ours outside the editor, such as sparkCAD: a tab in Chrome, where the engineer is signed in."""
    return bool(open_page(url))


def bring_forward(mark, wait=FRONT_S, windows=None, sleep=time.sleep):
    """Bring the window whose title carries `mark` to the front. The open page puts it there when asked, so only a page
    that shows in its window is found, not a tab behind another one. False when it was not found or Windows refused."""
    windows = windows or (_Windows() if os.name == 'nt' else None)
    if not mark or windows is None:
        return False
    tries = max(1, int(wait / 0.1))
    for n in range(tries):
        found = next((handle for handle, title in windows.titles() if mark in title), None)
        if found is not None:
            return windows.front(found)
        if n + 1 < tries:
            sleep(0.1)
    return False


class _Windows(object):
    """The few Windows calls bring_forward needs."""
    RESTORE = 9

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._ct, self._wt = ctypes, wintypes
        self._u = ctypes.WinDLL('user32')
        self._u.GetForegroundWindow.restype = wintypes.HWND
        for name in ('IsWindowVisible', 'IsIconic', 'SetForegroundWindow', 'GetWindowTextLengthW'):
            getattr(self._u, name).argtypes = [wintypes.HWND]
        self._u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self._u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]

    def titles(self):
        ct, out = self._ct, []

        def each(handle, _more):
            if self._u.IsWindowVisible(handle):
                size = self._u.GetWindowTextLengthW(handle) + 1
                text = ct.create_unicode_buffer(size)
                self._u.GetWindowTextW(handle, text, size)
                out.append((handle, text.value))
            return True
        kind = ct.WINFUNCTYPE(self._wt.BOOL, self._wt.HWND, self._wt.LPARAM)
        self._u.EnumWindows.argtypes = [kind, self._wt.LPARAM]
        self._u.EnumWindows(kind(each), 0)
        return out

    def front(self, handle):
        if self._u.IsIconic(handle):
            self._u.ShowWindow(handle, self.RESTORE)
        self._u.SetForegroundWindow(handle)
        time.sleep(0.1)
        return self._u.GetForegroundWindow() == handle
