# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 9cceafb
Updated: 2026-12-12 -- Claude Code (ADR-135 X6a dims tied to the model, smart dimension, units, Update views)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines
  (ADR-083), BOM per ADR-088, proven on the ADR-080 set. One engine/add-in/editor here (ADR-104); IAP runs a pinned
  release (ADR-103); IAP vault is the only vault (ADR-102, Save via `scad_addin_save` ADR-107); viewer ADR-105; planner ADR-108.
- RULES 12-12: no engine DXF (127); Engineers edit, 12 h sign-in (128 X1a); Read-only gets nothing in the editor,
  uses sparkCAD (132); BOM link (131 X4a); BOM locked except MFR P/N, refresh on model change (134);
  dims tied to the model, smart dimension, units from the model, Update views (135 X6a).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-135; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none. Install-step sheets (ADR-085) wait on saving explode edits (ADR-129) to IAP's explode file (BACKLOG).

## Next Single Step
- [NEXT] Daniel merges batch PR #133 feat/claude/drawing-pack -> main (merge commit, keep the branch); then tag
  engine v0.2.0 and move the IAP pin (BACKLOG ADR-127).

## Pointers
- Backlog: BACKLOG.md
- Branch_States: full handoff in archives/STATE-handoff-sr-drawing-pack-20261211.md
- Latest_ADR: ADR-135 (dims tied to the model, smart dimension, units, Update views); ADR-134 (BOM lock)
- Last_Cleanup: 2026-12-12 @ b1b6e28; workstation-core 6da010d (core version)
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: V1
