"""Windows' own Open and Save windows for the editor page (ADR-162, Daniel 2026-12-21: never ask an engineer to type a
file path). A web page cannot learn a file's folder, so the editor's local server shows the window and answers the path.

Standard library only (ctypes, comdlg32). The window belongs to the window in front, which is the browser the
engineer just clicked in, so it opens on top of it.
"""
import os
import sys
import tempfile
import threading

DRAWINGS = (('Drawing (*.srdrawing)', '*.srdrawing'), ('Drawing without view lines (*.json)', '*.json'))
_ONE = threading.Lock()
_BUFFER = 32768
_OFN_OVERWRITEPROMPT, _OFN_HIDEREADONLY, _OFN_NOCHANGEDIR = 0x2, 0x4, 0x8
_OFN_PATHMUSTEXIST, _OFN_FILEMUSTEXIST, _OFN_EXPLORER = 0x800, 0x1000, 0x80000


class BrowseError(ValueError):
    """The window could not be shown; the message says why."""


def filter_text(filters):
    """comdlg32's filter list: label, pattern, label, pattern, each closed by a NUL, and one more at the end."""
    return ''.join('%s\0%s\0' % pair for pair in tuple(filters) + (('All files (*.*)', '*.*'),)) + '\0'


def start_folder(path):
    """The folder of the current file, or None for Windows' own memory of the last folder used. A new drawing sits in
    a temporary work folder, which is no place to browse from."""
    folder = os.path.dirname(os.path.abspath(path)) if path else ''
    if not os.path.isdir(folder):
        return None
    temp = os.path.normcase(os.path.realpath(tempfile.gettempdir()))
    here = os.path.normcase(os.path.realpath(folder))
    return None if here == temp or here.startswith(temp + os.sep) else folder


def with_extension(path, exists=os.path.exists):
    """A Save as name typed without .srdrawing or .json gets .srdrawing. Windows asked about replacing the name as it
    was typed, so a file already under the longer name is refused, never replaced unasked."""
    if not path or path.lower().endswith(('.srdrawing', '.json')):
        return path
    path += '.srdrawing'
    if exists(path):
        raise BrowseError('%s is already there; pick it in the Save as window to replace it' % os.path.basename(path))
    return path


def _show(title, filters, save, current):
    import ctypes
    from ctypes import wintypes as w

    class OpenFileName(ctypes.Structure):
        _fields_ = [('lStructSize', w.DWORD), ('hwndOwner', w.HWND), ('hInstance', w.HINSTANCE),
                    ('lpstrFilter', ctypes.c_void_p), ('lpstrCustomFilter', w.LPWSTR), ('nMaxCustFilter', w.DWORD),
                    ('nFilterIndex', w.DWORD), ('lpstrFile', ctypes.c_void_p), ('nMaxFile', w.DWORD),
                    ('lpstrFileTitle', w.LPWSTR), ('nMaxFileTitle', w.DWORD), ('lpstrInitialDir', w.LPCWSTR),
                    ('lpstrTitle', w.LPCWSTR), ('Flags', w.DWORD), ('nFileOffset', w.WORD),
                    ('nFileExtension', w.WORD), ('lpstrDefExt', w.LPCWSTR), ('lCustData', w.LPARAM),
                    ('lpfnHook', ctypes.c_void_p), ('lpTemplateName', w.LPCWSTR), ('pvReserved', ctypes.c_void_p),
                    ('dwReserved', w.DWORD), ('FlagsEx', w.DWORD)]

    user32, ole32 = ctypes.WinDLL('user32'), ctypes.WinDLL('ole32')
    comdlg32 = ctypes.WinDLL('comdlg32')
    user32.GetForegroundWindow.restype = w.HWND
    ask = comdlg32.GetSaveFileNameW if save else comdlg32.GetOpenFileNameW
    ask.argtypes, ask.restype = [ctypes.POINTER(OpenFileName)], w.BOOL
    try:
        user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))      # sharp text on a scaled screen
    except AttributeError:
        pass                                                          # Windows before 10 1703
    started = ole32.CoInitializeEx(None, 0x2 | 0x4) in (0, 1)         # the window's folder view needs COM
    try:
        name = ctypes.create_unicode_buffer(os.path.basename(current) if save and current else '', _BUFFER)
        kinds = ctypes.create_unicode_buffer(filter_text(filters))
        ofn = OpenFileName(lStructSize=ctypes.sizeof(OpenFileName), hwndOwner=user32.GetForegroundWindow(),
                           lpstrFilter=ctypes.addressof(kinds), nFilterIndex=1, lpstrFile=ctypes.addressof(name),
                           nMaxFile=_BUFFER, lpstrInitialDir=start_folder(current), lpstrTitle=title,
                           Flags=_OFN_EXPLORER | _OFN_NOCHANGEDIR | _OFN_HIDEREADONLY | _OFN_PATHMUSTEXIST
                           | (_OFN_OVERWRITEPROMPT if save else _OFN_FILEMUSTEXIST))
        if ask(ctypes.byref(ofn)):
            return name.value
        code = comdlg32.CommDlgExtendedError()
        if code:
            raise BrowseError('Windows could not show the file window (error 0x%04X)' % code)
        return ''
    finally:
        if started:
            ole32.CoUninitialize()


def ask(title, filters, save=False, current=None):
    """The full path picked, or '' when the engineer cancels. One window at a time."""
    if sys.platform != 'win32':
        raise BrowseError('browsing for a file needs Windows')
    if not _ONE.acquire(False):
        raise BrowseError('a file window is already open')
    try:
        return _show(title, filters, save, current)
    finally:
        _ONE.release()


def browse(what, current=None):
    """The window for one button on the page: 'open', 'save_as', or a maker file's role (package.OUTSIDE_ROLES)."""
    from srdp_lifecycle import package
    if what == 'open':
        return ask('Open a drawing', DRAWINGS)
    if what == 'save_as':
        return with_extension(ask('Save the drawing as', DRAWINGS, save=True, current=current))
    if what in package.OUTSIDE_ROLES:
        pattern = ';'.join('*' + e for e in package.ROLE_EXT[what])
        label = package.ROLE_LABELS[what].split(' (')[0]
        return ask(label, (('%s (%s)' % (label, pattern.replace(';', ', ')), pattern),))
    raise BrowseError('nothing to browse for: %r' % (what,))
