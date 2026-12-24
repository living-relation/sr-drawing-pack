# Trial: SR Drawing in its own window (2026-12-23)

Daniel, 2026-12-23: "Is there a way to make sr drawing it's own app instead of a chrome app? I'd rather it not rely on any
specific browser directly. Can more than one drawing be open at a time in editor?"

A stand-alone trial. SR Drawing does not use it: the editor still opens in Chrome (ADR-259) until Daniel answers question B1
(BACKLOG.md, "Open questions").

- `main.js`, `package.json`, `icon.ico`: the window program. One program, one window per drawing. An address that is open
  already has its window brought to the front. It shows only pages of this PC's own editor; other links go to Chrome. Closing
  a drawing with unsaved changes asks first (Electron asks nothing itself).
- `app_window.py`: downloads the pinned window engine once (checked by sha256), gives the program our name and icon, and
  opens an address in it.
- `trial.py`: opens several drawings on a Windows PC and measures. `python trial.py [DRAWING ...]`.

## The ways compared (2026-12-23)
| | Electron 45.8.2 (the trial) | Qt WebEngine (PySide6 6.12.1) | WebView2 |
|---|---|---|---|
| Engine | Chromium 156, shipped by us | Chromium 140 base, shipped by us | Microsoft Edge's, part of Windows 11 |
| Download | 159 MB, one zip from github.com | about 256 MB of Python wheels | none on Windows 11 |
| Updates | a new pin in this repo; the three newest major versions get fixes, a new one about every 8 weeks | a new pin; no fixed schedule | by itself, from Microsoft |
| Setup file | unchanged: fetched like SR Drawing's own Python (ADR-092) | unchanged | unchanged |

Tauri also uses WebView2 on Windows, and CEF needs a program we would have to build. Daniel: "Never use Edge" (ADR-259).

Sources: releases.electronjs.org/schedule, electronjs.org/docs/latest/tutorial/electron-timelines, pypi.org/project/PySide6-WebEngine,
qt.io/blog/qt-webengine-will-release-separate, learn.microsoft.com/microsoft-edge/webview2/concepts/distribution.

## What the trial showed (work PC, 2026-12-23, Windows screen locked)
- Set-up 3.9 s, 358 MB on disk. Two drawings: 139 MB of memory as Task Manager counts it.
- Opening: 0.96 s the first time, then 0.2 to 0.4 s; Chrome as an app window: 0.3 to 0.4 s with Chrome already running.
- Two drawings in two windows; a second click on an open one adds no window; PDF in its own window; the print window lists the
  PC's printers; editing works; closing the last window ends the program.
- Found and fixed: X did nothing on a drawing with unsaved changes; the second window stayed blank on the locked PC; the
  program still called itself Electron. While the unsaved question was up, another drawing opened empty: fixed last, tried
  on Linux only.
- Not tried yet: the taskbar icon, coming to the front and a real mouse (they need the PC unlocked).
- For the real build: one server program for each drawing, as today (`viewsheet` keeps its shapes per program). The program is
  not signed, so a PC with Smart App Control switched on may block it. The self-updater must fetch a new engine before the
  first click needs it.
