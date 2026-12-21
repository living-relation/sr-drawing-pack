# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: df5795b
Updated: 2026-12-21 -- Claude Code: cleanup, status and backlog matched to what is merged

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.0 on staging.
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162).
- New: one universal Part with a process note (ADR-165); SR Drawing renames the Fusion design, the engineer approves (ADR-166).
- Also on main (PR #203): the new editor screen (ADR-163) and one template with HB, rev letters also skip Q (ADR-164).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-166; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Fusion checks wait for Fusion and the drawing editor to be closed on the work PC. sparkCAD's half of ADR-165 (IAP migration 0231) is being built.

## Next Single Step
- [NEXT] On the work PC, once Fusion is free: load the newest version, then run the Fusion-button test on staging (FH-200: SR Drawing,
  edit, Save to vault, submit, approve with Daniel's own login (ADR-151), check the Rev A stamp), with screenshots.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-166 (rename in Fusion)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id da07757c9623
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: Y5
