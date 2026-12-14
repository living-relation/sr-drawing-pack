# SR BOM

> **Joined into sr-drawing-pack (ADR-138, 2026-12-14).** This add-in now ships in the one SR Tools package. Install and update steps here are out of date: follow the sr-drawing-pack [README](../../../README.md). Kept for history.


A Spark Robotic Fusion add-in that counts components, lets you edit part number, description and
material by hand, writes those fields back, and exports a BOM to CSV and Excel plus a report of
anything blocked or still empty.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## How this add-in is installed

**SR BOM loads straight from this repo's clone** (a Fusion link, no copy and no junction), so a `git pull` updates what Fusion loads. Fusion must load the `SRBom` folder inside this repo, not the repo root, and only once.

Fusion does not pick up new code until the add-in restarts: restart Fusion, or press **Shift+S**, open **Add-Ins**, and **Stop** then **Run**.

To update, double-click `pull.cmd` in the repo folder. It runs `git pull --ff-only` on this clone only, then reminds you to restart the add-in. Nothing updates on its own: Fusion does not check add-ins for updates, so pull, then restart the add-in.

To add it, in Fusion press **Shift+S**, click the **+** at the top of the Scripts and Add-Ins list, choose **Script or add-in from device**, and pick the `SRBom` folder in this clone. Then select **SR BOM**, tick **Run on Startup**, and click **Run**.

Do not also put a junction or a copy of `SRBom` in Fusion's `API\AddIns` folder. Fusion follows a junction to the clone and lists the add-in a second time, so it loads twice (seen 2026-11-30). To remove it, select it and use **Unlink**; the clone is not deleted. Agents follow [`skills/fusion-addin-install/SKILL.md`](skills/fusion-addin-install/SKILL.md) for every install, update or removal.

## Features

- **Toolbar button** "SR BOM" on the **SR Tools** tab in the Design workspace (its own panel, nowhere else).
- Counts every component (pieces per part) in one of three styles: top level, indented, or parts only.
- The table can be edited by hand. **Apply + export** writes Fusion-writable fields back onto the components, then saves `<design>_BOM.csv`, `<design>_BOM.xlsx` and `<design>_BOM_report.txt`.
- BOM columns: Item, QTY, Part Number, Part Description and Material. Component name, vendor, vendor part number and notes are not offered.
- Linked (external) components are read-only; the report lists them. A material name must match a library material exactly, or the report lists it as blocked.

## Requirements

- Autodesk Fusion
- No extra Python packages (the Excel export is written with the standard library)

## Install

1. Clone this repo and keep the folder on disk.
2. Add it in Fusion from the clone as described in [How this add-in is installed](#how-this-add-in-is-installed) (**+** > **Script or add-in from device**). Do not copy or junction the folder into AddIns.
3. In Fusion, press **Shift+S**, open the **Add-Ins** tab, select **SR BOM**, tick **Run on Startup**, and click **Run**. After a later `git pull`, restart the add-in the same way (**Stop**, then **Run**) or restart Fusion.
4. The button shows up on the SR Tools tab; see [Where the buttons go](#where-the-buttons-go).

Settings (last folder, checked columns, BOM style) are saved in `%APPDATA%\SRBom\`.

See [docs/install.md](docs/install.md) for the full steps, including uninstall.

## Where the buttons go

The **SR BOM** button goes in one place only: the **SR Tools** tab in the Design workspace. Each button has its own panel on that tab, named after the button, so the name shows under the icon. Nothing is placed anywhere while the add-in is not running; stopping the add-in removes its buttons, and the SR Tools tab goes away when no SR add-in is running. No other panel, tab or toolbar gets a button. Older versions also put buttons on the Add-Ins, Make and Insert panels and read a `panels.json` setting; both are gone, and an old `panels.json` file is ignored.

## Usage

Open a design, click **SR BOM**, edit the table if needed, then **Apply + export**. See [docs/usage.md](docs/usage.md) for styles and columns.

## Documentation

- [Overview](docs/overview.md)
- [Install](docs/install.md)
- [Usage](docs/usage.md)
- [Development](docs/development.md)
- [Documentation index](docs/README.md)

## Development

```
python tools/check.py
```

CI runs the same check. `dev/fusion_smoke.py` is a live test that runs inside Fusion. See [docs/development.md](docs/development.md).

## Contributing

Work on a branch and open a pull request against `main`. Update `docs/` when behavior changes. See [docs/development.md](docs/development.md) and [AGENTS.md](AGENTS.md).

## License

This project is licensed under the [MIT License](LICENSE). Copyright (c) 2026 Spark Robotic.
