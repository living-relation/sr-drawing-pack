# Overview

SR Drawing is a Spark Robotic add-in for Autodesk Fusion with one button. It makes a drawing of the active
design with this repo's engine and opens it in the drawing editor (ADR-072). Fusion's own drawings are not used.

It is part of the Spark Robotic (SR-) tool set for Fusion. Its button sits on the SR Tools tab while the add-in runs.

## Features

- One click, no dialog (except the sparkCAD sign-in once per Fusion session with a real vault; the editor opens
  only for sparkCAD Engineers to edit, ADR-128).
- Automatic, in a fixed order: vault part numbers for blank made parts, drawing checks, the model read for the
  views, then the sheet is built outside Fusion and the editor opens. Problems show under **Drawing checks**.
- Views, title block, parts list and balloons come from the engine (`sheet2d`).
- **Save to vault** is a button inside the editor, pressed by the engineer when the drawing is ready.

## Requirements

- Autodesk Fusion (the add-in was written against Fusion 360 v2703 and later), Git, a sparkCAD Engineer login and
  `vault.json`: see [Install](install.md)

## Sheet editor library

`sheet2d` is the size B (11x17) sheet engine behind the button and the editor. Sheets, the title block, the rev
log, the BOM, balloons, and notes are one command API on a JSON drawing. See [Sheet editor](sheet-editor.md).

## Further reading

- [Install](install.md)
- [Usage](usage.md)
- [Development](development.md)
