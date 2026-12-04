# Usage

SR Drawing is one button (ADR-072). One click makes the drawing with our engine and opens it in the drawing
editor. Every step in between is automatic and runs in a fixed order; none of them is a separate button.

## Before you start

1. Install the add-in as described in [Install](install.md).
2. Open the Fusion design you want to draw.

## Run

1. Click **SR Drawing** on the **SR Tools** tab in the Design workspace. With a real (`http`) vault, the first
   click in a Fusion session asks for the vault login; leave it blank for a DRAFT drawing. Otherwise there is no
   dialog.
2. The add-in then, in order and without asking:
   1. takes vault part numbers for made parts with a blank part number and writes them into Fusion
      (fasteners and parts with a maker's number count as bought and keep their number);
   2. checks what the title block and parts list need: a vault number, a description, and a material for parts;
   3. lists the components for the parts list (one short step; Fusion stays usable);
   4. writes a STEP and sr-export's `bom.json` into its work folder (hidden). The views are exact lines drawn from
      that STEP, and Save to vault uses both. A second click on the same model reuses the saved edges, so it is faster;
   5. builds the sheet outside Fusion and opens the drawing editor.
3. Anything the add-in could not do (no vault, a missing description, a failed STEP) is listed under
   **Drawing checks** in the editor. The drawing is made anyway.

## Save to vault (in the editor)

When the drawing is ready, press **Save to vault** in the editor. Pick the **Part type** (Plate, Laser cut, Plasma
cut, Router cut, Machined, 3D printed, Cable, Assembly or Other; ADR-092). It sets which outputs are ticked and what
the DXF holds (views only at 1:1 for plate, laser, plasma and router; the full sheet for the rest), and the drawing
file keeps the pick. Before you pick, it follows the part number's kind (ASY / SUB assembly, CBL cable, else
other). Tick the outputs, attach maker files made by other software (.nc, G-code) by path, log in if the vault asks, and press
**Save to vault**. The editor writes the PDF (and DXF or drawing file when ticked), builds the package folder
with the hand-over record (`docs/engine/handover-schema.md`) and uploads it through the vault client. The test
vault stores it. With the real vault (http), the package goes to the EasyPDM fork's POST /api/packages (V2): the hand-over as field handover, every file it lists as field iles, named as listed. Made children go first: a made child the vault has no item for yet, whose package folder sits beside this one, is saved before it. A made child with no package folder is listed in the message; save it from its own design, then save this again to link it.

Save to vault refuses a DRAFT (no vault number), a ticked output with no file, and a drawing that was not made by
SR Drawing from Fusion (a file opened in the editor has no model to send). It needs the SR Export add-in beside
this one in the AddIns folder for `bom.json`.

### Vault setting

The add-in reads `vault.json` in its settings folder (`%APPDATA%\SRDrawing`). With no file, no vault is set up:
no numbers can be taken and every drawing stays DRAFT (ADR-058).

```json
{"mode": "fake"}
```

The real vault (address is an example):

```json
{"mode": "http", "url": "http://vault.local:5000"}
```

| Key | Meaning |
|---|---|
| `mode` | `off` (default), `fake` (test vault in a folder on this PC; its numbers are **not real**, use it on scratch designs only) or `http` (the real vault) |
| `url` | Vault address for `http`, for example `http://vault.local:5000` |
| `fake_folder` | Folder of the test vault; default `fake-vault` in the settings folder |
| `login_path`, `reserve_path`, `lookup_path` | Vault API paths. Defaults are the EasyPDM fork's V1 routes (`/api/auth/login`, `/api/part-numbers/reserve`, `/api/part-numbers/<number>`); change them only for another vault |
| `timeout_s` | Seconds to wait for the vault (default 10) |

With `http`, clicking SR Drawing asks once per Fusion session for the vault user and password (leave it blank to make a DRAFT drawing), and Save to vault in the editor asks again and signs in with the vault's own login.
Nothing is stored. The vault records who took each number (the vault user, not the PC user). What the add-in
says when the vault says no:

| Vault answer | Message |
|---|---|
| wrong user or password | the vault did not accept that user name or password |
| too many failed logins | try again in a few minutes |
| not logged in | the vault wants you to log in first |
| bad kind or more than 500 of one kind in one go | the vault's own reason |
| a kind has run out (past `-9999`) | the vault has not enough numbers left |
| no answer | vault not reachable at the address in `vault.json` |

In every case no number is written into Fusion, the drawing is still made and stays DRAFT, and the reason shows under **Drawing checks** in the editor.


## Which Python builds the sheet (one-time setup per PC)

The sheet build, the drawing editor and the AP242 copy of the STEP run outside Fusion and need OpenCascade (OCP)
and VTK. Fusion's own Python has neither, so SR Drawing sets up a Python of its own for each Windows user
(ADR-092). Nothing to install and no setting to make:

1. Install the add-in ([Install](install.md)) and click **SR Drawing** on a design.
2. The first time on a PC, Fusion says SR Drawing is setting up its own Python. Click OK and keep working: it runs
   in the background for a few minutes (it downloads Python, OpenCascade and VTK, about 700 MB on disk, into
   `%LOCALAPPDATA%\SRDrawing\python`; no admin rights needed).
3. The drawing editor opens by itself when it is done. Every later click uses it straight away.

If the setup fails (no internet, for example), the editor still opens with empty views and says why under
**Drawing checks**; the next click on SR Drawing tries again. What it did is in
`%LOCALAPPDATA%\SRDrawing\python\setup.log`. To start over, close the editor and delete that folder.

Save to vault writes the AP242 copy with the same Python. If you press it before the setup is done, the package
gets the AP214 STEP only and the message says so; press Save to vault again once the setup is done.

Optional override: set the user environment variable `SRDRAWING_PYTHON` to a `python.exe` that has `cadquery-ocp`
and `vtk`; SR Drawing then uses that one and sets nothing up. Without either, it falls back to Fusion's own Python
(the `Python` folder next to `Fusion360.exe`), then `python` on PATH, only to start the setup. It never starts
`Fusion360.exe` with the script. The hidden `bom.json` uses SR Export's code, found in the sr-export clone next to
this repo's clone or in Fusion's AddIns folder.
