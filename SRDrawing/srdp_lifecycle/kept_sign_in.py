"""The sparkCAD sign-in this PC remembers for its Windows user (ADR-212), so an engineer types the password once.

What is kept is the platform's session (the renewable sign-in the platform hands out at login), never the password.
It is one file in the SR Drawing settings folder, locked with Windows' own per-user protection (DPAPI): only the same
Windows login on the same PC can read it. Fusion and every editor window share this one file. The platform turns the
renewal token over each time it is used, so a renewal is done by one of them at a time (the lock file beside it) and
the others read the result; that is what stops them signing each other out.

A PC that cannot protect the file (no Windows) keeps nothing: the sign-in then lasts until the program closes.
"""
import base64
import contextlib
import json
import os
import sys
import time

FILE_NAME = 'sparkcad-sign-in.bin'
LOCK_STALE_S = 30           # a lock file older than this was left by a program that died; it is taken over
LOCK_WAIT_S = 40            # longer than LOCK_STALE_S, so waiting always ends with the lock
_ENTROPY = b'SR Tools sparkCAD sign-in v1'
_NO_UI = 0x1                # CRYPTPROTECT_UI_FORBIDDEN: never a Windows prompt


_made = []                  # the one protector of this program, made at first use


def windows_protector():
    """(protect, unprotect) on Windows' per-user data protection, bytes in and bytes out; None where there is none.
    Made once: the Windows calls are set up for one data type, and a second set-up would break the first."""
    if sys.platform != 'win32':
        return None
    if not _made:
        _made.append(_make_protector())
    return _made[0]


def _make_protector():
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    args = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
            wintypes.DWORD, ctypes.POINTER(Blob)]
    for fn in (crypt32.CryptProtectData, crypt32.CryptUnprotectData):
        fn.argtypes, fn.restype = args, wintypes.BOOL
    kernel32.LocalFree.argtypes, kernel32.LocalFree.restype = [ctypes.c_void_p], ctypes.c_void_p

    def run(fn, data):
        raw = ctypes.create_string_buffer(data, len(data))
        salt = ctypes.create_string_buffer(_ENTROPY, len(_ENTROPY))
        blob_in = Blob(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_char)))
        blob_salt = Blob(len(_ENTROPY), ctypes.cast(salt, ctypes.POINTER(ctypes.c_char)))
        out = Blob()
        if not fn(ctypes.byref(blob_in), None, ctypes.byref(blob_salt), None, None, _NO_UI, ctypes.byref(out)):
            raise OSError('Windows could not protect or read the kept sign-in')
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))

    return (lambda data: run(crypt32.CryptProtectData, data)), (lambda data: run(crypt32.CryptUnprotectData, data))


class Store(object):
    """The kept sign-in of one vault address in one settings folder. protector: (protect, unprotect), for tests."""

    def __init__(self, folder, vault, protector=None):
        self.path = os.path.join(folder, FILE_NAME)
        self.vault = (vault or '').rstrip('/')
        self.protector = protector if protector is not None else windows_protector()

    def usable(self):
        return self.protector is not None

    def exists(self):
        return self.usable() and os.path.isfile(self.path)

    def load(self):
        """{'access_token', 'refresh_token', 'expires_at', 'email', 'signed_in_at'} or None. A file that cannot be read,
        was made by another Windows login, or belongs to another vault address is no sign-in."""
        if not self.usable():
            return None
        try:
            with open(self.path, 'rb') as f:
                kept = json.loads(self.protector[1](base64.b64decode(f.read())).decode('utf-8'))
            if kept.get('vault') != self.vault or not kept['access_token'] or not kept['refresh_token']:
                return None
            return {'access_token': str(kept['access_token']), 'refresh_token': str(kept['refresh_token']),
                    'expires_at': float(kept['expires_at']), 'email': str(kept.get('email') or ''),
                    'signed_in_at': float(kept.get('signed_in_at') or 0)}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def save(self, session, email, signed_in_at):
        """Keep this session. True when it was written."""
        if not self.usable():
            return False
        kept = {'vault': self.vault, 'access_token': session['access_token'], 'refresh_token': session['refresh_token'],
                'expires_at': session['expires_at'], 'email': email or '', 'signed_in_at': signed_in_at or 0}
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = '%s.%d.tmp' % (self.path, os.getpid())
            with open(tmp, 'wb') as f:
                f.write(base64.b64encode(self.protector[0](json.dumps(kept).encode('utf-8'))))
            os.replace(tmp, self.path)
            return True
        except OSError:
            return False

    def clear(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    @contextlib.contextmanager
    def lock(self, sleep=time.sleep, clock=time.time):
        """One program at a time renews the sign-in. Never waits for ever: a lock left by a program that died is taken."""
        path, mine, end = self.path + '.lock', False, clock() + LOCK_WAIT_S
        while not mine and clock() < end:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                mine = True
            except OSError:
                try:
                    if clock() - os.path.getmtime(path) > LOCK_STALE_S:
                        os.remove(path)
                        continue
                except OSError:
                    pass
                sleep(0.1)
        try:
            yield
        finally:
            if mine:
                try:
                    os.remove(path)
                except OSError:
                    pass
