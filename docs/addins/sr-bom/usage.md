# Usage

## Before you start

1. Install the add-in as described in [Install](install.md).
2. Open the Fusion design you want to work with.

## Run

Click **SR BOM** on the **SR Tools** tab in the Design workspace. The dialog lists the current assembly.

- **BOM style:** Top level (root's direct children, quantity per assembly), Indented (every level, item numbers such as 1, 1.1, 1.1.1), or Parts only (every part, total quantity across the assembly).
- **Columns:** Choose which columns appear. Item and QTY are counted automatically and are not editable.
- The table is generated from the model, by the same rules as SR Drawing's BOM (ADR-317). You can edit part number, description, MFR P/N and
  material by hand. Fusion keeps one number per part: a Spark number shows under Part Number, a maker's under MFR P/N.
- One part number is one row. The line above the table says how many rows have no part number or no description.
- **Apply + export** writes the cells you changed onto the parts, then saves the export files in the folder you pick.

## Export files

In the output folder, named after the design (Fusion's ` v12` suffix dropped):

- `<design>_BOM.csv`
- `<design>_BOM.xlsx`
- `<design>_BOM_report.txt` — anything blocked, anything still empty, and checks: one number on parts that differ, a solid beside parts,
  equal solids under different numbers

A missing number or description prints as NO PART NUMBER or NO DESCRIPTION.

If no design is open, the add-in asks you to open one first. If a part's Fusion file was deleted, it names that part and stops.

## Limits and known issues

- Linked (external) components cannot be edited here; the report tells you to edit them in their own design.
- A material must match a library name exactly, or it is reported as blocked.
- The message after **Apply + export** names each part that was not written and why (five at most, the rest is in the report). A copied file that
  just got its own part number takes the other cells a minute later: open SR BOM again and type them again.
