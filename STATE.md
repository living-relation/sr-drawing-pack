# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 9cceafb
Updated: 2026-12-12 -- Claude Code (sparkCAD slice thread), ADR-126 stamp_map, ADR-127 no engine DXF

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": the SR Drawing button makes the whole first package (ADR-085)
  on exact lines (ADR-083), BOM per N4 (ADR-088), proven on the ADR-080 test set. This repo is its own repo and holds
  the one engine, add-in and editor (ADR-104); the IAP runs a pinned release of it, never a copy (ADR-103). The IAP
  sparkCAD vault is the only vault (ADR-102); Save to vault goes only through `scad_addin_save` (ADR-107). 3D viewing
  is sparkCAD's viewer (ADR-105). The IAP planner is the one explode planner (ADR-108).
- RULE (Daniel 2026-12-12, ADR-127): the engine writes NO DXF; every shop file (DXF, NC, G-code, sliced) is made in the engineer's own software and uploaded as is (ADR-127).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-127; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none. IAP's explode file (ADR-108 Phase 1) is done and on staging since 2026-12-09, so Phase 2 can start;
  install-step sheets (ADR-085) wait on Phase 2 (engineer's own groups and line picks, see BACKLOG).

## Next Single Step
- [NEXT] ADR-108 Phase 2: 3D explode window in the desktop editor (axis-locked drag, multi-select, step list, undo,
  ADR-111 line rules), saved to the IAP explode file (format fixed: `cad/views/<model path>.explode.json`, BACKLOG 2026-12-11; not started).

## Pointers
- Backlog: BACKLOG.md
- Branch_States: full handoff in archives/STATE-handoff-sr-drawing-pack-20261211.md
- Latest_ADR: ADR-127
- Last_Cleanup: 2026-12-11 @ 9cceafb; workstation-core ef09429 (core version)
- Question_Counter: V1
