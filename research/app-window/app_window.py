"""Trial: open the drawing editor in SR Drawing's own window, with no browser (README.md).

    python app_window.py setup              download the window engine once and check it
    python app_window.py open ADDRESS       show an editor page (http://127.0.0.1:<port>/) in its own window

The engine is Electron's published build, pinned by version and sha256, kept in %LOCALAPPDATA%\\SRDrawing\\window-<version>.
Standard library only, as SR Drawing's own Python set-up (ADR-092)."""
import hashlib
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

VERSION = '45.8.2'
URL = 'https://github.com/electron/electron/releases/download/v%s/electron-v%s-win32-x64.zip' % (VERSION, VERSION)
SHA256 = '995589212d0daceb6e37e828dcc565765c343aba9bf2b7acbc4f912c8b1be3b3'
HERE = os.path.dirname(os.path.abspath(__file__))
EXE = 'SR Drawing.exe'


def home():
    return os.path.join(os.environ['LOCALAPPDATA'], 'SRDrawing', 'window-%s' % VERSION)


def setup():
    """The engine's program file, downloaded the first time. Nothing half-done is ever left under the final name."""
    folder = home()
    exe = os.path.join(folder, EXE)
    if os.path.isfile(exe):
        return exe
    coming = folder + '.coming'
    shutil.rmtree(coming, ignore_errors=True)
    os.makedirs(coming)
    archive = os.path.join(coming, 'engine.zip')
    digest = hashlib.sha256()
    with urllib.request.urlopen(URL, timeout=120) as src, open(archive, 'wb') as out:
        for block in iter(lambda: src.read(1 << 20), b''):
            digest.update(block)
            out.write(block)
    if digest.hexdigest() != SHA256:
        shutil.rmtree(coming)
        raise SystemExit('The download is not the file we pinned. Nothing was set up.')
    with zipfile.ZipFile(archive) as z:
        z.extractall(coming)
    os.remove(archive)
    os.rename(os.path.join(coming, 'electron.exe'), os.path.join(coming, EXE))
    os.rename(coming, folder)
    return exe


def open_page(address):
    env = {k: v for k, v in os.environ.items() if k != 'ELECTRON_RUN_AS_NODE'}
    return subprocess.Popen([setup(), HERE, '--url=%s' % address], env=env)


if __name__ == '__main__':
    if sys.argv[1:2] == ['setup']:
        t = time.time()
        print('%s (%.0f s)' % (setup(), time.time() - t))
    elif sys.argv[1:2] == ['open'] and len(sys.argv) == 3:
        open_page(sys.argv[2])
    else:
        raise SystemExit(__doc__)
