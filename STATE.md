# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: ec02b96
Updated: 2026-12-14 -- Claude Code: plugins refreshed (workstation-core 8a66af0, handbuilt-cad 400cc69); repo stamped, autopilot rung 1

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines
  (ADR-083), BOM per ADR-088, proven on the ADR-080 set. One engine/add-in/editor here (ADR-104); IAP runs a pinned
  release (ADR-103); IAP vault is the only vault (ADR-102, Save via `scad_addin_save` ADR-107); viewer ADR-105; planner ADR-108.
- 12-14: editor upgrades on the integration branch: section view tool (ADR-140, #157), rich-text notes with
  model-tied leader (ADR-141, #158), editor PDF always DRAFT, vault PDF never (Z1b, ADR-139). One SR Tools package (ADR-138); sr-cadlib now in handbuilt-cad; old sr-* repos archived.
- IAP 12-14: data card lock + Department removed (237, 238), rollback (235, 236). Install sheets wait on ADR-129.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-141; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Open the next batched PR feat/claude/drawing-pack -> main (157, 158 and this refresh), merge when the batch is
  ready; then move IAP's engine pin to the new tag (infra/server-setup/scad-drawing-engine.txt, IAP PR into dev; Daniel merges).

## Pointers
- Backlog: BACKLOG.md
- Branch_States: full handoff in archives/STATE-handoff-sr-drawing-pack-20261211.md
- Latest_ADR: ADR-141 (rich-text notes); ADR-140 (section view tool)
- Last_Cleanup: 2026-12-14 @ ec02b96; workstation-core 8a66af0 (template_id da07757c9623)
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: V1
