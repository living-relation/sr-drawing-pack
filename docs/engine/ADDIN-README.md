# SR Drawing

A Spark Robotic Fusion add-in with one button, **SR Drawing**: it makes a drawing of the active design with
this repo's engine and opens it in the drawing editor (ADR-072). It does not use Fusion's own drawings.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE-sr-drawing-pdf)

## How this add-in is installed

Follow [Install](install.md), the one install guide: `SR-Tools-Setup.cmd` does it (ADR-225): Git, a clone of this repo, `vault.json`, then one link in Fusion to the
`SRDrawing` folder of that clone (never the repo root, a zip, a copy or a junction). That one link installs the whole
SR Tools package (ADR-138): on its first start SR Drawing adds **SR Export**, **SR BOM** and **SR Fastener** from the same
clone. The clone updates itself after Fusion closes (ADR-159). Agents follow
[`skills/fusion-addin-install/SKILL.md`](../../skills/fusion-addin-install/SKILL.md) for every install, update or removal.

## Features

- **Toolbar button** "SR Drawing" on the **SR Tools** tab in the Design workspace (its own panel, nowhere else). It is the add-in's only button.
- One click: automatic part numbers for blank made parts, drawing checks, model read, sheet build, then the drawing editor opens. Problems show under **Drawing checks** in the editor.
- **Save to vault** is a button inside the editor, pressed when the drawing is ready.

## Where the buttons go

The add-in has one button, **SR Drawing** (ADR-072). It goes in one place only: the **SR Tools** tab in the Design workspace. Each button has its own panel on that tab, named after the button, so the name shows under the icon. Nothing is placed anywhere while the add-in is not running; stopping the add-in removes its buttons, and the SR Tools tab goes away when no SR add-in is running. No other panel, tab or toolbar gets a button. Older versions also put buttons on the Add-Ins, Make and Insert panels and read a `panels.json` setting; both are gone, and an old `panels.json` file is ignored.

## Usage

Open a design and click **SR Drawing**. One click makes the drawing with our engine and opens the drawing editor; part numbers, the drawing checks and the model read run automatically in a fixed order, and Save to vault is a button inside the editor (ADR-072). See [Usage](usage.md).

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

CI runs the same check. `dev/fusion_smoke.py` is a live test that runs inside Fusion. See [Development](development.md).

## Contributing

Work on a branch and open a pull request against `main`. Update `docs/` when behavior changes. See [Development](development.md) and [AGENTS.md](../../AGENTS.md).

## License

This project is licensed under the [MIT License](LICENSE-sr-drawing-pdf). Copyright (c) 2026 Spark Robotic.
