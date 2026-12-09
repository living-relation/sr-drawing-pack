# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 86a8786
Updated: 2026-12-09 -- Claude Code (SR Drawing Pack thread), synced to ADR-101 to ADR-113

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": the SR Drawing button makes the whole first package (ADR-085)
  on exact lines (ADR-083), BOM per N4 (ADR-088), proven on the ADR-080 test set. This repo is its own repo and holds
  the one engine, add-in and editor (ADR-104); the IAP runs a pinned release of it, never a copy (ADR-103). The IAP
  sparkCAD vault is the only vault (ADR-102); Save to vault goes only through `scad_addin_save` (ADR-107). 3D viewing
  is sparkCAD's viewer (ADR-105). The IAP planner is the one explode planner (ADR-108).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-113; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none blocking [NEXT]. Waiting, not blocking: Open from vault (ADR-112) is merged here but needs IAP migration 0215 (`scad_addin_open`, IAP PR #220)
  on staging before its end-to-end test. Install-step sheets (ADR-085) wait on the IAP explode file (ADR-108 Phase 1).

## Next Single Step
- [NEXT] ADR-108 Phase 2: 3D explode window in the desktop editor (axis-locked drag, multi-select, step list, undo,
  ADR-111 line rules), saved to the IAP explode file once Phase 1 fixes its format.

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-113
- Last_Cleanup: 2026-11-30 @ 3bc0a49
- Question_Counter: T5
