---
name: fusion-addin-install
description: >-
  Use before installing, updating, renaming or removing the SR Drawing Fusion add-in (repo sr-tools, was sr-drawing-pack) on any PC, so it is always done the same single way and never loads twice.
---
# Install the SR Drawing add-in (one way, every PC)

One SR Tools package (ADR-138): SR Export, SR BOM and SR Fastener ship in this clone beside SR Drawing. Only
`SRDrawing` is linked; SR Drawing adds and runs the other three itself (`SRDrawing/bundle.py`). User-facing steps: [docs/engine/install.md](../../docs/engine/install.md).

## The method
Fusion loads `SRDrawing` straight from this repo's clone through ONE Fusion link. No junction, no copy.
- Needs Git, the clone (never a zip or a copy), and the admin's `vault.json` in `%APPDATA%\SRDrawing` (ADR-187).
- Clone: `<Projects>\active\sr-tools`. The folder Fusion loads: `<Projects>\active\sr-tools\SRDrawing` (the one with
  `SRDrawing.manifest`), never the repo root.
- Engineer's PC: `SR-Tools-Setup.cmd` (ADR-225) does all of it (Git, clone to `%USERPROFILE%\Projects\sr-tools`,
  `vault.json`, the Fusion link with Fusion closed, SR Drawing's Python); `check` only looks. The lines below are what
  it does and the by-hand fallback.
- Person: Fusion > Shift+S > **+** > **Script or add-in from device** > pick the `SRDrawing` folder > select
  **SR Drawing** > tick **Run on Startup** > **Run**.
- Agent (no GUI): add one entry to `JSLoadedScriptsinfo` (below) with path
  `<Projects>/active/sr-tools/SRDrawing/SRDrawing.py`, `runOnStartup` true, `location` 3, `isRemoved` false.
- Never also put a junction (`mklink /J`) or a copy of `SRDrawing` in `API\AddIns`. Fusion follows the junction to
  the clone and lists the add-in a second time, so it loads twice (seen on two PCs, 2026-11-30).
- SR Export, SR BOM and SR Fastener come from this clone's `SRExport`, `SRBom` and `SRFastener` folders: SR Drawing
  links them on its first start (run on startup). Moving a PC off the old separate clones needs nothing: SR Drawing
  stops the old `sr-export\SRExport`, `sr-bom\SRBom` and `sr-fastener\SRFastener` entries and turns their Run on
  Startup off (they stay listed, off; Fusion will not unlink them through the API).
- The sheet build and the editor run in SR Drawing's own per-user Python (`%LOCALAPPDATA%\SRDrawing\python`, set up
  by the first SR Drawing click on a PC; ADR-092), or `SRDRAWING_PYTHON` when it is set; never `Fusion360.exe`
  (`docs/engine/usage.md`). Do not set `SRDRAWING_PYTHON` on a work PC unless Daniel asks for the override.

## 1. Check every load path first (every PC, every time)
- `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns` and `%APPDATA%\Autodesk\Autodesk Fusion\API\AddIns`:
  list items and their LinkType (junctions, copies of `SRDrawing`).
- `%APPDATA%\Autodesk\Autodesk Fusion 360\<userid>\JSLoadedScriptsinfo` for EVERY `<userid>` folder: entries
  for `SRDrawing` (path, `isRemoved`, `runOnStartup`).
- `%APPDATA%\Autodesk\ApplicationPlugins` and `%APPDATA%\Autodesk\FusionAddins`.
- Expected: exactly one entry for `SRDrawing`, pointing at the clone. Anything else: note what is there in your report, then fix it.

## 2. Rules for any change
- Take the machine's `fusion-desktop` lock (workstation `app-lock.ps1` acquire / checkin / release).
- Edit `JSLoadedScriptsinfo` only with Fusion closed. Close Fusion only if no documents are open; if any are
  open, stop and report.
- Never open, close or save user documents; never call the add-in's `stop()` / `run()`.
- No backup copies (Daniel, D-2026-12-08-no-backups): put the entries you change or remove in your report instead.
- Write the JSON as UTF-8 without BOM (`[IO.File]::WriteAllText`).
- Remove a junction with `[IO.Directory]::Delete(path, $false)` or `rmdir` without `/s`. Never
  `Remove-Item -Recurse` on a junction: it deletes the clone's files.
- Do not touch retired add-ins or folders you did not create. Never make a second install.
- Work-PC jobs run under keep-awake. Never run Fusion on DRG-Laptop.

## 3. Update
Automatic (ADR-159): SR Drawing downloads the latest `main` while Fusion is open and moves the clone forward once Fusion
and the drawing editor are closed. By hand: close Fusion, then `pull.cmd` (`git pull --ff-only`). Never pull while Fusion
is open: it would run old add-in code with new engine files.

## 4. Rename or move the clone
Unlink the old entry (or mark it removed with Fusion closed), then link the new `SRDrawing` folder once. Re-check
step 1.

## 5. Remove
Shift+S > select **SR Drawing** > **Unlink** (the clone is not deleted). Agent: remove the entry with Fusion closed.

## 6. Verify (after Fusion restarts)
- Fusion log (`%LOCALAPPDATA%\Autodesk\Autodesk Fusion 360\<userid>\logs\AppLogFile*.log`): one
  `Running Add-In Name:SRDrawing` line, with the clone path.
- `JSLoadedScriptsinfo` still has one entry for `SRDrawing`.
- SR Tools tab: one **SR Drawing** panel with one button.
- A PC that was not restarted is reported as unverified.
