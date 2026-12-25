"""The way a drawing editor asks SR Tools in Fusion for something: Rebuild (ADR-298), or to open a vault model (ADR-303).

The editor runs outside Fusion. This add-in listens on one address of this PC only (127.0.0.1) and writes the port and a
secret into fusion.json in the SR Drawing settings folder, where the editors of the same Windows user find them
(drawing_editor/fusion_link.py). Everything that touches Fusion runs in Fusion's main thread: a request waits in a queue, a
custom event wakes the main thread, and `work` answers it there. When Fusion is busy or shows a window, the event does not
come; the request is then taken back, so it never runs late behind the engineer's back.

No adsk import: tests pass stand-ins.
"""
import hmac
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EVENT = 'srDrawingFusionDoor'
ASKS = ('rebuild', 'stamp', 'open_model')      # what Fusion's main thread answers (SRDrawing.py `_asked`)
FILE = 'fusion'                 # <settings>/fusion.json
WAIT_S = 6.0                    # how long the main thread may take to pick a request up
SAVES_KEPT = 200
STANDS_KEPT = 10
LINE = 100                      # callers that may wait while a question in Fusion stops this add-in; Python's own 5 are soon full


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = LINE


class _Ask(object):
    def __init__(self, what, body):
        self.what, self.body = what, body
        self.state = 'waiting'              # waiting, taken, taken back
        self.answer = None
        self.done = threading.Event()


class Door(object):
    """main(what, body) -> (answer dict, a function to run once the answer is out, or None), run in Fusion's main thread.
    fire(): fires the custom event."""

    def __init__(self, main, fire, folder, wait_s=WAIT_S):
        self.main, self.fire, self.folder, self.wait_s = main, fire, folder, wait_s
        self.lock = threading.Lock()
        self.asks = []
        self.rebuild = ''       # the id of the Rebuild that runs, or ran last
        self.stands = {}        # {its id: {'state': reading | asking | done | failed, 'text', 'folder'}}, the last few
        self.saves = {}         # what a design looked like when it was last saved or read: {file id or read folder: its stamp}
        self.httpd = None

    # ---- in any thread ----
    def ask(self, what, body):
        """Give a request to Fusion's main thread and wait for its answer."""
        ask = _Ask(what, body)
        with self.lock:
            self.asks.append(ask)
        self.fire()
        ask.done.wait(self.wait_s)
        with self.lock:
            if ask.state == 'waiting':      # nobody took it: it must not run later
                ask.state = 'taken back'
                return {'busy': True}
        ask.done.wait(self.wait_s)          # being answered right now
        return ask.answer or {'busy': True}

    def tell(self, state, text='', **more):
        """Where the running Rebuild stands. Read by the editor without waiting for Fusion's main thread."""
        stands = dict(self.stands)
        stands[self.rebuild] = dict(more, state=state, text=text)
        self.stands = {k: stands[k] for k in list(stands)[-STANDS_KEPT:]}

    def begin(self, rebuild, text):
        """A Rebuild, or the opening of a model, starts; the editor asks for it by this id."""
        self.rebuild = str(rebuild or '')
        self.tell('reading', text)

    def saved(self, keys, stamp):
        """A design was saved in Fusion, or read by SR Drawing (that can be newer); keys: what an editor may know it by."""
        saves = dict(self.saves)
        for key in keys:
            if key:
                saves.pop(key, None)
                saves[key] = stamp
        for key in list(saves)[:-SAVES_KEPT]:
            del saves[key]
        self.saves = saves

    # ---- in Fusion's main thread ----
    def work(self):
        """Answer what waits. Called by the custom event."""
        while True:
            with self.lock:
                ask = next((a for a in self.asks if a.state == 'waiting'), None)
                self.asks = [a for a in self.asks if a.state == 'waiting' and a is not ask]
                if ask is None:
                    return
                ask.state = 'taken'
            after = None
            try:
                ask.answer, after = self.main(ask.what, ask.body)
            except Exception as e:      # noqa: BLE001 - said in the editor
                ask.answer = {'problem': 'SR Tools in Fusion could not do this (%s: %s).' % (type(e).__name__, e)}
            ask.done.set()
            if after:
                after()

    # ---- the address ----
    def open(self):
        token = secrets.token_hex(16)
        self.httpd = _Server(('127.0.0.1', 0), _handler(self, token))
        threading.Thread(target=self.httpd.serve_forever, name='sr-drawing-door', daemon=True).start()
        os.makedirs(self.folder, exist_ok=True)
        path = os.path.join(self.folder, FILE + '.json')
        tmp = '%s.%d.tmp' % (path, os.getpid())
        with open(tmp, 'w', encoding='utf-8') as handle:
            json.dump({'port': self.httpd.server_address[1], 'token': token}, handle)
        os.replace(tmp, path)

    def close(self):
        httpd, self.httpd = self.httpd, None
        if httpd is None:
            return
        path = os.path.join(self.folder, FILE + '.json')
        try:
            with open(path, encoding='utf-8') as handle:
                mine = json.load(handle).get('port') == httpd.server_address[1]
            if mine:                    # not another Fusion's
                os.remove(path)
        except (OSError, ValueError):
            pass
        httpd.shutdown()
        httpd.server_close()


def _handler(door, token):
    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def log_message(self, fmt, *args):
            return

        def do_POST(self):
            try:
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode('utf-8') or '{}')
            except ValueError:
                return self._send(400, {'problem': 'bad request'})
            if not isinstance(body, dict) or not hmac.compare_digest(str(body.pop('token', '')), token):
                return self._send(403, {'problem': 'not allowed'})
            what = self.path.strip('/')
            if what == 'status':
                return self._send(200, door.stands.get(str(body.get('id') or '')) or {})
            if what == 'saved':
                found = [door.saves[k] for k in (body.get('design_id'), body.get('folder')) if k and k in door.saves]
                return self._send(200, {'stamp': found[0] if found else ''})
            if what in ASKS:
                return self._send(200, door.ask(what, body))
            return self._send(404, {'problem': 'not found'})

        def _send(self, code, body):
            data = json.dumps(body).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler
