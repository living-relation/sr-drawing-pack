# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: b118ccb
Updated: 2026-12-21 -- Claude Code: ADR-166 SR Drawing renames the Fusion design, the engineer approves; ADR-165 one universal Part with a process note and one shop files answer; ADR-164 one template with handbuilt-cad (dashed tangent edges, Shaded mode, rev letters skip Q); ADR-163 editor screen with a fixed ribbon, side tabs and true previews; ADR-162 Save to vault browses for files and shows its answer; ADR-161 weldment drawings, ADR-160 Dimensions sheet for parts and ADR-158 sheet metal drawings (HB template); ADR-159 SR Tools updates itself when Fusion closes; ADR-157 repo renamed to sr-tools; ADR-156 SR Export BOM for assemblies only; ADR-155 later sheets get one thin strip, metric block prints ISO 2768 rows (HB template)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines
  (ADR-083), BOM per ADR-088, proven on the ADR-080 set. One engine/add-in/editor here (ADR-104); IAP runs a pinned
  release (ADR-103); IAP vault is the only vault (ADR-102, Save via `scad_addin_save` ADR-107); viewer ADR-105; planner ADR-108.
- 12-14/15 on main with this batch: section tool (140), rich notes (141), explode Use this angle (142), template and
  title block (143, 149), agent helpers + MCP (144), bolt circle + right-click menus (145), tolerance box (146),
  parts never turn (147), rev markers (148). Engineers get them automatically (ADR-159). Staging engine stays v0.2.0.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-166; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: none. Rev letters skip I, L, O and Q in the engine, the vault and handbuilt-cad (ADR-164).

## Next Single Step
- [NEXT] sparkCAD side of ADR-165 (migration 0231), then on the work PC (Fusion closed once after ADR-159 lands): run the Fusion-button test (FH-200: SR Drawing, edit, Save to vault,
  submit, approve with Dan's own login (admin self-approval; all engineers later, ADR-151), check Rev A stamp) on staging, screenshots.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: full handoff in archives/STATE-handoff-sr-drawing-pack-20261211.md
- Latest_ADR: ADR-166 (rename in Fusion), ADR-165 (one Part, process note), ADR-164 (template sync), ADR-163 (editor screen), ADR-162 (Save to vault: Browse, answer in the window), ADR-161 (weldments), ADR-160 (part Dimensions sheet), ADR-159 (self update), ADR-158 (sheet metal, HB template), ADR-157 (repo renamed to sr-tools); ADR-156 (SR Export BOM: assemblies only)
- Last_Cleanup: 2026-12-14 @ ec02b96; workstation-core 8a66af0 (template_id da07757c9623)
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: V1
