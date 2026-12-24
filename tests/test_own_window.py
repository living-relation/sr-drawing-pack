"""ADR-276: a drawing opens in SR Drawing's own window, with no browser. The engine is downloaded once, checked and kept per
Windows user; when it can't be used, the page opens in the browser this once and the editor says why."""
import hashlib
import http.server
import io
import os
import re
import subprocess
import threading
import time
import zipfile

import pytest

import runtime_python as rt
import window_engine as engine
from drawing_editor import window

REAL_HOME, REAL_POPEN, REAL_CHROME = engine.home, window._popen, window.find_chrome     # conftest puts stand-ins there


def _archive(monkeypatch, content=b'program'):
    """A small stand-in for the engine's zip, and how often it was downloaded."""
    data, asked = io.BytesIO(), []
    with zipfile.ZipFile(data, 'w') as z:
        z.writestr('electron.exe', content)
        z.writestr('resources/default_app.asar', b'x')
    monkeypatch.setattr(engine, 'SHA256', hashlib.sha256(data.getvalue()).hexdigest())

    def download(url, dest):
        asked.append(url)
        with open(dest, 'wb') as f:
            f.write(data.getvalue())
    return download, asked


def _setup(base, download):
    return engine.setup(str(base), download=download, sleep=lambda s: None, brand=lambda exe, icon: None)


# ---- the engine ----

def test_the_engine_is_pinned():
    assert re.fullmatch(r'\d+\.\d+\.\d+', engine.VERSION) and re.fullmatch(r'[0-9a-f]{64}', engine.SHA256)
    assert engine.URL.startswith('https://github.com/electron/electron/releases/download/v%s/' % engine.VERSION)
    assert REAL_HOME({'LOCALAPPDATA': 'mine'}) == os.path.join('mine', 'SRDrawing', 'window-engine') and REAL_HOME({}) is None


def test_it_is_downloaded_once_and_an_older_one_goes(tmp_path, monkeypatch):
    download, asked = _archive(monkeypatch)
    (tmp_path / '1.0.0').mkdir()
    (tmp_path / '1.0.0' / engine.EXE).write_bytes(b'old')
    exe = _setup(tmp_path, download)
    assert exe == str(tmp_path / engine.VERSION / engine.EXE) == engine.ready(str(tmp_path)) == _setup(tmp_path, download)
    assert asked == [engine.URL] and sorted(p.name for p in tmp_path.iterdir() if p.is_dir()) == [engine.VERSION]
    app = tmp_path / engine.VERSION / 'resources' / 'app'
    assert (app / 'start.js').is_file() and (app / 'package.json').is_file()


def test_a_download_that_does_not_match_is_never_used(tmp_path, monkeypatch):
    download, _asked = _archive(monkeypatch)
    monkeypatch.setattr(engine, 'SHA256', '0' * 64)
    with pytest.raises(rt.SetupError, match='did not match'):
        _setup(tmp_path, download)
    assert engine.ready(str(tmp_path)) is None and 'did not match' in engine.problem(str(tmp_path))
    download, _asked = _archive(monkeypatch)        # the next try works and the reason goes away
    assert _setup(tmp_path, download) and engine.problem(str(tmp_path)) == ''


class Going(object):
    def __init__(self, ends=None):
        self.ends = ends

    def poll(self):
        return self.ends


def test_a_click_waits_for_the_set_up_but_not_for_ever(tmp_path, monkeypatch):
    base, now = str(tmp_path), [0.0]

    def sleep(s):
        now[0] += s
    with pytest.raises(rt.SetupError, match='still being downloaded'):
        engine.get(base, start=lambda base: Going(), sleep=sleep, clock=lambda: now[0])
    assert engine.WAIT_S <= now[0] < engine.WAIT_S + 1
    engine.failed('no network', base)
    with pytest.raises(rt.SetupError, match='no network'):
        engine.get(base, start=lambda base: Going(1), sleep=sleep, clock=lambda: now[0])
    download, _asked = _archive(monkeypatch)
    assert engine.get(base, start=lambda base: _setup(base, download) and Going(0)) == engine.ready(base)
    assert engine.start_setup('python', base, popen=lambda argv: pytest.fail('it is ready')) is None


def test_the_set_up_starts_in_the_background_with_fusion(tmp_path):
    started = []
    engine.start_setup('fusion-python', str(tmp_path), popen=started.append)
    assert started == [['fusion-python', os.path.abspath(engine.__file__), 'setup']]
    with open(os.path.join(os.path.dirname(engine.__file__), 'SRDrawing.py'), encoding='utf-8') as f:
        assert 'window_engine.start_setup(base_python())' in f.read()


def test_the_setup_file_sets_up_the_python_and_the_window(monkeypatch):
    done = []
    monkeypatch.setattr(rt, 'setup', lambda **kw: done.append('python') or 'python.exe')
    monkeypatch.setattr(engine, 'setup', lambda: done.append('window') or 'window.exe')
    assert rt.main(['x', 'setup']) == 0 and done == ['python', 'window']

    def fail():
        raise rt.SetupError('no network')
    monkeypatch.setattr(engine, 'setup', fail)
    assert rt.main(['x', 'setup']) == 1


def test_the_first_click_says_what_is_being_set_up(tmp_path, monkeypatch):
    import sheet_job
    monkeypatch.setattr(sheet_job, 'needs_setup', lambda: False)
    monkeypatch.setattr(engine, 'home', lambda env=None: str(tmp_path))
    assert 'own window' in sheet_job.first_use()
    engine.failed('no network')
    assert sheet_job.first_use() == ''              # not at every click; the editor says it
    monkeypatch.setattr(sheet_job, 'needs_setup', lambda: True)
    assert sheet_job.first_use() == sheet_job.FIRST_USE


# ---- opening a page ----

def test_a_drawing_opens_in_its_own_window(tmp_path, monkeypatch):
    from drawing_editor import server
    started, url = [], 'http://127.0.0.1:8770/'
    monkeypatch.setattr(engine, 'home', lambda env=None: str(tmp_path))
    monkeypatch.setattr(engine, 'get', lambda: 'SR Drawing.exe')
    monkeypatch.setattr(window, '_popen', started.append)
    engine.failed('no network')
    assert server.open_editor_page(url) == window.OWN and window.note() == ''
    assert started == [['SR Drawing.exe', '--program=' + engine.PROGRAM, '--url=' + url]]
    assert os.path.isfile(os.path.join(engine.PROGRAM, 'main.js'))


@pytest.mark.parametrize('breaks', ['setup', 'start'])
def test_without_the_own_window_a_browser_takes_it_and_the_editor_says_so(tmp_path, monkeypatch, breaks):
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    started = []

    def get():
        if breaks == 'setup':
            raise rt.SetupError('no network.')
        return 'SR Drawing.exe'

    def popen(argv):
        if argv[0] == 'SR Drawing.exe':
            raise OSError('Windows blocked it')
        started.append(argv)
    monkeypatch.setattr(engine, 'home', lambda env=None: str(tmp_path))
    monkeypatch.setattr(engine, 'get', get)
    monkeypatch.setattr(window, '_popen', popen)
    ses = Session(build_sample())
    assert ses.scene()['window_note'] == ''
    assert window.open_page('http://127.0.0.1:9/') == window.BROWSER and started == [['chrome.exe', 'http://127.0.0.1:9/']]
    note = ses.scene()['window_note']
    assert 'your browser was used' in note and ('no network.' if breaks == 'setup' else 'Windows blocked it.') in note
    assert not window.own() and not note.endswith('..')


def test_web_pages_go_to_chrome_never_edge(monkeypatch):
    """The owner, 2026-12-23: "Never use Edge. Use chrome." (ADR-259)"""
    edge = os.path.join('x86', 'Microsoft', 'Edge', 'Application', 'msedge.exe')
    chrome = os.path.join('mine', 'Google', 'Chrome', 'Application', 'chrome.exe')
    env = {'ProgramFiles(x86)': 'x86', 'ProgramFiles': 'pf', 'LOCALAPPDATA': 'mine'}
    asked, opened = [], []
    assert REAL_CHROME(env, lambda p: p in (edge, chrome), lambda n: None) == chrome
    assert REAL_CHROME(env, lambda p: p == edge, lambda n: asked.append(n)) is None
    assert asked and not [name for name in asked if 'edge' in name]
    monkeypatch.setattr(window, '_popen', opened.append)
    monkeypatch.setattr(window, '_webopen', lambda url: opened.append(url) or True)
    assert window.open_web('https://sparkcad.test/') and opened == [['chrome.exe', 'https://sparkcad.test/']]
    monkeypatch.setattr(window, 'find_chrome', lambda: None)
    assert window.open_web('https://sparkcad.test/') and opened[-1] == 'https://sparkcad.test/'


# ---- the real program, only in GitHub's Windows run: nothing is downloaded or pops up on an engineer's PC ----

@pytest.mark.skipif(os.name != 'nt' or not os.environ.get('CI'), reason="only in GitHub's Windows run")
def test_the_real_window_opens_the_page_and_a_second_click_adds_none(tmp_path, monkeypatch):
    seen = []

    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get('User-Agent') or ''))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'<title>PRT-0001 - SR Drawing Editor</title>')

        def log_message(self, *_args):
            return
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Page)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    monkeypatch.setattr(engine, 'home', REAL_HOME)
    exe = engine.setup()
    told = subprocess.run(['powershell', '-NoProfile', '-Command', "(Get-Item '%s').VersionInfo.FileDescription" % exe],
                          capture_output=True, text=True).stdout.strip()
    assert told == 'SR Drawing'
    started = []
    monkeypatch.setattr(window, '_popen', lambda argv: started.append(REAL_POPEN(argv)))
    try:
        url = 'http://127.0.0.1:%d/' % httpd.server_address[1]
        assert window.open_page(url) == window.OWN
        end = time.monotonic() + 60
        while not [p for p, _a in seen if p == '/'] and time.monotonic() < end:
            time.sleep(0.2)
        assert seen and 'Electron/%s' % engine.VERSION in seen[0][1]
        assert window.open_page(url) == window.OWN
        assert started[1].wait(30) == 0 and started[0].poll() is None       # it handed the address over and ended
        assert len([p for p, _a in seen if p == '/']) == 1
    finally:
        for p in started:
            if p.poll() is None:
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True)
        httpd.shutdown()
