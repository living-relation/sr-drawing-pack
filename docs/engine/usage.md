# Usage

SR Drawing is one button (ADR-072). One click makes the drawing with our engine and opens it in the drawing
editor. Every step in between is automatic and runs in a fixed order; none of them is a separate button.

## Before you start

1. Install the add-in as described in [Install](install.md).
2. Open the Fusion design you want to draw.

## Run

1. Click **SR Drawing** on the **SR Tools** tab in the Design workspace. With a real (`http`) vault, the first
   click on this PC asks for the sparkCAD sign-in. The PC remembers it for your Windows login, for Fusion and the
   editor, so you type the password once (ADR-212). Leave it blank for a DRAFT drawing; the editor then asks you to
   sign in. Otherwise there is no dialog.
2. The add-in then, in order and without asking:
   1. takes vault part numbers for made parts with a blank or an old part number (`FH-201`) and writes them into
      Fusion (fasteners and parts with a maker's number count as bought and keep their number). A part of an imported
      STEP counts once, though Fusion shows it as nested components (ADR-174). Fusion's status bar says where it is.
      A design with no body gets a message and takes no number;
   2. checks what the title block and parts list need: a vault number, a description, and a material for parts;
   3. lists the components for the parts list (one short step; Fusion stays usable);
   4. writes a STEP, sr-export's `bom.json` and Fusion's own F3D archive of the design into its work folder
      (hidden; the archive is the read-only copy sparkCAD keeps with each version, P10a, ADR-110). The views are exact
      lines drawn from that STEP, and Save to vault sends all three. A second click on the same model reuses the saved edges, so it is faster;
   5. builds the sheet outside Fusion and opens the drawing editor.
3. If a Fusion name does not match the vault (ADR-090), a small window opens by itself: the name now, the part
   number and a suggested description. Check the description and press **Rename**: Fusion's name, Part Number and
   Description are set, and assemblies that use the part keep working (ADR-169). Save the design in
   Fusion afterwards, so it keeps them. **Not now** still makes a draft.
4. Anything the add-in could not do (no vault, a missing description, a failed STEP) is listed under
   **Drawing checks** in the editor. The drawing is made anyway.

## Save to vault (in the editor)

When the drawing is ready, press **Save to vault** in the editor. First check that it is the right file: the window shows the Fusion file, the
part number, the description, the revision, and whether it is a new part. Change the description there (and the number, while the part is new) and
SR Tools writes it into Fusion's properties, makes every file new and saves (ADR-339). Leave the design open in Fusion for that.
A new part whose model is in sparkCAD already is a duplicate: the window names that part and has nothing to save (ADR-342). Use that part, or change the
model first. Two parts that differ only in their finish need a Fusion material whose name says it, such as "Aluminum 6061, black anodized".

Every part is one **Part** (ADR-166):
the **Process note** says how it is made. SR Drawing suggests it from the model ("PROCESS: MJF, PA12"); accept it or type any
process. It prints on sheet 1, and the tolerance block takes that process's values (a 3D print is looser than a milled part). **Shop file** shows
the cut file (DXF) that goes to the machine. A bent part and one cut from plate always have it; Fusion writes it from the same model as
the STEP. Every other part is made from the STEP. The files a part number needs never change: a part made another way gets another part number (ADR-335). A plate with a countersink, a
pocket or an engraving needs your own sketch: draw it on the face in Fusion, project what the machine cuts or engraves, name
it **Cut file**, then click **Rebuild** (ADR-311). Print files, sliced files, nests and machine programs stay at the machine. Press
**Save to vault**. After a save sparkCAD opens in the browser on that
item (ADR-170): check it in there, then submit it. **Open in sparkCAD** in the window opens it again.

**Check it out first (ADR-202).** The first save of a new part works right away, and the part stays checked out to you. After
that a save goes in only while the part is checked out to you. In sparkCAD, press **Start a change** on a released part (that
checks it out to you) or **Check out** on one that is already under change. Save to vault never does either by itself: it says
what is missing and opens the part in sparkCAD. The same goes for each part saved along with an assembly. A save keeps the
part checked out until you check it in.

**Fusion holds you to it (ADR-219).** Open and edit any model you like. For a vault model, Fusion's status bar (bottom of the
window) says how it stands: `PROTECTED` and why, or checked out by you. Only the save is held: saving over a vault model works
while it is checked out to you. A stopped save says why and offers the ways on: **Save As** (your work becomes a file of your own,
and the next SR Drawing click makes a new part of it), open the part in sparkCAD to check it out and save again, or keep
working. To drop your changes, close the file without saving. Fusion saves an assembly together with the parts changed inside it, so that save is
stopped while one of those files is someone else's. If only your own parts changed, the message offers to save just those. When sparkCAD cannot be reached, a model you had out in this Fusion session can still be saved; others stay protected.

**A part number belongs to whoever has it checked out (ADR-337).** Without the check-out SR Drawing makes no drawing of a part that is in
the vault; it says why and opens the part in sparkCAD. With the check-out any file of that part goes on, also a copy. A copy of a part you have not
checked out becomes a new part: one window shows its number and description from Fusion's properties to confirm or edit, and they go back into those same
properties. The new part needs its own description. To make a new part from a copy while you have the first part checked out, type another part number in the copy's
properties in Fusion first, and then its description: until a copy made in Fusion's web panel has its own number, its description is the first part's too.
A number typed on a part inside an assembly that another Fusion file has is taken off at the next SR Drawing click: that part gets a number and a description
of its own, and the window names the file that has the number (ADR-344). If you meant that very part, delete yours and insert that file.

**The sparkCAD strip (ADR-215).** When a vault model comes to the front, a slim panel named sparkCAD opens on Fusion's right. It
shows the part's number, rev and state, who has it checked out, its data card, its linked documents, who saved it last, and which
parts of the open model someone else has. Pick a part in the model or its tree, or edit one in place, and the strip shows that
part. It asks sparkCAD again once a minute, and its round button asks now. **Open in sparkCAD** opens the part's page. It never
stops a command. When sparkCAD allows it for you, one button does the next step (ADR-220): **Start change** on a released part
(click twice; it also checks the part out to you) or **Check out** on an open change nobody has. Close it and it stays closed until another vault model comes to the front.

An assembly always sends its parts list. Parts that count as bought only because of their part number are listed in the
window: if Spark makes one, clear its Part Number in Fusion and click **Rebuild**. SR Fastener hardware is a
parts-list row and never becomes an item. If a part's model is not the one last saved to the vault, the message names it.
 The editor writes the PDF (and the drawing file), builds the package folder
with the hand-over record (`docs/engine/handover-schema.md`) and uploads it through the vault client. The test
vault stores it. With the real vault (http), the package goes to the IAP sparkCAD vault (ADR-107): sparkCAD takes the
hand-over record as is, checks it (a number it issued, every file made from the STEP fingerprint, a new item or one checked
out to you) and asks only for the files it does not already hold with the same SHA-256. The add-in sends those through the
platform's file service. Check in, Submit, approval and the Rev letter happen in sparkCAD. Files sparkCAD holds from before that this package
does not list are kept and named in the message. Made children: a made child sparkCAD has no item for yet, whose
package folder sits beside this one, is saved right after it; one with no package folder is listed in the message;
save it from its own design, then save this again to link it.

Save to vault refuses a DRAFT (no vault number), files that name another part number or description than Fusion, and a drawing that was not made by
SR Drawing from Fusion or opened from the vault (a file opened with plain Open has no model to send). The drawing
file (`.srdrawing`) is always sent, so the item can be opened again.

## Change the model and its drawing side by side (Rebuild, ADR-298)

Keep the drawing and Fusion open together. Change the model, saved or not, then click **Rebuild** at the top of the drawing
(or Ctrl+B). SR Tools reads the open model again and the properties, the BOM and every view follow. Views stay where you put
them, and notes, balloons, typed tolerances and maker's numbers stay. One Undo takes it all back; the drawing then says
"The model changed" again.

- The design of the drawing must be the one in front in Fusion, with no command open. If not, the drawing says what to open.
- When Fusion asks about part numbers, descriptions, materials or parts inside the file, answer there. "Not now" is not asked
  again by Rebuild until Fusion starts again; Checks still lists it.
- After a save in Fusion the Rebuild button turns yellow. Nothing changes in the drawing until you click it.
- Save to vault stops when the model changed after the drawing read it. The drawing never changes the model.

## Open from vault (in the editor)

Press **From vault** beside Open, pick the part, then what to open: its **Drawing** here, its **Fusion model** in Fusion, or
**Both**. SR Drawing clicked in Fusion with no model open, on an empty new design, or on a model that is view only, opens this window
too (ADR-303). After a model opened the window stays, so the next part can be picked.

- **Checked out to you** in sparkCAD first (start a change there if there is none): it opens so you can change it, and Save to
  vault takes it (ADR-202).
- **Anything else opens view only.** You see what every engineer sees: the last checked-in version while the item is under
  change, else the released rev (ADR-338). A yellow bar says which it is, who has it, and what to do. You can change it on screen; there is no Save to vault, and Rebuild and a save over the
  Fusion file are stopped. Checking it out afterwards does not change that: open it from the vault again. Save as (the drawing)
  and Save As (the model) keep a copy of your own.
- The model opens at the version the vault's copy was read from. For an item last saved before 2026-12-24 that version is not
  known: the newest one opens and the window says so. It also says when Fusion's newest version is newer than the vault's.

It refuses an obsolete item, or one never saved from SR Drawing (open its design in Fusion and click SR Drawing instead). To change it, the editor downloads the drawing file and the STEP it was drawn
from into `vault-work\<part number>` in the settings folder (an older copy there goes; one with changes never saved to the vault is kept as `.old-<time>`), checks
both against sparkCAD's SHA-256, and opens the drawing. Edit, then **Save to vault**: only changed files go up and
the item stays checked out to you. To change the model itself, open it from here too, or in Fusion, then click **Rebuild** in the drawing.

### Vault setting

The add-in reads `vault.json` in its settings folder (`%APPDATA%\SRDrawing`). The platform admin sends
the ready-made file ([Install](install.md), step 3). With no file, or one that cannot be read, SR Drawing says so at the
click, with the folder, and stops: without sparkCAD the editor cannot show a drawing (ADR-130, ADR-187).

What is in it (the address is an example; `api_key` is the platform's public API key, the
same one its web pages carry; ask the platform admin for both):

```json
{"mode": "http", "url": "https://iap.example", "api_key": "<platform public API key>"}
```

| Key | Meaning |
|---|---|
| `mode` | `http` (sparkCAD) or `off` (default) |
| `url` | Platform address for `http` |
| `api_key` | The platform's public API key (not a password; every platform web page carries it) |
| `files_path` | The platform's file service. Left at the default `/spark_pdm_files`, the add-in asks the server for sparkCAD's own copy (`/spark_cad_files`) first and uses it when the server has one (ADR-230); any other value is used as written |
| `timeout_s` | Seconds to wait for the vault (default 10); `upload_timeout_s` for each file sent (default 300) |

With `http`, clicking SR Drawing asks once for your sparkCAD email and password (your platform
login; leave it blank to make a DRAFT drawing). Taking numbers and saving need the sparkCAD Engineer level.

## Who can use the editor (ADR-128)

The editor opens on a **Sign in to sparkCAD** card, unless this PC remembers your sign-in. The server says what
the login may do, never the PC, and it is asked each time the editor opens:

| sparkCAD access | In the editor |
|---|---|
| Engineer | everything: edit, save, export, Save to vault, Open from vault |
| Read-only | nothing: the sign-in card says the editor is for sparkCAD Engineers and links to sparkCAD, where they view, download and print drawings; no sheet, PDF or command (ADR-132) |
| none | told the login has no sparkCAD access; the drawing is not shown |
| no `http` vault in `vault.json` | told the PC is not connected to sparkCAD yet, and which file goes where; nothing can be edited |

The header shows who is signed in, with **Sign out** beside it. You type the password once (ADR-212): the PC keeps
an Engineer's sign-in (never the password) in the SR Drawing settings folder, locked by Windows to your Windows
login, and Fusion and every editor window use it, also after Fusion or the PC restarts. It ends when you click Sign
out (on this PC only; sparkCAD in your browser stays signed in), or when sparkCAD no longer accepts it (your access
was removed or your password changed); then the card asks again and your unsaved changes stay. A Read-only login is
never remembered. The vault also refuses non-Engineers on every call, so this is the
second lock. The vault records who took each number and who saved (the platform user, not the PC user). What the add-in says when the
vault says no:

| Vault answer | Message |
|---|---|
| wrong email or password | the vault did not accept that email or password |
| too many failed logins | try again in a few minutes |
| not logged in, or the session ended | the vault wants you to log in first |
| not a sparkCAD Engineer, bad kind, a draft, a file made from another model | the vault's own reason |
| a kind has run out (past `-9999`) | No part numbers left for that kind |
| sparkCAD older than migration 0211 | the vault has no scad_addin_save call yet |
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
`Fusion360.exe` with the script. The hidden `bom.json` uses SR Export's code, found in the `SRExport` folder beside
`SRDrawing` in the same clone.
