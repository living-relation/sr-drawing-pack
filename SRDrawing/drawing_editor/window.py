"""How the drawing editor opens (ADR-274): in SR Drawing's own window, one for each drawing, with no browser. The window
program (window_engine.py, own_window/) brings a drawing that is open already to the front. When it can't be set up or
started, the page opens in the browser this once, so the engineer can still work, and the editor says why.

Web pages of ours outside the editor, such as sparkCAD, open in Google Chrome, never in another browser we pick (ADR-259).
Standard library only."""
import os
import shutil

OWN, BROWSER = 'own window', 'browser'
NOTE = ('SR Drawing could not open its own window, so your browser was used. It tries again with the next drawing. '
        'Reason: %s.')
# Where Chrome installs on Windows: the environment folder it is under.
_CHROME = ('Google', 'Chrome', 'Application', 'chrome.exe')
_FOLDERS = ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA')
_ON_PATH = ('chrome', 'google-chrome', 'google-chrome-stable')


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
    env = {k: v for k, v in os.environ.items() if k != 'ELECTRON_RUN_AS_NODE'}
    return subprocess.Popen(argv, env=env)


def _engine():
    """window_engine, or None on the server, whose engine release has no window."""
    try:
        import window_engine
    except ImportError:
        return None
    return window_engine


def own():
    """True when the page of a drawing goes to its own window, where one address never opens twice."""
    engine = _engine()
    return bool(engine and engine.ready() and not engine.problem())


def note():
    """What the editor tells the engineer when its own window could not be used, or ''."""
    engine = _engine()
    why = engine.problem() if engine else ''
    return NOTE % why.rstrip('.') if why else ''


def open_page(url):
    """Show an editor page: its own window, brought forward when it is open. Returns OWN, or BROWSER when that failed."""
    engine = _engine()
    if engine:
        try:
            _popen(engine.command(engine.get(), url))
            engine.worked()
            return OWN
        except Exception as e:      # noqa: BLE001 - a missing window never costs the engineer the drawing
            engine.failed(str(e) or type(e).__name__)
    open_web(url)
    return BROWSER


def open_web(url):
    """A web page of ours outside the editor, such as sparkCAD: a tab in Chrome, where the engineer is signed in; the
    default browser on a PC without Chrome."""
    chrome = find_chrome()
    if chrome:
        _popen([chrome, url])
        return True
    return bool(_webopen(url))
