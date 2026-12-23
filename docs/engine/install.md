# Install SR Tools on a PC

This is the one install guide. It takes about 15 minutes, once per engineer and PC. One link in Fusion installs all
four add-ins: SR Drawing, SR Export, SR BOM and SR Fastener.

## What you need first

| Need | Where it comes from |
|---|---|
| A 64-bit Windows PC with Autodesk Fusion installed and opened once | Autodesk |
| An internet connection and about 1 GB of free disk space | the first drawing downloads about 200 MB |
| Your platform login with sparkCAD **Engineer** access | the platform admin |
| The file `vault.json`, which connects this PC to sparkCAD | the platform admin sends it to you; do not write it yourself |

No GitHub account is needed. SR Tools itself needs no administrator rights; the Git installer may ask for them.

## 1. Install Git

Git is the program that downloads SR Tools and keeps it up to date. Click **Start**, type `cmd`, press Enter, and in the
black window type:

```
winget install --id Git.Git -e
```

If it asks to accept its terms, type `Y`. If Windows does not know `winget`, use the installer from [git-scm.com](https://git-scm.com/install/windows) and keep
every default. Then **close the black window**; a window that was already open does not see Git.

## 2. Download SR Tools

Open a new `cmd` window and type these lines one at a time:

```
mkdir "%USERPROFILE%\Projects"
cd /d "%USERPROFILE%\Projects"
git clone https://github.com/living-relation/sr-tools.git
```

"A subdirectory or file already exists" after the first line is fine. You now have the folder `Projects\sr-tools` in your
user folder. Keep it there: Fusion runs SR Tools from it.

Do not use GitHub's **Download ZIP**, do not copy the folder from another PC, and do not put it inside OneDrive. A zip or
a copy cannot update itself.

## 3. Connect the PC to sparkCAD

```
mkdir "%APPDATA%\SRDrawing"
explorer "%APPDATA%\SRDrawing"
```

The second line opens the folder. Put the `vault.json` you were sent in it. The name must be exactly `vault.json`, not
`vault.json.txt` (File Explorer: **View > Show > File name extensions** shows the full name).

## 4. Add SR Drawing in Fusion

1. Start Fusion. If it was open while you installed Git, close it and start it again.
2. Press **Shift+S** (or **Utilities > Add-Ins > Scripts and Add-Ins**).
3. Click **+** at the top of the list and choose **Script or add-in from device**.
4. Pick the `SRDrawing` folder inside `Projects\sr-tools`, not `sr-tools` itself.
5. In the **SRDrawing** row, tick **Run on Startup** and click **Run**.

SR Drawing adds and starts the other three by itself. Never add those yourself, and never copy or link a folder into
Fusion's `API\AddIns` folder: the add-in would load twice.

## 5. Check that it works

1. In the Design workspace there is an **SR Tools** tab with four buttons: SR BOM, SR Drawing, SR Export, SR Fastener.
2. Open a design with a body and click **SR Drawing**. Sign in with your sparkCAD email and password.
3. The first time, Fusion says SR Drawing is setting up its own Python. Click OK. It takes from under a minute to a few
   minutes; Fusion stays free to use.
4. The drawing editor opens by itself in your web browser with the drawing in it.

## Updates

Nothing to do. SR Tools downloads new versions while Fusion is open and switches to them after Fusion and the drawing
editor are closed (ADR-159). An editor window you closed without saving no longer holds an update up: after ten minutes
its changes are kept beside the drawing and come back when you open it again (ADR-223). To update at once: close Fusion and double-click `pull.cmd` in the `sr-tools` folder.

## When something is wrong

| What you see | What to do |
|---|---|
| "This PC is not connected to sparkCAD yet" | Step 3: `vault.json` is missing or has the wrong name. The message shows the folder. |
| "`vault.json` cannot be read" or "does not hold the sparkCAD connection" | Ask the platform admin for a new copy of the file. |
| "Git is not installed on this PC" | Step 1, then restart Fusion. |
| "This copy was downloaded as a zip or copied" | See [Moving from a zip or a copied folder](#moving-from-a-zip-or-a-copied-folder). |
| "The drawing editor is for sparkCAD Engineers" or "no sparkCAD access" | Your login works but needs Engineer access. Ask the platform admin. |
| SR Drawing is not in Fusion's list, or Fusion refuses the folder | You picked `sr-tools`. Pick the `SRDrawing` folder inside it. |
| No SR Tools tab | Switch to the Design workspace. Then Shift+S: **SRDrawing** must be running. |
| The editor opens with empty views | The first-time setup failed, usually no internet. **Drawing checks** says why; click SR Drawing again to retry. On a company network, IT must allow `github.com`, `*.githubusercontent.com`, `pypi.org` and `files.pythonhosted.org`. The log is `%LOCALAPPDATA%\SRDrawing\python\setup.log`. |

### Moving from a zip or a copied folder

1. In Fusion press **Shift+S**, select **SRDrawing**, click **Stop**, then **Unlink** (the broken paper clip). Do the same
   for SRExport, SRBom and SRFastener if they are listed.
2. Do steps 1, 2 and 4 above. If the old folder is already named `Projects\sr-tools`, rename it first.
3. When the SR Tools tab works again, the old folder can be deleted.

## Uninstall

In the same Scripts and Add-Ins window, select **SRDrawing**, click **Stop**, then **Unlink** (the broken paper clip). Do
the same for the other three. The `sr-tools` folder, the settings in `%APPDATA%\SRDrawing` and SR Drawing's own Python in
`%LOCALAPPDATA%\SRDrawing` stay until you delete them.

## Next

[Usage](usage.md). Agents follow
[`skills/fusion-addin-install/SKILL.md`](../../skills/fusion-addin-install/SKILL.md) for every install, update or removal.
