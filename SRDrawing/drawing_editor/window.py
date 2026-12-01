"""How the drawing editor opens (ADR-076): as a tab in the default browser (the default), or as an app window with
no address bar (Edge or Chrome started with --app). Daniel picks after using both; the choice is kept in
%APPDATA%\\SRDrawing\\editor.json and changed from the editor page. Standard library only."""
import os
import shutil

MODES = ('tab', 'app')
DEFAULT = 'tab'
LABELS = {'tab': 'Browser tab', 'app': 'App window (no address bar)'}
SETTINGS_NAME = 'editor'
NO_APP_BROWSER = 'tab (no Edge or Chrome found for an app window)'
# Where Edge and Chrome install on Windows: (environment folder, path under it).
_BROWSERS = (
    ('ProgramFiles(x86)', ('Microsoft', 'Edge', 'Application', 'msedge.exe')),
    ('ProgramFiles', ('Microsoft', 'Edge', 'Application', 'msedge.exe')),
    ('ProgramFiles', ('Google', 'Chrome', 'Application', 'chrome.exe')),
    ('ProgramFiles(x86)', ('Google', 'Chrome', 'Application', 'chrome.exe')),
    ('LOCALAPPDATA', ('Google', 'Chrome', 'Application', 'chrome.exe')),
)
_ON_PATH = ('msedge', 'microsoft-edge', 'google-chrome', 'chrome', 'chromium', 'chromium-browser')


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


def find_app_browser(env=None, isfile=os.path.isfile, which=shutil.which):
    """Edge or Chrome, the browsers that open an app window (--app), or None."""
    env = os.environ if env is None else env
    for var, parts in _BROWSERS:
        base = env.get(var)
        if base:
            path = os.path.join(base, *parts)
            if isfile(path):
                return path
    for name in _ON_PATH:
        path = which(name)
        if path:
            return path
    return None


def app_command(url, browser):
    """The command line for an app window on url: no address bar, no tabs."""
    return [browser, '--app=%s' % url, '--new-window']


def open_page(url, mode, webopen=None, popen=None, find=None):
    """Open the editor page. Returns how it opened: 'tab', 'app', or NO_APP_BROWSER when an app window was asked
    for and no browser that makes one was found (then it opens as a tab)."""
    if webopen is None:
        import webbrowser
        webopen = webbrowser.open
    if mode == 'app':
        browser = (find or find_app_browser)()
        if browser:
            if popen is None:
                import subprocess
                popen = subprocess.Popen
            popen(app_command(url, browser))
            return 'app'
        webopen(url)
        return NO_APP_BROWSER
    webopen(url)
    return 'tab'
