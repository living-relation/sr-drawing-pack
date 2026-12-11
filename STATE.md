# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 86a8786
Updated: 2026-12-11 -- Claude Code (SR Drawing Pack thread), engine v0.1.0 tagged

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": the SR Drawing button makes the whole first package (ADR-085)
  on exact lines (ADR-083), BOM per N4 (ADR-088), proven on the ADR-080 test set. This repo is its own repo and holds
  the one engine, add-in and editor (ADR-104); the IAP runs a pinned release of it, never a copy (ADR-103). The IAP
  sparkCAD vault is the only vault (ADR-102); Save to vault goes only through `scad_addin_save` (ADR-107). 3D viewing
  is sparkCAD's viewer (ADR-105). The IAP planner is the one explode planner (ADR-108).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-113; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none. IAP's explode file (ADR-108 Phase 1) is done and on staging since 2026-12-09, so Phase 2 can start;
  install-step sheets (ADR-085) wait on Phase 2 (engineer's own groups and line picks, see BACKLOG).

## Next Single Step
- [NEXT] ADR-108 Phase 2: 3D explode window in the desktop editor (axis-locked drag, multi-select, step list, undo,
  ADR-111 line rules), saved to the IAP explode file (format fixed: `cad/views/<model path>.explode.json`, BACKLOG 2026-12-11; not started).

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Engine_Release: v0.1.0 tagged 2026-12-11 on 357c6f0; tarball sha256 36553fff97f901977ba866aa38cd65011d3029aeed411dc522584491a6008168; VERSION now 0.1.1-dev (docs/engine/RELEASE.md)
- Latest_ADR: ADR-118
- Last_Cleanup: 2026-11-30 @ 3bc0a49
- Question_Counter: U16 (next free; IAP's handoff said U8, but U7-U15 were already used here: U8 DANSPC move, U9 memory copy, U10 agent drafts, U11-U15 architecture picks. IAP must use U16 and up.)
