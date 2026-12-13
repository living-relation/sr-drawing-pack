# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 9cceafb
Updated: 2026-12-13 -- Claude Code: ADR-137 smart dimension picks like SOLIDWORKS; ADR-136; v0.2.0 tagged, 0.2.1-dev

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines
  (ADR-083), BOM per ADR-088, proven on the ADR-080 set. One engine/add-in/editor here (ADR-104); IAP runs a pinned
  release (ADR-103); IAP vault is the only vault (ADR-102, Save via `scad_addin_save` ADR-107); viewer ADR-105; planner ADR-108.
- RULES 12-12: no engine DXF (127); Engineers edit, 12 h sign-in (128 X1a); Read-only gets nothing in the editor,
  uses sparkCAD (132); BOM link + named explode states (131 X4a, built); BOM locked except MFR P/N, refresh on model change (134);
  dims tied to the model, smart dimension, Update views (135 X6a); explode states + 3D copy to sparkCAD (136);
  smart dimension two picks, live preview, angles, arc conditions (137, Daniel 2026-12-13).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-137; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none. Install-step sheets (ADR-085) wait on saving explode edits (ADR-129) to IAP's explode file (BACKLOG).

## Next Single Step
- [NEXT] Move IAP's engine pin to v0.2.0 (infra/server-setup/scad-drawing-engine.txt, IAP PR into dev; Daniel
  merges) and deploy it to staging. v0.2.0 tagged 2026-12-12 on main c06a695.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: full handoff in archives/STATE-handoff-sr-drawing-pack-20261211.md
- Latest_ADR: ADR-137 (smart dimension two picks); ADR-136 (explode states to sparkCAD)
- Last_Cleanup: 2026-12-12 @ b1b6e28; workstation-core 6da010d (core version)
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: V1
