# Overview

SR BOM is a Spark Robotic add-in for Autodesk Fusion. It counts components in the active design,
lets you edit bill-of-materials fields by hand, writes those fields back, and exports CSV and
Excel plus a report of anything blocked or still empty.

It is part of the Spark Robotic (SR-) tool set for Fusion.

## Features

- A toolbar button named **SR BOM** on the **SR Tools** tab in the Design workspace, and nowhere else.
- Three BOM styles: top level, indented (layered), or parts only.
- Columns: Item, QTY, Part Number, Part Description and Material. Component name, vendor, vendor part number and notes are not offered.
- Editable fields: part number, description and material.
- The table is generated from the model. You can edit part number, description and material by hand.
- Part number, description and material are written to the Fusion components.

Linked (external) components are read-only; the report lists them. A material name must match a name in your material libraries exactly, or the report lists it as blocked.

## Requirements

- Autodesk Fusion
- No extra Python packages

## Settings

The last output folder, selected columns, and BOM style are saved in `%APPDATA%\SRBom\`.

## Further reading

- [Install](install.md)
- [Usage](usage.md)
- [Development](development.md)
