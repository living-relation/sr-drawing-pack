# Usage

## Before you start

1. Install the add-in as described in [Install](install.md).
2. Open the Fusion design you want to work with.

## Run

Click **SR BOM** on the **SR Tools** tab in the Design workspace. The dialog lists the current assembly.

- **BOM style:** Top level (root's direct children, quantity per assembly), Indented (every level, item numbers such as 1, 1.1, 1.1.1), or Parts only (leaf parts, total quantity across the assembly).
- **Columns:** Choose which columns appear. Item and QTY are counted automatically and are not editable.
- The table is generated from the model. You can edit part number, description and material by hand.
- **Apply + export** writes Fusion-writable fields back onto the components, then saves the export files in the folder you pick.

## Export files

In the output folder, named after the design (Fusion's ` v12` suffix dropped):

- `<design>_BOM.csv`
- `<design>_BOM.xlsx`
- `<design>_BOM_report.txt` — anything blocked, and anything still empty

If no design is open, the add-in asks you to open one first.

## Limits and known issues

- Linked (external) components cannot be edited here; the report tells you to edit them in their own design.
- A material must match a library name exactly, or it is reported as blocked.
