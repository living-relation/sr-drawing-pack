# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 62ae1a1
Updated: 2026-12-17 -- Claude Code: Fusion add-in fixes from the work-PC walk-through (own sr_fusion_common, warn keeps numbers)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines
  (ADR-083), BOM per ADR-088, proven on the ADR-080 set. One engine/add-in/editor here (ADR-104); IAP runs a pinned
  release (ADR-103); IAP vault is the only vault (ADR-102, Save via `scad_addin_save` ADR-107); viewer ADR-105; planner ADR-108.
- 12-14/15 on main with this batch: section tool (140), rich notes (141), explode Use this angle (142), template and
  title block (143, 149), agent helpers + MCP (144), bolt circle + right-click menus (145), tolerance box (146),
  parts never turn (147), rev markers (148). Engineers get them with pull.cmd. Staging engine stays v0.2.0.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-149; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none. 12-17 work-PC walk-through found: bundled add-ins shared one sr_fusion_common (SR Drawing read
  SR Export's settings folder, so no vault) and an engine version warning stopped part numbers; both fixed.

## Next Single Step
- [NEXT] With the work PC online: pull.cmd, then run the Fusion-button test (FH-200: SR Drawing, edit, Save to vault,
  submit, approve with a second login, check Rev A stamp) on staging, screenshots.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: full handoff in archives/STATE-handoff-sr-drawing-pack-20261211.md
- Latest_ADR: ADR-149 (title block top row is the company); ADR-148 (rev markers)
- Last_Cleanup: 2026-12-14 @ ec02b96; workstation-core 8a66af0 (template_id da07757c9623)
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: V1
