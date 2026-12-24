"""Trial on a Windows PC: several drawings, each in SR Drawing's own window (README.md). Run it with SR Drawing's own Python.

    python trial.py [DRAWING.srdrawing ...]     no drawing given: the made-up sample, twice

It works on what it opened in memory and writes PDFs to a temporary folder, never beside the drawing. It prints how long
each window took, opens the first drawing again and says whether its window came to the front, then runs until Enter."""
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ADDIN = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'SRDrawing')
sys.path[:0] = [ADDIN, HERE]

import app_window                                       # noqa: E402
from drawing_editor import docio, window                # noqa: E402
from drawing_editor.server import make_server           # noqa: E402
from drawing_editor.session import Session              # noqa: E402
from sheet2d.sample import build_sample                 # noqa: E402


def serve(path):
    doc = docio.open_file(path)['document'] if path else build_sample()
    httpd = make_server(Session(doc, out_dir=tempfile.mkdtemp(prefix='srd-trial-')), 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, 'http://127.0.0.1:%d/' % httpd.server_address[1]


def pages(httpd):
    return httpd.page._open


def wait_for(test, limit=30.0):
    start = time.monotonic()
    while not test() and time.monotonic() - start < limit:
        time.sleep(0.02)
    return time.monotonic() - start if test() else None


def main(argv):
    app_window.setup()
    made = [serve(path) for path in (argv or [None, None])]
    for httpd, address in made:
        app_window.open_page(address)
        took = wait_for(lambda: pages(httpd) > 0)
        print('%s %s' % (address, 'NOT OPEN after 30 s' if took is None else 'open after %.2f s' % took), flush=True)
        time.sleep(1.5)
    first, address = made[0]
    app_window.open_page(address)
    time.sleep(2)
    mark = first.page.ask_front()
    front = window._Windows()
    u = front._u
    seen = wait_for(lambda: any(mark in title for _h, title in front.titles()), 3)
    handle = next((h for h, title in front.titles() if mark in title), None)
    print('opened again: %d page(s) of it; its window is in front: %s' % (
        pages(first), seen is not None and u.GetForegroundWindow() == handle), flush=True)
    input('Enter ends the trial. ')


if __name__ == '__main__':
    main(sys.argv[1:])
