# SR Drawing

A Spark Robotic Fusion add-in with one button, **SR Drawing**: it makes a drawing of the active design with
this repo's engine and opens it in the drawing editor (ADR-072). It does not use Fusion's own drawings.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE-sr-drawing-pdf)

## How this add-in is installed

**SR Drawing loads straight from this repo's clone** (a Fusion link, no copy and no junction), so a `git pull` updates what Fusion loads. Fusion must load the `SRDrawing` folder inside this repo, not the repo root, and only once.

Fusion does not pick up new code until the add-in restarts: restart Fusion, or press **Shift+S**, open **Add-Ins**, and **Stop** then **Run**.

SR Tools updates itself (ADR-159). While Fusion is open it downloads the latest version in the background; once Fusion and the drawing editor are closed it checks once more and switches to the newest one, so the next Fusion start has it. If updating fails for three days, Fusion says so at start and tells you what to do: close Fusion, double-click `pull.cmd` in the repo folder (it runs `git pull --ff-only` on this clone only), and start Fusion again. Use `pull.cmd` the same way to update at once.

To add it, in Fusion press **Shift+S**, click the **+** at the top of the Scripts and Add-Ins list, choose **Script or add-in from device**, and pick the `SRDrawing` folder in this clone. Then select **SR Drawing**, tick **Run on Startup**, and click **Run**.

That one link installs the whole SR Tools package (ADR-138): on its first start SR Drawing adds **SR Export**, **SR BOM** and **SR Fastener** from the same clone, sets them to run on startup and runs them. Do not link those three yourself.

Do not also put a junction or a copy of `SRDrawing` in Fusion's `API\AddIns` folder. Fusion follows a junction to the clone and lists the add-in a second time, so it loads twice (seen 2026-11-30). To remove it, select it and use **Unlink**; the clone is not deleted. Agents follow [`skills/fusion-addin-install/SKILL.md`](../../skills/fusion-addin-install/SKILL.md) for every install, update or removal.

## Features

- **Toolbar button** "SR Drawing" on the **SR Tools** tab in the Design workspace (its own panel, nowhere else). It is the add-in's only button.
- One click: automatic part numbers for blank made parts, drawing checks, model read, sheet build, then the drawing editor opens. Problems show under **Drawing checks** in the editor.
- **Save to vault** is a button inside the editor, pressed when the drawing is ready.

## Requirements

- Autodesk Fusion

## Install

1. Clone this repo and keep the folder on disk.
2. Add it in Fusion from the clone as described in [How this add-in is installed](#how-this-add-in-is-installed) (**+** > **Script or add-in from device**). Do not copy or junction the folder into AddIns.
3. In Fusion, press **Shift+S**, open the **Add-Ins** tab, select **SR Drawing**, tick **Run on Startup**, and click **Run**. After a later `git pull`, restart the add-in the same way (**Stop**, then **Run**) or restart Fusion.
4. The button shows up on the SR Tools tab; see [Where the buttons go](#where-the-buttons-go).

See [docs/install.md](install.md) for the full steps, including uninstall.

## Where the buttons go

The add-in has one button, **SR Drawing** (ADR-072). It goes in one place only: the **SR Tools** tab in the Design workspace. Each button has its own panel on that tab, named after the button, so the name shows under the icon. Nothing is placed anywhere while the add-in is not running; stopping the add-in removes its buttons, and the SR Tools tab goes away when no SR add-in is running. No other panel, tab or toolbar gets a button. Older versions also put buttons on the Add-Ins, Make and Insert panels and read a `panels.json` setting; both are gone, and an old `panels.json` file is ignored.

## Usage

Open a design and click **SR Drawing**. One click makes the drawing with our engine and opens the drawing editor; part numbers, the drawing checks and the model read run automatically in a fixed order, and Save to vault is a button inside the editor (ADR-072). See [docs/usage.md](usage.md).

If the active document is not a design, the add-in asks you to open one and does nothing else. Each read step is its own Fusion event and stays short, so Fusion stays usable.

The engine (`sheet2d`) draws the 11x17 frame, title block, rev table, BOM, notes, and balloons, and writes a PDF. The same commands are what an agent calls. See [Sheet editor](sheet-editor.md). To click through a sample drawing in the drawing editor on this computer, run `python SRDrawing/drawing_editor/server.py --sample` and open http://127.0.0.1:8770/ . See [Development](development.md).

## Documentation

- [Overview](overview.md)
- [Install](install.md)
- [Usage](usage.md)
- [Development](development.md)
- [Sheet editor](sheet-editor.md)
- [Documentation index](README.md)

## Development

```
python tools/check.py
```

CI runs the same check. `dev/fusion_smoke.py` is a live test that runs inside Fusion. See [docs/development.md](development.md).

## Contributing

Work on a branch and open a pull request against `main`. Update `docs/` when behavior changes. See [docs/development.md](development.md) and [AGENTS.md](AGENTS.md).

## License

This project is licensed under the [MIT License](LICENSE-sr-drawing-pdf). Copyright (c) 2026 Spark Robotic.
