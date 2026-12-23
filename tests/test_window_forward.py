"""ADR-259: the Windows calls that bring the open drawing's window forward, on a real window. Only in GitHub's Windows run:
nothing pops up on an engineer's PC."""
import os
import subprocess
import sys
import time

import pytest

from drawing_editor import window

REAL = window._Windows      # conftest puts a stand-in there for every test
MARK = 'SRD-forward-test'
PAGE = ("import tkinter as tk; r = tk.Tk(); r.title('%s PRT-0001 - SR Drawing Editor'); r.geometry('300x200'); "
        "r.after(300, r.iconify); r.after(60000, r.destroy); r.mainloop()" % MARK)


@pytest.mark.skipif(os.name != 'nt' or not os.environ.get('CI'), reason="only in GitHub's Windows run")
def test_a_minimized_window_is_found_by_its_mark_and_comes_back():
    windows = REAL()
    other = subprocess.Popen([sys.executable, '-c', PAGE])
    try:
        end = time.monotonic() + 30
        while time.monotonic() < end:
            handle = next((h for h, title in windows.titles() if MARK in title), None)
            if handle and windows._u.IsIconic(handle):
                break
            time.sleep(0.2)
        assert handle and windows._u.IsIconic(handle)
        assert window.bring_forward(MARK, windows=windows) in (True, False)      # Windows itself may refuse the front
        assert not windows._u.IsIconic(handle)
        assert window.bring_forward('SRD-not-there', wait=0.3, windows=windows) is False
    finally:
        other.terminate()
        other.wait(10)
