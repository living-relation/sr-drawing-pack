# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 9cceafb
Updated: 2026-12-12 -- Claude Code (Daniel 12-12 decisions: editor Engineers only, BOM lock, X6a dims, X4a, W9a, X7a done)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines
  (ADR-083), BOM per ADR-088, proven on the ADR-080 set. One engine/add-in/editor here (ADR-104); IAP runs a pinned
  release (ADR-103); IAP vault is the only vault (ADR-102, Save via `scad_addin_save` ADR-107); viewer ADR-105; planner ADR-108.
- RULES 12-12: no engine DXF (127); Engineers edit, 12 h sign-in (128 X1a); Read-only gets nothing in the editor,
  uses sparkCAD (132); BOM link (131 X4a); BOM cells locked to part data except MFR P/N, refresh on model change;
  X6a dims tied to model edges + snap tool + views refresh in place (BACKLOG 2026-12-12).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-133; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none. Install-step sheets (ADR-085) wait on saving explode edits (ADR-129) to IAP's explode file (BACKLOG).

## Next Single Step
- [NEXT] #117 (ADR-121 auto layout) landed 12-12: open the batch PR feat/claude/drawing-pack -> main (Daniel merges,
  merge commit, keep the branch), tag engine v0.2.0, move the IAP pin (BACKLOG ADR-127).

## Pointers
- Backlog: BACKLOG.md
- Branch_States: full handoff in archives/STATE-handoff-sr-drawing-pack-20261211.md
- Latest_ADR: ADR-133 (Fusion app lock home = handbuilt-cad); ADR-132 (Read-only gets nothing in the editor)
- Last_Cleanup: 2026-12-12 @ b1b6e28; workstation-core 6da010d (core version)
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: V1
