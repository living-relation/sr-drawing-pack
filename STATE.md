# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main
Last_Verified_SHA: 2d5cd73
Updated: 2026-12-02 -- Claude Code (SparkCAD project thread), after PR #76 and the BOM columns PR

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": the SR Drawing button makes the whole first package (ADR-085)
  on exact lines (ADR-083), BOM per N4 (ADR-088), proven on the ADR-080 test set. The vault lives in the IAP
  sparkCAD module (N3a, branch Dan_SparkCAD-Module); this repo keeps the add-in, engine and editor.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-088; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none.

## Next Single Step
- [NEXT] BOM overflow onto more sheets (AOI: 53 of 166 rows fit, table grows over the front view) and one balloon per
  visible item with its leader tip on the part (ADR-085), tested on FH-200 and AOI.

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-088
- Last_Cleanup: 2026-11-30 @ 3bc0a49
- Question_Counter: O2
