# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 9cceafb
Updated: 2026-12-12 -- Claude Code (after PRs #115-#127; ADR-128 editor sign-in #127, ADR-129 3D explode window #126; #117 still open)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": the SR Drawing button makes the whole first package (ADR-085)
  on exact lines (ADR-083), BOM per N4 (ADR-088), proven on the ADR-080 test set. This repo is its own repo and holds
  the one engine, add-in and editor (ADR-104); the IAP runs a pinned release of it, never a copy (ADR-103). The IAP
  sparkCAD vault is the only vault (ADR-102); Save to vault goes only through `scad_addin_save` (ADR-107). 3D viewing
  is sparkCAD's viewer (ADR-105). The IAP planner is the one explode planner (ADR-108).
- RULES (Daniel 12-12): no engine DXF, shop DXF is Fusion's (ADR-127); only sparkCAD Engineers edit, one 12 h sign-in (ADR-128); Read-only views + exports PDF (ADR-130).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-129; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none. Install-step sheets (ADR-085) wait on saving the explode window's edits (ADR-129, PR #126) to IAP's explode file (BACKLOG 2026-12-12).

## Next Single Step
- [NEXT] When #117 (ADR-121 auto layout) lands: open the batch PR feat/claude/drawing-pack -> main (Daniel merges,
  merge commit, keep the branch), tag engine v0.2.0, move the IAP pin (BACKLOG ADR-127).

## Pointers
- Backlog: BACKLOG.md
- Branch_States: full handoff in archives/STATE-handoff-sr-drawing-pack-20261211.md
- Latest_ADR: ADR-130 (Read-only exports the PDF); ADR-129 3D explode window (PR #126); ADR-128 sign-in (PR #127)
- Last_Cleanup: 2026-12-12 @ b1b6e28; workstation-core 6da010d (core version)
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: V1
