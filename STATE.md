# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main
Last_Verified_SHA: 0fa2fff
Updated: 2026-12-02 -- Claude Code (SparkCAD project thread), after the BOM columns PR (#77) and the BOM overflow + balloons PR

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": the SR Drawing button makes the whole first package (ADR-085)
  on exact lines (ADR-083), BOM per N4 (ADR-088), proven on the ADR-080 test set. The vault lives in the IAP
  sparkCAD module (N3a, branch Dan_SparkCAD-Module); this repo keeps the add-in, engine and editor.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-090; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none.

## Next Single Step
- [NEXT] ADR-085 assembly-plan finder: base part, contact graph, removal directions, fastener groups, then the
  exploded install-step sheets (port handbuilt-cad asm.add_stage_sheets), tested on AOI and RTR V2.

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-090
- Last_Cleanup: 2026-11-30 @ 3bc0a49
- Question_Counter: O2
