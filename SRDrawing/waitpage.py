"""The page an engineer sees while a new drawing is being made (ADR-195): SR Drawing opens the editor's window at once,
shows what it is doing, and the same window turns into the editor when the sheet is ready.

    page = WaitPage(); page.start('ASY-0007', 'HANGER, FUEL'); page.say(BALLOONS); launch_editor(..., page.url)
    page.finish()       # waits until the window went on to the editor

The editor process sends its address to `<url>ready` once it runs. The answer says whether the window is still open; when
the engineer closed it, the editor opens its own. A failure is shown here instead of nothing at all. Standard library only.
"""
import html
import json
import os
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

VIEWS = 'Drawing the views'
BALLOONS = 'Placing dimensions and balloons'
OPENING = 'Opening the editor'
NO_EDITOR = 'The drawing is made, but the editor did not open. Click SR Drawing in Fusion again.'
STEPS = (VIEWS, BALLOONS, OPENING)
BEAT_S = 0.25
FINISH_S = 120.0        # how long the editor may take to start
LINGER_S = 60.0         # how long a failure waits for the window to take it; it stays on screen after that

PAGE = '''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>SR Drawing</title>
<style>
  html, body { margin: 0; height: 100%%; }
  body { font-family: "Segoe UI", system-ui, sans-serif; font-size: 13px; color: #1d2129; background: #e6e8ec;
         display: grid; grid-template-rows: 40px 1fr; }
  header { display: flex; align-items: center; padding: 0 10px; background: #f6f7f9; border-bottom: 1px solid #cdd1d8;
           font-size: 14px; font-weight: 700; }
  main { place-self: center; width: 340px; background: #fff; border: 1px solid #cdd1d8; padding: 24px 28px; }
  h1 { font-size: 16px; margin: 0 0 2px; } p { margin: 0; color: #5a6270; }
  ol { list-style: none; margin: 18px 0; padding: 0; }
  li { display: flex; align-items: center; gap: 10px; height: 28px; color: #5a6270; }
  li i { width: 14px; height: 14px; flex: none; border-radius: 50%%; border: 2px solid #cdd1d8; box-sizing: border-box; }
  li.done i { background: #1f66d1; border-color: #1f66d1; } li.done, li.now { color: #1d2129; }
  li.now { font-weight: 600; } li.now i { border-color: #1f66d1; border-top-color: transparent; animation: t 1s linear infinite; }
  @keyframes t { to { transform: rotate(360deg); } }
  #bad { color: #9a2a12; white-space: pre-wrap; overflow-wrap: anywhere; } [hidden] { display: none !important; }
</style></head><body><header>SR Drawing</header>
<main aria-live="polite"><h1>%(number)s</h1><p>%(title)s</p><ol id="steps"></ol><p id="time"></p>
<p id="bad" role="alert" hidden></p></main>
<script>
var steps = %(steps)s, t0 = Date.now(), over = false;
function show(now) {
  document.getElementById('steps').innerHTML = steps.map(function (s, i) {
    return '<li class="' + (i < now ? 'done' : i === now ? 'now' : '') + '"><i></i>' + s + '</li>';
  }).join('');
}
function tick() {
  var s = Math.round((Date.now() - t0) / 1000);
  document.getElementById('time').textContent = Math.floor(s / 60) + ':' + ('0' + s %% 60).slice(-2);
}
function stop(text) {
  over = true; clearInterval(clock); es.close();
  document.getElementById('steps').hidden = true;
  document.getElementById('bad').textContent = text; document.getElementById('bad').hidden = false;
}
var clock = setInterval(tick, 1000), es = new EventSource('state');
show(0); tick();
es.onmessage = function (e) {
  var s = JSON.parse(e.data);
  if (s.url) { over = true; es.close(); location.replace(s.url); }
  else if (s.bad) stop(s.bad);
  else show(s.step);
};
es.onerror = function () { if (!over) stop('SR Drawing stopped. Click SR Drawing in Fusion again.'); };
</script></body></html>'''


class WaitPage(object):
    def __init__(self, opener=None):
        self._opener = opener
        self._state = {'step': 0}
        self._open = 0
        self._told = False          # the window got the editor's address or the failure
        self._httpd = None
        self.url = None

    def start(self, number='', title=''):
        """Open the window. A PC where that fails still gets its drawing: the editor then opens its own."""
        from drawing_editor import window
        self._body = (PAGE % {'number': html.escape(number or 'New drawing'), 'title': html.escape(title or ''),
                              'steps': json.dumps(STEPS)}).encode('utf-8')
        self._path = '/%s/' % secrets.token_hex(12)
        try:
            self._httpd = ThreadingHTTPServer(('127.0.0.1', 0), self._handler())
        except OSError:
            return
        self.url = 'http://127.0.0.1:%d%s' % (self._httpd.server_address[1], self._path)
        self._httpd.daemon_threads = True
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
        (self._opener or (lambda url: window.open_page(url, window.load_mode())))(self.url)

    def say(self, step):
        self._state = {'step': STEPS.index(step)}

    def fail(self, text):
        """Show why there is no drawing. Stays on screen until the window is closed."""
        if self._httpd is None:
            self.start()
        self._state = {'bad': text}
        self._wait(LINGER_S)

    def finish(self, limit=FINISH_S):
        """Wait until the window went on to the editor, or was closed. An editor that never comes is said there."""
        self._wait(limit)
        if self._httpd is not None and not self._told:
            self._state = {'bad': NO_EDITOR}
            self._wait(LINGER_S)
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()

    def _wait(self, limit):
        end = time.monotonic() + limit
        while self._httpd is not None and not self._told and time.monotonic() < end:
            time.sleep(BEAT_S)
        time.sleep(BEAT_S if self._told else 0)

    def _handler(self):
        page = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _head(self, code, kind, size=None):
                self.send_response(code)
                self.send_header('Content-Type', kind)
                self.send_header('Cache-Control', 'no-store')
                if size is not None:
                    self.send_header('Content-Length', str(size))
                self.end_headers()

            def do_GET(self):
                if self.path == page._path:
                    self._head(200, 'text/html; charset=utf-8', len(page._body))
                    self.wfile.write(page._body)
                elif self.path == page._path + 'state':
                    self._follow()
                else:
                    self._head(404, 'text/plain', 0)

            def _follow(self):
                page._open += 1
                sent, beat = None, 0
                try:
                    self._head(200, 'text/event-stream')
                    while not page._told:
                        state = page._state
                        beat += 1
                        if state != sent:
                            self.wfile.write(('data: %s\n\n' % json.dumps(state)).encode('utf-8'))
                            sent = state
                        elif beat % 4 == 0:
                            self.wfile.write(b': open\n\n')
                        self.wfile.flush()
                        if 'url' in state or 'bad' in state:
                            page._told = True
                            return
                        time.sleep(BEAT_S)
                except OSError:
                    pass
                finally:
                    page._open -= 1

            def do_POST(self):
                size = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(min(size, 4096))
                if self.path != page._path + 'ready':
                    return self._head(404, 'text/plain', 0)
                url = body.decode('utf-8', 'replace')
                if not url.startswith('http://127.0.0.1:'):
                    return self._head(400, 'text/plain', 0)
                taken = page._open > 0
                if taken:
                    page._state = {'url': url}
                else:
                    page._told = True       # closed: nothing left to show
                answer = json.dumps({'taken': taken}).encode('utf-8')
                self._head(200, 'application/json', len(answer))
                self.wfile.write(answer)

        return Handler


def hand_on(wait_url, url, timeout=5.0):
    """The editor tells the waiting window its address. False when nobody waits there any more."""
    if not wait_url or not wait_url.startswith('http://127.0.0.1:'):
        return False
    import urllib.request
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(wait_url + 'ready', data=url.encode('utf-8'), timeout=timeout) as answer:
            return bool(json.loads(answer.read().decode('utf-8')).get('taken'))
    except (OSError, ValueError):
        return False
