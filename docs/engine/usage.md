# Usage

## Before you start

1. Install the add-in as described in [Install](install.md).
2. Open the Fusion design you want to draw.

## Run

1. Click **SR Drawing PDF** on the **SR Tools** tab, or in the Design workspace Add-Ins, Make, or Insert panel.
2. In the command dialog, confirm or browse to the PDF file path. The default name is the design name plus `_drawing`.
3. Click OK. Fusion opens the **New Drawing** dialog. Click OK and accept the defaults. The add-in is listening for that drawing to open.
4. The add-in sets the sheet to A3 landscape, adds Front, Top, Right and Isometric views, tries to add overall dimensions, exports the PDF, and closes the drawing without saving it.

If no design is open, the add-in asks you to open one first. If it cannot trigger the New Drawing command, it tells you to create a drawing yourself with **File > New Drawing > From Design**; it will still finish the views and PDF when that drawing opens.

## Results

A message box reports the PDF path when the export finishes. The design document stays open. The temporary drawing is discarded.

## Limits and known issues

- The active document must be a saved design. A drawing tab, or a design that was never saved, gets a short message and nothing else happens.
- If you cancel the New Drawing dialog, the add-in stops waiting for the drawing after 5 minutes, or as soon as you run it again.

- You must click OK on the New Drawing dialog. That confirmation cannot be skipped.
- Dimensions are best-effort. If Fusion will not attach them, the PDF is still exported.
- View layout is fixed for an A3 landscape sheet. Very large or very small models may need a manual scale change; the add-in uses automatic scale for the base view.

## Lifecycle buttons: Get part numbers, Make drawing, Save to vault

Steps 2, 3 and 6 of the design lifecycle (`docs/SPEC.md`). The buttons sit on the **SR Tools** tab next to SR
Drawing PDF. The vault is the EasyPDM fork: its part-number calls (V1) are built; its upload call (V2) is not yet, so Save to
vault makes the package folder and stops there. The buttons can also run against a test vault on this PC.

### Vault setting

The add-in reads `vault.json` in its settings folder (`%APPDATA%\SRDrawingPDF`). With no file, no vault is set up:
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

With `http`, Get part numbers asks for the vault user and password and signs in with the vault's own login.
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

In every case no number is written into Fusion and the drawing stays DRAFT.

### Get part numbers

1. Open the design and click **Get part numbers**.
2. The list shows every component with a blank part number. Pick what each one is: `PRT`, `SUB`, `ASY`, `CBL`,
   `WIR` (made here), `Bought` or `Customer`. The first pick is a guess: assemblies and parts by their place in
   the tree, fasteners by name, anything with a maker's number already typed as bought.
3. Click OK. The vault hands out the next number of each kind and the add-in writes it into each made
   component's part number. Your picks are saved on the components, so the list remembers them.

Bought and customer parts keep their maker or customer number (type it into Fusion's part number) and get no
vault number (ADR-064). A linked component (from another design) is numbered in its own design; it is listed and
uses up no number. If the vault cannot give every number, nothing is written.

### Make drawing

1. Click **Make drawing**. The pre-flight list shows each component missing a part number, a description or a
   material (bought parts: a maker number and a description).
2. Pick the output folder and the render mode. With problems listed, tick **Make it anyway** to go on; a missing
   number keeps the drawing DRAFT.
3. Click OK. In `<output folder>/<part number>/` the add-in writes the STEP (Fusion's own export), sr-export's
   `<name>.bom.json` and the hand-over record `<name>.sparkcad.json` (`docs/engine/handover-schema.md`) with
   the STEP fingerprint.

Needs the SR Export add-in beside this one in the AddIns folder, or its `SRExport` folder set as `srexport_dir` in
`lifecycle.json`. The views are drawn by the engine from these files.

### Save to vault

1. Click **Save to vault**. The last hand-over file is filled in.
2. Pick the part type; the outputs checklist ticks its defaults (plate: PDF + DXF; machined: PDF + .nc; printed:
   PDF + G-code; assembly: PDF + parts list; other: PDF). Change any tick.
3. Attach the maker files made by other software (.nc, G-code).
4. Click OK. The add-in builds `<package folder>/<part number>/` with every file and the finished hand-over
   record, then uploads it through the vault client. The test vault stores it; the real vault upload comes with
   EasyPDM V2, and until then the package folder is kept ready.

Save to vault refuses a DRAFT, a ticked output with no file, a file of the wrong type, and a STEP that changed
after Make drawing (run Make drawing again).
