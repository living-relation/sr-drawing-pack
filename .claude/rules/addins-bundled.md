# Bundled SR add-ins (always on)

One SR Tools package (Daniel, 2026-12-14, ADR-138): SR Export, SR BOM and SR Fastener live in this repo beside
SR Drawing, joined with their full history. Their old repos are archived; nothing new goes there.

- Each add-in folder (`SRDrawing/`, `SRExport/`, `SRBom/`, `SRFastener/`) stays self-contained so Fusion can load it
  straight from the clone; each keeps its own `sr_fusion_common/` copy on purpose.
  One exception: SR BOM reads the model by SR Drawing's own rules, from the SRDrawing folder beside it (ADR-317). Change what a BOM row
  is in `SRDrawing/srdp_lifecycle/bom_list.py` only.
- Engineers link only `SRDrawing` in Fusion; SR Drawing adds, sets to run on startup and runs the other three from the
  same clone (`SRDrawing/bundle.py`). Never ask an engineer to link or install them one by one. A copy of the
  same add-in linked from an old separate clone is stopped and switched off (the API cannot unlink it).
- Each add-in keeps its one button on the SR Tools tab (ADR-071, ADR-072). No new button without Daniel's OK.
- Tests: `tests/addins/<srexport|srbom|srfastener>/`, each run in its own pytest process by `tools/check.py`; the main
  suite skips `tests/addins/`. Old docs, decisions and READMEs: `docs/addins/<repo>/`; old state: `archives/addins/`.
- SR Fastener data: dimension tables live in `tools/srfastener/build_catalog.py`; every family cites its sources
  (dims, lengths, thread, alloy) and `tests/addins/srfastener/test_sources.py` checks at least one row per table.
  Never invent a value; mark an unconfirmed one `TBD`. Regenerate `SRFastener/data/catalog.json` and
  `docs/addins/sr-fastener/SOURCES.md` with `python tools/srfastener/build_catalog.py`; never edit them by hand.
  It also writes `SRDrawing/sheet2d/pressin.json`, SR Drawing's copy of the press-in numbers (ADR-266).
- SR Fastener part numbers follow the shop hardware codes only (type code + size + length + finish; washers add the
  outside diameter, nuts carry only size and thread). Never use a McMaster or other vendor number as a part number,
  component name or description; vendor numbers are cited only in `SOURCES.md`. Finishes are `18-8 SS`,
  `18-8 SS-BO`, `ALLOY-BO` (alloy only where a cited maker sells that size; give the grade), and per type `STL`,
  `ZN`, `GR8` (inch), `CL10.9` (metric screws) and `CL10` (metric nuts) where McMaster sells that type in it; list
  combinations left off in `LEFT_OFF`.
- SR Fastener descriptions are `Type, size and thread, material`: capitalized words, no standards and no dimensions.
  The Fusion material name spells out the grade or class (`Grade 8 Steel`, `Class 10.9 Steel`, `Class 10 Steel`);
  the description uses the short form (`GR-8 Steel`, `CL-10.9 Steel`, `CL-10 Steel`). No wedge lock washers. Type
  names and codes come from McMaster-Carr's category names (screws: S + head letter + H; set screws: SS + tip letter).
  New screw, nut and washer types are pre-approved once checked against McMaster-Carr or Fastenal and cited; list
  the ones not built yet in `docs/addins/sr-fastener/MISSING-SCREWS.md`.
- No assembly instructions such as tightening torque or threadlocker notes.
