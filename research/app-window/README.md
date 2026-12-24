# Trial: SR Drawing in its own window (2026-12-23)

Daniel, 2026-12-23: "Is there a way to make sr drawing it's own app instead of a chrome app? I'd rather it not rely on any
specific browser directly. Can more than one drawing be open at a time in editor?"

A stand-alone trial. SR Drawing does not use it: the editor still opens in Chrome (ADR-259) until Daniel answers question B1
(BACKLOG.md, "Open questions").

- `main.js`, `package.json`, `icon.ico`: the window program. One program, one window per drawing. An address that is open
  already has its window brought to the front. It shows only pages of this PC's own editor; other links go to Chrome.
- `app_window.py`: downloads the pinned window engine once (checked by sha256) and opens an address in it.
- `trial.py`: opens several drawings on a Windows PC and measures. `python trial.py [DRAWING ...]`.
