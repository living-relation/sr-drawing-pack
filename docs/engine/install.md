# Install SR Tools on a PC

This is the one install guide. One setup file does the work (ADR-225): about 5 minutes, once per engineer and PC. It
brings all four add-ins: SR Drawing, SR Export, SR BOM and SR Fastener.

## What you need first

| Need | Where it comes from |
|---|---|
| A 64-bit Windows PC with Autodesk Fusion installed, opened once and closed again | Autodesk |
| An internet connection and about 1.5 GB of free disk space | the drawing engine and its window download about 360 MB |
| Your platform login with sparkCAD **Engineer** access | the platform admin |
| `SR-Tools-Setup.cmd`, saved in Downloads | the platform admin or Daniel sends it |
| The connection file `vault.json`, saved in Downloads too | open sparkCAD in Chrome and click the plug button in the header; no button yet: the platform admin sends the file. Never write it yourself |

No GitHub account is needed. SR Tools itself needs no administrator rights; the Git installer may ask for them.

## 1. Double-click `SR-Tools-Setup.cmd`

Close Fusion first. If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**. The file:

1. installs Git if it is missing (the program that downloads SR Tools and keeps it up to date);
2. downloads SR Tools to `Projects\sr-tools` in your user folder (never a zip, never inside OneDrive);
3. puts the newest `vault.json` from its own folder or Downloads in place, which connects this PC to sparkCAD (it also
   takes `vault.json.txt` and a second download named `vault (1).json`);
4. adds SR Drawing to Fusion, set to start with it; SR Drawing brings the other three by itself;
5. sets up the drawing engine's own Python and the editor's own window, so the first drawing does not wait for them.

It then lists, in plain words, what is done and what is left for you. It never deletes anything, never changes a
working install, and can be double-clicked again at any time: it only does what is still missing. A PC that already has
a connection keeps it unless you answer **Y** to switch (test server to live server, for example).

`SR-Tools-Setup.cmd check` in a `cmd` window only looks and changes nothing.

## 2. If the setup file says Fusion still needs SR Drawing

Only when the file could not add it (it says so). In Fusion press **Shift+S**, click **+**, choose **Script or add-in
from device**, pick the `SRDrawing` folder inside `Projects\sr-tools` (not `sr-tools` itself), tick **Run on Startup**
and click **Run**. Never add the other three yourself, and never copy or link a folder into Fusion's `API\AddIns`
folder: the add-in would load twice.

## 3. Check that it works

1. In the Design workspace there is an **SR Tools** tab with four buttons: SR BOM, SR Drawing, SR Export, SR Fastener.
2. Open a design with a body and click **SR Drawing**. Sign in with your sparkCAD email and password.
3. If Fusion says SR Drawing is setting up its own Python (the setup file could not do it), click OK. It takes from
   under a minute to a few minutes; Fusion stays free to use.
4. The drawing editor opens by itself in its own window, **SR Drawing**, with the drawing in it. Every drawing gets its own window.

## Updates

Nothing to do. SR Tools downloads new versions while Fusion is open and switches to them after Fusion and the drawing
editor are closed (ADR-159). An editor window you closed without saving no longer holds an update up: after ten minutes
its changes are kept beside the drawing and come back when you open it again (ADR-223). To update at once: close Fusion and double-click `pull.cmd` in the `sr-tools` folder.

## When something is wrong

| What you see | What to do |
|---|---|
| "This PC is not connected to sparkCAD yet" | Download `vault.json` from sparkCAD (plug button in the header) and double-click `SR-Tools-Setup.cmd` again. |
| "`vault.json` cannot be read" or "does not hold the sparkCAD connection" | Ask the platform admin for a new copy of the file. |
| "Git is not installed on this PC" | Double-click `SR-Tools-Setup.cmd` again, or install Git for Windows from [git-scm.com](https://git-scm.com/install/windows) with every default. Then restart Fusion. |
| "This copy was downloaded as a zip or copied" | See [Moving from a zip or a copied folder](#moving-from-a-zip-or-a-copied-folder). |
| "The drawing editor is for sparkCAD Engineers" or "no sparkCAD access" | Your login works but needs Engineer access. Ask the platform admin. |
| SR Drawing is not in Fusion's list, or Fusion refuses the folder | You picked `sr-tools`. Pick the `SRDrawing` folder inside it. |
| No SR Tools tab | Switch to the Design workspace. Then Shift+S: **SRDrawing** must be running. |
| The editor opens with empty views | The first-time setup failed, usually no internet. **Drawing checks** says why; click SR Drawing again to retry. On a company network, IT must allow `github.com`, `*.githubusercontent.com`, `pypi.org` and `files.pythonhosted.org`. The log is `%LOCALAPPDATA%\SRDrawing\python\setup.log`. |
| The drawing opens in your browser, and a line says SR Drawing could not open its own window | You can keep working. The line gives the reason; the next click tries again. "Blocked" means Windows or a virus scanner refuses the program: tell the platform admin. The log is `%LOCALAPPDATA%\SRDrawing\window-engine\setup.log`. |

### Moving from a zip or a copied folder

1. In Fusion press **Shift+S**, select **SRDrawing**, click **Stop**, then **Unlink** (the broken paper clip). Do the same
   for SRExport, SRBom and SRFastener if they are listed.
2. If the old folder is already named `Projects\sr-tools`, rename it. Close Fusion and double-click `SR-Tools-Setup.cmd`.
3. When the SR Tools tab works again, the old folder can be deleted.

## Uninstall

In the same Scripts and Add-Ins window, select **SRDrawing**, click **Stop**, then **Unlink** (the broken paper clip). Do
the same for the other three. The `sr-tools` folder, the settings in `%APPDATA%\SRDrawing` and SR Drawing's own Python in
`%LOCALAPPDATA%\SRDrawing` stay until you delete them.

## Next

[Usage](usage.md). Agents follow
[`skills/fusion-addin-install/SKILL.md`](../../skills/fusion-addin-install/SKILL.md) for every install, update or removal.
