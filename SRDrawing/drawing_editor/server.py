"""The drawing editor: a local page and the small server behind it. Runs outside Fusion.

    python SRDrawing/drawing_editor/server.py --drawing PRT-0001.srdrawing [--fusion READ_FOLDER] [--open]
    python SRDrawing/drawing_editor/server.py --sample

--drawing  the drawing file to open and save: a .srdrawing (opens without the model) or the engine's
           drawing JSON (see docio.py)
--fusion   the SR Drawing work folder: its exported STEP is the model, used to draw view lines and make new views
--step     a STEP file as the model (XQ exact lines: needs OCP, VTK and numpy)
--sample   the engine's two-sheet sample drawing, to try the editor
--from-vault  start on Open from vault, with nothing open yet; a part number after it is looked up (ADR-303)
--open     open the page in SR Drawing's own window (the add-in passes this; ADR-276, window.py)
--wait-page  the page SR Drawing opened while the drawing was made (ADR-195): it turns into the editor.
--port     default 8770. A busy port is refused; with --open a free port is picked instead.

With --open the server ends by itself once its page is closed (`PageWatch`, ADR-159), so nothing keeps running from
the clone and SR Tools can update itself.

Standard library only; bound to 127.0.0.1. Opened from Fusion by generate_sheet.launch_editor.
The page asks for the sparkCAD sign-in first; only sparkCAD Engineers can edit (ADR-128, drawing_editor/access.py).
"""
import argparse
import hmac
import json
import os
import secrets
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ADDIN = os.path.dirname(_HERE)
if _ADDIN not in sys.path:
    sys.path.insert(0, _ADDIN)

from drawing_editor import filedialog  # noqa: E402
from drawing_editor.access import AccessError  # noqa: E402
from drawing_editor.session import AGENT_READS, READ_ONLY, Session  # noqa: E402

STATIC = {'/': ('index.html', 'text/html; charset=utf-8'), '/index.html': ('index.html', 'text/html; charset=utf-8'),
          '/editor.js': ('editor.js', 'application/javascript; charset=utf-8'),
          '/arrange.js': ('arrange.js', 'application/javascript; charset=utf-8'),
          '/notes.js': ('notes.js', 'application/javascript; charset=utf-8')}
FONTS = os.path.join(_ADDIN, 'sheet2d', 'fonts')
FILE_TYPES = {'pdf': 'application/pdf'}
DEFAULT_PORT = 8770
# Read-only questions the page asks often (hover): the answer only, not the whole sheet again (ADR-131).
QUICK_READS = ('part_at', 'model_opening') + AGENT_READS


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        # On Windows two servers can share a port without an error, and the old one keeps answering.
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        ThreadingHTTPServer.server_bind(self)


class PageWatch(object):
    """Knows whether an editor page is open: each page holds one connection to /api/alive for as long as it is open.

    `over` says when the server may end: no page has been open for a minute (a reload is not a close; ten minutes when
    none ever opened) and the drawing is saved. Changes left unsaved are kept for 12 hours, in case the page is opened again."""
    GRACE_S = 60.0
    FIRST_S = 600.0
    UNSAVED_S = 12 * 3600.0
    UPDATE_S = 600.0
    BEAT_S = 5.0

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._open = 0
        self._closed_at = clock()
        self._seen = False
        self._turn = threading.Condition(self._lock)
        self._replace = False   # the next page that opens takes over from the one that is open
        self.moved = 0          # how often a page took over (ADR-173); the older ones close themselves (ADR-259)
        self.read = 0           # how often the open page was asked to read the drawing anew

    def opened(self):
        """A page is there. Returns the (moved, read) it starts from."""
        with self._lock:
            self._open += 1
            self._seen = True
            if self._replace:
                self._replace = False
                self.moved += 1
                self._turn.notify_all()
            return self.moved, self.read

    def read_again(self):
        """SR Drawing was clicked again: the open page reads the drawing anew."""
        with self._lock:
            self.read += 1
            self._turn.notify_all()

    def replace(self):
        """The open page is in a browser, where it can't be brought to the front: the next one takes over from it."""
        with self._lock:
            self._replace = self._open > 0

    def wait(self, known):
        """Until there is something new for a page that knows `known`, or a beat has passed. Returns (moved, read)."""
        with self._lock:
            self._turn.wait_for(lambda: (self.moved, self.read) != known, self.BEAT_S)
            return self.moved, self.read

    def closed(self):
        with self._lock:
            self._open -= 1
            self._closed_at = self._clock()

    def over(self, unsaved, update_waiting=False):
        """update_waiting: SR Tools has a new version that only waits for this server (ADR-223). Then ten minutes
        without a page are enough; the caller keeps the unsaved changes in a file first."""
        with self._lock:
            wait = self.UNSAVED_S if unsaved else self.GRACE_S if self._seen else self.FIRST_S
            if update_waiting:
                wait = min(wait, self.UPDATE_S)
            return not self._open and self._clock() - self._closed_at >= wait


def _update_waiting():
    try:
        import self_update
        return self_update.waiting()
    except Exception:       # never a reason for the editor to stop working
        return False


def end_when_closed(httpd, session, poll=5.0, sleep=time.sleep, update_waiting=_update_waiting):
    """Stop `httpd` once its page is closed. Never in the middle of a command (a save to the vault, for example).
    When only an SR Tools update makes it end with changes left unsaved, they are kept in a file beside the drawing
    and come back the next time it is opened (ADR-223)."""
    while True:
        sleep(poll)
        if httpd.busy.acquire(blocking=False):
            try:
                if httpd.page.over(session.dirty, update_waiting()):
                    if session.dirty:
                        session.keep_unsaved()
                    httpd.shutdown()
                    return
            finally:
                httpd.busy.release()


def make_server(session, port=DEFAULT_PORT, host='127.0.0.1', token=None):
    """An HTTP server for one session. Raises OSError when the port is taken."""
    lock, page = threading.Lock(), PageWatch()
    httpd = _Server((host, port), _handler(session, lock, page, token))
    httpd.busy, httpd.page = lock, page
    return httpd


def _handler(ses, lock, page, token=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _send(self, code, body, ctype='application/json', extra=None):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path in STATIC:
                name, ctype = STATIC[url.path]
                with open(os.path.join(_HERE, 'static', name), 'rb') as handle:
                    return self._send(200, handle.read(), ctype)
            if url.path.startswith('/font/'):
                name = os.path.basename(url.path)
                font = os.path.join(FONTS, name)
                if name.endswith('.ttf') and os.path.isfile(font):
                    with open(font, 'rb') as handle:
                        return self._send(200, handle.read(), 'font/ttf')
            if url.path == '/api/alive':
                return self._stay()
            if url.path == '/api/scene':
                with lock:
                    try:
                        return self._send(200, ses.scene())
                    except ValueError as exc:
                        return self._send(400, {'error': str(exc)})
            if url.path.startswith('/api/') and url.path != '/api/scene' and not ses.can_view():
                return self._send(403, {'error': 'sign in first'})   # ADR-128
            if url.path == '/api/drawing':
                # Views being drawn (ADR-176). No lock: it answers while a long command runs.
                return self._send(200, {'version': ses.views.version, 'now': ses.views.now,
                                        'rebuild': {'now': ses.rebuild.now, 'count': ses.rebuild.count}})
            if url.path == '/api/model-views':
                # No lock: the Model views panel is drawn in the background (ADR-120); its pictures are read as
                # they are, so the page can show them while a long command runs.
                return self._send(200, ses.panel.pictures())
            if url.path == '/api/explode/copy.glb':
                # The model copy sparkCAD's explode planner runs on in the page (ADR-123). No lock: made in the
                # background and only read here.
                body = ses.explode.copy_bytes()
                if body is None:
                    return self._send(404, {'error': 'the model copy is not ready'})
                return self._send(200, body, 'model/gltf-binary')
            if url.path == '/explode-planner.js':
                from drawing_editor.explode_panel import planner_path
                path = planner_path()
                if path is None:
                    return self._send(404, {'error': 'no explode planner on this PC'})
                with open(path, 'rb') as handle:
                    return self._send(200, handle.read(), 'application/javascript; charset=utf-8')
            if url.path == '/explode-editor.js':
                # The 3D explode window's script (ADR-129): sparkCAD's 3D scene, shipped with the editor.
                from drawing_editor.explode_panel import EDITOR_SHIPPED
                if not os.path.isfile(EDITOR_SHIPPED):
                    return self._send(404, {'error': 'the 3D explode window script is missing from this install'})
                with open(EDITOR_SHIPPED, 'rb') as handle:
                    return self._send(200, handle.read(), 'application/javascript; charset=utf-8')
            if url.path == '/api/file':
                kind = (parse_qs(url.query).get('kind') or [''])[0]
                with lock:
                    path = ses.exports.get(kind)
                if kind in FILE_TYPES and path and os.path.isfile(path):
                    with open(path, 'rb') as handle:
                        disp = 'inline' if kind == 'pdf' else 'attachment'
                        return self._send(200, handle.read(), FILE_TYPES[kind],
                                          {'Content-Disposition': '%s; filename="%s"' % (disp, os.path.basename(path))})
                return self._send(404, {'error': 'nothing exported yet'})
            self._send(404, {'error': 'not found'})

        def _stay(self):
            """Hold the page's connection open; it breaks when the page closes (ADR-159)."""
            known = page.opened()
            try:
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                line = ': open'
                while True:
                    self.wfile.write((line + '\n\n').encode('ascii'))
                    self.wfile.flush()
                    now = page.wait(known)
                    line = 'data: moved' if now[0] != known[0] else 'data: read' if now != known else ': open'
                    known = now
            except OSError:
                pass
            finally:
                page.closed()

        def _new_read(self, body):
            """The SR Drawing button hands over a new Fusion read of the drawing open here (ADR-173). Only the add-in on
            this PC knows the token."""
            if not token or not hmac.compare_digest(str(body.get('token') or ''), token):
                return self._send(403, {'error': 'not allowed'})
            with lock:
                if ses.access is not None:
                    ses.access.resume()     # signed in in Fusion since this editor opened (ADR-212)
                try:
                    taken = ses.new_read(body.get('folder') or '', body.get('drawing') or '')
                    if taken:
                        ses.take_approvals()
                except ValueError as exc:
                    return self._send(400, {'error': str(exc)})
            self._send(200, {'taken': taken})

        def _show(self, body):
            """The SR Drawing button is about to show the page of this drawing (ADR-276)."""
            if not token or not hmac.compare_digest(str(body.get('token') or ''), token):
                return self._send(403, {'error': 'not allowed'})
            if body.get('replace'):
                page.replace()
            page.read_again()
            self._send(200, {})

        def do_POST(self):
            route = urlparse(self.path).path
            if route not in ('/api/command', '/api/browse', '/api/new-read', '/api/show'):
                return self._send(404, {'error': 'not found'})
            n = int(self.headers.get('Content-Length') or 0)
            try:
                body = json.loads(self.rfile.read(n).decode('utf-8') or '{}')
            except ValueError:
                return self._send(400, {'error': 'bad json'})
            if route == '/api/new-read':
                return self._new_read(body)
            if route == '/api/show':
                return self._show(body)
            if route == '/api/browse':
                # Windows' own file window (ADR-162). No lock: it stays open as long as the engineer likes.
                if not ses.can_view():
                    return self._send(403, {'error': 'sign in first'})
                try:
                    return self._send(200, {'path': filedialog.browse(body.get('for'), ses.path)})
                except ValueError as exc:
                    return self._send(400, {'error': str(exc)})
            with lock:
                try:
                    result = ses.command(body.get('command'), body.get('args') or {})
                    if body.get('command') in READ_ONLY or body.get('command') in QUICK_READS:
                        # a hover question (snap_at) changes nothing: no new sheet picture, just the answer
                        scene = {'result': result}
                    else:
                        scene = ses.scene(result)
                except AccessError as exc:
                    # ADR-128: not allowed, or the sign-in is over; the page shows the sign-in card or banner.
                    return self._send(403, dict(ses.scene(), error=str(exc)))
                except ValueError as exc:
                    return self._send(400, {'error': str(exc)})
            self._send(200, scene)

    return Handler


def _model(fusion=None, step=None):
    """The STEP the views are drawn from: --step, or the one the SR Drawing flow exported into the --fusion
    folder. None without one."""
    if step:
        return step
    if fusion:
        from generate_sheet import view_step
        return view_step(fusion)
    return None


def open_editor_page(url):
    """Open the page in SR Drawing's own window (ADR-276)."""
    from drawing_editor import window
    return window.open_page(url)


def open_web_page(url):
    """Open a web page of ours outside the editor (sparkCAD after Save to vault, ADR-170): always a tab in Chrome,
    where the engineer is signed in."""
    from drawing_editor import window
    return window.open_web(url)


def source_of(step):
    """The STEP name and fingerprint a drawing made from it records (ADR-060), or None without a STEP."""
    if not step:
        return None
    from sheet2d.drawingfile import step_fingerprint
    return {'step_name': os.path.basename(step), 'step_sha256': step_fingerprint(step)}


def sign_in_gate():
    """The editor's sign-in gate (ADR-128), with the sign-in this PC remembers, when it does (ADR-212)."""
    from drawing_editor import access
    gate = access.from_settings()
    gate.resume()
    return gate


def blank_session(number, gate=None):
    """An editor with an empty sheet that starts on Open from vault: SR Drawing was clicked with no model of the engineer's
    own open (ADR-303)."""
    from sheet2d.commands import execute
    ses = Session(execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document'], access=gate)
    ses.from_vault = number
    return ses


def session_from_args(args, gate=None):
    if args.from_vault is not None:
        return blank_session(args.from_vault, gate)
    step = _model(args.fusion, args.step)
    from srdp_lifecycle.flow import load_work
    work = load_work(args.fusion) if args.fusion else None
    if args.drawing:
        from drawing_editor import docio
        kept = docio.take_unsaved(args.drawing)     # changes kept when the editor ended for an update (ADR-223)
        opened = kept or docio.open_file(args.drawing)
        ses = Session(opened['document'], path=args.drawing, step=step, source=opened['source'], work=work,
                      access=gate)
        ses.dirty = ses.dirty or bool(kept)
        return ses
    if args.sample or not step:
        from sheet2d.sample import build_sample
        return Session(build_sample(), step=step, out_dir=args.out, access=gate)
    from sheet2d.viewsheet import build_step_sheet
    title = os.path.splitext(os.path.basename(os.path.normpath(args.step or args.fusion)))[0].upper()
    doc, _report = build_step_sheet(step, title)
    return Session(doc, step=step, out_dir=args.out, source=source_of(step), access=gate)


def main(argv=None):
    ap = argparse.ArgumentParser(description='SR drawing editor')
    ap.add_argument('--drawing')
    ap.add_argument('--fusion')
    ap.add_argument('--step')
    ap.add_argument('--sample', action='store_true')
    ap.add_argument('--from-vault', nargs='?', const='', metavar='NUMBER')
    ap.add_argument('--out', help='folder for exports when the drawing has no file yet')
    ap.add_argument('--open', action='store_true')
    ap.add_argument('--wait-page', help='the window that shows this drawing being made; it turns into the editor')
    ap.add_argument('--port', type=int, default=DEFAULT_PORT)
    args = ap.parse_args(argv)
    ses = session_from_args(args, sign_in_gate())
    ses.take_approvals()    # a rev released since the drawing was saved is no draft (ADR-306)
    ses.panel.start()  # the Model views panel fills in the background (ADR-120)
    ses.explode.start()  # and the model copy its exploded views are planned on (ADR-123)
    ses.start_features()  # and the model's holes, for the smart dimension tool (ADR-135)
    token = secrets.token_hex(16)
    try:
        httpd = make_server(ses, args.port, token=token)
    except OSError:
        if not args.open:
            print('Port %d is in use. Close the other editor or pass --port.' % args.port)
            return 1
        httpd = make_server(ses, 0, token=token)
    url = 'http://127.0.0.1:%d/' % httpd.server_address[1]
    print('Drawing editor: %s' % url)
    if os.name == 'nt':
        from srdp_lifecycle import looks
        looks.sweep()                    # what a crashed editor left of files opened view only (ADR-338)
    with httpd.busy:
        ses.views.start(httpd.busy)      # section, exploded and detail views in the background (ADR-176)
        ses.rebuild.lock = httpd.busy    # and Rebuild (ADR-298)
    ses.rebuild.watch(httpd.page.read_again)
    if args.drawing and args.fusion:
        ses._remember(editor={'port': httpd.server_address[1], 'token': token})
    if args.open:
        from waitpage import hand_on
        print('Opened as: %s' % ('the waiting window' if hand_on(args.wait_page, url) else open_editor_page(url)))
        ses.open_web = open_web_page
        threading.Thread(target=end_when_closed, args=(httpd, ses), daemon=True).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        ses.panel.stop()
        ses.explode.stop()
        ses.views.stop()
        ses.rebuild.stop()
        httpd.server_close()
        ses.drop_looks()
    return 0


if __name__ == '__main__':
    sys.exit(main())
