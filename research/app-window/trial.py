"""Trial on a Windows PC: several drawings, each in SR Drawing's own window (README.md). Run it with SR Drawing's own Python.

    python trial.py [DRAWING.srdrawing ...]     no drawing given: the made-up sample, twice

Each drawing gets a server program of its own, as the real editor does, and works on a copy in a temporary folder. It
prints how long each window took, opens the first drawing again and says whether its window came to the front, then runs
until Enter."""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ADDIN = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'SRDrawing')
sys.path[:0] = [ADDIN, HERE]


def serve(path):
    """One drawing's server. Says its address, then answers each line it is sent: 'pages' or 'mark'."""
    from drawing_editor import docio
    from drawing_editor.server import make_server
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    folder = tempfile.mkdtemp(prefix='srd-trial-')
    if path:
        path = shutil.copy(path, folder)
    doc = docio.open_file(path)['document'] if path else build_sample()
    httpd = make_server(Session(doc, path=path or None, out_dir=folder), 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print('http://127.0.0.1:%d/' % httpd.server_address[1], flush=True)
    for line in sys.stdin:
        print(httpd.page._open if line.strip() == 'pages' else httpd.page.ask_front(), flush=True)
    shutil.rmtree(folder, ignore_errors=True)


class Drawing(object):
    def __init__(self, path):
        self._server = subprocess.Popen([sys.executable, os.path.abspath(__file__), '--serve', path or ''], text=True,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.address = self._server.stdout.readline().strip()

    def ask(self, what):
        self._server.stdin.write(what + '\n')
        self._server.stdin.flush()
        return self._server.stdout.readline().strip()

    def end(self):
        self._server.stdin.close()
        self._server.wait(10)


def wait_for(test, limit=30.0):
    start = time.monotonic()
    while not test():
        if time.monotonic() - start > limit:
            return None
        time.sleep(0.02)
    return time.monotonic() - start


def main(argv):
    import app_window
    from drawing_editor import window
    app_window.setup()
    drawings = [Drawing(path) for path in (argv or [None, None])]
    for d in drawings:
        app_window.open_page(d.address)
        took = wait_for(lambda: d.ask('pages') != '0')
        print('%s %s' % (d.address, 'NOT OPEN after 30 s' if took is None else 'open after %.2f s' % took), flush=True)
        time.sleep(1.5)
    app_window.open_page(drawings[0].address)
    time.sleep(1)
    mark, front = drawings[0].ask('mark'), window._Windows()
    wait_for(lambda: any(mark in title for _h, title in front.titles()), 3)
    handle = next((h for h, title in front.titles() if mark in title), None)
    print('opened again: %s page(s) of it; its window is in front: %s' % (
        drawings[0].ask('pages'), handle is not None and front._u.GetForegroundWindow() == handle), flush=True)
    input('Enter ends the trial. ')
    for d in drawings:
        d.end()


if __name__ == '__main__':
    if sys.argv[1:2] == ['--serve']:
        serve(sys.argv[2])
    else:
        main(sys.argv[1:])
