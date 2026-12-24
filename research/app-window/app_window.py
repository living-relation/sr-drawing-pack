"""Trial: open the drawing editor in SR Drawing's own window, with no browser (README.md).

    python app_window.py setup              download the window engine once and check it
    python app_window.py open ADDRESS       show an editor page (http://127.0.0.1:<port>/) in its own window

The engine is Electron's published build, pinned by version and sha256, kept in %LOCALAPPDATA%\\SRDrawing\\window-<version>.
Standard library only, as SR Drawing's own Python set-up (ADR-092)."""
import hashlib
import os
import shutil
import struct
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
    brand(os.path.join(coming, EXE), os.path.join(HERE, 'icon.ico'))
    os.rename(coming, folder)
    return exe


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
        raise SystemExit('Windows would not set the program name and icon (error %d).' % ctypes.get_last_error())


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
