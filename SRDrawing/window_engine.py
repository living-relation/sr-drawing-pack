"""The engine of SR Drawing's own window, set up once per Windows user (ADR-274).

The drawing editor is a local page. It is shown by Electron's published build, a window program with its own page engine,
so no browser on the PC is used. It is pinned by version and sha256, given our name and icon, and kept in

    %LOCALAPPDATA%\\SRDrawing\\window-engine\\
        <VERSION>\\         the program, "SR Drawing.exe"; it runs own_window/main.js from this clone
        setup.log           what the last set-ups did
        failed.txt          why the last one failed, or why the program did not start; gone once it works

The setup file and every start of Fusion set it up ahead; a click that finds none sets it up then. A new pin gives a new
folder and the older one is removed. Standard library only: this also runs in Fusion's own Python.

    python window_engine.py setup
"""
import os
import shutil
import struct
import sys
import time
import zipfile

import runtime_python as rt
import self_update

VERSION = '45.8.2'
URL = 'https://github.com/electron/electron/releases/download/v%s/electron-v%s-win32-x64.zip' % (VERSION, VERSION)
SHA256 = '995589212d0daceb6e37e828dcc565765c343aba9bf2b7acbc4f912c8b1be3b3'
PROGRAM = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'own_window')
EXE = 'SR Drawing.exe'
WAIT_S = 120.0          # how long a click waits for the set-up before it uses a browser this once


def home(env=None):
    """The per-user folder, or None when the user has no LOCALAPPDATA (not Windows)."""
    base = (os.environ if env is None else env).get('LOCALAPPDATA') or ''
    return os.path.join(base, 'SRDrawing', 'window-engine') if base else None


def ready(base=None):
    """The window program's file, or None while it is not set up. The folder gets its name last, so it is never half-done."""
    base = base or home()
    exe = os.path.join(base, VERSION, EXE) if base else ''
    return exe if exe and os.path.isfile(exe) else None


def problem(base=None):
    """Why the own window could not be used the last time, or ''."""
    base = base or home()
    try:
        with open(os.path.join(base or '', 'failed.txt'), encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return ''


def failed(why, base=None):
    base = base or home()
    if base:
        os.makedirs(base, exist_ok=True)
        rt._fail(base, why)


def worked(base=None):
    base = base or home()
    if base and os.path.exists(os.path.join(base, 'failed.txt')):
        os.remove(os.path.join(base, 'failed.txt'))


def setup(base=None, download=rt._download, sleep=time.sleep, brand=None):
    """Set the engine up, or wait for the set-up that is running. Returns the program's file. Raises rt.SetupError, and
    keeps the reason, when it cannot."""
    base = base or home()
    if not base:
        raise rt.SetupError('LOCALAPPDATA is not set, so there is no per-user folder for SR Drawing\'s window')
    os.makedirs(base, exist_ok=True)
    lock = self_update._only_one(base)      # Windows lets go of it by itself when a set-up is cut off
    while lock is None:
        sleep(1.0)
        lock = self_update._only_one(base)
    try:
        if not ready(base):
            rt._log(base, 'setting up the window engine %s' % VERSION)
            _make(base, download, sleep, brand or globals()['brand'])
            rt._log(base, 'ready')
        worked(base)
        _drop_older(base)
        return ready(base)
    except Exception as e:  # noqa: BLE001 - every trouble is kept and told the same way
        why = str(e) if isinstance(e, rt.SetupError) else '%s: %s' % (type(e).__name__, e)
        failed(why, base)
        raise rt.SetupError(why)
    finally:
        lock.close()


def _make(base, download, sleep, brand):
    coming = os.path.join(base, 'coming')
    shutil.rmtree(coming, ignore_errors=True)
    os.makedirs(coming, exist_ok=True)
    archive = os.path.join(coming, 'engine.zip')
    download(URL, archive)
    if rt._sha256(archive) != SHA256:
        os.remove(archive)
        raise rt.SetupError('the window engine download did not match its sha256')
    with zipfile.ZipFile(archive) as z:
        z.extractall(coming)
    os.remove(archive)
    exe = os.path.join(coming, EXE)
    os.rename(os.path.join(coming, 'electron.exe'), exe)
    app = os.path.join(coming, 'resources', 'app')
    os.makedirs(app)
    for name in ('start.js', 'package.json'):
        shutil.copyfile(os.path.join(PROGRAM, name), os.path.join(app, name))
    brand(exe, os.path.join(PROGRAM, 'icon.ico'))
    for left in range(20, -1, -1):          # a virus scanner may still be reading the new files
        try:
            return os.rename(coming, os.path.join(base, VERSION))
        except PermissionError:
            if not left:
                raise
            sleep(1.0)


def _drop_older(base):
    """Remove engines of earlier versions. Windows does not rename the folder of a running program: that one stays."""
    for name in os.listdir(base):
        folder = os.path.join(base, name)
        if name == VERSION or not os.path.isdir(folder):
            continue
        try:
            if not name.endswith('.old'):
                os.rename(folder, folder + '.old')
                folder += '.old'
            shutil.rmtree(folder)
        except OSError:
            pass


def start_setup(python=None, base=None, popen=None):
    """Start the set-up in the background when it is needed. Returns the process, or None."""
    base = base or home()
    if not base or ready(base):
        return None
    return rt.popen_quiet([python or sys.executable, os.path.abspath(__file__), 'setup'], popen)


def get(base=None, start=start_setup, wait=WAIT_S, sleep=time.sleep, clock=time.monotonic):
    """The window program's file, set up now when it is not there. Raises rt.SetupError with the reason when there is none."""
    base = base or home()
    if not base:
        raise rt.SetupError('SR Drawing\'s own window is for Windows')
    end, going = clock() + wait, start(base=base)
    while not ready(base):
        if going is None or going.poll() is not None:
            if ready(base):
                break
            raise rt.SetupError(problem(base) or 'the window engine was not set up')
        if clock() >= end:
            raise rt.SetupError('it is still being downloaded')
        sleep(0.3)
    return ready(base)


def command(exe, url):
    return [exe, '--program=%s' % PROGRAM, '--url=%s' % url]


def _version_block(key, value=b'', text=False, inside=b''):
    """One block of a Windows version record: its sizes, its name, its value and the blocks inside it, on 4-byte steps."""
    def even(b):
        return b + b'\0' * (-len(b) % 4)
    body = even(b'\0' * 6 + (key + '\0').encode('utf-16-le')) + value
    if inside:
        body = even(body) + inside
    return struct.pack('<HHH', len(body), len(value) // (2 if text else 1), int(text)) + body[6:]


def version_record(name, version):
    """What Windows shows for the program in Task Manager, the taskbar and its Properties."""
    numbers = [int(n) for n in version.split('.')] + [0]
    high, low = numbers[0] << 16 | numbers[1], numbers[2] << 16 | numbers[3]
    fixed = struct.pack('<13I', 0xFEEF04BD, 0x10000, high, low, high, low, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    texts = (('CompanyName', 'Spark Robotic'), ('FileDescription', name), ('FileVersion', version), ('InternalName', name),
             ('LegalCopyright', 'Window engine: Electron, MIT licence'), ('OriginalFilename', EXE), ('ProductName', name),
             ('ProductVersion', version))
    table = b''
    for key, text in texts:
        one = _version_block(key, (text + '\0').encode('utf-16-le'), True)
        table += one + b'\0' * (-len(one) % 4)
    strings = _version_block('StringFileInfo', text=True, inside=_version_block('040904B0', text=True, inside=table))
    var = _version_block('VarFileInfo', text=True, inside=_version_block('Translation', struct.pack('<HH', 0x409, 0x4B0)))
    return _version_block('VS_VERSION_INFO', fixed, inside=strings + b'\0' * (-len(strings) % 4) + var)


def icon_parts(path, first=101):
    """(the icon list, {number: picture}) of an .ico file, as a program keeps them."""
    with open(path, 'rb') as f:
        data = f.read()
    count = struct.unpack_from('<HHH', data)[2]
    group, pictures = struct.pack('<HHH', 0, 1, count), {}
    for n in range(count):
        head, size, at = struct.unpack_from('<8sII', data, 6 + 16 * n)
        group += head + struct.pack('<IH', size, first + n)
        pictures[first + n] = data[at:at + size]
    return group, pictures


def brand(exe, icon):
    """Give the engine's program our name and icon. It is not signed by its publisher, so no signature is broken."""
    import ctypes
    from ctypes import wintypes as w
    k, ptr = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.c_void_p
    k.LoadLibraryExW.argtypes, k.LoadLibraryExW.restype = [w.LPCWSTR, ptr, w.DWORD], ptr
    k.FreeLibrary.argtypes = [ptr]
    each = ctypes.WINFUNCTYPE(w.BOOL, ptr, ptr, ptr, ptr)
    k.EnumResourceNamesW.argtypes = [ptr, ptr, each, ptr]
    k.BeginUpdateResourceW.argtypes, k.BeginUpdateResourceW.restype = [w.LPCWSTR, w.BOOL], ptr
    k.UpdateResourceW.argtypes = [ptr, ptr, ptr, w.WORD, ctypes.c_char_p, w.DWORD]
    k.EndUpdateResourceW.argtypes = [ptr, w.BOOL]
    names = []

    def one(_module, _kind, name, _more):       # a small number is the name itself; anything else points at a text
        names.append(name if name < 0x10000 else ctypes.wstring_at(name))
        return False                            # the first icon is the one Windows shows
    module = k.LoadLibraryExW(exe, None, 0x2)   # read as data only, nothing in it runs
    k.EnumResourceNamesW(module, 14, each(one), None)
    k.FreeLibrary(module)
    group, pictures = icon_parts(icon)
    first = names[0] if names else 1
    text = ctypes.create_unicode_buffer(first) if isinstance(first, str) else None
    record = version_record('SR Drawing', VERSION)
    parts = [(16, 1, record), (14, ctypes.addressof(text) if text else first, group)]
    parts += [(3, number, picture) for number, picture in pictures.items()]
    change = k.BeginUpdateResourceW(exe, False)
    good = bool(change) and all(k.UpdateResourceW(change, kind, name, 0x409, data, len(data)) for kind, name, data in parts)
    if not (change and k.EndUpdateResourceW(change, not good) and good):
        raise rt.SetupError('Windows would not set the program name and icon (error %d).' % ctypes.get_last_error())


if __name__ == '__main__':
    if sys.argv[1:] != ['setup']:
        raise SystemExit('usage: python window_engine.py setup')
    try:
        print('SR Drawing\'s window: %s' % setup())
    except rt.SetupError as err:
        raise SystemExit('SR Drawing\'s window was not set up: %s' % err)
