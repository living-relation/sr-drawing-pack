# Team guide: SR Fusion add-ins

> **Joined into sr-drawing-pack (ADR-138, 2026-12-14).** This add-in now ships in the one SR Tools package. Install and update steps here are out of date: follow the sr-drawing-pack [README](../../../README.md). Kept for history.


Checked 24 Nov 2026. Facts below come from each repo's README, `.manifest`, and toolbar code on `main`, plus the Autodesk and GitHub pages linked at the bottom. This guide was not clicked through in a live Fusion window. Items that could not be confirmed are marked **unverified**. The SR Drawing rows and the button rules were updated 30 Nov 2026.

## TL;DR

1. The four add-ins are public. Clone each repo into `%USERPROFILE%\projects\active\<repo>`.
2. In Fusion, press **Shift+S**, click **+** > **Script or add-in from device**, and pick the add-in folder inside each clone (for example `sr-bom\SRBom`). No junction and no copy in AddIns.
3. In Fusion, press **Shift+S**. Open the **Add-Ins** tab, tick **Run on Startup**, and click **Run**.
4. Buttons are in the **Design** workspace. Pin one with the three dots, then **Pin to Toolbar**.
5. To update a clone, double-click `pull.cmd` (or `git pull --ff-only`), then restart Fusion or Stop and Run the add-in.

## The add-ins

| Add-in | One line | Repo | Folder Fusion loads |
|---|---|---|---|
| SR Fastener | Places screws, nuts, and washers on hole edges and fills the BOM fields. | [sr-fastener](https://github.com/living-relation/sr-fastener) | `SRFastener` |
| SR BOM | Counts parts, fills part number, description, and material, and exports CSV and Excel. | [sr-bom](https://github.com/living-relation/sr-bom) | `SRBom` |
| SR Export | Exports STEP, F3D, STL, 3MF, IGES, SAT, and DXF in one click. | [sr-export](https://github.com/living-relation/sr-export) | `SRExport` |
| SR Drawing | Makes a drawing of the active design with the SR drawing engine and opens it in the drawing editor; Save to vault is inside the editor. | [sr-drawing-pack](https://github.com/living-relation/sr-drawing-pack) | `SRDrawing` |

Each manifest `"type"` is `addin`. Each button name below is the command name the code registers.

### SR Fastener

- Button: **SR Fastener** (command id `srFastenerInsertCmd`).
- Design workspace, **SR Tools** tab, on its own panel. Nowhere else (see [Where SR Tools shows up](#where-sr-tools-shows-up)).
- Full notes: [README](https://github.com/living-relation/sr-fastener/blob/main/README.md).

### SR BOM

- Button: **SR BOM** (command id `srBomCmd`).
- Design workspace, **SR Tools** tab, on its own panel. Nowhere else.
- Full notes: [README](https://github.com/living-relation/sr-bom/blob/main/README.md).

### SR Export

- Button: **SR Export** (command id `srExportCmd`).
- Design workspace, **SR Tools** tab, on its own panel. Nowhere else.
- Full notes: [README](https://github.com/living-relation/sr-export/blob/main/README.md).

### SR Drawing

- Button: **SR Drawing** (command id `srDrawingCmd`). It is this add-in's only button (sr-drawing-pack ADR-072).
- Design workspace, **SR Tools** tab, on its own panel. Nowhere else.
- One click: part numbers for new made parts, drawing checks and the model read run automatically, then the drawing editor opens. Problems show under **Drawing checks** in the editor. **Save to vault** is a button inside the editor. Fusion's own drawings are not used.
- The repo used to be `sr-drawing-pdf` (folder `SRDrawingPDF`, button **SR Drawing PDF**). That repo is archived; the add-in now lives in `sr-drawing-pack`.
- Full notes: [README](https://github.com/living-relation/sr-drawing-pack/blob/main/docs/engine/ADDIN-README.md).

### Where SR Tools shows up

Every SR button goes in one place only: the **SR Tools** tab (tab id `SRToolsTab`) in the Design workspace.

- Whichever SR add-in starts first creates the tab; the others reuse it.
- Each button has its own panel on the tab, named after the button, so the name shows under the icon. Fusion has no text option for a toolbar button; the panel name is the only text it shows.
- The button is pinned on its panel by default (`isPromotedByDefault`). Fusion keeps your later pin or unpin.
- Nothing is placed while an add-in is not running. Stopping an add-in removes its buttons and panels; the tab goes when no SR panel is left.
- No Add-Ins, Make, Insert or other panel, no other tab and no quick-access toolbar gets an SR button. The old `panels.json` settings are ignored.

### Button rules for every SR add-in (Daniel, 30 Nov 2026)

- One toolbar button per add-in, on the SR Tools tab only, unless Daniel asks for another one by name.
- Workflow steps (numbering, checks, reads, exports a tool needs) are automatic and internal, in a fixed order. Never separate buttons, so nothing can run out of order.
- A new user-facing button, command or dialog needs Daniel's explicit OK first.
- Never build a second path to the same result (for example a drawing on Fusion's drawing engine beside the SR engine). Flag any overlap or duplicate path to Daniel at once.

## Not an add-in

This repo exists and is public. It is not a Fusion add-in, so there is nothing to link in Fusion.

- **[sr-cadlib](https://github.com/living-relation/sr-cadlib)** is a Python helper library for scripts that drive Fusion. Its README says it is not a Fusion add-in. There is no `.manifest` in the repo.
These five `sr-*` repos on [github.com/living-relation](https://github.com/living-relation) are the ones in use; `sr-drawing-pdf` is archived (30 Nov 2026).

## Access

All five repos are **public** (checked 24 Nov 2026). A public repo can be cloned without being added as a collaborator.

If a repo is made private later, you need access to the **living-relation** GitHub account before clone or Download ZIP will work. Ask Daniel for that access.

## Install with Git (Windows)

Use **Command Prompt** for the clone steps. A normal window is enough; do not use "Run as administrator".

Git for Windows must already be installed. Check:

```
git --version
```

If that fails, use [Install without Git](#install-without-git) below.

1. Make the projects folder. If Command Prompt says it already exists, go to the next step.

```
mkdir "%USERPROFILE%\projects\active"
```

2. Go there.

```
cd /d "%USERPROFILE%\projects\active"
```

3. Clone each add-in you want. Skip a line if that folder is already there.

```
git clone https://github.com/living-relation/sr-fastener.git
```

```
git clone https://github.com/living-relation/sr-bom.git
```

```
git clone https://github.com/living-relation/sr-export.git
```

```
git clone https://github.com/living-relation/sr-drawing-pack.git
```

4. In Fusion, press **Shift+S** to open **Scripts and Add-Ins**. Click the **+** at the top of the list, choose **Script or add-in from device**, and pick the add-in folder inside the clone (the folder with the `.manifest` file, not the repo root):

| Repo clone | Folder to pick |
|---|---|
| `sr-fastener` | `SRFastener` |
| `sr-bom` | `SRBom` |
| `sr-export` | `SRExport` |
| `sr-drawing-pack` | `SRDrawing` |

Fusion remembers each link and loads the add-in straight from the clone, so `git pull` updates it. ([Autodesk: Linking Scripts and Add-Ins](https://help.autodesk.com/view/fusion360/ENU/?guid=GUID-9701BBA7-EC0E-4016-A9C8-964AA4838954).)

Do not also make a junction (`mklink /J`) or a copy of these folders in Fusion's `API\AddIns` folder. Fusion follows a junction to the clone and lists the add-in a second time, so it loads twice (seen on two PCs, 30 Nov 2026). Older versions of this guide used junctions; if you have one, delete only the junction (`rmdir "%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\SRBom"`, no `/s`) and keep the link. To remove an add-in, select it and use **Unlink**; the clone is not deleted. Agents follow each repo's `skills/fusion-addin-install/SKILL.md`.

## Install without Git

A ZIP copy does not follow `git pull`. You download a new ZIP when you want an update, replace the folder, then restart the add-in.

GitHub: open the repo, click **Code**, then **Download ZIP**. ([GitHub docs](https://docs.github.com/en/repositories/working-with-files/using-files/downloading-source-code-archives).)

1. Unzip. The top folder is named from the repo and the branch. For `main`, that is usually `sr-fastener-main`, `sr-bom-main`, `sr-export-main`, or `sr-drawing-pack-main`. The exact zip-root name was not opened in this check, so confirm the folder you see.
2. Copy the inner add-in folder (the one that contains the `.manifest` file) into Fusion's AddIns folder. The copy's name must be the add-in folder name.

| Usual zip top folder | Copy this inner folder | Into AddIns as |
|---|---|---|
| `sr-fastener-main` | `SRFastener` | `SRFastener` |
| `sr-bom-main` | `SRBom` | `SRBom` |
| `sr-export-main` | `SRExport` | `SRExport` |
| `sr-drawing-pack-main` | `SRDrawing` | `SRDrawing` |

Example destination:

`%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\SRFastener`

Copy that inner folder. Leave the repo root (README, `tests`, `tools`) out of AddIns. Fusion looks for the `.manifest` in the folder you place there.

## Turn the add-in on

Each manifest already sets `runOnStartup` to true. Still confirm the checkbox once.

1. Start Fusion.
2. Press **Shift+S**. Autodesk's shortcut list names this **Scripts and Add-ins**. The API guide names the dialog **Scripts and Add-Ins**.
3. Open the **Add-Ins** tab.
4. Select the add-in. The READMEs say the rows are **SR Fastener**, **SR BOM**, **SR Export**, and **SR Drawing**. The folders are `SRFastener`, `SRBom`, `SRExport`, and `SRDrawing`. The exact words in the list were **unverified** here. If you see the folder name, pick that row.
5. Tick **Run on Startup**.
6. Click **Run**.

A Dec 2025 Autodesk article describes a different screen: Utilities tab, **Add-ins**, then a filter named **run on startup**. If you see that screen, tick the add-in there. ([How to disable the automatic launch of a Fusion App/Add-ins](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/How-to-disable-the-automatic-launch-of-a-Fusion-360-app.html).)

To load new code later: restart Fusion, or press **Shift+S**, open **Add-Ins**, click **Stop**, then **Run**. The API guide uses those button names.

## Update

Fusion does not check these add-ins for updates.

**Clone (keeps updating):** in that repo folder, double-click `pull.cmd`. It runs `git pull --ff-only` for that clone only, then tells you to restart the add-in. Or, in Command Prompt, one repo at a time:

```
cd /d "%USERPROFILE%\projects\active\sr-fastener"
```

```
git pull --ff-only
```

Repeat the `cd` and `git pull --ff-only` in `sr-bom`, `sr-export`, and `sr-drawing-pack` if you installed them. Then restart Fusion, or Stop and Run each add-in.

**ZIP copy:** download a new ZIP, replace that add-in folder in AddIns, then Stop and Run. The old copy stays on disk until you replace it.

## Pin a button and set a shortcut

Open the **Design** workspace. Use the panel list in [The add-ins](#the-add-ins). Open the panel drop-down if the button is not already on the panel face.

Autodesk's help (10 Aug 2026) says:

1. Open the drop-down for that menu section.
2. Hover the command. Three dots appear to the right of the name.
3. Click the three dots.
4. Check **Pin to Toolbar**.

Uncheck **Pin to Toolbar** to take it back off the panel face. ([How to edit the toolbar in Autodesk Fusion](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/How-to-edit-the-toolbar-in-Fusion-360.html).)

A 13 Nov 2024 Autodesk article says the same three-dot menu also has **Pin to Shortcuts** and **Change keyboard shortcut**. ([How to customize menus in Fusion](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/How-to-customize-menus-in-Fusion-360.html).)

A 23 Jun 2026 Autodesk article spells the keyboard item **Change keyboard Shortcuts** (capital S). Steps there: hover, three dots, click that item, type the key, click **OK**. ([How to search and set custom shortcut commands](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/How-to-set-the-custom-shortcut-to-various-commands-in-Fusion-360.html).)

Search names to type: `SR Fastener`, `SR BOM`, `SR Export`, `SR Drawing`.

### S key

Autodesk's shortcut list calls **S** the **Model Toolbox**.

Get Started help:

1. Click the canvas.
2. Press **S**.
3. In the Search box, type the command name.
4. Place the pointer over the command and click **Add to Shortcuts**.

([Perform basic tasks](https://help.autodesk.com/cloudhelp/ENU/Fusion-GetStarted/files/GS-BASIC-OPERATIONS.htm).)

The 23 Jun 2026 shortcut article describes this differently: press **S**, type the command, hover until an **arrow** shows, then click the arrow. It does not use the words "Add to Shortcuts" or "pin". If you see an arrow, click that.

The word **Promote** is what the add-in code calls pinning (`isPromoted` in SR Fastener, `isPromotedByDefault` in the other three). A menu item named Promote was **not** found in the Autodesk pages above.

## Sources

- [Creating a Script or Add-In](https://help.autodesk.com/view/fusion360/ENU/?guid=GUID-9701BBA7-EC0E-4016-A9C8-964AA4838954) (dialog name, Add-Ins tab, Run on Startup, Run, Stop, both AddIns folder paths)
- [Python-specific API notes](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/PythonSpecific_UM.htm) (Run on Startup checkbox, Stop)
- [Fusion keyboard shortcuts reference](https://help.autodesk.com/view/fusion360/ENU/?guid=GUID-F0491540-0324-470A-B651-2238D0EFAC30) (Shift+S = Scripts and Add-ins, S = Model Toolbox)
- [Using Samples from GitHub](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/UsingSamplesFromGitHub_UM.htm) (AddIns folder without "360", Download ZIP)
- Toolbar, shortcuts, and startup articles linked in the sections above

## Unverified

- No live Fusion window was used. On-screen tab titles, the Add-Ins list label (spaced name vs folder name), and which AddIns folder your Fusion reads first were not clicked.
- Whether **Add-ins** sits under **Utilities** or **Manage** on your build. The code comment says both happen.
- A menu item named **Promote**. Autodesk's pages say **Pin to Toolbar**.
- The S-key control: **Add to Shortcuts** (Get Started) vs an **arrow** (23 Jun 2026 support article).
- The exact Download ZIP root folder name (`sr-fastener-main` and the others). GitHub names that folder from the repo and branch. The archives were not unzipped in this check.
- The keyboard-menu spelling: **Change keyboard shortcut** (13 Nov 2024) vs **Change keyboard Shortcuts** (23 Jun 2026).
