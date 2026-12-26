# Hand-over JSON v2 (`<name>.sparkcad.json`)

The record the drawing tool hands to the receiving vault (SPEC "Interfaces"), one per item. The IAP sparkCAD vault
receives it as is (`scad_addin_save`, ADR-107); the schema itself does not depend on a vault. The `sparkcad` in the schema value and file name is a fixed
contract label, not a choice of vault. It is built when the engineer presses **Save to vault** in the drawing editor, and written into the package folder (ADR-072). The engineer never sees it as a step.
Code: `SRDrawing/srdp_lifecycle/handover.py` (build, validate, write). Tests: `tests/test_lifecycle_*.py`.

`<name>` is the item's vault part number (for example `ASY-0012`). A design with no vault number yet uses the
design name; such a record is a draft and cannot be saved to the vault (ADR-058).

## Fields

| Field | Type | Meaning |
|---|---|---|
| `schema` | string | Always `sparkcad-handover` |
| `schema_version` | int | `2` (v1 was the draft record of `research/render-tests/xq_sheet.py`) |
| `engine_version` | string | The SR Drawing engine that built the record, from `SRDrawing/VERSION` (`0.1.0`, or `0.2.0-dev` between releases; ADR-115). An extra key: older records lack it and stay v2 |
| `kind` | string or null | `PRT`, `SUB`, `ASY`, `CBL` or `WIR` (ADR-058, ADR-064); null if the top item is not a made item |
| `part_number` | string | Vault number `KIND-####`; `""` when the component has none (Fusion's own defaults, the component name or a creation time stamp, count as none) |
| `description` | string | Fusion component description |
| `rev` | string | `""` until the vault approves a rev (ADR-011: drafts have no rev; the vault stamps it) |
| `status` | string | `ready` or `draft` |
| `draft_reasons` | list of strings | Why it is a draft: `item has no vault part number`, `a made child has no vault part number` |
| `render_mode` | string | `Exact Lines` or `Quick Look` (ADR-052), from the add-in settings (`lifecycle.json`) |
| `step_sha256` | string | sha256 of the STEP Fusion exported (AP214): the item's fingerprint (ADR-060). The AP242 copy never changes it (ADR-076) |
| `model_sha256` | string | sha256 of the STEP's geometry alone, without names and dates, so two exports of one unchanged model give the same value (ADR-200). sparkCAD warns when another item already has it. An extra key: older records lack it and stay v2 |
| `shape_sha256` | string | One value for the measured shape (ADR-342): every face's kind, area, middle and spread, whatever the colors and however it was built. Two records with the same value hold the same shape in the same place. Left out when a face could not be read or measured: unknown, never "the same" |
| `step_protocol` | string or null | `AP242`, `AP214` or `AP203` of that fingerprinted STEP, read from the STEP header's `FILE_SCHEMA`; null if the header does not say. Fusion's own export writes AP214 and has no setting for AP242 (RESEARCH 2026-11-30) |
| `purchased` | list | `[{name, number}]`: the parts of this item counted as purchased only because Fusion's Part Number holds a number that is not a vault number (ADR-232); SR Fastener and named hardware are left out. sparkCAD shows the list at Submit and to the approver. A maker's number typed over Fusion's on the drawing's BOM is the `number` here and the `part_number` of the bought child; Fusion's own is then in the extra key `fusion_number` (ADR-307). An extra key: older records lack it and stay v2 |
| `material` | string | A made part's material as Fusion names it, once an engineer chose it (ADR-224); `""` for Fusion's default material, which wipes nothing on the Data Card (ADR-318); left out for an assembly. It replaces the one on sparkCAD's Data Card (ADR-260). An extra key: older records lack it and stay v2 |
| `files` | list | Every file of the item, see below |
| `children` | list | Direct children of the item, see below |
| `letter_reason` | string | Why this change takes a full rev letter, as SR Drawing found it by comparing with the released drawing (ADR-319): a comma list of `finish`, `tolerance`, `note`, `process`, `thread`, `flat`, `weld`; or `clerical` (layout and spelling only); or `unknown` (no released drawing to compare with). The question to `scad_addin_next_rev` always says `clerical`: it asks only what sparkCAD finds itself |
| `letter_words` | list, optional | Only with `clerical`: `[{"was", "now"}]`, the words the engineer said are only spelling, for the approver |
| `threads` | list, optional | A made part's threads as Fusion says them: `[{"size", "dia_mm", "internal", "depth_mm" or null, "qty"}]`. Left out when they could not all be read: unknown, never "none" (ADR-319) |
| `flat` | object, optional | Sheet metal: `{"k", "radius_mm", "thickness_mm"}` from Fusion (ADR-319) |
| `part_type` | string, optional | sparkCAD Part type key: `part`, `assembly` or `cable`, or one sparkCAD adds (ADR-166; sparkCAD's list, ADR-109). sparkCAD sets it on the item when it is in its list for the item's kind; left out = keep the item's type (or the kind's default) |
| `shop_files` | string, optional | Save to vault's answer: `attached` (made with this save) or `none` (not needed) (ADR-311); left out = no part. Older records may say `later` |
| `made_inside` | string, optional | The assembly whose Fusion file holds this part, for a part with no design file of its own (ADR-184). sparkCAD's History says it too (`Saved from inside ASY-0007`), which is how the add-in finds it back |
| `model_read` | object, optional | With `made_inside`: Fusion's read of the part and its component records, from which Open from vault makes the first drawing |
| `model_size` | object, optional | What Fusion measures on the item: `{volume_mm3, area_mm2, center_mm: [x, y, z]}`. sparkCAD compares it with the `model_size` an assembly's row carries for this part (ADR-202) |
| `drawing_source` | string or null | File name of the editable drawing file; null until the engine writes one (its format: `docs/engine/srdrawing-schema.md`, owned by the engine) |
| `stamp_map` | object, optional | Where the vault writes REV, APPROVED BY and DATE (the approval date) into the PDF at approval (ADR-126, ADR-306): `{version: 1, unit: "pt", origin: "bottom-left", pages: [{page, width, height, fields: {rev|approved|date|drawn: {box: [x, y, w, h], center: [x, y], max_width, size, bold, blank}}}]}`; `date` also has `format` `yyyy-mm-dd`, and sheet 1 also has `revdate`, the DATE cell of the rev row being released (dd/mm/yy). `part_number` (every sheet, ADR-319) has `text`, the number the PDF prints, and is never stamped. `drawn` is never stamped: `blank` true means the initials are missing. A map without `date` comes from an older SR Drawing whose PDF prints the day it was drawn there. It is built by `sheet2d/stampmap.py` from the drawing's own format. Every save writes it again; a record without it is stamped with the vault's fallback line |
| `fusion_file` | string, optional | Fusion's own id of the file the model came from, so sparkCAD can tell a Save As copy that still carries this number (ADR-203) |
| `fusion_version` | int, optional | The version number of that Fusion file the model was read from, so Open from vault can open the model at the version the vault holds (ADR-303). An extra key: older records lack it and stay v2 |
| `fusion_unsaved` | true, optional | The model had changes not saved in Fusion when it was read: the next version holds them (ADR-303) |

### `files[]`

| Field | Meaning |
|---|---|
| `role` | `step` (Fusion's AP214 export, the fingerprint), `step_ap242` (the AP242 copy of it), `bom_json`, `f3d` (Fusion's own archive of the same design, written with the STEP, P10a, ADR-110), `drawing_pdf`, `dxf` (Fusion's own DXF, written with the STEP, ADR-311; the engine writes none, ADR-127), `drawing_source`, `parts_list`, `print_3mf` (Fusion's own `.3mf`, written with the STEP, never sliced, ADR-311), `explode_copy` + `explode_states` (`<name>.explode.glb` and `<name>.explode-states.json`: the drawing's named explode states and the 3D copy they were made on, for sparkCAD's viewer, ADR-136). `nc`, `gcode` and `shop_file` are no longer sent (ADR-311) |
| `name` | File name inside the package folder |
| `sha256` | sha256 of that file |
| `part_number`, `description` | What SR Drawing read inside that file right before the save (ADR-339): on `drawing_source`, `bom_json` and a new `step`. Both are the record's own, or the save is refused. Left out on a file that does not say |
| `made_from` | The `step_sha256` it was made from; null for the STEP itself. A file whose `made_from` differs from the record's `step_sha256` fails validation |
| `protocol` | `step` and `step_ap242` only: `AP242`, `AP214` or `AP203` from that file's header, or null |

**More than one file per role.** A role can have several entries; every entry carries its own `sha256` and `made_from`.
Records saved before ADR-127 may hold `drawing_dxf` entries (the engine's own DXF); readers keep them as they are.

**Both STEP files (ADR-076).** Fusion exports AP214 only. That file is the `step` entry and the fingerprint. Beside
it the add-in writes `<name>.ap242.step` with the engine's STEP tools (OpenCascade, `srdp_lifecycle/stepcopy.py`):
same assembly tree, names and colours, AP242 header. It is started in the background when SR Drawing builds the
sheet, and made at Save to vault if it is not ready yet. Its entry has `made_from` = the AP214 fingerprint. When it
cannot be written (no OCP in the Python SR Drawing uses), the package carries the AP214 STEP only and the Save to
vault message says why.

### `children[]`

One row per direct child component, from sr-export's `bom.json` (ADR-029). sr-export's `quantity` counts every level,
so the quantity here counts only occurrences one level down (paths without `+`); a sub-assembly lists its own
children in its own record (ADR-057). A made child also carries `model_size`, the part as this assembly has it. A fastener's
row has `hardware: true` and is never a part to look for in the vault (ADR-202).

| Field | Meaning |
|---|---|
| `part_number` | Made child: its vault number. Bought or customer part: the maker or customer number from Fusion's part number (ADR-064). `""` when blank |
| `qty` | Count at this level, 1 or more |
| `source` | `made`, `bought` or `customer` |
| `kind` | Kind of a made child; null for bought and customer parts |
| `description` | Fusion component description |
| `mfr` | The maker's number an engineer typed beside the part's own number, a screw's for example; `""` when none is typed (ADR-318). Older records lack it: unknown, never a difference |
| `hardware` | `true` on a screw, nut, washer, O-ring or clamp (SR Fastener's, or named like one, ADR-201); left out on every other row. It exists only inside this assembly: never a vault item, never a missing part. With no maker number in Fusion, `part_number` is the hardware's own number from the drawing's BOM; `description` is the BOM's too |

Bought and customer parts get no vault item; the vault keeps them as BOM rows of the assembly.

## How a component is classed

In order (`srdp_lifecycle/part_numbers.py`):

1. A choice saved on the Fusion component (from an older add-in version) as attributes `SRDrawingPack/source`
   (`made`, `bought`, `customer`) and `SRDrawingPack/kind`.
2. A vault number (`KIND-####`) means made, of that kind.
3. Any other part number is a maker's number, so bought.
4. A blank number on a hardware name (the engine's rule, `sheet2d.meshparts.is_hardware`) means bought.
5. Anything else is made: `ASY` at the top of an assembly, `SUB` for an assembly inside it, `PRT` for a part.

## Example

```json
{
 "schema": "sparkcad-handover",
 "schema_version": 2,
 "kind": "ASY",
 "part_number": "ASY-0001",
 "description": "Frame",
 "rev": "",
 "status": "ready",
 "draft_reasons": [],
 "render_mode": "Exact Lines",
 "step_sha256": "9f2c...e1",
 "step_protocol": "AP214",
 "files": [
  {"role": "step", "name": "ASY-0001.step", "sha256": "9f2c...e1", "made_from": null, "protocol": "AP214"},
  {"role": "step_ap242", "name": "ASY-0001.ap242.step", "sha256": "77b1...0c", "made_from": "9f2c...e1", "protocol": "AP242"},
  {"role": "bom_json", "name": "ASY-0001.bom.json", "sha256": "41aa...07", "made_from": "9f2c...e1"},
  {"role": "drawing_pdf", "name": "ASY-0001.pdf", "sha256": "c3d0...5b", "made_from": "9f2c...e1"}
 ],
 "children": [
  {"part_number": "PRT-0001", "qty": 2, "source": "made", "kind": "PRT", "description": "Bracket"},
  {"part_number": "91292A111", "qty": 4, "source": "bought", "kind": null, "description": "Screw"}
 ],
 "drawing_source": null
}
```

## Package folder (Save to vault)

`<package folder>/<part number>/` holds the STEP and its AP242 copy, the `bom.json`, every ticked output, the attached maker files
and the finished `<part number>.sparkcad.json`. Save to vault refuses a draft, a ticked output with no file or the
wrong file type, two files with the same name, and a STEP whose sha256 no longer matches `step_sha256`.
