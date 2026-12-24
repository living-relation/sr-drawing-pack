# Overview

SR BOM is a Spark Robotic add-in for Autodesk Fusion. It counts components in the active design,
lets you edit bill-of-materials fields by hand, writes those fields back, and exports CSV and
Excel plus a report of anything blocked or still empty.

It is part of the Spark Robotic (SR-) tool set for Fusion.

## Features

- A toolbar button named **SR BOM** on the **SR Tools** tab in the Design workspace, and nowhere else.
- Three BOM styles: top level, indented (layered), or parts only.
- Columns: Item, QTY, Part Number, Part Description, MFR P/N and Material. Component name, vendor and notes are not offered.
- The table is generated from the model, by SR Drawing's own rules (ADR-314).
- Editable fields: part number, description, MFR P/N and material. What you change is written to the Fusion components.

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
